// Display formatting only - never feed these strings back into calculations.

const nf = (min: number, max: number) =>
  new Intl.NumberFormat("en-US", { minimumFractionDigits: min, maximumFractionDigits: max });

const cache = new Map<string, Intl.NumberFormat>();
function fmtr(min: number, max: number) {
  const k = `${min}:${max}`;
  let f = cache.get(k);
  if (!f) {
    f = nf(min, max);
    cache.set(k, f);
  }
  return f;
}

export const DASH = "—";

/** Price-like number: adaptive decimals (big numbers 0-2 dp, small ones up to 4). */
export function num(v: number | null | undefined, dp?: number): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  if (dp !== undefined) return fmtr(dp, dp).format(v);
  const a = Math.abs(v);
  if (a >= 1000) return fmtr(0, 2).format(v);
  if (a >= 1) return fmtr(0, 3).format(v);
  return fmtr(0, 5).format(v);
}

export function usd(v: number | null | undefined, dp = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  return `$${fmtr(dp, dp).format(v)}`;
}

/** Signed USD: "+$1.23" / "−$1.23" so sign never depends on colour alone. */
export function signedUsd(v: number | null | undefined, dp = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  const s = fmtr(dp, dp).format(Math.abs(v));
  return v > 0 ? `+$${s}` : v < 0 ? `−$${s}` : `$${s}`;
}

export function pct(v: number | null | undefined, dp = 2, signed = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  const s = `${fmtr(dp, dp).format(Math.abs(v))}%`;
  if (!signed) return v < 0 ? `−${s}` : s;
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s;
}

/** IV fraction (0.6) -> "60.0%" */
export function iv(v: number | null | undefined, dp = 1): string {
  return v === null || v === undefined ? DASH : pct(v * 100, dp);
}

export function rate(v: number | null | undefined): string {
  if (v === null || v === undefined) return DASH;
  return `${fmtr(2, 4).format(v * 100)}%`;
}

export function qty(v: number | null | undefined): string {
  if (v === null || v === undefined) return DASH;
  return fmtr(0, 4).format(v);
}

/** Text class for a profit-like number. Pair with a sign so colour is never alone. */
export function pnlClass(v: number | null | undefined): string {
  if (v === null || v === undefined || v === 0) return "text-muted-foreground";
  return v > 0 ? "text-profit" : "text-loss";
}

/** 45 -> "45s", 190 -> "3m 10s", 7260 -> "2h 1m". */
export function dur(s: number | null | undefined): string {
  if (s === null || s === undefined || Number.isNaN(s)) return DASH;
  const t = Math.round(s);
  if (t < 60) return `${t}s`;
  if (t < 3600) return `${Math.floor(t / 60)}m${t % 60 ? ` ${t % 60}s` : ""}`;
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  return `${h}h${m ? ` ${m}m` : ""}`;
}

/** Time left as days: "32.9 days", "1.0 day", "20 h" (under a day). */
export function daysLeft(d: number | null | undefined): string {
  if (d === null || d === undefined || Number.isNaN(d)) return DASH;
  if (d < 1) return `${Math.max(0, Math.round(d * 24))} h`;
  return `${d.toFixed(1)} ${d < 1.05 ? "day" : "days"}`;
}

/** Countdown "32d 5h 10m" / "5h 10m" / "10m"; DASH when unknown. */
export function countdown(s: number | null | undefined): string {
  if (s === null || s === undefined || Number.isNaN(s)) return DASH;
  const t = Math.max(0, Math.floor(s / 60));
  const d = Math.floor(t / 1440);
  const h = Math.floor((t % 1440) / 60);
  const m = t % 60;
  return d ? `${d}d ${h}h ${m}m` : h ? `${h}h ${m}m` : `${m}m`;
}

/** Whole seconds from `now` until `iso` (>= 0), or null before the clock is known. */
export function secondsUntil(iso: string | null | undefined, now: number): number | null {
  if (!iso || !now) return null;
  return Math.max(0, Math.round((new Date(iso).getTime() - now) / 1000));
}

export function timeAgo(iso: string | null | undefined, now: number): string {
  if (!iso || !now) return DASH;
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  return `${Math.floor(s / 3600)}h ago`;
}

export function utcTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  return `${new Date(iso).toISOString().slice(11, 16)} UTC`;
}

export function utcDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso).toISOString();
  return `${d.slice(0, 10)} ${d.slice(11, 16)} UTC`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2027-03-26" -> "26 Mar 2027" (no timezone shift: the date is already UTC). */
export function dateLabel(d: string | null | undefined): string {
  if (!d) return DASH;
  const [y, m, day] = d.slice(0, 10).split("-");
  return `${Number(day)} ${MONTHS[Number(m) - 1] ?? m} ${y}`;
}

/** "BTC 50,000 Call" */
export function contractLabel(asset: string, strike: number, optionType: string): string {
  return `${asset} ${num(strike)} ${optionType === "C" ? "Call" : "Put"}`;
}

/** Pair key "BTC|2027-01-29|28000|P" -> "BTC 28,000 Put · 29 Jan 2027". */
export function pairKeyLabel(key: string | null | undefined): string | null {
  if (!key) return null;
  const [asset, date, strike, type] = key.split("|");
  if (!asset || !date || !strike || !type) return key.replaceAll("|", " · ");
  return `${contractLabel(asset, Number(strike), type)} · ${dateLabel(date)}`;
}

/** "Delta Exchange India" -> "Delta" for tight spaces. */
export function shortVenue(name: string): string {
  return name.replace("Delta Exchange India", "Delta");
}

export const KIND_LABELS: Record<string, string> = {
  vertical_monotonic: "Vertical (monotonicity)",
  vertical_bound: "Vertical (width bound)",
  butterfly: "Butterfly (convexity)",
  box_long: "Box long",
  box_short: "Box short",
  calendar: "Calendar",
  cross_synthetic: "Cross-venue synthetic",
};

export const FLAG_INFO: Record<string, { label: string; tone: "warning" | "secondary" | "destructive"; help: string }> = {
  settlement_gap: {
    label: "settle gap",
    tone: "warning",
    help: "Legs settle at different times (CoinSwitch / Shark / CoinDCX 08:00 UTC vs Delta 12:00/16:00 UTC); one leg is exposed in between.",
  },
  wide_spread: { label: "wide spread", tone: "secondary", help: "Bid/ask spread above 20% of mid on at least one leg." },
  stale_quote: { label: "stale", tone: "destructive", help: "A quote is older than the stale threshold." },
  below_lot_size: {
    label: "< lot",
    tone: "destructive",
    help: "Available size is smaller than the combined lot step, so the trade cannot be placed at this size.",
  },
  tiny_premium: { label: "tiny premium", tone: "secondary", help: "Buy price below $1; fees and tick size dominate." },
  fee_capped: { label: "fee capped", tone: "secondary", help: "Trading fee hit the premium cap (cheap option)." },
  daily_expiry: { label: "daily", tone: "secondary", help: "Daily expiry contract (no delivery fee on CoinSwitch / Shark / CoinDCX)." },
};
