"""All-in costs: opening fees, closing (settlement) fees, slippage, net and ROI."""

from decimal import Decimal

from app.adapters.base import OrderBookLevel
from app.analytics import costs as ca
from app.analytics.fees import get_fee_profile, settlement_fee
from app.analytics.pricing import Leg
from app.venues.registry import DataSource
from tests.factories import quote

D = Decimal


def lv(price: str, size: str) -> OrderBookLevel:
    return OrderBookLevel(price=D(price), size=D(size))


DELTA = quote(DataSource.DELTA_INDIA, "48000", "P", bid="1000", ask="1010", ask_qty="0.2")
BYBIT = quote(DataSource.BYBIT, "48000", "P", bid="1100", ask="1110", bid_qty="0.1")
LEGS = [Leg(DELTA, "buy"), Leg(BYBIT, "sell")]
BOOKS = [
    ([lv("1000", "1")], [lv("1010", "0.2"), lv("1020", "0.3")]),
    ([lv("1100", "0.1"), lv("1090", "0.5")], [lv("1110", "1")]),
]


def profile_for(source: DataSource):
    return get_fee_profile("delta_india" if source is DataSource.DELTA_INDIA else "coinswitch")


def _settle(q, prof) -> Decimal:
    # put worth 48000 - 47050 = 950 at today's forward
    return settlement_fee(prof, D("950"), D("47000"), q.is_daily,
                          q.delivery_fee_rate if q.source is DataSource.BYBIT else None).total


def test_pair_costs_walk_both_books():
    pc = ca.pair_costs_at_qty(LEGS, D("0.4"), profile_for, BOOKS)
    s = pc.summary
    assert pc.book_based and pc.complete
    # Delta buys 0.2 @ 1010 + 0.2 @ 1020 = avg 1015; CoinSwitch sells 0.1 @ 1100 + 0.3 @ 1090 = avg 1092.5
    delta, cs = s.legs
    assert delta.slippage == D("2.0") and cs.slippage == D("3.00")  # 5 x 0.4 and 7.5 x 0.4
    # trading fees: Delta 0.01% x 47000 x 1.18 = 5.546 / unit; CoinSwitch 0.02006% x 47000 = 9.4282 / unit
    assert delta.opening_fee == D("2.21840") and cs.opening_fee == D("3.771280")
    settle = (_settle(DELTA, profile_for(DataSource.DELTA_INDIA))
              + _settle(BYBIT, profile_for(DataSource.BYBIT))) * D("0.4")
    assert s.closing_fees == settle
    assert s.gross == D("36.0")  # (1100 - 1010) x 0.4 at best prices
    assert s.total_costs == D("2.21840") + D("3.771280") + settle + D("5")
    assert s.net == s.gross - s.total_costs
    # capital = premium 1015 x 0.4 + opening fees + CoinSwitch short margin at 1092.5
    assert s.capital > D("406") + s.opening_fees
    assert s.roi_pct == float(s.net / s.capital * 100)


def test_pair_costs_without_books_have_no_slippage():
    pc = ca.pair_costs_at_qty(LEGS, D("0.1"), profile_for, None)
    assert not pc.book_based and pc.summary.slippage == 0
    assert pc.summary.gross == D("9.0")


def test_incomplete_when_books_run_out():
    assert not ca.pair_costs_at_qty(LEGS, D("0.7"), profile_for, BOOKS).complete
    assert ca.book_depth(BOOKS, LEGS) == D("0.5")  # Delta asks 0.5, CoinSwitch bids 0.6


def test_from_net_adds_costs_back_for_gross():
    legs = [ca.LegCosts("delta_india", "buy", D("1.2"), D("0.3"), D("0.5")),
            ca.LegCosts("coinswitch", "sell", D("2"), D("0"), D("0"))]
    s = ca.from_net(legs, D("10"), D("200"))
    assert s.total_costs == D("4.0") and s.gross == D("14.0") and s.roi_pct == 5.0
    assert legs[0].total == D("2.0")
