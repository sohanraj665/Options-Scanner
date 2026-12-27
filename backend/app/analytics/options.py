"""Unified option quote used by every analytic, plus model IV/greeks.

Built by joining a NormalizedInstrument (static) with its latest NormalizedTicker.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

from app.adapters.base import NormalizedInstrument, NormalizedTicker
from app.analytics import black76
from app.analytics.risk import SECONDS_PER_YEAR
from app.venues.registry import DataSource

DAILY_MAX_LIFETIME = timedelta(days=4)  # listed <= 4 days before expiry -> "daily" contract


@dataclass(frozen=True, slots=True)
class ModelView:
    t_years: float
    forward: float
    iv_bid: float | None
    iv_ask: float | None
    iv_mid: float | None
    delta: float | None
    gamma: float | None
    vega: float | None
    theta: float | None


@dataclass(frozen=True, slots=True)
class OptionQuote:
    source: DataSource
    symbol: str
    underlying: str
    expiry: datetime
    strike: Decimal
    option_type: str  # "C" | "P"
    bid: Decimal | None
    ask: Decimal | None
    bid_qty: Decimal | None  # underlying units
    ask_qty: Decimal | None
    mark: Decimal | None
    index: Decimal | None
    forward: Decimal | None
    lot_step: Decimal
    min_qty: Decimal
    is_daily: bool
    delivery_fee_rate: Decimal | None
    exch_mark_iv: Decimal | None
    exch_delta: Decimal | None
    quote_time: datetime
    model: ModelView | None = None

    @property
    def is_call(self) -> bool:
        return self.option_type == "C"

    @property
    def expiry_date(self) -> str:
        return self.expiry.date().isoformat()

    @property
    def mid(self) -> Decimal | None:
        if self.bid is None or self.ask is None:
            return None
        return (self.bid + self.ask) / 2

    def intrinsic_at(self, underlying_price: Decimal) -> Decimal:
        diff = underlying_price - self.strike
        return max(diff, Decimal(0)) if self.is_call else max(-diff, Decimal(0))


def _model(q: OptionQuote, now: datetime) -> ModelView | None:
    fwd = q.forward or q.index
    if fwd is None:
        return None
    t = (q.expiry - now).total_seconds() / SECONDS_PER_YEAR
    if t <= 0:
        return None
    f, k = float(fwd), float(q.strike)

    def iv(p: Decimal | None) -> float | None:
        return black76.implied_vol(float(p), f, k, t, q.is_call) if p is not None else None

    iv_bid, iv_ask = iv(q.bid), iv(q.ask)
    iv_mid = iv(q.mid)
    sigma = iv_mid or (float(q.exch_mark_iv) if q.exch_mark_iv else None)
    if sigma is None:
        return ModelView(t, f, iv_bid, iv_ask, iv_mid, None, None, None, None)
    g = black76.greeks(f, k, t, sigma, q.is_call)
    return ModelView(t, f, iv_bid, iv_ask, iv_mid, g.delta, g.gamma, g.vega, g.theta)


PARITY_STRIKES = 3  # strikes nearest ATM used for the parity forward
PARITY_MAX_DEVIATION = Decimal("0.10")  # reject a parity forward > 10% away from the index


def parity_forward(chain: list[OptionQuote]) -> Decimal | None:
    """Forward implied by put-call parity (r = 0) for ONE source/underlying/expiry chain.

    F = K + C_mid - P_mid at the strikes where |C_mid - P_mid| is smallest (closest to ATM),
    median of the PARITY_STRIKES best. Used for Delta, which publishes only the spot index;
    pricing a 3-month option on spot instead of its forward skews call vs put IV.
    """
    by_strike: dict[Decimal, dict[str, Decimal]] = {}
    index = None
    for q in chain:
        index = index or q.index
        if q.mid is not None:
            by_strike.setdefault(q.strike, {})[q.option_type] = q.mid
    cands = sorted(
        (abs(v["C"] - v["P"]), k + v["C"] - v["P"]) for k, v in by_strike.items() if "C" in v and "P" in v
    )[:PARITY_STRIKES]
    if not cands:
        return None
    fwds = sorted(f for _, f in cands)
    fwd = fwds[len(fwds) // 2]
    if fwd <= 0 or (index and abs(fwd / index - 1) > PARITY_MAX_DEVIATION):
        return None
    return fwd


def with_model(q: OptionQuote, now: datetime, forward: Decimal | None = None) -> OptionQuote:
    """Attach model IV/greeks, optionally replacing the forward first."""
    if forward is not None:
        q = replace(q, forward=forward)
    return replace(q, model=_model(q, now))


def build_quote(
    inst: NormalizedInstrument, tick: NormalizedTicker, now: datetime, with_model: bool = True
) -> OptionQuote | None:
    if inst.expiry is None or inst.strike is None or inst.option_type is None:
        return None
    if inst.expiry <= now:
        return None
    is_daily = bool(inst.launch_time and inst.expiry - inst.launch_time <= DAILY_MAX_LIFETIME)
    q = OptionQuote(
        source=inst.data_source,
        symbol=inst.source_symbol,
        underlying=inst.underlying,
        expiry=inst.expiry,
        strike=inst.strike,
        option_type=inst.option_type,
        bid=tick.best_bid,
        ask=tick.best_ask,
        bid_qty=tick.best_bid_size,
        ask_qty=tick.best_ask_size,
        mark=tick.mark_price,
        index=tick.index_price,
        forward=tick.underlying_price,
        lot_step=inst.lot_step,
        min_qty=inst.min_qty,
        is_daily=is_daily,
        delivery_fee_rate=inst.delivery_fee_rate,
        exch_mark_iv=tick.mark_iv,
        exch_delta=tick.delta,
        quote_time=tick.time,
    )
    if not with_model:
        return q
    return replace(q, model=_model(q, now))


def finalize_quotes(raw: list[OptionQuote], now: datetime) -> list[OptionQuote]:
    """Attach models; Delta chains first get their put-call-parity forward (Bybit sends its own)."""
    chains: dict[tuple, list[OptionQuote]] = {}
    for q in raw:
        if q.source is DataSource.DELTA_INDIA:
            chains.setdefault((q.underlying, q.expiry), []).append(q)
    fwd = {k: parity_forward(v) for k, v in chains.items()}
    return [
        with_model(q, now, fwd.get((q.underlying, q.expiry)) if q.source is DataSource.DELTA_INDIA else None)
        for q in raw
    ]
