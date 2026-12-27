"use client";

// Paper trading client. Simulated trades only: the backend fills them at its own latest scan
// prices and never sends anything to a venue. Types mirror backend/app/schemas/paper.py.

import { useCallback, useEffect, useState } from "react";

import { ApiError, apiFetch, getJson } from "@/lib/api";
import type { Direction } from "@/lib/api";
import type { VenueCode } from "@/components/venue-context";

export type FxRate = {
  venue_code: string;
  venue_name: string;
  pair: string;
  bid: number;
  ask: number;
  mid: number;
  kind: "fixed" | "live" | "proxy";
  source: string;
  as_of: string | null;
  note: string;
};

export type FxStatus = { rates: FxRate[]; usdt_inr_error: string | null; usdt_inr_checked_at: string | null };

export type Fill = {
  price: number;
  qty: number;
  gross_usd: number;
  fee_usd: number;
  cash_usd: number;
  fx: number;
  cash_inr: number;
  index: number;
};

export type PreviewLeg = {
  venue_code: string;
  venue_name: string;
  data_source: string;
  symbol: string;
  side: "long" | "short";
  expiry: string;
  fx_kind: string;
  entry: Fill;
  margin_usd: number;
  margin_inr: number;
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
  entry_cash_inr: number | null;
  margin_inr: number | null;
  required_inr: number | null;
  available_inr: number | null;
  expected_inr: number | null;
  warnings: string[];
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
  fx_kind: string;
  entry_price: number;
  entry_fee_usd: number;
  entry_cash_usd: number;
  entry_fx: number;
  entry_cash_inr: number;
  margin_inr: number;
  exit_at: string | null;
  exit_price: number | null;
  exit_fee_usd: number | null;
  exit_cash_usd: number | null;
  exit_fx: number | null;
  exit_cash_inr: number | null;
  settle_method: string | null;
  now_price: number | null;
  now_cash_usd: number | null;
  now_cash_inr: number | null;
  now_basis: "executable" | "mark" | "intrinsic" | "none" | null;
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
  expected_net_unit: number;
  expected_net_usd: number;
  expected_inr: number;
  gap_hours: number;
  gap_risk_1sigma: number | null;
  pnl_usd: number | null;
  pnl_inr: number | null;
  capital_inr: number;
  return_pct: number | null;
  expected_return_pct: number | null;
  can_close: boolean;
  close_blocker: string | null;
  next_settlement: string | null;
  legs: PaperLeg[];
};

export type PaperStats = {
  trades: number;
  open: number;
  closed: number;
  winners: number;
  losers: number;
  win_rate: number | null;
  realized_inr: number;
  realized_usd: number;
  capital_closed_inr: number;
  return_on_capital_pct: number | null;
  expected_usd_closed: number;
  unrealized_inr: number;
  fees_usd: number;
};

export type PaperAccount = {
  id: string;
  created_at: string;
  reset_at: string;
  resets: number;
  starting_inr: number;
  cash_inr: number;
  margin_inr: number;
  available_inr: number;
  open_value_inr: number;
  equity_inr: number;
  pnl_inr: number;
  pnl_pct: number;
  margin_rate: number;
  fx: FxStatus;
  stats: PaperStats;
  open_trades: PaperTrade[];
  closed_trades: PaperTrade[];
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

const STORAGE_KEY = "paper_account_id";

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

/** "₹2,00,000.00" in the Indian digit grouping. */
const inrFmt = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export function inr(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v < 0 ? "−" : ""}₹${inrFmt.format(Math.abs(v))}`;
}
export function signedInr(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${inrFmt.format(Math.abs(v))}`;
}

export const FX_KIND_LABEL: Record<string, string> = { fixed: "fixed", live: "live", proxy: "proxy" };
export const SETTLE_METHOD_LABEL: Record<string, string> = {
  official: "official settlement price",
  index_twap: "est. 30-min index average",
  index_last: "est. last index before expiry",
};
