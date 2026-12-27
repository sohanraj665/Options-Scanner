"""Import every model here so Alembic autogenerate sees the full metadata."""

from app.db.base import Base
from app.models.instrument import Instrument
from app.models.market_snapshot import MarketSnapshot
from app.models.opportunity_episode import OpportunityEpisode
from app.models.paper import PaperAccount, PaperLeg, PaperTrade
from app.models.venue import Venue

__all__ = [
    "Base", "Instrument", "MarketSnapshot", "OpportunityEpisode", "PaperAccount", "PaperLeg", "PaperTrade",
    "Venue",
]
