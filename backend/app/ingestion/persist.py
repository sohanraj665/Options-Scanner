"""Persistence: instrument upserts and periodic market snapshots (TimescaleDB hypertable)."""

from datetime import datetime

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.adapters.base import NormalizedInstrument, NormalizedTicker
from app.models.instrument import Instrument
from app.models.market_snapshot import MarketSnapshot

Key = tuple[str, str]
CHUNK = 1000


async def upsert_instruments(
    engine: AsyncEngine, instruments: list[NormalizedInstrument]
) -> dict[Key, int]:
    ids: dict[Key, int] = {}
    async with engine.begin() as conn:
        for i in range(0, len(instruments), CHUNK):
            rows = [
                {
                    "data_source": x.data_source.value,
                    "source_symbol": x.source_symbol,
                    "underlying": x.underlying,
                    "kind": x.kind,
                    "option_type": x.option_type,
                    "strike": x.strike,
                    "expiry": x.expiry,
                    "contract_size": x.contract_size,
                    "quote_currency": x.quote_currency,
                    "settle_currency": x.settle_currency,
                    "is_active": True,
                }
                for x in instruments[i : i + CHUNK]
            ]
            stmt = insert(Instrument).values(rows)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_instruments_source_symbol",
                set_={"is_active": True, "updated_at": func.now(), "expiry": stmt.excluded.expiry},
            ).returning(Instrument.id, Instrument.data_source, Instrument.source_symbol)
            for row in await conn.execute(stmt):
                ids[(row.data_source, row.source_symbol)] = row.id
    return ids


async def delete_snapshots_before(engine: AsyncEngine, cutoff: datetime) -> int:
    async with engine.begin() as conn:
        result = await conn.execute(delete(MarketSnapshot).where(MarketSnapshot.time < cutoff))
    return result.rowcount or 0


async def insert_snapshots(
    engine: AsyncEngine,
    when: datetime,
    tickers: dict[Key, NormalizedTicker],
    instrument_ids: dict[Key, int],
) -> int:
    rows = []
    for key, t in tickers.items():
        iid = instrument_ids.get(key)
        if iid is None:
            continue
        rows.append({
            "time": when,
            "instrument_id": iid,
            "best_bid": t.best_bid,
            "best_bid_size": t.best_bid_size,
            "best_ask": t.best_ask,
            "best_ask_size": t.best_ask_size,
            "mark_price": t.mark_price,
            "index_price": t.index_price,
            "underlying_price": t.underlying_price,
            "bid_iv": t.bid_iv,
            "ask_iv": t.ask_iv,
            "mark_iv": t.mark_iv,
            "delta": t.delta,
            "gamma": t.gamma,
            "vega": t.vega,
            "theta": t.theta,
            "rho": t.rho,
        })
    if not rows:
        return 0
    async with engine.begin() as conn:
        for i in range(0, len(rows), CHUNK):
            stmt = insert(MarketSnapshot).values(rows[i : i + CHUNK]).on_conflict_do_nothing()
            await conn.execute(stmt)
    return len(rows)
