"""One scan cycle: instruments + tickers -> quotes (with model) -> cross pairs + strategies.

Pure and synchronous; the ingestion service runs it in a worker thread.
"""

import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from app.adapters.base import NormalizedInstrument, NormalizedTicker
from app.analytics.cross import CrossPair, match
from app.analytics.options import OptionQuote, build_quote, finalize_quotes
from app.analytics.strategies import StrategyCandidate, SyntheticForward, scan_strategies

Key = tuple[str, str]  # (data_source, symbol)


@dataclass(frozen=True)
class ScanSnapshot:
    generated_at: datetime
    quotes: list[OptionQuote]
    pairs: list[CrossPair]
    strategies: list[StrategyCandidate]
    forwards: list[SyntheticForward]
    counts: dict[str, int]  # "delta_india:BTC" -> quotes
    compute_ms: float
    quotes_by_symbol: dict[Key, OptionQuote] = field(default_factory=dict)
    pairs_by_key: dict[str, CrossPair] = field(default_factory=dict)


def run_scan(
    instruments: dict[Key, NormalizedInstrument],
    tickers: dict[Key, NormalizedTicker],
    now: datetime,
) -> ScanSnapshot:
    t0 = time.perf_counter()
    raw: list[OptionQuote] = []
    for key, tick in tickers.items():
        inst = instruments.get(key)
        if inst is None:
            continue
        q = build_quote(inst, tick, now, with_model=False)
        if q is not None:
            raw.append(q)
    quotes = finalize_quotes(raw, now)
    pairs = match(quotes)
    strategies, forwards = scan_strategies(quotes)
    counts = Counter(f"{q.source.value}:{q.underlying}" for q in quotes)
    return ScanSnapshot(
        generated_at=now,
        quotes=quotes,
        pairs=pairs,
        strategies=strategies,
        forwards=forwards,
        counts=dict(counts),
        compute_ms=round((time.perf_counter() - t0) * 1000, 1),
        quotes_by_symbol={(q.source.value, q.symbol): q for q in quotes},
        pairs_by_key={p.key: p for p in pairs},
    )
