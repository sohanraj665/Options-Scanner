"""Alert rules, Telegram linking and the per-scan evaluation loop.

- Rules are stored per user (Elite, or anyone signed in while plans are not enforced).
- After every new scan the Cross Scanner rows of each venue a rule watches are built once with
  the scanner's own numbers (`views.cross_view`) and matched with `app.analytics.alerts`.
- A hit is stored as an AlertEvent (shown in the app) and, when the user linked Telegram, sent
  by the bot. Linking: the user opens https://t.me/<bot>?start=<code>; a long-polling loop reads
  "/start <code>" and stores the chat id.

Analytics only: an alert describes a scanner row, it never places an order.
"""

import asyncio
import html
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analytics import alerts as al
from app.analytics.engine import ScanSnapshot
from app.core import plans
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import new_link_code
from app.core.timeutil import utc_now
from app.models.account import AlertEvent, AlertRule, User
from app.schemas import account as acs
from app.schemas.scanner import CrossRow
from app.services import views
from app.services.auth import AuthService
from app.services.telegram import TelegramClient, TelegramError

log = get_logger(__name__)

EVENTS_SHOWN = 50


class AlertError(ValueError):
    """Shown to the user as is."""


class AlertNotFound(LookupError):
    pass


def _spec(r: AlertRule) -> al.RuleSpec:
    return al.RuleSpec(asset=r.asset, option_type=r.option_type, min_roi_pct=r.min_roi_pct,
                       min_net_usdt=r.min_net_usdt, min_qty=r.min_qty, min_live_s=r.min_live_s,
                       max_days=r.max_days, cooldown_min=r.cooldown_min)


def _candidate(row: CrossRow) -> al.Candidate:
    return al.Candidate(key=row.key, direction=row.direction, asset=row.asset, option_type=row.option_type,
                        net=row.net, roc_pct=row.roc_pct, net_at_qty=row.net_at_qty, max_qty=row.max_qty,
                        live_for_s=row.live_for_s, days_to_settle=row.days_to_settle)


def _n(v: Decimal | float | None, places: int = 2) -> str:
    return "—" if v is None else f"{float(v):,.{places}f}"


def format_message(rule_name: str, row: CrossRow, site_url: str | None) -> str:
    """Telegram HTML message for one scanner row."""
    t = "Call" if row.option_type == "C" else "Put"
    lines = [
        f"<b>{html.escape(rule_name)}</b>",
        f"{row.asset} {row.expiry_date} {row.strike.normalize():f} {t}",
        f"Buy on {html.escape(row.buy_on)} @ {_n(row.buy_price)} · sell on {html.escape(row.sell_on)} @ "
        f"{_n(row.sell_price)}",
        f"Net {_n(row.net)} USDT per unit after fees · return on capital {_n(row.roc_pct)}%",
        f"Size {_n(row.max_qty, 4)} · net at size {_n(row.net_at_qty)} USDT",
        f"Settles in {row.days_to_settle:.1f} days · legs settle {row.gap_hours:.1f} h apart (gap risk)",
    ]
    if row.live_for_s:
        lines.append(f"Live for {int(row.live_for_s)} s")
    if site_url:
        lines.append(f"{site_url.rstrip('/')}/scanner")
    lines.append("<i>Analytics alert, not advice. Prices move; check the live book.</i>")
    return "\n".join(lines)


class AlertService:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, auth: AuthService,
                 ingestion=None, telegram: TelegramClient | None = None) -> None:
        self.sessionmaker = sessionmaker
        self.s = settings
        self.auth = auth
        self.ingestion = ingestion
        self.telegram = telegram
        self._bot_username: str | None = None
        self._last_scan: datetime | None = None
        self._tasks: list[asyncio.Task] = []

    # ---- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        if self._tasks:
            return
        if self.ingestion is not None:
            self._tasks.append(asyncio.create_task(self._eval_loop(), name="alerts_eval"))
        if self.telegram is not None:
            self._tasks.append(asyncio.create_task(self._telegram_loop(), name="alerts_telegram"))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except asyncio.CancelledError:
                pass
        self._tasks = []
        if self.telegram is not None:
            await self.telegram.close()

    async def _eval_loop(self) -> None:
        while True:
            try:
                snap = getattr(self.ingestion, "snapshot", None)
                if snap is not None and snap.generated_at != self._last_scan:
                    self._last_scan = snap.generated_at
                    await self.evaluate(snap, utc_now())
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                log.warning("alerts_eval_failed", error=str(exc)[:300])
            await asyncio.sleep(2)

    async def _telegram_loop(self) -> None:
        offset: int | None = None
        while True:
            try:
                updates = await self.telegram.get_updates(offset)  # type: ignore[union-attr]
                for u in updates:
                    offset = int(u["update_id"]) + 1
                    await self.handle_update(u)
            except TelegramError as exc:
                log.warning("telegram_poll_failed", error=str(exc))
                await asyncio.sleep(10)
            except Exception as exc:  # noqa: BLE001
                log.warning("telegram_poll_failed", error=str(exc)[:300])
                await asyncio.sleep(10)

    # ---- who may use alerts ----------------------------------------------------
    def entitled(self, plan: str) -> plans.Entitlements:
        return plans.entitlements(plan, self.s.plans_enforced, signed_in=True)

    # ---- rules -------------------------------------------------------------------
    async def overview(self, user: User, plan: str) -> acs.AlertsOut:
        ent = self.entitled(plan)
        async with self.sessionmaker() as session:
            rules = (await session.scalars(
                select(AlertRule).where(AlertRule.user_id == user.id).order_by(AlertRule.id)
            )).all()
            events = (await session.execute(
                select(AlertEvent, AlertRule.name).join(AlertRule, AlertRule.id == AlertEvent.rule_id, isouter=True)
                .where(AlertEvent.user_id == user.id).order_by(AlertEvent.fired_at.desc()).limit(EVENTS_SHOWN)
            )).all()
            fresh = await session.get(User, user.id)
        return acs.AlertsOut(
            rules=[_rule_out(r) for r in rules],
            events=[_event_out(e, name) for e, name in events],
            telegram=await self._telegram_out(fresh or user),
            can_use=ent.alerts, max_rules=ent.max_alert_rules,
        )

    async def create_rule(self, user: User, plan: str, req: acs.AlertRuleIn) -> acs.AlertRuleOut:
        ent = self.entitled(plan)
        if not ent.alerts:
            raise AlertError(plans.needs("elite", "Alerts"))
        async with self.sessionmaker() as session, session.begin():
            n = await session.scalar(select(func.count()).select_from(AlertRule).where(AlertRule.user_id == user.id))
            if (n or 0) >= ent.max_alert_rules:
                raise AlertError(f"you can have up to {ent.max_alert_rules} alert rules")
            rule = AlertRule(user_id=user.id, created_at=utc_now(), **req.model_dump())
            session.add(rule)
        return _rule_out(rule)

    async def update_rule(self, user: User, plan: str, rule_id: int, req: acs.AlertRuleIn) -> acs.AlertRuleOut:
        if not self.entitled(plan).alerts:
            raise AlertError(plans.needs("elite", "Alerts"))
        async with self.sessionmaker() as session, session.begin():
            rule = await session.get(AlertRule, rule_id, with_for_update=True)
            if rule is None or rule.user_id != user.id:
                raise AlertNotFound("rule not found")
            for k, v in req.model_dump().items():
                setattr(rule, k, v)
        return _rule_out(rule)

    async def delete_rule(self, user: User, rule_id: int) -> None:
        async with self.sessionmaker() as session, session.begin():
            res = await session.execute(
                delete(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == user.id)
            )
            if res.rowcount == 0:  # type: ignore[attr-defined]
                raise AlertNotFound("rule not found")

    # ---- Telegram linking --------------------------------------------------------
    async def bot_username(self) -> str | None:
        if self.telegram is None:
            return None
        if self._bot_username is None:
            try:
                me = await self.telegram.get_me()
                self._bot_username = me.get("username")
            except TelegramError as exc:
                log.warning("telegram_getme_failed", error=str(exc))
        return self._bot_username

    async def _telegram_out(self, user: User) -> acs.TelegramOut:
        bot = await self.bot_username()
        linked = bool(user.telegram_chat_id)
        link = None
        if bot and not linked:
            code = user.telegram_link_code
            if not code:
                code = new_link_code()
                async with self.sessionmaker() as session, session.begin():
                    row = await session.get(User, user.id, with_for_update=True)
                    if row is not None:
                        row.telegram_link_code = row.telegram_link_code or code
                        code = row.telegram_link_code
            link = f"https://t.me/{bot}?start={code}"
        return acs.TelegramOut(enabled=self.telegram is not None, linked=linked, bot_username=bot, link_url=link)

    async def unlink(self, user: User) -> None:
        async with self.sessionmaker() as session, session.begin():
            row = await session.get(User, user.id, with_for_update=True)
            if row is not None:
                row.telegram_chat_id = None
                row.telegram_link_code = None

    async def send_test(self, user: User) -> None:
        async with self.sessionmaker() as session:
            row = await session.get(User, user.id)
        if self.telegram is None or row is None or not row.telegram_chat_id:
            raise AlertError("link Telegram first")
        try:
            await self.telegram.send_message(row.telegram_chat_id, "Test alert from Arbitrage Intelligence: "
                                             "Telegram is linked and working.")
        except TelegramError as exc:
            raise AlertError(f"Telegram refused the message ({exc})") from None

    async def handle_update(self, update: dict) -> None:
        msg = update.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or "")
        if not chat_id or not text.startswith("/"):
            return
        cmd, _, arg = text.partition(" ")
        cmd = cmd.split("@", 1)[0].lower()
        reply: str | None = None
        if cmd == "/start":
            code = arg.strip()
            async with self.sessionmaker() as session, session.begin():
                user = await session.scalar(select(User).where(User.telegram_link_code == code)) if code else None
                if user is not None:
                    user.telegram_chat_id = chat_id
                    user.telegram_link_code = None
            if user is not None:
                log.info("telegram_linked", user_id=user.id)
                reply = "Linked. Your alerts will arrive here. Send /stop to unlink."
            else:
                reply = "Open the Alerts page on the website and press 'Link Telegram' to connect this chat."
        elif cmd == "/stop":
            async with self.sessionmaker() as session, session.begin():
                users = (await session.scalars(select(User).where(User.telegram_chat_id == chat_id))).all()
                for u in users:
                    u.telegram_chat_id = None
            reply = "Unlinked. You will not get alerts here any more."
        if reply and self.telegram is not None:
            try:
                await self.telegram.send_message(chat_id, reply)
            except TelegramError as exc:
                log.warning("telegram_reply_failed", error=str(exc))

    # ---- evaluation --------------------------------------------------------------
    async def evaluate(self, snap: ScanSnapshot, now: datetime) -> int:
        """Match every enabled rule against this scan; returns the number of alerts stored."""
        if not self.s.alerts_enabled:
            return 0
        async with self.sessionmaker() as session:
            pairs = (await session.execute(
                select(AlertRule, User).join(User, User.id == AlertRule.user_id).where(AlertRule.enabled.is_(True))
            )).all()
        if not pairs:
            return 0
        held = await self.auth.plans_of({u.id for _, u in pairs})
        pairs = [(r, u) for r, u in pairs if self.entitled(held.get(u.id, "free")).alerts]
        if not pairs:
            return 0

        tracker = getattr(self.ingestion, "tracker", None)
        ages = tracker.ages(now) if tracker is not None else None
        rows_by_venue: dict[str, dict[tuple[str, str], CrossRow]] = {}
        for venue in {r.venue_code for r, _ in pairs}:
            view = views.cross_view(
                snap, views.VenueContext(venue), asset="ALL", expiry="ALL", option_type="ALL", direction="both",
                sort="net", min_diff=Decimal("0"), min_diff_pct=-1e9, min_price=Decimal("0"), positive_only=True,
                net_positive_only=True, limit=1_000_000, stale_s=self.s.stale_quote_seconds, now=now, ages=ages,
            )
            rows_by_venue[venue] = {(row.key, row.direction): row for row in view.rows
                                    if "stale_quote" not in row.flags and "below_lot_size" not in row.flags}

        last = await self._last_sent([r.id for r, _ in pairs], now - timedelta(minutes=max(r.cooldown_min
                                                                                         for r, _ in pairs)))
        hourly = await self._sent_since([r.id for r, _ in pairs], now - timedelta(hours=1))
        stored = 0
        for rule, user in pairs:
            rows = rows_by_venue.get(rule.venue_code, {})
            picked = al.pick(_spec(rule), [_candidate(r) for r in rows.values()], last.get(rule.id, {}), now,
                             sent_last_hour=hourly.get(rule.id, 0))
            for c in picked:
                row = rows[(c.key, c.direction)]
                text = format_message(rule.name, row, self.s.public_site_url)
                channel, delivered, error = "in_app", True, None
                if self.telegram is not None and user.telegram_chat_id:
                    channel = "telegram"
                    try:
                        await self.telegram.send_message(user.telegram_chat_id, text)
                    except TelegramError as exc:
                        delivered, error = False, str(exc)[:300]
                await self._store(rule, user, row, text, channel, delivered, error, now)
                stored += 1
        if stored:
            log.info("alerts_fired", count=stored)
        return stored

    async def _last_sent(self, rule_ids: list[int], since: datetime) -> dict[int, dict[tuple[str, str], datetime]]:
        async with self.sessionmaker() as session:
            rows = (await session.execute(
                select(AlertEvent.rule_id, AlertEvent.pair_key, AlertEvent.direction, func.max(AlertEvent.fired_at))
                .where(AlertEvent.rule_id.in_(rule_ids), AlertEvent.fired_at >= since)
                .group_by(AlertEvent.rule_id, AlertEvent.pair_key, AlertEvent.direction)
            )).all()
        out: dict[int, dict[tuple[str, str], datetime]] = {}
        for rule_id, key, direction, at in rows:
            out.setdefault(rule_id, {})[(key, direction)] = at
        return out

    async def _sent_since(self, rule_ids: list[int], since: datetime) -> dict[int, int]:
        async with self.sessionmaker() as session:
            rows = (await session.execute(
                select(AlertEvent.rule_id, func.count()).where(AlertEvent.rule_id.in_(rule_ids),
                                                               AlertEvent.fired_at >= since)
                .group_by(AlertEvent.rule_id)
            )).all()
        return {rule_id: n for rule_id, n in rows}

    async def _store(self, rule: AlertRule, user: User, row: CrossRow, text: str, channel: str,
                     delivered: bool, error: str | None, now: datetime) -> None:
        async with self.sessionmaker() as session, session.begin():
            session.add(AlertEvent(rule_id=rule.id, user_id=user.id, fired_at=now, pair_key=row.key,
                                   direction=row.direction, roi_pct=row.roc_pct, net_usdt=row.net_at_qty,
                                   message=text[:1000], channel=channel, delivered=delivered, error=error))
            fresh = await session.get(AlertRule, rule.id)
            if fresh is not None:
                fresh.last_fired_at = now


def _rule_out(r: AlertRule) -> acs.AlertRuleOut:
    return acs.AlertRuleOut(
        id=r.id, created_at=r.created_at, last_fired_at=r.last_fired_at, name=r.name, enabled=r.enabled,
        venue_code=r.venue_code, asset=r.asset, option_type=r.option_type,  # type: ignore[arg-type]
        min_roi_pct=r.min_roi_pct, min_net_usdt=r.min_net_usdt, min_qty=r.min_qty, min_live_s=r.min_live_s,
        max_days=r.max_days, cooldown_min=r.cooldown_min,
    )


def _event_out(e: AlertEvent, rule_name: str | None) -> acs.AlertEventOut:
    return acs.AlertEventOut(
        id=e.id, rule_id=e.rule_id, rule_name=rule_name, fired_at=e.fired_at, pair_key=e.pair_key,
        direction=e.direction, roi_pct=e.roi_pct, net_usdt=e.net_usdt, message=e.message, channel=e.channel,
        delivered=e.delivered, error=e.error,
    )
