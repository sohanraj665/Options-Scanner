"""Bridge between scans and the persistence tracker, and episode storage/query.

"Live" uses exactly the same numbers the Cross Scanner shows (views.cross_row), per venue:
    net > 0 after all fees, max executable qty >= one common lot, and no stale quote.
"""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.analytics.engine import ScanSnapshot
from app.analytics.persistence import Episode, Observation
from app.models.opportunity_episode import OpportunityEpisode
from app.schemas.scanner import CrossRow
from app.services.views import VenueContext, cross_row
from app.venues.registry import DataSource, venues_for_source

DIRECTIONS = ("buy_delta", "sell_delta")


def bybit_venue_codes() -> list[str]:
    return [v.code for v in venues_for_source(DataSource.BYBIT)]


def is_live(row: CrossRow) -> bool:
    return row.net > 0 and row.max_qty is not None and row.max_qty > 0 and "stale_quote" not in row.flags


def live_observations(
    snap: ScanSnapshot, now: datetime, stale_s: float, venue_codes: list[str] | None = None
) -> list[Observation]:
    ctxs = [VenueContext(c) for c in (venue_codes or bybit_venue_codes())]
    out: list[Observation] = []
    for pair in snap.pairs:
        for d in DIRECTIONS:
            gross = pair.gross(d)
            if gross is None or gross <= 0:  # net > 0 needs gross > 0: skip the fee maths
                continue
            for ctx in ctxs:
                if not ctx.supports(pair.underlying):
                    continue
                built = cross_row(ctx, pair, d, now, stale_s)
                if built is None:
                    continue
                r, _ = built
                if not is_live(r):
                    continue
                out.append(Observation(
                    venue_code=ctx.venue.code, pair_key=pair.key, direction=d, asset=pair.underlying,
                    expiry_date=pair.expiry_date, strike=pair.strike, option_type=pair.option_type,
                    net=r.net, gross=r.diff, net_at_qty=r.net_at_qty, max_qty=r.max_qty,
                    edge_to_risk=r.edge_to_risk, gap_hours=pair.settle_gap_hours,
                ))
    return out


# ------------------------------------------------------------------ storage
def _row(e: Episode) -> dict:
    return {
        "venue_code": e.venue_code, "pair_key": e.pair_key, "direction": e.direction, "asset": e.asset,
        "expiry_date": date.fromisoformat(e.expiry_date), "strike": e.strike, "option_type": e.option_type,
        "first_seen": e.first_seen, "last_seen": e.last_seen, "ended_at": e.ended_at,
        "end_reason": e.end_reason, "scans": e.scans, "open_net": e.open_net, "peak_net": e.peak_net,
        "last_net": e.last_net, "open_gross": e.open_gross, "peak_gross": e.peak_gross,
        "peak_net_at_qty": e.peak_net_at_qty, "open_max_qty": e.open_max_qty,
        "open_edge_to_risk": e.open_edge_to_risk, "gap_hours": e.gap_hours,
    }


async def save_episodes(engine: AsyncEngine, episodes: list[Episode]) -> int:
    rows = [_row(e) for e in episodes if e.ended_at is not None]
    if not rows:
        return 0
    async with engine.begin() as conn:
        for i in range(0, len(rows), 1000):
            await conn.execute(insert(OpportunityEpisode).values(rows[i : i + 1000]))
    return len(rows)


def _episode(r: OpportunityEpisode) -> Episode:
    return Episode(
        venue_code=r.venue_code, pair_key=r.pair_key, direction=r.direction, asset=r.asset,
        expiry_date=r.expiry_date.isoformat(), strike=r.strike, option_type=r.option_type,
        first_seen=r.first_seen, last_seen=r.last_seen, scans=r.scans,
        open_net=r.open_net, peak_net=r.peak_net, last_net=r.last_net,
        open_gross=r.open_gross, peak_gross=r.peak_gross, peak_net_at_qty=r.peak_net_at_qty,
        open_max_qty=r.open_max_qty, open_edge_to_risk=r.open_edge_to_risk, gap_hours=r.gap_hours,
        ended_at=r.ended_at, end_reason=r.end_reason,
    )


async def load_episodes(
    sessionmaker, venue_code: str, since: datetime, asset: str = "ALL", limit: int = 200_000
) -> list[Episode]:
    stmt = select(OpportunityEpisode).where(
        OpportunityEpisode.venue_code == venue_code, OpportunityEpisode.first_seen >= since
    )
    if asset != "ALL":
        stmt = stmt.where(OpportunityEpisode.asset == asset)
    stmt = stmt.order_by(OpportunityEpisode.first_seen.desc()).limit(limit)
    async with sessionmaker() as session:
        return [_episode(r) for r in (await session.execute(stmt)).scalars()]
