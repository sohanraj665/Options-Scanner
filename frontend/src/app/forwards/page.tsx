"use client";

import { LineChart } from "lucide-react";
import { useMemo, useState } from "react";
import type { Data, Layout } from "plotly.js-dist-min";

import { CHART, PlotlyChart } from "@/components/charts/plotly-chart";
import { Empty, ErrorBanner, Field, PageHeader, Select } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type ForwardRow } from "@/lib/api";
import { num, pct, signedUsd } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

export default function ForwardsPage() {
  const { venue } = useVenue();
  const [asset, setAsset] = useState("BTC");
  const effAsset = venue.assets.includes(asset) ? asset : "BTC";
  const res = usePoll<ForwardRow[]>(apiPath("/api/v1/forwards", { asset: effAsset, venue: venue.code }), 10_000);
  const rows = useMemo(() => res.data ?? [], [res.data]);

  // pair rows by expiry for the cross-venue column
  const byExpiry = useMemo(() => {
    const m = new Map<string, { delta?: ForwardRow; venue?: ForwardRow }>();
    for (const r of rows) {
      const e = m.get(r.expiry_date) ?? {};
      if (r.data_source === "delta_india") e.delta = r;
      else e.venue = r;
      m.set(r.expiry_date, e);
    }
    return [...m.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [rows]);

  const chartData = useMemo<Data[]>(() => {
    const mk = (src: "delta_india" | "bybit", name: string, color: string): Data => {
      const pts = rows.filter((r) => r.data_source === src && r.annualized_basis_pct != null);
      return {
        type: "scatter",
        mode: "lines+markers",
        name,
        x: pts.map((r) => r.expiry_date),
        y: pts.map((r) => r.annualized_basis_pct as number),
        hovertemplate: "%{y:.2f}% p.a.<extra>%{fullData.name}</extra>",
        line: { color, width: 2 },
        marker: { color, size: 8, line: { color: CHART.surface, width: 2 } },
      };
    };
    return [mk("delta_india", "Delta Exchange India", CHART.delta), mk("bybit", `${venue.name} (Bybit)`, CHART.venue)];
  }, [rows, venue.name]);

  const layout = useMemo<Partial<Layout>>(
    () => ({
      xaxis: { title: { text: "Expiry" }, type: "category" },
      yaxis: { title: { text: "Annualized basis vs spot index" }, ticksuffix: "%" },
    }),
    [],
  );

  return (
    <div>
      <PageHeader
        icon={LineChart}
        help={{
          id: "forwards",
          steps: [
            <>Buying a call and selling a put at the same strike behaves like owning the asset at expiry: that is a <b>synthetic forward</b>.</>,
            <>Its price (strike + call − put) tells you where the market expects the asset to settle.</>,
            <><b>Basis</b> is that forward minus today&apos;s index price. Annualised, it is the market&apos;s funding rate.</>,
            <>If the two venues&apos; forwards disagree by more than fees, there is a forward-level arbitrage.</>,
          ],
        }}
        title="Synthetic Forwards"
        subtitle="Forward implied by put-call parity: F = K + C − P, using executable prices (buy F: K + C.ask − P.bid · sell F: K + C.bid − P.ask)"
      />
      <div className="surface mb-4 flex flex-wrap items-end gap-3 p-3">
        <Field label="Asset" htmlFor="fw-asset">
          <Select id="fw-asset" value={effAsset} onChange={setAsset} options={venue.assets.map((a) => ({ value: a, label: a }))} />
        </Field>
      </div>
      <ErrorBanner error={res.error} />

      <section className="surface mb-4  p-3">
        <h2 className="mb-1 text-sm font-semibold">Basis term structure — {effAsset}</h2>
        {rows.length ? (
          <PlotlyChart data={chartData} layout={layout} height={300} ariaLabel={`Annualized forward basis by expiry for ${effAsset}`} />
        ) : (
          <Empty>{res.loading ? "Loading…" : "No forwards"}</Empty>
        )}
        <p className="text-muted-foreground text-[11px]">
          Annualized basis = (synthetic mid / spot index − 1) × 365 / days. Very short expiries are left out (noise dominates).
        </p>
      </section>

      <div className={cn("surface overflow-auto", res.stale && "opacity-60")}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Expiry</th>
              <th>Venue</th>
              <th className="text-right" title="Best price you can SELL the synthetic at (strike used)">Sell F @ (K)</th>
              <th className="text-right" title="Best price you can BUY the synthetic at (strike used)">Buy F @ (K)</th>
              <th className="text-right">Mid</th>
              <th className="text-right">Spot index</th>
              <th className="text-right">Venue forward</th>
              <th className="text-right">Basis</th>
              <th className="text-right">Ann. basis</th>
              <th className="text-right" title="Sell on one venue − buy on the other, best direction (before fees)">Cross-venue edge</th>
            </tr>
          </thead>
          <tbody>
            {byExpiry.map(([exp, pair]) => {
              const a = pair.delta;
              const b = pair.venue;
              let edge: number | null = null;
              if (a?.best_bid != null && b?.best_ask != null) edge = a.best_bid - b.best_ask;
              if (b?.best_bid != null && a?.best_ask != null) edge = Math.max(edge ?? -Infinity, b.best_bid - a.best_ask);
              return [a, b].filter(Boolean).map((r, i) => (
                <tr key={`${exp}-${r!.data_source}`}>
                  {i === 0 && <td rowSpan={[a, b].filter(Boolean).length}>{exp}</td>}
                  <td>
                    <span className={r!.data_source === "delta_india" ? "text-series-delta" : "text-series-venue"}>●</span> {r!.venue_name}
                  </td>
                  <td className="text-right">
                    {num(r!.best_bid)} <span className="text-muted-foreground">({num(r!.best_bid_strike)})</span>
                  </td>
                  <td className="text-right">
                    {num(r!.best_ask)} <span className="text-muted-foreground">({num(r!.best_ask_strike)})</span>
                  </td>
                  <td className="text-right">{num(r!.mid)}</td>
                  <td className="text-right">{num(r!.index)}</td>
                  <td className="text-right">{num(r!.venue_forward)}</td>
                  <td className="text-right">{pct(r!.basis_vs_index_pct, 3, true)}</td>
                  <td className="text-right">{pct(r!.annualized_basis_pct, 2, true)}</td>
                  {i === 0 && (
                    <td rowSpan={[a, b].filter(Boolean).length} className={cn("text-right", edge != null && edge > 0 ? "text-profit" : "text-muted-foreground")}>
                      {edge != null && Number.isFinite(edge) ? signedUsd(edge) : "—"}
                    </td>
                  )}
                </tr>
              ));
            })}
          </tbody>
        </table>
      </div>
      <p className="text-muted-foreground mt-2 text-[11px]">
        A positive cross-venue edge means one venue’s synthetic can be sold above the other’s buy price — see Strategy Scanner → “Cross-venue
        synthetic” for the fee-adjusted version. Settlement times differ between venues.
      </p>
    </div>
  );
}
