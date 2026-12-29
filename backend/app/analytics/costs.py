"""All-in trading costs and net ROI (pure, Decimal).

Every trade is broken down the same way, on both exchanges:

    opening fees   = trading fee of every leg when it is opened (incl. GST)
    closing fees   = trading fee to close a leg early, or the settlement fee if it is held to expiry
    slippage       = |average fill - best price| x qty, at opening and at closing
    total costs    = opening fees + closing fees + slippage
    net P&L        = sum of every leg's cash flows (what the wallet actually gains or loses)
    gross P&L      = net P&L + total costs   (the result at best prices with no fees)
    net ROI %      = net P&L / capital x 100, capital = premium paid + opening fees + short margin

Scanner estimates use the live order books: each leg's quantity is walked through the book, so
slippage grows as the quantity outgrows the best level.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.adapters.base import OrderBookLevel
from app.analytics import orderbook as ob
from app.analytics.fees import FeeProfile, settlement_fee, trading_fee
from app.analytics.margin import return_on_capital_pct, venue_short_margin_per_unit
from app.analytics.pricing import Leg
from app.venues.registry import DataSource

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class LegCosts:
    """One leg's costs on its exchange (USDT)."""

    venue_code: str
    side: str  # buy | sell  (long | short)
    opening_fee: Decimal
    closing_fee: Decimal
    slippage: Decimal  # opening + closing

    @property
    def total(self) -> Decimal:
        return self.opening_fee + self.closing_fee + self.slippage


@dataclass(frozen=True, slots=True)
class CostSummary:
    gross: Decimal
    opening_fees: Decimal
    closing_fees: Decimal
    slippage: Decimal
    total_costs: Decimal
    net: Decimal
    capital: Decimal
    roi_pct: float | None
    legs: tuple[LegCosts, ...]


def _totals(legs: Sequence[LegCosts]) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    opening = sum((lg.opening_fee for lg in legs), ZERO)
    closing = sum((lg.closing_fee for lg in legs), ZERO)
    slip = sum((lg.slippage for lg in legs), ZERO)
    return opening, closing, slip, opening + closing + slip


def from_net(legs: Sequence[LegCosts], net: Decimal, capital: Decimal) -> CostSummary:
    """Breakdown of a known result (paper trades: net = the legs' cash flows, costs already inside)."""
    opening, closing, slip, total = _totals(legs)
    return CostSummary(net + total, opening, closing, slip, total, net, capital,
                       return_on_capital_pct(net, capital), tuple(legs))


def from_gross(legs: Sequence[LegCosts], gross: Decimal, capital: Decimal) -> CostSummary:
    """Breakdown of an estimate that starts from the result at best prices (scanner)."""
    opening, closing, slip, total = _totals(legs)
    net = gross - total
    return CostSummary(gross, opening, closing, slip, total, net, capital,
                       return_on_capital_pct(net, capital), tuple(legs))


# ------------------------------------------------------------------ scanner estimate at a quantity
Book = tuple[list[OrderBookLevel], list[OrderBookLevel]]  # (bids, asks)


@dataclass(frozen=True, slots=True)
class PairCosts:
    qty: Decimal
    summary: CostSummary
    book_based: bool  # True: slippage from the live books; False: best price assumed for the whole qty
    complete: bool  # False: the books do not hold this quantity


def pair_costs_at_qty(
    legs: Sequence[Leg], qty: Decimal, profile_for: Callable[[DataSource], FeeProfile],
    books: Sequence[Book | None] | None = None,
) -> PairCosts:
    """Opening fees, settlement (closing) fees, slippage, net and ROI for `qty` of a cross pair.

    Each leg is filled by walking its book (buy takes asks, sell takes bids). Held to expiry,
    the closing cost is the settlement fee at today's forward; there is no closing slippage.
    Without books, the whole quantity is assumed to fill at the best price.
    """
    leg_costs: list[LegCosts] = []
    gross = premium = margin = ZERO
    book_based = complete = True
    for i, leg in enumerate(legs):
        q = leg.quote
        best = leg.price
        if best is None:
            raise ValueError(f"no executable price for {q.symbol}")
        book = books[i] if books is not None and i < len(books) else None
        avg = best
        if book is not None and (book[0] or book[1]):
            w = ob.walk(book[0], book[1], leg.side, qty)
            complete = complete and w.complete
            if w.vwap is not None:
                avg = w.vwap
        else:
            book_based = False
        prof = profile_for(q.source)
        idx = q.index or q.forward or q.strike
        open_fee = trading_fee(prof, avg, idx).total * qty
        fwd = q.forward or q.index or q.strike
        settle = settlement_fee(prof, q.intrinsic_at(fwd), idx, q.is_daily,
                                q.delivery_fee_rate if q.source is DataSource.BYBIT else None).total * qty
        slip = abs(avg - best) * qty
        leg_costs.append(LegCosts(prof.venue_code, leg.side, open_fee, settle, slip))
        # gross at best prices: + premium received on the sell, - premium paid on the buy
        gross += best * qty if leg.side == "sell" else -best * qty
        if leg.side == "buy":
            premium += avg * qty
        else:
            margin += venue_short_margin_per_unit(
                prof.venue_code, q.underlying, q.option_type, q.strike, idx, avg, q.mark) * qty
    # held to expiry both legs pay out the same intrinsic value, so gross = the price difference
    opening, _, _, _ = _totals(leg_costs)
    capital = premium + opening + margin
    return PairCosts(qty, from_gross(leg_costs, gross, capital), book_based, complete)


def book_depth(books: Sequence[Book | None], legs: Sequence[Leg]) -> Decimal | None:
    """Largest quantity every leg's book side can fill (None without books)."""
    depth: Decimal | None = None
    for leg, book in zip(legs, books, strict=False):
        if book is None:
            return None
        side = book[1] if leg.side == "buy" else book[0]
        d = sum((lv.size for lv in side if lv.size > 0 and lv.price > 0), ZERO)
        depth = d if depth is None else min(depth, d)
    return depth
