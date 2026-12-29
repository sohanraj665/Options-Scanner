"""Short-option margin and return-on-capital maths (pure)."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.analytics import margin as mg

D = Decimal


def test_bybit_published_example():
    # Bybit help centre, Example 5: index 30,000, call strike 31,000 (OTM 1,000), mark 300, entry 350
    # IM' = max(10% x 30000 - 1000, 5% x 30000) + max(350, 300) = 2000 + 350 = 2350
    assert mg.short_margin_per_unit("BTC", "C", D("31000"), D("30000"), D("350"), D("300")) == D("2350")


def test_otm_call_uses_max_im_minus_otm():
    # max(5000 - 2000, 2500) + max(400, 450) = 3450; MM = 1500 + 450 + 100 = 2050
    assert mg.short_margin_per_unit("BTC", "C", D("52000"), D("50000"), D("400"), D("450")) == D("3450")


def test_deep_otm_floor_and_maintenance_margin_can_bind():
    # ETH: IM' = max(300 - 1500, 150) + 1 = 151; MM = max(5% x 3000, 5% x 1) + 1 + 0.2% x 3000 = 157
    assert mg.short_margin_per_unit("ETH", "P", D("1500"), D("3000"), D("1"), D("1")) == D("157")


def test_itm_xaut_put_without_mark():
    # OTM 0: max(15% x 2600, 10% x 2600) + 110 = 500; MM = 195 + 110 + 5.2 = 310.2
    assert mg.short_margin_per_unit("XAUT", "P", D("2700"), D("2600"), D("110"), None) == D("500")


def test_unknown_asset_uses_conservative_factors():
    assert mg.factors_for("SOL") == mg.FALLBACK
    assert mg.factors_for("btc") == mg.FACTORS["BTC"]


def test_otm_amount():
    assert mg.otm_amount("C", D("110"), D("100")) == D("10")
    assert mg.otm_amount("C", D("90"), D("100")) == 0
    assert mg.otm_amount("P", D("90"), D("100")) == D("10")
    assert mg.otm_amount("P", D("110"), D("100")) == 0


def test_capital_and_return_on_capital():
    capital = mg.capital_per_unit(D("57"), D("4.75"), D("2610"))
    assert capital == D("2671.75")
    assert mg.return_on_capital_pct(D("52.25"), capital) == pytest.approx(52.25 / 2671.75 * 100)
    assert mg.return_on_capital_pct(D("1"), D("0")) is None


def test_days_and_simple_annualisation():
    a = datetime(2026, 12, 27, 6, tzinfo=UTC)
    b = datetime(2027, 1, 29, 12, tzinfo=UTC)
    assert mg.days_between(a, b) == D("33.25")
    assert mg.annualized_pct(2.0, D("36.5")) == pytest.approx(20.0)
    assert mg.annualized_pct(2.0, D("0.03")) is None  # under one hour left
    assert mg.annualized_pct(None, D("10")) is None


def test_coinswitch_floor_matches_observed_margin():
    # observed: 1 ETH short on CoinSwitch blocks ~190-195 USDT at ETH 1547; OTM Bybit formula gives 83.444
    otm = mg.venue_short_margin_per_unit("coinswitch", "ETH", "P", D("1300"), D("1547"), D("3"), D("3"))
    assert otm == D("193.375")
    shark = mg.venue_short_margin_per_unit("shark_exchange", "ETH", "P", D("1300"), D("1547"), D("3"), D("3"))
    assert shark == D("83.444")
    # deep ITM: the Bybit formula is already above the floor
    itm = mg.venue_short_margin_per_unit("coinswitch", "ETH", "P", D("1800"), D("1547"), D("260"), D("258"))
    assert itm == mg.short_margin_per_unit("ETH", "P", D("1800"), D("1547"), D("260"), D("258")) == D("414.7")


def test_coinswitch_floor_is_eth_only():
    btc = mg.venue_short_margin_per_unit("coinswitch", "BTC", "P", D("38000"), D("47000"), D("615"), D("615"))
    assert btc == mg.short_margin_per_unit("BTC", "P", D("38000"), D("47000"), D("615"), D("615"))


# ------------------------------------------------------------------ chosen leverage on a short leg
def _btc_put(leverage):
    # sell 0.25 BTC 38000P at 615, index 47000; exchange minimum margin 2965 x 0.25 = 741.25
    return mg.short_leverage("P", D("38000"), D("47000"), D("615"), D("0.25"), D("741.25"), leverage)


def test_leverage_posts_more_margin_than_the_minimum():
    r = _btc_put(D("5"))
    assert r.position_value == D("11750.00")  # 47000 x 0.25
    assert r.max_leverage == D("15.85")  # 11750 / 741.25 = 15.85...
    assert r.margin == D("2350") and r.leverage == D("5.00") and not r.capped
    # loss at expiry = margin when the put is worth 615 + 2350 / 0.25 = 10015 -> BTC at 27985
    assert r.wipeout_underlying == D("27985")
    assert r.wipeout_distance_pct == pytest.approx(-40.457446808510635)
    assert r.max_loss == D("9346.25")  # (38000 - 615) x 0.25


def test_leverage_above_the_maximum_is_capped_to_the_exchange_minimum():
    r = _btc_put(D("20"))
    assert r.capped and r.margin == D("741.25") and r.leverage == D("15.85")
    assert r.wipeout_underlying == D("34420")  # 38000 - (615 + 2965)
    assert _btc_put(None).margin == D("741.25") and not _btc_put(None).capped


def test_short_call_has_unlimited_max_loss():
    r = mg.short_leverage("C", D("52000"), D("50000"), D("400"), D("1"), D("3450"), D("2"))
    assert r.margin == D("25000") and r.wipeout_underlying == D("77400") and r.max_loss is None


def test_put_that_cannot_lose_its_margin_has_no_wipeout_price():
    r = mg.short_leverage("P", D("1000"), D("1500"), D("10"), D("1"), D("100"), D("1"))
    assert r.margin == D("1500") and r.wipeout_underlying is None and r.max_loss == D("990")
