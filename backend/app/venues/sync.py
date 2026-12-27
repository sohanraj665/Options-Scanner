"""Upsert the code-defined venue registry into the `venues` table."""

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models.venue import Venue
from app.venues.registry import VENUES


async def sync_venues(engine: AsyncEngine) -> int:
    rows = [
        {
            "code": v.code,
            "display_name": v.display_name,
            "data_source": v.data_source.value,
            "source_confidence": v.source_confidence.value,
            "option_underlyings": list(v.option_underlyings),
            "evidence_doc": v.evidence_doc,
            "note": v.note,
            "is_active": v.is_active,
        }
        for v in VENUES
    ]
    stmt = insert(Venue).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Venue.code],
        set_={
            **{c: stmt.excluded[c] for c in rows[0] if c != "code"},
            "updated_at": func.now(),
        },
    )
    async with engine.begin() as conn:
        await conn.execute(stmt)
    return len(rows)
