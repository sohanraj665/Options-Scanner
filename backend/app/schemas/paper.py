"""Paper trading API schemas. Every amount is Decimal.

The wallet is in USDT. Leg cash flows are in each venue's dollar (Delta India: USD,
Bybit-backed venues: USDT), booked 1:1 into the wallet (`_usd` fields at leg level).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.scanner import CostSummaryOut, Num, OptNum


class FillOut(BaseModel):
    price: Num
    qty: Num
    gross_usd: Num
    fee_usd: Num
    cash_usd: Num
    index: Num


class OpenTradeIn(BaseModel):
    key: str = Field(max_length=64)
    direction: Literal["buy_delta", "sell_delta"]
    venue: Literal["coinswitch", "shark_exchange", "coindcx"] = "coinswitch"
    qty: Decimal = Field(gt=0)


class SingleOrderIn(BaseModel):
    """Buy or sell one option on one venue (market order against the live order book)."""

    key: str = Field(max_length=64, pattern=r"^(BTC|ETH|XAUT)\|\d{4}-\d{2}-\d{2}\|[0-9.]+\|[CP]$")
    venue: Literal["delta_india", "coinswitch", "shark_exchange", "coindcx"]
    side: Literal["buy", "sell"]
    qty: Decimal = Field(gt=0)
    # market: fill now against the book. limit: never worse than limit_price; fills now if the book
    # allows, otherwise waits as a pending order until the market reaches it (or it is cancelled).
    order_type: Literal["market", "limit"] = "market"
    limit_price: Decimal | None = Field(default=None, gt=0)
    # sell only: leverage on the position value (index x qty). None = the most the exchange margin allows.
    leverage: Decimal | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def _limit_needs_price(self):
        if self.side == "buy":
            self.leverage = None  # a long pays its premium in full
        if self.order_type == "limit" and self.limit_price is None:
            raise ValueError("a limit order needs limit_price")
        if self.order_type == "market":
            self.limit_price = None
        return self


class OrderPlacedOut(BaseModel):
    status: Literal["filled", "pending"]
    trade_id: int | None = None  # when filled
    order_id: int | None = None  # when pending


class PaperOrderOut(BaseModel):
    id: int
    created_at: datetime
    status: str
    contract_key: str
    venue_code: str
    venue_name: str
    data_source: str
    symbol: str
    side: str
    qty: Num
    limit_price: Num
    expiry: datetime
    reserved_usdt: Num
    leverage: OptNum = None
    closed_at: datetime | None
    trade_id: int | None
    note: str | None
    # live context for pending orders
    best_bid: OptNum = None
    best_ask: OptNum = None


class VenueSummaryOut(BaseModel):
    """Everything the account holds on one exchange (pair legs and single legs alike)."""

    venue_code: str
    venue_name: str
    data_source: str
    open_positions: int
    long_qty: Num
    short_qty: Num
    margin_usdt: Num
    unrealized_usdt: Num  # open legs, if closed now
    realized_usdt: Num  # closed / settled legs
    fees_usdt: Num
    pending_orders: int
    reserved_usdt: Num


class SinglePreviewOut(BaseModel):
    key: str
    order_type: str = "market"
    limit_price: OptNum = None
    fills_now: bool | None = None  # limit orders: False = would wait as a pending order
    reserved_usdt: OptNum = None  # pending limit order: set aside from the wallet
    venue_code: str
    venue_name: str | None = None
    data_source: str | None = None
    source_confidence: str | None = None
    margin_basis: str | None = None  # which short-margin rule applies on this venue
    symbol: str | None = None
    side: str
    qty: Num
    ok: bool
    error: str | None = None
    qty_step: OptNum = None
    min_qty: OptNum = None
    book_max_qty: OptNum = None  # what the shown book depth can fill
    max_affordable_qty: OptNum = None
    book_time: datetime | None = None
    best_price: OptNum = None
    avg_price: OptNum = None  # volume-weighted over the levels consumed
    worst_price: OptNum = None
    levels_used: int | None = None
    slippage_unit: OptNum = None  # |avg - best| per unit
    slippage_usd: OptNum = None  # x qty
    entry: FillOut | None = None
    margin_usdt: OptNum = None
    required_usdt: OptNum = None
    # sell orders: leverage and risk
    index_price: OptNum = None
    position_value_usdt: OptNum = None  # index x qty
    exchange_margin_usdt: OptNum = None  # minimum margin (exchange formula)
    max_leverage: OptNum = None
    leverage: OptNum = None  # effective, after the cap
    leverage_capped: bool = False
    wipeout_underlying: OptNum = None  # underlying at expiry where the loss equals the margin posted
    wipeout_distance_pct: float | None = None
    max_loss_usdt: OptNum = None  # None on a sell = unlimited (calls)
    available_usdt: OptNum = None
    expected_usdt: OptNum = None
    expected_return_pct: float | None = None
    expected_annualized_pct: float | None = None
    settles_at: datetime | None = None
    days_to_settle: float | None = None
    warnings: list[str] = []


class PreviewLegOut(BaseModel):
    venue_code: str
    venue_name: str
    data_source: str
    symbol: str
    side: Literal["long", "short"]
    expiry: datetime
    entry: FillOut
    margin_usd: Num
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
    entry_cash_usdt: OptNum = None
    margin_usdt: OptNum = None
    required_usdt: OptNum = None
    available_usdt: OptNum = None
    expected_usdt: OptNum = None
    expected_return_pct: float | None = None  # expected_usdt / required_usdt x 100
    expected_annualized_pct: float | None = None  # simple, x 365 / days
    settles_at: datetime | None = None  # later leg's expiry: when all capital is free
    days_to_settle: float | None = None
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
    entry_price: Num
    entry_fee_usd: Num
    entry_cash_usd: Num
    margin_usdt: Num
    exit_at: datetime | None
    exit_price: OptNum
    exit_fee_usd: OptNum
    exit_cash_usd: OptNum
    settle_method: str | None
    entry_slippage_usd: Num = 0
    leverage: OptNum = None
    exit_slippage_usd: OptNum = None
    # Open legs: what closing right now would give (after fees).
    now_price: OptNum = None
    now_cash_usd: OptNum = None
    now_fee_usd: OptNum = None
    # Open legs: held to expiry at today's forward (settlement value, fee and cash).
    expiry_value: OptNum = None
    expiry_fee_usd: OptNum = None
    expiry_cash_usd: OptNum = None
    now_basis: Literal["executable", "mark", "intrinsic", "none"] | None = None


class PaperTradeOut(BaseModel):
    id: int
    opened_at: datetime
    closed_at: datetime | None
    status: Literal["open", "closed"]
    kind: Literal["pair", "single"]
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
    expected_net_unit: OptNum  # pairs only: what the scanner promised
    expected_net_usd: OptNum
    expected_usdt: Num  # held to expiry: entry + estimated settlement
    gap_hours: float
    gap_risk_1sigma: float | None
    pnl_usdt: OptNum  # realized when closed, else mark-to-market
    capital_usdt: Num  # premium + fees paid + short-leg margin tied up at entry
    return_pct: float | None  # pnl_usdt / capital_usdt x 100
    expected_return_pct: float | None  # expected_usdt / capital_usdt x 100
    can_close: bool
    close_blocker: str | None
    next_settlement: datetime | None
    final_settlement: datetime  # later leg's expiry
    days_left: float | None  # open trades: days until final_settlement
    held_days: float  # days from open to close (or to now while open)
    expected_annualized_pct: float | None  # expected_return_pct annualised over open -> final settlement
    # All-in costs (opening + closing fees + slippage, both exchanges) and net ROI.
    costs: CostSummaryOut | None = None  # closed trades: what actually happened
    costs_if_closed_now: CostSummaryOut | None = None  # open trades
    costs_if_held: CostSummaryOut | None = None  # open trades, held to expiry at today's forward
    legs: list[PaperLegOut]


class PaperStatsOut(BaseModel):
    trades: int
    open: int
    closed: int
    winners: int
    losers: int
    win_rate: float | None
    realized_usdt: Num
    capital_closed_usdt: Num  # capital the closed trades tied up
    return_on_capital_pct: float | None  # realized_usdt / capital_closed_usdt x 100
    expected_usd_closed: Num  # what the scanner promised for the closed pair trades
    realized_pairs_usdt: Num  # realised P&L of the closed pair trades (for "edge captured")
    unrealized_usdt: Num
    fees_usd: Num
    costs_closed: CostSummaryOut | None = None  # all closed trades: costs per exchange, gross -> net, net ROI


class PaperAccountOut(BaseModel):
    id: str
    created_at: datetime
    reset_at: datetime
    resets: int
    starting_usdt: Num
    cash_usdt: Num
    margin_usdt: Num
    available_usdt: Num
    open_value_usdt: Num
    equity_usdt: Num
    pnl_usdt: Num
    pnl_pct: float
    reserved_usdt: Num  # set aside for pending limit orders (already excluded from available)
    stats: PaperStatsOut
    venues: list[VenueSummaryOut]
    pending_orders: list[PaperOrderOut]
    recent_orders: list[PaperOrderOut]  # filled / cancelled / expired, newest first
    open_trades: list[PaperTradeOut]
    closed_trades: list[PaperTradeOut]
    notes: list[str]
    generated_at: datetime


class PaperMethodOut(BaseModel):
    formulas: dict[str, str]
