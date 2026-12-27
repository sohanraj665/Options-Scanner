from sqlalchemy import Boolean, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Venue(TimestampMixin, Base):
    """A venue shown to the user. Synced from app.venues.registry at startup."""

    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source_confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    option_underlyings: Mapped[list[str]] = mapped_column(ARRAY(String(16)), nullable=False)
    evidence_doc: Mapped[str] = mapped_column(String(255), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
