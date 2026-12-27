"""Paper trading maths, INR conversion and the CoinDCX USDT/INR parser (pure, no I/O)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.adapters.fx.coindcx import parse_usdt_inr
from app.analytics import paper as pm
from app.analytics.cross import match
from app.analytics.fees import get_fee_profile
from app.analytics.fx import UsdtInrQuote, fixed_rate, usdt_rate, venue_rates
from app.services.paper import _finalize
from app.services.views import VenueContext
from app.venues.registry import DataSource
from tests.factories import NOW, quote

D = Decimal
DELTA, BYBIT = DataSource.DELTA_INDIA, DataSource.BYBIT
USDT = UsdtInrQuote(bid=D("97.27"), ask=D("97.53"), as_of=NOW)
RATES = venue_rates(D("85"), USDT, ["coinswitch", "shark_exchange", "coindcx"])
CTX = VenueContext("coinswitch")
VENUE_FOR = {DELTA: ("delta_india", "Delta Exchange India"), BYBIT: ("coinswitch", "CoinSwitch")}
MARGIN = D("0.15")


def _pair():
    qs = [
        quote(DELTA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257"),
        quote(BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3"),
    ]
    return match(qs)[0]


def _plan(qty="0.25", rates=RATES, now=NOW):
    return pm.plan_open(_pair(), "buy_delta", D(qty), CTX.profile_for, VENUE_FOR, rates, MARGIN, now, 60)


# ------------------------------------------------------------------ FX
def test_fx_converts_on_executable_side():
    r = RATES["coinswitch"]
    assert r.to_inr(D("100")) == D("9727.00")  # received -> bid
    assert r.to_inr(D("-100")) == D("-9753.00")  # paid -> ask
    assert r.mid == D("97.40")


def test_delta_rate_is_fixed_and_coindcx_first_party():
    d = RATES["delta_india"]
    assert (d.bid, d.ask, d.kind, d.pair) == (D("85"), D("85"), "fixed", "USD/INR")
    assert RATES["coindcx"].kind == "live"
    assert RATES["coinswitch"].kind == "proxy" and RATES["shark_exchange"].kind == "proxy"


def test_no_usdt_quote_means_only_delta_has_a_rate():
    assert set(venue_rates(D("85"), None, ["coinswitch"])) == {"delta_india"}
    assert fixed_rate("delta_india", D("85")).to_inr(D("-2")) == D("-170")
    assert usdt_rate("coindcx", USDT, True).to_inr(D("1")) == D("97.27")


# ------------------------------------------------------------------ opening
def test_plan_open_entry_cash_margin_and_required():
    p = _plan()
    long_leg, short_leg = p.legs
    assert (long_leg.side, long_leg.venue_code, short_leg.side, short_leg.venue_code) == (
        "long", "delta_india", "short", "coinswitch")
    # Delta long: -537 x 0.25 - fee(min(4.7, 18.795) x 1.18 x 0.25 = 1.3865), INR at fixed 85
    assert long_leg.entry.fee_usd == D("1.3865")
    assert long_leg.entry.cash_usd == D("-135.6365")
    assert long_leg.entry.cash_inr == D("-11529.1025")
    # CoinSwitch short: +615 x 0.25 - fee(9.4282 x 0.25, GST included), INR at bid 97.27
    assert short_leg.entry.fee_usd == D("2.35705")
    assert short_leg.entry.cash_usd == D("151.39295")
    assert short_leg.entry.cash_inr == D("14725.9922465")
    assert short_leg.entry.fx == D("97.27")
    # margin 15% x 47000 x 0.25 = 1762.5 USD at ask 97.53
    assert short_leg.margin_inr == D("171896.625") and long_leg.margin_inr == 0
    assert p.entry_cash_inr == D("3196.8897465")
    assert p.required_inr == D("183654.9977535")
    assert p.expected_net_usd == p.evaluation.net * D("0.25")
    assert p.qty_step == D("0.01") and p.max_qty == D("0.25")
    assert any("settle" in w for w in p.warnings) and any("INR" in w for w in p.warnings)


@pytest.mark.parametrize(
    ("qty", "msg"),
    [("0.015", "multiple of 0.01"), ("0.26", "only 0.25"), ("0", "positive"), ("0.001", "minimum")],
)
def test_plan_open_rejects_bad_quantities(qty, msg):
    with pytest.raises(pm.PaperError, match=msg):
        _plan(qty)


def test_limits_step_min_and_top_of_book():
    lim = pm.limits(_pair(), "buy_delta")
    # LCM(0.001 Delta, 0.01 Bybit) = 0.01; min(Delta ask 0.257, Bybit bid 1.37) floored to 0.01
    assert (lim.qty_step, lim.min_qty, lim.max_qty) == (D("0.01"), D("0.01"), D("0.25"))


def test_plan_open_rejects_stale_quotes_and_missing_fx():
    with pytest.raises(pm.PaperError, match="stale"):
        _plan(now=NOW + timedelta(seconds=61))
    with pytest.raises(pm.PaperError, match="INR rate"):
        _plan(rates={"delta_india": RATES["delta_india"]})


def test_affordability():
    p = _plan()
    pm.check_affordable(p, D("183654.9977535"))
    with pytest.raises(pm.PaperError, match="needs"):
        pm.check_affordable(p, D("183654"))
    step = _plan("0.01")
    # required per 0.01 = 183654.9977535 / 25 = 7346.19991014
    assert pm.max_affordable_qty(step, D("200000")) == D("0.27")
    assert pm.max_affordable_qty(step, D("7346")) == 0


# ------------------------------------------------------------------ closing & settlement
def test_exit_fill_long_sells_bid_short_buys_ask():
    pair = _pair()
    long_exit = pm.exit_fill(pair.delta, "long", D("0.25"), get_fee_profile("delta_india"), RATES["delta_india"])
    assert (long_exit.price, long_exit.cash_usd, long_exit.cash_inr) == (D("529"), D("130.8635"), D("11123.3975"))
    short_exit = pm.exit_fill(pair.other, "short", D("0.25"), get_fee_profile("coinswitch"), RATES["coinswitch"])
    assert (short_exit.price, short_exit.cash_usd) == (D("620"), D("-157.35705"))
    assert short_exit.cash_inr == D("-15347.0330865")  # paid -> ask 97.53


def test_settle_fill_long_and_short():
    long_settle = pm.settle_fill(
        "long", D("0.5"), D("63.41"), D("1573.41"), False, get_fee_profile("delta_india"), None,
        RATES["delta_india"],
    )
    assert long_settle.fee_usd == D("0.09283119")
    assert long_settle.cash_usd == D("31.61216881")
    assert long_settle.cash_inr == D("2687.03434885")
    short_settle = pm.settle_fill(
        "short", D("1"), D("10"), D("1000"), False, get_fee_profile("coindcx"), None, RATES["coindcx"],
    )
    assert short_settle.cash_usd == D("-10.14986")
    assert short_settle.cash_inr == D("-989.9158458")


def test_settlement_daily_exempt_and_otm():
    daily = pm.settle_fill("short", D("1"), D("10"), D("1000"), True, get_fee_profile("coinswitch"), None,
                           RATES["coinswitch"])
    assert daily.fee_usd == 0 and daily.cash_usd == D("-10")
    otm = pm.settle_fill("long", D("1"), D("0"), D("38000"), False, get_fee_profile("delta_india"), None,
                         RATES["delta_india"])
    assert otm.cash_usd == 0 and otm.cash_inr == 0


def test_intrinsic_underlying_and_twap():
    assert pm.intrinsic(D("1510"), "C", D("1573.41")) == D("63.41")
    assert pm.intrinsic(D("1600"), "P", D("1573.41")) == D("26.59")
    assert pm.intrinsic(D("1600"), "C", D("1573.41")) == 0
    assert pm.underlying_from_value(D("1510"), "C", D("63.41")) == D("1573.41")
    assert pm.underlying_from_value(D("1600"), "P", D("26.59")) == D("1573.41")
    assert pm.underlying_from_value(D("1600"), "C", D("0")) is None
    assert pm.twap([D("100"), D("102"), D("104")]) == D("102")
    assert pm.twap([]) is None


def test_mark_fill_values_short_leg_at_mark():
    q = quote(BYBIT, "38000", "P", bid=None, ask=None)
    assert pm.mark_fill(q, "short", D("1"), get_fee_profile("coinswitch"), RATES["coinswitch"]) is None


def test_finalize_trade_reasons_and_realized_totals():
    t0 = datetime(2027, 1, 29, 8, tzinfo=UTC)
    legs = [
        SimpleNamespace(status="settled", exit_at=t0, entry_cash_usd=D("-135.6365"), exit_cash_usd=D("140"),
                        entry_cash_inr=D("-11529.1025"), exit_cash_inr=D("11900")),
        SimpleNamespace(status="closed", exit_at=t0 + timedelta(hours=4), entry_cash_usd=D("151.39295"),
                        exit_cash_usd=D("-150"), entry_cash_inr=D("14725.9922465"), exit_cash_inr=D("-14629.5")),
    ]
    trade = SimpleNamespace(status="open", close_reason=None, closed_at=None, realized_usd=None, realized_inr=None)
    _finalize(trade, legs)
    assert (trade.status, trade.close_reason, trade.closed_at) == ("closed", "mixed", t0 + timedelta(hours=4))
    assert trade.realized_usd == D("5.75645")
    assert trade.realized_inr == D("467.3897465")
    still_open = SimpleNamespace(status="open")
    _finalize(trade2 := SimpleNamespace(status="open"), [legs[0], still_open])
    assert trade2.status == "open"


# ------------------------------------------------------------------ API (no DB)
async def test_paper_api_disabled_and_validation(client):
    assert (await client.post("/api/v1/paper/accounts")).status_code == 503
    acc = "00000000-0000-4000-8000-000000000000"
    assert (await client.get(f"/api/v1/paper/accounts/{acc}")).status_code == 503
    assert (await client.get("/api/v1/paper/accounts/not-a-uuid")).status_code == 422
    body = {"key": "BTC|2027-01-29|38000|P", "direction": "buy_delta", "qty": "-1"}
    assert (await client.post(f"/api/v1/paper/accounts/{acc}/trades", json=body)).status_code == 422
    formulas = (await client.get("/api/v1/paper/methodology")).json()["formulas"]
    assert {"entry", "settlement", "fx", "margin"} <= set(formulas)


# ------------------------------------------------------------------ CoinDCX parser
def test_parse_usdt_inr():
    rows = [
        {"market": "BTCINR", "bid": "1", "ask": "2"},
        {"market": "USDTINR", "bid": "97.2700000000", "ask": "97.5300000000", "timestamp": 1798347270},
    ]
    t = parse_usdt_inr(rows, NOW)
    assert (t.bid, t.ask) == (D("97.27"), D("97.53"))
    assert t.time == datetime.fromtimestamp(1798347270, UTC)
    with pytest.raises(ValueError, match="missing"):
        parse_usdt_inr(rows[:1], NOW)
    with pytest.raises(ValueError, match="bad"):
        parse_usdt_inr([{"market": "USDTINR", "bid": "98", "ask": "97"}], NOW)


def test_required_capital_counts_paid_premium_received_fee_and_margin():
    legs = [
        (D("-1000"), D("2"), D("85"), D("0")),  # long: paid 1000 INR incl. fee
        (D("500"), D("1"), D("97"), D("3000")),  # short: received 500 net, fee 1 USD at 97, margin 3000
    ]
    assert pm.required_capital_inr(legs) == D("4097")


def test_return_pct_is_pnl_over_capital_and_none_when_undefined():
    assert pm.return_pct(D("41.97"), D("4097")) == pytest.approx(1.0244081)
    assert pm.return_pct(D("-50"), D("1000")) == -5.0
    assert pm.return_pct(None, D("1000")) is None
    assert pm.return_pct(D("10"), D("0")) is None

