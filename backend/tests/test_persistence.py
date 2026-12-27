from datetime import timedelta
from decimal import Decimal

import pytest

from app.analytics.cross import match
from app.analytics.engine import ScanSnapshot
from app.analytics.persistence import (
    END_DATA_GAP,
    END_EDGE_GONE,
    END_SHUTDOWN,
    Episode,
    EpisodeTracker,
    Observation,
    kaplan_meier,
    km_median,
    quantile,
    summarize,
    survival_at,
)
from app.services.persistence import live_observations
from app.venues.registry import DataSource
from tests.factories import NOW, quote

D = Decimal
T = [NOW + timedelta(seconds=10 * i) for i in range(10)]


def obs(pair="BTC|2027-01-29|38000|P", net="10", venue="coinswitch", asset="BTC", qty_net="2.5"):
    return Observation(
        venue_code=venue, pair_key=pair, direction="buy_delta", asset=asset, expiry_date="2027-01-29",
        strike=D("38000"), option_type="P", net=D(net), gross=D(net) + 15, net_at_qty=D(qty_net),
        max_qty=D("0.25"), edge_to_risk=0.5, gap_hours=4.0,
    )


# ------------------------------------------------------------------ tracker
def test_tracker_opens_extends_and_closes_with_bounds():
    tr = EpisodeTracker()
    assert tr.update([obs("A", "5")], T[0]) == []
    assert tr.update([obs("A", "8"), obs("B", "3")], T[1]) == []
    assert tr.ages(T[1]) == {"coinswitch|A|buy_delta": 10.0, "coinswitch|B|buy_delta": 0.0}
    closed = {e.pair_key: e for e in tr.update([obs("A", "6")], T[2])}
    b = closed["B"]
    assert (b.scans, b.lower_s, b.upper_s, b.end_reason) == (1, 0.0, 10.0, END_EDGE_GONE)
    closed = {e.pair_key: e for e in tr.update([], T[3])}
    a = closed["A"]
    assert (a.scans, a.lower_s, a.upper_s) == (3, 20.0, 30.0)
    assert (a.open_net, a.peak_net, a.last_net) == (D("5"), D("8"), D("6"))
    assert not a.censored and tr.open == {} and tr.scans == 4 and tr.since == T[0]


def test_same_pair_different_venues_are_separate_episodes():
    tr = EpisodeTracker()
    tr.update([obs("A", venue="coinswitch"), obs("A", venue="coindcx")], T[0])
    assert len(tr.open) == 2


def test_data_gap_and_shutdown_are_censored():
    tr = EpisodeTracker()
    tr.update([obs("A")], T[0])
    tr.update([obs("A")], T[1])
    (e,) = tr.interrupt(T[2], END_DATA_GAP)
    assert e.censored and e.upper_s is None and e.lower_s == 10.0 and tr.gaps == 1
    tr.update([obs("A")], T[3])  # a new episode starts after the gap
    (e2,) = tr.interrupt(T[4], END_SHUTDOWN)
    assert e2.first_seen == T[3] and e2.censored
    with pytest.raises(ValueError):
        tr.interrupt(T[5], END_EDGE_GONE)


# ------------------------------------------------------------------ statistics
def test_kaplan_meier_with_censoring():
    # durations 0 (ended), 10 (ended), 10 (censored), 30 (ended)
    curve = kaplan_meier([(0, True), (10, True), (10, False), (30, True)])
    # t=0: 4 at risk, 1 ends -> 0.75 ; t=10: 3 at risk, 1 ends -> 0.5 ; t=30: 1 at risk, 1 ends -> 0
    assert curve == [(0.0, 0.75), (10, 0.5), (30, 0.0)]
    assert km_median(curve) == 10
    assert survival_at(curve, 5) == 0.75
    assert survival_at(curve, 10) == 0.5
    assert survival_at(curve, 29) == 0.5
    assert survival_at(curve, 31) == 0.0


def test_kaplan_meier_all_censored_never_drops():
    curve = kaplan_meier([(10, False), (20, False)])
    assert curve == [(0.0, 1.0)] and km_median(curve) is None


def test_quantile_interpolates():
    assert quantile([0, 10, 20, 30], 0.5) == 15
    assert quantile([0, 10, 20, 30], 0.9) == pytest.approx(27)
    assert quantile([], 0.5) is None


def _ep(lower_s: float, scans: int, peak: str, asset="BTC", reason: str | None = END_EDGE_GONE) -> Episode:
    first = NOW
    return Episode(
        venue_code="coinswitch", pair_key=f"{asset}|{lower_s}|{peak}", direction="buy_delta", asset=asset,
        expiry_date="2027-01-29", strike=D("1"), option_type="C", first_seen=first,
        last_seen=first + timedelta(seconds=lower_s), scans=scans, open_net=D(peak), peak_net=D(peak),
        last_net=D(peak), open_gross=D(peak), peak_gross=D(peak), peak_net_at_qty=None, open_max_qty=None,
        open_edge_to_risk=None, gap_hours=4.0,
        ended_at=None if reason is None else first + timedelta(seconds=lower_s + 10), end_reason=reason,
    )


def test_summarize_exact_numbers():
    eps = [
        _ep(0, 1, "2"),  # one-scan blip
        _ep(0, 1, "3", asset="ETH"),  # one-scan blip
        _ep(20, 3, "30"),
        _ep(70, 8, "120"),
        _ep(40, 5, "10", reason=None),  # still open -> censored
        _ep(10, 2, "6", reason=END_DATA_GAP),  # censored
    ]
    st = summarize(eps, window_s=1800)
    assert (st.episodes, st.ended, st.censored, st.open_now) == (6, 4, 1, 1)
    assert st.single_scan_share == 0.5
    assert st.episodes_per_hour == 12.0
    assert st.max_lower_s == 70
    assert st.p75_lower_s == pytest.approx(32.5)  # ended lower bounds [0, 0, 20, 70]
    assert st.median_upper_s == 20  # ended upper bounds [10, 10, 30, 80]
    assert st.mean_peak_net == (D(2) + 3 + 30 + 120 + 10 + 6) / 6
    # KM: t=0: 2/6 end -> 4/6 ; t=10 censored ; t=20: 1/3 at risk -> 4/6*2/3=4/9 ; t=40 censored ; t=70: 1/1 -> 0
    assert st.survival[10] == pytest.approx(4 / 6)
    assert st.survival[30] == pytest.approx(4 / 9)
    assert st.survival[120] == 0.0
    assert st.median_lower_s == 20
    counts = {lo: n for lo, _, n in st.histogram}
    assert counts[0] == 2 and counts[20] == 1 and counts[60] == 1 and sum(counts.values()) == 4
    assert [g.label for g in st.by_asset] == ["BTC", "ETH"]
    peak = {g.label: g.episodes for g in st.by_peak}
    assert peak == {"$0-5": 2, "$5-25": 2, "$25-100": 1, "$100+": 1}


def test_survival_beyond_observed_horizon_is_unknown():
    # one ended at 20 s, one still open at 40 s: nothing is known past 40 s
    st = summarize([_ep(20, 3, "10"), _ep(40, 5, "10", reason=None)], window_s=600)
    assert st.horizon_s == 40
    assert st.survival[30] == pytest.approx(0.5)
    assert st.survival[60] is None and st.survival[3600] is None
    assert st.by_asset[0].survive_60s is None


def test_summarize_empty():
    st = summarize([], window_s=None)
    assert st.episodes == 0 and st.median_lower_s is None and st.survival == {}


# ------------------------------------------------------------------ scan -> observations
def test_live_observations_use_scanner_numbers_per_venue():
    qs = [
        quote(DataSource.DELTA_INDIA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257"),
        quote(DataSource.BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3"),
        # sell Delta 900 / buy Bybit 890: gross +10 but ~$15 fees -> not live
        quote(DataSource.DELTA_INDIA, "50000", "C", bid="900", ask="910"),
        quote(DataSource.BYBIT, "50000", "C", bid="880", ask="890"),
    ]
    pairs = match(qs)
    snap = ScanSnapshot(generated_at=NOW, quotes=qs, pairs=pairs, strategies=[], forwards=[], counts={},
                        compute_ms=0.0)
    found = live_observations(snap, NOW, stale_s=60)
    assert {o.venue_code for o in found} == {"coinswitch", "shark_exchange", "coindcx"}
    assert {(o.pair_key, o.direction) for o in found} == {("BTC|2027-01-29|38000|P", "buy_delta")}
    cs = next(o for o in found if o.venue_code == "coinswitch")
    assert cs.gross == D("78") and cs.max_qty == D("0.25") and cs.net < cs.gross
