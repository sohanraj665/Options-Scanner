"""Sign up, log in, log out, who am I. Routes only orchestrate."""

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.deps import SESSION_COOKIE, UserDep, ViewerDep, auth_service
from app.schemas import account as acs
from app.services.auth import AuthError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_cookie(request: Request, response: Response, token: str) -> None:
    s = request.app.state.settings
    response.set_cookie(
        SESSION_COOKIE, token, max_age=s.session_days * 86400, httponly=True, secure=s.cookie_secure,
        samesite="lax", path="/",
    )


@router.post("/signup", response_model=acs.MeOut, status_code=201)
async def signup(req: acs.Credentials, request: Request, response: Response) -> acs.MeOut:
    svc = auth_service(request)
    try:
        _, token = await svc.signup(req)
    except AuthError as exc:
        raise HTTPException(409, str(exc)) from exc
    _set_cookie(request, response, token)
    return svc.me(await svc.viewer(token))


@router.post("/login", response_model=acs.MeOut)
async def login(req: acs.LoginIn, request: Request, response: Response) -> acs.MeOut:
    svc = auth_service(request)
    try:
        _, token = await svc.login(req)
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    _set_cookie(request, response, token)
    return svc.me(await svc.viewer(token))


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response) -> None:
    await auth_service(request).logout(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=acs.MeOut)
async def me(request: Request, v: ViewerDep) -> acs.MeOut:
    svc = getattr(request.app.state, "auth", None)
    if svc is None:
        raise HTTPException(503, "accounts are not available")
    return svc.me(v)


@router.post("/password", status_code=204)
async def change_password(req: acs.PasswordChangeIn, request: Request, v: UserDep) -> None:
    try:
        await auth_service(request).change_password(v.user.id, req)  # type: ignore[union-attr]
    except AuthError as exc:
        raise HTTPException(400, str(exc)) from exc
