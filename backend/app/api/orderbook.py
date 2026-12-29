"""Live order-book endpoints (public depth per venue). Routes only orchestrate."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import require_order_books
from app.core.timeutil import utc_now
from app.schemas import orderbook as bs
from app.services import book_views as bv
from app.services.orderbook import BookUnavailable, OrderBookService
from app.venues.registry import DataSource

router = APIRouter(prefix="/api/v1/orderbook", tags=["orderbook"], dependencies=[Depends(require_order_books)])

VenueCode = Literal["coinswitch", "shark_exchange", "coindcx"]
KEY_PATTERN = r"^(BTC|ETH|XAUT)\|\d{4}-\d{2}-\d{2}\|[0-9.]+\|[CP]$"


def _books(request: Request) -> OrderBookService:
    svc = getattr(request.app.state, "books", None)
    if svc is None:
        raise HTTPException(503, "market-data ingestion is disabled")
    return svc


@router.get("/contracts", response_model=list[bs.ContractOut])
async def contracts(
    request: Request, asset: Literal["BTC", "ETH", "XAUT"], expiry: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    venue: VenueCode = "coinswitch",
) -> list[bs.ContractOut]:
    svc = _books(request)
    return bv.contracts_view(svc.ingestion.snapshot, bv.venue_for_source(DataSource.BYBIT, venue), asset, expiry)


@router.get("", response_model=bs.ContractBooksOut)
async def contract_books(
    request: Request, key: str = Query(pattern=KEY_PATTERN), venue: VenueCode = "coinswitch",
) -> bs.ContractBooksOut:
    svc = _books(request)
    quotes = bv.contract_quotes(svc.ingestion.snapshot, key)
    if not quotes:
        raise HTTPException(404, "contract not found in the latest scan")
    asset = key.split("|", 1)[0]

    async def one(source: DataSource) -> bs.VenueBookOut:
        venue_p = bv.venue_for_source(source, venue)
        q = quotes.get(source) if asset in venue_p.option_underlyings else None
        if q is None:
            return bv.venue_book_out(venue_p, None, None, None)
        try:
            book = await svc.book(source.value, q.symbol)
        except BookUnavailable as exc:
            return bv.venue_book_out(venue_p, q, None, str(exc))
        return bv.venue_book_out(venue_p, q, book, None)

    books = list(await asyncio.gather(one(DataSource.DELTA_INDIA), one(DataSource.BYBIT)))
    return bv.contract_books_out(key, quotes, books, utc_now())
