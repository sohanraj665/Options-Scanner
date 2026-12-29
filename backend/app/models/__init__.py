"""Import every model here so Alembic autogenerate sees the full metadata."""

from app.db.base import Base
from app.models.account import AlertEvent, AlertRule, Subscription, User, UserSession
from app.models.instrument import Instrument
from app.models.market_snapshot import MarketSnapshot
from app.models.opportunity_episode import OpportunityEpisode
from app.models.paper import PaperAccount, PaperLeg, PaperOrder, PaperTrade
from app.models.venue import Venue

__all__ = [
    "AlertEvent", "AlertRule", "Base", "Instrument", "MarketSnapshot", "OpportunityEpisode", "PaperAccount",
    "PaperLeg", "PaperOrder", "PaperTrade", "Subscription", "User", "UserSession", "Venue",
]
