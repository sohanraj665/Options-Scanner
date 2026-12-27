"""Parser tests using payload shapes captured from the live public APIs (2026-12-27)."""

from datetime import UTC, datetime
from decimal import Decimal

from app.adapters.bybit import parse as bybit
from app.adapters.delta_india import parse as delta

NOW = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)

BYBIT_INSTRUMENT = {
    "symbol": "BTC-24SEP27-35000-P-USDT", "status": "Trading", "baseCoin": "BTC", "quoteCoin": "USDT",
    "settleCoin": "USDT", "optionsType": "Put", "launchTime": "1796427600000",
    "deliveryTime": "1821772800000", "deliveryFeeRate": "0.00015",
    "priceFilter": {"minPrice": "1", "maxPrice": "1110000", "tickSize": "5"},
    "lotSizeFilter": {"maxOrderQty": "500", "minOrderQty": "0.01", "qtyStep": "0.01"},
}
BYBIT_TICKER = {
    "symbol": "BTC-26DEC26-47000-P-USDT", "bid1Price": "0", "bid1Size": "0", "bid1Iv": "0",
    "ask1Price": "955", "ask1Size": "1.5", "ask1Iv": "0.61", "markPrice": "949.61532257",
    "indexPrice": "47151.90760977", "markIv": "0.5937", "underlyingPrice": "47166.11007858",
    "delta": "-0.46353971", "gamma": "0.00015355", "vega": "17.31456408", "theta": "-164.90550375",
}
DELTA_PRODUCT = {
    "id": 173617, "symbol": "P-BTC-48200-291226", "contract_type": "put_options", "strike_price": "48200",
    "settlement_time": "2026-12-29T12:00:00Z", "contract_value": "0.001", "tick_size": "0.1",
    "state": "live", "launch_time": "2026-12-26T22:40:13Z", "taker_commission_rate": "0.0001",
    "underlying_asset": {"symbol": "BTC"}, "settling_asset": {"symbol": "USD"},
    "quoting_asset": {"symbol": "USD"},
}
DELTA_TICKER = {
    "symbol": "P-BTC-93000-290127", "spot_price": "49374.3", "mark_price": "43655.27168928",
    "quotes": {"ask_iv": "0.01", "bid_iv": "0.01", "mark_iv": "0.82352859", "ask_size": "7198",
               "best_ask": "43621", "best_bid": "43179", "bid_size": "10765"},
    "greeks": {"delta": "-0.99216826", "theta": "-3.96043633", "spot": "49372.6", "gamma": "0.00000175",
               "rho": "-84.80889931", "vega": "3.21376088"},
}


def test_bybit_symbol():
    assert bybit.parse_symbol("BTC-29JAN27-48000-C-USDT") == ("BTC", Decimal("48000"), "C")


def test_bybit_instrument():
    inst = bybit.parse_instrument(BYBIT_INSTRUMENT)
    assert inst.strike == Decimal("35000") and inst.option_type == "P"
    assert inst.expiry == datetime(2027, 9, 24, 8, 0, tzinfo=UTC)
    assert inst.lot_step == Decimal("0.01") and inst.delivery_fee_rate == Decimal("0.00015")


def test_bybit_ticker_zero_means_no_quote():
    t = bybit.parse_ticker(BYBIT_TICKER, NOW)
    assert t.best_bid is None and t.best_bid_size is None and t.bid_iv is None
    assert t.best_ask == Decimal("955") and t.best_ask_size == Decimal("1.5")
    assert t.underlying_price == Decimal("47166.11007858")


def test_delta_product():
    inst = delta.parse_product(DELTA_PRODUCT)
    assert inst.expiry == datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    assert inst.contract_size == Decimal("0.001") and inst.lot_step == Decimal("0.001")
    assert inst.underlying == "BTC" and inst.option_type == "P" and inst.strike == Decimal("48200")


def test_delta_ticker_sizes_converted_from_contracts():
    t = delta.parse_ticker(DELTA_TICKER, Decimal("0.001"), NOW)
    assert t.best_bid_size == Decimal("10.765")  # 10765 contracts x 0.001 BTC
    assert t.best_ask_size == Decimal("7.198")
    assert t.bid_iv is None and t.ask_iv is None  # junk 0.01 IVs dropped
    assert t.mark_iv == Decimal("0.82352859")


def test_delta_orderbook_sizes_converted():
    res = {"buy": [{"size": 10799, "price": "43327.0"}], "sell": [{"size": 7220, "price": "43771.0"}]}
    book = delta.parse_orderbook("P-BTC-93000-290127", res, Decimal("0.001"), NOW)
    assert book.bids[0].size == Decimal("10.799") and book.asks[0].price == Decimal("43771.0")
