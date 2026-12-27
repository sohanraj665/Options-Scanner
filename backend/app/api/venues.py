from fastapi import APIRouter

from app.schemas.venue import VenueOut
from app.venues.registry import DataSource, active_venues, primary_venue_for_source

router = APIRouter(prefix="/api/v1/venues", tags=["venues"])


@router.get("", response_model=list[VenueOut])
async def list_venues() -> list[VenueOut]:
    return [VenueOut.from_profile(v) for v in active_venues()]


@router.get("/primary/{data_source}", response_model=VenueOut)
async def primary_venue(data_source: DataSource) -> VenueOut:
    return VenueOut.from_profile(primary_venue_for_source(data_source))
