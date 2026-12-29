"""Paid plans through Razorpay (orders + Checkout + signature check + webhook).

Flow: the browser asks for a checkout -> we create a Razorpay order (server to server, with the
key secret from env) and a `created` subscription row -> Razorpay Checkout takes the payment ->
the browser posts the returned ids + signature to /verify, and Razorpay also calls our webhook.
Either path activates the row exactly once. Amounts are integers in paise.

This is billing for access to the analytics site only: no trading, no exchange keys.
"""

import json
import uuid
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import plans
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import signature_ok
from app.core.timeutil import utc_now
from app.models.account import Subscription, User
from app.schemas import account as acs

log = get_logger(__name__)

PAID_EVENTS = ("payment.captured", "order.paid")


class BillingError(ValueError):
    """Shown to the user as is."""


class PaymentsDisabled(RuntimeError):
    pass


class BillingService:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], settings: Settings,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sessionmaker = sessionmaker
        self.s = settings
        self.transport = transport  # tests inject a fake Razorpay

    @property
    def monthly_inr(self) -> dict[str, int]:
        return {"pro": self.s.price_pro_monthly_inr, "elite": self.s.price_elite_monthly_inr}

    @property
    def payments_enabled(self) -> bool:
        return bool(self.s.razorpay_key_id and self.s.razorpay_key_secret)

    def pricing(self) -> acs.PricingOut:
        prices = [
            acs.PlanPriceOut(plan=plan, period=period,  # type: ignore[arg-type]
                             amount_inr=plans.price_paise(plan, period, self.monthly_inr) // 100,
                             days=plans.PERIOD_DAYS[period])
            for plan in ("pro", "elite") for period in ("monthly", "yearly")
        ]
        return acs.PricingOut(prices=prices, payments_enabled=self.payments_enabled,
                              plans_enforced=self.s.plans_enforced, free_delay_s=plans.FREE_DELAY_S,
                              free_assets=list(plans.FREE_ASSETS))

    # ---- checkout ----------------------------------------------------------------
    async def checkout(self, user: User, req: acs.CheckoutIn) -> acs.CheckoutOut:
        if not self.payments_enabled:
            raise PaymentsDisabled("payments are not set up on this server yet")
        amount = plans.price_paise(req.plan, req.period, self.monthly_inr)
        receipt = f"sub_{uuid.uuid4().hex[:20]}"
        async with httpx.AsyncClient(base_url=self.s.razorpay_base_url, transport=self.transport,
                                     timeout=15) as client:
            r = await client.post(
                "/v1/orders",
                auth=(self.s.razorpay_key_id or "", self.s.razorpay_key_secret or ""),
                json={"amount": amount, "currency": "INR", "receipt": receipt,
                      "notes": {"plan": req.plan, "period": req.period, "user_id": user.id}},
            )
        if r.status_code >= 400:
            log.warning("razorpay_order_failed", status=r.status_code, body=r.text[:300])
            raise BillingError("the payment provider refused to create the order; try again in a minute")
        order = r.json()
        async with self.sessionmaker() as session, session.begin():
            session.add(Subscription(user_id=user.id, created_at=utc_now(), plan=req.plan, period=req.period,
                                     status="created", amount_paise=amount, currency="INR",
                                     razorpay_order_id=order["id"]))
        log.info("checkout_created", user_id=user.id, plan=req.plan, period=req.period, amount_paise=amount)
        months = "1 month" if req.period == "monthly" else "12 months (10 charged)"
        return acs.CheckoutOut(key_id=self.s.razorpay_key_id or "", order_id=order["id"], amount_paise=amount,
                               currency="INR", plan=req.plan, period=req.period, email=user.email,
                               description=f"{req.plan.title()} plan · {months}")

    # ---- confirmation (browser) and webhook (Razorpay) -----------------------------
    async def verify(self, user: User, req: acs.PaymentVerifyIn) -> acs.SubscriptionOut:
        if not self.payments_enabled:
            raise PaymentsDisabled("payments are not set up on this server yet")
        message = f"{req.razorpay_order_id}|{req.razorpay_payment_id}"
        if not signature_ok(self.s.razorpay_key_secret or "", message, req.razorpay_signature):
            log.warning("razorpay_bad_signature", user_id=user.id)
            raise BillingError("payment could not be verified")
        sub = await self._activate(req.razorpay_order_id, req.razorpay_payment_id, user_id=user.id)
        return _sub_out(sub)

    async def webhook(self, body: bytes, signature: str | None) -> bool:
        """True when the event was valid (activated or already active); False when ignored."""
        secret = self.s.razorpay_webhook_secret
        if not secret or not signature or not signature_ok(secret, body.decode("utf-8", "replace"), signature):
            raise BillingError("bad webhook signature")
        event = json.loads(body)
        if event.get("event") not in PAID_EVENTS:
            return False
        payment = (event.get("payload", {}).get("payment") or {}).get("entity") or {}
        order_id, payment_id = payment.get("order_id"), payment.get("id")
        if not order_id or not payment_id:
            return False
        try:
            await self._activate(order_id, payment_id, amount_paise=payment.get("amount"))
        except BillingError as exc:
            log.warning("razorpay_webhook_ignored", order_id=order_id, reason=str(exc))
            return False
        return True

    async def _activate(self, order_id: str, payment_id: str, user_id: str | None = None,
                        amount_paise: int | None = None) -> Subscription:
        now = utc_now()
        async with self.sessionmaker() as session, session.begin():
            sub = await session.scalar(
                select(Subscription).where(Subscription.razorpay_order_id == order_id).with_for_update()
            )
            if sub is None or (user_id is not None and sub.user_id != user_id):
                raise BillingError("unknown order")
            if sub.status == "active":
                return sub  # the other path got here first
            if amount_paise is not None and int(amount_paise) != sub.amount_paise:
                raise BillingError("amount does not match the order")
            current_end = await session.scalar(
                select(Subscription.period_end).where(
                    Subscription.user_id == sub.user_id, Subscription.plan == sub.plan,
                    Subscription.status == "active", Subscription.period_end > now,
                ).order_by(Subscription.period_end.desc()).limit(1)
            )
            sub.period_start, sub.period_end = plans.next_period(now, current_end, plans.PERIOD_DAYS[sub.period])
            sub.status = "active"
            sub.razorpay_payment_id = payment_id
        log.info("subscription_activated", user_id=sub.user_id, plan=sub.plan, period=sub.period,
                 period_end=sub.period_end.isoformat())
        return sub

    # ---- history and admin -------------------------------------------------------
    async def subscriptions(self, user_id: str) -> list[acs.SubscriptionOut]:
        async with self.sessionmaker() as session:
            rows = (await session.scalars(
                select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")
                .order_by(Subscription.created_at.desc()).limit(50)
            )).all()
        return [_sub_out(r) for r in rows]

    async def grant(self, req: acs.GrantIn) -> acs.SubscriptionOut:
        """Admin: give a plan for N days without payment (support, trials, refunds)."""
        now = utc_now()
        async with self.sessionmaker() as session, session.begin():
            user = await session.scalar(select(User).where(User.email == req.email.strip().lower()))
            if user is None:
                raise BillingError("no account with that email")
            current_end = await session.scalar(
                select(Subscription.period_end).where(
                    Subscription.user_id == user.id, Subscription.plan == req.plan,
                    Subscription.status == "active", Subscription.period_end > now,
                ).order_by(Subscription.period_end.desc()).limit(1)
            )
            start, end = plans.next_period(now, current_end, req.days)
            sub = Subscription(user_id=user.id, created_at=now, plan=req.plan, period="admin", status="active",
                               amount_paise=0, currency="INR", period_start=start, period_end=end, note=req.note)
            session.add(sub)
        log.info("subscription_granted", user_id=user.id, plan=req.plan, days=req.days)
        return _sub_out(sub)


def _sub_out(s: Subscription) -> acs.SubscriptionOut:
    return acs.SubscriptionOut(
        id=s.id, created_at=s.created_at, plan=s.plan, period=s.period, status=s.status,
        amount_inr=Decimal(s.amount_paise) / 100, period_start=s.period_start, period_end=s.period_end,
        razorpay_payment_id=s.razorpay_payment_id, note=s.note,
    )

