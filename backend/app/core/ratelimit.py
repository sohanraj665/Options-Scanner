"""Per-client request limits for the public deployment.

In-memory and per-process: enough to stop one client from flooding the API or creating
thousands of paper accounts. A single uvicorn process serves this app, so the counters
are exact; with several workers each would enforce its own share.
"""

import hashlib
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
    exact: bool = False  # match the path exactly instead of as a prefix

    def matches(self, method: str, path: str) -> bool:
        if self.method not in ("*", method):
            return False
        return path.rstrip("/") == self.path_prefix if self.exact else path.startswith(self.path_prefix)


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
        # One browser polls ~60 reads and ~6 POSTs a minute; limits leave room for several tabs.
        Rule("paper_new_account", "POST", "/api/v1/paper/accounts", limit=20, window_s=3600, exact=True),
        Rule("paper_new_account_all", "POST", "/api/v1/paper/accounts", limit=1000, window_s=3600,
             per_client=False, exact=True),
        # Guessing passwords: a handful of tries per minute per client.
        Rule("auth_login", "POST", "/api/v1/auth/login", limit=10, window_s=60, exact=True),
        Rule("auth_signup", "POST", "/api/v1/auth/signup", limit=10, window_s=3600, exact=True),
        Rule("billing_checkout", "POST", "/api/v1/billing/checkout", limit=20, window_s=3600, exact=True),
        Rule("post", "POST", "/api/", limit=120, window_s=60),
        Rule("read", "*", "/api/", limit=1200, window_s=60),
    ]


# Headers in which proxies put the visitor's own address, most specific first: Cloudflare
# (in front of Render), Akamai-style, Netlify's proxy, nginx-style.
CLIENT_IP_HEADERS = ("cf-connecting-ip", "true-client-ip", "x-nf-client-connection-ip", "x-real-ip")


def client_ip(headers: dict[str, str], peer: str | None, trust_proxy: bool) -> str:
    """The caller's address. Behind a trusted proxy: the proxy's client-IP header, else the
    first X-Forwarded-For hop. Without this, every visitor could share the proxy's address
    and one shared budget."""
    if trust_proxy:
        for name in CLIENT_IP_HEADERS:
            value = headers.get(name, "").strip()
            if value:
                return value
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
        # A short hash tells "one busy visitor" from "everyone shares one key" without logging IPs.
        client_tag = hashlib.sha256(ip.encode()).hexdigest()[:8]
        log.warning("rate_limited", rule=rule.name, path=scope["path"], client=client_tag)
        response = JSONResponse(
            {"detail": "Too many requests - please wait a moment and try again."},
            status_code=429,
            headers={"Retry-After": str(int(retry_after) + 1)},
        )
        await response(scope, receive, send)
