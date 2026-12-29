"""Plans, Razorpay checkout and webhook. Routes only orchestrate."""

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import UserDep
from app.schemas import account as acs
from app.services.billing import BillingError, BillingService, PaymentsDisabled

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


def _svc(request: Request) -> BillingService:
    svc = getattr(request.app.state, "billing", None)
    if svc is None:
        raise HTTPException(503, "billing is not available")
    return svc


@router.get("/pricing", response_model=acs.PricingOut)
async def pricing(request: Request) -> acs.PricingOut:
    return _svc(request).pricing()


@router.post("/checkout", response_model=acs.CheckoutOut)
async def checkout(req: acs.CheckoutIn, request: Request, v: UserDep) -> acs.CheckoutOut:
    try:
        return await _svc(request).checkout(v.user, req)  # type: ignore[arg-type]
    except PaymentsDisabled as exc:
        raise HTTPException(503, str(exc)) from exc
    except BillingError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/verify", response_model=acs.SubscriptionOut)
async def verify(req: acs.PaymentVerifyIn, request: Request, v: UserDep) -> acs.SubscriptionOut:
    try:
        return await _svc(request).verify(v.user, req)  # type: ignore[arg-type]
    except PaymentsDisabled as exc:
        raise HTTPException(503, str(exc)) from exc
    except BillingError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/webhook")
async def webhook(request: Request) -> dict:
    """Razorpay -> us. Signed with the webhook secret over the raw body."""
    body = await request.body()
    try:
        handled = await _svc(request).webhook(body, request.headers.get("X-Razorpay-Signature"))
    except BillingError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "handled": handled}


@router.get("/subscriptions", response_model=list[acs.SubscriptionOut])
async def subscriptions(request: Request, v: UserDep) -> list[acs.SubscriptionOut]:
    return await _svc(request).subscriptions(v.user.id)  # type: ignore[union-attr]


@router.post("/grant", response_model=acs.SubscriptionOut)
async def grant(req: acs.GrantIn, request: Request, v: UserDep) -> acs.SubscriptionOut:
    if not v.user or not v.user.is_admin:  # type: ignore[union-attr]
        raise HTTPException(403, "admins only")
    try:
        return await _svc(request).grant(req)
    except BillingError as exc:
        raise HTTPException(404, str(exc)) from exc
