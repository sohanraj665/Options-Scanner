"""Integration tests against real PostgreSQL/TimescaleDB and Redis.

Run with:  RUN_INTEGRATION=1 uv run pytest -m integration
They read DATABASE_URL / REDIS_URL from the environment (or ../.env) and expect
`alembic upgrade head` to have been run.
"""

import os

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.redis import check_redis, create_redis
from app.db.session import check_database, create_engine
from app.venues.sync import sync_venues

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1"),
]


def _real_settings() -> Settings:
    # conftest sets dummy URLs via setdefault; drop them so .env / real env wins.
    for key in ("DATABASE_URL", "REDIS_URL"):
        if os.environ.get(key, "").endswith((":1/test", ":1/0")):
            os.environ.pop(key)
    return Settings()  # type: ignore[call-arg]


@pytest.fixture
async def engine():
    eng = create_engine(_real_settings().database_url)
    yield eng
    await eng.dispose()


async def test_database_connects_and_migrations_applied(engine):
    info = await check_database(engine)
    assert info["migration_revision"] == "0008", "migrations not applied (expected head 0008)"


async def test_market_snapshots_is_hypertable(engine):
    info = await check_database(engine)
    if not info["timescaledb"]:
        pytest.skip("TimescaleDB not installed (plain PostgreSQL image)")
    async with engine.connect() as conn:
        n = await conn.scalar(
            text(
                "SELECT count(*) FROM timescaledb_information.hypertables "
                "WHERE hypertable_name = 'market_snapshots'"
            )
        )
    assert n == 1


async def test_venue_sync_idempotent(engine):
    assert await sync_venues(engine) == await sync_venues(engine)
    async with engine.connect() as conn:
        rows = dict(
            (await conn.execute(text("SELECT code, data_source FROM venues"))).all()
        )
    assert rows["coinswitch"] == "bybit"
    assert rows["delta_india"] == "delta_india"


async def test_redis_connects():
    client = create_redis(_real_settings().redis_url)
    try:
        info = await check_redis(client)
        assert info["redis_version"]
    finally:
        await client.aclose()


async def test_snapshot_retention_deletes_only_older_rows(engine):
    from datetime import UTC, datetime

    from app.ingestion.persist import delete_snapshots_before

    symbol = "TEST-RETENTION-1JAN00-1-C"
    async with engine.begin() as conn:
        iid = await conn.scalar(
            text(
                "INSERT INTO instruments (data_source, source_symbol, underlying, kind, option_type,"
                " strike, expiry, contract_size, quote_currency, settle_currency, is_active)"
                " VALUES ('bybit', :s, 'BTC', 'option', 'C', 1, '2000-01-01T08:00:00Z', 1,"
                " 'USDT', 'USDT', false) RETURNING id"
            ),
            {"s": symbol},
        )
        for hour in (0, 1, 3):
            await conn.execute(
                text("INSERT INTO market_snapshots (time, instrument_id) VALUES (:t, :i)"),
                {"t": datetime(2000, 1, 1, hour, tzinfo=UTC), "i": iid},
            )
    try:
        deleted = await delete_snapshots_before(engine, datetime(2000, 1, 1, 2, 0, tzinfo=UTC))
        assert deleted == 2
        async with engine.connect() as conn:
            left = await conn.scalar(
                text("SELECT count(*) FROM market_snapshots WHERE instrument_id = :i"), {"i": iid}
            )
        assert left == 1
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM instruments WHERE id = :i"), {"i": iid})
