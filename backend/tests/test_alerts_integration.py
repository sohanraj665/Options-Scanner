"""Alert rules, Telegram linking and per-scan evaluation against the real database.

Telegram is a fake transport (no network). Run with:  RUN_INTEGRATION=1 uv run pytest -m integration
"""

import json
import os
import uuid
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete, select

from app.analytics.persistence import EpisodeTracker
from app.core.timeutil import utc_now
from app.db.session import create_engine, create_sessionmaker
from app.models.account import AlertEvent, Subscription, User
from app.schemas.account import AlertRuleIn
from app.services.alerts import AlertError, AlertService
from app.services.auth import AuthService
from app.services.telegram import TelegramClient
from tests.factories import NOW
from tests.test_integration import _real_settings
from tests.test_market_api import _snapshot

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1"),
]


class FakeTelegram(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        assert "/botTEST-TOKEN/" in request.url.path
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"username": "arb_test_bot"}})
        if method == "sendMessage":
            self.sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {}})
        return httpx.Response(200, json={"ok": True, "result": []})


@pytest.fixture
async def env():
    settings = _real_settings().model_copy(update=dict(plans_enforced=True, alerts_enabled=True,
                                                       stale_quote_seconds=10**9))
    engine = create_engine(settings.database_url)
    sm = create_sessionmaker(engine)
    fake = FakeTelegram()
    auth = AuthService(sm, plans_enforced=True)
    snap = _snapshot()
    svc = AlertService(sm, settings, auth, ingestion=SimpleNamespace(snapshot=snap, tracker=EpisodeTracker()),
                       telegram=TelegramClient("TEST-TOKEN", "https://tg.invalid", transport=fake))
    user = User(id=str(uuid.uuid4()), email=f"alert-{uuid.uuid4().hex[:8]}@example.test", password_hash="-",
                created_at=utc_now(), is_admin=False)
    async with sm() as s, s.begin():
        s.add(user)
    yield svc, user, fake, snap, sm
    await svc.telegram.close()
    async with engine.begin() as conn:
        await conn.execute(delete(User).where(User.id == user.id))
    await engine.dispose()


async def _make_elite(sm, user_id: str) -> None:
    now = utc_now()
    async with sm() as s, s.begin():
        s.add(Subscription(user_id=user_id, created_at=now, plan="elite", period="admin", status="active",
                           amount_paise=0, currency="INR", period_start=now, period_end=now + timedelta(days=1)))


async def test_rules_need_elite_and_respect_the_limit(env):
    svc, user, *_ , sm = env
    with pytest.raises(AlertError, match="upgrade_required:elite"):
        await svc.create_rule(user, "pro", AlertRuleIn(name="x"))
    rule = await svc.create_rule(user, "elite", AlertRuleIn(name="BTC puts", asset="BTC", option_type="P"))
    assert rule.asset == "BTC" and rule.cooldown_min == 30
    upd = await svc.update_rule(user, "elite", rule.id, AlertRuleIn(name="renamed", min_roi_pct=5))
    assert upd.name == "renamed" and upd.min_roi_pct == 5
    for i in range(19):
        await svc.create_rule(user, "elite", AlertRuleIn(name=f"r{i}"))
    with pytest.raises(AlertError, match="up to 20"):
        await svc.create_rule(user, "elite", AlertRuleIn(name="one too many"))
    await svc.delete_rule(user, rule.id)
    out = await svc.overview(user, "elite")
    assert len(out.rules) == 19 and out.can_use and out.max_rules == 20


async def test_telegram_link_flow(env):
    svc, user, fake, *_ = env
    out = await svc.overview(user, "elite")
    assert out.telegram.enabled and not out.telegram.linked
    assert out.telegram.link_url.startswith("https://t.me/arb_test_bot?start=")
    code = out.telegram.link_url.split("start=", 1)[1]
    assert (await svc.overview(user, "elite")).telegram.link_url.endswith(code)  # stable until used

    await svc.handle_update({"update_id": 1, "message": {"text": "/start wrong", "chat": {"id": 42}}})
    assert not (await svc.overview(user, "elite")).telegram.linked
    await svc.handle_update({"update_id": 2, "message": {"text": f"/start {code}", "chat": {"id": 4242}}})
    assert (await svc.overview(user, "elite")).telegram.linked
    assert fake.sent[-1]["chat_id"] == "4242" and fake.sent[-1]["text"].startswith("Linked")
    await svc.send_test(user)
    assert "working" in fake.sent[-1]["text"]
    await svc.handle_update({"update_id": 3, "message": {"text": "/stop", "chat": {"id": 4242}}})
    assert not (await svc.overview(user, "elite")).telegram.linked


async def test_evaluate_sends_once_per_cooldown_and_only_to_elite(env):
    svc, user, fake, snap, sm = env
    await svc.create_rule(user, "elite", AlertRuleIn(name="Any edge", min_roi_pct=0))
    async with sm() as s, s.begin():
        (await s.get(User, user.id)).telegram_chat_id = "777"

    assert await svc.evaluate(snap, NOW) == 0  # no Elite plan yet: nothing fires
    await _make_elite(sm, user.id)
    n = await svc.evaluate(snap, NOW)
    assert n >= 1
    msgs = [m for m in fake.sent if m["chat_id"] == "777"]
    assert len(msgs) == n and "Any edge" in msgs[0]["text"] and "return on capital" in msgs[0]["text"]
    async with sm() as s:
        events = (await s.scalars(select(AlertEvent).where(AlertEvent.user_id == user.id))).all()
    assert len(events) == n and all(e.channel == "telegram" and e.delivered for e in events)

    assert await svc.evaluate(snap, NOW + timedelta(minutes=5)) == 0  # cooldown
    assert await svc.evaluate(snap, NOW + timedelta(minutes=31)) == n  # cooled down
