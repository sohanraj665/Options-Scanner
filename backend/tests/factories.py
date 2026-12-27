"""Test helpers to build OptionQuotes without network."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.adapters.base import NormalizedInstrument, NormalizedTicker
from app.analytics.options import OptionQuote, build_quote
from app.venues.registry import DataSource

NOW = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)
D = Decimal


def quote(
    source: DataSource = DataSource.BYBIT,
    strike: str = "48000",
    opt: str = "C",
    bid: str | None = "100",
    ask: str | None = "110",
    bid_qty: str | None = "1",
    ask_qty: str | None = "1",
    index: str = "47000",
    forward: str | None = "47050",
    expiry: datetime | None = None,
    underlying: str = "BTC",
    lot: str | None = None,
    launch_days_before: int = 30,
    with_model: bool = True,
    symbol: str | None = None,
) -> OptionQuote:
    if expiry is None:
        hour = 12 if source is DataSource.DELTA_INDIA else 8
        expiry = datetime(2027, 1, 29, hour, tzinfo=UTC)
    if lot is None:
        lot = "0.001" if source is DataSource.DELTA_INDIA else "0.01"
    sym = symbol or f"{source.value}-{underlying}-{expiry:%d%b%y}-{strike}-{opt}"
    inst = NormalizedInstrument(
        data_source=source, source_symbol=sym, underlying=underlying, option_type=opt,
        strike=D(strike), expiry=expiry, launch_time=expiry - timedelta(days=launch_days_before),
        contract_size=D(lot) if source is DataSource.DELTA_INDIA else D(1), lot_step=D(lot),
        min_qty=D(lot), quote_currency="USD", settle_currency="USD",
        delivery_fee_rate=D("0.00015") if source is DataSource.BYBIT else D("0.0001"),
    )
    tick = NormalizedTicker(
        data_source=source, source_symbol=sym, time=NOW,
        best_bid=D(bid) if bid else None, best_ask=D(ask) if ask else None,
        best_bid_size=D(bid_qty) if bid_qty else None, best_ask_size=D(ask_qty) if ask_qty else None,
        mark_price=None, index_price=D(index), underlying_price=D(forward) if forward else None,
        mark_iv=D("0.6"),
    )
    q = build_quote(inst, tick, NOW, with_model=with_model)
    assert q is not None
    return q
