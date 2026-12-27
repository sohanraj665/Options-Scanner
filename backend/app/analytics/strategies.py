"""No-arbitrage violation scanners on executable prices (buy at ask, sell at bid).

All structures are European, cash-settled, same venue and same expiry unless stated.
A candidate is kept only when its *gross* edge is positive; fees are applied later
per venue profile (see app.analytics.pricing.evaluate).

    vertical_monotonic   calls: buy C(K1)@ask, sell C(K2)@bid, K1<K2  -> gross = C2.bid - C1.ask
                         puts : buy P(K2)@ask, sell P(K1)@bid         -> gross = P1.bid - P2.ask
                         (payoff of the spread is >= 0, so any credit is free money)
    vertical_bound       calls: sell C(K1)@bid, buy C(K2)@ask -> gross = C1.bid - C2.ask - (K2-K1)
                         puts : sell P(K2)@bid, buy P(K1)@ask -> gross = P2.bid - P1.ask - (K2-K1)
                         (max loss of the spread is K2-K1)
    butterfly            consecutive K1<K2<K3, w = (K3-K2)/(K3-K1):
                         buy w*X(K1)@ask + (1-w)*X(K3)@ask, sell X(K2)@bid
                         gross = X2.bid - w*X1.ask - (1-w)*X3.ask   (payoff >= 0)
    box_long             buy C(K1), sell C(K2), buy P(K2), sell P(K1): pays K2-K1 at expiry
                         gross = (K2-K1) - (C1.ask - C2.bid + P2.ask - P1.bid)
    box_short            the reverse: gross = (C1.bid - C2.ask + P2.bid - P1.ask) - (K2-K1)
    calendar (soft)      same strike/type, T1<T2: buy T2@ask, sell T1@bid
                         gross = time value T1 (bid - intrinsic at F1) - time value T2 (ask - intrinsic at F2)
                         Time value, not raw price: carry moves the forward between expiries. Flagged soft.
    cross_synthetic      synthetic forward = K + C - P. Long on venue A at K+C.ask-P.bid,
                         short on venue B at K'+C'.bid-P'.ask; gross = shortB - longA.
                         Pays (S_B - S_A) at settlement -> carries settlement-gap risk.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import combinations

from app.analytics.options import OptionQuote
from app.analytics.pricing import Leg
from app.analytics.risk import SECONDS_PER_YEAR, gap_risk_1sigma, gap_years
from app.venues.registry import DataSource

ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class StrategyCandidate:
    kind: str
    underlying: str
    expiry_date: str
    sources: tuple[DataSource, ...]
    legs: list[Leg]
    gross: Decimal  # per 1 unit of structure
    description: str
    soft: bool = False
    gap_hours: float = 0.0
    gap_risk_1sigma: float | None = None
    notes: list[str] = field(default_factory=list)
    annual_yield_pct: float | None = None  # boxes: implied lending (+) / borrowing (-) rate

    @property
    def key(self) -> str:
        legs = ",".join(f"{lg.side[0]}{lg.ratio.normalize():f}:{lg.quote.symbol}" for lg in self.legs)
        return f"{self.kind}|{legs}"


def _has(q: OptionQuote | None, side: str) -> bool:
    return q is not None and (q.ask if side == "buy" else q.bid) is not None


def _group(quotes: list[OptionQuote]):
    chains: dict[tuple, dict[Decimal, dict[str, OptionQuote]]] = defaultdict(lambda: defaultdict(dict))
    for q in quotes:
        chains[(q.source, q.underlying, q.expiry_date)][q.strike][q.option_type] = q
    return chains


def _verticals(src, und, exp, chain) -> list[StrategyCandidate]:
    out = []
    strikes = sorted(chain)
    for k1, k2 in combinations(strikes, 2):
        width = k2 - k1
        c1, c2 = chain[k1].get("C"), chain[k2].get("C")
        p1, p2 = chain[k1].get("P"), chain[k2].get("P")
        if _has(c1, "buy") and _has(c2, "sell"):
            g = c2.bid - c1.ask
            if g > 0:
                out.append(StrategyCandidate(
                    "vertical_monotonic", und, exp, (src,), [Leg(c1, "buy"), Leg(c2, "sell")], g,
                    f"Call price must fall with strike: C({k1}) ask {c1.ask} < C({k2}) bid {c2.bid}"))
        if _has(p2, "buy") and _has(p1, "sell"):
            g = p1.bid - p2.ask
            if g > 0:
                out.append(StrategyCandidate(
                    "vertical_monotonic", und, exp, (src,), [Leg(p2, "buy"), Leg(p1, "sell")], g,
                    f"Put price must rise with strike: P({k2}) ask {p2.ask} < P({k1}) bid {p1.bid}"))
        if _has(c1, "sell") and _has(c2, "buy"):
            g = c1.bid - c2.ask - width
            if g > 0:
                out.append(StrategyCandidate(
                    "vertical_bound", und, exp, (src,), [Leg(c1, "sell"), Leg(c2, "buy")], g,
                    f"Call spread credit {c1.bid - c2.ask} exceeds strike width {width}"))
        if _has(p2, "sell") and _has(p1, "buy"):
            g = p2.bid - p1.ask - width
            if g > 0:
                out.append(StrategyCandidate(
                    "vertical_bound", und, exp, (src,), [Leg(p2, "sell"), Leg(p1, "buy")], g,
                    f"Put spread credit {p2.bid - p1.ask} exceeds strike width {width}"))
    return out


def _butterflies(src, und, exp, chain) -> list[StrategyCandidate]:
    out = []
    strikes = sorted(chain)
    for k1, k2, k3 in zip(strikes, strikes[1:], strikes[2:], strict=False):
        w = (k3 - k2) / (k3 - k1)
        for t in ("C", "P"):
            x1, x2, x3 = chain[k1].get(t), chain[k2].get(t), chain[k3].get(t)
            if not (_has(x1, "buy") and _has(x2, "sell") and _has(x3, "buy")):
                continue
            g = x2.bid - w * x1.ask - (ONE - w) * x3.ask
            if g > 0:
                out.append(StrategyCandidate(
                    "butterfly", und, exp, (src,),
                    [Leg(x1, "buy", w), Leg(x2, "sell"), Leg(x3, "buy", ONE - w)], g,
                    f"Convexity violated at {k2}: {t}({k2}) bid {x2.bid} > "
                    f"{w:.4f}x{t}({k1}) ask + {ONE - w:.4f}x{t}({k3}) ask",
                    notes=["Fractional leg ratios; scale to lot sizes before trading."]))
    return out


def _years_to(q: OptionQuote) -> float:
    return max((q.expiry - q.quote_time).total_seconds() / SECONDS_PER_YEAR, 1e-9)


def _boxes(src, und, exp, chain) -> list[StrategyCandidate]:
    """Boxes pay a fixed `width` at expiry, so their price embeds an interest rate.

    box_long: pay `cost` now, receive `width` later -> implied lending yield. It is only an
    arbitrage if that yield beats your own funding cost (gross > 0 is necessary, not sufficient).
    box_short: receive `credit` now, owe `width` later -> gross > 0 means a *negative* borrow rate,
    which is a true violation.
    """
    out = []
    strikes = sorted(k for k in chain if "C" in chain[k] and "P" in chain[k])
    for k1, k2 in combinations(strikes, 2):
        width = k2 - k1
        c1, c2, p1, p2 = chain[k1]["C"], chain[k2]["C"], chain[k1]["P"], chain[k2]["P"]
        years = _years_to(c1)
        if c1.ask and c2.bid and p2.ask and p1.bid:
            cost = c1.ask - c2.bid + p2.ask - p1.bid
            g = width - cost
            if g > 0 and cost > 0:
                yld = float(g / cost) / years * 100
                out.append(StrategyCandidate(
                    "box_long", und, exp, (src,),
                    [Leg(c1, "buy"), Leg(c2, "sell"), Leg(p2, "buy"), Leg(p1, "sell")], g,
                    f"Box {k1}/{k2} costs {cost} but pays {width} at expiry",
                    annual_yield_pct=yld,
                    notes=[f"Implied yield = (width / cost - 1) / years = {yld:.2f}% p.a. on {cost} of capital "
                           "locked until expiry. Worth it only if this beats your funding/stablecoin yield."]))
        if c1.bid and c2.ask and p2.bid and p1.ask:
            credit = c1.bid - c2.ask + p2.bid - p1.ask
            g = credit - width
            if g > 0:
                yld = -float(g / credit) / years * 100 if credit > 0 else None
                out.append(StrategyCandidate(
                    "box_short", und, exp, (src,),
                    [Leg(c1, "sell"), Leg(c2, "buy"), Leg(p2, "sell"), Leg(p1, "buy")], g,
                    f"Box {k1}/{k2} sells for {credit} but only owes {width} at expiry",
                    annual_yield_pct=yld,
                    notes=["Negative implied borrow rate: you are paid to borrow.",
                           "Short legs need margin (not modelled)."]))
    return out


def _calendars(quotes: list[OptionQuote]) -> list[StrategyCandidate]:
    by_line: dict[tuple, list[OptionQuote]] = defaultdict(list)
    for q in quotes:
        by_line[(q.source, q.underlying, q.strike, q.option_type)].append(q)
    out = []
    for (src, und, k, t), qs in by_line.items():
        qs.sort(key=lambda q: q.expiry)
        for near, far in combinations(qs, 2):
            if near.bid is None or far.ask is None:
                continue
            # Compare TIME value, each against its own expiry's forward. With positive carry the
            # far forward is higher, so a deep ITM far put is legitimately cheaper than the near one;
            # a raw-price comparison would flag that as a (false) violation.
            f_near, f_far = near.forward or near.index, far.forward or far.index
            if f_near is None or f_far is None:
                continue
            tv_near = near.bid - near.intrinsic_at(f_near)
            tv_far = far.ask - far.intrinsic_at(f_far)
            g = tv_near - tv_far
            if g > 0:
                out.append(StrategyCandidate(
                    "calendar", und, near.expiry_date, (src,), [Leg(far, "buy"), Leg(near, "sell")], g,
                    f"{t}({k}) time value: {near.expiry_date} bid {tv_near:.2f} > {far.expiry_date} ask {tv_far:.2f}",
                    soft=True,
                    notes=[
                        "Time value = price - intrinsic at that expiry's forward "
                        f"(near F {f_near:.2f}, far F {f_far:.2f}).",
                        "Soft bound: the far leg stays open after the near expiry; not a locked-in payoff.",
                    ]))
    return out


@dataclass(frozen=True, slots=True)
class SyntheticForward:
    source: DataSource
    underlying: str
    expiry_date: str
    expiry: object
    best_bid: Decimal | None  # max over K of K + C.bid - P.ask (you can SELL the forward here)
    best_bid_strike: Decimal | None
    best_ask: Decimal | None  # min over K of K + C.ask - P.bid (you can BUY the forward here)
    best_ask_strike: Decimal | None
    index: Decimal | None
    venue_forward: Decimal | None


def synthetic_forwards(quotes: list[OptionQuote]) -> list[SyntheticForward]:
    out = []
    for (src, und, exp), chain in _group(quotes).items():
        bb = ba = bbk = bak = None
        index = fwd = expiry = None
        for k, pair in chain.items():
            c, p = pair.get("C"), pair.get("P")
            if c is None or p is None:
                continue
            index = index or c.index
            fwd = fwd or c.forward
            expiry = c.expiry
            if c.bid is not None and p.ask is not None:
                v = k + c.bid - p.ask
                if bb is None or v > bb:
                    bb, bbk = v, k
            if c.ask is not None and p.bid is not None:
                v = k + c.ask - p.bid
                if ba is None or v < ba:
                    ba, bak = v, k
        if bb is not None or ba is not None:
            out.append(SyntheticForward(src, und, exp, expiry, bb, bbk, ba, bak, index, fwd))
    return out


def _cross_synthetic(quotes: list[OptionQuote], forwards: list[SyntheticForward]):
    by_key = {(f.source, f.underlying, f.expiry_date): f for f in forwards}
    chains = _group(quotes)
    out = []
    for f_d in forwards:
        if f_d.source is not DataSource.DELTA_INDIA:
            continue
        f_o = by_key.get((DataSource.BYBIT, f_d.underlying, f_d.expiry_date))
        if f_o is None:
            continue
        for long_f, short_f in ((f_d, f_o), (f_o, f_d)):
            if long_f.best_ask is None or short_f.best_bid is None:
                continue
            g = short_f.best_bid - long_f.best_ask
            if g <= 0:
                continue
            lc = chains[(long_f.source, long_f.underlying, long_f.expiry_date)][long_f.best_ask_strike]
            sc = chains[(short_f.source, short_f.underlying, short_f.expiry_date)][short_f.best_bid_strike]
            legs = [Leg(lc["C"], "buy"), Leg(lc["P"], "sell"), Leg(sc["C"], "sell"), Leg(sc["P"], "buy")]
            hours = (lc["C"].expiry - sc["C"].expiry).total_seconds() / 3600
            spot = lc["C"].index or lc["C"].forward
            sigma = next((x.model.iv_mid for x in (lc["C"], sc["C"]) if x.model and x.model.iv_mid), None)
            risk = (gap_risk_1sigma(1.0, float(spot), sigma, gap_years(lc["C"].expiry, sc["C"].expiry))
                    if hours and spot and sigma else 0.0)
            out.append(StrategyCandidate(
                "cross_synthetic", f_d.underlying, f_d.expiry_date, (long_f.source, short_f.source), legs, g,
                f"Synthetic forward long on {long_f.source.value} at {long_f.best_ask} "
                f"(K={long_f.best_ask_strike}), short on {short_f.source.value} at {short_f.best_bid} "
                f"(K={short_f.best_bid_strike})",
                gap_hours=hours, gap_risk_1sigma=risk,
                notes=["Payoff includes S_short - S_long settlement difference (settlement-gap risk)."]))
    return out


def scan_strategies(quotes: list[OptionQuote]) -> tuple[list[StrategyCandidate], list[SyntheticForward]]:
    candidates: list[StrategyCandidate] = []
    for (src, und, exp), chain in _group(quotes).items():
        candidates += _verticals(src, und, exp, chain)
        candidates += _butterflies(src, und, exp, chain)
        candidates += _boxes(src, und, exp, chain)
    candidates += _calendars(quotes)
    forwards = synthetic_forwards(quotes)
    candidates += _cross_synthetic(quotes, forwards)
    return candidates, forwards
