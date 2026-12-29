"use client";

import { ChevronRight, Layers } from "lucide-react";
import { Fragment, useState } from "react";

import { PlanBanner } from "@/components/plan-bits";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, Field, InfoTip, PageHeader, Select, SkeletonRows, StatCard, Th, Toggle } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type StrategyDetail, type StrategyResponse, type StrategyRow } from "@/lib/api";
import { KIND_LABELS, dateLabel, num, pct, pnlClass, qty, shortVenue, signedUsd, usd, utcDateTime } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const KIND_HELP: Record<string, string> = {
  vertical_monotonic: "A lower-strike call must cost more than a higher-strike call (puts: the reverse). Buy the cheap one, sell the dear one.",
  vertical_bound: "A call/put spread can never be worth more than the distance between strikes.",
  butterfly: "Prices must be convex in strike: the middle option can't be dearer than the weighted wings.",
  box_long: "Call spread + put spread pays exactly the strike width at expiry. Gross > 0 = buying the box below width — compare the implied yield with your funding rate before calling it free money.",
  box_short: "Selling a box above its width = being paid to borrow. A true violation (margin not modelled).",
  calendar: "A longer-dated option should carry at least as much time value (price − intrinsic at its own forward) as the shorter one. Soft: the far leg stays open after the near expiry.",
  cross_synthetic: "Synthetic forward (K + C − P) bought on one venue below where it can be sold on the other. Legs settle at different times.",
};

export default function StrategiesPage() {
  const { venue } = useVenue();
  const [kind, setKind] = useState("ALL");
  const [source, setSource] = useState<"ALL" | "delta_india" | "bybit">("ALL");
  const [asset, setAsset] = useState("ALL");
  const [includeSoft, setIncludeSoft] = useState(true);
  const [netOnly, setNetOnly] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  const effAsset = asset !== "ALL" && !venue.assets.includes(asset) ? "ALL" : asset;
  const res = usePoll<StrategyResponse>(
    apiPath("/api/v1/scanner/strategies", {
      venue: venue.code,
      kind,
      source,
      asset: effAsset,
      include_soft: includeSoft,
      net_positive_only: netOnly,
      limit: 500,
    }),
    10_000,
  );
  const rows = res.data?.rows ?? [];
  const counts = res.data?.counts ?? {};
  const profitable = rows.filter((r) => r.net > 0).length;

  return (
    <div>
      <PageHeader
        icon={Layers}
        title="Strategy Scanner"
        subtitle="Finds combinations of options whose prices break a rule that must always hold — on one venue or across both — using executable prices and fees for every leg."
        help={{
          id: "strategies",
          steps: [
            <>Each row is a <b>combination of 2–4 options</b> (a spread, butterfly, box or synthetic forward) that is mispriced.</>,
            <><b>Legs</b> shows what to buy (green) and sell (red): strike, call/put and the executable price.</>,
            <><b>Net</b> is the gross mispricing minus all fees, per 1 unit. A <b>soft</b> badge means it relies on an assumption.</>,
            <>Box rows show an <b>annual yield</b>: their “profit” is usually an interest rate, so compare it with your funding cost.</>,
          ],
          tip: <>Click a row for the leg-by-leg fee breakdown and formulas. Hover the (i) next to a strategy count to learn what it means.</>,
        }}
      />
      <div className="surface mb-4 flex flex-wrap items-end gap-3 p-3">
        <Field label="Strategy" htmlFor="s-kind">
          <Select
            id="s-kind"
            value={kind}
            onChange={setKind}
            options={[{ value: "ALL", label: "All strategies" }, ...Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label }))]}
          />
        </Field>
        <Field label="Source" htmlFor="s-src">
          <Select
            id="s-src"
            value={source}
            onChange={setSource}
            options={[
              { value: "ALL", label: "All" },
              { value: "delta_india", label: "Delta Exchange India" },
              { value: "bybit", label: `${venue.name} (Bybit)` },
            ]}
          />
        </Field>
        <Field label="Asset" htmlFor="s-asset">
          <Select
            id="s-asset"
            value={effAsset}
            onChange={setAsset}
            options={[{ value: "ALL", label: "All" }, ...venue.assets.map((a) => ({ value: a, label: a }))]}
          />
        </Field>
        <Toggle label="Include soft bounds" checked={includeSoft} onChange={setIncludeSoft} />
        <Toggle label="Net > 0 only" checked={netOnly} onChange={setNetOnly} />
      </div>

      <div className="mb-4 grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard label="Candidates" tone="brand" value={rows.length} sub={`${profitable} profitable after fees`} />
        <StatCard label="Profitable after fees" value={profitable} valueClass={profitable ? "text-profit" : undefined} sub="net > 0 per unit" />
        <StatCard
          label="Best net"
          value={signedUsd(rows.length ? Math.max(...rows.map((r) => r.net)) : null)}
          valueClass={pnlClass(rows.length ? Math.max(...rows.map((r) => r.net)) : null)}
          sub="per unit, after fees"
        />
        <StatCard label="Soft (assumption-based)" value={rows.filter((r) => r.soft).length} sub="calendars, cross-venue legs" />
      </div>
      <div className="mb-4 flex flex-wrap gap-2">
        {Object.entries(KIND_LABELS).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setKind(kind === k ? "ALL" : k)}
            aria-pressed={kind === k}
            className={cn(
              "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs transition-colors",
              kind === k ? "border-brand/50 bg-brand-soft text-foreground" : "bg-card text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
            <span className="bg-secondary rounded-full px-1.5 tabular-nums">{counts[k] ?? 0}</span>
            <InfoTip text={KIND_HELP[k]} />
          </button>
        ))}
      </div>

      <ErrorBanner error={res.error} />
      <PlanBanner view={res.data} />
      {kind !== "ALL" && KIND_HELP[kind] && (
        <p className="border-brand/25 bg-brand-soft/40 text-muted-foreground mb-4 rounded-xl border px-4 py-2.5 text-sm">
          <b className="text-foreground">{KIND_LABELS[kind]}:</b> {KIND_HELP[kind]}
        </p>
      )}

      <div className={cn("surface overflow-auto", res.stale && "opacity-60")} style={{ maxHeight: "70vh" }}>
        <table className="data-table">
          <thead>
            <tr>
              <Th term="strategy_bound">Strategy</Th>
              <th>Asset · expiry</th>
              <th>Venue(s)</th>
              <th>Legs (buy / sell @ price)</th>
              <th className="text-right">Gross</th>
              <Th className="text-right" term="fees">Fees</Th>
              <Th className="text-right" term="net">Net</Th>
              <Th className="text-right" term="max_qty">Max qty</Th>
              <Th className="text-right" term="net_at_qty">Net @ qty</Th>
              <Th className="text-right" text="Boxes only: the implied annual lending (+) or borrowing (−) rate. Compare it with your funding cost.">Yield p.a.</Th>
              <th className="text-right">Days</th>
              <Th className="text-right" term="gap_risk">Gap risk 1σ</Th>
              <th aria-label="Expand" />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <Fragment key={r.key}>
                <tr
                  tabIndex={0}
                  className={cn("group cursor-pointer", open === r.key && "bg-brand-soft/40")}
                  aria-expanded={open === r.key}
                  onClick={() => setOpen(open === r.key ? null : r.key)}
                  onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setOpen(open === r.key ? null : r.key))}
                >
                  <td>
                    <span className="font-medium">{KIND_LABELS[r.kind] ?? r.kind}</span>
                    {r.soft && (
                      <Badge variant="warning" className="ml-1" title="Relies on an assumption (rates / open leg)">
                        soft
                      </Badge>
                    )}
                  </td>
                  <td>
                    {r.asset} <span className="text-muted-foreground">· {dateLabel(r.expiry_date)}</span>
                  </td>
                  <td>{r.venues.map(shortVenue).join(" + ")}</td>
                  <td title={r.description}>
                    <LegsBrief r={r} />
                  </td>
                  <td className={cn("text-right", pnlClass(r.gross))}>{signedUsd(r.gross)}</td>
                  <td className="text-muted-foreground text-right">{usd(r.trading_fees + r.settlement_fees)}</td>
                  <td className={cn("text-right font-semibold", pnlClass(r.net))}>{signedUsd(r.net)}</td>
                  <td className="text-right">{qty(r.max_qty)}</td>
                  <td className={cn("text-right", pnlClass(r.net_at_qty))}>{signedUsd(r.net_at_qty)}</td>
                  <td className="text-right">{r.annual_yield_pct != null ? pct(r.annual_yield_pct, 2, true) : "—"}</td>
                  <td className="text-right">{num(r.days_to_expiry, 1)}</td>
                  <td className="text-muted-foreground text-right">{r.gap_risk_1sigma ? usd(r.gap_risk_1sigma, 0) : "—"}</td>
                  <td className="w-8 text-right">
                    <ChevronRight
                      className={cn("text-muted-foreground inline size-4 transition-transform", open === r.key && "rotate-90")}
                      aria-hidden
                    />
                  </td>
                </tr>
                {open === r.key && (
                  <tr>
                    <td colSpan={13} className="bg-background/60 p-0 whitespace-normal">
                      <StrategyDetailView strategyKey={r.key} venueCode={venue.code} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
        {res.loading && <SkeletonRows rows={8} />}
        {!res.loading && rows.length === 0 && <Empty icon={Layers}>No mispriced combinations with these filters right now — prices are consistent.</Empty>}
      </div>
    </div>
  );
}

function LegsBrief({ r }: { r: StrategyRow }) {
  return (
    <span className="grid w-max grid-cols-2 gap-1">
      {r.legs.map((l, i) => (
        <span
          key={i}
          className={cn(
            "inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px]",
            l.side === "buy" ? "border-profit/25 bg-profit/10" : "border-loss/25 bg-loss/10",
          )}
          title={`${l.side === "buy" ? "Buy" : "Sell"} ${l.ratio !== 1 ? `${num(l.ratio, 3)} × ` : ""}${num(l.strike)} ${l.option_type === "C" ? "call" : "put"} on ${l.venue_name} at ${num(l.price)}`}
        >
          <span className={cn("font-semibold", l.side === "buy" ? "text-profit" : "text-loss")}>{l.side === "buy" ? "Buy" : "Sell"}</span>
          {l.ratio !== 1 && <span>{num(l.ratio, 3)}×</span>}
          <span>
            {num(l.strike)} {l.option_type === "C" ? "Call" : "Put"}
          </span>
          <span className="text-muted-foreground">@ {num(l.price)}</span>
        </span>
      ))}
    </span>
  );
}

function StrategyDetailView({ strategyKey, venueCode }: { strategyKey: string; venueCode: string }) {
  const d = usePoll<StrategyDetail>(apiPath("/api/v1/scanner/strategies/detail", { key: strategyKey, venue: venueCode }), 0);
  if (d.error) return <p className="text-loss p-3 text-xs">{d.error} (the opportunity may have closed since the last scan)</p>;
  if (!d.data || d.stale) return <p className="text-muted-foreground p-3 text-xs">Loading…</p>;
  const { row, legs, formulas } = d.data;
  return (
    <div className="space-y-3 p-4 text-xs">
      <p className="text-sm">{row.description}</p>
      {KIND_HELP[row.kind] && <p className="text-muted-foreground">{KIND_HELP[row.kind]}</p>}
      <table className="data-table">
        <thead>
          <tr>
            <th>Side</th>
            <th>Venue</th>
            <th>Symbol</th>
            <th>Settles</th>
            <th className="text-right">Ratio</th>
            <th className="text-right">Price</th>
            <th className="text-right">Size avail.</th>
            <th className="text-right">Trading fee</th>
            <th className="text-right">Settle value (est.)</th>
            <th className="text-right">Settle fee</th>
          </tr>
        </thead>
        <tbody>
          {legs.map((l) => (
            <tr key={l.symbol}>
              <td className={l.side === "buy" ? "text-profit" : "text-loss"}>{l.side.toUpperCase()}</td>
              <td>{l.venue_name}</td>
              <td className="font-mono">{l.symbol}</td>
              <td>{utcDateTime(l.expiry)}</td>
              <td className="text-right">{num(l.ratio, 4)}</td>
              <td className="text-right">{num(l.price)}</td>
              <td className="text-right">{qty(l.qty_available)}</td>
              <td className="text-right" title={`min(${num(l.trading_fee.notional_fee, 4)}, cap ${num(l.trading_fee.cap_fee, 4)}) + GST ${num(l.trading_fee.gst, 4)}`}>
                {usd(l.trading_fee.total, 4)}
                {l.trading_fee.capped && <span className="text-muted-foreground"> (cap)</span>}
              </td>
              <td className="text-right">{num(l.settlement_value_est)}</td>
              <td className="text-right">{usd(l.settlement_fee.total, 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="grid gap-1 font-mono tabular-nums">
        <div>
          gross {signedUsd(row.gross, 4)} − trading {usd(row.trading_fees, 4)} − settlement {usd(row.settlement_fees, 4)} ={" "}
          <b className={pnlClass(row.net)}>{signedUsd(row.net, 4)}</b> per unit · premium outlay {usd(row.premium_outlay)}
        </div>
        {Object.entries(formulas).map(([k, v]) => (
          <div key={k} className="text-muted-foreground">
            {k}: {v}
          </div>
        ))}
      </div>
      {row.notes.length > 0 && (
        <ul className="text-muted-foreground list-disc pl-5">
          {row.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
