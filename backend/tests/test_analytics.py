from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.analytics import black76
from app.analytics.cross import match
from app.analytics.fees import get_fee_profile, settlement_fee, trading_fee
from app.analytics.options import finalize_quotes, parity_forward
from app.analytics.pricing import decimal_lcm, evaluate, floor_to_step
from app.analytics.risk import gap_risk_1sigma, gap_years
from app.analytics.strategies import scan_strategies, synthetic_forwards
from app.venues.registry import DataSource
from tests.factories import NOW, D, quote

DELTA, BYBIT = DataSource.DELTA_INDIA, DataSource.BYBIT


# ------------------------------------------------------------------ fees
def test_delta_trading_fee_notional_branch_with_gst():
    p = get_fee_profile("delta_india")
    f = trading_fee(p, option_price=D("537"), index_price=D("47000"))
    # 0.0001 x 47000 = 4.70 ; cap 0.035 x 537 = 18.795 -> 4.70 ; x1.18 = 5.546
    assert f.notional_fee == D("4.7000")
    assert f.fee_before_gst == D("4.7000")
    assert f.total == D("5.546000")
    assert not f.capped


def test_trading_fee_cap_branch_for_cheap_option():
    p = get_fee_profile("delta_india")
    f = trading_fee(p, option_price=D("20"), index_price=D("47000"))
    # cap 0.035 x 20 = 0.70 < 4.70
    assert f.fee_before_gst == D("0.700")
    assert f.capped


def test_gst_inclusive_profile_adds_nothing():
    p = get_fee_profile("coinswitch")
    f = trading_fee(p, option_price=D("615"), index_price=D("47000"))
    assert f.gst == 0
    assert f.total == D("0.0002006") * D("47000")


def test_daily_expiry_has_no_delivery_fee_on_bybit_family():
    p = get_fee_profile("coinswitch")
    assert settlement_fee(p, D("500"), D("47000"), is_daily=True).total == 0
    assert settlement_fee(p, D("500"), D("47000"), is_daily=False).total > 0


def test_otm_settlement_fee_is_zero_because_of_cap():
    p = get_fee_profile("delta_india")
    assert settlement_fee(p, D("0"), D("47000"), is_daily=False).total == 0


# ------------------------------------------------------------------ lots
def test_decimal_lcm_and_floor():
    assert decimal_lcm([D("0.001"), D("0.01")]) == D("0.01")
    assert decimal_lcm([D("0.001"), D("0.1")]) == D("0.1")
    assert floor_to_step(D("0.257"), D("0.01")) == D("0.25")


# ------------------------------------------------------------------ black-76
def test_black76_put_call_parity_and_iv_roundtrip():
    f, k, t, sig = 47000.0, 48000.0, 30 / 365, 0.6
    c = black76.price(f, k, t, sig, True)
    p = black76.price(f, k, t, sig, False)
    assert c - p == pytest.approx(f - k, abs=1e-6)
    assert black76.implied_vol(c, f, k, t, True) == pytest.approx(sig, abs=1e-6)
    assert black76.implied_vol(0.0, f, k, t, True) is None
    assert black76.implied_vol(f + 1, f, k, t, True) is None  # above upper bound


def test_black76_greeks_signs():
    g = black76.greeks(47000.0, 48000.0, 30 / 365, 0.6, False)
    assert -1 < g.delta < 0 and g.gamma > 0 and g.vega > 0 and g.theta < 0


# ------------------------------------------------------------------ risk
def test_gap_risk_formula():
    t1 = datetime(2027, 1, 29, 8, tzinfo=UTC)
    years = gap_years(t1, t1 + timedelta(hours=4))
    assert years == pytest.approx(4 / 8760)
    # 0.5 x 47000 x 0.6 x sqrt(4/8760)
    assert gap_risk_1sigma(-0.5, 47000, 0.6, years) == pytest.approx(0.5 * 47000 * 0.6 * (4 / 8760) ** 0.5)


# ------------------------------------------------------------------ cross
def test_cross_match_both_directions_and_net():
    d = quote(DELTA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257")
    b = quote(BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3")
    pairs = match([d, b])
    assert len(pairs) == 1
    pair = pairs[0]
    assert pair.gross("buy_delta") == D("78")  # 615 - 537 (reference scanner's Diff $)
    assert pair.gross("sell_delta") == D("-91")  # 529 - 620
    assert pair.settle_gap_hours == pytest.approx(4.0)
    assert pair.open_leg_source is DELTA
    assert pair.gap_risk_1sigma and pair.gap_risk_1sigma > 0

    profiles = {DELTA: get_fee_profile("delta_india"), BYBIT: get_fee_profile("coinswitch")}
    ev = evaluate(pair.legs("buy_delta"), pair.gross("buy_delta"), profiles.__getitem__)
    # Delta leg trading: 4.70 x 1.18 = 5.546 ; CoinSwitch leg: 0.0002006 x 47000 = 9.4282
    assert ev.trading_fees == D("5.546000") + D("0.0002006") * D("47000")
    assert ev.settlement_fees == 0  # OTM put (K 38000 < F 47050)
    assert ev.net == D("78") - ev.trading_fees
    # qty: min(0.257, 1.37) floored to lcm(0.001, 0.01) = 0.25
    assert ev.max_qty == D("0.25")
    assert ev.net_at_max_qty == ev.net * D("0.25")


def test_cross_requires_same_strike_type_and_date():
    d = quote(DELTA, "38000", "P")
    assert match([d, quote(BYBIT, "39000", "P")]) == []
    assert match([d, quote(BYBIT, "38000", "C")]) == []


# ------------------------------------------------------------------ strategies
def _chain(source, rows, **kw):
    out = []
    for k, cb, ca, pb, pa in rows:
        out.append(quote(source, k, "C", bid=cb, ask=ca, **kw))
        out.append(quote(source, k, "P", bid=pb, ask=pa, **kw))
    return out


def test_box_long_detected_with_exact_gross():
    # cost = C1.ask - C2.bid + P2.ask - P1.bid = 1500 - 900 + 1400 - 900 = 1100 ; width 1000 -> no
    # make it cheap: C2.bid 1000, P1.bid 1000 -> cost 900 -> gross 100
    qs = _chain(BYBIT, [("47000", "1490", "1500", "1000", "1010"),
                        ("48000", "1000", "1010", "1390", "1400")])
    cands, _ = scan_strategies(qs)
    box = [c for c in cands if c.kind == "box_long"]
    assert len(box) == 1
    assert box[0].gross == D("100")
    # cost 900, 33 days (2026-12-27 06:00 -> 2027-01-29 08:00) -> (100/900) / years
    years = (33 * 86400 + 2 * 3600) / (365 * 86400)
    assert box[0].annual_yield_pct == pytest.approx(100 / 900 / years * 100)


def test_vertical_monotonic_violation():
    qs = [quote(BYBIT, "47000", "C", bid="900", ask="950"), quote(BYBIT, "48000", "C", bid="960", ask="990")]
    cands, _ = scan_strategies(qs)
    v = [c for c in cands if c.kind == "vertical_monotonic"]
    assert len(v) == 1 and v[0].gross == D("10")  # 960 - 950


def test_butterfly_violation():
    qs = [quote(BYBIT, "46000", "C", bid="1500", ask="1510"),
          quote(BYBIT, "47000", "C", bid="1300", ask="1310"),
          quote(BYBIT, "48000", "C", bid="1000", ask="1010")]
    cands, _ = scan_strategies(qs)
    bf = [c for c in cands if c.kind == "butterfly"]
    # 1300 - 0.5x1510 - 0.5x1010 = 40
    assert len(bf) == 1 and bf[0].gross == D("40")


def test_no_false_positives_on_consistent_chain():
    f, t = 47050.0, 33 / 365
    qs = []
    for k in range(44000, 51000, 1000):
        for opt in ("C", "P"):
            p = black76.price(f, float(k), t, 0.6, opt == "C")
            qs.append(quote(BYBIT, str(k), opt, bid=f"{p * 0.99:.1f}", ask=f"{p * 1.01:.1f}"))
    cands, forwards = scan_strategies(qs)
    assert [c for c in cands if not c.soft] == []
    fwd = synthetic_forwards(qs)[0]
    assert fwd.best_bid < fwd.best_ask


def test_calendar_ignores_deep_itm_put_carried_by_forward():
    # Far forward is higher (carry), so the far deep-ITM put is cheaper in price but richer in time value.
    near = quote(BYBIT, "150000", "P", bid="100290", ask="100300", forward="49650",
                 expiry=datetime(2027, 3, 26, 8, tzinfo=UTC))
    far = quote(BYBIT, "150000", "P", bid="99900", ask="99975", forward="50724",
                expiry=datetime(2027, 9, 24, 8, tzinfo=UTC))
    cands, _ = scan_strategies([near, far])
    assert [c for c in cands if c.kind == "calendar"] == []


def test_parity_forward_for_delta_chain():
    # C - P = F - K exactly at three strikes around F = 47300
    qs = []
    for k, c_mid, p_mid in (("47000", "1300", "1000"), ("47500", "1050", "1250"), ("48000", "800", "1500")):
        qs.append(quote(DELTA, k, "C", bid=str(D(c_mid) - 5), ask=str(D(c_mid) + 5), forward="47000"))
        qs.append(quote(DELTA, k, "P", bid=str(D(p_mid) - 5), ask=str(D(p_mid) + 5), forward="47000"))
    assert parity_forward(qs) == D("47300")
    final = finalize_quotes([replace(q, model=None) for q in qs], NOW)
    assert all(q.forward == D("47300") for q in final)
    assert all(q.model is not None and q.model.forward == 47300.0 for q in final)


def test_calendar_is_soft():
    near = quote(BYBIT, "48000", "C", bid="1200", ask="1210", expiry=datetime(2027, 1, 8, 8, tzinfo=UTC))
    far = quote(BYBIT, "48000", "C", bid="1100", ask="1150", expiry=datetime(2027, 1, 29, 8, tzinfo=UTC))
    cands, _ = scan_strategies([near, far])
    cal = [c for c in cands if c.kind == "calendar"]
    assert len(cal) == 1 and cal[0].soft and cal[0].gross == D("50")
