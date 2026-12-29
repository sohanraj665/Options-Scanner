"""Who is calling: the session cookie -> user, plan and entitlements (cached per request)."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core import plans
from app.services.auth import AuthService, Viewer

SESSION_COOKIE = "aip_session"


def auth_service(request: Request) -> AuthService:
    svc = getattr(request.app.state, "auth", None)
    if svc is None:
        raise HTTPException(503, "accounts are not available")
    return svc


async def get_viewer(request: Request) -> Viewer:
    cached = getattr(request.state, "viewer", None)
    if cached is not None:
        return cached
    svc = getattr(request.app.state, "auth", None)
    if svc is None:  # accounts disabled (e.g. tests without a database): everything open
        v = Viewer(None, "free", None, plans.entitlements("free", enforced=False))
    else:
        v = await svc.viewer(request.cookies.get(SESSION_COOKIE))
    request.state.viewer = v
    return v


async def require_user(request: Request) -> Viewer:
    v = await get_viewer(request)
    if v.user is None:
        raise HTTPException(401, "log in to use this")
    return v


async def require_order_books(request: Request) -> Viewer:
    v = await get_viewer(request)
    if not v.ent.order_books:
        raise HTTPException(402, plans.needs("pro", "Live order books and single-exchange paper orders"))
    return v


ViewerDep = Annotated[Viewer, Depends(get_viewer)]
UserDep = Annotated[Viewer, Depends(require_user)]
