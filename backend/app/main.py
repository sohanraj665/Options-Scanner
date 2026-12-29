"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.adapters.bybit.client import BybitAdapter
from app.adapters.delta_india.client import DeltaIndiaAdapter
from app.api import alerts, auth, billing, health, market, orderbook, paper, venues
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.core.ratelimit import RateLimitMiddleware, SlidingWindowLimiter, default_rules
from app.db.redis import create_redis
from app.db.session import create_engine, create_sessionmaker
from app.ingestion.service import IngestionService
from app.services.alerts import AlertService
from app.services.auth import AuthService
from app.services.billing import BillingService
from app.services.orderbook import OrderBookService
from app.services.paper import PaperService
from app.services.telegram import TelegramClient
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
            snapshot_retention_h=settings.snapshot_retention_hours,
        )
        app.state.ingestion = svc
        svc.start()
        log.info("ingestion_started", interval_s=settings.scan_interval_seconds)
        app.state.books = OrderBookService(svc, ttl_s=settings.orderbook_cache_seconds)

        if settings.paper_enabled:
            paper = PaperService(
                sessionmaker=app.state.sessionmaker,
                ingestion=svc,
                books=app.state.books,
                starting_usdt=settings.paper_starting_usdt,
                stale_s=settings.stale_quote_seconds,
                settle_check_s=settings.settle_check_seconds,
            )
            app.state.paper = paper
            paper.start()
            log.info("paper_trading_started", starting_usdt=str(settings.paper_starting_usdt))

    # Alerts: stored rules + in-app history always; evaluation needs live scans, Telegram needs a bot token.
    telegram = (TelegramClient(settings.telegram_bot_token, settings.telegram_base_url)
                if settings.telegram_bot_token else None)
    app.state.alerts = AlertService(app.state.sessionmaker, settings, app.state.auth,
                                    ingestion=getattr(app.state, "ingestion", None), telegram=telegram)
    if settings.alerts_enabled:
        app.state.alerts.start()
        log.info("alerts_started", telegram=telegram is not None)
    yield
    if getattr(app.state, "alerts", None) is not None:
        await app.state.alerts.stop()
    if getattr(app.state, "paper", None) is not None:
        await app.state.paper.stop()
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
    app.state.alerts = None
    app.state.paper = None
    app.state.books = None
    # Clients are created here but connect lazily on first use.
    app.state.engine = create_engine(settings.database_url)
    app.state.sessionmaker = create_sessionmaker(app.state.engine)
    app.state.redis = create_redis(settings.redis_url)
    app.state.auth = AuthService(
        app.state.sessionmaker, session_days=settings.session_days, admin_emails=settings.admin_emails,
        plans_enforced=settings.plans_enforced,
    )
    app.state.billing = BillingService(app.state.sessionmaker, settings)

    # Added first so CORS (added last) wraps it: 429 answers still carry CORS headers.
    if settings.rate_limit_enabled:
        app.add_middleware(
            RateLimitMiddleware,
            limiter=SlidingWindowLimiter(default_rules()),
            trust_proxy=settings.trust_proxy_headers,
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # the httpOnly session cookie (accounts, Phase 5)
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(billing.router)
    app.include_router(alerts.router)
    app.include_router(venues.router)
    app.include_router(market.router)
    app.include_router(orderbook.router)
    app.include_router(paper.router)
    if settings.frontend_dir and Path(settings.frontend_dir, "index.html").is_file():
        # Mounted last so every API route wins; html=True serves index.html and 404.html.
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app


app = create_app()
