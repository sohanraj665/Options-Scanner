"""Pure parsers for Delta Exchange India public payloads.

Key normalisation: Delta sizes are in *contracts* (BTC 0.001, ETH 0.01, XAUT 0.001
underlying per contract); they are converted to underlying units here. Prices are
already per 1 unit of underlying. Tickers carry no expiry, so they are joined to
products (which carry settlement_time) by symbol.
"""

from datetime import UTC, datetime
from decimal import Decimal

from app.adapters.base import NormalizedInstrument, NormalizedTicker, OrderBook, OrderBookLevel
from app.analytics.money import to_decimal
from app.venues.registry import DataSource

SRC = DataSource.DELTA_INDIA
_TYPE = {"call_options": "C", "put_options": "P"}

# Delta publishes junk IVs (e.g. 0.01) on deep ITM strikes; treat tiny values as missing.
MIN_SANE_IV = Decimal("0.02")


def _iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _pos(value) -> Decimal | None:
    d = to_decimal(value)
    return d if d is not None and d > 0 else None


def _iv(value) -> Decimal | None:
    d = to_decimal(value)
    return d if d is not None and d >= MIN_SANE_IV else None


def parse_product(p: dict) -> NormalizedInstrument | None:
    opt = _TYPE.get(p.get("contract_type", ""))
    if opt is None or p.get("state") != "live":
        return None
    cv = to_decimal(p.get("contract_value"))
    if not cv:
        return None
    return NormalizedInstrument(
        data_source=SRC,
        source_symbol=p["symbol"],
        underlying=p["underlying_asset"]["symbol"],
        option_type=opt,
        strike=to_decimal(p["strike_price"]),
        expiry=_iso(p.get("settlement_time")),
        launch_time=_iso(p.get("launch_time")),
        contract_size=cv,
        lot_step=cv,
        min_qty=cv,
        tick_size=to_decimal(p.get("tick_size")),
        quote_currency=(p.get("quoting_asset") or {}).get("symbol", "USD"),
        settle_currency=(p.get("settling_asset") or {}).get("symbol", "USD"),
        delivery_fee_rate=to_decimal(p.get("taker_commission_rate")),
    )


def parse_ticker(t: dict, contract_value: Decimal, now: datetime) -> NormalizedTicker:
    q = t.get("quotes") or {}
    g = t.get("greeks") or {}

    def size(v) -> Decimal | None:
        n = _pos(v)
        return n * contract_value if n is not None else None

    return NormalizedTicker(
        data_source=SRC,
        source_symbol=t["symbol"],
        time=now,
        best_bid=_pos(q.get("best_bid")),
        best_bid_size=size(q.get("bid_size")),
        best_ask=_pos(q.get("best_ask")),
        best_ask_size=size(q.get("ask_size")),
        mark_price=to_decimal(t.get("mark_price")),
        index_price=_pos(t.get("spot_price")),
        underlying_price=_pos(g.get("spot")) or _pos(t.get("spot_price")),
        bid_iv=_iv(q.get("bid_iv")),
        ask_iv=_iv(q.get("ask_iv")),
        mark_iv=_iv(q.get("mark_iv")),
        delta=to_decimal(g.get("delta")),
        gamma=to_decimal(g.get("gamma")),
        vega=to_decimal(g.get("vega")),
        theta=to_decimal(g.get("theta")),
        rho=to_decimal(g.get("rho")),
    )


def parse_orderbook(
    symbol: str, result: dict, contract_value: Decimal, now: datetime
) -> OrderBook:
    def levels(rows: list) -> list[OrderBookLevel]:
        return [
            OrderBookLevel(price=Decimal(str(r["price"])), size=Decimal(str(r["size"])) * contract_value)
            for r in rows
        ]

    return OrderBook(
        data_source=SRC,
        source_symbol=symbol,
        time=now,
        bids=levels(result.get("buy", [])),
        asks=levels(result.get("sell", [])),
    )
