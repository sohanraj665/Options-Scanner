"""Response schemas for market, scanner, chain and fee endpoints.

Money is Decimal internally; it is serialised to JSON numbers for display only.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, PlainSerializer

Num = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
OptNum = Annotated[
    Decimal | None,
    PlainSerializer(lambda v: float(v) if v is not None else None, return_type=float | None,
                    when_used="json"),
]


# ---------------------------------------------------------------- market status
class SourceStatusOut(BaseModel):
    source: str
    label: str
    last_success: datetime | None
    last_error: str | None
    last_error_at: datetime | None
    latency_ms: float | None
    instruments: dict[str, int]
    tickers: dict[str, int]


class MarketStatusOut(BaseModel):
    generated_at: datetime | None
    next_refresh_at: datetime | None
    scan_interval_s: float
    compute_ms: float | None
    counts: dict[str, int]
    quotes: int
    matched_pairs: int
    strategy_candidates: int
    sources: list[SourceStatusOut]


class ExpiryOut(BaseModel):
    underlying: str
    expiry_date: str
    delta_india: bool
    bybit: bool
    delta_settlement: datetime | None
    bybit_settlement: datetime | None


# ---------------------------------------------------------------- cross scanner
class CrossRow(BaseModel):
    key: str
    direction: Literal["buy_delta", "sell_delta"]
    asset: str
    expiry_date: str
    strike: Num
    option_type: str
    delta_bid: OptNum
    delta_ask: OptNum
    delta_bid_qty: OptNum
    delta_ask_qty: OptNum
    venue_bid: OptNum
    venue_ask: OptNum
    venue_bid_qty: OptNum
    venue_ask_qty: OptNum
    buy_on: str
    sell_on: str
    buy_price: Num
    sell_price: Num
    diff: Num
    diff_pct: float
    trading_fees: Num
    settlement_fees: Num
    net: Num
    net_pct: float  # net / premium paid on the long leg x 100 (ignores margin)
    margin_unit: Num  # short-leg margin per unit (exchange formula)
    capital_unit: Num  # premium paid + trading fees + short margin, per unit
    roc_pct: float | None  # return on capital: net / capital_unit x 100
    days_to_settle: float  # until the later leg settles
    annualized_pct: float | None  # roc_pct x 365 / days (simple)
    max_qty: OptNum
    net_at_qty: OptNum
    iv_delta: float | None
    iv_venue: float | None
    iv_diff_pts: float | None
    gap_hours: float
    gap_risk_1sigma: float | None
    edge_to_risk: float | None
    flags: list[str]
    live_for_s: float | None = None  # how long this opportunity has been continuously live (scan resolution)


class CrossStats(BaseModel):
    matched: int
    opportunities: int  # pairs with a positive gross diff in at least one direction
    filtered: int  # rows passing all filters, before `limit`
    shown: int
    best_net: OptNum
    best_net_key: str | None


class CrossResponse(BaseModel):
    generated_at: datetime | None
    venue_code: str
    venue_name: str
    venue_fees_verified: bool
    stats: CrossStats
    rows: list[CrossRow]
    # plan limits (free: delayed and BTC only)
    plan: str = "pro"
    delayed_s: float = 0.0
    locked_assets: list[str] = []


class FeeBreakdownOut(BaseModel):
    notional_fee: Num
    cap_fee: Num
    fee_before_gst: Num
    gst: Num
    total: Num
    capped: bool


class LegOut(BaseModel):
    venue_code: str
    venue_name: str
    data_source: str
    symbol: str
    strike: Num
    option_type: str
    expiry: datetime
    side: Literal["buy", "sell"]
    ratio: Num
    price: OptNum
    qty_available: OptNum
    fee_index: Num
    trading_fee: FeeBreakdownOut
    settlement_value_est: Num
    settlement_fee: FeeBreakdownOut
    is_daily: bool


class QuoteDetail(BaseModel):
    venue_name: str
    data_source: str
    symbol: str
    expiry: datetime
    bid: OptNum
    ask: OptNum
    bid_qty: OptNum
    ask_qty: OptNum
    mark: OptNum
    index: OptNum
    forward: OptNum
    lot_step: Num
    exch_mark_iv: OptNum
    exch_delta: OptNum
    model_t_years: float | None
    model_forward: float | None
    model_iv_bid: float | None
    model_iv_ask: float | None
    model_iv_mid: float | None
    model_delta: float | None
    model_gamma: float | None
    model_vega: float | None
    model_theta: float | None
    quote_time: datetime


class BookLevelOut(BaseModel):
    price: Num
    size: Num


class BookOut(BaseModel):
    venue_name: str
    symbol: str
    bids: list[BookLevelOut]
    asks: list[BookLevelOut]
    error: str | None = None


class CostLegOut(BaseModel):
    venue_code: str
    venue_name: str
    side: str  # buy | sell
    opening_fee: Num
    closing_fee: Num
    slippage: Num
    total: Num


class CostSummaryOut(BaseModel):
    """All-in costs and net ROI (USDT). gross = result at best prices with no fees; net = gross - costs."""

    gross: Num
    opening_fees: Num
    closing_fees: Num
    slippage: Num
    total_costs: Num
    net: Num
    capital: Num
    roi_pct: float | None
    legs: list[CostLegOut]


class PairCostsOut(CostSummaryOut):
    qty: Num
    book_based: bool  # slippage from the live order books (else best price assumed)
    complete: bool  # False: the books do not hold the whole quantity


class QtyProfit(BaseModel):
    qty: Num
    net: Num  # fees only, best price for the whole quantity
    slippage: OptNum = None  # from the live books
    total_costs: OptNum = None
    net_after_costs: OptNum = None
    roi_pct: float | None = None
    complete: bool = True


class CrossDetail(BaseModel):
    row: CrossRow
    legs: list[LegOut]
    delta_quote: QuoteDetail
    venue_quote: QuoteDetail
    books: list[BookOut]
    profit_ladder: list[QtyProfit]
    costs: PairCostsOut | None = None  # all-in costs at max_qty (or one lot step)
    formulas: dict[str, str]
    notes: list[str]


# ---------------------------------------------------------------- strategies
class StrategyLegBrief(BaseModel):
    venue_name: str
    symbol: str
    strike: Num
    option_type: str
    side: Literal["buy", "sell"]
    ratio: Num
    price: OptNum
    qty_available: OptNum


class StrategyRow(BaseModel):
    key: str
    kind: str
    asset: str
    expiry_date: str
    venues: list[str]
    legs: list[StrategyLegBrief]
    gross: Num
    trading_fees: Num
    settlement_fees: Num
    net: Num
    max_qty: OptNum
    net_at_qty: OptNum
    premium_outlay: Num
    days_to_expiry: float
    soft: bool
    gap_hours: float
    gap_risk_1sigma: float | None
    description: str
    notes: list[str]
    annual_yield_pct: float | None = None


class StrategyResponse(BaseModel):
    generated_at: datetime | None
    venue_code: str
    venue_name: str
    counts: dict[str, int]
    rows: list[StrategyRow]
    plan: str = "pro"
    delayed_s: float = 0.0
    locked_assets: list[str] = []


class StrategyDetail(BaseModel):
    row: StrategyRow
    legs: list[LegOut]
    formulas: dict[str, str]


# ---------------------------------------------------------------- chain / smile / forwards
class ChainSide(BaseModel):
    symbol: str
    bid: OptNum
    ask: OptNum
    bid_qty: OptNum
    ask_qty: OptNum
    mark: OptNum
    iv_bid: float | None
    iv_ask: float | None
    iv_mid: float | None
    exch_iv: OptNum
    delta: float | None
    gamma: float | None
    vega: float | None
    theta: float | None


class ChainRow(BaseModel):
    strike: Num
    call: ChainSide | None
    put: ChainSide | None


class ChainResponse(BaseModel):
    venue_name: str
    data_source: str
    asset: str
    expiry_date: str
    settlement_time: datetime | None
    index: OptNum
    forward: OptNum
    t_years: float | None
    rows: list[ChainRow]


class SmilePoint(BaseModel):
    strike: float
    iv_mid: float | None
    iv_bid: float | None
    iv_ask: float | None
    option_type: str


class SmileSeries(BaseModel):
    venue_name: str
    data_source: str
    forward: float | None
    points: list[SmilePoint]


class ForwardRow(BaseModel):
    venue_name: str
    data_source: str
    asset: str
    expiry_date: str
    best_bid: OptNum
    best_bid_strike: OptNum
    best_ask: OptNum
    best_ask_strike: OptNum
    mid: OptNum
    index: OptNum
    venue_forward: OptNum
    basis_vs_index_pct: float | None
    annualized_basis_pct: float | None


class FeeProfileOut(BaseModel):
    venue_code: str
    label: str
    taker_rate: Num
    maker_rate: Num
    premium_cap: Num
    delivery_rate: Num
    delivery_cap: Num
    daily_delivery_exempt: bool
    gst_rate: Num
    gst_included: bool
    verified: bool
    source: str
    notes: str


# ---------------------------------------------------------------- persistence
class SurvivalPoint(BaseModel):
    t_s: float
    share: float | None  # estimated share lasting longer than t_s; None = beyond what we have observed


class HistBucket(BaseModel):
    from_s: float
    to_s: float | None
    count: int


class GroupStatsOut(BaseModel):
    label: str
    episodes: int
    median_lower_s: float | None
    survive_60s: float | None


class EpisodeOut(BaseModel):
    pair_key: str
    direction: str
    buy_on: str
    sell_on: str
    asset: str
    expiry_date: str
    strike: Num
    option_type: str
    first_seen: datetime
    last_seen: datetime
    ended_at: datetime | None
    end_reason: str | None
    scans: int
    lower_s: float
    upper_s: float | None
    open_net: Num
    peak_net: Num
    last_net: Num
    peak_net_at_qty: OptNum
    open_max_qty: OptNum
    open_edge_to_risk: float | None
    gap_hours: float


class PersistenceResponse(BaseModel):
    venue_code: str
    venue_name: str
    window_hours: float
    observed_hours: float
    tracking_since: datetime | None
    scan_interval_s: float
    scans: int
    data_gaps: int
    live_definition: str
    episodes: int
    ended: int
    censored: int
    open_now: int
    single_scan_share: float | None
    episodes_per_hour: float | None
    median_lower_s: float | None
    p75_lower_s: float | None
    p90_lower_s: float | None
    max_lower_s: float | None
    median_upper_s: float | None
    mean_peak_net: OptNum
    survival: list[SurvivalPoint]
    curve: list[SurvivalPoint]
    histogram: list[HistBucket]
    by_asset: list[GroupStatsOut]
    by_peak: list[GroupStatsOut]
    open: list[EpisodeOut]
    recent: list[EpisodeOut]


class HistoryPoint(BaseModel):
    time: datetime
    delta_bid: OptNum
    delta_ask: OptNum
    venue_bid: OptNum
    venue_ask: OptNum


class HistoryResponse(BaseModel):
    key: str
    points: list[HistoryPoint]
