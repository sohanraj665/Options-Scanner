from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.ratelimit import RateLimitMiddleware, Rule, SlidingWindowLimiter, client_ip, default_rules


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_allows_up_to_limit_then_refuses_with_retry_after():
    clock = FakeClock()
    lim = SlidingWindowLimiter([Rule("r", "POST", "/api/", limit=2, window_s=60)], clock)
    assert lim.check("POST", "/api/x", "a") is None
    clock.t += 10
    assert lim.check("POST", "/api/x", "a") is None
    refused = lim.check("POST", "/api/x", "a")
    assert refused is not None
    assert refused[0].name == "r"
    assert refused[1] == 50.0  # first hit at 1000 frees up at 1060; now is 1010


def test_window_slides_and_refusals_do_not_consume_budget():
    clock = FakeClock()
    lim = SlidingWindowLimiter([Rule("r", "*", "/api/", limit=1, window_s=60)], clock)
    assert lim.check("GET", "/api/x", "a") is None
    for _ in range(5):
        assert lim.check("GET", "/api/x", "a") is not None
    clock.t += 60
    assert lim.check("GET", "/api/x", "a") is None


def test_clients_rules_and_paths_are_independent():
    lim = SlidingWindowLimiter([Rule("r", "POST", "/api/", limit=1, window_s=60)], FakeClock())
    assert lim.check("POST", "/api/x", "a") is None
    assert lim.check("POST", "/api/x", "b") is None  # other client
    assert lim.check("GET", "/api/x", "a") is None  # other method
    assert lim.check("POST", "/health/live", "a") is None  # outside prefix


def test_shared_rule_counts_all_clients_together():
    lim = SlidingWindowLimiter([Rule("all", "POST", "/p", limit=2, window_s=60, per_client=False)], FakeClock())
    assert lim.check("POST", "/p", "a") is None
    assert lim.check("POST", "/p", "b") is None
    assert lim.check("POST", "/p", "c") is not None


def test_refused_by_one_rule_records_nothing_in_others():
    rules = [
        Rule("strict", "POST", "/api/p", limit=1, window_s=60),
        Rule("broad", "POST", "/api/", limit=2, window_s=60),
    ]
    lim = SlidingWindowLimiter(rules, FakeClock())
    assert lim.check("POST", "/api/p", "a") is None
    assert lim.check("POST", "/api/p", "a") is not None  # strict refuses; broad not charged
    assert lim.check("POST", "/api/q", "a") is None  # broad has 1 of 2 used


def test_default_rules_cap_paper_account_creation():
    lim = SlidingWindowLimiter(default_rules(), FakeClock())
    for _ in range(20):
        assert lim.check("POST", "/api/v1/paper/accounts", "a") is None
    refused = lim.check("POST", "/api/v1/paper/accounts", "a")
    assert refused is not None and refused[0].name == "paper_new_account"


def test_account_rule_does_not_count_other_paper_posts():
    lim = SlidingWindowLimiter(default_rules(), FakeClock())
    for _ in range(25):  # previews and trades under /accounts/<id>/... are not account creations
        assert lim.check("POST", "/api/v1/paper/accounts/abc/preview", "a") is None
    assert lim.check("POST", "/api/v1/paper/accounts", "a") is None


def test_client_ip_prefers_proxy_client_headers():
    xff = {"x-forwarded-for": "10.9.9.9"}
    cf = {**xff, "cf-connecting-ip": "198.51.100.4"}
    nf = {**xff, "x-nf-client-connection-ip": "198.51.100.5"}
    assert client_ip(cf, "10.0.0.1", trust_proxy=True) == "198.51.100.4"
    assert client_ip(nf, "10.0.0.1", trust_proxy=True) == "198.51.100.5"
    assert client_ip(cf, "10.0.0.1", trust_proxy=False) == "10.0.0.1"


def test_client_ip_uses_forwarded_header_only_when_trusted():
    headers = {"x-forwarded-for": "203.0.113.7, 10.0.0.1"}
    assert client_ip(headers, "10.0.0.1", trust_proxy=True) == "203.0.113.7"
    assert client_ip(headers, "10.0.0.1", trust_proxy=False) == "10.0.0.1"
    assert client_ip({}, "10.0.0.1", trust_proxy=True) == "10.0.0.1"
    assert client_ip({}, None, trust_proxy=False) == "unknown"


async def test_middleware_returns_429_with_retry_after():
    app = FastAPI()

    @app.get("/api/ping")
    async def ping() -> dict[str, bool]:
        return {"ok": True}

    limiter = SlidingWindowLimiter([Rule("r", "*", "/api/", limit=1, window_s=30)], FakeClock())
    app.add_middleware(RateLimitMiddleware, limiter=limiter, trust_proxy=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/api/ping")).status_code == 200
        r = await c.get("/api/ping")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "31"
    assert "Too many requests" in r.json()["detail"]
