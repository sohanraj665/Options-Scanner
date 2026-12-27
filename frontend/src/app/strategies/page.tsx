"use client";

import { Fragment, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, Field, PageHeader, Select, StatCard, Toggle } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type StrategyDetail, type StrategyResponse, type StrategyRow } from "@/lib/api";
import { KIND_LABELS, num, pct, pnlClass, qty, signedUsd, usd, utcDateTime } from "@/lib/format";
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
        title="Strategy Scanner"
        subtitle="No-arbitrage violations on executable prices (buy at ask, sell at bid), same-venue and cross-venue, with fees per leg"
      />
      <div className="bg-card mb-3 flex flex-wrap items-end gap-3 rounded-lg border p-3">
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

      <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-8">
        <StatCard label="Candidates" value={rows.length} sub={`${profitable} profitable after fees`} />
        {Object.entries(KIND_LABELS).map(([k, label]) => (
          <StatCard key={k} label={label} value={counts[k] ?? 0} />
        ))}
      </div>

      <ErrorBanner error={res.error} />
      {kind !== "ALL" && KIND_HELP[kind] && (
        <p className="bg-card text-muted-foreground mb-3 rounded-md border px-3 py-2 text-xs">{KIND_HELP[kind]}</p>
      )}

      <div className={cn("bg-card overflow-auto rounded-lg border", res.stale && "opacity-60")} style={{ maxHeight: "70vh" }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Strategy</th>
              <th>Asset</th>
              <th>Expiry</th>
              <th>Venue(s)</th>
              <th>Legs</th>
              <th className="text-right">Gross</th>
              <th className="text-right">Fees</th>
              <th className="text-right">Net</th>
              <th className="text-right">Max qty</th>
              <th className="text-right">Net @ qty</th>
              <th className="text-right" title="Box: implied annual lending (+) / borrowing (−) rate">Yield p.a.</th>
              <th className="text-right">Days</th>
              <th className="text-right">Gap risk 1σ</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <Fragment key={r.key}>
                <tr
                  tabIndex={0}
                  className="cursor-pointer"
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
                  <td>{r.asset}</td>
                  <td>{r.expiry_date}</td>
                  <td>{r.venues.join(" + ")}</td>
                  <td className="max-w-80 truncate" title={r.description}>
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
                </tr>
                {open === r.key && (
                  <tr>
                    <td colSpan={13} className="bg-background p-0 whitespace-normal">
                      <StrategyDetailView strategyKey={r.key} venueCode={venue.code} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
        {res.loading && <Empty>Loading…</Empty>}
        {!res.loading && rows.length === 0 && <Empty>No violations with these filters right now — markets are consistent.</Empty>}
      </div>
    </div>
  );
}

function LegsBrief({ r }: { r: StrategyRow }) {
  return (
    <span className="font-mono text-[11px]">
      {r.legs.map((l, i) => (
        <span key={i} className="mr-2">
          <span className={l.side === "buy" ? "text-profit" : "text-loss"}>{l.side === "buy" ? "B" : "S"}</span>
          {l.ratio !== 1 && `${num(l.ratio, 3)}×`}
          {l.option_type}
          {num(l.strike)}@{num(l.price)}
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
