"""Accounts and login sessions; the plan a user currently holds."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import plans
from app.core.logging import get_logger
from app.core.security import hash_password, new_token, token_hash, verify_password
from app.core.timeutil import utc_now
from app.models.account import Subscription, User, UserSession
from app.models.paper import PaperAccount
from app.schemas import account as acs

log = get_logger(__name__)


class AuthError(ValueError):
    """Shown to the user as is (wrong password, email taken, ...)."""


@dataclass(frozen=True, slots=True)
class Viewer:
    user: User | None
    plan: str  # held (paid or granted), before enforcement
    plan_until: datetime | None
    ent: plans.Entitlements


class AuthService:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], session_days: int = 30,
                 admin_emails: list[str] | None = None, plans_enforced: bool = False) -> None:
        self.sessionmaker = sessionmaker
        self.session_days = session_days
        self.admin_emails = {e.strip().lower() for e in (admin_emails or [])}
        self.plans_enforced = plans_enforced

    # ---- accounts ------------------------------------------------------------
    async def signup(self, req: acs.Credentials) -> tuple[User, str]:
        async with self.sessionmaker() as session, session.begin():
            if await session.scalar(select(User.id).where(User.email == req.email)):
                raise AuthError("an account with this email already exists; log in instead")
            user = User(id=str(uuid.uuid4()), email=req.email, password_hash=hash_password(req.password),
                        created_at=utc_now(), is_admin=req.email in self.admin_emails)
            session.add(user)
            await session.flush()
            await self._adopt_paper(session, user, req.paper_account_id)
            token = await self._new_session(session, user.id)
        log.info("user_signed_up", user_id=user.id)
        return user, token

    async def login(self, req: acs.LoginIn) -> tuple[User, str]:
        async with self.sessionmaker() as session, session.begin():
            user = await session.scalar(select(User).where(User.email == req.email))
            if user is None or not verify_password(req.password, user.password_hash):
                raise AuthError("wrong email or password")
            if user.email in self.admin_emails and not user.is_admin:
                user.is_admin = True
            await self._adopt_paper(session, user, req.paper_account_id)
            token = await self._new_session(session, user.id)
            await session.execute(delete(UserSession).where(UserSession.user_id == user.id,
                                                            UserSession.expires_at < utc_now()))
        log.info("user_logged_in", user_id=user.id)
        return user, token

    async def logout(self, token: str | None) -> None:
        if not token:
            return
        async with self.sessionmaker() as session, session.begin():
            await session.execute(delete(UserSession).where(UserSession.token_hash == token_hash(token)))

    async def change_password(self, user_id: str, req: acs.PasswordChangeIn) -> None:
        async with self.sessionmaker() as session, session.begin():
            user = await session.get(User, user_id, with_for_update=True)
            if user is None or not verify_password(req.current_password, user.password_hash):
                raise AuthError("current password is wrong")
            user.password_hash = hash_password(req.new_password)

    async def _new_session(self, session: AsyncSession, user_id: str) -> str:
        token = new_token()
        now = utc_now()
        session.add(UserSession(token_hash=token_hash(token), user_id=user_id, created_at=now,
                                expires_at=now + timedelta(days=self.session_days)))
        return token

    @staticmethod
    async def _adopt_paper(session: AsyncSession, user: User, paper_id: str | None) -> None:
        """Link the browser's paper wallet to the account, unless the account has one or another owns it."""
        if user.paper_account_id or not paper_id:
            return
        if await session.get(PaperAccount, paper_id) is None:
            return
        if await session.scalar(select(User.id).where(User.paper_account_id == paper_id)):
            return
        user.paper_account_id = paper_id

    # ---- who is asking ---------------------------------------------------------
    async def viewer(self, token: str | None) -> Viewer:
        user = await self.user_for_token(token) if token else None
        plan, until = await self.plan_of(user.id) if user else ("free", None)
        return Viewer(user, plan, until, plans.entitlements(plan, self.plans_enforced, user is not None))

    async def user_for_token(self, token: str) -> User | None:
        async with self.sessionmaker() as session:
            row = await session.get(UserSession, token_hash(token))
            if row is None or row.expires_at <= utc_now():
                return None
            return await session.get(User, row.user_id)

    async def plan_of(self, user_id: str) -> tuple[str, datetime | None]:
        """Highest plan among active periods that have not ended."""
        now = utc_now()
        async with self.sessionmaker() as session:
            rows = (await session.execute(
                select(Subscription.plan, Subscription.period_end).where(
                    Subscription.user_id == user_id, Subscription.status == "active",
                    Subscription.period_end > now,
                )
            )).all()
        if not rows:
            return "free", None
        best = max(rows, key=lambda r: (plans.PLAN_ORDER.get(r.plan, 0), r.period_end))
        until = max(r.period_end for r in rows if r.plan == best.plan)
        return best.plan, until

    async def plans_of(self, user_ids: set[str]) -> dict[str, str]:
        """Highest plan currently held by each user (users without one are left out = free)."""
        if not user_ids:
            return {}
        now = utc_now()
        async with self.sessionmaker() as session:
            rows = (await session.execute(
                select(Subscription.user_id, Subscription.plan).where(
                    Subscription.user_id.in_(user_ids), Subscription.status == "active",
                    Subscription.period_end > now,
                )
            )).all()
        out: dict[str, str] = {}
        for uid, plan in rows:
            if plans.PLAN_ORDER.get(plan, 0) > plans.PLAN_ORDER.get(out.get(uid, "free"), 0):
                out[uid] = plan
        return out

    def me(self, v: Viewer) -> acs.MeOut:
        e = v.ent
        user = None
        if v.user is not None:
            u = v.user
            user = acs.UserOut(id=u.id, email=u.email, created_at=u.created_at, is_admin=u.is_admin,
                               plan=v.plan, plan_until=v.plan_until,  # type: ignore[arg-type]
                               paper_account_id=u.paper_account_id, telegram_linked=bool(u.telegram_chat_id))
        return acs.MeOut(
            user=user, plans_enforced=self.plans_enforced,
            entitlements=acs.EntitlementsOut(
                plan=e.plan, scanner_delay_s=e.scanner_delay_s, assets=list(e.assets) if e.assets else None,
                order_books=e.order_books, alerts=e.alerts, max_alert_rules=e.max_alert_rules,
            ),
        )
