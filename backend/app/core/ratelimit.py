"""Per-client request limits for the public deployment.

In-memory and per-process: enough to stop one client from flooding the API or creating
thousands of paper accounts. A single uvicorn process serves this app, so the counters
are exact; with several workers each would enforce its own share.
"""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class Rule:
    """At most `limit` matching requests per `window_s` seconds."""

    name: str
    method: str  # "*" for any
    path_prefix: str
    limit: int
    window_s: float
    per_client: bool = True  # False: one shared budget for everyone

    def matches(self, method: str, path: str) -> bool:
        return (self.method == "*" or self.method == method) and path.startswith(self.path_prefix)


class SlidingWindowLimiter:
    """Counts hits per (rule, key) inside a sliding time window."""

    def __init__(self, rules: list[Rule], clock: Callable[[], float] = time.monotonic) -> None:
        self.rules = rules
        self._clock = clock
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._calls = 0

    def check(self, method: str, path: str, client: str) -> tuple[Rule, float] | None:
        """Record the request; return (rule, retry_after_s) if it must be refused."""
        now = self._clock()
        matched = [r for r in self.rules if r.matches(method, path)]
        # Check every rule before recording, so a refused request does not use budget.
        for rule in matched:
            hits = self._window(rule, client, now)
            if len(hits) >= rule.limit:
                return rule, max(0.0, hits[0] + rule.window_s - now)
        for rule in matched:
            self._hits[self._key(rule, client)].append(now)
        self._calls += 1
        if self._calls % 1000 == 0:
            self._sweep(now)
        return None

    def _key(self, rule: Rule, client: str) -> tuple[str, str]:
        return (rule.name, client if rule.per_client else "*")

    def _window(self, rule: Rule, client: str, now: float) -> deque[float]:
        hits = self._hits[self._key(rule, client)]
        while hits and hits[0] <= now - rule.window_s:
            hits.popleft()
        return hits

    def _sweep(self, now: float) -> None:
        longest = max((r.window_s for r in self.rules), default=0.0)
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= now - longest]:
            del self._hits[key]


def default_rules() -> list[Rule]:
    return [
        Rule("paper_new_account", "POST", "/api/v1/paper/accounts", limit=10, window_s=3600),
        Rule("paper_new_account_all", "POST", "/api/v1/paper/accounts", limit=500, window_s=3600, per_client=False),
        Rule("post", "POST", "/api/", limit=60, window_s=60),
        Rule("read", "*", "/api/", limit=600, window_s=60),
    ]


def client_ip(headers: dict[str, str], peer: str | None, trust_proxy: bool) -> str:
    """The caller's address: the first X-Forwarded-For hop when behind a trusted proxy."""
    if trust_proxy:
        forwarded = headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return peer or "unknown"


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, limiter: SlidingWindowLimiter, trust_proxy: bool) -> None:
        self.app = app
        self.limiter = limiter
        self.trust_proxy = trust_proxy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] == "OPTIONS":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        peer = request.client.host if request.client else None
        ip = client_ip(dict(request.headers), peer, self.trust_proxy)
        refused = self.limiter.check(scope["method"], scope["path"], ip)
        if refused is None:
            await self.app(scope, receive, send)
            return
        rule, retry_after = refused
        log.warning("rate_limited", rule=rule.name, path=scope["path"])
        response = JSONResponse(
            {"detail": "Too many requests - please wait a moment and try again."},
            status_code=429,
            headers={"Retry-After": str(int(retry_after) + 1)},
        )
        await response(scope, receive, send)
