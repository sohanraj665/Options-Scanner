"""Paper trading maths in USDT (pure, no I/O)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.analytics import paper as pm
from app.analytics.cross import match
from app.analytics.fees import get_fee_profile
from app.services.paper import _finalize
from app.services.views import VenueContext
from app.venues.registry import DataSource
from tests.factories import NOW, quote

D = Decimal
DELTA, BYBIT = DataSource.DELTA_INDIA, DataSource.BYBIT
CTX = VenueContext("coinswitch")
VENUE_FOR = {DELTA: ("delta_india", "Delta Exchange India"), BYBIT: ("coinswitch", "CoinSwitch")}


def _pair():
    qs = [
        quote(DELTA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257"),
        quote(BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3"),
    ]
    return match(qs)[0]


def _plan(qty="0.25", now=NOW):
    return pm.plan_open(_pair(), "buy_delta", D(qty), CTX.profile_for, VENUE_FOR, now, 60)


# ------------------------------------------------------------------ opening
def test_plan_open_entry_cash_margin_and_required():
    p = _plan()
    long_leg, short_leg = p.legs
    assert (long_leg.side, long_leg.venue_code, short_leg.side, short_leg.venue_code) == (
        "long", "delta_india", "short", "coinswitch")
    # Delta long: -537 x 0.25 - fee(min(4.7, 18.795) x 1.18 x 0.25 = 1.3865); USD booked 1:1 as USDT
    assert long_leg.entry.fee_usd == D("1.3865")
    assert long_leg.entry.cash_usd == D("-135.6365")
    # CoinSwitch short: +615 x 0.25 - fee(9.4282 x 0.25, GST included)
    assert short_leg.entry.fee_usd == D("2.35705")
    assert short_leg.entry.cash_usd == D("151.39295")
    # Bybit short-put IM: OTM = 47000 - 38000 = 9000;
    # max(10% x 47000 - 9000, 5% x 47000) + max(615, mark=615) = 2350 + 615 = 2965 per unit (x 0.25)
    assert short_leg.margin_usd == D("741.25") and long_leg.margin_usd == 0
    assert p.entry_cash_usdt == D("15.75645")
    assert p.margin_usdt == D("741.25")
    # paid 135.6365 + fee netted from the received premium 2.35705 + margin 741.25
    assert p.required_usdt == D("879.24355")
    # held to expiry (OTM at the forward): expected = entry cash; 33.25 days to the later (Delta) expiry
    assert p.expected_usdt == D("15.75645")
    assert p.settles_at == datetime(2027, 1, 29, 12, tzinfo=UTC) and p.days_to_settle == D("33.25")
    assert p.expected_return_pct == pytest.approx(float(D("15.75645") / D("879.24355") * 100))
    assert p.expected_annualized_pct == pytest.approx(p.expected_return_pct * 365 / 33.25)
    assert p.expected_net_usd == p.evaluation.net * D("0.25")
    assert p.qty_step == D("0.01") and p.max_qty == D("0.25")
    assert any("settle" in w for w in p.warnings)
    assert not any("INR" in w for w in p.warnings)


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


def test_plan_open_rejects_stale_quotes():
    with pytest.raises(pm.PaperError, match="stale"):
        _plan(now=NOW + timedelta(seconds=61))


def test_affordability():
    p = _plan()
    pm.check_affordable(p, D("879.24355"))
    with pytest.raises(pm.PaperError, match="needs 879.24 USDT"):
        pm.check_affordable(p, D("879.24"))
    step = _plan("0.01")
    # required per 0.01 = 879.24355 / 25 = 35.169742 USDT; 5000 / 35.169742 = 142.17 steps
    assert step.required_usdt == D("35.169742")
    assert pm.max_affordable_qty(step, D("5000")) == D("1.42")
    assert pm.max_affordable_qty(step, D("35")) == 0


# ------------------------------------------------------------------ closing & settlement
def test_exit_fill_long_sells_bid_short_buys_ask():
    pair = _pair()
    long_exit = pm.exit_fill(pair.delta, "long", D("0.25"), get_fee_profile("delta_india"))
    assert (long_exit.price, long_exit.cash_usd) == (D("529"), D("130.8635"))
    short_exit = pm.exit_fill(pair.other, "short", D("0.25"), get_fee_profile("coinswitch"))
    assert (short_exit.price, short_exit.cash_usd) == (D("620"), D("-157.35705"))


def test_settle_fill_long_and_short():
    long_settle = pm.settle_fill(
        "long", D("0.5"), D("63.41"), D("1573.41"), False, get_fee_profile("delta_india"), None,
    )
    assert long_settle.fee_usd == D("0.09283119")
    assert long_settle.cash_usd == D("31.61216881")
    short_settle = pm.settle_fill("short", D("1"), D("10"), D("1000"), False, get_fee_profile("coindcx"), None)
    assert short_settle.cash_usd == D("-10.14986")


def test_settlement_daily_exempt_and_otm():
    daily = pm.settle_fill("short", D("1"), D("10"), D("1000"), True, get_fee_profile("coinswitch"), None)
    assert daily.fee_usd == 0 and daily.cash_usd == D("-10")
    otm = pm.settle_fill("long", D("1"), D("0"), D("38000"), False, get_fee_profile("delta_india"), None)
    assert otm.cash_usd == 0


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
    assert pm.mark_fill(q, "short", D("1"), get_fee_profile("coinswitch")) is None


def test_finalize_trade_reasons_and_realized_totals():
    t0 = datetime(2027, 1, 29, 8, tzinfo=UTC)
    legs = [
        SimpleNamespace(status="settled", exit_at=t0, entry_cash_usd=D("-135.6365"), exit_cash_usd=D("140")),
        SimpleNamespace(status="closed", exit_at=t0 + timedelta(hours=4), entry_cash_usd=D("151.39295"),
                        exit_cash_usd=D("-150")),
    ]
    trade = SimpleNamespace(status="open", close_reason=None, closed_at=None, realized_usdt=None)
    _finalize(trade, legs)
    assert (trade.status, trade.close_reason, trade.closed_at) == ("closed", "mixed", t0 + timedelta(hours=4))
    assert trade.realized_usdt == D("5.75645")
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
    assert {"entry", "settlement", "wallet", "margin", "return_pct"} <= set(formulas)
    assert "fx" not in formulas
    assert (await client.get("/api/v1/paper/fx")).status_code == 404  # no INR conversion any more


def test_required_capital_counts_paid_premium_received_fee_and_margin():
    legs = [
        (D("-100"), D("2"), D("0")),  # long: paid 100 USDT incl. its 2 fee
        (D("50"), D("1"), D("300")),  # short: received 50 net of a 1 fee, margin 300
    ]
    assert pm.required_capital(legs) == D("401")


def test_return_pct_is_pnl_over_capital_and_none_when_undefined():
    assert pm.return_pct(D("4.01"), D("401")) == 1.0
    assert pm.return_pct(D("-50"), D("1000")) == -5.0
    assert pm.return_pct(None, D("1000")) is None
    assert pm.return_pct(D("10"), D("0")) is None

