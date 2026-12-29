"""Turn a ScanSnapshot + selected Indian venue into API view models.

Venue mapping: legs whose data source is Delta use the Delta India fee profile; legs
whose data source is Bybit use the fee profile of the selected Indian venue
(CoinSwitch by default) and are shown under that venue's name.
"""

from datetime import datetime
from decimal import Decimal

from app.adapters.base import OrderBookLevel
from app.analytics import costs as ca
from app.analytics.cross import CrossPair, Direction
from app.analytics.engine import ScanSnapshot
from app.analytics.fees import FeeBreakdown, FeeProfile, get_fee_profile
from app.analytics.margin import (
    annualized_pct,
    capital_per_unit,
    days_between,
    return_on_capital_pct,
    venue_short_margin_per_unit,
)
from app.analytics.options import OptionQuote
from app.analytics.persistence import Episode, PersistenceStats, episode_key
from app.analytics.pricing import Evaluation, LegCost, evaluate
from app.analytics.risk import SECONDS_PER_YEAR
from app.analytics.strategies import StrategyCandidate
from app.schemas import scanner as s
from app.venues.registry import DataSource, VenueProfile, get_venue

ZERO = Decimal(0)
WIDE_SPREAD = Decimal("0.20")
LOW_PREMIUM = Decimal("1")


class VenueContext:
    """Fee profiles and display names for one request."""

    def __init__(self, venue_code: str):
        self.venue: VenueProfile = get_venue(venue_code)
        if self.venue.data_source is not DataSource.BYBIT:
            raise ValueError("venue must be an Indian venue backed by Bybit data")
        self.venue_fees: FeeProfile = get_fee_profile(venue_code)
        self.delta_fees: FeeProfile = get_fee_profile("delta_india")
        self.delta_name = get_venue("delta_india").display_name

    def profile_for(self, source: DataSource) -> FeeProfile:
        return self.delta_fees if source is DataSource.DELTA_INDIA else self.venue_fees

    def name_for(self, source: DataSource | str) -> str:
        src = DataSource(source)
        return self.delta_name if src is DataSource.DELTA_INDIA else self.venue.display_name

    def supports(self, underlying: str) -> bool:
        return underlying in self.venue.option_underlyings


# ------------------------------------------------------------------ cross scanner
def _flags(pair: CrossPair, direction: Direction, ev: Evaluation, now: datetime, stale_s: float):
    flags = []
    if pair.settle_gap_hours:
        flags.append("settlement_gap")
    for q in (pair.delta, pair.other):
        if q.mid and q.bid and q.ask and (q.ask - q.bid) / q.mid > WIDE_SPREAD:
            flags.append("wide_spread")
            break
    if any((now - q.quote_time).total_seconds() > stale_s for q in (pair.delta, pair.other)):
        flags.append("stale_quote")
    if ev.max_qty is None or ev.max_qty <= 0:
        flags.append("below_lot_size")
    legs = pair.legs(direction)
    if legs and legs[0].price is not None and legs[0].price < LOW_PREMIUM:
        flags.append("tiny_premium")
    if any(lc.trading.capped for lc in ev.legs):
        flags.append("fee_capped")
    if any(q.is_daily for q in (pair.delta, pair.other)):
        flags.append("daily_expiry")
    return flags


def _iv_mid(q: OptionQuote) -> float | None:
    return q.model.iv_mid if q.model else None


def cross_row(ctx: VenueContext, pair: CrossPair, direction: Direction, now: datetime,
              stale_s: float) -> tuple[s.CrossRow, Evaluation] | None:
    legs = pair.legs(direction)
    gross = pair.gross(direction)
    if legs is None or gross is None:
        return None
    ev = evaluate(legs, gross, ctx.profile_for)
    buy, sell = legs[0], legs[1]
    iv_d, iv_v = _iv_mid(pair.delta), _iv_mid(pair.other)
    risk = pair.gap_risk_1sigma
    sq = sell.quote
    margin = venue_short_margin_per_unit(
        ctx.profile_for(sq.source).venue_code, sq.underlying, sq.option_type, sq.strike,
        sq.index or sq.forward or sq.strike, sell.price, sq.mark,
    )
    capital = capital_per_unit(buy.price, ev.trading_fees, margin)
    roc = return_on_capital_pct(ev.net, capital)
    days = max(days_between(now, max(pair.delta.expiry, pair.other.expiry)), Decimal(0))
    row = s.CrossRow(
        key=pair.key,
        direction=direction,
        asset=pair.underlying,
        expiry_date=pair.expiry_date,
        strike=pair.strike,
        option_type=pair.option_type,
        delta_bid=pair.delta.bid,
        delta_ask=pair.delta.ask,
        delta_bid_qty=pair.delta.bid_qty,
        delta_ask_qty=pair.delta.ask_qty,
        venue_bid=pair.other.bid,
        venue_ask=pair.other.ask,
        venue_bid_qty=pair.other.bid_qty,
        venue_ask_qty=pair.other.ask_qty,
        buy_on=ctx.name_for(buy.quote.source),
        sell_on=ctx.name_for(sell.quote.source),
        buy_price=buy.price,
        sell_price=sell.price,
        diff=gross,
        diff_pct=float(gross / buy.price * 100) if buy.price else 0.0,
        trading_fees=ev.trading_fees,
        settlement_fees=ev.settlement_fees,
        net=ev.net,
        net_pct=float(ev.net / buy.price * 100) if buy.price else 0.0,
        margin_unit=margin,
        capital_unit=capital,
        roc_pct=roc,
        days_to_settle=float(days),
        annualized_pct=annualized_pct(roc, days),
        max_qty=ev.max_qty,
        net_at_qty=ev.net_at_max_qty,
        iv_delta=iv_d,
        iv_venue=iv_v,
        iv_diff_pts=(iv_v - iv_d) * 100 if iv_d is not None and iv_v is not None else None,
        gap_hours=pair.settle_gap_hours,
        gap_risk_1sigma=risk,
        edge_to_risk=float(ev.net) / risk if risk else None,
        flags=_flags(pair, direction, ev, now, stale_s),
    )
    return row, ev


SORTS = {
    "net": lambda r: float(r.net),
    "diff": lambda r: float(r.diff),
    "diff_pct": lambda r: r.diff_pct,
    "net_pct": lambda r: r.net_pct,
    "roc": lambda r: r.roc_pct if r.roc_pct is not None else float("-inf"),
    "edge_risk": lambda r: r.edge_to_risk if r.edge_to_risk is not None else float("-inf"),
    "profit_qty": lambda r: float(r.net_at_qty) if r.net_at_qty is not None else float("-inf"),
    "iv_diff": lambda r: abs(r.iv_diff_pts) if r.iv_diff_pts is not None else float("-inf"),
}


def cross_view(
    snap: ScanSnapshot | None, ctx: VenueContext, *, asset: str, expiry: str, option_type: str,
    direction: str, sort: str, min_diff: Decimal, min_diff_pct: float, min_price: Decimal,
    positive_only: bool, net_positive_only: bool, limit: int, stale_s: float, now: datetime,
    ages: dict[str, float] | None = None,
) -> s.CrossResponse:
    rows: list[s.CrossRow] = []
    matched = opportunities = 0
    directions: list[Direction] = (
        ["buy_delta", "sell_delta"] if direction == "both" else [direction]  # type: ignore[list-item]
    )
    for pair in snap.pairs if snap else []:
        if not ctx.supports(pair.underlying):
            continue
        if asset != "ALL" and pair.underlying != asset:
            continue
        if expiry != "ALL" and pair.expiry_date != expiry:
            continue
        if option_type != "ALL" and pair.option_type != option_type:
            continue
        matched += 1
        counted = False
        for d in directions:
            built = cross_row(ctx, pair, d, now, stale_s)
            if built is None:
                continue
            r, _ = built
            if r.diff > 0 and not counted:
                opportunities += 1
                counted = True
            if positive_only and r.diff <= 0:
                continue
            if net_positive_only and r.net <= 0:
                continue
            if r.diff < min_diff or r.diff_pct < min_diff_pct or r.buy_price < min_price:
                continue
            if ages:
                r.live_for_s = ages.get(episode_key(ctx.venue.code, pair.key, d))
            rows.append(r)
    rows.sort(key=SORTS.get(sort, SORTS["net"]), reverse=True)
    best = max(rows, key=lambda r: r.net, default=None)
    return s.CrossResponse(
        generated_at=snap.generated_at if snap else None,
        venue_code=ctx.venue.code,
        venue_name=ctx.venue.display_name,
        venue_fees_verified=ctx.venue_fees.verified,
        stats=s.CrossStats(
            matched=matched,
            opportunities=opportunities,
            filtered=len(rows),
            shown=min(len(rows), limit),
            best_net=best.net if best else None,
            best_net_key=best.key if best else None,
        ),
        rows=rows[:limit],
    )


# ------------------------------------------------------------------ shared detail pieces
def fee_out(f: FeeBreakdown) -> s.FeeBreakdownOut:
    return s.FeeBreakdownOut(
        notional_fee=f.notional_fee, cap_fee=f.cap_fee, fee_before_gst=f.fee_before_gst,
        gst=f.gst, total=f.total, capped=f.capped,
    )


def leg_out(ctx: VenueContext, lc: LegCost) -> s.LegOut:
    q = lc.leg.quote
    return s.LegOut(
        venue_code=lc.venue_code,
        venue_name=ctx.name_for(q.source),
        data_source=q.source.value,
        symbol=q.symbol,
        strike=q.strike,
        option_type=q.option_type,
        expiry=q.expiry,
        side=lc.leg.side,
        ratio=lc.leg.ratio,
        price=lc.leg.price,
        qty_available=lc.leg.qty_available,
        fee_index=lc.fee_index,
        trading_fee=fee_out(lc.trading),
        settlement_value_est=lc.settlement_value_est,
        settlement_fee=fee_out(lc.settlement),
        is_daily=q.is_daily,
    )


def quote_detail(ctx: VenueContext, q: OptionQuote) -> s.QuoteDetail:
    m = q.model
    return s.QuoteDetail(
        venue_name=ctx.name_for(q.source),
        data_source=q.source.value,
        symbol=q.symbol,
        expiry=q.expiry,
        bid=q.bid, ask=q.ask, bid_qty=q.bid_qty, ask_qty=q.ask_qty, mark=q.mark,
        index=q.index, forward=q.forward, lot_step=q.lot_step,
        exch_mark_iv=q.exch_mark_iv, exch_delta=q.exch_delta,
        model_t_years=m.t_years if m else None,
        model_forward=m.forward if m else None,
        model_iv_bid=m.iv_bid if m else None,
        model_iv_ask=m.iv_ask if m else None,
        model_iv_mid=m.iv_mid if m else None,
        model_delta=m.delta if m else None,
        model_gamma=m.gamma if m else None,
        model_vega=m.vega if m else None,
        model_theta=m.theta if m else None,
        quote_time=q.quote_time,
    )


FORMULAS = {
    "gross": "gross = sell-venue bid - buy-venue ask   (per 1 unit of underlying)",
    "diff_pct": "diff % = gross / buy price x 100",
    "trading_fee": "trading fee per leg = min(taker rate x index, premium cap x option price) x (1 + GST)",
    "settlement_fee": "settlement fee per leg = min(delivery rate x index, delivery cap x intrinsic value "
    "at current forward) x (1 + GST); CoinSwitch / Shark / CoinDCX: 0 on daily expiries",
    "net": "net = gross - trading fees (both legs) - estimated settlement fees (both legs)",
    "costs": "all-in at a size: each leg walks its live book; slippage = |average - best| x qty; total costs = "
    "opening fees + settlement (closing) fees + slippage on both exchanges; net = gross at best prices - total "
    "costs; net ROI = net / (premium paid + opening fees + short margin) x 100",
    "qty": "max qty = min(ask size on buy venue, bid size on sell venue), rounded down to the "
    "least common multiple of both lot sizes",
    "gap_risk": "gap risk (1 sigma) = |delta of the leg still open| x spot x IV x sqrt(gap hours / 8760)",
    "edge_to_risk": "edge/risk = net / gap risk (1 sigma); below ~1 the settlement gap can erase the edge",
    "iv": "IV from Black-76, r = 0, on each expiry's forward (CoinSwitch / Shark / CoinDCX: the book's "
    "underlying price; Delta: put-call parity)",
}


def cross_detail(
    snap: ScanSnapshot, ctx: VenueContext, key: str, direction: Direction, books: list[s.BookOut],
    now: datetime, stale_s: float,
) -> s.CrossDetail | None:
    pair = snap.pairs_by_key.get(key)
    if pair is None:
        return None
    built = cross_row(ctx, pair, direction, now, stale_s)
    if built is None:
        return None
    row, ev = built
    legs = pair.legs(direction) or []
    leg_books = _leg_books(legs, books)
    have_books = all(b is not None for b in leg_books)
    depth = ca.book_depth(leg_books, legs) if have_books else None
    # the ladder goes past the best-level size when the books show deeper liquidity
    limit = max(ev.max_qty or ZERO, depth or ZERO)
    ladder: list[s.QtyProfit] = []
    step = ev.qty_step
    if limit > 0:
        for mult in (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000):
            qty = step * mult
            if qty > limit:
                break
            ladder.append(_ladder_rung(ctx, legs, qty, ev.net, leg_books if have_books else None))
        for extra in (ev.max_qty, depth):
            if extra and extra > 0 and all(r.qty != extra for r in ladder):
                ladder.append(_ladder_rung(ctx, legs, extra, ev.net, leg_books if have_books else None))
        ladder.sort(key=lambda r: r.qty)
    costs_qty = ev.max_qty if ev.max_qty and ev.max_qty > 0 else step
    costs = _pair_costs_out(ctx, ca.pair_costs_at_qty(legs, costs_qty, ctx.profile_for,
                                                      leg_books if have_books else None))
    notes = []
    if pair.settle_gap_hours:
        first = ctx.name_for(DataSource.BYBIT if pair.open_leg_source is DataSource.DELTA_INDIA
                             else DataSource.DELTA_INDIA)
        notes.append(
            f"Settlement times differ by {abs(pair.settle_gap_hours):.1f} h: the {first} leg settles "
            f"first, the {ctx.name_for(pair.open_leg_source)} leg stays open until its own settlement."
        )
    notes.append(f"Delta settles in USD on its .DE index; {ctx.venue.display_name} settles in USDT on its "
                 "own index - a small index/stablecoin basis is not modelled.")
    if not ctx.venue_fees.verified:
        notes.append(f"{ctx.venue.display_name} fee profile contains assumptions: {ctx.venue_fees.notes}")
    notes.append(f"{ctx.venue.display_name} prices come from its shared options order book (evidence: "
                 f"{ctx.venue.source_confidence.value}); the venue's own app may add markups.")
    return s.CrossDetail(
        row=row,
        legs=[leg_out(ctx, lc) for lc in ev.legs],
        delta_quote=quote_detail(ctx, pair.delta),
        venue_quote=quote_detail(ctx, pair.other),
        books=books,
        profit_ladder=ladder,
        costs=costs,
        formulas=FORMULAS,
        notes=notes,
    )


# ------------------------------------------------------------------ strategies
def strategy_row(ctx: VenueContext, c: StrategyCandidate, now: datetime) -> tuple[s.StrategyRow, Evaluation]:
    ev = evaluate(c.legs, c.gross, ctx.profile_for)
    expiry = min(lg.quote.expiry for lg in c.legs)
    row = s.StrategyRow(
        key=c.key,
        kind=c.kind,
        asset=c.underlying,
        expiry_date=c.expiry_date,
        venues=sorted({ctx.name_for(src) for src in c.sources}),
        legs=[
            s.StrategyLegBrief(
                venue_name=ctx.name_for(lg.quote.source), symbol=lg.quote.symbol, strike=lg.quote.strike,
                option_type=lg.quote.option_type, side=lg.side, ratio=lg.ratio, price=lg.price,
                qty_available=lg.qty_available,
            )
            for lg in c.legs
        ],
        gross=c.gross,
        trading_fees=ev.trading_fees,
        settlement_fees=ev.settlement_fees,
        net=ev.net,
        max_qty=ev.max_qty,
        net_at_qty=ev.net_at_max_qty,
        premium_outlay=ev.premium_outlay,
        days_to_expiry=max((expiry - now).total_seconds(), 0) / 86400,
        soft=c.soft,
        gap_hours=c.gap_hours,
        gap_risk_1sigma=c.gap_risk_1sigma,
        description=c.description,
        notes=c.notes,
        annual_yield_pct=c.annual_yield_pct,
    )
    return row, ev


STRATEGY_FORMULAS = {
    "gross": "gross = cash received - cash paid at executable prices + guaranteed payoff (per unit)",
    "fees": "each leg: trading fee + estimated settlement fee, scaled by leg ratio (same formulas as "
    "the cross scanner)",
    "net": "net = gross - fees",
}


def strategy_view(
    snap: ScanSnapshot | None, ctx: VenueContext, *, kind: str, source: str, asset: str,
    include_soft: bool, net_positive_only: bool, limit: int, now: datetime,
) -> s.StrategyResponse:
    rows = []
    counts: dict[str, int] = {}
    for c in snap.strategies if snap else []:
        if any(src is DataSource.BYBIT for src in c.sources) and not ctx.supports(c.underlying):
            continue
        if asset != "ALL" and c.underlying != asset:
            continue
        if source != "ALL" and source not in {x.value for x in c.sources}:
            continue
        if c.soft and not include_soft:
            continue
        counts[c.kind] = counts.get(c.kind, 0) + 1
        if kind != "ALL" and c.kind != kind:
            continue
        r, _ = strategy_row(ctx, c, now)
        if net_positive_only and r.net <= 0:
            continue
        rows.append(r)
    rows.sort(key=lambda r: float(r.net), reverse=True)
    return s.StrategyResponse(
        generated_at=snap.generated_at if snap else None,
        venue_code=ctx.venue.code,
        venue_name=ctx.venue.display_name,
        counts=counts,
        rows=rows[:limit],
    )


def strategy_detail(snap: ScanSnapshot, ctx: VenueContext, key: str, now: datetime):
    c = next((x for x in snap.strategies if x.key == key), None)
    if c is None:
        return None
    row, ev = strategy_row(ctx, c, now)
    return s.StrategyDetail(row=row, legs=[leg_out(ctx, lc) for lc in ev.legs], formulas=STRATEGY_FORMULAS)


# ------------------------------------------------------------------ chain / smile / forwards
def _chain_side(q: OptionQuote | None) -> s.ChainSide | None:
    if q is None:
        return None
    m = q.model
    return s.ChainSide(
        symbol=q.symbol, bid=q.bid, ask=q.ask, bid_qty=q.bid_qty, ask_qty=q.ask_qty, mark=q.mark,
        iv_bid=m.iv_bid if m else None, iv_ask=m.iv_ask if m else None, iv_mid=m.iv_mid if m else None,
        exch_iv=q.exch_mark_iv, delta=m.delta if m else None, gamma=m.gamma if m else None,
        vega=m.vega if m else None, theta=m.theta if m else None,
    )


def chain_view(snap: ScanSnapshot | None, ctx: VenueContext, source: str, asset: str, expiry: str):
    qs = [q for q in (snap.quotes if snap else [])
          if q.source.value == source and q.underlying == asset and q.expiry_date == expiry]
    by_strike: dict[Decimal, dict[str, OptionQuote]] = {}
    for q in qs:
        by_strike.setdefault(q.strike, {})[q.option_type] = q
    any_q = qs[0] if qs else None
    return s.ChainResponse(
        venue_name=ctx.name_for(source),
        data_source=source,
        asset=asset,
        expiry_date=expiry,
        settlement_time=any_q.expiry if any_q else None,
        index=any_q.index if any_q else None,
        forward=any_q.forward if any_q else None,
        t_years=any_q.model.t_years if any_q and any_q.model else None,
        rows=[s.ChainRow(strike=k, call=_chain_side(v.get("C")), put=_chain_side(v.get("P")))
              for k, v in sorted(by_strike.items())],
    )


def smile_view(snap: ScanSnapshot | None, ctx: VenueContext, asset: str, expiry: str):
    out = []
    for src in (DataSource.DELTA_INDIA, DataSource.BYBIT):
        if src is DataSource.BYBIT and not ctx.supports(asset):
            continue
        qs = [q for q in (snap.quotes if snap else [])
              if q.source is src and q.underlying == asset and q.expiry_date == expiry and q.model]
        if not qs:
            continue
        fwd = qs[0].model.forward
        pts = [
            s.SmilePoint(strike=float(q.strike), iv_mid=q.model.iv_mid, iv_bid=q.model.iv_bid,
                         iv_ask=q.model.iv_ask, option_type=q.option_type)
            for q in sorted(qs, key=lambda x: x.strike)
            # out-of-the-money side only: cleaner, more liquid smile
            if (q.is_call and float(q.strike) >= fwd) or (not q.is_call and float(q.strike) < fwd)
        ]
        out.append(s.SmileSeries(venue_name=ctx.name_for(src), data_source=src.value, forward=fwd,
                                 points=pts))
    return out


def forwards_view(snap: ScanSnapshot | None, ctx: VenueContext, asset: str, now: datetime):
    rows = []
    for f in snap.forwards if snap else []:
        if asset != "ALL" and f.underlying != asset:
            continue
        if f.source is DataSource.BYBIT and not ctx.supports(f.underlying):
            continue
        mid = (f.best_bid + f.best_ask) / 2 if f.best_bid is not None and f.best_ask is not None else None
        basis = ann = None
        if mid is not None and f.index:
            basis = float((mid - f.index) / f.index * 100)
            years = (f.expiry - now).total_seconds() / SECONDS_PER_YEAR if f.expiry else 0
            ann = basis / years if years > 1 / 365 else None
        rows.append(s.ForwardRow(
            venue_name=ctx.name_for(f.source), data_source=f.source.value, asset=f.underlying,
            expiry_date=f.expiry_date, best_bid=f.best_bid, best_bid_strike=f.best_bid_strike,
            best_ask=f.best_ask, best_ask_strike=f.best_ask_strike, mid=mid, index=f.index,
            venue_forward=f.venue_forward, basis_vs_index_pct=basis, annualized_basis_pct=ann,
        ))
    rows.sort(key=lambda r: (r.asset, r.expiry_date, r.data_source))
    return rows


# ------------------------------------------------------------------ persistence
LIVE_DEFINITION = (
    "An opportunity is live in a scan when, at that venue's fees, net > 0 after trading + estimated "
    "settlement fees, at least one common lot is available on both books, and neither quote is stale. "
    "An episode lasts from the first scan it is live to the last; durations are lower bounds at scan "
    "resolution. Open episodes and those cut by a data gap or restart are censored (Kaplan-Meier)."
)


def episode_out(ctx: VenueContext, e: Episode, now: datetime) -> s.EpisodeOut:
    buy_delta = e.direction == "buy_delta"
    return s.EpisodeOut(
        pair_key=e.pair_key, direction=e.direction,
        buy_on=ctx.delta_name if buy_delta else ctx.venue.display_name,
        sell_on=ctx.venue.display_name if buy_delta else ctx.delta_name,
        asset=e.asset, expiry_date=e.expiry_date, strike=e.strike, option_type=e.option_type,
        first_seen=e.first_seen, last_seen=e.last_seen, ended_at=e.ended_at, end_reason=e.end_reason,
        scans=e.scans, lower_s=e.lower_s, upper_s=e.upper_s,
        open_net=e.open_net, peak_net=e.peak_net, last_net=e.last_net,
        peak_net_at_qty=e.peak_net_at_qty, open_max_qty=e.open_max_qty,
        open_edge_to_risk=e.open_edge_to_risk, gap_hours=e.gap_hours,
    )


def persistence_view(
    ctx: VenueContext, stats: PersistenceStats, *, open_eps: list[Episode], recent: list[Episode],
    window_hours: float, observed_hours: float, tracking_since: datetime | None, scan_interval_s: float,
    scans: int, data_gaps: int, now: datetime,
) -> s.PersistenceResponse:
    grp = lambda g: s.GroupStatsOut(  # noqa: E731
        label=g.label, episodes=g.episodes, median_lower_s=g.median_lower_s, survive_60s=g.survive_60s
    )
    return s.PersistenceResponse(
        venue_code=ctx.venue.code, venue_name=ctx.venue.display_name,
        window_hours=window_hours, observed_hours=observed_hours, tracking_since=tracking_since,
        scan_interval_s=scan_interval_s, scans=scans, data_gaps=data_gaps, live_definition=LIVE_DEFINITION,
        episodes=stats.episodes, ended=stats.ended, censored=stats.censored, open_now=stats.open_now,
        single_scan_share=stats.single_scan_share, episodes_per_hour=stats.episodes_per_hour,
        median_lower_s=stats.median_lower_s, p75_lower_s=stats.p75_lower_s, p90_lower_s=stats.p90_lower_s,
        max_lower_s=stats.max_lower_s, median_upper_s=stats.median_upper_s, mean_peak_net=stats.mean_peak_net,
        survival=[s.SurvivalPoint(t_s=t, share=v) for t, v in stats.survival.items()],
        curve=[s.SurvivalPoint(t_s=t, share=v) for t, v in stats.curve],
        histogram=[s.HistBucket(from_s=a, to_s=b, count=n) for a, b, n in stats.histogram],
        by_asset=[grp(g) for g in stats.by_asset],
        by_peak=[grp(g) for g in stats.by_peak],
        open=[episode_out(ctx, e, now) for e in open_eps],
        recent=[episode_out(ctx, e, now) for e in recent],
    )


# ------------------------------------------------------------------ all-in costs
def _leg_books(legs, books: list[s.BookOut]) -> list[ca.Book | None]:
    """Match each leg to its fetched order book (by symbol), as adapter levels."""
    by_symbol = {b.symbol: b for b in books if not b.error and (b.bids or b.asks)}
    out: list[ca.Book | None] = []
    for leg in legs:
        b = by_symbol.get(leg.quote.symbol)
        out.append(None if b is None else (
            [OrderBookLevel(price=lv.price, size=lv.size) for lv in b.bids],
            [OrderBookLevel(price=lv.price, size=lv.size) for lv in b.asks],
        ))
    return out


def cost_summary_out(summary: ca.CostSummary) -> dict:
    return dict(
        gross=summary.gross, opening_fees=summary.opening_fees, closing_fees=summary.closing_fees,
        slippage=summary.slippage, total_costs=summary.total_costs, net=summary.net, capital=summary.capital,
        roi_pct=summary.roi_pct,
        legs=[s.CostLegOut(venue_code=lg.venue_code, venue_name=get_venue(lg.venue_code).display_name,
                           side=lg.side, opening_fee=lg.opening_fee, closing_fee=lg.closing_fee,
                           slippage=lg.slippage, total=lg.total) for lg in summary.legs],
    )


def _pair_costs_out(ctx: VenueContext, pc: ca.PairCosts) -> s.PairCostsOut:
    return s.PairCostsOut(qty=pc.qty, book_based=pc.book_based, complete=pc.complete,
                          **cost_summary_out(pc.summary))


def _ladder_rung(ctx: VenueContext, legs, qty: Decimal, net_unit: Decimal, books) -> s.QtyProfit:
    pc = ca.pair_costs_at_qty(legs, qty, ctx.profile_for, books)
    sm = pc.summary
    return s.QtyProfit(qty=qty, net=net_unit * qty, slippage=sm.slippage if pc.book_based else None,
                       total_costs=sm.total_costs, net_after_costs=sm.net, roi_pct=sm.roi_pct,
                       complete=pc.complete)
