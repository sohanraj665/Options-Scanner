from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PRICE, Base, TimestampMixin, UtcDateTime


class Instrument(TimestampMixin, Base):
    """A tradable contract as listed by a *data source* (bybit, delta_india).

    Instruments belong to the data source, not to a display venue: several venues
    (CoinSwitch, Shark Exchange, CoinDCX) can map onto the same Bybit instrument.
    """

    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint("data_source", "source_symbol", name="uq_instruments_source_symbol"),
        CheckConstraint("kind IN ('option', 'perpetual', 'future')", name="kind_valid"),
        CheckConstraint(
            "(kind = 'option' AND option_type IN ('C', 'P') AND strike IS NOT NULL "
            "AND expiry IS NOT NULL) OR (kind <> 'option' AND option_type IS NULL)",
            name="option_fields",
        ),
        Index("ix_instruments_chain", "data_source", "underlying", "expiry"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False)
    source_symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    underlying: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    option_type: Mapped[str | None] = mapped_column(String(1), nullable=True)
    strike: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    expiry: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    contract_size: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    settle_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
