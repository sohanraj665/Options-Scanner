"""Plans, prices and what each plan unlocks (pure).

Free:  scanners delayed by FREE_DELAY_S and BTC only; paper trading with Cross Scanner pairs.
Pro:   live scanners, every asset, live order books, single-leg paper orders, all-in costs.
Elite: Pro + alerts (Telegram and in-app).

With plan enforcement switched off (PLANS_ENFORCED=false) visitors get Pro features and signed-in
users Elite (alerts always need an account, to know where to send them).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

Plan = Literal["free", "pro", "elite"]
Period = Literal["monthly", "yearly"]
PLAN_ORDER: dict[str, int] = {"free": 0, "pro": 1, "elite": 2}
FREE_DELAY_S = 60.0
FREE_ASSETS = ("BTC",)
PERIOD_DAYS = {"monthly": 30, "yearly": 365}
YEARLY_MONTHS_CHARGED = 10  # a year costs 10 months


@dataclass(frozen=True, slots=True)
class Entitlements:
    plan: Plan
    scanner_delay_s: float
    assets: tuple[str, ...] | None  # None = every asset
    order_books: bool
    alerts: bool
    max_alert_rules: int

    def allows_asset(self, asset: str) -> bool:
        return self.assets is None or asset in self.assets


def entitlements(plan: str, enforced: bool, signed_in: bool = False) -> Entitlements:
    if not enforced:
        plan = "elite" if signed_in else "pro"
    if plan == "elite":
        return Entitlements("elite", 0.0, None, True, True, 20)
    if plan == "pro":
        return Entitlements("pro", 0.0, None, True, False, 0)
    return Entitlements("free", FREE_DELAY_S, FREE_ASSETS, False, False, 0)


def price_paise(plan: str, period: str, monthly_inr: dict[str, int]) -> int:
    """Price of one period in paise (Razorpay amounts are in the smallest currency unit)."""
    if plan not in ("pro", "elite") or period not in PERIOD_DAYS:
        raise ValueError("unknown plan or period")
    months = 1 if period == "monthly" else YEARLY_MONTHS_CHARGED
    return monthly_inr[plan] * months * 100


def needs(plan_needed: Plan, feature: str) -> str:
    """Error detail the frontend recognises (402): 'upgrade_required:<plan>: <feature>'."""
    return f"upgrade_required:{plan_needed}: {feature} is part of the {plan_needed.title()} plan"


def next_period(now: datetime, current_end: datetime | None, period_days: int) -> tuple[datetime, datetime]:
    """A renewal starts when the current period of the same plan ends (never in the past)."""
    start = max(now, current_end) if current_end else now
    return start, start + timedelta(days=period_days)
