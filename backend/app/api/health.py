"""Health endpoints. Routes only orchestrate; probes live in app.db."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response, status

from app.core.timeutil import utc_now
from app.db.redis import check_redis
from app.db.session import check_database
from app.schemas.health import ComponentHealth, LivenessResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])

PROBE_TIMEOUT_S = 3.0


async def _probe(fn: Callable[[], Awaitable[dict[str, str | None]]]) -> ComponentHealth:
    start = time.perf_counter()
    try:
        detail = await asyncio.wait_for(fn(), timeout=PROBE_TIMEOUT_S)
        return ComponentHealth(
            status="ok", latency_ms=round((time.perf_counter() - start) * 1000, 2), detail=detail
        )
    except Exception as exc:  # noqa: BLE001 - report any failure as unhealthy
        return ComponentHealth(status="error", error=f"{type(exc).__name__}: {exc}"[:300])


@router.get("/live", response_model=LivenessResponse)
async def live(request: Request) -> LivenessResponse:
    return LivenessResponse(service=request.app.title, time=utc_now())


@router.get("/ready", response_model=ReadinessResponse)
async def ready(request: Request, response: Response) -> ReadinessResponse:
    state = request.app.state
    db, rds = await asyncio.gather(
        _probe(lambda: check_database(state.engine)),
        _probe(lambda: check_redis(state.redis)),
    )
    ok = db.status == "ok" and rds.status == "ok"
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ok" if ok else "degraded",
        time=utc_now(),
        components={"database": db, "redis": rds},
    )
