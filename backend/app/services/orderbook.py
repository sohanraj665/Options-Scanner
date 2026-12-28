"""Live order books from the public REST endpoints, with a short shared cache.

Only instruments the ingestion service already knows can be fetched (no arbitrary symbols),
and each (source, symbol) is fetched at most once per `ttl_s` however many browsers poll it:
concurrent requests for the same book wait on one fetch.
"""

import asyncio
import time
from dataclasses import dataclass

from app.adapters.base import NormalizedInstrument, OrderBook
from app.core.logging import get_logger

log = get_logger(__name__)

Key = tuple[str, str]  # (data_source, symbol)


class BookUnavailable(LookupError):
    """The book cannot be fetched (unknown instrument or exchange error); message is user-facing."""


@dataclass(slots=True)
class _Entry:
    book: OrderBook
    fetched: float  # time.monotonic()


class OrderBookService:
    def __init__(self, ingestion, ttl_s: float = 1.5, depth: int = 25, timeout_s: float = 8.0,
                 max_entries: int = 500):
        self.ingestion = ingestion
        self.ttl_s = ttl_s
        self.depth = depth
        self.timeout_s = timeout_s
        self.max_entries = max_entries
        self._cache: dict[Key, _Entry] = {}
        self._inflight: dict[Key, asyncio.Task[OrderBook]] = {}

    def instrument(self, source: str, symbol: str) -> NormalizedInstrument:
        inst = self.ingestion.instruments.get((source, symbol)) if self.ingestion else None
        if inst is None:
            raise BookUnavailable(f"{symbol} is not a listed instrument")
        return inst

    async def book(self, source: str, symbol: str, max_age_s: float | None = None) -> OrderBook:
        """Latest book, at most `max_age_s` (default ttl) old."""
        key = (source, symbol)
        age_limit = self.ttl_s if max_age_s is None else max_age_s
        hit = self._cache.get(key)
        if hit is not None and time.monotonic() - hit.fetched <= age_limit:
            return hit.book
        task = self._inflight.get(key)
        if task is None:
            task = asyncio.create_task(self._fetch(key))
            self._inflight[key] = task
            task.add_done_callback(lambda _t, k=key: self._inflight.pop(k, None))
        return await asyncio.shield(task)

    def cached_at(self, source: str, symbol: str):
        """Exchange-side time of the cached book (None if not cached)."""
        hit = self._cache.get((source, symbol))
        return hit.book.time if hit else None

    async def _fetch(self, key: Key) -> OrderBook:
        source, symbol = key
        inst = self.instrument(source, symbol)
        try:
            book = await asyncio.wait_for(
                self.ingestion.adapter(source).fetch_orderbook(inst, self.depth), timeout=self.timeout_s
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the user as "book unavailable"
            log.warning("orderbook_fetch_failed", source=source, symbol=symbol, error=str(exc)[:200])
            raise BookUnavailable(f"order book for {symbol} is unavailable right now") from exc
        self._cache[key] = _Entry(book, time.monotonic())
        if len(self._cache) > self.max_entries:
            self._evict()
        return book

    def _evict(self) -> None:
        oldest = sorted(self._cache.items(), key=lambda kv: kv[1].fetched)
        for k, _ in oldest[: len(self._cache) - self.max_entries]:
            self._cache.pop(k, None)
