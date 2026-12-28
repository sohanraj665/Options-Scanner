"""Order-book API schemas (live public depth per venue). Every price/size is Decimal."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.scanner import Num, OptNum


class DepthLevelOut(BaseModel):
    price: Num
    size: Num  # underlying units
    cum_size: Num
    notional: Num  # price x size (USD on Delta India, USDT on Bybit-backed venues)
    cum_notional: Num


class BookStatsOut(BaseModel):
    best_bid: OptNum
    best_ask: OptNum
    mid: OptNum
    spread: OptNum
    spread_pct: float | None
    bid_size: Num
    ask_size: Num
    bid_notional: Num
    ask_notional: Num
    bid_levels: int
    ask_levels: int
    imbalance: float | None


class VenueBookOut(BaseModel):
    venue_code: str
    venue_name: str
    data_source: str
    source_confidence: str  # direct | high | medium
    symbol: str | None  # None when this venue does not list the contract
    listed: bool
    error: str | None = None
    fetched_at: datetime | None = None
    lot_step: OptNum = None
    min_qty: OptNum = None
    mark: OptNum = None
    index: OptNum = None
    expiry: datetime | None = None
    bids: list[DepthLevelOut] = []
    asks: list[DepthLevelOut] = []
    stats: BookStatsOut | None = None


class ContractBooksOut(BaseModel):
    key: str
    asset: str
    expiry_date: str
    strike: Num
    option_type: str
    books: list[VenueBookOut]
    generated_at: datetime


class ContractOut(BaseModel):
    key: str
    strike: Num
    option_type: str
    delta_symbol: str | None
    venue_symbol: str | None
    delta_bid: OptNum
    delta_ask: OptNum
    venue_bid: OptNum
    venue_ask: OptNum
