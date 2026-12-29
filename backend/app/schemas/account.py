"""Accounts, plans, payments and alerts (Phase 5) API schemas."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import MIN_PASSWORD_LEN
from app.schemas.scanner import Num

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=200)
    # the browser's current paper wallet, linked to the account if nobody owns it yet
    paper_account_id: str | None = Field(default=None, max_length=36)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("enter a valid email address")
        return v


class LoginIn(Credentials):
    password: str = Field(min_length=1, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=200)


class EntitlementsOut(BaseModel):
    plan: Literal["free", "pro", "elite"]
    scanner_delay_s: float
    assets: list[str] | None
    order_books: bool
    alerts: bool
    max_alert_rules: int


class UserOut(BaseModel):
    id: str
    email: str
    created_at: datetime
    is_admin: bool
    plan: Literal["free", "pro", "elite"]  # what was paid for (or granted), before enforcement
    plan_until: datetime | None
    paper_account_id: str | None
    telegram_linked: bool


class MeOut(BaseModel):
    user: UserOut | None
    entitlements: EntitlementsOut
    plans_enforced: bool


# ------------------------------------------------------------------ billing
class PlanPriceOut(BaseModel):
    plan: Literal["pro", "elite"]
    period: Literal["monthly", "yearly"]
    amount_inr: int
    days: int


class PricingOut(BaseModel):
    currency: str = "INR"
    prices: list[PlanPriceOut]
    payments_enabled: bool
    plans_enforced: bool
    free_delay_s: float
    free_assets: list[str]


class CheckoutIn(BaseModel):
    plan: Literal["pro", "elite"]
    period: Literal["monthly", "yearly"]


class CheckoutOut(BaseModel):
    """What Razorpay Checkout needs in the browser (the key id is public by design)."""

    key_id: str
    order_id: str
    amount_paise: int
    currency: str
    plan: str
    period: str
    email: str
    description: str


class PaymentVerifyIn(BaseModel):
    razorpay_order_id: str = Field(max_length=64)
    razorpay_payment_id: str = Field(max_length=64)
    razorpay_signature: str = Field(max_length=128)


class SubscriptionOut(BaseModel):
    id: int
    created_at: datetime
    plan: str
    period: str
    status: str
    amount_inr: Num
    period_start: datetime | None
    period_end: datetime | None
    razorpay_payment_id: str | None
    note: str | None


class GrantIn(BaseModel):
    email: str = Field(max_length=254)
    plan: Literal["pro", "elite"]
    days: int = Field(ge=1, le=3660)
    note: str | None = Field(default=None, max_length=200)


# ------------------------------------------------------------------ alerts
class AlertRuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    venue_code: Literal["coinswitch", "shark_exchange", "coindcx"] = "coinswitch"
    asset: Literal["ALL", "BTC", "ETH", "XAUT"] = "ALL"
    option_type: Literal["ALL", "C", "P"] = "ALL"
    min_roi_pct: float = Field(1.0, ge=0, le=10000)
    min_net_usdt: Decimal = Field(Decimal("0"), ge=0)
    min_qty: Decimal = Field(Decimal("0"), ge=0)
    min_live_s: int = Field(0, ge=0, le=86400)
    max_days: int | None = Field(default=None, ge=0, le=400)
    cooldown_min: int = Field(30, ge=1, le=10080)


class AlertRuleOut(AlertRuleIn):
    id: int
    created_at: datetime
    last_fired_at: datetime | None


class AlertEventOut(BaseModel):
    id: int
    rule_id: int
    rule_name: str | None
    fired_at: datetime
    pair_key: str
    direction: str
    roi_pct: float | None
    net_usdt: Num | None
    message: str
    channel: str
    delivered: bool
    error: str | None


class TelegramOut(BaseModel):
    enabled: bool  # the server has a bot token
    linked: bool
    bot_username: str | None
    link_url: str | None  # https://t.me/<bot>?start=<code>, while not linked


class AlertsOut(BaseModel):
    rules: list[AlertRuleOut]
    events: list[AlertEventOut]
    telegram: TelegramOut
    can_use: bool  # Elite (or plans not enforced) and signed in
    max_rules: int
