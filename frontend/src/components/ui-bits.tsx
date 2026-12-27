"use client";

import { Badge } from "@/components/ui/badge";
import type { MarketStatus } from "@/lib/api";
import { FLAG_INFO, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="text-muted-foreground mt-0.5 text-sm">{subtitle}</p>}
      </div>
      {children && <div className="flex items-center gap-2">{children}</div>}
    </header>
  );
}

export function StatCard({
  label,
  value,
  sub,
  valueClass,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  valueClass?: string;
}) {
  return (
    <div className="bg-card rounded-lg border px-3 py-2.5">
      <div className="field-label">{label}</div>
      <div className={cn("mt-1 text-xl font-semibold", valueClass)}>{value}</div>
      {sub && <div className="text-muted-foreground mt-0.5 truncate text-[11px]">{sub}</div>}
    </div>
  );
}

export function Field({ label, htmlFor, children }: { label: string; htmlFor?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="field-label" htmlFor={htmlFor}>
        {label}
      </label>
      {children}
    </div>
  );
}

export function Select<T extends string>({
  id,
  value,
  onChange,
  options,
  className,
}: {
  id?: string;
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  className?: string;
}) {
  return (
    <select id={id} className={cn("control", className)} value={value} onChange={(e) => onChange(e.target.value as T)}>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function NumberInput({
  id,
  value,
  onChange,
  step = "any",
  className,
}: {
  id?: string;
  value: string;
  onChange: (v: string) => void;
  step?: string;
  className?: string;
}) {
  return (
    <input
      id={id}
      type="number"
      inputMode="decimal"
      min={0}
      step={step}
      className={cn("control w-24 tabular-nums", className)}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="text-muted-foreground flex h-8 cursor-pointer items-center gap-2 text-sm select-none">
      <input type="checkbox" className="accent-white" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

export function FlagBadges({ flags }: { flags: string[] }) {
  return (
    <span className="flex gap-1">
      {flags.map((f) => {
        const info = FLAG_INFO[f];
        return (
          <Badge key={f} variant={info?.tone === "destructive" ? "destructive" : info?.tone === "warning" ? "warning" : "secondary"} title={info?.help ?? f}>
            {info?.label ?? f}
          </Badge>
        );
      })}
    </span>
  );
}

export function ErrorBanner({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <div role="alert" className="border-destructive/50 bg-destructive/10 mb-3 rounded-md border px-3 py-2 text-sm">
      <span className="font-medium">Backend error:</span> {error}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="text-muted-foreground py-10 text-center text-sm">{children}</div>;
}

const SOURCE_LABEL: Record<string, string> = { delta_india: "Delta India", bybit: "Bybit" };

/** Per source x asset quote counts, plus feed freshness. */
export function SourceChips({ status, now, venueName }: { status: MarketStatus | null; now: number; venueName: string }) {
  if (!status) return null;
  const counts = Object.entries(status.counts).sort();
  return (
    <div className="mb-3 flex flex-wrap items-center gap-1.5 text-xs">
      {status.sources.map((s) => (
        <span key={s.source} className="bg-card flex items-center gap-1.5 rounded-full border px-2.5 py-1">
          <span
            aria-hidden
            className={cn("size-2 rounded-full", s.last_error && !s.last_success ? "bg-loss" : "bg-profit")}
          />
          <span className="font-medium">{s.source === "bybit" ? `${venueName} (Bybit data)` : s.label}</span>
          <span className="text-muted-foreground">
            {s.last_error && !s.last_success ? "down" : `updated ${timeAgo(s.last_success, now)}`}
            {s.latency_ms != null && ` · ${Math.round(s.latency_ms)} ms`}
          </span>
        </span>
      ))}
      {counts.map(([k, n]) => {
        const [src, asset] = k.split(":");
        return (
          <span key={k} className="text-muted-foreground rounded-full border px-2 py-1 tabular-nums">
            <span className={src === "bybit" ? "text-series-venue" : "text-series-delta"} aria-hidden>
              ●{" "}
            </span>
            {SOURCE_LABEL[src] ?? src} {asset}: <span className="text-foreground">{n}</span>
          </span>
        );
      })}
    </div>
  );
}
