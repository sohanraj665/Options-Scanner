"""Paper trading storage (simulated trades only; see app.analytics.paper)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Date, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PRICE, Base, UtcDateTime


class PaperAccount(Base):
    """One anonymous paper account per browser. The id is a random UUID the browser keeps."""

    __tablename__ = "paper_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now(), nullable=False)
    reset_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now(), nullable=False)
    resets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    starting_inr: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    cash_inr: Mapped[Decimal] = mapped_column(PRICE, nullable=False)


class PaperTrade(Base):
    """A Cross Scanner pair traded in one direction: one long leg and one short leg."""

    __tablename__ = "paper_trades"
    __table_args__ = (Index("ix_paper_trades_account_opened", "account_id", "opened_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("paper_accounts.id", ondelete="CASCADE"), nullable=False
    )
    opened_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # open | closed
    close_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)  # manual | settled | mixed
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)
    pair_key: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    asset: Mapped[str] = mapped_column(String(16), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    strike: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    option_type: Mapped[str] = mapped_column(String(1), nullable=False)
    qty: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    # What the scanner promised when the trade was opened.
    expected_gross_unit: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    expected_net_unit: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    expected_net_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    expected_inr: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    gap_hours: Mapped[float] = mapped_column(Float, nullable=False)
    gap_risk_1sigma: Mapped[float | None] = mapped_column(Float, nullable=True)
    realized_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    realized_inr: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)


class PaperLeg(Base):
    __tablename__ = "paper_legs"
    __table_args__ = (
        Index("ix_paper_legs_trade", "trade_id"),
        Index("ix_paper_legs_status_expiry", "status", "expiry"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("paper_trades.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)  # long | short
    underlying: Mapped[str] = mapped_column(String(16), nullable=False)
    strike: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    option_type: Mapped[str] = mapped_column(String(1), nullable=False)
    expiry: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    is_daily: Mapped[bool] = mapped_column(Boolean, nullable=False)
    delivery_fee_rate: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    qty: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # open | closed | settled
    fx_kind: Mapped[str] = mapped_column(String(8), nullable=False)

    entry_price: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_fee_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_cash_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_fx: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_cash_inr: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_index: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    margin_inr: Mapped[Decimal] = mapped_column(PRICE, nullable=False)

    exit_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    exit_price: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)  # price, or settlement value V
    exit_fee_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_cash_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_fx: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_cash_inr: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_index: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    settle_method: Mapped[str | None] = mapped_column(String(16), nullable=True)  # official | index_twap | index_last
