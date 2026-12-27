"""Cross-venue matching: the same option (underlying, expiry date, strike, type) on
Delta Exchange India and on Bybit (shown under an Indian venue name).

Two directions per matched pair:
    buy_delta : buy on Delta at ask, sell on the other venue at bid
                gross = other.bid - delta.ask
    sell_delta: buy on the other venue at ask, sell on Delta at bid
                gross = delta.bid - other.ask
    diff %    = gross / buy price
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from app.analytics.options import OptionQuote
from app.analytics.pricing import Leg
from app.analytics.risk import gap_risk_1sigma, gap_years
from app.venues.registry import DataSource

Direction = Literal["buy_delta", "sell_delta"]


@dataclass(frozen=True, slots=True)
class CrossPair:
    key: str
    underlying: str
    expiry_date: str
    strike: Decimal
    option_type: str
    delta: OptionQuote
    other: OptionQuote
    settle_gap_hours: float
    gap_risk_1sigma: float | None  # USD per 1 unit underlying
    open_leg_source: DataSource | None  # which venue's leg stays open during the gap

    def legs(self, direction: Direction) -> list[Leg] | None:
        if direction == "buy_delta":
            buy, sell = self.delta, self.other
        else:
            buy, sell = self.other, self.delta
        if buy.ask is None or sell.bid is None:
            return None
        return [Leg(buy, "buy"), Leg(sell, "sell")]

    def gross(self, direction: Direction) -> Decimal | None:
        legs = self.legs(direction)
        if legs is None:
            return None
        return legs[1].quote.bid - legs[0].quote.ask  # type: ignore[operator]


def pair_key(q: OptionQuote) -> str:
    return f"{q.underlying}|{q.expiry_date}|{q.strike.normalize():f}|{q.option_type}"


def _sigma(q: OptionQuote) -> float | None:
    if q.model and q.model.iv_mid:
        return q.model.iv_mid
    return float(q.exch_mark_iv) if q.exch_mark_iv else None


def _delta(q: OptionQuote) -> float | None:
    if q.model and q.model.delta is not None:
        return q.model.delta
    return float(q.exch_delta) if q.exch_delta is not None else None


def match(quotes: list[OptionQuote]) -> list[CrossPair]:
    delta_by_key: dict[str, OptionQuote] = {}
    other_by_key: dict[str, OptionQuote] = {}
    for q in quotes:
        target = delta_by_key if q.source is DataSource.DELTA_INDIA else other_by_key
        target[pair_key(q)] = q

    pairs: list[CrossPair] = []
    for key, d in delta_by_key.items():
        o = other_by_key.get(key)
        if o is None:
            continue
        hours = (d.expiry - o.expiry).total_seconds() / 3600
        open_leg = d if d.expiry >= o.expiry else o
        risk = None
        sigma, dlt = _sigma(open_leg), _delta(open_leg)
        spot = open_leg.index or open_leg.forward
        if hours != 0 and sigma and dlt is not None and spot:
            risk = gap_risk_1sigma(dlt, float(spot), sigma, gap_years(d.expiry, o.expiry))
        pairs.append(
            CrossPair(
                key=key,
                underlying=d.underlying,
                expiry_date=d.expiry_date,
                strike=d.strike,
                option_type=d.option_type,
                delta=d,
                other=o,
                settle_gap_hours=hours,
                gap_risk_1sigma=risk if hours != 0 else 0.0,
                open_leg_source=open_leg.source if hours != 0 else None,
            )
        )
    return pairs
