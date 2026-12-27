from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.ingestion import service as service_mod
from app.ingestion.service import IngestionService


def _svc(retention_h: float) -> IngestionService:
    return IngestionService(adapters=[], underlyings=["BTC"], engine=object(), snapshot_retention_h=retention_h)  # type: ignore[arg-type]


async def test_prune_deletes_older_than_retention_and_throttles(monkeypatch: pytest.MonkeyPatch):
    cutoffs: list[datetime] = []

    async def fake_delete(engine, cutoff):  # noqa: ANN001
        cutoffs.append(cutoff)
        return 7

    clock = [10_000.0]
    monkeypatch.setattr(service_mod, "delete_snapshots_before", fake_delete)
    monkeypatch.setattr(service_mod.time, "monotonic", lambda: clock[0])
    svc = _svc(6)
    now = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)

    await svc._prune(now)
    assert cutoffs == [now - timedelta(hours=6)]

    clock[0] += 599  # within 10 minutes: skipped
    await svc._prune(now)
    assert len(cutoffs) == 1

    clock[0] += 1
    await svc._prune(now)
    assert len(cutoffs) == 2


async def test_prune_disabled_by_default(monkeypatch: pytest.MonkeyPatch):
    async def fail(engine, cutoff):  # noqa: ANN001
        raise AssertionError("must not delete when retention is 0")

    monkeypatch.setattr(service_mod, "delete_snapshots_before", fail)
    await _svc(0)._prune(datetime(2027, 1, 1, tzinfo=UTC))


def test_retention_setting_rejects_negative():
    with pytest.raises(ValueError):
        Settings(database_url="postgresql+asyncpg://x", redis_url="redis://x", snapshot_retention_hours=-1)
