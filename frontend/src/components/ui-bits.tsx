"use client";

import { AlertTriangle, ChevronDown, Info, Lightbulb, type LucideIcon } from "lucide-react";
import { useId } from "react";

import { parseUpgrade, UpgradeNotice } from "@/components/plan-bits";
import { Badge } from "@/components/ui/badge";
import type { CrossRow, MarketStatus } from "@/lib/api";
import { FLAG_INFO, timeAgo } from "@/lib/format";
import { feedErrorLabel, friendlyError } from "@/lib/friendly-error";
import { GLOSSARY } from "@/lib/glossary";
import { useLocalStorage } from "@/lib/use-local-storage";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------------ page header + help
export type PageHelp = {
  /** storage id, so a closed panel stays closed */
  id: string;
  steps: React.ReactNode[];
  tip?: React.ReactNode;
};

export function PageHeader({
  title,
  subtitle,
  icon: Icon,
  help,
  children,
}: {
  title: string;
  subtitle?: React.ReactNode;
  icon?: LucideIcon;
  help?: PageHelp;
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          {Icon && (
            <span className="bg-brand-soft text-brand mt-0.5 flex size-10 shrink-0 items-center justify-center rounded-xl">
              <Icon className="size-5" aria-hidden />
            </span>
          )}
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="text-muted-foreground mt-1 max-w-3xl text-sm leading-relaxed">{subtitle}</p>}
          </div>
        </div>
        {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
      </div>
      {help && <HelpPanel help={help} />}
    </header>
  );
}

/** "How to read this page": open on first visit, remembers when the user closes it. */
export function HelpPanel({ help }: { help: PageHelp }) {
  const [state, setState] = useLocalStorage<"open" | "closed">(`help:${help.id}`, "open");
  const open = state === "open";
  return (
    <div className="border-brand/25 bg-brand-soft/40 mt-4 rounded-xl border">
      <button
        type="button"
        onClick={() => setState(open ? "closed" : "open")}
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm font-medium"
      >
        <Lightbulb className="text-brand size-4" aria-hidden />
        How to read this page
        <ChevronDown className={cn("text-muted-foreground ml-auto size-4 transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div className="px-4 pb-4">
          <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {help.steps.map((s, i) => (
              <li key={i} className="flex gap-2.5 text-[13px] leading-snug">
                <span className="bg-brand/20 text-brand flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold">
                  {i + 1}
                </span>
                <span className="text-muted-foreground [&_b]:text-foreground [&_b]:font-medium">{s}</span>
              </li>
            ))}
          </ol>
          {help.tip && <p className="text-muted-foreground mt-3 border-t border-white/5 pt-3 text-xs">{help.tip}</p>}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ tooltips
/** Small (i) button with a plain-language explanation; works on hover and keyboard focus. */
export function InfoTip({ term, text, className }: { term?: string; text?: string; className?: string }) {
  const id = useId();
  const g = term ? GLOSSARY[term] : undefined;
  const body = text ?? g?.short;
  if (!body) return null;
  return (
    <span className={cn("group/tip relative inline-flex align-middle normal-case", className)}>
      <button
        type="button"
        aria-describedby={id}
        aria-label={g ? `What is ${g.term}?` : "More info"}
        className="text-muted-foreground/70 hover:text-foreground focus-visible:text-foreground inline-flex rounded-full"
        onClick={(e) => e.stopPropagation()}
      >
        <Info className="size-3.5" aria-hidden />
      </button>
      <span
        role="tooltip"
        id={id}
        className="bg-elevated text-foreground pointer-events-none hidden absolute top-full left-1/2 z-50 mt-1.5 w-64 -translate-x-1/2 rounded-lg border px-3 py-2 text-left text-xs leading-snug font-normal tracking-normal whitespace-normal opacity-0 shadow-xl transition-opacity group-focus-within/tip:block group-focus-within/tip:opacity-100 group-hover/tip:block group-hover/tip:opacity-100"
      >
        {g && <span className="mb-0.5 block font-semibold">{g.term}</span>}
        {body}
      </span>
    </span>
  );
}

/** Column header with an optional glossary tooltip. */
export function Th({
  children,
  term,
  text,
  className,
}: {
  children: React.ReactNode;
  term?: string;
  text?: string;
  className?: string;
}) {
  const right = className?.includes("text-right");
  return (
    <th className={className}>
      <span className={cn("inline-flex items-center gap-1", right && "flex-row-reverse")}>
        <span>{children}</span>
        {(term || text) && <InfoTip term={term} text={text} />}
      </span>
    </th>
  );
}

// ------------------------------------------------------------------ cards
export function StatCard({
  label,
  value,
  sub,
  valueClass,
  icon: Icon,
  term,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  valueClass?: string;
  icon?: LucideIcon;
  term?: string;
  tone?: "brand" | "profit" | "warn";
}) {
  return (
    <div className="surface relative overflow-hidden px-4 py-3">
      {tone && (
        <span
          aria-hidden
          className={cn(
            "absolute inset-x-0 top-0 h-0.5",
            tone === "brand" ? "bg-brand" : tone === "profit" ? "bg-profit" : "bg-warn",
          )}
        />
      )}
      <div className="flex items-center gap-1.5">
        {Icon && <Icon className="text-muted-foreground size-3.5" aria-hidden />}
        <span className="field-label">{label}</span>
        {term && <InfoTip term={term} />}
      </div>
      <div className={cn("mt-1.5 text-2xl font-semibold tracking-tight tabular-nums", valueClass)}>{value}</div>
      {sub && <div className="text-muted-foreground mt-0.5 line-clamp-2 text-xs">{sub}</div>}
    </div>
  );
}

/** Titled card section with an optional description and action (link/button) on the right. */
export function Section({
  title,
  description,
  action,
  icon: Icon,
  children,
  className,
  bodyClassName,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  action?: React.ReactNode;
  icon?: LucideIcon;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={cn("surface overflow-hidden", className)}>
      <div className="flex flex-wrap items-start justify-between gap-2 border-b px-4 py-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            {Icon && <Icon className="text-muted-foreground size-4" aria-hidden />}
            {title}
          </h2>
          {description && <p className="text-muted-foreground mt-0.5 text-xs">{description}</p>}
        </div>
        {action}
      </div>
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

// ------------------------------------------------------------------ form controls
export function Field({ label, htmlFor, term, children }: { label: string; htmlFor?: string; term?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="flex items-center gap-1">
        <label className="field-label" htmlFor={htmlFor}>
          {label}
        </label>
        {term && <InfoTip term={term} />}
      </span>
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
    <label className="text-muted-foreground hover:text-foreground flex h-9 cursor-pointer items-center gap-2 text-sm select-none">
      <span className="relative inline-flex">
        <input type="checkbox" className="peer sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
        <span className="bg-secondary peer-checked:bg-brand-strong peer-focus-visible:ring-brand/50 h-5 w-9 rounded-full border transition-colors peer-focus-visible:ring-2" />
        <span className="absolute top-0.5 left-0.5 size-4 rounded-full bg-white shadow transition-transform peer-checked:translate-x-4" />
      </span>
      {label}
    </label>
  );
}

/** Two-to-four option switch (view mode etc.). */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string; icon?: LucideIcon }[];
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="bg-muted inline-flex h-9 items-center rounded-lg border p-0.5">
      {options.map((o) => {
        const active = o.value === value;
        const Icon = o.icon;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(o.value)}
            className={cn(
              "inline-flex h-full items-center gap-1.5 rounded-md px-3 text-sm transition-colors",
              active ? "bg-secondary text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {Icon && <Icon className="size-3.5" aria-hidden />}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------ status bits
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

export type RiskLevel = "low" | "medium" | "high";

/** Settlement-gap risk of a cross row in three words (see GLOSSARY.risk_level). */
export function riskLevel(r: Pick<CrossRow, "edge_to_risk" | "gap_hours" | "flags">): RiskLevel {
  if (r.flags.includes("stale_quote") || r.flags.includes("wide_spread")) return "high";
  if (!r.gap_hours) return "low";
  if (r.edge_to_risk == null) return "medium";
  if (r.edge_to_risk >= 2) return "low";
  if (r.edge_to_risk >= 1) return "medium";
  return "high";
}

const RISK_STYLE: Record<RiskLevel, string> = {
  low: "bg-profit/12 text-profit border-profit/25",
  medium: "bg-warn/12 text-warn border-warn/25",
  high: "bg-loss/12 text-loss border-loss/25",
};

export function RiskBadge({ level }: { level: RiskLevel }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-medium capitalize", RISK_STYLE[level])}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {level}
    </span>
  );
}

export function ErrorBanner({ error }: { error: string | null }) {
  if (!error) return null;
  if (parseUpgrade(error)) return <UpgradeNotice raw={error} />;
  const f = friendlyError(error);
  return (
    <div role="alert" className="border-loss/40 bg-loss/10 mb-4 flex gap-3 rounded-xl border px-4 py-3 text-sm">
      <AlertTriangle className="text-loss mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0">
        <div className="font-medium">{f.title}</div>
        <div className="text-muted-foreground text-xs">{f.hint}</div>
        <details className="mt-1 text-xs">
          <summary className="text-muted-foreground hover:text-foreground cursor-pointer">Technical details</summary>
          <code className="mt-1 block font-mono break-all opacity-80">{f.raw}</code>
        </details>
      </div>
    </div>
  );
}

export function Empty({ children, icon: Icon }: { children: React.ReactNode; icon?: LucideIcon }) {
  return (
    <div className="text-muted-foreground flex flex-col items-center gap-2 px-4 py-10 text-center text-sm">
      {Icon && (
        <span className="bg-secondary flex size-10 items-center justify-center rounded-full">
          <Icon className="size-5" aria-hidden />
        </span>
      )}
      <div className="max-w-md">{children}</div>
    </div>
  );
}

/** Placeholder rows while a table loads. */
export function SkeletonRows({ rows = 6, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-2 p-4", className)} aria-hidden>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton h-7" style={{ opacity: 1 - i * 0.12 }} />
      ))}
    </div>
  );
}

/** Feed freshness per data source (asset counts live in the tooltip). */
export function SourceChips({ status, now, venueName }: { status: MarketStatus | null; now: number; venueName: string }) {
  if (!status) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
      {status.sources.map((s) => {
        const down = !!s.last_error && (!s.last_success || (s.last_error_at ?? "") > s.last_success);
        const counts = Object.entries(s.tickers)
          .map(([a, n]) => `${a} ${n}`)
          .join(" · ");
        return (
          <span
            key={s.source}
            title={`${counts}${s.last_error ? `\nLast error: ${s.last_error}` : ""}`}
            className="bg-card flex items-center gap-2 rounded-full border px-3 py-1.5"
          >
            <span
              aria-hidden
              className={cn("size-2 rounded-full", down ? "bg-loss" : "bg-profit shadow-[0_0_0_3px_rgba(83,197,86,0.15)]")}
            />
            <span className={s.source === "bybit" ? "text-series-venue" : "text-series-delta"} aria-hidden>
              ●
            </span>
            <span className="font-medium">{s.source === "bybit" ? `${venueName} (Bybit data)` : s.label}</span>
            <span className="text-muted-foreground">
              {down ? feedErrorLabel(s.last_error) : `updated ${timeAgo(s.last_success, now)}`}
            </span>
          </span>
        );
      })}
    </div>
  );
}
