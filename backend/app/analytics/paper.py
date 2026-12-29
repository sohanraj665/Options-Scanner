"""Paper trading maths (pure, Decimal). Simulated fills only - nothing is ever sent to a venue.

A paper trade is either
  - a Cross Scanner pair in one direction: a long leg (bought at the ask) and a short leg (sold
    at the bid) of the same option on two venues, same quantity, filled at the top of the book; or
  - a single leg on one venue (buy or sell one option), filled by walking that venue's live order
    book: the price is the volume-weighted average over the levels the order consumes
    (app.analytics.orderbook.walk). Closing a single leg walks the opposite side the same way.

The wallet is in USDT. Delta India quotes and settles options in USD and Bybit in USDT; both
are booked 1:1 into the USDT wallet (ASSUMPTION: 1 USD = 1 USDT, no conversion fee).

Per leg, signed USD cash flows (positive = received):
    entry       premium = -ask*qty (long) | +bid*qty (short);   cash = premium - trading fee
    exit        premium = +bid*qty (long) | -ask*qty (short);   cash = premium - trading fee
    settlement  payoff  = +V*qty   (long) | -V*qty   (short);   cash = payoff - settlement fee
                where V = intrinsic value at the settlement price
Trading fee  = qty * min(taker * index, cap * price) * GST          (app.analytics.fees)
Settlement   = qty * min(delivery * index, cap * V) * GST, 0 on Bybit-family daily expiries

Account (USDT):
    cash       += every leg cash flow
    margin      = blocked for each OPEN short leg: exchange short-option IM x qty (app.analytics.margin)
    available   = cash - margin
    equity      = cash + liquidation value of open legs (close now at bid/ask, after fees)
To open, available must cover the premium paid + all entry fees + the new margin. Premium
received on the short leg sits on the other venue, so it does not fund the long leg.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal

from app.adapters.base import OrderBook
from app.analytics import orderbook as ob
from app.analytics.cross import CrossPair, Direction
from app.analytics.fees import FeeProfile, maker_fee, settlement_fee, trading_fee
from app.analytics.margin import (
    LeverageRisk,
    annualized_pct,
    days_between,
    short_leverage,
    venue_short_margin_per_unit,
)
from app.analytics.options import OptionQuote
from app.analytics.pricing import Evaluation, ProfileFor, decimal_lcm, evaluate, floor_to_step
from app.venues.registry import DataSource

ZERO = Decimal(0)
Side = str  # "long" | "short"


class PaperError(ValueError):
    """A trade request that cannot be filled; the message is shown to the user."""


class NotMarketable(PaperError):
    """A limit order the live book cannot fill in full right now; it can wait as a pending order."""


@dataclass(frozen=True, slots=True)
class Fill:
    """One cash flow of one leg, in USD (= USDT in the wallet)."""

    price: Decimal  # USD per unit (option price, or settlement value V)
    qty: Decimal
    gross_usd: Decimal  # signed premium / payoff
    fee_usd: Decimal  # >= 0
    cash_usd: Decimal  # gross - fee
    index: Decimal  # index / underlying price used for the fee notional


@dataclass(frozen=True, slots=True)
class LegPlan:
    source: DataSource
    venue_code: str
    venue_name: str
    symbol: str
    side: Side
    quote: OptionQuote
    entry: Fill
    margin_usd: Decimal
    settle_est: Fill  # held to expiry at today's forward (estimate)


@dataclass(frozen=True, slots=True)
class OpenPlan:
    direction: Direction
    qty: Decimal
    qty_step: Decimal
    min_qty: Decimal
    max_qty: Decimal | None
    legs: list[LegPlan]
    evaluation: Evaluation  # the scanner's per-unit numbers at the moment of opening
    expected_net_usd: Decimal  # scanner net * qty
    entry_cash_usdt: Decimal  # sum of entry cash flows
    margin_usdt: Decimal
    required_usdt: Decimal  # premium paid + fees + margin
    expected_usdt: Decimal  # entry + estimated settlement cash (held to expiry)
    settles_at: datetime  # the later leg's expiry: when all capital is free again
    days_to_settle: Decimal
    expected_return_pct: float | None  # expected_usdt / required_usdt x 100
    expected_annualized_pct: float | None
    warnings: list[str] = field(default_factory=list)


def _fill(gross_usd: Decimal, fee_usd: Decimal, price: Decimal, qty: Decimal, index: Decimal) -> Fill:
    return Fill(price=price, qty=qty, gross_usd=gross_usd, fee_usd=fee_usd, cash_usd=gross_usd - fee_usd,
                index=index)


def fee_index(q: OptionQuote) -> Decimal:
    return q.index or q.forward or q.strike


def entry_fill(
    q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, price: Decimal | None = None, maker: bool = False,
) -> Fill:
    """Open a leg: a long buys (at the ask, or `price`), a short sells (at the bid, or `price`).

    `maker` = a resting limit order filled by someone else: maker fee instead of taker fee.
    """
    if price is None:
        price = q.ask if side == "long" else q.bid
    if price is None:
        raise PaperError(f"no {'ask' if side == 'long' else 'bid'} for {q.symbol}")
    idx = fee_index(q)
    fee = (maker_fee if maker else trading_fee)(prof, price, idx).total * qty
    gross = -price * qty if side == "long" else price * qty
    return _fill(gross, fee, price, qty, idx)


def exit_fill(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, price: Decimal | None = None) -> Fill:
    """Close an open leg now: a long sells at the bid, a short buys back at the ask (or `price`)."""
    if price is None:
        price = q.bid if side == "long" else q.ask
    if price is None:
        raise PaperError(f"no {'bid' if side == 'long' else 'ask'} to close {q.symbol}")
    idx = fee_index(q)
    fee = trading_fee(prof, price, idx).total * qty
    gross = price * qty if side == "long" else -price * qty
    return _fill(gross, fee, price, qty, idx)


def mark_fill(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile) -> Fill | None:
    """Valuation only (not executable): close at the exchange mark when the needed side of the book is empty.

    Fee uses the notional leg of the trading-fee formula: qty x taker x index x GST.
    """
    if q.mark is None:
        return None
    idx = fee_index(q)
    fee = prof.taker_rate * idx * qty * prof.gst_multiplier
    gross = q.mark * qty if side == "long" else -q.mark * qty
    return _fill(gross, fee, q.mark, qty, idx)


def intrinsic(strike: Decimal, option_type: str, underlying: Decimal) -> Decimal:
    diff = underlying - strike
    return max(diff, ZERO) if option_type == "C" else max(-diff, ZERO)


def underlying_from_value(strike: Decimal, option_type: str, value: Decimal) -> Decimal | None:
    """Recover the settlement price from an ITM settlement value (None when OTM: V = 0)."""
    if value <= 0:
        return None
    return strike + value if option_type == "C" else strike - value


def settle_fill(
    side: Side, qty: Decimal, value: Decimal, index: Decimal, is_daily: bool, prof: FeeProfile,
    delivery_rate: Decimal | None,
) -> Fill:
    """Cash settlement of one leg at settlement value V (USD per unit, >= 0)."""
    v = max(value, ZERO)
    fee = settlement_fee(prof, v, index, is_daily, delivery_rate).total * qty
    gross = v * qty if side == "long" else -v * qty
    return _fill(gross, fee, v, qty, index)


def short_margin_usd(q: OptionQuote, price: Decimal, qty: Decimal, venue_code: str) -> Decimal:
    """Margin blocked for selling qty of q at price on a venue (app.analytics.margin)."""
    idx = q.index or q.forward or q.strike
    return venue_short_margin_per_unit(venue_code, q.underlying, q.option_type, q.strike, idx, price, q.mark) * qty


def short_risk(q: OptionQuote, price: Decimal, qty: Decimal, venue_code: str,
               leverage: Decimal | None) -> LeverageRisk:
    """Margin at the chosen leverage (never below the exchange minimum) plus position value and risk."""
    idx = q.index or q.forward or q.strike
    return short_leverage(q.option_type, q.strike, idx, price, qty, short_margin_usd(q, price, qty, venue_code),
                          leverage)


def _delivery_rate(q: OptionQuote) -> Decimal | None:
    return q.delivery_fee_rate if q.source is DataSource.BYBIT else None


@dataclass(frozen=True, slots=True)
class Limits:
    qty_step: Decimal  # LCM of both venues' lot steps
    min_qty: Decimal
    max_qty: Decimal | None  # executable at the best bid/ask on both venues, floored to the step


def limits(pair: CrossPair, direction: Direction) -> Limits:
    legs = pair.legs(direction)
    if legs is None:
        raise PaperError("this direction has no executable bid/ask right now")
    step = decimal_lcm([leg.quote.lot_step for leg in legs])
    min_qty = max(max(leg.quote.min_qty for leg in legs), step)
    avail = [leg.qty_available for leg in legs if leg.qty_available is not None]
    max_qty = floor_to_step(min(avail), step) if len(avail) == len(legs) else None
    return Limits(step, min_qty, max_qty)


def plan_open(
    pair: CrossPair,
    direction: Direction,
    qty: Decimal,
    profile_for: ProfileFor,
    venue_for: dict[DataSource, tuple[str, str]],  # source -> (venue_code, display name)
    now: datetime,
    stale_s: float,
) -> OpenPlan:
    legs = pair.legs(direction)
    gross = pair.gross(direction)
    if legs is None or gross is None:
        raise PaperError("this direction has no executable bid/ask right now")
    for leg in legs:
        if (now - leg.quote.quote_time).total_seconds() > stale_s:
            raise PaperError(f"quote for {leg.quote.symbol} is stale; wait for the next scan")
    ev = evaluate(legs, gross, profile_for)
    lim = limits(pair, direction)
    step, min_qty = lim.qty_step, lim.min_qty
    if qty <= 0:
        raise PaperError("quantity must be positive")
    if qty < min_qty:
        raise PaperError(f"minimum quantity is {min_qty.normalize():f}")
    if (qty / step) != (qty / step).to_integral_value():
        raise PaperError(f"quantity must be a multiple of {step.normalize():f} (common lot step of both venues)")
    if ev.max_qty is None or qty > ev.max_qty:
        avail = "none" if ev.max_qty is None else f"{ev.max_qty.normalize():f}"
        raise PaperError(f"only {avail} is available at the best bid/ask on both venues")

    plans: list[LegPlan] = []
    for leg in legs:
        q = leg.quote
        code, name = venue_for[q.source]
        prof = profile_for(q.source)
        side: Side = "long" if leg.side == "buy" else "short"
        entry = entry_fill(q, side, qty, prof)
        m_usd = short_margin_usd(q, entry.price, qty, prof.venue_code) if side == "short" else ZERO
        fwd = q.forward or q.index or q.strike
        settle_est = settle_fill(side, qty, q.intrinsic_at(fwd), fwd, q.is_daily, prof, _delivery_rate(q))
        plans.append(LegPlan(
            source=q.source, venue_code=code, venue_name=name, symbol=q.symbol, side=side, quote=q,
            entry=entry, margin_usd=m_usd, settle_est=settle_est,
        ))

    entry_cash = sum((p.entry.cash_usd for p in plans), ZERO)
    margin = sum((p.margin_usd for p in plans), ZERO)
    required = required_capital([(p.entry.cash_usd, p.entry.fee_usd, p.margin_usd) for p in plans])
    warnings = []
    if pair.settle_gap_hours:
        warnings.append(
            f"Legs settle {abs(pair.settle_gap_hours):g} h apart: one leg stays open alone in between "
            "(settlement-gap risk)."
        )
    expected = entry_cash + sum((p.settle_est.cash_usd for p in plans), ZERO)
    settles_at = max(p.quote.expiry for p in plans)
    days = days_between(now, settles_at)
    exp_ret = return_pct(expected, required)
    return OpenPlan(
        direction=direction, qty=qty, qty_step=step, min_qty=min_qty, max_qty=ev.max_qty, legs=plans,
        evaluation=ev, expected_net_usd=ev.net * qty, entry_cash_usdt=entry_cash, margin_usdt=margin,
        required_usdt=required, expected_usdt=expected, settles_at=settles_at, days_to_settle=days,
        expected_return_pct=exp_ret, expected_annualized_pct=annualized_pct(exp_ret, days),
        warnings=warnings,
    )


def required_capital(legs: list[tuple[Decimal, Decimal, Decimal]]) -> Decimal:
    """USDT a trade ties up, from its legs' (entry cash, entry fee, margin).

    Premium + fees paid on legs that pay, plus the fee netted from a received premium (it
    must exist too), plus margin blocked on short legs.
    """
    paid = sum((-cash for cash, _, _ in legs if cash < 0), ZERO)
    fees_on_received = sum((fee for cash, fee, _ in legs if cash >= 0), ZERO)
    margin = sum((m for _, _, m in legs), ZERO)
    return paid + fees_on_received + margin


def return_pct(pnl: Decimal | None, capital: Decimal | None) -> float | None:
    """P&L as a percentage of the capital the trade tied up (None when undefined)."""
    if pnl is None or capital is None or capital <= 0:
        return None
    return float(pnl / capital * 100)


def max_affordable_qty(plan_per_step: OpenPlan, available: Decimal) -> Decimal:
    """Largest multiple of the lot step that the available balance covers (linear in qty)."""
    per_step = plan_per_step.required_usdt / plan_per_step.qty * plan_per_step.qty_step
    if per_step <= 0:
        return ZERO
    steps = (available / per_step).to_integral_value(rounding=ROUND_FLOOR)
    return max(steps, ZERO) * plan_per_step.qty_step


def check_affordable(plan: OpenPlan, available: Decimal) -> None:
    if plan.required_usdt > available:
        raise PaperError(
            f"needs {plan.required_usdt:,.2f} USDT (premium + fees + margin) but only "
            f"{available:,.2f} USDT is available"
        )


# ------------------------------------------------------------------ single leg (order book fills)
@dataclass(frozen=True, slots=True)
class SinglePlan:
    venue_code: str
    venue_name: str
    quote: OptionQuote
    side: Side  # long (buy) | short (sell)
    qty: Decimal
    qty_step: Decimal
    min_qty: Decimal
    book_max_qty: Decimal  # what the book's shown depth can fill, floored to the lot step
    walk: ob.Walk
    slippage_usd: Decimal  # |vwap - best| x qty; 0 for a resting limit fill (filled at its own price)
    entry: Fill
    margin_usd: Decimal
    settle_est: Fill
    required_usdt: Decimal
    expected_usdt: Decimal
    risk: LeverageRisk | None  # short legs: leverage, position value, wipe-out price, max loss
    settles_at: datetime
    days_to_settle: Decimal
    expected_return_pct: float | None
    expected_annualized_pct: float | None
    warnings: list[str] = field(default_factory=list)


def check_qty(qty: Decimal, step: Decimal, min_qty: Decimal) -> None:
    if qty <= 0:
        raise PaperError("quantity must be positive")
    if qty < min_qty:
        raise PaperError(f"minimum quantity is {min_qty.normalize():f}")
    if (qty / step) != (qty / step).to_integral_value():
        raise PaperError(f"quantity must be a multiple of {step.normalize():f} (lot step)")


def book_fill(book: OrderBook, order: str, qty: Decimal) -> ob.Walk:
    """Walk the book for a market order ("buy" takes asks, "sell" takes bids); must fill fully."""
    w = ob.walk(book.bids, book.asks, order, qty)
    if w.vwap is None:
        raise PaperError(f"no {'sell' if order == 'buy' else 'buy'} orders in the book right now")
    if not w.complete:
        raise PaperError(
            f"the order book only has {w.filled.normalize():f} available on that side right now"
        )
    return w


def plan_single(
    q: OptionQuote, order: str, qty: Decimal, prof: FeeProfile, venue_code: str, venue_name: str,
    book: OrderBook, now: datetime, limit: Decimal | None = None, resting: bool = False,
    leverage: Decimal | None = None,
) -> SinglePlan:
    """Buy or sell one option on one venue against its live order book.

    market (limit=None): walk the book from the best price, volume-weighted average, taker fee.
    limit, placed now:   walk only levels at or better than `limit`; must fill in full now,
                         else NotMarketable (the order can then wait as a pending order).
    limit, resting:      a pending order the market has reached: filled at `limit` with the
                         maker fee, provided the book shows the full qty at or better than it.
    """
    if order not in ("buy", "sell"):
        raise PaperError("order side must be buy or sell")
    if limit is not None and limit <= 0:
        raise PaperError("limit price must be positive")
    if resting and limit is None:
        raise ValueError("a resting fill needs a limit price")
    check_qty(qty, q.lot_step, q.min_qty)
    side: Side = "long" if order == "buy" else "short"
    depth = ob.walk(book.bids, book.asks, order, Decimal("1e12")).filled
    if limit is None:
        w = book_fill(book, order, qty)
    else:
        w = ob.walk(book.bids, book.asks, order, qty, limit)
        if not w.complete:
            sign = "<=" if order == "buy" else ">="
            raise NotMarketable(
                f"the book has {w.filled.normalize():f} at {sign} {limit.normalize():f} right now, so the order "
                "would wait as a pending limit order"
            )
    assert w.vwap is not None
    price = limit if resting and limit is not None else w.vwap
    entry = entry_fill(q, side, qty, prof, price=price, maker=resting)
    risk = short_risk(q, price, qty, prof.venue_code, leverage) if side == "short" else None
    margin = risk.margin if risk is not None else ZERO
    fwd = q.forward or q.index or q.strike
    settle_est = settle_fill(side, qty, q.intrinsic_at(fwd), fwd, q.is_daily, prof, _delivery_rate(q))
    required = required_capital([(entry.cash_usd, entry.fee_usd, margin)])
    expected = entry.cash_usd + settle_est.cash_usd
    days = days_between(now, q.expiry)
    exp_ret = return_pct(expected, required)
    warnings = []
    if w.levels_used > 1 and not resting:
        warnings.append(
            f"Fills across {w.levels_used} price levels: average {w.vwap:.4f} vs best "
            f"{w.best if w.best is not None else '-'} (slippage)."
        )
    if side == "short":
        warnings.append("A short option can lose more than the premium received if the price moves against it.")
    if risk is not None and risk.capped:
        warnings.append(
            f"{leverage.normalize():f}x is above the {risk.max_leverage.normalize():f}x maximum the exchange margin "  # type: ignore[union-attr]
            "allows for this contract, so the minimum margin is used."
        )
    return SinglePlan(
        venue_code=venue_code, venue_name=venue_name, quote=q, side=side, qty=qty, qty_step=q.lot_step,
        min_qty=q.min_qty, book_max_qty=floor_to_step(depth, q.lot_step), walk=w,
        slippage_usd=ZERO if resting else (w.slippage or ZERO) * qty, entry=entry,
        margin_usd=margin, settle_est=settle_est, required_usdt=required, expected_usdt=expected, risk=risk,
        settles_at=q.expiry, days_to_settle=days, expected_return_pct=exp_ret,
        expected_annualized_pct=annualized_pct(exp_ret, days), warnings=warnings,
    )


def limit_reserve(
    q: OptionQuote, order: str, qty: Decimal, limit: Decimal, prof: FeeProfile, leverage: Decimal | None = None,
) -> Decimal:
    """USDT a pending limit order sets aside: what it would tie up if filled at `limit`.

    Taker fee is used (>= maker on every profile), so the reserve always covers the fill.
    """
    side: Side = "long" if order == "buy" else "short"
    entry = entry_fill(q, side, qty, prof, price=limit)
    margin = short_risk(q, limit, qty, prof.venue_code, leverage).margin if side == "short" else ZERO
    return required_capital([(entry.cash_usd, entry.fee_usd, margin)])


def single_max_affordable(plan: SinglePlan, available: Decimal) -> Decimal:
    """Largest lot multiple the balance covers, at this plan's average price (linear estimate)."""
    per_step = plan.required_usdt / plan.qty * plan.qty_step
    if per_step <= 0:
        return ZERO
    steps = (available / per_step).to_integral_value(rounding=ROUND_FLOOR)
    return min(max(steps, ZERO) * plan.qty_step, plan.book_max_qty)


def exit_from_book(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, book: OrderBook) -> Fill:
    """Close a leg against the live book: a long sells into the bids, a short buys the asks."""
    return book_exit(q, side, qty, prof, book)[0]


def book_exit(
    q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, book: OrderBook,
) -> tuple[Fill, Decimal]:
    """exit_from_book plus the slippage paid: |vwap - best| x qty."""
    w = book_fill(book, "sell" if side == "long" else "buy", qty)
    assert w.vwap is not None
    return exit_fill(q, side, qty, prof, price=w.vwap), (w.slippage or ZERO) * qty


# ------------------------------------------------------------------ settlement price estimate
def twap(samples: list[Decimal]) -> Decimal | None:
    """Plain average of index samples (Bybit settles on a 30-minute index TWAP before expiry)."""
    return sum(samples, ZERO) / len(samples) if samples else None
