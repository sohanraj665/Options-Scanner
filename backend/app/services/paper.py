"""Paper trading service: accounts, simulated fills, mark-to-market and automatic settlement.

All maths lives in app.analytics.paper; this module does I/O (DB, public settlement
endpoints) and maps rows to API models. The wallet is in USDT (1 USD = 1 USDT). Prices always
come from the server's latest scan, never from the client.

Settlement of an open leg, after its own expiry:
    Delta India - official `settlement_price` from /v2/products/{symbol} (method "official");
                  if not published within 3 h, intrinsic at Delta's last index before expiry.
    Bybit-backed - Bybit settles on a 30-minute index TWAP; we average the Bybit index samples
                  stored in market_snapshots over [expiry - 30 min, expiry] ("index_twap"),
                  falling back to the last stored index before expiry ("index_last").
"""

import asyncio
import uuid
from collections.abc import Collection
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analytics import costs as ca
from app.analytics import paper as pm
from app.analytics.cross import Direction
from app.analytics.fees import get_fee_profile
from app.analytics.margin import annualized_pct, days_between, margin_basis
from app.analytics.options import OptionQuote
from app.core.logging import get_logger
from app.core.timeutil import utc_now
from app.models.paper import PaperAccount, PaperLeg, PaperOrder, PaperTrade
from app.schemas import paper as ps
from app.services.book_views import contract_quotes, venue_for_source
from app.services.orderbook import BookUnavailable, OrderBookService
from app.services.views import VenueContext, cost_summary_out
from app.venues.registry import DataSource, VenueProfile, get_venue

log = get_logger(__name__)
ZERO = Decimal(0)

DELTA_GRACE = timedelta(minutes=2)
BYBIT_GRACE = timedelta(minutes=5)
TWAP_WINDOW = timedelta(minutes=30)
TWAP_MIN_SAMPLES = 5
DELTA_OFFICIAL_WAIT = timedelta(hours=3)
LAST_INDEX_LOOKBACK = timedelta(hours=6)
CLOSED_SHOWN = 200
ORDERS_SHOWN = 100

FORMULAS = {
    "entry": "entry cash (USDT) = -ask x qty (long leg) or +bid x qty (short leg), minus the trading fee",
    "exit": "close now: long sells at bid, short buys back at ask; cash = +/- price x qty - trading fee",
    "settlement": "at expiry: payoff = intrinsic value V x qty (long receives, short pays) - settlement fee",
    "trading_fee": "trading fee = qty x min(taker rate x index, premium cap x price) x (1 + GST)",
    "wallet": "the wallet is in USDT; Delta India's USD cash flows are booked 1:1 (ASSUMPTION: 1 USD = 1 USDT)",
    "margin": "short-leg margin per unit = max(max(MaxIM x index - OTM amount, MinIM x index) + max(price, mark), "
    "MM x index + mark + 0.2% x index) - the standard published options margin formula "
    "(BTC 10%/5%, ETH 10%/5%, XAUT 15%/10%); "
    "Delta India publishes none, so the same rule is used there (ASSUMPTION); CoinSwitch ETH uses "
    "max(that, 12.5% x index), observed in the CoinSwitch app (1 ETH short ~ 190-195 USDT), not published; "
    "released when the leg closes",
    "required": "to open: available = cash - blocked margin - reserved for pending limit orders must cover "
    "premium paid + all entry fees + new margin",
    "equity": "equity = cash + value of open legs if closed now (executable price, after fees)",
    "pnl": "trade P&L (USDT) = sum of every leg cash flow (entry + exit or settlement)",
    "expected": "expected USDT = entry cash + estimated settlement at today's forward",
    "return_pct": "return % = trade P&L / capital x 100; capital = premium + fees paid at entry "
    "+ short-leg margin (the USDT the trade tied up)",
    "annualized": "annualised % = expected return % x 365 / days from opening to the last leg's settlement "
    "(simple, not compounded)",
    "single_fill": "single-leg order: market order against that venue's live order book; price = volume-weighted "
    "average of the levels it consumes (buy takes asks from the lowest, sell takes bids from the highest); "
    "closing walks the opposite side",
    "costs": "per trade, both exchanges: opening fees + closing fees (early-close trading fee or settlement fee) "
    "+ slippage at opening and closing = total costs; net P&L = sum of the legs' cash flows; gross = net + total "
    "costs; net ROI = net / capital x 100. Open trades show 'if closed now' and 'if held to expiry'",
    "leverage": "selling: position value = index x qty; minimum margin = exchange formula, so max leverage = "
    "position value / minimum margin; at leverage L margin = max(position value / L, minimum margin); "
    "wipe-out price (at expiry) = strike -/+ (premium + margin per unit) for a put / call",
    "limit_order": "limit order: fills now only if the book covers the whole quantity at or better than the limit "
    "(book prices, taker fee); otherwise it waits with reserve = premium + taker fee + short margin at the limit set "
    "aside, and fills at exactly the limit with the maker fee once the live book reaches it; expires with the contract",
}


class PaperNotFound(LookupError):
    pass


class PaperService:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        ingestion,  # IngestionService (snapshot, adapter(), stale_s)
        starting_usdt: Decimal,
        stale_s: float,
        settle_check_s: float = 60.0,
        books: OrderBookService | None = None,  # live order books for single-leg orders
        match_s: float = 5.0,  # how often pending limit orders are checked against the market
    ):
        self.match_s = match_s
        self.sessionmaker = sessionmaker
        self.ingestion = ingestion
        self.books = books
        self.starting_usdt = starting_usdt
        self.stale_s = stale_s
        self.settle_check_s = settle_check_s
        self._tasks: list[asyncio.Task] = []
        self._lock = asyncio.Lock()  # serialises settlement passes

    # ---- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        if not self._tasks:
            self._tasks = [
                asyncio.create_task(self._loop(self.settle_due, self.settle_check_s), name="paper_settle"),
                asyncio.create_task(self._loop(self.match_pending, self.match_s), name="paper_match"),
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

    async def _loop(self, fn, every_s: float) -> None:
        while True:
            try:
                await fn()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                log.exception("paper_task_failed", task=fn.__name__, error=str(exc)[:300])
            await asyncio.sleep(every_s)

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
            pair, direction, qty, ctx.profile_for, venue_for, now, self.stale_s,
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
            select(func.coalesce(func.sum(PaperLeg.margin_usdt), 0))
            .join(PaperTrade, PaperTrade.id == PaperLeg.trade_id)
            .where(PaperTrade.account_id == account_id, PaperLeg.status == "open")
        )
        return Decimal(total or 0)

    @staticmethod
    async def _reserved(session: AsyncSession, account_id: str) -> Decimal:
        total = await session.scalar(
            select(func.coalesce(func.sum(PaperOrder.reserved_usdt), 0))
            .where(PaperOrder.account_id == account_id, PaperOrder.status == "pending")
        )
        return Decimal(total or 0)

    async def _committed(self, session: AsyncSession, account_id: str) -> Decimal:
        """Not available to spend: margin of open short legs + reserves of pending limit orders."""
        return await self._blocked_margin(session, account_id) + await self._reserved(session, account_id)

    # ---- accounts --------------------------------------------------------------
    async def create_account(self) -> str:
        account_id = str(uuid.uuid4())
        async with self.sessionmaker() as session, session.begin():
            session.add(PaperAccount(
                id=account_id, starting_usdt=self.starting_usdt, cash_usdt=self.starting_usdt, resets=0,
            ))
        return account_id

    async def reset(self, account_id: str) -> None:
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            await session.execute(delete(PaperOrder).where(PaperOrder.account_id == account_id))
            await session.execute(delete(PaperTrade).where(PaperTrade.account_id == account_id))
            acc.cash_usdt = self.starting_usdt
            acc.starting_usdt = self.starting_usdt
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
            available = acc.cash_usdt - await self._committed(session, account_id)
        base.available_usdt = available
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
            expected_net_usd=plan.expected_net_usd, entry_cash_usdt=plan.entry_cash_usdt,
            margin_usdt=plan.margin_usdt, required_usdt=plan.required_usdt, expected_usdt=plan.expected_usdt,
            expected_return_pct=plan.expected_return_pct, expected_annualized_pct=plan.expected_annualized_pct,
            settles_at=plan.settles_at, days_to_settle=float(plan.days_to_settle),
            warnings=plan.warnings,
        ))

    async def open_trade(self, account_id: str, req: ps.OpenTradeIn) -> int:
        now = utc_now()
        plan = self._plan(req.key, req.direction, req.venue, req.qty, now)
        snap = self._snapshot()
        pair = snap.pairs_by_key[req.key]
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            available = acc.cash_usdt - await self._committed(session, account_id)
            pm.check_affordable(plan, available)
            trade = PaperTrade(
                account_id=account_id, opened_at=now, status="open", kind="pair", venue_code=req.venue,
                pair_key=pair.key,
                direction=req.direction, asset=pair.underlying,
                expiry_date=datetime.fromisoformat(pair.expiry_date).date(), strike=pair.strike,
                option_type=pair.option_type, qty=plan.qty, expected_gross_unit=plan.evaluation.gross,
                expected_net_unit=plan.evaluation.net, expected_net_usd=plan.expected_net_usd,
                expected_usdt=plan.expected_usdt, gap_hours=pair.settle_gap_hours,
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
                    qty=plan.qty, status="open", entry_price=lp.entry.price,
                    entry_fee_usd=lp.entry.fee_usd, entry_cash_usd=lp.entry.cash_usd,
                    entry_index=lp.entry.index, margin_usdt=lp.margin_usd,
                ))
            acc.cash_usdt += plan.entry_cash_usdt
            trade_id = trade.id
        log.info("paper_trade_opened", trade_id=trade_id, key=req.key, direction=req.direction, qty=str(plan.qty))
        return trade_id

    async def close_trade(self, account_id: str, trade_id: int) -> None:
        now = utc_now()
        snap = self._snapshot()
        books = await self._exit_books(account_id, trade_id)
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            trade = await session.get(PaperTrade, trade_id, with_for_update=True)
            if trade is None or trade.account_id != account_id:
                raise PaperNotFound(str(trade_id))
            if trade.status != "open":
                raise pm.PaperError("trade is already closed")
            legs = await _legs(session, [trade.id])
            fills: list[tuple[PaperLeg, pm.Fill, Decimal]] = []
            for leg in legs.get(trade.id, []):
                if leg.status != "open":
                    continue
                blocker = _close_blocker(leg, snap, now, self.stale_s)
                if blocker:
                    raise pm.PaperError(blocker)
                q = snap.quotes_by_symbol[(leg.source, leg.symbol)]
                prof = get_fee_profile(leg.venue_code)
                if trade.kind == "single":
                    book = books.get((leg.source, leg.symbol))
                    if book is None:
                        raise pm.PaperError(f"order book for {leg.symbol} is unavailable right now")
                    f, slip = pm.book_exit(q, leg.side, leg.qty, prof, book)
                    fills.append((leg, f, slip))
                else:
                    fills.append((leg, pm.exit_fill(q, leg.side, leg.qty, prof), ZERO))
            for leg, f, slip in fills:
                _apply_exit(leg, f, now, "closed", None)
                leg.exit_slippage_usd = slip
                acc.cash_usdt += f.cash_usd
            _finalize(trade, legs.get(trade.id, []))
        log.info("paper_trade_closed", trade_id=trade_id)

    async def _exit_books(self, account_id: str, trade_id: int) -> dict:
        """Live books for the open legs of a single-leg trade (fetched before the DB transaction)."""
        async with self.sessionmaker() as session:
            trade = await session.get(PaperTrade, trade_id)
            if trade is None or trade.account_id != account_id:
                raise PaperNotFound(str(trade_id))
            if trade.kind != "single":
                return {}
            legs = (await _legs(session, [trade.id])).get(trade.id, [])
        out = {}
        for leg in legs:
            if leg.status == "open":
                out[(leg.source, leg.symbol)] = await self._book(leg.source, leg.symbol)
        return out

    async def _book(self, source: str, symbol: str):
        if self.books is None:
            raise pm.PaperError("live order books are not available")
        try:
            return await self.books.book(source, symbol)
        except BookUnavailable as exc:
            raise pm.PaperError(str(exc)) from exc

    # ---- single-leg orders -----------------------------------------------------
    def _contract(self, key: str, venue_code: str, now: datetime) -> tuple[OptionQuote, VenueProfile]:
        source = DataSource.DELTA_INDIA if venue_code == "delta_india" else DataSource.BYBIT
        venue = venue_for_source(source, venue_code)
        asset = key.split("|", 1)[0]
        if asset not in venue.option_underlyings:
            raise pm.PaperError(f"{venue.display_name} does not list {asset} options")
        q = contract_quotes(self._snapshot(), key).get(source)
        if q is None:
            raise pm.PaperError(f"{venue.display_name} does not list this contract")
        if q.expiry <= now:
            raise pm.PaperError("this contract has expired")
        return q, venue

    async def _single_plan(self, req: ps.SingleOrderIn, now: datetime, resting: bool = False) -> pm.SinglePlan:
        q, venue = self._contract(req.key, req.venue, now)
        book = await self._book(q.source.value, q.symbol)
        return pm.plan_single(q, req.side, req.qty, get_fee_profile(venue.code), venue.code,
                              venue.display_name, book, now, limit=req.limit_price, resting=resting,
                              leverage=req.leverage)

    async def preview_single(self, account_id: str, req: ps.SingleOrderIn) -> ps.SinglePreviewOut:
        now = utc_now()
        base = ps.SinglePreviewOut(key=req.key, venue_code=req.venue, side=req.side, qty=req.qty, ok=False,
                                   order_type=req.order_type, limit_price=req.limit_price)
        async with self.sessionmaker() as session:
            acc = await session.get(PaperAccount, account_id)
            if acc is None:
                raise PaperNotFound(account_id)
            available = acc.cash_usdt - await self._committed(session, account_id)
        base.available_usdt = available
        q: OptionQuote | None = None
        try:
            q, venue = self._contract(req.key, req.venue, now)
            base.qty_step, base.min_qty, base.symbol = q.lot_step, q.min_qty, q.symbol
            base.venue_name, base.data_source = venue.display_name, q.source.value
            base.source_confidence = venue.source_confidence.value
            base.margin_basis = margin_basis(venue.code, q.underlying)
            base.settles_at, base.days_to_settle = q.expiry, float(days_between(now, q.expiry))
            plan = await self._single_plan(req, now)
        except pm.NotMarketable as exc:
            # A limit order the book cannot fill now: it would wait, with its capital set aside.
            assert q is not None and req.limit_price is not None
            pm.check_qty(req.qty, q.lot_step, q.min_qty)
            reserve = pm.limit_reserve(q, req.side, req.qty, req.limit_price, get_fee_profile(req.venue),
                                       req.leverage)
            error = None if reserve <= available else (
                f"needs {reserve:,.2f} USDT set aside but only {available:,.2f} USDT is available")
            risk = (pm.short_risk(q, req.limit_price, req.qty, req.venue, req.leverage)
                    if req.side == "sell" else None)
            return base.model_copy(update=dict(
                ok=error is None, error=error, fills_now=False, reserved_usdt=reserve, required_usdt=reserve,
                margin_usdt=risk.margin if risk else None,
                warnings=[str(exc)[0].upper() + str(exc)[1:] + "."], **_risk_fields(q, risk),
            ))
        except pm.PaperError as exc:
            base.error = str(exc)
            return base
        w = plan.walk
        error = None
        if plan.required_usdt > available:
            error = (f"needs {plan.required_usdt:,.2f} USDT (premium + fees + margin) but only "
                     f"{available:,.2f} USDT is available")
        return base.model_copy(update=dict(
            ok=error is None, error=error, fills_now=True, book_max_qty=plan.book_max_qty,
            max_affordable_qty=pm.single_max_affordable(plan, available),
            book_time=self.books.cached_at(q.source.value, q.symbol) if self.books else None,
            best_price=w.best, avg_price=w.vwap, worst_price=w.worst, levels_used=w.levels_used,
            slippage_unit=w.slippage, slippage_usd=(w.slippage or ZERO) * plan.qty,
            entry=_fill_out(plan.entry), margin_usdt=plan.margin_usd, required_usdt=plan.required_usdt,
            expected_usdt=plan.expected_usdt, expected_return_pct=plan.expected_return_pct,
            expected_annualized_pct=plan.expected_annualized_pct, settles_at=plan.settles_at,
            days_to_settle=float(plan.days_to_settle), warnings=plan.warnings, **_risk_fields(q, plan.risk),
        ))

    async def open_single(self, account_id: str, req: ps.SingleOrderIn) -> ps.OrderPlacedOut:
        """Market order: fill now. Limit order: fill now if the book allows, else leave it pending."""
        now = utc_now()
        try:
            plan = await self._single_plan(req, now)
        except pm.NotMarketable:
            return ps.OrderPlacedOut(status="pending", order_id=await self._place_pending(account_id, req, now))
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            available = acc.cash_usdt - await self._committed(session, account_id)
            trade_id = await self._book_single(session, acc, plan, req.key, req.side, available, now)
        log.info("paper_single_opened", trade_id=trade_id, key=req.key, venue=req.venue, side=req.side,
                 qty=str(plan.qty), order_type=req.order_type)
        return ps.OrderPlacedOut(status="filled", trade_id=trade_id)

    @staticmethod
    async def _book_single(
        session: AsyncSession, acc: PaperAccount, plan: pm.SinglePlan, key: str, side: str, available: Decimal,
        now: datetime,
    ) -> int:
        """Write one filled single-leg trade and move its cash (caller holds the account lock)."""
        if plan.required_usdt > available:
            raise pm.PaperError(
                f"needs {plan.required_usdt:,.2f} USDT (premium + fees + margin) but only "
                f"{available:,.2f} USDT is available"
            )
        q = plan.quote
        trade = PaperTrade(
            account_id=acc.id, opened_at=now, status="open", kind="single", venue_code=plan.venue_code,
            pair_key=key, direction=side, asset=q.underlying, expiry_date=q.expiry.date(),
            strike=q.strike, option_type=q.option_type, qty=plan.qty, expected_gross_unit=None,
            expected_net_unit=None, expected_net_usd=None, expected_usdt=plan.expected_usdt,
            gap_hours=0.0, gap_risk_1sigma=None,
        )
        session.add(trade)
        await session.flush()
        session.add(PaperLeg(
            trade_id=trade.id, source=q.source.value, venue_code=plan.venue_code, symbol=q.symbol,
            side=plan.side, underlying=q.underlying, strike=q.strike, option_type=q.option_type,
            expiry=q.expiry, is_daily=q.is_daily,
            delivery_fee_rate=q.delivery_fee_rate if q.source is DataSource.BYBIT else None,
            qty=plan.qty, status="open", entry_price=plan.entry.price, entry_fee_usd=plan.entry.fee_usd,
            entry_cash_usd=plan.entry.cash_usd, entry_index=plan.entry.index, margin_usdt=plan.margin_usd,
            entry_slippage_usd=plan.slippage_usd, leverage=plan.risk.leverage if plan.risk else None,
        ))
        acc.cash_usdt += plan.entry.cash_usd
        return trade.id

    async def _place_pending(self, account_id: str, req: ps.SingleOrderIn, now: datetime) -> int:
        assert req.limit_price is not None
        q, venue = self._contract(req.key, req.venue, now)
        pm.check_qty(req.qty, q.lot_step, q.min_qty)
        reserve = pm.limit_reserve(q, req.side, req.qty, req.limit_price, get_fee_profile(venue.code),
                                   req.leverage)
        async with self.sessionmaker() as session, session.begin():
            acc = await self._lock_account(session, account_id)
            available = acc.cash_usdt - await self._committed(session, account_id)
            if reserve > available:
                raise pm.PaperError(
                    f"needs {reserve:,.2f} USDT set aside but only {available:,.2f} USDT is available"
                )
            order = PaperOrder(
                account_id=account_id, created_at=now, status="pending", contract_key=req.key,
                venue_code=venue.code, source=q.source.value, symbol=q.symbol, side=req.side, qty=req.qty,
                limit_price=req.limit_price, expiry=q.expiry, reserved_usdt=reserve, leverage=req.leverage,
            )
            session.add(order)
            await session.flush()
            order_id = order.id
        log.info("paper_limit_pending", order_id=order_id, key=req.key, venue=venue.code, side=req.side,
                 qty=str(req.qty), limit=str(req.limit_price))
        return order_id

    async def cancel_order(self, account_id: str, order_id: int) -> None:
        async with self.sessionmaker() as session, session.begin():
            await self._lock_account(session, account_id)
            order = await session.get(PaperOrder, order_id, with_for_update=True)
            if order is None or order.account_id != account_id:
                raise PaperNotFound(str(order_id))
            if order.status != "pending":
                raise pm.PaperError(f"order is already {order.status}")
            order.status, order.closed_at, order.note = "cancelled", utc_now(), "cancelled by you"

    async def match_pending(self, account_ids: Collection[str] | None = None) -> int:
        """Fill pending limit orders the market has reached; expire those whose contract expired.

        ``account_ids`` limits the pass to those accounts (tests use it so they never touch real accounts).
        """
        now = utc_now()
        snap = self.ingestion.snapshot if self.ingestion is not None else None
        stmt = select(PaperOrder).where(PaperOrder.status == "pending").order_by(PaperOrder.created_at)
        if account_ids is not None:
            stmt = stmt.where(PaperOrder.account_id.in_(list(account_ids)))
        async with self.sessionmaker() as session:
            pending = list((await session.execute(stmt)).scalars())
        filled = 0
        for o in pending:
            if o.expiry <= now:
                await self._close_order(o.id, "expired", "contract expired before the price was reached", now)
                continue
            q = snap.quotes_by_symbol.get((o.source, o.symbol)) if snap else None
            if q is None:
                continue
            # cheap pre-check on the scan's top of book before fetching the live book
            touch = q.ask if o.side == "buy" else q.bid
            if touch is None or (touch > o.limit_price if o.side == "buy" else touch < o.limit_price):
                continue
            req = ps.SingleOrderIn(key=o.contract_key, venue=o.venue_code, side=o.side, qty=o.qty,  # type: ignore[arg-type]
                                   order_type="limit", limit_price=o.limit_price, leverage=o.leverage)
            try:
                plan = await self._single_plan(req, now, resting=True)
            except pm.PaperError:
                continue  # not enough size at the price yet, or the book is unavailable: try again later
            try:
                async with self.sessionmaker() as session, session.begin():
                    acc = await self._lock_account(session, o.account_id)
                    order = await session.get(PaperOrder, o.id, with_for_update=True)
                    if order is None or order.status != "pending":
                        continue
                    # its own reserve is released by the fill, so it counts as available here
                    available = acc.cash_usdt - await self._committed(session, o.account_id) + order.reserved_usdt
                    trade_id = await self._book_single(session, acc, plan, o.contract_key, o.side, available, now)
                    order.status, order.closed_at, order.trade_id = "filled", now, trade_id
                    order.note = f"filled at {o.limit_price.normalize():f} (maker fee)"
                filled += 1
                log.info("paper_limit_filled", order_id=o.id, trade_id=trade_id)
            except pm.PaperError as exc:
                log.info("paper_limit_skipped", order_id=o.id, reason=str(exc)[:200])
        return filled

    async def _close_order(self, order_id: int, status: str, note: str, now: datetime) -> None:
        async with self.sessionmaker() as session, session.begin():
            order = await session.get(PaperOrder, order_id, with_for_update=True)
            if order is not None and order.status == "pending":
                order.status, order.closed_at, order.note = status, now, note

    # ---- settlement ------------------------------------------------------------
    async def settle_due(self, account_ids: Collection[str] | None = None) -> int:
        """Settle every open leg whose expiry has passed (each leg at its own venue's settlement).

        ``account_ids`` limits the pass to those accounts (tests use it so they never touch real accounts).
        """
        async with self._lock:
            now = utc_now()
            stmt = select(PaperLeg).where(PaperLeg.status == "open", PaperLeg.expiry <= now - DELTA_GRACE)
            if account_ids is not None:
                stmt = stmt.join(PaperTrade, PaperTrade.id == PaperLeg.trade_id).where(
                    PaperTrade.account_id.in_(list(account_ids)))
            async with self.sessionmaker() as session:
                due = list((await session.execute(stmt)).scalars())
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
                if v is None:
                    continue
                value, index, method = v
                settled += await self._settle_leg(leg.id, value, index, method, now)
            if settled:
                log.info("paper_legs_settled", count=settled)
            return settled

    async def _settle_leg(
        self, leg_id: int, value: Decimal, index: Decimal, method: str, now: datetime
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
                leg.delivery_fee_rate,
            )
            _apply_exit(leg, f, now, "settled", method)
            acc.cash_usdt += f.cash_usd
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
            orders = list((await session.execute(
                select(PaperOrder).where(PaperOrder.account_id == account_id)
                .order_by(PaperOrder.created_at.desc()).limit(ORDERS_SHOWN)
            )).scalars())

        margin = sum((lg.margin_usdt for t in open_trades for lg in legs.get(t.id, []) if lg.status == "open"), ZERO)
        open_out = [self._trade_out(t, legs.get(t.id, []), snap, now) for t in open_trades]
        closed_out = [self._trade_out(t, legs.get(t.id, []), snap, now) for t in closed_trades]
        open_value = sum(
            (lg.now_cash_usd or ZERO for t in open_out for lg in t.legs if lg.status == "open"), ZERO
        )
        equity = acc.cash_usdt + open_value
        unrealized = sum((t.pnl_usdt or ZERO for t in open_out), ZERO)
        wins = sum(1 for t in closed_trades if (t.realized_usdt or ZERO) > 0)
        losses = sum(1 for t in closed_trades if (t.realized_usdt or ZERO) < 0)
        fees = sum(
            (lg.entry_fee_usd + (lg.exit_fee_usd or ZERO) for lst in legs.values() for lg in lst), ZERO
        )
        realized = sum((t.realized_usdt or ZERO for t in closed_trades), ZERO)
        capital_closed = sum((t.capital_usdt for t in closed_out), ZERO)
        stats = ps.PaperStatsOut(
            trades=len(open_trades) + len(closed_trades), open=len(open_trades), closed=len(closed_trades),
            winners=wins, losers=losses, win_rate=wins / len(closed_trades) if closed_trades else None,
            realized_usdt=realized,
            capital_closed_usdt=capital_closed,
            return_on_capital_pct=pm.return_pct(realized, capital_closed),
            expected_usd_closed=sum((t.expected_net_usd or ZERO for t in closed_trades if t.kind == "pair"), ZERO),
            realized_pairs_usdt=sum((t.realized_usdt or ZERO for t in closed_trades if t.kind == "pair"), ZERO),
            unrealized_usdt=unrealized, fees_usd=fees,
            costs_closed=_closed_costs(closed_out, realized, capital_closed),
        )
        pending = [o for o in orders if o.status == "pending"]
        reserved = sum((o.reserved_usdt for o in pending), ZERO)
        venues = _venue_summaries(open_out + closed_out, pending)
        pnl = equity - acc.starting_usdt
        notes = [
            "Simulated fills at the best bid/ask of the latest scan; real orders can slip or be rejected.",
            "Short-leg margin uses the standard published options margin formula; Delta India publishes "
            "none, so the same rule is assumed there. CoinSwitch ETH uses at least 12.5% of the index, as "
            "observed in the CoinSwitch app (1 ETH short ~ 190-195 USDT). Real apps may ask for more or less.",
            "CoinSwitch, Shark and CoinDCX prices come from their shared options order book; their own apps "
            "may add markups.",
            "CoinSwitch / Shark / CoinDCX settlement is estimated from stored index samples (30-minute average).",
            "The wallet is in USDT; Delta India's USD amounts are counted 1:1 (no USD/USDT conversion cost).",
        ]
        return ps.PaperAccountOut(
            id=acc.id, created_at=acc.created_at, reset_at=acc.reset_at, resets=acc.resets,
            starting_usdt=acc.starting_usdt, cash_usdt=acc.cash_usdt, margin_usdt=margin,
            available_usdt=acc.cash_usdt - margin - reserved, open_value_usdt=open_value, equity_usdt=equity,
            pnl_usdt=pnl, pnl_pct=float(pnl / acc.starting_usdt * 100) if acc.starting_usdt else 0.0,
            reserved_usdt=reserved, venues=venues,
            pending_orders=[_order_out(o, snap) for o in pending],
            recent_orders=[_order_out(o, None) for o in orders if o.status != "pending"],
            stats=stats, open_trades=open_out,
            closed_trades=closed_out[:CLOSED_SHOWN], notes=notes, generated_at=now,
        )

    def _trade_out(self, t: PaperTrade, legs: list[PaperLeg], snap, now: datetime):
        leg_out = [_leg_out(lg, snap) for lg in legs]
        long_leg = next((lg for lg in legs if lg.side == "long"), None)
        short_leg = next((lg for lg in legs if lg.side == "short"), None)
        name = lambda lg: get_venue(lg.venue_code).display_name if lg else "-"  # noqa: E731
        pnl: Decimal | None
        if t.status == "closed":
            pnl = t.realized_usdt
        else:
            total = ZERO
            complete = True
            for lg, lo in zip(legs, leg_out, strict=True):
                total += lg.entry_cash_usd
                if lg.status == "open":
                    if lo.now_cash_usd is None:
                        complete = False
                        continue
                    total += lo.now_cash_usd
                else:
                    total += lg.exit_cash_usd or ZERO
            pnl = total if complete else None
        blocker = None
        if t.status == "open":
            blocker = next(
                (b for lg in legs if lg.status == "open" and (b := _close_blocker(lg, snap, now, self.stale_s))),
                None,
            )
        next_settle = min((lg.expiry for lg in legs if lg.status == "open"), default=None)
        final_settle = max((lg.expiry for lg in legs), default=t.opened_at)
        capital = pm.required_capital([(lg.entry_cash_usd, lg.entry_fee_usd, lg.margin_usdt) for lg in legs])
        exp_ret = pm.return_pct(t.expected_usdt, capital)
        days_left = (
            float(max(days_between(now, final_settle), ZERO)) if t.status == "open" else None
        )
        costs = now_costs = held_costs = None
        if t.status == "closed":
            costs = _trade_costs(legs, leg_out, capital, "actual")
        else:
            now_costs = _trade_costs(legs, leg_out, capital, "now")
            held_costs = _trade_costs(legs, leg_out, capital, "held")
        return ps.PaperTradeOut(
            costs=costs, costs_if_closed_now=now_costs, costs_if_held=held_costs,
            id=t.id, opened_at=t.opened_at, closed_at=t.closed_at, status=t.status,  # type: ignore[arg-type]
            kind=t.kind,  # type: ignore[arg-type]
            close_reason=t.close_reason, venue_code=t.venue_code, venue_name=get_venue(t.venue_code).display_name,
            pair_key=t.pair_key, direction=t.direction, asset=t.asset, expiry_date=t.expiry_date, strike=t.strike,
            option_type=t.option_type, qty=t.qty, buy_on=name(long_leg), sell_on=name(short_leg),
            expected_net_unit=t.expected_net_unit, expected_net_usd=t.expected_net_usd,
            expected_usdt=t.expected_usdt, gap_hours=t.gap_hours, gap_risk_1sigma=t.gap_risk_1sigma,
            pnl_usdt=pnl, capital_usdt=capital,
            return_pct=pm.return_pct(pnl, capital), expected_return_pct=exp_ret,
            final_settlement=final_settle, days_left=days_left,
            held_days=float(days_between(t.opened_at, t.closed_at or now)),
            expected_annualized_pct=annualized_pct(exp_ret, days_between(t.opened_at, final_settle)),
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
    leg.exit_index = f.index
    leg.settle_method = method


def _finalize(trade: PaperTrade, legs: list[PaperLeg]) -> None:
    if not legs or any(lg.status == "open" for lg in legs):
        return
    kinds = {lg.status for lg in legs}
    trade.status = "closed"
    trade.close_reason = "settled" if kinds == {"settled"} else "manual" if kinds == {"closed"} else "mixed"
    trade.closed_at = max(lg.exit_at for lg in legs if lg.exit_at is not None)
    trade.realized_usdt = sum((lg.entry_cash_usd + (lg.exit_cash_usd or ZERO) for lg in legs), ZERO)


def _order_out(o: PaperOrder, snap) -> ps.PaperOrderOut:
    v = get_venue(o.venue_code)
    q: OptionQuote | None = snap.quotes_by_symbol.get((o.source, o.symbol)) if snap else None
    return ps.PaperOrderOut(
        id=o.id, created_at=o.created_at, status=o.status, contract_key=o.contract_key, venue_code=o.venue_code,
        venue_name=v.display_name, data_source=o.source, symbol=o.symbol, side=o.side, qty=o.qty,
        limit_price=o.limit_price, expiry=o.expiry, reserved_usdt=o.reserved_usdt, leverage=o.leverage,
        closed_at=o.closed_at,
        trade_id=o.trade_id, note=o.note, best_bid=q.bid if q else None, best_ask=q.ask if q else None,
    )


def _venue_summaries(trades: list[ps.PaperTradeOut], pending: list[PaperOrder]) -> list[ps.VenueSummaryOut]:
    """Per exchange: open legs, quantities, margin, unrealised/realised P&L, fees and pending orders."""
    acc: dict[str, dict] = {}

    def slot(code: str, source: str) -> dict:
        return acc.setdefault(code, dict(
            venue_code=code, venue_name=get_venue(code).display_name, data_source=source, open_positions=0,
            long_qty=ZERO, short_qty=ZERO, margin_usdt=ZERO, unrealized_usdt=ZERO, realized_usdt=ZERO,
            fees_usdt=ZERO, pending_orders=0, reserved_usdt=ZERO,
        ))

    for t in trades:
        for lg in t.legs:
            v = slot(lg.venue_code, lg.data_source)
            v["fees_usdt"] += lg.entry_fee_usd + (lg.exit_fee_usd or ZERO)
            if lg.status == "open":
                v["open_positions"] += 1
                v["long_qty" if lg.side == "long" else "short_qty"] += lg.qty
                v["margin_usdt"] += lg.margin_usdt
                if lg.now_cash_usd is not None:
                    v["unrealized_usdt"] += lg.entry_cash_usd + lg.now_cash_usd
            else:
                v["realized_usdt"] += lg.entry_cash_usd + (lg.exit_cash_usd or ZERO)
    for o in pending:
        v = slot(o.venue_code, o.source)
        v["pending_orders"] += 1
        v["reserved_usdt"] += o.reserved_usdt
    order = {"delta_india": 0, "coinswitch": 1, "shark_exchange": 2, "coindcx": 3}
    return [ps.VenueSummaryOut(**v) for _, v in sorted(acc.items(), key=lambda kv: order.get(kv[0], 9))]


def _fill_out(f: pm.Fill) -> ps.FillOut:
    return ps.FillOut(
        price=f.price, qty=f.qty, gross_usd=f.gross_usd, fee_usd=f.fee_usd, cash_usd=f.cash_usd, index=f.index,
    )


def _preview_leg(lp: pm.LegPlan) -> ps.PreviewLegOut:
    return ps.PreviewLegOut(
        venue_code=lp.venue_code, venue_name=lp.venue_name, data_source=lp.source.value, symbol=lp.symbol,
        side=lp.side, expiry=lp.quote.expiry, entry=_fill_out(lp.entry),  # type: ignore[arg-type]
        margin_usd=lp.margin_usd, settle_est=_fill_out(lp.settle_est),
    )


def _leg_out(lg: PaperLeg, snap) -> ps.PaperLegOut:
    out = ps.PaperLegOut(
        id=lg.id, venue_code=lg.venue_code, venue_name=get_venue(lg.venue_code).display_name,
        data_source=lg.source, symbol=lg.symbol, side=lg.side, qty=lg.qty, expiry=lg.expiry,  # type: ignore[arg-type]
        status=lg.status, entry_price=lg.entry_price,  # type: ignore[arg-type]
        entry_fee_usd=lg.entry_fee_usd, entry_cash_usd=lg.entry_cash_usd, margin_usdt=lg.margin_usdt,
        exit_at=lg.exit_at, exit_price=lg.exit_price, exit_fee_usd=lg.exit_fee_usd, exit_cash_usd=lg.exit_cash_usd,
        settle_method=lg.settle_method, entry_slippage_usd=lg.entry_slippage_usd, leverage=lg.leverage,
        exit_slippage_usd=lg.exit_slippage_usd,
    )
    if lg.status != "open":
        return out
    prof = get_fee_profile(lg.venue_code)
    q: OptionQuote | None = snap.quotes_by_symbol.get((lg.source, lg.symbol)) if snap else None
    # held to expiry: settlement at today's forward (or the latest index)
    fwd = (q.forward or q.index) if q is not None else _latest_index(snap, lg.source, lg.underlying)
    if fwd is not None:
        v = pm.intrinsic(lg.strike, lg.option_type, fwd)
        sf = pm.settle_fill(lg.side, lg.qty, v, fwd, lg.is_daily, prof, lg.delivery_fee_rate)
        out.expiry_value, out.expiry_fee_usd, out.expiry_cash_usd = v, sf.fee_usd, sf.cash_usd
    if q is not None and (q.bid if lg.side == "long" else q.ask) is not None:
        f = pm.exit_fill(q, lg.side, lg.qty, prof)
        out.now_basis = "executable"
    elif q is not None and (mf := pm.mark_fill(q, lg.side, lg.qty, prof)) is not None:
        f = mf
        out.now_basis = "mark"
    else:
        idx = _latest_index(snap, lg.source, lg.underlying)
        if idx is None:
            out.now_basis = "none"
            return out
        f = pm.settle_fill(lg.side, lg.qty, pm.intrinsic(lg.strike, lg.option_type, idx), idx, lg.is_daily, prof,
                           lg.delivery_fee_rate)
        out.now_basis = "intrinsic"
    out.now_price, out.now_cash_usd, out.now_fee_usd = f.price, f.cash_usd, f.fee_usd
    return out


def _risk_fields(q: OptionQuote, risk) -> dict:
    """Preview fields for a sell: leverage, position value, minimum margin, wipe-out price, max loss."""
    if risk is None:
        return {}
    return dict(
        index_price=q.index or q.forward, position_value_usdt=risk.position_value,
        exchange_margin_usdt=risk.exchange_margin, max_leverage=risk.max_leverage, leverage=risk.leverage,
        leverage_capped=risk.capped, wipeout_underlying=risk.wipeout_underlying,
        wipeout_distance_pct=risk.wipeout_distance_pct, max_loss_usdt=risk.max_loss,
    )


def _trade_costs(
    legs: list[PaperLeg], leg_out: list[ps.PaperLegOut], capital: Decimal, scenario: str,
) -> ps.CostSummaryOut | None:
    """Opening fees, closing fees and slippage of every leg, gross -> net and net ROI.

    Closed and settled legs use what actually happened. Open legs use the scenario: "now" closes
    at today's executable price (no closing slippage assumed), "held" settles at today's forward.
    """
    items: list[ca.LegCosts] = []
    net = ZERO
    for lg, lo in zip(legs, leg_out, strict=True):
        if lg.status != "open":
            close_fee, close_slip, close_cash = lg.exit_fee_usd or ZERO, lg.exit_slippage_usd or ZERO, lg.exit_cash_usd
        elif scenario == "now":
            close_fee, close_slip, close_cash = lo.now_fee_usd, ZERO, lo.now_cash_usd
        else:
            close_fee, close_slip, close_cash = lo.expiry_fee_usd, ZERO, lo.expiry_cash_usd
        if close_cash is None or close_fee is None:
            return None
        net += lg.entry_cash_usd + close_cash
        items.append(ca.LegCosts(lg.venue_code, "buy" if lg.side == "long" else "sell", lg.entry_fee_usd,
                                 close_fee, lg.entry_slippage_usd + close_slip))
    return ps.CostSummaryOut(**cost_summary_out(ca.from_net(items, net, capital)))


def _closed_costs(closed: list[ps.PaperTradeOut], realized: Decimal, capital: Decimal) -> ps.CostSummaryOut | None:
    """All closed trades together, one line per exchange."""
    per_venue: dict[str, list[Decimal]] = {}
    for t in closed:
        if t.costs is None:
            continue
        for lg in t.costs.legs:
            acc = per_venue.setdefault(lg.venue_code, [ZERO, ZERO, ZERO])
            acc[0] += lg.opening_fee
            acc[1] += lg.closing_fee
            acc[2] += lg.slippage
    if not per_venue:
        return None
    items = [ca.LegCosts(code, "both", o, c, s) for code, (o, c, s) in per_venue.items()]
    return ps.CostSummaryOut(**cost_summary_out(ca.from_net(items, realized, capital)))


def _latest_index(snap, source: str, underlying: str) -> Decimal | None:
    if snap is None:
        return None
    for q in snap.quotes:
        if q.source.value == source and q.underlying == underlying and q.index is not None:
            return q.index
    return None
