"""Paper trading service: accounts, simulated fills, mark-to-market and automatic settlement.

All maths lives in app.analytics.paper / fx; this module does I/O (DB, public FX/settlement
endpoints) and maps rows to API models. Prices always come from the server's latest scan,
never from the client.

Settlement of an open leg, after its own expiry:
    Delta India - official `settlement_price` from /v2/products/{symbol} (method "official");
                  if not published within 3 h, intrinsic at Delta's last index before expiry.
    Bybit-backed - Bybit settles on a 30-minute index TWAP; we average the Bybit index samples
                  stored in market_snapshots over [expiry - 30 min, expiry] ("index_twap"),
                  falling back to the last stored index before expiry ("index_last").
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.fx.coindcx import CoinDcxFx
from app.analytics import paper as pm
from app.analytics.cross import Direction
from app.analytics.fees import get_fee_profile
from app.analytics.fx import FxRate, UsdtInrQuote, venue_rates
from app.analytics.options import OptionQuote
from app.core.logging import get_logger
from app.core.timeutil import utc_now
from app.models.paper import PaperAccount, PaperLeg, PaperTrade
from app.schemas import paper as ps
from app.services.views import VenueContext
from app.venues.registry import DataSource, get_venue, venues_for_source

log = get_logger(__name__)
ZERO = Decimal(0)

FX_MAX_AGE = timedelta(minutes=5)
DELTA_GRACE = timedelta(minutes=2)
BYBIT_GRACE = timedelta(minutes=5)
TWAP_WINDOW = timedelta(minutes=30)
TWAP_MIN_SAMPLES = 5
DELTA_OFFICIAL_WAIT = timedelta(hours=3)
LAST_INDEX_LOOKBACK = timedelta(hours=6)
CLOSED_SHOWN = 200

FORMULAS = {
    "entry": "entry cash (USD) = -ask x qty (long leg) or +bid x qty (short leg), minus the trading fee",
    "exit": "close now: long sells at bid, short buys back at ask; cash = +/- price x qty - trading fee",
    "settlement": "at expiry: payoff = intrinsic value V x qty (long receives, short pays) - settlement fee",
    "trading_fee": "trading fee = qty x min(taker rate x index, premium cap x price) x (1 + GST)",
    "fx": "INR = USD cash x venue rate; money received converts at the rate's bid, money paid at its ask. "
    "Delta India: fixed 1 USD = 85 INR. Bybit-backed venues: live USDT/INR",
    "margin": "margin blocked for a short leg = margin rate x index x qty (ASSUMPTION), released when it closes",
    "required": "to open: available = cash - blocked margin must cover premium paid + all entry fees + new margin",
    "equity": "equity = cash + value of open legs if closed now (executable price, after fees, today's FX)",
    "pnl": "trade P&L = sum of every leg cash flow (entry + exit or settlement), in USD and in INR",
    "expected_inr": "expected INR = entry cash + estimated settlement at today's forward and today's FX",
    "return_pct": "return % = trade P&L (INR) / capital x 100; capital = premium + fees paid at entry "
    "+ short-leg margin (the money the trade tied up)",
}


class PaperNotFound(LookupError):
    pass


@dataclass
class FxState:
    usdt: UsdtInrQuote | None = None
    error: str | None = None
    checked_at: datetime | None = None


class PaperService:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        ingestion,  # IngestionService (snapshot, adapter(), stale_s)
        fx_client: CoinDcxFx | None,
        starting_inr: Decimal,
        delta_rate: Decimal,
        margin_rate: Decimal,
        stale_s: float,
        fx_refresh_s: float = 30.0,
        settle_check_s: float = 60.0,
    ):
        self.sessionmaker = sessionmaker
        self.ingestion = ingestion
        self.fx_client = fx_client
        self.starting_inr = starting_inr
        self.delta_rate = delta_rate
        self.margin_rate = margin_rate
        self.stale_s = stale_s
        self.fx_refresh_s = fx_refresh_s
        self.settle_check_s = settle_check_s
        self.fx = FxState()
        self._tasks: list[asyncio.Task] = []
        self._lock = asyncio.Lock()  # serialises settlement passes

    # ---- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        if not self._tasks:
            self._tasks = [
                asyncio.create_task(self._loop(self.refresh_fx, self.fx_refresh_s), name="paper_fx"),
                asyncio.create_task(self._loop(self.settle_due, self.settle_check_s), name="paper_settle"),
            ]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except asyncio.CancelledError:
                pass
        self._tasks = []
        if self.fx_client is not None:
            await self.fx_client.close()

    async def _loop(self, fn, every_s: float) -> None:
        while True:
            try:
                await fn()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                log.exception("paper_task_failed", task=fn.__name__, error=str(exc)[:300])
            await asyncio.sleep(every_s)

    # ---- FX --------------------------------------------------------------------
    async def refresh_fx(self) -> None:
        if self.fx_client is None:
            return
        now = utc_now()
        self.fx.checked_at = now
        try:
            t = await self.fx_client.fetch_usdt_inr(now)
            self.fx.usdt = UsdtInrQuote(bid=t.bid, ask=t.ask, as_of=now)
            self.fx.error = None
        except Exception as exc:  # noqa: BLE001 - reported in the API
            self.fx.error = f"{type(exc).__name__}: {exc}"[:200]
            log.warning("usdt_inr_refresh_failed", error=self.fx.error)

    def rates(self, now: datetime) -> dict[str, FxRate]:
        usdt = self.fx.usdt
        if usdt is not None and now - usdt.as_of > FX_MAX_AGE:
            usdt = None  # never convert at a stale rate
        return venue_rates(self.delta_rate, usdt, [v.code for v in venues_for_source(DataSource.BYBIT)])

    def fx_status(self, now: datetime) -> ps.FxStatusOut:
        return ps.FxStatusOut(
            rates=[
                ps.FxRateOut(
                    venue_code=r.venue_code, venue_name=get_venue(r.venue_code).display_name, pair=r.pair,
                    bid=r.bid, ask=r.ask, mid=r.mid, kind=r.kind, source=r.source, as_of=r.as_of, note=r.note,
                )
                for r in self.rates(now).values()
            ],
            usdt_inr_error=self.fx.error,
            usdt_inr_checked_at=self.fx.checked_at,
        )

    # ---- helpers ---------------------------------------------------------------
    def _snapshot(self):
        snap = self.ingestion.snapshot if self.ingestion is not None else None
        if snap is None:
            raise pm.PaperError("no market scan yet; wait a few seconds")
        return snap

    def _plan(self, key: str, direction: Direction, venue: str, qty: Decimal, now: datetime) -> pm.OpenPlan:
        snap = self._snapshot()
        pair = snap.pairs_by_key.get(key)
        if pair is None:
            raise pm.PaperError("this pair is not in the latest scan")
        ctx = VenueContext(venue)
        if not ctx.supports(pair.underlying):
            raise pm.PaperError(f"{ctx.venue.display_name} does not list {pair.underlying} options")
        venue_for = {
            DataSource.DELTA_INDIA: ("delta_india", ctx.delta_name),
            DataSource.BYBIT: (venue, ctx.venue.display_name),
        }
        return pm.plan_open(
            pair, direction, qty, ctx.profile_for, venue_for, self.rates(now), self.margin_rate, now, self.stale_s,
        )

    @staticmethod
    async def _lock_account(session: AsyncSession, account_id: str) -> PaperAccount:
        acc = (await session.execute(
            select(PaperAccount).where(PaperAccount.id == account_id).with_for_update()
        )).scalar_one_or_none()
        if acc is None:
            raise PaperNotFound(account_id)
        return acc

    @staticmethod
    async def _blocked_margin(session: AsyncSession, account_id: str) -> Decimal:
        total = await session.scalar(
            select(func.coalesce(func.sum(PaperLeg.margin_inr), 0))
            .join(PaperTrade, PaperTrade.id == PaperLeg.trade_id)
            .where(PaperTrade.account_id == account_id, PaperLeg.status == "open")
        )
        return Decimal(total or 0)

    # ---- accounts --------------------------------------------------------------
    async def create_account(self) -> str:
        account_id = str(uuid.uuid4())
        async with self.sessionmaker() as session, session.begin():
            session.add(PaperAccount(
                id=account_id, starting_inr=self.starting_inr, cash_inr=self.starting_inr, resets=0,
            ))
        return account_id

    async def reset(self, account_id: str) -> None:
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            await session.execute(delete(PaperTrade).where(PaperTrade.account_id == account_id))
            acc.cash_inr = self.starting_inr
            acc.starting_inr = self.starting_inr
            acc.resets += 1
            acc.reset_at = utc_now()

    # ---- trading ---------------------------------------------------------------
    async def preview(self, account_id: str, req: ps.OpenTradeIn) -> ps.PreviewOut:
        now = utc_now()
        base = ps.PreviewOut(key=req.key, direction=req.direction, venue_code=req.venue, qty=req.qty, ok=False)
        async with self.sessionmaker() as session:
            acc = await session.get(PaperAccount, account_id)
            if acc is None:
                raise PaperNotFound(account_id)
            available = acc.cash_inr - await self._blocked_margin(session, account_id)
        base.available_inr = available
        # Limits first, so a bad quantity still tells the user what is allowed.
        try:
            pair = self._snapshot().pairs_by_key.get(req.key)
            if pair is None:
                raise pm.PaperError("this pair is not in the latest scan")
            lim = pm.limits(pair, req.direction)
        except pm.PaperError as exc:
            base.error = str(exc)
            return base
        base.qty_step, base.min_qty, base.max_qty = lim.qty_step, lim.min_qty, lim.max_qty
        try:
            step_plan = self._plan(req.key, req.direction, req.venue, lim.min_qty, now)
            base.max_affordable_qty = pm.max_affordable_qty(step_plan, available)
        except pm.PaperError:
            pass
        try:
            plan = self._plan(req.key, req.direction, req.venue, req.qty, now)
        except pm.PaperError as exc:
            base.error = str(exc)
            return base
        error = None
        try:
            pm.check_affordable(plan, available)
        except pm.PaperError as exc:
            error = str(exc)
        return base.model_copy(update=dict(
            ok=error is None, error=error, legs=[_preview_leg(lp) for lp in plan.legs],
            expected_gross_unit=plan.evaluation.gross, expected_net_unit=plan.evaluation.net,
            expected_net_usd=plan.expected_net_usd, entry_cash_inr=plan.entry_cash_inr,
            margin_inr=plan.margin_inr, required_inr=plan.required_inr, expected_inr=plan.expected_inr,
            warnings=plan.warnings,
        ))

    async def open_trade(self, account_id: str, req: ps.OpenTradeIn) -> int:
        now = utc_now()
        plan = self._plan(req.key, req.direction, req.venue, req.qty, now)
        snap = self._snapshot()
        pair = snap.pairs_by_key[req.key]
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            available = acc.cash_inr - await self._blocked_margin(session, account_id)
            pm.check_affordable(plan, available)
            trade = PaperTrade(
                account_id=account_id, opened_at=now, status="open", venue_code=req.venue, pair_key=pair.key,
                direction=req.direction, asset=pair.underlying,
                expiry_date=datetime.fromisoformat(pair.expiry_date).date(), strike=pair.strike,
                option_type=pair.option_type, qty=plan.qty, expected_gross_unit=plan.evaluation.gross,
                expected_net_unit=plan.evaluation.net, expected_net_usd=plan.expected_net_usd,
                expected_inr=plan.expected_inr, gap_hours=pair.settle_gap_hours,
                gap_risk_1sigma=pair.gap_risk_1sigma,
            )
            session.add(trade)
            await session.flush()
            for lp in plan.legs:
                q = lp.quote
                session.add(PaperLeg(
                    trade_id=trade.id, source=q.source.value, venue_code=lp.venue_code, symbol=q.symbol,
                    side=lp.side, underlying=q.underlying, strike=q.strike, option_type=q.option_type,
                    expiry=q.expiry, is_daily=q.is_daily,
                    delivery_fee_rate=q.delivery_fee_rate if q.source is DataSource.BYBIT else None,
                    qty=plan.qty, status="open", fx_kind=lp.fx_kind, entry_price=lp.entry.price,
                    entry_fee_usd=lp.entry.fee_usd, entry_cash_usd=lp.entry.cash_usd, entry_fx=lp.entry.fx,
                    entry_cash_inr=lp.entry.cash_inr, entry_index=lp.entry.index, margin_inr=lp.margin_inr,
                ))
            acc.cash_inr += plan.entry_cash_inr
            trade_id = trade.id
        log.info("paper_trade_opened", trade_id=trade_id, key=req.key, direction=req.direction, qty=str(plan.qty))
        return trade_id

    async def close_trade(self, account_id: str, trade_id: int) -> None:
        now = utc_now()
        snap = self._snapshot()
        rates = self.rates(now)
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            trade = await session.get(PaperTrade, trade_id, with_for_update=True)
            if trade is None or trade.account_id != account_id:
                raise PaperNotFound(str(trade_id))
            if trade.status != "open":
                raise pm.PaperError("trade is already closed")
            legs = await _legs(session, [trade.id])
            fills: list[tuple[PaperLeg, pm.Fill]] = []
            for leg in legs.get(trade.id, []):
                if leg.status != "open":
                    continue
                blocker = _close_blocker(leg, snap, now, self.stale_s)
                if blocker:
                    raise pm.PaperError(blocker)
                q = snap.quotes_by_symbol[(leg.source, leg.symbol)]
                fx = rates.get(leg.venue_code)
                if fx is None:
                    raise pm.PaperError(f"no INR rate for {get_venue(leg.venue_code).display_name} right now")
                fills.append((leg, pm.exit_fill(q, leg.side, leg.qty, get_fee_profile(leg.venue_code), fx)))
            for leg, f in fills:
                _apply_exit(leg, f, now, "closed", None)
                acc.cash_inr += f.cash_inr
            _finalize(trade, legs.get(trade.id, []))
        log.info("paper_trade_closed", trade_id=trade_id)

    # ---- settlement ------------------------------------------------------------
    async def settle_due(self) -> int:
        """Settle every open leg whose expiry has passed (each leg at its own venue's settlement)."""
        async with self._lock:
            now = utc_now()
            async with self.sessionmaker() as session:
                due = list((await session.execute(
                    select(PaperLeg).where(PaperLeg.status == "open", PaperLeg.expiry <= now - DELTA_GRACE)
                )).scalars())
            values: dict[tuple, tuple[Decimal, Decimal, str] | None] = {}
            settled = 0
            for leg in due:
                grace = DELTA_GRACE if leg.source == DataSource.DELTA_INDIA.value else BYBIT_GRACE
                if leg.expiry > now - grace:
                    continue
                k = (leg.source, leg.symbol)
                if k not in values:
                    values[k] = await self._settlement_value(leg, now)
                v = values[k]
                fx = self.rates(now).get(leg.venue_code)
                if v is None or fx is None:
                    continue
                value, index, method = v
                settled += await self._settle_leg(leg.id, value, index, method, fx, now)
            if settled:
                log.info("paper_legs_settled", count=settled)
            return settled

    async def _settle_leg(
        self, leg_id: int, value: Decimal, index: Decimal, method: str, fx: FxRate, now: datetime
    ) -> int:
        async with self.sessionmaker() as session, session.begin():
            leg = await session.get(PaperLeg, leg_id)
            if leg is None or leg.status != "open":
                return 0
            trade = await session.get(PaperTrade, leg.trade_id)
            assert trade is not None
            acc = await self._lock_account(session, trade.account_id)
            leg = await session.get(PaperLeg, leg_id, with_for_update=True, populate_existing=True)
            if leg is None or leg.status != "open":
                return 0
            f = pm.settle_fill(
                leg.side, leg.qty, value, index, leg.is_daily, get_fee_profile(leg.venue_code),
                leg.delivery_fee_rate, fx,
            )
            _apply_exit(leg, f, now, "settled", method)
            acc.cash_inr += f.cash_inr
            legs = await _legs(session, [trade.id])
            _finalize(trade, legs.get(trade.id, []))
            return 1

    async def _settlement_value(self, leg: PaperLeg, now: datetime) -> tuple[Decimal, Decimal, str] | None:
        """(settlement value V per unit, underlying/index for the fee, method) or None if not known yet."""
        if leg.source == DataSource.DELTA_INDIA.value:
            try:
                v = await self.ingestion.adapter(DataSource.DELTA_INDIA.value).fetch_settlement_value(leg.symbol)
            except Exception as exc:  # noqa: BLE001 - retried next pass
                log.warning("delta_settlement_fetch_failed", symbol=leg.symbol, error=str(exc)[:200])
                v = None
            if v is not None:
                s = pm.underlying_from_value(leg.strike, leg.option_type, v)
                return v, s if s is not None else leg.strike, "official"
            if now - leg.expiry < DELTA_OFFICIAL_WAIT:
                return None
            last = await self._last_index(leg.source, leg.underlying, leg.expiry)
            if last is None:
                return None
            return pm.intrinsic(leg.strike, leg.option_type, last), last, "index_last"

        samples = await self._index_samples(leg.source, leg.underlying, leg.expiry - TWAP_WINDOW, leg.expiry)
        if len(samples) >= TWAP_MIN_SAMPLES:
            s = pm.twap(samples)
            assert s is not None
            return pm.intrinsic(leg.strike, leg.option_type, s), s, "index_twap"
        last = await self._last_index(leg.source, leg.underlying, leg.expiry)
        if last is None:
            return None
        return pm.intrinsic(leg.strike, leg.option_type, last), last, "index_last"

    async def _index_samples(self, source: str, underlying: str, start: datetime, end: datetime) -> list[Decimal]:
        sql = text(
            "SELECT ms.time, avg(ms.index_price) FROM market_snapshots ms "
            "JOIN instruments i ON i.id = ms.instrument_id "
            "WHERE i.data_source = :src AND i.underlying = :u AND ms.time BETWEEN :a AND :b "
            "AND ms.index_price IS NOT NULL GROUP BY ms.time ORDER BY ms.time"
        )
        async with self.sessionmaker() as session:
            rows = (await session.execute(sql, {"src": source, "u": underlying, "a": start, "b": end})).all()
        return [Decimal(r[1]) for r in rows if r[1] is not None]

    async def _last_index(self, source: str, underlying: str, before: datetime) -> Decimal | None:
        rows = await self._index_samples(source, underlying, before - LAST_INDEX_LOOKBACK, before)
        return rows[-1] if rows else None

    # ---- views -----------------------------------------------------------------
    async def account_view(self, account_id: str) -> ps.PaperAccountOut:
        now = utc_now()
        snap = self.ingestion.snapshot if self.ingestion is not None else None
        rates = self.rates(now)
        async with self.sessionmaker() as session:
            acc = await session.get(PaperAccount, account_id)
            if acc is None:
                raise PaperNotFound(account_id)
            open_trades = list((await session.execute(
                select(PaperTrade).where(PaperTrade.account_id == account_id, PaperTrade.status == "open")
                .order_by(PaperTrade.opened_at.desc())
            )).scalars())
            closed_trades = list((await session.execute(
                select(PaperTrade).where(PaperTrade.account_id == account_id, PaperTrade.status == "closed")
                .order_by(PaperTrade.closed_at.desc())
            )).scalars())
            legs = await _legs(session, [t.id for t in open_trades + closed_trades])

        margin = sum((lg.margin_inr for t in open_trades for lg in legs.get(t.id, []) if lg.status == "open"), ZERO)
        open_out = [self._trade_out(t, legs.get(t.id, []), snap, rates, now) for t in open_trades]
        closed_out = [self._trade_out(t, legs.get(t.id, []), snap, rates, now) for t in closed_trades]
        open_value = sum(
            (lg.now_cash_inr or ZERO for t in open_out for lg in t.legs if lg.status == "open"), ZERO
        )
        equity = acc.cash_inr + open_value
        unrealized = sum((t.pnl_inr or ZERO for t in open_out), ZERO)
        wins = sum(1 for t in closed_trades if (t.realized_inr or ZERO) > 0)
        losses = sum(1 for t in closed_trades if (t.realized_inr or ZERO) < 0)
        fees = sum(
            (lg.entry_fee_usd + (lg.exit_fee_usd or ZERO) for lst in legs.values() for lg in lst), ZERO
        )
        realized_inr = sum((t.realized_inr or ZERO for t in closed_trades), ZERO)
        capital_closed = sum((t.capital_inr for t in closed_out), ZERO)
        stats = ps.PaperStatsOut(
            trades=len(open_trades) + len(closed_trades), open=len(open_trades), closed=len(closed_trades),
            winners=wins, losers=losses, win_rate=wins / len(closed_trades) if closed_trades else None,
            realized_inr=realized_inr,
            realized_usd=sum((t.realized_usd or ZERO for t in closed_trades), ZERO),
            capital_closed_inr=capital_closed,
            return_on_capital_pct=pm.return_pct(realized_inr, capital_closed),
            expected_usd_closed=sum((t.expected_net_usd for t in closed_trades), ZERO),
            unrealized_inr=unrealized, fees_usd=fees,
        )
        pnl = equity - acc.starting_inr
        notes = [
            "Simulated fills at the best bid/ask of the latest scan; real orders can slip or be rejected.",
            f"Short-leg margin is an assumption: {self.margin_rate * 100:g}% of index notional.",
            "Bybit-backed venues are shown with Bybit's order book; their own apps may add markups.",
            "Bybit-backed settlement is estimated from stored Bybit index samples (30-minute average).",
        ]
        if "coinswitch" in rates and rates["coinswitch"].kind == "proxy":
            notes.append("CoinSwitch and Shark use CoinDCX's public USDT/INR rate as a proxy for their own rate.")
        return ps.PaperAccountOut(
            id=acc.id, created_at=acc.created_at, reset_at=acc.reset_at, resets=acc.resets,
            starting_inr=acc.starting_inr, cash_inr=acc.cash_inr, margin_inr=margin,
            available_inr=acc.cash_inr - margin, open_value_inr=open_value, equity_inr=equity, pnl_inr=pnl,
            pnl_pct=float(pnl / acc.starting_inr * 100) if acc.starting_inr else 0.0,
            margin_rate=self.margin_rate, fx=self.fx_status(now), stats=stats, open_trades=open_out,
            closed_trades=closed_out[:CLOSED_SHOWN], notes=notes, generated_at=now,
        )

    def _trade_out(self, t: PaperTrade, legs: list[PaperLeg], snap, rates: dict[str, FxRate], now: datetime):
        ctx = VenueContext(t.venue_code)
        leg_out = [_leg_out(lg, snap, rates) for lg in legs]
        long_leg = next((lg for lg in legs if lg.side == "long"), None)
        short_leg = next((lg for lg in legs if lg.side == "short"), None)
        name = lambda lg: get_venue(lg.venue_code).display_name if lg else "-"  # noqa: E731
        if t.status == "closed":
            pnl_usd, pnl_inr = t.realized_usd, t.realized_inr
        else:
            usd = inr = ZERO
            complete = True
            for lg, lo in zip(legs, leg_out, strict=True):
                usd += lg.entry_cash_usd
                inr += lg.entry_cash_inr
                if lg.status == "open":
                    if lo.now_cash_inr is None or lo.now_cash_usd is None:
                        complete = False
                        continue
                    usd += lo.now_cash_usd
                    inr += lo.now_cash_inr
                else:
                    usd += lg.exit_cash_usd or ZERO
                    inr += lg.exit_cash_inr or ZERO
            pnl_usd, pnl_inr = (usd, inr) if complete else (None, None)
        blocker = None
        if t.status == "open":
            blocker = next(
                (b for lg in legs if lg.status == "open" and (b := _close_blocker(lg, snap, now, self.stale_s))),
                None,
            )
            if blocker is None and any(lg.status == "open" and lg.venue_code not in rates for lg in legs):
                blocker = "INR rate unavailable"
        next_settle = min((lg.expiry for lg in legs if lg.status == "open"), default=None)
        capital = pm.required_capital_inr(
            [(lg.entry_cash_inr, lg.entry_fee_usd, lg.entry_fx, lg.margin_inr) for lg in legs]
        )
        return ps.PaperTradeOut(
            id=t.id, opened_at=t.opened_at, closed_at=t.closed_at, status=t.status,  # type: ignore[arg-type]
            close_reason=t.close_reason, venue_code=t.venue_code, venue_name=ctx.venue.display_name,
            pair_key=t.pair_key, direction=t.direction, asset=t.asset, expiry_date=t.expiry_date, strike=t.strike,
            option_type=t.option_type, qty=t.qty, buy_on=name(long_leg), sell_on=name(short_leg),
            expected_net_unit=t.expected_net_unit, expected_net_usd=t.expected_net_usd,
            expected_inr=t.expected_inr, gap_hours=t.gap_hours, gap_risk_1sigma=t.gap_risk_1sigma,
            pnl_usd=pnl_usd, pnl_inr=pnl_inr, capital_inr=capital,
            return_pct=pm.return_pct(pnl_inr, capital), expected_return_pct=pm.return_pct(t.expected_inr, capital),
            can_close=t.status == "open" and blocker is None,
            close_blocker=blocker, next_settlement=next_settle, legs=leg_out,
        )


# ------------------------------------------------------------------ module helpers
async def _legs(session: AsyncSession, trade_ids: list[int]) -> dict[int, list[PaperLeg]]:
    if not trade_ids:
        return {}
    rows = (await session.execute(
        select(PaperLeg).where(PaperLeg.trade_id.in_(trade_ids)).order_by(PaperLeg.trade_id, PaperLeg.id)
    )).scalars()
    out: dict[int, list[PaperLeg]] = {}
    for r in rows:
        out.setdefault(r.trade_id, []).append(r)
    return out


def _close_blocker(leg: PaperLeg, snap, now: datetime, stale_s: float) -> str | None:
    if leg.expiry <= now:
        return "a leg has expired and is awaiting settlement"
    q: OptionQuote | None = snap.quotes_by_symbol.get((leg.source, leg.symbol)) if snap else None
    if q is None:
        return f"{leg.symbol} is not in the latest scan"
    if (now - q.quote_time).total_seconds() > stale_s:
        return f"quote for {leg.symbol} is stale"
    price = q.bid if leg.side == "long" else q.ask
    if price is None:
        return f"no {'bid' if leg.side == 'long' else 'ask'} for {leg.symbol} right now"
    return None


def _apply_exit(leg: PaperLeg, f: pm.Fill, now: datetime, status: str, method: str | None) -> None:
    leg.status = status
    leg.exit_at = now
    leg.exit_price = f.price
    leg.exit_fee_usd = f.fee_usd
    leg.exit_cash_usd = f.cash_usd
    leg.exit_fx = f.fx
    leg.exit_cash_inr = f.cash_inr
    leg.exit_index = f.index
    leg.settle_method = method


def _finalize(trade: PaperTrade, legs: list[PaperLeg]) -> None:
    if not legs or any(lg.status == "open" for lg in legs):
        return
    kinds = {lg.status for lg in legs}
    trade.status = "closed"
    trade.close_reason = "settled" if kinds == {"settled"} else "manual" if kinds == {"closed"} else "mixed"
    trade.closed_at = max(lg.exit_at for lg in legs if lg.exit_at is not None)
    trade.realized_usd = sum((lg.entry_cash_usd + (lg.exit_cash_usd or ZERO) for lg in legs), ZERO)
    trade.realized_inr = sum((lg.entry_cash_inr + (lg.exit_cash_inr or ZERO) for lg in legs), ZERO)


def _fill_out(f: pm.Fill) -> ps.FillOut:
    return ps.FillOut(
        price=f.price, qty=f.qty, gross_usd=f.gross_usd, fee_usd=f.fee_usd, cash_usd=f.cash_usd, fx=f.fx,
        cash_inr=f.cash_inr, index=f.index,
    )


def _preview_leg(lp: pm.LegPlan) -> ps.PreviewLegOut:
    return ps.PreviewLegOut(
        venue_code=lp.venue_code, venue_name=lp.venue_name, data_source=lp.source.value, symbol=lp.symbol,
        side=lp.side, expiry=lp.quote.expiry, fx_kind=lp.fx_kind, entry=_fill_out(lp.entry),  # type: ignore[arg-type]
        margin_usd=lp.margin_usd, margin_inr=lp.margin_inr, settle_est=_fill_out(lp.settle_est),
    )


def _leg_out(lg: PaperLeg, snap, rates: dict[str, FxRate]) -> ps.PaperLegOut:
    out = ps.PaperLegOut(
        id=lg.id, venue_code=lg.venue_code, venue_name=get_venue(lg.venue_code).display_name,
        data_source=lg.source, symbol=lg.symbol, side=lg.side, qty=lg.qty, expiry=lg.expiry,  # type: ignore[arg-type]
        status=lg.status, fx_kind=lg.fx_kind, entry_price=lg.entry_price,  # type: ignore[arg-type]
        entry_fee_usd=lg.entry_fee_usd, entry_cash_usd=lg.entry_cash_usd, entry_fx=lg.entry_fx,
        entry_cash_inr=lg.entry_cash_inr, margin_inr=lg.margin_inr, exit_at=lg.exit_at, exit_price=lg.exit_price,
        exit_fee_usd=lg.exit_fee_usd, exit_cash_usd=lg.exit_cash_usd, exit_fx=lg.exit_fx,
        exit_cash_inr=lg.exit_cash_inr, settle_method=lg.settle_method,
    )
    if lg.status != "open":
        return out
    fx = rates.get(lg.venue_code)
    prof = get_fee_profile(lg.venue_code)
    q: OptionQuote | None = snap.quotes_by_symbol.get((lg.source, lg.symbol)) if snap else None
    if fx is None:
        out.now_basis = "none"
        return out
    if q is not None and (q.bid if lg.side == "long" else q.ask) is not None:
        f = pm.exit_fill(q, lg.side, lg.qty, prof, fx)
        out.now_basis = "executable"
    elif q is not None and (mf := pm.mark_fill(q, lg.side, lg.qty, prof, fx)) is not None:
        f = mf
        out.now_basis = "mark"
    else:
        idx = _latest_index(snap, lg.source, lg.underlying)
        if idx is None:
            out.now_basis = "none"
            return out
        f = pm.settle_fill(lg.side, lg.qty, pm.intrinsic(lg.strike, lg.option_type, idx), idx, lg.is_daily, prof,
                           lg.delivery_fee_rate, fx)
        out.now_basis = "intrinsic"
    out.now_price, out.now_cash_usd, out.now_cash_inr = f.price, f.cash_usd, f.cash_inr
    return out


def _latest_index(snap, source: str, underlying: str) -> Decimal | None:
    if snap is None:
        return None
    for q in snap.quotes:
        if q.source.value == source and q.underlying == underlying and q.index is not None:
            return q.index
    return None
