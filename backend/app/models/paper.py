"""Paper trading storage (simulated trades only; see app.analytics.paper). Amounts in USDT/USD."""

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
    starting_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    cash_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)


class PaperTrade(Base):
    """A Cross Scanner pair in one direction (two legs) or a single leg on one venue."""

    __tablename__ = "paper_trades"
    __table_args__ = (Index("ix_paper_trades_account_opened", "account_id", "opened_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("paper_accounts.id", ondelete="CASCADE"), nullable=False
    )
    opened_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # open | closed
    kind: Mapped[str] = mapped_column(String(8), nullable=False, server_default="pair")  # pair | single
    close_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)  # manual | settled | mixed
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)  # single: the leg's venue
    pair_key: Mapped[str] = mapped_column(String(64), nullable=False)  # contract key asset|expiry|strike|type
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # buy_delta | sell_delta | buy | sell
    asset: Mapped[str] = mapped_column(String(16), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    strike: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    option_type: Mapped[str] = mapped_column(String(1), nullable=False)
    qty: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    # What the scanner promised when the trade was opened (pairs only).
    expected_gross_unit: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    expected_net_unit: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    expected_net_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    expected_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)  # held to expiry, estimate
    gap_hours: Mapped[float] = mapped_column(Float, nullable=False)
    gap_risk_1sigma: Mapped[float | None] = mapped_column(Float, nullable=True)
    realized_usdt: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)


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

    entry_price: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_fee_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_cash_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_index: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    margin_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    # |average fill - best price| x qty (order-book fills); 0 for top-of-book and resting limit fills
    entry_slippage_usd: Mapped[Decimal] = mapped_column(PRICE, nullable=False, server_default="0", default=0)
    exit_slippage_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    leverage: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)  # short single legs: effective leverage

    exit_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    exit_price: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)  # price, or settlement value V
    exit_fee_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_cash_usd: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    exit_index: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    settle_method: Mapped[str | None] = mapped_column(String(16), nullable=True)  # official | index_twap | index_last


class PaperOrder(Base):
    """A pending single-leg limit order: waits until the live book reaches its price, or is cancelled.

    `reserved_usdt` is set aside from the wallet while pending (what the fill would tie up at the
    limit price), so pending orders can never spend more than the balance.
    """

    __tablename__ = "paper_orders"
    __table_args__ = (
        Index("ix_paper_orders_account_created", "account_id", "created_at"),
        Index("ix_paper_orders_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("paper_accounts.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # pending | filled | cancelled | expired
    contract_key: Mapped[str] = mapped_column(String(64), nullable=False)
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)  # buy | sell
    qty: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    limit_price: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    leverage: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)  # sell orders: requested (None = max)
    expiry: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    reserved_usdt: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    trade_id: Mapped[int | None] = mapped_column(
        ForeignKey("paper_trades.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
