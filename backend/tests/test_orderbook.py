"""Order-book maths (pure) and single-leg paper fills against a book."""

from decimal import Decimal

import pytest

from app.adapters.base import OrderBook, OrderBookLevel
from app.analytics import orderbook as ob
from app.analytics import paper as pm
from app.analytics.fees import get_fee_profile
from app.venues.registry import DataSource
from tests.factories import NOW, quote

D = Decimal


def lv(price: str, size: str) -> OrderBookLevel:
    return OrderBookLevel(price=D(price), size=D(size))


BIDS = [lv("99", "2"), lv("100", "1"), lv("98", "0")]  # unsorted, one empty level
ASKS = [lv("103", "0.5"), lv("102", "1")]


def test_ladder_sorts_best_first_and_accumulates():
    bids = ob.ladder(BIDS, "bid")
    assert [(x.price, x.size, x.cum_size, x.notional, x.cum_notional) for x in bids] == [
        (D("100"), D("1"), D("1"), D("100"), D("100")),
        (D("99"), D("2"), D("3"), D("198"), D("298")),
    ]
    asks = ob.ladder(ASKS, "ask")
    assert [(x.price, x.cum_size, x.cum_notional) for x in asks] == [
        (D("102"), D("1"), D("102")),
        (D("103"), D("1.5"), D("153.5")),
    ]


def test_stats_spread_depth_and_imbalance():
    st = ob.stats(BIDS, ASKS)
    assert (st.best_bid, st.best_ask, st.mid, st.spread) == (D("100"), D("102"), D("101"), D("2"))
    assert st.spread_pct == pytest.approx(2 / 101 * 100)
    assert (st.bid_size, st.ask_size, st.bid_notional, st.ask_notional) == (D("3"), D("1.5"), D("298"), D("153.5"))
    assert (st.bid_levels, st.ask_levels) == (2, 2)
    assert st.imbalance == pytest.approx(1.5 / 4.5)


def test_stats_one_sided_book():
    st = ob.stats(BIDS, [])
    assert st.best_ask is None and st.mid is None and st.spread is None and st.spread_pct is None
    assert st.imbalance == 1.0


def test_walk_buy_consumes_asks_from_the_lowest():
    w = ob.walk(BIDS, ASKS, "buy", D("1.2"))
    # 1 @ 102 + 0.2 @ 103 = 122.6; vwap = 122.6 / 1.2
    assert (w.filled, w.cost, w.levels_used, w.best, w.worst) == (D("1.2"), D("122.6"), 2, D("102"), D("103"))
    assert w.vwap == D("122.6") / D("1.2")
    assert w.slippage == D("122.6") / D("1.2") - D("102")
    assert w.complete


def test_walk_sell_partial_when_book_is_thin():
    w = ob.walk(BIDS, ASKS, "sell", D("3.5"))
    assert (w.filled, w.cost, w.levels_used, w.worst) == (D("3"), D("298"), 2, D("99"))
    assert not w.complete


def test_walk_empty_side():
    w = ob.walk([], ASKS, "sell", D("1"))
    assert w.filled == 0 and w.vwap is None and w.best is None and w.slippage is None


# ------------------------------------------------------------------ single-leg paper fills
DELTA_Q = quote(DataSource.DELTA_INDIA, "38000", "P", bid="529", ask="537", bid_qty="0.3", ask_qty="0.1")
DELTA_BOOK = OrderBook(
    data_source=DataSource.DELTA_INDIA, source_symbol=DELTA_Q.symbol, time=NOW,
    bids=[lv("529", "0.3")], asks=[lv("537", "0.1"), lv("540", "0.2")],
)
PROF = get_fee_profile("delta_india")


def _single(order: str, qty: str):
    return pm.plan_single(DELTA_Q, order, D(qty), PROF, "delta_india", "Delta Exchange India", DELTA_BOOK, NOW)


def test_single_buy_walks_two_levels():
    p = _single("buy", "0.2")
    # 0.1 @ 537 + 0.1 @ 540 = 107.7 -> average 538.5
    assert p.side == "long" and p.walk.vwap == D("538.5") and p.walk.levels_used == 2
    assert p.slippage_usd == D("0.30")  # (538.5 - 537) x 0.2
    # Delta fee per unit = min(0.01% x 47000, 3.5% x 538.5) x 1.18 = 5.546; x 0.2
    assert p.entry.fee_usd == D("1.1092")
    assert p.entry.cash_usd == D("-108.8092")
    assert p.margin_usd == 0 and p.required_usdt == D("108.8092")
    assert p.book_max_qty == D("0.3")
    assert any("2 price levels" in w for w in p.warnings)


def test_single_sell_blocks_exchange_margin():
    p = _single("sell", "0.3")
    assert p.side == "short" and p.walk.vwap == D("529")
    assert p.entry.fee_usd == D("1.6638") and p.entry.cash_usd == D("157.0362")
    # max(10% x 47000 - 9000, 5% x 47000) + 529 = 2879 per unit
    assert p.margin_usd == D("863.7")
    assert p.required_usdt == D("865.3638")  # fee netted from the premium + margin


@pytest.mark.parametrize(
    "order,qty,msg",
    [("sell", "0.4", "only has 0.3"), ("buy", "0.0005", "minimum"), ("buy", "0.0015", "multiple of 0.001"),
     ("hold", "0.1", "buy or sell")],
)
def test_single_rejects(order, qty, msg):
    with pytest.raises(pm.PaperError, match=msg):
        _single(order, qty)


def test_exit_from_book_long_sells_into_bids():
    f = pm.exit_from_book(DELTA_Q, "long", D("0.2"), PROF, DELTA_BOOK)
    assert f.price == D("529") and f.fee_usd == D("1.1092") and f.cash_usd == D("104.6908")
    assert pm.book_exit(DELTA_Q, "long", D("0.2"), PROF, DELTA_BOOK)[1] == 0  # one level: no slippage


def test_single_max_affordable_is_capped_by_book_depth():
    p = _single("buy", "0.1")
    assert pm.single_max_affordable(p, D("1000000")) == D("0.3")
    # 0.1 @ 537 costs 53.7 + fee 0.5546 = 54.2546 -> 0.542546 per 0.001 lot; 100 / 0.542546 = 184.3 lots
    assert pm.single_max_affordable(p, D("100")) == D("0.184")


# ------------------------------------------------------------------ limit orders
def test_walk_with_limit_only_takes_levels_at_or_better():
    assert ob.walk(BIDS, ASKS, "buy", D("1"), limit=D("102")).vwap == D("102")
    part = ob.walk(BIDS, ASKS, "buy", D("1.2"), limit=D("102"))
    assert part.filled == D("1") and not part.complete
    sell = ob.walk(BIDS, ASKS, "sell", D("3"), limit=D("99.5"))
    assert sell.filled == D("1") and sell.worst == D("100")


def test_marketable_limit_fills_now_at_book_prices():
    p = pm.plan_single(DELTA_Q, "buy", D("0.2"), PROF, "delta_india", "Delta", DELTA_BOOK, NOW, limit=D("540"))
    assert p.walk.vwap == D("538.5") and p.entry.cash_usd == D("-108.8092")  # same as the market order


def test_limit_better_than_the_book_is_not_marketable():
    with pytest.raises(pm.NotMarketable, match="would wait"):
        pm.plan_single(DELTA_Q, "buy", D("0.2"), PROF, "delta_india", "Delta", DELTA_BOOK, NOW, limit=D("538"))


BYBIT_Q = quote(DataSource.BYBIT, "38000", "P", bid="615", ask="620")
BYBIT_BOOK = OrderBook(data_source=DataSource.BYBIT, source_symbol=BYBIT_Q.symbol, time=NOW,
                       bids=[lv("615", "1")], asks=[lv("620", "1")])
CS = get_fee_profile("coinswitch")


def test_resting_limit_fills_at_its_price_with_maker_fee():
    p = pm.plan_single(BYBIT_Q, "sell", D("0.25"), CS, "coinswitch", "CoinSwitch", BYBIT_BOOK, NOW,
                       limit=D("615"), resting=True)
    assert p.slippage_usd == 0
    # CoinSwitch maker 0.01534% x 47000 = 7.2098 per unit (GST included) x 0.25
    assert p.entry.price == D("615") and p.entry.fee_usd == D("1.80245")
    assert p.entry.cash_usd == D("151.94755")
    assert p.margin_usd == D("741.25")  # (2350 + 615) x 0.25


def test_limit_reserve_covers_the_fill_at_taker_fee():
    # sell 0.25 @ 620 on CoinSwitch: taker fee 9.4282 x 0.25 + margin (2350 + 620) x 0.25
    assert pm.limit_reserve(BYBIT_Q, "sell", D("0.25"), D("620"), CS) == D("744.85705")
    # buy 0.1 @ 530 on Delta: premium 53 + fee 5.546 x 0.1
    assert pm.limit_reserve(DELTA_Q, "buy", D("0.1"), D("530"), PROF) == D("53.5546")


def test_resting_needs_a_limit():
    with pytest.raises(ValueError):
        pm.plan_single(DELTA_Q, "buy", D("0.1"), PROF, "delta_india", "Delta", DELTA_BOOK, NOW, resting=True)


def test_single_order_in_limit_validation():
    from pydantic import ValidationError

    from app.schemas.paper import SingleOrderIn

    base = dict(key="BTC|2027-01-29|38000|P", venue="delta_india", side="buy", qty="0.1")
    with pytest.raises(ValidationError):
        SingleOrderIn(**base, order_type="limit")
    assert SingleOrderIn(**base, limit_price="500").limit_price is None  # market ignores a price
    assert SingleOrderIn(**base, order_type="limit", limit_price="500").limit_price == D("500")


def test_sell_at_chosen_leverage_blocks_more_margin():
    p = pm.plan_single(BYBIT_Q, "sell", D("0.25"), CS, "coinswitch", "CoinSwitch", BYBIT_BOOK, NOW,
                       leverage=D("5"))
    assert p.margin_usd == D("2350") and p.risk is not None and p.risk.leverage == D("5.00")
    assert p.required_usdt == D("2352.35705")  # margin + CoinSwitch fee 2.35705
    assert pm.limit_reserve(BYBIT_Q, "sell", D("0.25"), D("620"), CS, D("5")) == D("2352.35705")
    capped = pm.plan_single(BYBIT_Q, "sell", D("0.25"), CS, "coinswitch", "CoinSwitch", BYBIT_BOOK, NOW,
                            leverage=D("50"))
    assert capped.margin_usd == D("741.25") and any("maximum" in w for w in capped.warnings)
