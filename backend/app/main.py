"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.bybit.client import BybitAdapter
from app.adapters.delta_india.client import DeltaIndiaAdapter
from app.api import health, market, venues
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.redis import create_redis
from app.db.session import create_engine, create_sessionmaker
from app.ingestion.service import IngestionService
from app.venues.sync import sync_venues

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    log.info("startup", environment=settings.environment)
    try:
        n = await sync_venues(app.state.engine)
        log.info("venues_synced", count=n)
    except Exception as exc:  # noqa: BLE001 - app must still start (readiness reports DB state)
        log.warning("venue_sync_failed", error=str(exc)[:300], hint="run `alembic upgrade head`")

    if settings.ingestion_enabled:
        svc = IngestionService(
            adapters=[
                DeltaIndiaAdapter(settings.delta_rest_base_url),
                BybitAdapter(settings.bybit_rest_base_url),
            ],
            underlyings=settings.underlyings,
            engine=app.state.engine,
            scan_interval_s=settings.scan_interval_seconds,
            instrument_refresh_s=settings.instrument_refresh_seconds,
            stale_s=settings.stale_quote_seconds,
            persist_interval_s=settings.persist_interval_seconds,
        )
        app.state.ingestion = svc
        svc.start()
        log.info("ingestion_started", interval_s=settings.scan_interval_seconds)
    yield
    if getattr(app.state, "ingestion", None) is not None:
        await app.state.ingestion.stop()
    await app.state.redis.aclose()
    await app.state.engine.dispose()
    log.info("shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.ingestion = None
    # Clients are created here but connect lazily on first use.
    app.state.engine = create_engine(settings.database_url)
    app.state.sessionmaker = create_sessionmaker(app.state.engine)
    app.state.redis = create_redis(settings.redis_url)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(venues.router)
    app.include_router(market.router)
    return app


app = create_app()
