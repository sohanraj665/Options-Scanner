"""Razorpay billing end to end against the real database, with a fake Razorpay (no network).

Run with:  RUN_INTEGRATION=1 uv run pytest -m integration   (needs `alembic upgrade head`)
"""

import json
import os
import uuid

import httpx
import pytest
from sqlalchemy import delete, select

from app.core.security import hash_password, hmac_sha256_hex
from app.core.timeutil import utc_now
from app.db.session import create_engine, create_sessionmaker
from app.models.account import Subscription, User
from app.schemas.account import CheckoutIn, GrantIn, PaymentVerifyIn
from app.services.auth import AuthService
from app.services.billing import BillingError, BillingService, PaymentsDisabled
from tests.test_integration import _real_settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1"),
]

KEY_ID, KEY_SECRET, HOOK_SECRET = "rzp_test_fake", "fake-key-secret", "fake-hook-secret"


class FakeRazorpay(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.path == "/v1/orders"
        body = json.loads(request.content)
        return httpx.Response(200, json={"id": f"order_{uuid.uuid4().hex[:14]}", "amount": body["amount"],
                                         "currency": "INR", "status": "created"})


@pytest.fixture
async def env():
    settings = _real_settings().model_copy(update=dict(
        razorpay_key_id=KEY_ID, razorpay_key_secret=KEY_SECRET, razorpay_webhook_secret=HOOK_SECRET,
        plans_enforced=True,
    ))
    engine = create_engine(settings.database_url)
    sm = create_sessionmaker(engine)
    fake = FakeRazorpay()
    billing = BillingService(sm, settings, transport=fake)
    auth = AuthService(sm, plans_enforced=True)
    user = User(id=str(uuid.uuid4()), email=f"bill-{uuid.uuid4().hex[:8]}@example.test",
                password_hash=hash_password("whatever1"), created_at=utc_now(), is_admin=False)
    async with sm() as s, s.begin():
        s.add(user)
    yield billing, auth, user, fake, settings
    async with engine.begin() as conn:
        await conn.execute(delete(User).where(User.id == user.id))
    await engine.dispose()


def _verify_in(order_id: str, payment_id: str, secret: str = KEY_SECRET) -> PaymentVerifyIn:
    return PaymentVerifyIn(razorpay_order_id=order_id, razorpay_payment_id=payment_id,
                           razorpay_signature=hmac_sha256_hex(secret, f"{order_id}|{payment_id}"))


async def test_checkout_verify_and_renewal_stacks(env):
    billing, auth, user, fake, _ = env
    out = await billing.checkout(user, CheckoutIn(plan="pro", period="monthly"))
    assert out.amount_paise == 119_900 and out.key_id == KEY_ID and out.email == user.email
    sent = fake.requests[0]
    assert sent.headers["authorization"].startswith("Basic ")
    assert json.loads(sent.content)["amount"] == 119_900
    assert (await auth.plan_of(user.id))[0] == "free"  # created, not paid yet

    with pytest.raises(BillingError):
        await billing.verify(user, _verify_in(out.order_id, "pay_1", secret="wrong"))
    sub = await billing.verify(user, _verify_in(out.order_id, "pay_1"))
    assert sub.status == "active" and sub.amount_inr == 1199
    assert (sub.period_end - sub.period_start).days == 30
    plan, until = await auth.plan_of(user.id)
    assert plan == "pro" and until == sub.period_end

    again = await billing.verify(user, _verify_in(out.order_id, "pay_1"))  # idempotent
    assert again.period_end == sub.period_end

    year = await billing.checkout(user, CheckoutIn(plan="pro", period="yearly"))
    assert year.amount_paise == 1_199_000
    sub2 = await billing.verify(user, _verify_in(year.order_id, "pay_2"))
    assert sub2.period_start == sub.period_end  # renewal starts when the current month ends
    assert (sub2.period_end - sub2.period_start).days == 365
    assert len(await billing.subscriptions(user.id)) == 2


async def test_webhook_activates_once_and_checks_amount(env):
    billing, auth, user, _, _ = env
    out = await billing.checkout(user, CheckoutIn(plan="elite", period="monthly"))

    def event(amount: int) -> bytes:
        return json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
            "id": "pay_w1", "order_id": out.order_id, "amount": amount, "status": "captured"}}}}).encode()

    with pytest.raises(BillingError):
        await billing.webhook(event(399_900), "bad-signature")
    wrong = event(100)
    assert await billing.webhook(wrong, hmac_sha256_hex(HOOK_SECRET, wrong.decode())) is False
    body = event(399_900)
    assert await billing.webhook(body, hmac_sha256_hex(HOOK_SECRET, body.decode())) is True
    assert (await auth.plan_of(user.id))[0] == "elite"
    assert await billing.webhook(body, hmac_sha256_hex(HOOK_SECRET, body.decode())) is True  # repeat is fine
    ignored = json.dumps({"event": "refund.created", "payload": {}}).encode()
    assert await billing.webhook(ignored, hmac_sha256_hex(HOOK_SECRET, ignored.decode())) is False


async def test_other_users_order_cannot_be_claimed(env):
    billing, _, user, _, _ = env
    out = await billing.checkout(user, CheckoutIn(plan="pro", period="monthly"))
    stranger = User(id=str(uuid.uuid4()), email="x@example.test", password_hash="-", created_at=user.created_at)
    with pytest.raises(BillingError):
        await billing.verify(stranger, _verify_in(out.order_id, "pay_x"))
    async with billing.sessionmaker() as s:
        row = await s.scalar(select(Subscription).where(Subscription.razorpay_order_id == out.order_id))
    assert row.status == "created"


async def test_grant_and_disabled_payments(env):
    billing, auth, user, _, settings = env
    sub = await billing.grant(GrantIn(email=user.email.upper(), plan="elite", days=7, note="trial"))
    assert sub.period == "admin" and sub.amount_inr == 0 and (sub.period_end - sub.period_start).days == 7
    assert (await auth.plan_of(user.id))[0] == "elite"
    with pytest.raises(BillingError):
        await billing.grant(GrantIn(email="nobody@example.test", plan="pro", days=1))

    off = BillingService(billing.sessionmaker, settings.model_copy(update=dict(razorpay_key_secret=None)))
    assert off.pricing().payments_enabled is False
    assert [p.amount_inr for p in off.pricing().prices] == [1199, 11990, 3999, 39990]
    with pytest.raises(PaymentsDisabled):
        await off.checkout(user, CheckoutIn(plan="pro", period="monthly"))
