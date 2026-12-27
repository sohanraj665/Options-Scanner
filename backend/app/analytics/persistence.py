"""Opportunity persistence: how long does an edge stay executable? Pure - no I/O.

The ingestion loop observes every live cross opportunity once per scan (~10 s). An *episode*
starts at the first scan where an opportunity is live and ends at the first scan where it is not.
"Live" is decided by the caller (net > 0 after fees, size >= one common lot, fresh quotes).

Time resolution is the scan interval, so every duration has two bounds:
    lower = last_seen - first_seen     (0 for an opportunity seen in a single scan)
    upper = ended_at  - first_seen     (first scan where it was gone)
Statistics use the LOWER bound (conservative: "it lasted at least this long").

Episodes we stopped watching before they ended (still open, data gap, restart) are *censored*:
we only know they lasted at least their observed time. The survival curve uses Kaplan-Meier so
censored episodes neither count as "ended" nor get dropped (both would bias the curve).
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

END_EDGE_GONE = "edge_gone"  # observed ending: net <= 0, size gone, or quote stale/missing
END_DATA_GAP = "data_gap"  # a data source failed this scan: we cannot tell -> censored
END_SHUTDOWN = "shutdown"  # service stopped while open -> censored
CENSORED_REASONS = frozenset({END_DATA_GAP, END_SHUTDOWN})

# "How many opportunities last at least t seconds?" marks shown in the UI.
SURVIVAL_MARKS_S: tuple[int, ...] = (10, 30, 60, 120, 300, 900, 3600)
# Histogram of observed (lower-bound) durations, seconds; last bucket is open-ended.
HIST_EDGES_S: tuple[float, ...] = (0, 10, 20, 30, 60, 120, 300, 600, 1800, 3600)
# Peak-net buckets (USD per unit of underlying).
PEAK_BUCKETS: tuple[tuple[Decimal, Decimal | None], ...] = (
    (Decimal(0), Decimal(5)),
    (Decimal(5), Decimal(25)),
    (Decimal(25), Decimal(100)),
    (Decimal(100), None),
)


@dataclass(frozen=True, slots=True)
class Observation:
    """One live opportunity seen in one scan."""

    venue_code: str
    pair_key: str
    direction: str
    asset: str
    expiry_date: str
    strike: Decimal
    option_type: str
    net: Decimal
    gross: Decimal
    net_at_qty: Decimal | None
    max_qty: Decimal | None
    edge_to_risk: float | None
    gap_hours: float

    @property
    def key(self) -> str:
        return episode_key(self.venue_code, self.pair_key, self.direction)


def episode_key(venue_code: str, pair_key: str, direction: str) -> str:
    return f"{venue_code}|{pair_key}|{direction}"


@dataclass(slots=True)
class Episode:
    venue_code: str
    pair_key: str
    direction: str
    asset: str
    expiry_date: str
    strike: Decimal
    option_type: str
    first_seen: datetime
    last_seen: datetime
    scans: int
    open_net: Decimal
    peak_net: Decimal
    last_net: Decimal
    open_gross: Decimal
    peak_gross: Decimal
    peak_net_at_qty: Decimal | None
    open_max_qty: Decimal | None
    open_edge_to_risk: float | None
    gap_hours: float
    ended_at: datetime | None = None
    end_reason: str | None = None

    @classmethod
    def start(cls, o: Observation, at: datetime) -> "Episode":
        return cls(
            venue_code=o.venue_code, pair_key=o.pair_key, direction=o.direction, asset=o.asset,
            expiry_date=o.expiry_date, strike=o.strike, option_type=o.option_type,
            first_seen=at, last_seen=at, scans=1,
            open_net=o.net, peak_net=o.net, last_net=o.net,
            open_gross=o.gross, peak_gross=o.gross,
            peak_net_at_qty=o.net_at_qty, open_max_qty=o.max_qty,
            open_edge_to_risk=o.edge_to_risk, gap_hours=o.gap_hours,
        )

    def extend(self, o: Observation, at: datetime) -> None:
        self.last_seen = at
        self.scans += 1
        self.last_net = o.net
        self.peak_net = max(self.peak_net, o.net)
        self.peak_gross = max(self.peak_gross, o.gross)
        if o.net_at_qty is not None:
            self.peak_net_at_qty = (
                o.net_at_qty if self.peak_net_at_qty is None else max(self.peak_net_at_qty, o.net_at_qty)
            )

    @property
    def key(self) -> str:
        return episode_key(self.venue_code, self.pair_key, self.direction)

    @property
    def lower_s(self) -> float:
        return (self.last_seen - self.first_seen).total_seconds()

    @property
    def upper_s(self) -> float | None:
        if self.ended_at is None or self.end_reason in CENSORED_REASONS:
            return None
        return (self.ended_at - self.first_seen).total_seconds()

    @property
    def censored(self) -> bool:
        return self.ended_at is None or self.end_reason in CENSORED_REASONS


class EpisodeTracker:
    """State machine over scans. Not thread-safe: call from one thread at a time."""

    def __init__(self) -> None:
        self.open: dict[str, Episode] = {}
        self.since: datetime | None = None  # first scan ever observed
        self.scans = 0
        self.gaps = 0

    def update(self, observations: Iterable[Observation], at: datetime) -> list[Episode]:
        """Feed one scan. Returns the episodes that ended in this scan."""
        self.since = self.since or at
        self.scans += 1
        seen: set[str] = set()
        for o in observations:
            k = o.key
            if k in seen:
                continue
            seen.add(k)
            ep = self.open.get(k)
            if ep is None:
                self.open[k] = Episode.start(o, at)
            else:
                ep.extend(o, at)
        closed = []
        for k in [k for k in self.open if k not in seen]:
            ep = self.open.pop(k)
            ep.ended_at, ep.end_reason = at, END_EDGE_GONE
            closed.append(ep)
        return closed

    def interrupt(self, at: datetime, reason: str) -> list[Episode]:
        """Close every open episode as censored (data gap or shutdown)."""
        if reason not in CENSORED_REASONS:
            raise ValueError(f"interrupt reason must be censored, got {reason!r}")
        self.since = self.since or at
        if reason == END_DATA_GAP:
            self.gaps += 1
        closed = list(self.open.values())
        for ep in closed:
            ep.ended_at, ep.end_reason = at, reason
        self.open.clear()
        return closed

    def ages(self, at: datetime) -> dict[str, float]:
        """Seconds each open opportunity has been live (lower bound), keyed by episode key."""
        return {k: (ep.last_seen - ep.first_seen).total_seconds() for k, ep in self.open.items()}


# ------------------------------------------------------------------ statistics
def quantile(sorted_vals: list[float], q: float) -> float | None:
    """Linear-interpolated quantile of an already sorted list (q in [0, 1])."""
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def kaplan_meier(samples: Iterable[tuple[float, bool]]) -> list[tuple[float, float]]:
    """Kaplan-Meier survival S(t) from (duration, ended) pairs; ended=False means censored.

    Returns step points [(0, 1.0), (t1, S1), ...] at each time where an episode ended.
    S(t) = product over ending times t_i <= t of (1 - d_i / n_i), with n_i still at risk at t_i
    (censored episodes stay at risk up to and including their own time).
    """
    data = sorted(samples)
    n_at_risk = len(data)
    curve = [(0.0, 1.0)]
    s = 1.0
    i = 0
    while i < len(data):
        t = data[i][0]
        ended = censored = 0
        while i < len(data) and data[i][0] == t:
            if data[i][1]:
                ended += 1
            else:
                censored += 1
            i += 1
        if ended and n_at_risk:
            s *= 1 - ended / n_at_risk
            if t == 0.0:
                curve[0] = (0.0, s)
            else:
                curve.append((t, s))
        n_at_risk -= ended + censored
    return curve


def survival_at(curve: list[tuple[float, float]], t: float) -> float:
    """S(t) = estimated share of episodes that last LONGER than t seconds (lower-bound durations)."""
    s = 1.0
    for ti, si in curve:
        if ti <= t:
            s = si
        else:
            break
    return s


def km_median(curve: list[tuple[float, float]]) -> float | None:
    """First time S(t) <= 0.5; None if the curve never gets there (too many still open)."""
    for t, s in curve:
        if s <= 0.5:
            return t
    return None


@dataclass(frozen=True)
class GroupStats:
    label: str
    episodes: int
    median_lower_s: float | None
    survive_60s: float | None


@dataclass(frozen=True)
class PersistenceStats:
    episodes: int
    ended: int
    censored: int
    open_now: int
    single_scan_share: float | None  # ended episodes seen in exactly one scan (flicker)
    episodes_per_hour: float | None
    median_lower_s: float | None  # Kaplan-Meier median on lower-bound durations
    p75_lower_s: float | None  # ended episodes only
    p90_lower_s: float | None
    max_lower_s: float | None
    median_upper_s: float | None  # ended episodes only
    mean_peak_net: Decimal | None
    survival: dict[int, float | None]  # None beyond the longest duration observed (unknown, not 0 or flat)
    horizon_s: float | None  # longest observed lower-bound duration, any episode
    curve: list[tuple[float, float]]
    histogram: list[tuple[float, float | None, int]]  # (from_s, to_s, ended episodes)
    by_asset: list[GroupStats] = field(default_factory=list)
    by_peak: list[GroupStats] = field(default_factory=list)


def _known_survival(curve: list[tuple[float, float]], horizon: float | None, t: float) -> float | None:
    """S(t) when we can know it: within the longest observed duration, or once every episode has ended."""
    if horizon is None:
        return None
    if t <= horizon or curve[-1][1] == 0.0:
        return survival_at(curve, t)
    return None


def _group(label: str, eps: list[Episode]) -> GroupStats:
    curve = kaplan_meier((e.lower_s, not e.censored) for e in eps)
    horizon = max((e.lower_s for e in eps), default=None)
    return GroupStats(
        label=label,
        episodes=len(eps),
        median_lower_s=km_median(curve) if eps else None,
        survive_60s=_known_survival(curve, horizon, 60) if eps else None,
    )


def summarize(episodes: list[Episode], window_s: float | None) -> PersistenceStats:
    """Stats over a set of episodes (ended + censored + still open)."""
    ended = [e for e in episodes if not e.censored]
    lower_ended = sorted(e.lower_s for e in ended)
    upper_ended = sorted(u for e in ended if (u := e.upper_s) is not None)
    curve = kaplan_meier((e.lower_s, not e.censored) for e in episodes)
    horizon = max((e.lower_s for e in episodes), default=None)

    hist = []
    for i, lo in enumerate(HIST_EDGES_S):
        hi = HIST_EDGES_S[i + 1] if i + 1 < len(HIST_EDGES_S) else None
        n = sum(1 for d in lower_ended if d >= lo and (hi is None or d < hi))
        hist.append((lo, hi, n))

    assets = sorted({e.asset for e in episodes})
    by_peak = []
    for lo, hi in PEAK_BUCKETS:
        grp = [e for e in episodes if e.peak_net >= lo and (hi is None or e.peak_net < hi)]
        label = f"${lo}-{hi}" if hi is not None else f"${lo}+"
        by_peak.append(_group(label, grp))

    return PersistenceStats(
        episodes=len(episodes),
        ended=len(ended),
        censored=sum(1 for e in episodes if e.censored and e.ended_at is not None),
        open_now=sum(1 for e in episodes if e.ended_at is None),
        single_scan_share=(sum(1 for e in ended if e.scans == 1) / len(ended)) if ended else None,
        episodes_per_hour=(len(episodes) / (window_s / 3600)) if window_s and window_s > 0 else None,
        median_lower_s=km_median(curve) if episodes else None,
        p75_lower_s=quantile(lower_ended, 0.75),
        p90_lower_s=quantile(lower_ended, 0.90),
        max_lower_s=lower_ended[-1] if lower_ended else None,
        median_upper_s=quantile(upper_ended, 0.5),
        mean_peak_net=(sum((e.peak_net for e in episodes), Decimal(0)) / len(episodes)) if episodes else None,
        survival={t: _known_survival(curve, horizon, t) for t in SURVIVAL_MARKS_S} if episodes else {},
        horizon_s=horizon,
        curve=curve,
        histogram=hist,
        by_asset=[_group(a, [e for e in episodes if e.asset == a]) for a in assets],
        by_peak=by_peak,
    )
