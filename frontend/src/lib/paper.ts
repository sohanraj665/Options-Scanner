"use client";

// Paper trading client. Simulated trades only: the backend fills them at its own latest scan
// prices and never sends anything to a venue. Types mirror backend/app/schemas/paper.py.

import { useCallback, useEffect, useState } from "react";

import { ApiError, apiFetch, getJson } from "@/lib/api";
import type { CostSummary, Direction } from "@/lib/api";
import type { VenueCode } from "@/components/venue-context";

export type Fill = {
  price: number;
  qty: number;
  gross_usd: number;
  fee_usd: number;
  cash_usd: number;
  index: number;
};

export type PreviewLeg = {
  venue_code: string;
  venue_name: string;
  data_source: string;
  symbol: string;
  side: "long" | "short";
  expiry: string;
  entry: Fill;
  margin_usd: number;
  settle_est: Fill;
};

export type Preview = {
  key: string;
  direction: string;
  venue_code: string;
  qty: number;
  ok: boolean;
  error: string | null;
  qty_step: number | null;
  min_qty: number | null;
  max_qty: number | null;
  max_affordable_qty: number | null;
  legs: PreviewLeg[];
  expected_gross_unit: number | null;
  expected_net_unit: number | null;
  expected_net_usd: number | null;
  entry_cash_usdt: number | null;
  margin_usdt: number | null;
  required_usdt: number | null;
  available_usdt: number | null;
  expected_usdt: number | null;
  expected_return_pct: number | null;
  expected_annualized_pct: number | null;
  settles_at: string | null;
  days_to_settle: number | null;
  warnings: string[];
};

/** Single-leg order on one venue, priced against its live order book. */
export type OrderVenue = "delta_india" | "coinswitch" | "shark_exchange" | "coindcx";
export type OrderType = "market" | "limit";
export type SinglePreview = {
  key: string;
  order_type: OrderType;
  limit_price: number | null;
  /** Limit orders: false = the book cannot fill it now, so it would wait as a pending order. */
  fills_now: boolean | null;
  reserved_usdt: number | null;
  venue_code: OrderVenue;
  venue_name: string | null;
  data_source: string | null;
  source_confidence: string | null;
  margin_basis: string | null;
  index_price: number | null;
  position_value_usdt: number | null;
  exchange_margin_usdt: number | null;
  max_leverage: number | null;
  leverage: number | null;
  leverage_capped: boolean;
  wipeout_underlying: number | null;
  wipeout_distance_pct: number | null;
  max_loss_usdt: number | null;
  symbol: string | null;
  side: "buy" | "sell";
  qty: number;
  ok: boolean;
  error: string | null;
  qty_step: number | null;
  min_qty: number | null;
  book_max_qty: number | null;
  max_affordable_qty: number | null;
  book_time: string | null;
  best_price: number | null;
  avg_price: number | null;
  worst_price: number | null;
  levels_used: number | null;
  slippage_unit: number | null;
  slippage_usd: number | null;
  entry: Fill | null;
  margin_usdt: number | null;
  required_usdt: number | null;
  available_usdt: number | null;
  expected_usdt: number | null;
  expected_return_pct: number | null;
  expected_annualized_pct: number | null;
  settles_at: string | null;
  days_to_settle: number | null;
  warnings: string[];
};

export type OrderPlaced = { status: "filled" | "pending"; trade_id: number | null; order_id: number | null };

/** A limit order (pending, filled, cancelled or expired). */
export type PaperOrder = {
  id: number;
  created_at: string;
  status: "pending" | "filled" | "cancelled" | "expired";
  contract_key: string;
  venue_code: string;
  venue_name: string;
  data_source: string;
  symbol: string;
  side: "buy" | "sell";
  qty: number;
  limit_price: number;
  expiry: string;
  reserved_usdt: number;
  leverage: number | null;
  closed_at: string | null;
  trade_id: number | null;
  note: string | null;
  best_bid: number | null;
  best_ask: number | null;
};

/** Everything the account holds on one exchange. */
export type VenueSummary = {
  venue_code: string;
  venue_name: string;
  data_source: string;
  open_positions: number;
  long_qty: number;
  short_qty: number;
  margin_usdt: number;
  unrealized_usdt: number;
  realized_usdt: number;
  fees_usdt: number;
  pending_orders: number;
  reserved_usdt: number;
};

export type PaperLeg = {
  id: number;
  venue_code: string;
  venue_name: string;
  data_source: string;
  symbol: string;
  side: "long" | "short";
  qty: number;
  expiry: string;
  status: "open" | "closed" | "settled";
  entry_price: number;
  entry_fee_usd: number;
  entry_cash_usd: number;
  margin_usdt: number;
  exit_at: string | null;
  exit_price: number | null;
  exit_fee_usd: number | null;
  exit_cash_usd: number | null;
  settle_method: string | null;
  now_price: number | null;
  now_cash_usd: number | null;
  now_basis: "executable" | "mark" | "intrinsic" | "none" | null;
  entry_slippage_usd: number;
  exit_slippage_usd: number | null;
  leverage: number | null;
  now_fee_usd: number | null;
  expiry_value: number | null;
  expiry_fee_usd: number | null;
  expiry_cash_usd: number | null;
};

export type PaperTrade = {
  id: number;
  opened_at: string;
  closed_at: string | null;
  status: "open" | "closed";
  close_reason: "manual" | "settled" | "mixed" | null;
  venue_code: string;
  venue_name: string;
  pair_key: string;
  direction: Direction;
  asset: string;
  expiry_date: string;
  strike: number;
  option_type: string;
  qty: number;
  buy_on: string;
  sell_on: string;
  kind: "pair" | "single";
  expected_net_unit: number | null;
  expected_net_usd: number | null;
  expected_usdt: number;
  gap_hours: number;
  gap_risk_1sigma: number | null;
  pnl_usdt: number | null;
  capital_usdt: number;
  return_pct: number | null;
  expected_return_pct: number | null;
  can_close: boolean;
  close_blocker: string | null;
  next_settlement: string | null;
  final_settlement: string;
  days_left: number | null;
  held_days: number;
  expected_annualized_pct: number | null;
  costs: CostSummary | null;
  costs_if_closed_now: CostSummary | null;
  costs_if_held: CostSummary | null;
  legs: PaperLeg[];
};

export type PaperStats = {
  trades: number;
  open: number;
  closed: number;
  winners: number;
  losers: number;
  win_rate: number | null;
  realized_usdt: number;
  capital_closed_usdt: number;
  return_on_capital_pct: number | null;
  expected_usd_closed: number;
  realized_pairs_usdt: number;
  unrealized_usdt: number;
  fees_usd: number;
  costs_closed: CostSummary | null;
};

export type PaperAccount = {
  id: string;
  created_at: string;
  reset_at: string;
  resets: number;
  starting_usdt: number;
  cash_usdt: number;
  margin_usdt: number;
  reserved_usdt: number;
  available_usdt: number;
  open_value_usdt: number;
  equity_usdt: number;
  pnl_usdt: number;
  pnl_pct: number;
  stats: PaperStats;
  open_trades: PaperTrade[];
  closed_trades: PaperTrade[];
  venues: VenueSummary[];
  pending_orders: PaperOrder[];
  recent_orders: PaperOrder[];
  notes: string[];
  generated_at: string;
};

export type OpenTradeBody = { key: string; direction: Direction; venue: VenueCode; qty: string };

export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const b = await res.json();
      if (typeof b?.detail === "string") detail = b.detail;
      else if (Array.isArray(b?.detail)) detail = b.detail.map((d: { msg?: string }) => d.msg).join("; ");
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, res.status);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const PAPER_STORAGE_KEY = "paper_account_id";
const STORAGE_KEY = PAPER_STORAGE_KEY;

// One lookup/creation at a time per page: the paper page and the trade panel can mount
// together, and without this a first visit could create two accounts.
let pendingAccount: Promise<string> | null = null;

function ensureAccount(): Promise<string> {
  pendingAccount ??= resolveAccount().finally(() => {
    pendingAccount = null;
  });
  return pendingAccount;
}

async function resolveAccount(): Promise<string> {
  const saved = window.localStorage.getItem(STORAGE_KEY);
  if (saved) {
    try {
      await getJson(`/api/v1/paper/accounts/${saved}`);
      return saved;
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
    }
  }
  const { id } = await postJson<{ id: string }>("/api/v1/paper/accounts");
  window.localStorage.setItem(STORAGE_KEY, id);
  return id;
}

/** This browser's anonymous paper account id (created on first use, kept in localStorage). */
export function usePaperAccountId() {
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    ensureAccount()
      .then((v) => alive && setId(v))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [attempt]);
  const retry = useCallback(() => {
    setError(null);
    setAttempt((n) => n + 1);
  }, []);
  return { id, error, retry };
}

/** "5,000.00 USDT". */
const usdtFmt = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export function usdt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v < 0 ? "−" : ""}${usdtFmt.format(Math.abs(v))} USDT`;
}
export function signedUsdt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${usdtFmt.format(Math.abs(v))} USDT`;
}

export const SETTLE_METHOD_LABEL: Record<string, string> = {
  official: "official settlement price",
  index_twap: "est. 30-min index average",
  index_last: "est. last index before expiry",
};
