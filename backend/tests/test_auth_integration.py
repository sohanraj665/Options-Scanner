"""Accounts, login sessions and plan gating end to end against the real database.

Run with:  RUN_INTEGRATION=1 uv run pytest -m integration   (needs `alembic upgrade head`)
"""

import os
import uuid
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.analytics.persistence import EpisodeTracker
from app.api.deps import SESSION_COOKIE
from app.core.timeutil import utc_now
from app.main import create_app
from app.models.account import Subscription, User
from app.models.paper import PaperAccount
from tests.test_integration import _real_settings
from tests.test_market_api import _snapshot

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1"),
]

PW = "s3cret-pass"


def _email() -> str:
    return f"it-{uuid.uuid4().hex[:10]}@example.test"


@pytest.fixture
async def api():
    settings = _real_settings().model_copy(update=dict(
        ingestion_enabled=False, rate_limit_enabled=False, plans_enforced=True, admin_emails=[],
    ))
    app = create_app(settings)
    snap = _snapshot()
    fake = SimpleNamespace(snapshot=snap, next_refresh_at=None, scan_interval_s=10.0, status={},
                           instruments={}, tracker=EpisodeTracker())
    fake.snapshot_delayed = lambda delay_s, now: snap if delay_s <= 0 else None  # no history yet
    app.state.ingestion = fake
    emails: list[str] = []
    papers: list[str] = []
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        c.emails, c.papers, c.app = emails, papers, app  # type: ignore[attr-defined]
        yield c
    async with app.state.engine.begin() as conn:
        await conn.execute(delete(User).where(User.email.in_(emails)))
        await conn.execute(delete(PaperAccount).where(PaperAccount.id.in_(papers)))
    await app.state.redis.aclose()
    await app.state.engine.dispose()


async def _signup(c, email: str, paper: str | None = None):
    c.emails.append(email)
    return await c.post("/api/v1/auth/signup", json={"email": email, "password": PW, "paper_account_id": paper})


async def test_signup_login_me_logout(api):
    email = _email()
    r = await _signup(api, email.upper())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["email"] == email  # lower-cased
    assert body["user"]["plan"] == "free" and body["entitlements"]["scanner_delay_s"] == 60
    assert SESSION_COOKIE in r.cookies
    assert (await api.get("/api/v1/auth/me")).json()["user"]["email"] == email

    assert (await _signup(api, email)).status_code == 409
    await api.post("/api/v1/auth/logout")
    api.cookies.clear()
    assert (await api.get("/api/v1/auth/me")).json()["user"] is None

    bad = await api.post("/api/v1/auth/login", json={"email": email, "password": "wrong-pass"})
    assert bad.status_code == 401
    ok = await api.post("/api/v1/auth/login", json={"email": email, "password": PW})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == email

    r = await api.post("/api/v1/auth/password", json={"current_password": PW, "new_password": "another-pass"})
    assert r.status_code == 204
    api.cookies.clear()
    ok = await api.post("/api/v1/auth/login", json={"email": email, "password": "another-pass"})
    assert ok.status_code == 200


async def test_signup_adopts_the_browser_paper_wallet(api):
    paper = str(uuid.uuid4())
    api.papers.append(paper)
    async with api.app.state.sessionmaker() as s, s.begin():
        s.add(PaperAccount(id=paper, starting_usdt=Decimal("5000"), cash_usdt=Decimal("5000")))
    r = await _signup(api, _email(), paper)
    assert r.json()["user"]["paper_account_id"] == paper
    api.cookies.clear()
    # a second account cannot take the same wallet
    r2 = await _signup(api, _email(), paper)
    assert r2.json()["user"]["paper_account_id"] is None


async def test_free_plan_is_delayed_btc_only_and_has_no_order_books(api):
    r = await api.get("/api/v1/scanner/cross", params={"asset": "XAUT"})
    assert r.status_code == 200
    out = r.json()
    assert out["plan"] == "free" and out["delayed_s"] == 60 and set(out["locked_assets"]) == {"ETH", "XAUT"}
    assert out["rows"] == []  # no snapshot old enough yet, and XAUT is locked anyway

    r = await api.get("/api/v1/scanner/cross/detail",
                      params={"key": "XAUT|2027-01-29|3600|P", "direction": "buy_delta"})
    assert r.status_code == 402 and r.json()["detail"].startswith("upgrade_required:pro")
    r = await api.get("/api/v1/orderbook/contracts", params={"asset": "BTC"})
    assert r.status_code == 402


async def test_active_subscription_unlocks_pro(api):
    email = _email()
    await _signup(api, email)
    me = (await api.get("/api/v1/auth/me")).json()
    now = utc_now()
    async with api.app.state.sessionmaker() as s, s.begin():
        s.add(Subscription(user_id=me["user"]["id"], created_at=now, plan="pro",
                           period="admin", status="active", amount_paise=0, currency="INR",
                           period_start=now, period_end=now + timedelta(days=30)))
        # an expired elite period does not count
        s.add(Subscription(user_id=me["user"]["id"], created_at=now, plan="elite",
                           period="admin", status="active", amount_paise=0, currency="INR",
                           period_start=now - timedelta(days=60), period_end=now - timedelta(days=1)))
    me = (await api.get("/api/v1/auth/me")).json()
    assert me["user"]["plan"] == "pro" and me["entitlements"]["order_books"] is True
    out = (await api.get("/api/v1/scanner/cross", params={"asset": "ALL"})).json()
    assert out["plan"] == "pro" and out["delayed_s"] == 0 and out["locked_assets"] == []
    assert len(out["rows"]) > 0
