"""Market, scanner, chain and fee endpoints. Routes only orchestrate."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from app.analytics.engine import ScanSnapshot
from app.analytics.fees import FEE_PROFILES
from app.analytics.persistence import summarize
from app.api.deps import ViewerDep
from app.core import plans
from app.core.timeutil import utc_now
from app.ingestion.service import IngestionService
from app.models.instrument import Instrument
from app.models.market_snapshot import MarketSnapshot
from app.schemas import scanner as s
from app.services import views
from app.services.auth import Viewer
from app.services.persistence import load_episodes
from app.venues.registry import DATA_SOURCE_LABELS, DataSource

router = APIRouter(prefix="/api/v1", tags=["market"])

Asset = Literal["ALL", "BTC", "ETH", "XAUT"]
VenueCode = Literal["coinswitch", "shark_exchange", "coindcx"]


def _svc(request: Request) -> IngestionService:
    svc = getattr(request.app.state, "ingestion", None)
    if svc is None:
        raise HTTPException(503, "market-data ingestion is disabled")
    return svc


def _snap(request: Request) -> ScanSnapshot | None:
    return _svc(request).snapshot


def _ctx(venue: str) -> views.VenueContext:
    try:
        return views.VenueContext(venue)
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


def _stale_s(request: Request) -> float:
    return request.app.state.settings.stale_quote_seconds


# ------------------------------------------------------------------ market
@router.get("/market/status", response_model=s.MarketStatusOut)
async def market_status(request: Request) -> s.MarketStatusOut:
    svc = _svc(request)
    snap = svc.snapshot
    return s.MarketStatusOut(
        generated_at=snap.generated_at if snap else None,
        next_refresh_at=svc.next_refresh_at,
        scan_interval_s=svc.scan_interval_s,
        compute_ms=snap.compute_ms if snap else None,
        counts=snap.counts if snap else {},
        quotes=len(snap.quotes) if snap else 0,
        matched_pairs=len(snap.pairs) if snap else 0,
        strategy_candidates=len(snap.strategies) if snap else 0,
        sources=[
            s.SourceStatusOut(
                source=st.source, label=DATA_SOURCE_LABELS[DataSource(st.source)],
                last_success=st.last_success, last_error=st.last_error,
                last_error_at=st.last_error_at, latency_ms=st.latency_ms,
                instruments=st.instruments, tickers=st.tickers,
            )
            for st in svc.status.values()
        ],
    )


@router.get("/market/expiries", response_model=list[s.ExpiryOut])
async def expiries(request: Request, asset: Asset = "ALL") -> list[s.ExpiryOut]:
    snap = _snap(request)
    seen: dict[tuple[str, str], dict] = {}
    for q in snap.quotes if snap else []:
        if asset != "ALL" and q.underlying != asset:
            continue
        e = seen.setdefault((q.underlying, q.expiry_date), {"delta_india": None, "bybit": None})
        e[q.source.value] = q.expiry
    return [
        s.ExpiryOut(underlying=u, expiry_date=d, delta_india=v["delta_india"] is not None,
                    bybit=v["bybit"] is not None, delta_settlement=v["delta_india"],
                    bybit_settlement=v["bybit"])
        for (u, d), v in sorted(seen.items())
    ]


# ------------------------------------------------------------------ cross scanner
@router.get("/scanner/cross", response_model=s.CrossResponse)
async def cross_scanner(
    request: Request,
    v: ViewerDep,
    venue: VenueCode = "coinswitch",
    asset: Asset = "ALL",
    expiry: str = "ALL",
    option_type: Literal["ALL", "C", "P"] = "ALL",
    direction: Literal["both", "buy_delta", "sell_delta"] = "both",
    sort: Literal["net", "diff", "diff_pct", "net_pct", "roc", "edge_risk", "profit_qty", "iv_diff"] = "net",
    min_diff: Decimal = Decimal(0),
    min_diff_pct: float = 0.0,
    min_price: Decimal = Decimal(0),
    positive_only: bool = True,
    net_positive_only: bool = False,
    limit: int = Query(500, ge=1, le=5000),
) -> s.CrossResponse:
    svc = _svc(request)
    now = utc_now()
    snap, asset, locked = _plan_view(svc, v, asset, now)
    out = views.cross_view(
        snap, _ctx(venue), asset=asset, expiry=expiry, option_type=option_type,
        direction=direction, sort=sort, min_diff=min_diff, min_diff_pct=min_diff_pct,
        min_price=min_price, positive_only=positive_only, net_positive_only=net_positive_only,
        limit=limit, stale_s=_stale_s(request) + v.ent.scanner_delay_s, now=now, ages=svc.tracker.ages(now),
    )
    if locked is True:
        out.rows = []
    return out.model_copy(update=_plan_fields(v))


def _plan_view(svc: IngestionService, v: Viewer, asset: str, now) -> tuple[ScanSnapshot | None, str, bool]:
    """Snapshot and asset filter the caller's plan allows; locked=True when the asset is not included."""
    snap = svc.snapshot_delayed(v.ent.scanner_delay_s, now)
    allowed = v.ent.assets
    if allowed is None:
        return snap, asset, False
    if asset == "ALL":
        return snap, allowed[0] if len(allowed) == 1 else asset, False
    return snap, asset, asset not in allowed


def _plan_fields(v: Viewer) -> dict:
    allowed = v.ent.assets
    return dict(plan=v.ent.plan, delayed_s=v.ent.scanner_delay_s,
                locked_assets=[a for a in ("BTC", "ETH", "XAUT") if allowed is not None and a not in allowed])


def _check_asset(v: Viewer, key_or_asset: str) -> None:
    """Pair keys start with the asset ("BTC|..."); a bare asset works too."""
    asset = key_or_asset.split("|", 1)[0]
    if not v.ent.allows_asset(asset):
        raise HTTPException(402, plans.needs("pro", f"{asset} opportunities"))


async def _book(svc: IngestionService, ctx: views.VenueContext, source: str, symbol: str) -> s.BookOut:
    inst = svc.instruments.get((source, symbol))
    name = ctx.name_for(source)
    if inst is None:
        return s.BookOut(venue_name=name, symbol=symbol, bids=[], asks=[], error="instrument not found")
    try:
        book = await asyncio.wait_for(svc.adapter(source).fetch_orderbook(inst, 10), timeout=15)
        lv = lambda rows: [s.BookLevelOut(price=x.price, size=x.size) for x in rows[:10]]  # noqa: E731
        return s.BookOut(venue_name=name, symbol=symbol, bids=lv(book.bids), asks=lv(book.asks))
    except Exception as exc:  # noqa: BLE001 - detail view still renders without books
        return s.BookOut(venue_name=name, symbol=symbol, bids=[], asks=[], error=str(exc)[:200])


@router.get("/scanner/cross/detail", response_model=s.CrossDetail)
async def cross_detail(
    request: Request,
    v: ViewerDep,
    key: str,
    direction: Literal["buy_delta", "sell_delta"],
    venue: VenueCode = "coinswitch",
    books: bool = True,
) -> s.CrossDetail:
    _check_asset(v, key)
    svc = _svc(request)
    snap = svc.snapshot_delayed(v.ent.scanner_delay_s, utc_now())
    books = books and v.ent.order_books
    ctx = _ctx(venue)
    pair = snap.pairs_by_key.get(key) if snap else None
    if pair is None:
        raise HTTPException(404, "pair not found in the latest scan")
    book_list = []
    if books:
        book_list = list(await asyncio.gather(
            _book(svc, ctx, pair.delta.source.value, pair.delta.symbol),
            _book(svc, ctx, pair.other.source.value, pair.other.symbol),
        ))
    detail = views.cross_detail(snap, ctx, key, direction, book_list, utc_now(),
                                _stale_s(request) + v.ent.scanner_delay_s)
    if detail is None:
        raise HTTPException(404, "no executable quotes for this direction")
    if not v.ent.order_books:
        detail.costs = None  # all-in costs with live-book slippage are a Pro feature
    return detail


# ------------------------------------------------------------------ strategies
@router.get("/scanner/strategies", response_model=s.StrategyResponse)
async def strategies(
    request: Request,
    v: ViewerDep,
    venue: VenueCode = "coinswitch",
    kind: str = "ALL",
    source: Literal["ALL", "delta_india", "bybit"] = "ALL",
    asset: Asset = "ALL",
    include_soft: bool = True,
    net_positive_only: bool = False,
    limit: int = Query(300, ge=1, le=5000),
) -> s.StrategyResponse:
    now = utc_now()
    snap, asset, locked = _plan_view(_svc(request), v, asset, now)
    out = views.strategy_view(
        snap, _ctx(venue), kind=kind, source=source, asset=asset,
        include_soft=include_soft, net_positive_only=net_positive_only, limit=limit, now=now,
    )
    if locked:
        out.rows = []
    return out.model_copy(update=_plan_fields(v))


@router.get("/scanner/strategies/detail", response_model=s.StrategyDetail)
async def strategy_detail(request: Request, v: ViewerDep, key: str, venue: VenueCode = "coinswitch"):
    snap = _svc(request).snapshot_delayed(v.ent.scanner_delay_s, utc_now())
    detail = views.strategy_detail(snap, _ctx(venue), key, utc_now()) if snap else None
    if detail is None:
        raise HTTPException(404, "strategy not found in the latest scan")
    _check_asset(v, detail.row.asset)
    return detail


# ------------------------------------------------------------------ chain, smile, forwards
@router.get("/chain", response_model=s.ChainResponse)
async def chain(
    request: Request, source: Literal["delta_india", "bybit"], asset: Literal["BTC", "ETH", "XAUT"],
    expiry: str, venue: VenueCode = "coinswitch",
):
    return views.chain_view(_snap(request), _ctx(venue), source, asset, expiry)


@router.get("/chain/smile", response_model=list[s.SmileSeries])
async def smile(request: Request, asset: Literal["BTC", "ETH", "XAUT"], expiry: str,
                venue: VenueCode = "coinswitch"):
    return views.smile_view(_snap(request), _ctx(venue), asset, expiry)


@router.get("/forwards", response_model=list[s.ForwardRow])
async def forwards(request: Request, asset: Asset = "ALL", venue: VenueCode = "coinswitch"):
    return views.forwards_view(_snap(request), _ctx(venue), asset, utc_now())


# ------------------------------------------------------------------ persistence
@router.get("/analytics/persistence", response_model=s.PersistenceResponse)
async def persistence(
    request: Request,
    venue: VenueCode = "coinswitch",
    asset: Asset = "ALL",
    hours: float = Query(24, gt=0, le=720),
    min_peak_net: Decimal = Decimal(0),
) -> s.PersistenceResponse:
    """How long cross-venue opportunities stay live: stored episodes + the ones open right now."""
    svc = _svc(request)
    ctx = _ctx(venue)
    now = utc_now()
    since = now - timedelta(hours=hours)
    stored = await load_episodes(request.app.state.sessionmaker, venue, since, asset)
    open_eps = [
        e for e in list(svc.tracker.open.values())
        if e.venue_code == venue and (asset == "ALL" or e.asset == asset)
    ]
    eps = [e for e in stored + open_eps if e.peak_net >= min_peak_net]

    # Rate denominators use the time we actually watched, not the requested window.
    starts = [e.first_seen for e in eps] + ([svc.tracker.since] if svc.tracker.since else [])
    start = max(since, min(starts, default=now))
    observed_s = max((now - start).total_seconds(), 0.0)

    stats = await asyncio.to_thread(summarize, eps, observed_s)
    recent = sorted((e for e in eps if e.ended_at is not None), key=lambda e: e.ended_at, reverse=True)[:100]
    live = sorted((e for e in eps if e.ended_at is None), key=lambda e: e.lower_s, reverse=True)[:100]
    return views.persistence_view(
        ctx, stats, open_eps=live, recent=recent, window_hours=hours, observed_hours=observed_s / 3600,
        tracking_since=svc.tracker.since, scan_interval_s=svc.scan_interval_s, scans=svc.tracker.scans,
        data_gaps=svc.tracker.gaps, now=now,
    )


# ------------------------------------------------------------------ fees & history
@router.get("/fees", response_model=list[s.FeeProfileOut])
async def fees() -> list[s.FeeProfileOut]:
    return [
        s.FeeProfileOut(
            venue_code=p.venue_code, label=p.label, taker_rate=p.taker_rate, maker_rate=p.maker_rate,
            premium_cap=p.premium_cap, delivery_rate=p.delivery_rate, delivery_cap=p.delivery_cap,
            daily_delivery_exempt=p.daily_delivery_exempt, gst_rate=p.gst_rate,
            gst_included=p.gst_included, verified=p.verified, source=p.source, notes=p.notes,
        )
        for p in FEE_PROFILES.values()
        if p.venue_code != "bybit"  # internal reference profile; the UI shows Indian venues only
    ]


@router.get("/history/pair", response_model=s.HistoryResponse)
async def pair_history(request: Request, key: str, minutes: int = Query(240, ge=5, le=10080)):
    snap = _snap(request)
    pair = snap.pairs_by_key.get(key) if snap else None
    if pair is None:
        raise HTTPException(404, "pair not found in the latest scan")
    since = utc_now() - timedelta(minutes=minutes)
    async with request.app.state.sessionmaker() as session:
        ids = dict((await session.execute(
            select(Instrument.source_symbol, Instrument.id).where(
                Instrument.source_symbol.in_([pair.delta.symbol, pair.other.symbol]))
        )).all())
        d_id, o_id = ids.get(pair.delta.symbol), ids.get(pair.other.symbol)
        if d_id is None or o_id is None:
            return s.HistoryResponse(key=key, points=[])
        rows = (await session.execute(
            select(MarketSnapshot.time, MarketSnapshot.instrument_id, MarketSnapshot.best_bid,
                   MarketSnapshot.best_ask)
            .where(MarketSnapshot.instrument_id.in_([d_id, o_id]), MarketSnapshot.time >= since)
            .order_by(MarketSnapshot.time)
        )).all()
    by_time: dict = {}
    for t, iid, bid, ask in rows:
        p = by_time.setdefault(t, {"time": t})
        prefix = "delta" if iid == d_id else "venue"
        p[f"{prefix}_bid"], p[f"{prefix}_ask"] = bid, ask
    return s.HistoryResponse(key=key, points=[s.HistoryPoint(**v) for v in by_time.values()])
