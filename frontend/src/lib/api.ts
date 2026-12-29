// Typed client for the FastAPI backend. Types mirror backend/app/schemas.
// Money is Decimal on the server and arrives here as JSON numbers for display only.

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type ComponentHealth = {
  status: "ok" | "error";
  latency_ms: number | null;
  detail: Record<string, string | null>;
  error: string | null;
};

export type ReadinessResponse = {
  status: "ok" | "degraded";
  time: string;
  components: Record<string, ComponentHealth>;
};

export type DataSource = "bybit" | "delta_india";
export type SourceConfidence = "direct" | "high" | "medium";

export type Venue = {
  code: string;
  display_name: string;
  data_source: DataSource;
  data_source_label: string;
  source_confidence: SourceConfidence;
  is_proxy: boolean;
  option_underlyings: string[];
  evidence_doc: string;
  note: string;
};

// ------------------------------------------------------------------ market
export type SourceStatus = {
  source: DataSource;
  label: string;
  last_success: string | null;
  last_error: string | null;
  last_error_at: string | null;
  latency_ms: number | null;
  instruments: Record<string, number>;
  tickers: Record<string, number>;
};

export type MarketStatus = {
  generated_at: string | null;
  next_refresh_at: string | null;
  scan_interval_s: number;
  compute_ms: number | null;
  counts: Record<string, number>;
  quotes: number;
  matched_pairs: number;
  strategy_candidates: number;
  sources: SourceStatus[];
};

export type Expiry = {
  underlying: string;
  expiry_date: string;
  delta_india: boolean;
  bybit: boolean;
  delta_settlement: string | null;
  bybit_settlement: string | null;
};

// ------------------------------------------------------------------ cross scanner
export type Direction = "buy_delta" | "sell_delta";

export type CrossRow = {
  key: string;
  direction: Direction;
  asset: string;
  expiry_date: string;
  strike: number;
  option_type: "C" | "P";
  delta_bid: number | null;
  delta_ask: number | null;
  delta_bid_qty: number | null;
  delta_ask_qty: number | null;
  venue_bid: number | null;
  venue_ask: number | null;
  venue_bid_qty: number | null;
  venue_ask_qty: number | null;
  buy_on: string;
  sell_on: string;
  buy_price: number;
  sell_price: number;
  diff: number;
  diff_pct: number;
  trading_fees: number;
  settlement_fees: number;
  net: number;
  net_pct: number; // net / premium paid (ignores margin)
  margin_unit: number;
  capital_unit: number;
  roc_pct: number | null; // net / (premium + fees + short margin)
  days_to_settle: number;
  annualized_pct: number | null;
  max_qty: number | null;
  net_at_qty: number | null;
  iv_delta: number | null;
  iv_venue: number | null;
  iv_diff_pts: number | null;
  gap_hours: number;
  gap_risk_1sigma: number | null;
  edge_to_risk: number | null;
  flags: string[];
  live_for_s: number | null;
};

export type CrossResponse = {
  generated_at: string | null;
  venue_code: string;
  venue_name: string;
  venue_fees_verified: boolean;
  stats: {
    matched: number;
    opportunities: number;
    filtered: number;
    shown: number;
    best_net: number | null;
    best_net_key: string | null;
  };
  rows: CrossRow[];
} & PlanView;

/** What the caller's plan did to a scanner response (Free: delayed, BTC only). */
export type PlanView = { plan: Plan; delayed_s: number; locked_assets: string[] };

export type FeeBreakdown = {
  notional_fee: number;
  cap_fee: number;
  fee_before_gst: number;
  gst: number;
  total: number;
  capped: boolean;
};

export type Leg = {
  venue_code: string;
  venue_name: string;
  data_source: DataSource;
  symbol: string;
  strike: number;
  option_type: string;
  expiry: string;
  side: "buy" | "sell";
  ratio: number;
  price: number | null;
  qty_available: number | null;
  fee_index: number;
  trading_fee: FeeBreakdown;
  settlement_value_est: number;
  settlement_fee: FeeBreakdown;
  is_daily: boolean;
};

export type QuoteDetail = {
  venue_name: string;
  data_source: DataSource;
  symbol: string;
  expiry: string;
  bid: number | null;
  ask: number | null;
  bid_qty: number | null;
  ask_qty: number | null;
  mark: number | null;
  index: number | null;
  forward: number | null;
  lot_step: number;
  exch_mark_iv: number | null;
  exch_delta: number | null;
  model_t_years: number | null;
  model_forward: number | null;
  model_iv_bid: number | null;
  model_iv_ask: number | null;
  model_iv_mid: number | null;
  model_delta: number | null;
  model_gamma: number | null;
  model_vega: number | null;
  model_theta: number | null;
  quote_time: string;
};

export type BookLevel = { price: number; size: number };
export type Book = {
  venue_name: string;
  symbol: string;
  bids: BookLevel[];
  asks: BookLevel[];
  error: string | null;
};

export type CostLeg = {
  venue_code: string;
  venue_name: string;
  side: string;
  opening_fee: number;
  closing_fee: number;
  slippage: number;
  total: number;
};
/** Gross → opening fees, closing fees, slippage (both exchanges) → net P&L and net ROI, in USDT. */
export type CostSummary = {
  gross: number;
  opening_fees: number;
  closing_fees: number;
  slippage: number;
  total_costs: number;
  net: number;
  capital: number;
  roi_pct: number | null;
  legs: CostLeg[];
};
export type PairCosts = CostSummary & { qty: number; book_based: boolean; complete: boolean };
export type QtyProfit = {
  qty: number;
  net: number;
  slippage: number | null;
  total_costs: number | null;
  net_after_costs: number | null;
  roi_pct: number | null;
  complete: boolean;
};

export type CrossDetail = {
  row: CrossRow;
  legs: Leg[];
  delta_quote: QuoteDetail;
  venue_quote: QuoteDetail;
  books: Book[];
  profit_ladder: QtyProfit[];
  costs: PairCosts | null;
  formulas: Record<string, string>;
  notes: string[];
};

// ------------------------------------------------------------------ live order books
export type DepthLevel = { price: number; size: number; cum_size: number; notional: number; cum_notional: number };
export type BookStats = {
  best_bid: number | null;
  best_ask: number | null;
  mid: number | null;
  spread: number | null;
  spread_pct: number | null;
  bid_size: number;
  ask_size: number;
  bid_notional: number;
  ask_notional: number;
  bid_levels: number;
  ask_levels: number;
  imbalance: number | null;
};
export type VenueBook = {
  venue_code: string;
  venue_name: string;
  data_source: DataSource;
  source_confidence: SourceConfidence;
  symbol: string | null;
  listed: boolean;
  error: string | null;
  fetched_at: string | null;
  lot_step: number | null;
  min_qty: number | null;
  mark: number | null;
  index: number | null;
  expiry: string | null;
  bids: DepthLevel[];
  asks: DepthLevel[];
  stats: BookStats | null;
};
export type ContractBooks = {
  key: string;
  asset: string;
  expiry_date: string;
  strike: number;
  option_type: "C" | "P";
  books: VenueBook[];
  generated_at: string;
};
export type Contract = {
  key: string;
  strike: number;
  option_type: "C" | "P";
  delta_symbol: string | null;
  venue_symbol: string | null;
  delta_bid: number | null;
  delta_ask: number | null;
  venue_bid: number | null;
  venue_ask: number | null;
};

// ------------------------------------------------------------------ strategies
export type StrategyLegBrief = {
  venue_name: string;
  symbol: string;
  strike: number;
  option_type: string;
  side: "buy" | "sell";
  ratio: number;
  price: number | null;
  qty_available: number | null;
};

export type StrategyRow = {
  key: string;
  kind: string;
  asset: string;
  expiry_date: string;
  venues: string[];
  legs: StrategyLegBrief[];
  gross: number;
  trading_fees: number;
  settlement_fees: number;
  net: number;
  max_qty: number | null;
  net_at_qty: number | null;
  premium_outlay: number;
  days_to_expiry: number;
  soft: boolean;
  gap_hours: number;
  gap_risk_1sigma: number | null;
  description: string;
  notes: string[];
  annual_yield_pct: number | null;
};

export type StrategyResponse = {
  generated_at: string | null;
  venue_code: string;
  venue_name: string;
  counts: Record<string, number>;
  rows: StrategyRow[];
} & PlanView;

export type StrategyDetail = { row: StrategyRow; legs: Leg[]; formulas: Record<string, string> };

// ------------------------------------------------------------------ chain / smile / forwards
export type ChainSide = {
  symbol: string;
  bid: number | null;
  ask: number | null;
  bid_qty: number | null;
  ask_qty: number | null;
  mark: number | null;
  iv_bid: number | null;
  iv_ask: number | null;
  iv_mid: number | null;
  exch_iv: number | null;
  delta: number | null;
  gamma: number | null;
  vega: number | null;
  theta: number | null;
};

export type ChainResponse = {
  venue_name: string;
  data_source: DataSource;
  asset: string;
  expiry_date: string;
  settlement_time: string | null;
  index: number | null;
  forward: number | null;
  t_years: number | null;
  rows: { strike: number; call: ChainSide | null; put: ChainSide | null }[];
};

export type SmileSeries = {
  venue_name: string;
  data_source: DataSource;
  forward: number | null;
  points: { strike: number; iv_mid: number | null; iv_bid: number | null; iv_ask: number | null; option_type: string }[];
};

export type ForwardRow = {
  venue_name: string;
  data_source: DataSource;
  asset: string;
  expiry_date: string;
  best_bid: number | null;
  best_bid_strike: number | null;
  best_ask: number | null;
  best_ask_strike: number | null;
  mid: number | null;
  index: number | null;
  venue_forward: number | null;
  basis_vs_index_pct: number | null;
  annualized_basis_pct: number | null;
};

export type FeeProfile = {
  venue_code: string;
  label: string;
  taker_rate: number;
  maker_rate: number;
  premium_cap: number;
  delivery_rate: number;
  delivery_cap: number;
  daily_delivery_exempt: boolean;
  gst_rate: number;
  gst_included: boolean;
  verified: boolean;
  source: string;
  notes: string;
};

export type HistoryResponse = {
  key: string;
  points: { time: string; delta_bid: number | null; delta_ask: number | null; venue_bid: number | null; venue_ask: number | null }[];
};

// ------------------------------------------------------------------ persistence
export type SurvivalPoint = { t_s: number; share: number };
/** share is null when t is beyond the longest duration observed so far (unknown). */
export type SurvivalMark = { t_s: number; share: number | null };
export type GroupStats = { label: string; episodes: number; median_lower_s: number | null; survive_60s: number | null };

export type EpisodeRow = {
  pair_key: string;
  direction: Direction;
  buy_on: string;
  sell_on: string;
  asset: string;
  expiry_date: string;
  strike: number;
  option_type: string;
  first_seen: string;
  last_seen: string;
  ended_at: string | null;
  end_reason: string | null;
  scans: number;
  lower_s: number;
  upper_s: number | null;
  open_net: number;
  peak_net: number;
  last_net: number;
  peak_net_at_qty: number | null;
  open_max_qty: number | null;
  open_edge_to_risk: number | null;
  gap_hours: number;
};

export type PersistenceResponse = {
  venue_code: string;
  venue_name: string;
  window_hours: number;
  observed_hours: number;
  tracking_since: string | null;
  scan_interval_s: number;
  scans: number;
  data_gaps: number;
  live_definition: string;
  episodes: number;
  ended: number;
  censored: number;
  open_now: number;
  single_scan_share: number | null;
  episodes_per_hour: number | null;
  median_lower_s: number | null;
  p75_lower_s: number | null;
  p90_lower_s: number | null;
  max_lower_s: number | null;
  median_upper_s: number | null;
  mean_peak_net: number | null;
  survival: SurvivalMark[];
  curve: SurvivalPoint[];
  histogram: { from_s: number; to_s: number | null; count: number }[];
  by_asset: GroupStats[];
  by_peak: GroupStats[];
  open: EpisodeRow[];
  recent: EpisodeRow[];
};

// ------------------------------------------------------------------ fetching
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * fetch that waits and retries (up to twice) when the API answers 429. The server refuses
 * a rate-limited request before doing anything, so retrying a POST is safe.
 */
export async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    // credentials: the login session is an httpOnly cookie set by the API.
    const res = await fetch(`${API_BASE_URL}${path}`, { cache: "no-store", credentials: "include", ...init });
    if (res.status !== 429 || attempt >= 2) return res;
    const wait = Number(res.headers.get("Retry-After"));
    await sleep(Math.min(Math.max(Number.isFinite(wait) ? wait : 2, 1), 8) * 1000);
  }
}

export async function getJson<T>(path: string, okStatuses: number[] = [200]): Promise<T> {
  const res = await apiFetch(path);
  if (!okStatuses.includes(res.status)) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(`${path.split("?")[0]}: ${detail}`, res.status);
  }
  return (await res.json()) as T;
}

/** Build "/path?a=1&b=2", skipping empty / "ALL"-less undefined values. */
export function apiPath(path: string, params: Record<string, string | number | boolean | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `${path}?${s}` : path;
}

// /health/ready returns 503 with a body when a dependency is down - still parse it.
export const fetchReadiness = () => getJson<ReadinessResponse>("/health/ready", [200, 503]);
export const fetchVenues = () => getJson<Venue[]>("/api/v1/venues");

// ------------------------------------------------------------------ accounts & plans
export type Plan = "free" | "pro" | "elite";

export type Entitlements = {
  plan: Plan;
  scanner_delay_s: number;
  assets: string[] | null;
  order_books: boolean;
  alerts: boolean;
  max_alert_rules: number;
};

export type AccountUser = {
  id: string;
  email: string;
  created_at: string;
  is_admin: boolean;
  plan: Plan;
  plan_until: string | null;
  paper_account_id: string | null;
  telegram_linked: boolean;
};

export type Me = { user: AccountUser | null; entitlements: Entitlements; plans_enforced: boolean };
