"""Paper trading API schemas. Every amount is Decimal; INR and USD are always labelled."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.scanner import Num, OptNum


class FxRateOut(BaseModel):
    venue_code: str
    venue_name: str
    pair: str
    bid: Num
    ask: Num
    mid: Num
    kind: Literal["fixed", "live", "proxy"]
    source: str
    as_of: datetime | None
    note: str


class FxStatusOut(BaseModel):
    rates: list[FxRateOut]
    usdt_inr_error: str | None
    usdt_inr_checked_at: datetime | None


class FillOut(BaseModel):
    price: Num
    qty: Num
    gross_usd: Num
    fee_usd: Num
    cash_usd: Num
    fx: Num
    cash_inr: Num
    index: Num


class OpenTradeIn(BaseModel):
    key: str = Field(max_length=64)
    direction: Literal["buy_delta", "sell_delta"]
    venue: Literal["coinswitch", "shark_exchange", "coindcx"] = "coinswitch"
    qty: Decimal = Field(gt=0)


class PreviewLegOut(BaseModel):
    venue_code: str
    venue_name: str
    data_source: str
    symbol: str
    side: Literal["long", "short"]
    expiry: datetime
    fx_kind: str
    entry: FillOut
    margin_usd: Num
    margin_inr: Num
    settle_est: FillOut


class PreviewOut(BaseModel):
    key: str
    direction: str
    venue_code: str
    qty: Num
    ok: bool
    error: str | None = None
    qty_step: OptNum = None
    min_qty: OptNum = None
    max_qty: OptNum = None  # top-of-book on both venues
    max_affordable_qty: OptNum = None
    legs: list[PreviewLegOut] = []
    expected_gross_unit: OptNum = None
    expected_net_unit: OptNum = None
    expected_net_usd: OptNum = None
    entry_cash_inr: OptNum = None
    margin_inr: OptNum = None
    required_inr: OptNum = None
    available_inr: OptNum = None
    expected_inr: OptNum = None
    warnings: list[str] = []


class PaperLegOut(BaseModel):
    id: int
    venue_code: str
    venue_name: str
    data_source: str
    symbol: str
    side: Literal["long", "short"]
    qty: Num
    expiry: datetime
    status: Literal["open", "closed", "settled"]
    fx_kind: str
    entry_price: Num
    entry_fee_usd: Num
    entry_cash_usd: Num
    entry_fx: Num
    entry_cash_inr: Num
    margin_inr: Num
    exit_at: datetime | None
    exit_price: OptNum
    exit_fee_usd: OptNum
    exit_cash_usd: OptNum
    exit_fx: OptNum
    exit_cash_inr: OptNum
    settle_method: str | None
    # Open legs: what closing right now would give (after fees, INR at today's rate).
    now_price: OptNum = None
    now_cash_usd: OptNum = None
    now_cash_inr: OptNum = None
    now_basis: Literal["executable", "mark", "intrinsic", "none"] | None = None


class PaperTradeOut(BaseModel):
    id: int
    opened_at: datetime
    closed_at: datetime | None
    status: Literal["open", "closed"]
    close_reason: str | None
    venue_code: str
    venue_name: str
    pair_key: str
    direction: str
    asset: str
    expiry_date: date
    strike: Num
    option_type: str
    qty: Num
    buy_on: str
    sell_on: str
    expected_net_unit: Num
    expected_net_usd: Num
    expected_inr: Num
    gap_hours: float
    gap_risk_1sigma: float | None
    pnl_usd: OptNum  # realized when closed, else mark-to-market
    pnl_inr: OptNum
    capital_inr: Num  # premium + fees paid + short-leg margin tied up at entry
    return_pct: float | None  # pnl_inr / capital_inr x 100
    expected_return_pct: float | None  # expected_inr / capital_inr x 100 (scanner's promise)
    can_close: bool
    close_blocker: str | None
    next_settlement: datetime | None
    legs: list[PaperLegOut]


class PaperStatsOut(BaseModel):
    trades: int
    open: int
    closed: int
    winners: int
    losers: int
    win_rate: float | None
    realized_inr: Num
    realized_usd: Num
    capital_closed_inr: Num  # capital the closed trades tied up
    return_on_capital_pct: float | None  # realized_inr / capital_closed_inr x 100
    expected_usd_closed: Num  # what the scanner promised for the closed trades
    unrealized_inr: Num
    fees_usd: Num


class PaperAccountOut(BaseModel):
    id: str
    created_at: datetime
    reset_at: datetime
    resets: int
    starting_inr: Num
    cash_inr: Num
    margin_inr: Num
    available_inr: Num
    open_value_inr: Num
    equity_inr: Num
    pnl_inr: Num
    pnl_pct: float
    margin_rate: Num
    fx: FxStatusOut
    stats: PaperStatsOut
    open_trades: list[PaperTradeOut]
    closed_trades: list[PaperTradeOut]
    notes: list[str]
    generated_at: datetime


class PaperMethodOut(BaseModel):
    formulas: dict[str, str]
