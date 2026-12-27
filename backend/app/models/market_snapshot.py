from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PRICE, Base, UtcDateTime


class MarketSnapshot(Base):
    """Top-of-book + mark/IV/greeks for one instrument at one UTC time.

    Becomes a TimescaleDB hypertable (partitioned on `time`) when the extension is
    available; otherwise it is a plain PostgreSQL table.
    """

    __tablename__ = "market_snapshots"
    __table_args__ = (Index("ix_market_snapshots_instrument_time", "instrument_id", "time"),)

    time: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True
    )

    best_bid: Mapped[Decimal | None] = mapped_column(PRICE)
    best_bid_size: Mapped[Decimal | None] = mapped_column(PRICE)
    best_ask: Mapped[Decimal | None] = mapped_column(PRICE)
    best_ask_size: Mapped[Decimal | None] = mapped_column(PRICE)
    mark_price: Mapped[Decimal | None] = mapped_column(PRICE)
    index_price: Mapped[Decimal | None] = mapped_column(PRICE)
    underlying_price: Mapped[Decimal | None] = mapped_column(PRICE)

    bid_iv: Mapped[Decimal | None] = mapped_column(PRICE)
    ask_iv: Mapped[Decimal | None] = mapped_column(PRICE)
    mark_iv: Mapped[Decimal | None] = mapped_column(PRICE)
    delta: Mapped[Decimal | None] = mapped_column(PRICE)
    gamma: Mapped[Decimal | None] = mapped_column(PRICE)
    vega: Mapped[Decimal | None] = mapped_column(PRICE)
    theta: Mapped[Decimal | None] = mapped_column(PRICE)
    rho: Mapped[Decimal | None] = mapped_column(PRICE)
