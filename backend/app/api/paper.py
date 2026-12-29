"""Paper trading endpoints (simulated trades only). Routes only orchestrate."""

from collections.abc import Awaitable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel

from app.analytics.paper import PaperError
from app.api.deps import require_order_books
from app.schemas import paper as ps
from app.services.paper import FORMULAS, PaperNotFound, PaperService

router = APIRouter(prefix="/api/v1/paper", tags=["paper"])

AccountId = Annotated[str, Path(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")]


class AccountCreated(BaseModel):
    id: str


class TradeOpened(BaseModel):
    trade_id: int


def _svc(request: Request) -> PaperService:
    svc = getattr(request.app.state, "paper", None)
    if svc is None:
        raise HTTPException(503, "paper trading is disabled")
    return svc


async def _run[T](coro: Awaitable[T]) -> T:
    try:
        return await coro
    except PaperNotFound as exc:
        raise HTTPException(404, "paper account or trade not found") from exc
    except PaperError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/accounts", response_model=AccountCreated, status_code=201)
async def create_account(request: Request) -> AccountCreated:
    return AccountCreated(id=await _svc(request).create_account())


@router.get("/accounts/{account_id}", response_model=ps.PaperAccountOut)
async def account(request: Request, account_id: AccountId) -> ps.PaperAccountOut:
    return await _run(_svc(request).account_view(account_id))


@router.post("/accounts/{account_id}/preview", response_model=ps.PreviewOut)
async def preview(request: Request, account_id: AccountId, body: ps.OpenTradeIn) -> ps.PreviewOut:
    return await _run(_svc(request).preview(account_id, body))


@router.post("/accounts/{account_id}/trades", response_model=TradeOpened, status_code=201)
async def open_trade(request: Request, account_id: AccountId, body: ps.OpenTradeIn) -> TradeOpened:
    return TradeOpened(trade_id=await _run(_svc(request).open_trade(account_id, body)))


@router.post("/accounts/{account_id}/trades/{trade_id}/close", status_code=204)
async def close_trade(request: Request, account_id: AccountId, trade_id: int) -> None:
    await _run(_svc(request).close_trade(account_id, trade_id))


@router.post("/accounts/{account_id}/reset", status_code=204)
async def reset(request: Request, account_id: AccountId) -> None:
    await _run(_svc(request).reset(account_id))


@router.get("/methodology", response_model=ps.PaperMethodOut)
async def methodology() -> ps.PaperMethodOut:
    return ps.PaperMethodOut(formulas=FORMULAS)


@router.post("/accounts/{account_id}/orders/preview", response_model=ps.SinglePreviewOut,
             dependencies=[Depends(require_order_books)])
async def preview_order(request: Request, account_id: AccountId, body: ps.SingleOrderIn) -> ps.SinglePreviewOut:
    """Single-leg order on one venue, priced against its live order book (nothing is placed)."""
    return await _run(_svc(request).preview_single(account_id, body))


@router.post("/accounts/{account_id}/orders", response_model=ps.OrderPlacedOut, status_code=201,
             dependencies=[Depends(require_order_books)])
async def open_order(request: Request, account_id: AccountId, body: ps.SingleOrderIn) -> ps.OrderPlacedOut:
    """Market order: filled now. Limit order: filled now if the book allows, else left pending."""
    return await _run(_svc(request).open_single(account_id, body))


@router.post("/accounts/{account_id}/orders/{order_id}/cancel", status_code=204)
async def cancel_order(request: Request, account_id: AccountId, order_id: int) -> None:
    await _run(_svc(request).cancel_order(account_id, order_id))
