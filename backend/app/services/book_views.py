"""Snapshot + live order books -> order-book API view models (no I/O)."""

from datetime import datetime

from app.adapters.base import OrderBook
from app.analytics import orderbook as ob
from app.analytics.cross import pair_key
from app.analytics.engine import ScanSnapshot
from app.analytics.options import OptionQuote
from app.schemas import orderbook as bs
from app.venues.registry import DataSource, VenueProfile, get_venue


def contract_quotes(snap: ScanSnapshot | None, key: str) -> dict[DataSource, OptionQuote]:
    """Quotes of one contract (asset|expiry|strike|type) on each data source that lists it."""
    out: dict[DataSource, OptionQuote] = {}
    for q in snap.quotes if snap else []:
        if pair_key(q) == key:
            out[q.source] = q
    return out


def venue_for_source(source: DataSource, venue_code: str) -> VenueProfile:
    return get_venue("delta_india") if source is DataSource.DELTA_INDIA else get_venue(venue_code)


def contracts_view(snap: ScanSnapshot | None, venue: VenueProfile, asset: str, expiry: str) -> list[bs.ContractOut]:
    by_key: dict[str, dict[DataSource, OptionQuote]] = {}
    if asset not in venue.option_underlyings:
        allowed = {DataSource.DELTA_INDIA}
    else:
        allowed = {DataSource.DELTA_INDIA, DataSource.BYBIT}
    for q in snap.quotes if snap else []:
        if q.underlying == asset and q.expiry_date == expiry and q.source in allowed:
            by_key.setdefault(pair_key(q), {})[q.source] = q
    rows = []
    for key, qs in by_key.items():
        d, v = qs.get(DataSource.DELTA_INDIA), qs.get(DataSource.BYBIT)
        any_q = d or v
        assert any_q is not None
        rows.append(bs.ContractOut(
            key=key, strike=any_q.strike, option_type=any_q.option_type,
            delta_symbol=d.symbol if d else None, venue_symbol=v.symbol if v else None,
            delta_bid=d.bid if d else None, delta_ask=d.ask if d else None,
            venue_bid=v.bid if v else None, venue_ask=v.ask if v else None,
        ))
    rows.sort(key=lambda r: (r.strike, r.option_type))
    return rows


def _levels(rows: list[ob.Level]) -> list[bs.DepthLevelOut]:
    return [
        bs.DepthLevelOut(price=x.price, size=x.size, cum_size=x.cum_size, notional=x.notional,
                         cum_notional=x.cum_notional)
        for x in rows
    ]


def venue_book_out(
    venue: VenueProfile, q: OptionQuote | None, book: OrderBook | None, error: str | None,
) -> bs.VenueBookOut:
    out = bs.VenueBookOut(
        venue_code=venue.code, venue_name=venue.display_name, data_source=venue.data_source.value,
        source_confidence=venue.source_confidence.value, symbol=q.symbol if q else None, listed=q is not None,
        error=error if q is not None else f"{venue.display_name} does not list this contract",
    )
    if q is not None:
        out.lot_step, out.min_qty, out.mark = q.lot_step, q.min_qty, q.mark
        out.index, out.expiry = q.index or q.forward, q.expiry
    if book is None:
        return out
    st = ob.stats(book.bids, book.asks)
    out.fetched_at = book.time
    out.bids = _levels(ob.ladder(book.bids, "bid"))
    out.asks = _levels(ob.ladder(book.asks, "ask"))
    out.stats = bs.BookStatsOut(
        best_bid=st.best_bid, best_ask=st.best_ask, mid=st.mid, spread=st.spread, spread_pct=st.spread_pct,
        bid_size=st.bid_size, ask_size=st.ask_size, bid_notional=st.bid_notional, ask_notional=st.ask_notional,
        bid_levels=st.bid_levels, ask_levels=st.ask_levels, imbalance=st.imbalance,
    )
    return out


def contract_books_out(
    key: str, quotes: dict[DataSource, OptionQuote], books: list[bs.VenueBookOut], now: datetime,
) -> bs.ContractBooksOut:
    asset, expiry, strike, opt = key.split("|")
    any_q = next(iter(quotes.values()))
    return bs.ContractBooksOut(
        key=key, asset=asset, expiry_date=expiry, strike=any_q.strike, option_type=opt, books=books,
        generated_at=now,
    )
