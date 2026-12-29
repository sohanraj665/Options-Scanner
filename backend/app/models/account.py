"""Users, login sessions, paid plans and alert rules (Phase 5).

Passwords are stored only as scrypt hashes and session tokens only as SHA-256 hashes
(app.core.security). Payments go through Razorpay; this table keeps what was bought and until when.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PRICE, Base, UtcDateTime


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)  # stored lower-case
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now(), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false", default=False)
    # The browser paper wallet this user owns (so it follows them to any device after login).
    paper_account_id: Mapped[str | None] = mapped_column(
        ForeignKey("paper_accounts.id", ondelete="SET NULL"), nullable=True
    )
    telegram_chat_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    telegram_link_code: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (Index("ix_user_sessions_user", "user_id"),)

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 hex of the cookie token
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class Subscription(Base):
    """One paid period (a Razorpay order). Access runs until period_end once status is 'active'."""

    __tablename__ = "subscriptions"
    __table_args__ = (Index("ix_subscriptions_user", "user_id", "period_end"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    plan: Mapped[str] = mapped_column(String(16), nullable=False)  # pro | elite
    period: Mapped[str] = mapped_column(String(16), nullable=False)  # monthly | yearly | admin
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # created | active | failed
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, server_default="INR", default="INR")
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (Index("ix_alert_rules_user", "user_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)  # the Bybit-backed venue compared
    asset: Mapped[str] = mapped_column(String(8), nullable=False)  # ALL | BTC | ETH | XAUT
    option_type: Mapped[str] = mapped_column(String(4), nullable=False, default="ALL")  # ALL | C | P
    min_roi_pct: Mapped[float] = mapped_column(nullable=False)
    min_net_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)  # net profit at max size
    min_qty: Mapped[Decimal] = mapped_column(PRICE, nullable=False)  # max executable size, underlying
    min_live_s: Mapped[int] = mapped_column(Integer, nullable=False)  # continuously live for at least
    max_days: Mapped[int | None] = mapped_column(Integer, nullable=True)  # only expiries within N days
    cooldown_min: Mapped[int] = mapped_column(Integer, nullable=False)  # same opportunity not re-sent sooner
    last_fired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        Index("ix_alert_events_user", "user_id", "fired_at"),
        Index("ix_alert_events_rule_key", "rule_id", "pair_key", "direction", "fired_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    fired_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    pair_key: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    roi_pct: Mapped[float | None] = mapped_column(nullable=True)
    net_usdt: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)  # telegram | in_app
    delivered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
