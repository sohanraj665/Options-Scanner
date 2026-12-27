from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Date, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PRICE, Base, UtcDateTime


class OpportunityEpisode(Base):
    """One continuous period in which a cross-venue opportunity was live (see app.analytics.persistence).

    Durations have scan resolution: lower bound = last_seen - first_seen, upper bound =
    ended_at - first_seen. end_reason 'data_gap' / 'shutdown' rows are censored.
    """

    __tablename__ = "opportunity_episodes"
    __table_args__ = (
        Index("ix_opportunity_episodes_first_seen", "first_seen"),
        Index("ix_opportunity_episodes_venue_first_seen", "venue_code", "first_seen"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    venue_code: Mapped[str] = mapped_column(String(32), nullable=False)
    pair_key: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    asset: Mapped[str] = mapped_column(String(16), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    strike: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    option_type: Mapped[str] = mapped_column(String(1), nullable=False)
    first_seen: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    last_seen: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    ended_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    end_reason: Mapped[str] = mapped_column(String(16), nullable=False)
    scans: Mapped[int] = mapped_column(Integer, nullable=False)
    open_net: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    peak_net: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    last_net: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    open_gross: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    peak_gross: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    peak_net_at_qty: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    open_max_qty: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    open_edge_to_risk: Mapped[float | None] = mapped_column(Float, nullable=True)
    gap_hours: Mapped[float] = mapped_column(Float, nullable=False)
