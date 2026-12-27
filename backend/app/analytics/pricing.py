"""Generic multi-leg evaluation: gross edge -> fees -> net edge -> executable quantity.

A structure is a list of legs. Every leg is priced at the executable side of the book
(buy at ask, sell at bid). All amounts are per 1 unit of the structure, where each leg
trades `ratio` units of underlying.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from typing import Literal

from app.analytics.fees import FeeBreakdown, FeeProfile, settlement_fee, trading_fee
from app.analytics.options import OptionQuote
from app.venues.registry import DataSource

ZERO = Decimal(0)
Side = Literal["buy", "sell"]


@dataclass(frozen=True, slots=True)
class Leg:
    quote: OptionQuote
    side: Side
    ratio: Decimal = Decimal(1)

    @property
    def price(self) -> Decimal | None:
        return self.quote.ask if self.side == "buy" else self.quote.bid

    @property
    def qty_available(self) -> Decimal | None:
        return self.quote.ask_qty if self.side == "buy" else self.quote.bid_qty

    @property
    def signed_cash(self) -> Decimal:
        """Cash flow per unit of structure: negative when paying premium."""
        assert self.price is not None
        return (-self.price if self.side == "buy" else self.price) * self.ratio


@dataclass(frozen=True, slots=True)
class LegCost:
    leg: Leg
    venue_code: str
    fee_index: Decimal
    trading: FeeBreakdown
    settlement_value_est: Decimal
    settlement: FeeBreakdown


@dataclass(frozen=True, slots=True)
class Evaluation:
    gross: Decimal
    trading_fees: Decimal
    settlement_fees: Decimal
    net: Decimal
    legs: list[LegCost]
    qty_step: Decimal
    max_qty: Decimal | None
    net_at_max_qty: Decimal | None
    premium_outlay: Decimal  # premium paid per unit of structure (buy legs)


def decimal_lcm(values: list[Decimal]) -> Decimal:
    exp = max(-v.as_tuple().exponent for v in values) if values else 0
    exp = max(exp, 0)
    scale = 10**exp
    ints = [int(v * scale) for v in values]
    return Decimal(math.lcm(*ints)) / scale


def floor_to_step(x: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return x
    return (x / step).to_integral_value(rounding=ROUND_FLOOR) * step


ProfileFor = Callable[[DataSource], FeeProfile]


def evaluate(legs: list[Leg], gross: Decimal, profile_for: ProfileFor) -> Evaluation:
    costs: list[LegCost] = []
    trading_total = ZERO
    settle_total = ZERO
    for leg in legs:
        q = leg.quote
        prof = profile_for(q.source)
        fee_index = q.index or q.forward or q.strike
        tf = trading_fee(prof, leg.price or ZERO, fee_index)
        settle_value = q.intrinsic_at(q.forward or q.index or q.strike)
        sf = settlement_fee(
            prof,
            settle_value,
            fee_index,
            q.is_daily,
            q.delivery_fee_rate if q.source is DataSource.BYBIT else None,
        )
        costs.append(LegCost(leg, prof.venue_code, fee_index, tf, settle_value, sf))
        trading_total += tf.total * leg.ratio
        settle_total += sf.total * leg.ratio

    step = decimal_lcm([leg.quote.lot_step for leg in legs])
    avail = [leg.qty_available / leg.ratio for leg in legs if leg.qty_available is not None]
    max_qty = floor_to_step(min(avail), step) if len(avail) == len(legs) else None
    net = gross - trading_total - settle_total
    outlay = sum(((leg.price or ZERO) * leg.ratio for leg in legs if leg.side == "buy"), ZERO)
    return Evaluation(
        gross=gross,
        trading_fees=trading_total,
        settlement_fees=settle_total,
        net=net,
        legs=costs,
        qty_step=step,
        max_qty=max_qty,
        net_at_max_qty=net * max_qty if max_qty is not None else None,
        premium_outlay=outlay,
    )
