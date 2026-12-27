"""Paper trading maths (pure, Decimal). Simulated fills only - nothing is ever sent to a venue.

A paper trade is one Cross Scanner pair in one direction: a long leg (bought at the ask) and a
short leg (sold at the bid) of the same option on two venues, same quantity.

Every USD cash flow of a leg is converted to INR at THAT leg's venue rate (app.analytics.fx),
on the executable side: money paid converts at the ask, money received at the bid.

Per leg, signed USD cash flows (positive = received):
    entry       premium = -ask*qty (long) | +bid*qty (short);   cash = premium - trading fee
    exit        premium = +bid*qty (long) | -ask*qty (short);   cash = premium - trading fee
    settlement  payoff  = +V*qty   (long) | -V*qty   (short);   cash = payoff - settlement fee
                where V = intrinsic value at the settlement price
Trading fee  = qty * min(taker * index, cap * price) * GST          (app.analytics.fees)
Settlement   = qty * min(delivery * index, cap * V) * GST, 0 on Bybit-family daily expiries

Account:
    cash_inr      += every leg cash flow in INR
    margin_inr     = blocked for each OPEN short leg: rate * index * qty, in INR (ASSUMPTION)
    available_inr  = cash_inr - margin_inr
    equity_inr     = cash_inr + liquidation value of open legs (close now at bid/ask, after fees)
To open, available_inr must cover the premium paid + all entry fees + the new margin. Premium
received on the short leg sits on the other venue, so it does not fund the long leg.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal

from app.analytics.cross import CrossPair, Direction
from app.analytics.fees import FeeProfile, settlement_fee, trading_fee
from app.analytics.fx import FxRate
from app.analytics.options import OptionQuote
from app.analytics.pricing import Evaluation, ProfileFor, decimal_lcm, evaluate, floor_to_step
from app.venues.registry import DataSource

ZERO = Decimal(0)
Side = str  # "long" | "short"


class PaperError(ValueError):
    """A trade request that cannot be filled; the message is shown to the user."""


@dataclass(frozen=True, slots=True)
class Fill:
    """One USD cash flow of one leg, with its INR conversion."""

    price: Decimal  # USD per unit (option price, or settlement value V)
    qty: Decimal
    gross_usd: Decimal  # signed premium / payoff
    fee_usd: Decimal  # >= 0
    cash_usd: Decimal  # gross - fee
    fx: Decimal  # INR per USD actually applied
    cash_inr: Decimal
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
    margin_inr: Decimal
    fx_kind: str
    settle_est: Fill  # held to expiry at today's forward and today's FX (estimate)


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
    entry_cash_inr: Decimal  # sum of entry cash flows
    margin_inr: Decimal
    required_inr: Decimal  # premium paid + fees + margin
    expected_inr: Decimal  # entry + estimated settlement cash, INR (held to expiry)
    warnings: list[str] = field(default_factory=list)


def _fill(gross_usd: Decimal, fee_usd: Decimal, price: Decimal, qty: Decimal, index: Decimal, fx: FxRate) -> Fill:
    cash = gross_usd - fee_usd
    rate = fx.bid if cash >= 0 else fx.ask
    return Fill(price=price, qty=qty, gross_usd=gross_usd, fee_usd=fee_usd, cash_usd=cash, fx=rate,
                cash_inr=cash * rate, index=index)


def fee_index(q: OptionQuote) -> Decimal:
    return q.index or q.forward or q.strike


def entry_fill(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, fx: FxRate) -> Fill:
    price = q.ask if side == "long" else q.bid
    if price is None:
        raise PaperError(f"no {'ask' if side == 'long' else 'bid'} for {q.symbol}")
    idx = fee_index(q)
    fee = trading_fee(prof, price, idx).total * qty
    gross = -price * qty if side == "long" else price * qty
    return _fill(gross, fee, price, qty, idx, fx)


def exit_fill(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, fx: FxRate) -> Fill:
    """Close an open leg now: a long sells at the bid, a short buys back at the ask."""
    price = q.bid if side == "long" else q.ask
    if price is None:
        raise PaperError(f"no {'bid' if side == 'long' else 'ask'} to close {q.symbol}")
    idx = fee_index(q)
    fee = trading_fee(prof, price, idx).total * qty
    gross = price * qty if side == "long" else -price * qty
    return _fill(gross, fee, price, qty, idx, fx)


def mark_fill(q: OptionQuote, side: Side, qty: Decimal, prof: FeeProfile, fx: FxRate) -> Fill | None:
    """Valuation only (not executable): close at the exchange mark when the needed side of the book is empty.

    Fee uses the notional leg of the trading-fee formula: qty x taker x index x GST.
    """
    if q.mark is None:
        return None
    idx = fee_index(q)
    fee = prof.taker_rate * idx * qty * prof.gst_multiplier
    gross = q.mark * qty if side == "long" else -q.mark * qty
    return _fill(gross, fee, q.mark, qty, idx, fx)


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
    delivery_rate: Decimal | None, fx: FxRate,
) -> Fill:
    """Cash settlement of one leg at settlement value V (USD per unit, >= 0)."""
    v = max(value, ZERO)
    fee = settlement_fee(prof, v, index, is_daily, delivery_rate).total * qty
    gross = v * qty if side == "long" else -v * qty
    return _fill(gross, fee, v, qty, index, fx)


def short_margin_usd(q: OptionQuote, qty: Decimal, rate: Decimal) -> Decimal:
    return rate * fee_index(q) * qty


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
    fx_for: dict[str, FxRate],
    margin_rate: Decimal,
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
        fx = fx_for.get(code)
        if fx is None:
            raise PaperError(f"no INR rate for {name} right now; try again shortly")
        prof = profile_for(q.source)
        side: Side = "long" if leg.side == "buy" else "short"
        entry = entry_fill(q, side, qty, prof, fx)
        m_usd = short_margin_usd(q, qty, margin_rate) if side == "short" else ZERO
        m_inr = m_usd * fx.ask
        fwd = q.forward or q.index or q.strike
        settle_est = settle_fill(side, qty, q.intrinsic_at(fwd), fwd, q.is_daily, prof, _delivery_rate(q), fx)
        plans.append(LegPlan(
            source=q.source, venue_code=code, venue_name=name, symbol=q.symbol, side=side, quote=q,
            entry=entry, margin_usd=m_usd, margin_inr=m_inr, fx_kind=fx.kind, settle_est=settle_est,
        ))

    entry_inr = sum((p.entry.cash_inr for p in plans), ZERO)
    margin = sum((p.margin_inr for p in plans), ZERO)
    required = required_capital_inr(
        [(p.entry.cash_inr, p.entry.fee_usd, p.entry.fx, p.margin_inr) for p in plans]
    )
    warnings = []
    if pair.settle_gap_hours:
        warnings.append(
            f"Legs settle {abs(pair.settle_gap_hours):g} h apart: one leg stays open alone in between "
            "(settlement-gap risk)."
        )
    rates = {p.venue_code: p.entry.fx for p in plans}
    if len(set(rates.values())) > 1:
        warnings.append(
            "The two venues convert USD to INR at different rates, so INR profit differs from USD profit "
            "and moves with the settlement value."
        )
    return OpenPlan(
        direction=direction, qty=qty, qty_step=step, min_qty=min_qty, max_qty=ev.max_qty, legs=plans,
        evaluation=ev, expected_net_usd=ev.net * qty, entry_cash_inr=entry_inr, margin_inr=margin,
        required_inr=required,
        expected_inr=entry_inr + sum((p.settle_est.cash_inr for p in plans), ZERO),
        warnings=warnings,
    )


def required_capital_inr(legs: list[tuple[Decimal, Decimal, Decimal, Decimal]]) -> Decimal:
    """Money a trade ties up, from its legs' (entry cash INR, entry fee USD, fx, margin INR).

    Premium + fees paid on legs that pay, plus the fee netted from a received premium (it
    must exist too), plus margin blocked on short legs.
    """
    paid = sum((-cash for cash, _, _, _ in legs if cash < 0), ZERO)
    fees_on_received = sum((fee * fx for cash, fee, fx, _ in legs if cash >= 0), ZERO)
    margin = sum((m for _, _, _, m in legs), ZERO)
    return paid + fees_on_received + margin


def return_pct(pnl_inr: Decimal | None, capital_inr: Decimal | None) -> float | None:
    """P&L as a percentage of the capital the trade tied up (None when undefined)."""
    if pnl_inr is None or capital_inr is None or capital_inr <= 0:
        return None
    return float(pnl_inr / capital_inr * 100)


def max_affordable_qty(plan_per_step: OpenPlan, available_inr: Decimal) -> Decimal:
    """Largest multiple of the lot step that the available balance covers (linear in qty)."""
    per_step = plan_per_step.required_inr / plan_per_step.qty * plan_per_step.qty_step
    if per_step <= 0:
        return ZERO
    steps = (available_inr / per_step).to_integral_value(rounding=ROUND_FLOOR)
    return max(steps, ZERO) * plan_per_step.qty_step


def check_affordable(plan: OpenPlan, available_inr: Decimal) -> None:
    if plan.required_inr > available_inr:
        raise PaperError(
            f"needs ₹{plan.required_inr:,.2f} (premium + fees + margin) but only ₹{available_inr:,.2f} is available"
        )


# ------------------------------------------------------------------ settlement price estimate
def twap(samples: list[Decimal]) -> Decimal | None:
    """Plain average of index samples (Bybit settles on a 30-minute index TWAP before expiry)."""
    return sum(samples, ZERO) / len(samples) if samples else None
