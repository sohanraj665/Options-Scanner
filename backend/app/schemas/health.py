from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ComponentHealth(BaseModel):
    status: Literal["ok", "error"]
    latency_ms: float | None = None
    detail: dict[str, str | None] = {}
    error: str | None = None


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    time: datetime


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded"]
    time: datetime
    components: dict[str, ComponentHealth]
