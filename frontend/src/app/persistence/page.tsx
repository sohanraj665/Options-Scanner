"use client";

import { Timer } from "lucide-react";
import { useMemo, useState } from "react";
import type { Data, Layout } from "plotly.js-dist-min";

import { CHART, PlotlyChart } from "@/components/charts/plotly-chart";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, Field, PageHeader, Select, StatCard } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type EpisodeRow, type GroupStats, type PersistenceResponse } from "@/lib/api";
import { dur, num, pct, pnlClass, signedUsd, utcTime } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const MIN_EPISODES_FOR_VERDICT = 30;

function share(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : pct(v * 100, 0);
}

function verdict(d: PersistenceResponse): { tone: "good" | "mixed" | "bad" | "wait"; text: string } {
  if (d.episodes < MIN_EPISODES_FOR_VERDICT || d.observed_hours < 1) {
    return {
      tone: "wait",
      text: `Not enough data yet: ${d.episodes} episodes over ${num(d.observed_hours, 1)} h. Let it run for a few hours, ideally across Indian and US trading sessions, before drawing conclusions.`,
    };
  }
  const s60 = d.survival.find((p) => p.t_s === 60)?.share;
  if (s60 == null) return { tone: "wait", text: "No opportunity has been watched for a full minute yet. Keep collecting." };
  if (s60 >= 0.5) return { tone: "good", text: "Most edges stay live for more than a minute. Manual trading from alerts is workable." };
  if (s60 >= 0.2)
    return {
      tone: "mixed",
      text: "Only some edges stay live for more than a minute. Alerts can catch these, but speed matters and many will be gone by the time you act.",
    };
  return {
    tone: "bad",
    text: "Edges are fleeting: most disappear within a minute. Manual trading from alerts is unlikely to catch them. Only automated, low-latency trading could, and that is outside this platform.",
  };
}

export default function PersistencePage() {
  const { venue } = useVenue();
  const [asset, setAsset] = useState("ALL");
  const [hours, setHours] = useState("24");
  const [minPeak, setMinPeak] = useState("0");
  const effAsset = asset !== "ALL" && !venue.assets.includes(asset) ? "ALL" : asset;

  const res = usePoll<PersistenceResponse>(
    apiPath("/api/v1/analytics/persistence", { venue: venue.code, asset: effAsset, hours, min_peak_net: minPeak }),
    15_000,
  );
  const d = res.stale ? null : res.data;

  const curveData = useMemo<Data[]>(() => {
    if (!d?.curve.length) return [];
    const pts = [...d.curve];
    const last = pts[pts.length - 1];
    const xMax = Math.max(d.max_lower_s ?? 0, ...d.open.map((e) => e.lower_s), last.t_s, 60);
    if (last.t_s < xMax) pts.push({ t_s: xMax, share: last.share });
    return [
      {
        type: "scatter",
        mode: "lines",
        line: { shape: "hv", color: CHART.delta, width: 2 },
        x: pts.map((p) => p.t_s),
        y: pts.map((p) => p.share * 100),
        hovertemplate: "%{y:.0f}% last longer than %{x:.0f}s<extra></extra>",
        name: "Survival",
      },
    ];
  }, [d]);

  const curveLayout = useMemo<Partial<Layout>>(
    () => ({
      hovermode: "closest",
      showlegend: false,
      xaxis: { title: { text: "Seconds since first seen" }, rangemode: "tozero" },
      yaxis: { title: { text: "Still live (%)" }, range: [0, 102], ticksuffix: "%" },
      shapes: [60, 300].map((x) => ({
        type: "line",
        x0: x,
        x1: x,
        yref: "paper",
        y0: 0,
        y1: 1,
        line: { color: CHART.axis, dash: "dot", width: 1 },
      })),
    }),
    [],
  );

  const histData = useMemo<Data[]>(() => {
    if (!d) return [];
    const labels = d.histogram.map((b) => (b.to_s == null ? `≥${dur(b.from_s)}` : `${dur(b.from_s)}–${dur(b.to_s)}`));
    return [
      {
        type: "bar",
        x: labels,
        y: d.histogram.map((b) => b.count),
        marker: { color: CHART.delta, line: { color: CHART.surface, width: 2 } },
        hovertemplate: "%{y} episodes lasted %{x}<extra></extra>",
        name: "Episodes",
      },
    ];
  }, [d]);

  const histLayout = useMemo<Partial<Layout>>(
    () => ({
      hovermode: "closest",
      showlegend: false,
      bargap: 0.25,
      xaxis: { title: { text: "Observed duration (lower bound)" }, type: "category" },
      yaxis: { title: { text: "Ended episodes" }, rangemode: "tozero" },
    }),
    [],
  );

  const v = d ? verdict(d) : null;

  return (
    <div>
      <PageHeader
        icon={Timer}
        help={{
          id: "persistence",
          steps: [
            <>An <b>episode</b> starts when a pair turns profitable after fees and ends when it stops being profitable.</>,
            <>The <b>survival curve</b> shows the share of opportunities still alive after N seconds — the key question for “can I act in time?”.</>,
            <><b>Median life</b> is the time by which half of the opportunities have disappeared.</>,
            <>Episodes cut short by a data outage or restart are counted as <b>censored</b>, not as ended, so the numbers stay honest.</>,
          ],
          tip: <>If the median life is shorter than the time you need to place two orders on two apps, the edge is not practically tradable.</>,
        }}
        title="Opportunity Persistence"
        subtitle={`How long Delta ↔ ${venue.name} edges stay tradable after fees: the test for whether alerts and subscriptions can work`}
      />

      <div className="surface mb-4 flex flex-wrap items-end gap-3 p-3">
        <Field label="Asset" htmlFor="p-asset">
          <Select
            id="p-asset"
            value={effAsset}
            onChange={setAsset}
            options={[{ value: "ALL", label: "All" }, ...venue.assets.map((a) => ({ value: a, label: a }))]}
          />
        </Field>
        <Field label="Window" htmlFor="p-hours">
          <Select
            id="p-hours"
            value={hours}
            onChange={setHours}
            options={[
              { value: "1", label: "Last 1 h" },
              { value: "6", label: "Last 6 h" },
              { value: "24", label: "Last 24 h" },
              { value: "168", label: "Last 7 days" },
              { value: "720", label: "Last 30 days" },
            ]}
          />
        </Field>
        <Field label="Peak net at least" htmlFor="p-min">
          <Select
            id="p-min"
            value={minPeak}
            onChange={setMinPeak}
            options={[
              { value: "0", label: "Any (> $0)" },
              { value: "5", label: "$5" },
              { value: "25", label: "$25" },
              { value: "100", label: "$100" },
            ]}
          />
        </Field>
      </div>

      <ErrorBanner error={res.error} />

      {v && (
        <div
          role="status"
          className={cn(
            "mb-3 rounded-lg border px-4 py-3 text-sm",
            v.tone === "good" && "border-profit/40 bg-profit/10",
            v.tone === "mixed" && "border-warn/40 bg-warn/10",
            v.tone === "bad" && "border-loss/40 bg-loss/10",
            v.tone === "wait" && "bg-card",
          )}
        >
          <span className="font-semibold">
            {v.tone === "good" ? "✓ " : v.tone === "mixed" ? "! " : v.tone === "bad" ? "✕ " : "… "}Verdict:
          </span>{" "}
          {v.text}
          <p className="text-muted-foreground mt-1 text-xs">
            Caution: an edge that stays open for a long time is often priced risk, not free money. Look at the settlement gap
            (edge/risk below 1) and the USD vs USDT forward basis. Fast-closing edges are the ones arbitrageurs actually compete for.
          </p>
        </div>
      )}

      <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Episodes" value={d?.episodes ?? "—"} sub={d?.episodes_per_hour != null ? `${num(d.episodes_per_hour, 1)} per hour watched` : undefined} />
        <StatCard
          label="Median life"
          value={d?.median_lower_s != null ? `≥ ${dur(d.median_lower_s)}` : "—"}
          sub="half are gone by then (Kaplan-Meier)"
        />
        <StatCard label="Last > 60 s" value={share(d?.survival.find((p) => p.t_s === 60)?.share)} sub="time to read an alert and act" />
        <StatCard label="Gone within one scan" value={share(d?.single_scan_share)} sub={`seen once, < ${d?.scan_interval_s ?? 10}s`} />
        <StatCard label="Live right now" value={d?.open_now ?? "—"} sub={d?.max_lower_s != null ? `longest ended: ${dur(d.max_lower_s)}` : undefined} />
        <StatCard
          label="Data collected"
          value={d ? `${num(d.observed_hours, 1)} h` : "—"}
          sub={d ? `${d.scans} scans this run · ${d.data_gaps} data gaps` : undefined}
        />
      </div>

      <div className="mb-4 grid gap-4 xl:grid-cols-2">
        <section className="surface  p-3">
          <h2 className="text-sm font-semibold">Survival curve: share of opportunities still live after t seconds</h2>
          {curveData.length ? (
            <PlotlyChart data={curveData} layout={curveLayout} height={300} ariaLabel="Share of opportunities still live over time" />
          ) : (
            <Empty>{res.loading ? "Loading…" : "No episodes yet."}</Empty>
          )}
          <p className="text-muted-foreground text-[11px]">Dotted lines at 1 min and 5 min. Still-open and interrupted episodes count as censored.</p>
        </section>
        <section className="surface  p-3">
          <h2 className="text-sm font-semibold">How long ended opportunities lasted</h2>
          {d && d.ended ? (
            <PlotlyChart data={histData} layout={histLayout} height={300} ariaLabel="Histogram of opportunity durations" />
          ) : (
            <Empty>{res.loading ? "Loading…" : "No ended episodes yet."}</Empty>
          )}
          <p className="text-muted-foreground text-[11px]">
            Duration = first to last scan where it was live (lower bound). True life is up to one scan interval longer.
          </p>
        </section>
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-3">
        <section className="surface ">
          <h2 className="border-b px-3 py-2 text-sm font-semibold">Still live after…</h2>
          <table className="data-table">
            <thead>
              <tr>
                <th>After</th>
                <th className="text-right">Share still live</th>
              </tr>
            </thead>
            <tbody>
              {(d?.survival ?? []).map((p) => (
                <tr key={p.t_s}>
                  <td>{dur(p.t_s)}</td>
                  <td className="text-right">
                    {p.share == null ? <span className="text-muted-foreground">not observed yet</span> : share(p.share)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <GroupTable title="By asset" rows={d?.by_asset ?? []} />
        <GroupTable title="By peak net edge (per unit)" rows={d?.by_peak ?? []} />
      </div>

      <EpisodeTable title="Live right now (longest first)" rows={d?.open ?? []} live />
      <EpisodeTable title="Recently ended" rows={d?.recent ?? []} />

      <section className="surface text-muted-foreground mt-4 p-4 text-xs">
        <h2 className="text-foreground mb-1 text-sm font-semibold">How this is measured</h2>
        <p>{d?.live_definition}</p>
        <p className="mt-1">
          Scans run every {d?.scan_interval_s ?? 10}s; tracking started {utcTime(d?.tracking_since)}. If a data source fails in a scan, every open
          episode is closed as a data gap (censored), so missing data is never counted as an opportunity ending. Each venue is tracked with
          its own fee profile.
        </p>
      </section>
    </div>
  );
}

function GroupTable({ title, rows }: { title: string; rows: GroupStats[] }) {
  return (
    <section className="surface ">
      <h2 className="border-b px-3 py-2 text-sm font-semibold">{title}</h2>
      <table className="data-table">
        <thead>
          <tr>
            <th>Group</th>
            <th className="text-right">Episodes</th>
            <th className="text-right">Median life</th>
            <th className="text-right">Last &gt; 60 s</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => (
            <tr key={g.label}>
              <td>{g.label}</td>
              <td className="text-right">{g.episodes}</td>
              <td className="text-right">{g.median_lower_s != null ? `≥ ${dur(g.median_lower_s)}` : g.episodes ? "> all observed" : "—"}</td>
              <td className="text-right">{g.episodes ? share(g.survive_60s) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const REASON: Record<string, { label: string; variant: "secondary" | "warning" }> = {
  edge_gone: { label: "edge gone", variant: "secondary" },
  data_gap: { label: "data gap", variant: "warning" },
  shutdown: { label: "restart", variant: "warning" },
};

function EpisodeTable({ title, rows, live = false }: { title: string; rows: EpisodeRow[]; live?: boolean }) {
  return (
    <section className="surface mb-4 overflow-auto" style={{ maxHeight: "50vh" }}>
      <h2 className="border-b px-3 py-2 text-sm font-semibold">
        {title} <span className="text-muted-foreground font-normal">({rows.length})</span>
      </h2>
      <table className="data-table">
        <thead>
          <tr>
            <th>Contract</th>
            <th>Buy → Sell</th>
            <th>First seen</th>
            <th className="text-right">{live ? "Live for" : "Lasted"}</th>
            <th className="text-right">Scans</th>
            <th className="text-right">Net at open</th>
            <th className="text-right">Peak net</th>
            <th className="text-right">Peak net @ qty</th>
            <th className="text-right">Edge/risk at open</th>
            {!live && <th>Ended by</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={`${e.pair_key}${e.direction}${e.first_seen}`}>
              <td>
                {e.asset} {e.expiry_date} {num(e.strike)} {e.option_type}
              </td>
              <td className="text-muted-foreground">
                {e.buy_on.replace("Delta Exchange India", "Delta")} → {e.sell_on.replace("Delta Exchange India", "Delta")}
              </td>
              <td>{utcTime(e.first_seen)}</td>
              <td className="text-right font-medium">
                {e.upper_s != null && !live ? `${dur(e.lower_s)}–${dur(e.upper_s)}` : `≥ ${dur(e.lower_s)}`}
              </td>
              <td className="text-right">{e.scans}</td>
              <td className={cn("text-right", pnlClass(e.open_net))}>{signedUsd(e.open_net)}</td>
              <td className={cn("text-right", pnlClass(e.peak_net))}>{signedUsd(e.peak_net)}</td>
              <td className={cn("text-right", pnlClass(e.peak_net_at_qty))}>{signedUsd(e.peak_net_at_qty)}</td>
              <td className={cn("text-right", e.open_edge_to_risk != null && e.open_edge_to_risk < 1 && "text-warn")}>
                {num(e.open_edge_to_risk, 2)}
              </td>
              {!live && (
                <td>
                  {e.end_reason && (
                    <Badge variant={REASON[e.end_reason]?.variant ?? "secondary"}>{REASON[e.end_reason]?.label ?? e.end_reason}</Badge>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty>None.</Empty>}
    </section>
  );
}
