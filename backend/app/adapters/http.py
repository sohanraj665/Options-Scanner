"""Shared HTTP helper for public market-data GETs (no auth, retries on transient errors)."""

import asyncio
from typing import Any

import httpx

from app.core.logging import get_logger

log = get_logger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class PublicHttp:
    def __init__(self, base_url: str, timeout_s: float = 30.0, retries: int = 2):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_s, connect=10.0),
            headers={"Accept": "application/json", "User-Agent": "arbitrage-intel/0.1"},
        )
        self._retries = retries

    async def get_json(self, path: str, params: dict | None = None) -> Any:
        last_exc: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                r = await self._client.get(path, params=params)
                if r.status_code in RETRY_STATUS:
                    raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
                r.raise_for_status()
                return r.json()
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status is not None and status not in RETRY_STATUS:
                    raise
                if attempt < self._retries:
                    await asyncio.sleep(0.5 * 2**attempt)
        log.warning("http_get_failed", path=path, error=str(last_exc)[:200])
        assert last_exc is not None
        raise last_exc

    async def close(self) -> None:
        await self._client.aclose()
