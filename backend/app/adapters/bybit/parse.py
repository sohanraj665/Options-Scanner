"""Pure parsers for Bybit v5 public option payloads.

Symbol format: BASE-DDMMMYY-STRIKE-C|P-USDT, e.g. BTC-29JAN27-48000-C-USDT.
Bybit has no strike field, so the strike is parsed from the symbol. Quantities are
already in base-coin units. Empty strings and "0" quotes mean "no quote".
"""

from datetime import datetime
from decimal import Decimal

from app.adapters.base import NormalizedInstrument, NormalizedTicker, OrderBook, OrderBookLevel
from app.analytics.money import to_decimal
from app.core.timeutil import from_epoch_ms
from app.venues.registry import DataSource

SRC = DataSource.BYBIT


def parse_symbol(symbol: str) -> tuple[str, Decimal, str]:
    """-> (base, strike, 'C'|'P')"""
    parts = symbol.split("-")
    if len(parts) < 4 or parts[3] not in ("C", "P"):
        raise ValueError(f"unexpected Bybit option symbol: {symbol!r}")
    return parts[0], Decimal(parts[2]), parts[3]


def _quote(value: str | None) -> Decimal | None:
    d = to_decimal(value)
    return d if d is not None and d > 0 else None


def parse_instrument(row: dict) -> NormalizedInstrument | None:
    if row.get("status") != "Trading":
        return None
    base, strike, opt = parse_symbol(row["symbol"])
    lot = row.get("lotSizeFilter", {})
    step = to_decimal(lot.get("qtyStep")) or Decimal("0.01")
    return NormalizedInstrument(
        data_source=SRC,
        source_symbol=row["symbol"],
        underlying=row.get("baseCoin") or base,
        option_type=opt,
        strike=strike,
        expiry=from_epoch_ms(row["deliveryTime"]),
        launch_time=from_epoch_ms(row["launchTime"]) if row.get("launchTime") else None,
        contract_size=Decimal("1"),
        lot_step=step,
        min_qty=to_decimal(lot.get("minOrderQty")) or step,
        tick_size=to_decimal(row.get("priceFilter", {}).get("tickSize")),
        quote_currency=row.get("quoteCoin") or "USDT",
        settle_currency=row.get("settleCoin") or "USDT",
        delivery_fee_rate=to_decimal(row.get("deliveryFeeRate")),
    )


def parse_ticker(row: dict, now: datetime) -> NormalizedTicker:
    return NormalizedTicker(
        data_source=SRC,
        source_symbol=row["symbol"],
        time=now,
        best_bid=_quote(row.get("bid1Price")),
        best_bid_size=_quote(row.get("bid1Size")),
        best_ask=_quote(row.get("ask1Price")),
        best_ask_size=_quote(row.get("ask1Size")),
        mark_price=to_decimal(row.get("markPrice")),
        index_price=_quote(row.get("indexPrice")),
        underlying_price=_quote(row.get("underlyingPrice")),
        bid_iv=_quote(row.get("bid1Iv")),
        ask_iv=_quote(row.get("ask1Iv")),
        mark_iv=_quote(row.get("markIv")),
        delta=to_decimal(row.get("delta")),
        gamma=to_decimal(row.get("gamma")),
        vega=to_decimal(row.get("vega")),
        theta=to_decimal(row.get("theta")),
    )


def parse_orderbook(symbol: str, result: dict, now: datetime) -> OrderBook:
    def levels(rows: list) -> list[OrderBookLevel]:
        return [OrderBookLevel(price=Decimal(p), size=Decimal(s)) for p, s in rows]

    return OrderBook(
        data_source=SRC,
        source_symbol=symbol,
        time=now,
        bids=levels(result.get("b", [])),
        asks=levels(result.get("a", [])),
    )
