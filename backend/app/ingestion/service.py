"""Background ingestion loop.

Every `scan_interval_seconds`:
    1. refresh static instruments when older than `instrument_refresh_seconds`
    2. fetch tickers from every data source x underlying concurrently
    3. run the analytics engine in a worker thread and publish the snapshot in memory
    4. every `persist_interval_seconds`, upsert instruments and write market snapshots
    5. feed live cross opportunities to the persistence tracker; store episodes as they end
Failures of one source never stop the other; they are reported in /api/v1/market/status.
A scan where any source failed closes open episodes as censored ("data_gap"): with stale data
we cannot tell whether an opportunity really ended.
"""

import asyncio
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from app.adapters.base import MarketDataAdapter, NormalizedInstrument, NormalizedTicker
from app.analytics.engine import ScanSnapshot, run_scan
from app.analytics.persistence import END_DATA_GAP, END_SHUTDOWN, Episode, EpisodeTracker
from app.core.logging import get_logger
from app.core.timeutil import utc_now
from app.ingestion.persist import delete_snapshots_before, insert_snapshots, upsert_instruments
from app.services.persistence import live_observations, save_episodes

log = get_logger(__name__)
Key = tuple[str, str]


@dataclass
class SourceStatus:
    source: str
    last_success: datetime | None = None
    last_error: str | None = None
    last_error_at: datetime | None = None
    latency_ms: float | None = None
    instruments: dict[str, int] = field(default_factory=dict)
    tickers: dict[str, int] = field(default_factory=dict)


class IngestionService:
    def __init__(
        self,
        adapters: list[MarketDataAdapter],
        underlyings: list[str],
        engine: AsyncEngine | None,
        scan_interval_s: float = 10.0,
        instrument_refresh_s: float = 600.0,
        persist_interval_s: float = 60.0,
        stale_s: float = 60.0,
        snapshot_retention_h: float = 0.0,
    ):
        self.adapters = adapters
        self.underlyings = underlyings
        self.db = engine
        self.scan_interval_s = scan_interval_s
        self.instrument_refresh_s = instrument_refresh_s
        self.persist_interval_s = persist_interval_s
        self.stale_s = stale_s
        self.snapshot_retention_h = snapshot_retention_h
        self._pruned_at = 0.0
        self.tracker = EpisodeTracker()  # mutated only on the event loop

        self.instruments: dict[Key, NormalizedInstrument] = {}
        self.tickers: dict[Key, NormalizedTicker] = {}
        self.status = {a.data_source.value: SourceStatus(a.data_source.value) for a in adapters}
        self.snapshot: ScanSnapshot | None = None
        # recent snapshots, newest last: the free plan sees the scanner with a delay
        self.history: deque[ScanSnapshot] = deque(maxlen=40)
        self.next_refresh_at: datetime | None = None
        self.instrument_ids: dict[Key, int] = {}

        self._instruments_at: dict[str, float] = {}
        self._persisted_at = 0.0
        self._task: asyncio.Task | None = None
        self._background: set[asyncio.Task] = set()

    def adapter(self, source: str) -> MarketDataAdapter:
        return next(a for a in self.adapters if a.data_source.value == source)

    # ---- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="ingestion")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._store_episodes(self.tracker.interrupt(utc_now(), END_SHUTDOWN))
        for a in self.adapters:
            await a.close()

    async def _run(self) -> None:
        while True:
            started = time.monotonic()
            try:
                await self.run_cycle()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                log.exception("ingestion_cycle_failed", error=str(exc)[:300])
            delay = max(1.0, self.scan_interval_s - (time.monotonic() - started))
            self.next_refresh_at = utc_now() + timedelta(seconds=delay)
            await asyncio.sleep(delay)

    def snapshot_delayed(self, delay_s: float, now: datetime) -> ScanSnapshot | None:
        """Newest snapshot at least `delay_s` old (the live one when delay_s is 0)."""
        if delay_s <= 0:
            return self.snapshot
        cutoff = now.timestamp() - delay_s
        for snap in reversed(self.history):
            if snap.generated_at.timestamp() <= cutoff:
                return snap
        return None

    # ---- one cycle -------------------------------------------------------------
    async def run_cycle(self) -> None:
        ok = await asyncio.gather(*(self._refresh_source(a) for a in self.adapters))
        now = utc_now()
        self.snapshot = await asyncio.to_thread(run_scan, dict(self.instruments), dict(self.tickers), now)
        self.history.append(self.snapshot)
        await self._track(self.snapshot, now, all(ok))
        log.info(
            "scan_complete",
            quotes=len(self.snapshot.quotes),
            pairs=len(self.snapshot.pairs),
            strategies=len(self.snapshot.strategies),
            compute_ms=self.snapshot.compute_ms,
        )
        if self.db is not None and time.monotonic() - self._persisted_at >= self.persist_interval_s:
            self._persisted_at = time.monotonic()
            task = asyncio.create_task(self._persist(now))
            self._background.add(task)
            task.add_done_callback(self._background.discard)

    async def _track(self, snap: ScanSnapshot, now: datetime, all_sources_ok: bool) -> None:
        if all_sources_ok:
            obs = await asyncio.to_thread(live_observations, snap, now, self.stale_s)
            closed = self.tracker.update(obs, now)
        else:
            closed = self.tracker.interrupt(now, END_DATA_GAP)
        if closed and self.db is not None:
            task = asyncio.create_task(self._store_episodes(closed))
            self._background.add(task)
            task.add_done_callback(self._background.discard)

    async def _store_episodes(self, episodes: list[Episode]) -> None:
        if not episodes or self.db is None:
            return
        try:
            await save_episodes(self.db, episodes)
        except Exception as exc:  # noqa: BLE001 - storage must not break scanning
            log.warning("episodes_persist_failed", error=str(exc)[:300], count=len(episodes))

    async def _refresh_source(self, adapter: MarketDataAdapter) -> bool:
        src = adapter.data_source.value
        st = self.status[src]
        t0 = time.perf_counter()
        try:
            if time.monotonic() - self._instruments_at.get(src, -1e9) >= self.instrument_refresh_s:
                lists = await asyncio.gather(*(adapter.fetch_instruments(u) for u in self.underlyings))
                for key in [k for k in self.instruments if k[0] == src]:
                    del self.instruments[key]
                for u, insts in zip(self.underlyings, lists, strict=True):
                    st.instruments[u] = len(insts)
                    for inst in insts:
                        self.instruments[(src, inst.source_symbol)] = inst
                self._instruments_at[src] = time.monotonic()
            lists = await asyncio.gather(*(adapter.fetch_tickers(u) for u in self.underlyings))
            for key in [k for k in self.tickers if k[0] == src]:
                del self.tickers[key]
            for u, ticks in zip(self.underlyings, lists, strict=True):
                st.tickers[u] = len(ticks)
                for t in ticks:
                    self.tickers[(src, t.source_symbol)] = t
            st.last_success = utc_now()
            st.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            return True
        except Exception as exc:  # noqa: BLE001 - report per source
            st.last_error = f"{type(exc).__name__}: {exc}"[:300]
            st.last_error_at = utc_now()
            log.warning("source_refresh_failed", source=src, error=st.last_error)
            return False

    async def _prune(self, when: datetime) -> None:
        """Apply snapshot retention at most every 10 minutes."""
        assert self.db is not None
        if self.snapshot_retention_h <= 0 or time.monotonic() - self._pruned_at < 600:
            return
        self._pruned_at = time.monotonic()
        deleted = await delete_snapshots_before(self.db, when - timedelta(hours=self.snapshot_retention_h))
        log.info("snapshots_pruned", rows=deleted, retention_h=self.snapshot_retention_h)

    async def _persist(self, when: datetime) -> None:
        assert self.db is not None
        try:
            missing = [i for k, i in self.instruments.items() if k not in self.instrument_ids]
            if missing:
                self.instrument_ids.update(await upsert_instruments(self.db, missing))
            n = await insert_snapshots(self.db, when, dict(self.tickers), self.instrument_ids)
            log.info("snapshots_persisted", rows=n)
            await self._prune(when)
        except Exception as exc:  # noqa: BLE001 - persistence must not break scanning
            log.warning("persist_failed", error=str(exc)[:300])
