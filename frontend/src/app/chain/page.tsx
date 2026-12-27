"use client";

import { Table2 } from "lucide-react";
import { useMemo, useState } from "react";
import type { Data, Layout } from "plotly.js-dist-min";

import { CHART, PlotlyChart } from "@/components/charts/plotly-chart";
import { Empty, ErrorBanner, Field, PageHeader, Select, SkeletonRows, StatCard } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type ChainResponse, type ChainSide, type Expiry, type SmileSeries } from "@/lib/api";
import { iv, num, qty, utcDateTime } from "@/lib/format";
import { useNow, usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

type Src = "delta_india" | "bybit";

export default function ChainPage() {
  const { venue } = useVenue();
  const [asset, setAsset] = useState("BTC");
  const [pickedExpiry, setPickedExpiry] = useState<string | null>(null);
  const [source, setSource] = useState<Src>("delta_india");
  const now = useNow(60_000);

  const effAsset = venue.assets.includes(asset) ? asset : "BTC";
  const expiries = usePoll<Expiry[]>(apiPath("/api/v1/market/expiries", { asset: effAsset }), 60_000);
  const list = useMemo(
    () => (expiries.data ?? []).filter((e) => (source === "delta_india" ? e.delta_india : e.bybit)),
    [expiries.data, source],
  );
  // default: first expiry listed on both venues at least 1 day out, else the first one
  const expiry =
    pickedExpiry && list.some((e) => e.expiry_date === pickedExpiry)
      ? pickedExpiry
      : (list.find((e) => e.delta_india && e.bybit && now > 0 && new Date(e.expiry_date).getTime() > now + 86_400_000) ?? list[0])
          ?.expiry_date ?? null;

  const chain = usePoll<ChainResponse>(
    expiry ? apiPath("/api/v1/chain", { source, asset: effAsset, expiry, venue: venue.code }) : null,
    10_000,
  );
  const smile = usePoll<SmileSeries[]>(
    expiry ? apiPath("/api/v1/chain/smile", { asset: effAsset, expiry, venue: venue.code }) : null,
    10_000,
  );

  const c = chain.stale ? null : chain.data;
  const atm = useMemo(() => {
    if (!c?.forward || !c.rows.length) return null;
    return c.rows.reduce((best, r) => (Math.abs(r.strike - c.forward!) < Math.abs(best - c.forward!) ? r.strike : best), c.rows[0].strike);
  }, [c]);

  const smileData = useMemo<Data[]>(() => {
    const out: Data[] = [];
    for (const s of smile.data ?? []) {
      const pts = s.points.filter((p) => p.iv_mid != null);
      const color = s.data_source === "delta_india" ? CHART.delta : CHART.venue;
      out.push({
        type: "scatter",
        mode: "lines+markers",
        name: s.data_source === "delta_india" ? s.venue_name : `${s.venue_name} (Bybit)`,
        x: pts.map((p) => p.strike),
        y: pts.map((p) => (p.iv_mid as number) * 100),
        customdata: pts.map((p) => [p.iv_bid != null ? (p.iv_bid * 100).toFixed(1) : "—", p.iv_ask != null ? (p.iv_ask * 100).toFixed(1) : "—", p.option_type]),
        hovertemplate: "%{y:.1f}% mid (bid %{customdata[0]} / ask %{customdata[1]}) · %{customdata[2]}<extra>%{fullData.name}</extra>",
        line: { color, width: 2 },
        marker: { color, size: 8, line: { color: CHART.surface, width: 2 } },
      });
    }
    return out;
  }, [smile.data]);

  const smileLayout = useMemo<Partial<Layout>>(() => {
    const fwd = smile.data?.find((s) => s.forward)?.forward;
    return {
      xaxis: { title: { text: "Strike" } },
      yaxis: { title: { text: "Implied vol (mid, %)" }, ticksuffix: "%" },
      shapes: fwd
        ? [{ type: "line", x0: fwd, x1: fwd, yref: "paper", y0: 0, y1: 1, line: { color: CHART.axis, dash: "dot", width: 1 } }]
        : [],
      annotations: fwd
        ? [{ x: fwd, yref: "paper", y: 1, text: `fwd ${Math.round(fwd)}`, showarrow: false, font: { color: CHART.ink2, size: 10 }, yanchor: "bottom" }]
        : [],
    };
  }, [smile.data]);

  return (
    <div>
      <PageHeader
        icon={Table2}
        title="Option Chain & IV Smile"
        subtitle="Every strike of one expiry, with bid/ask, our own implied volatility and greeks (Black-76) next to the exchange's IV."
        help={{
          id: "chain",
          steps: [
            <>Pick an asset and expiry. <b>Calls</b> are on the left, <b>puts</b> on the right, strikes in the middle.</>,
            <>The <b>IV smile</b> chart shows how expensive options are at each strike: Delta in blue, the Bybit-backed venue in orange.</>,
            <>Where the two curves separate, one venue is pricing volatility higher — that is where cross-venue gaps tend to appear.</>,
          ],
          tip: <>Our IV is computed from executable bid and ask (r = 0); exchange IV is shown alongside for comparison.</>,
        }}
      />
      <div className="surface mb-4 flex flex-wrap items-end gap-3 p-3">
        <Field label="Asset" htmlFor="c-asset">
          <Select id="c-asset" value={effAsset} onChange={setAsset} options={venue.assets.map((a) => ({ value: a, label: a }))} />
        </Field>
        <Field label="Chain" htmlFor="c-src">
          <Select
            id="c-src"
            value={source}
            onChange={setSource}
            options={[
              { value: "delta_india", label: "Delta Exchange India" },
              { value: "bybit", label: `${venue.name} (Bybit)` },
            ]}
          />
        </Field>
        <Field label="Expiry" htmlFor="c-exp">
          <Select
            id="c-exp"
            value={expiry ?? ""}
            onChange={setPickedExpiry}
            options={list.map((e) => ({ value: e.expiry_date, label: `${e.expiry_date}${e.delta_india && e.bybit ? " · both" : ""}` }))}
          />
        </Field>
      </div>

      <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-5">
        <StatCard label="Venue" value={c?.venue_name ?? "—"} sub={c?.data_source === "bybit" ? "Bybit order book" : "direct feed"} />
        <StatCard label="Spot index" value={num(c?.index)} />
        <StatCard label="Forward used" value={num(c?.forward)} sub={c?.data_source === "bybit" ? "Bybit underlyingPrice" : "put-call parity (K + C − P)"} />
        <StatCard label="Time to expiry" value={c?.t_years != null ? `${num(c.t_years * 365, 2)} d` : "—"} />
        <StatCard label="Settlement" value={c?.settlement_time ? utcDateTime(c.settlement_time).slice(11) : "—"} sub={c?.settlement_time?.slice(0, 10)} />
      </div>

      <ErrorBanner error={chain.error ?? smile.error ?? expiries.error} />

      <section className="surface mb-4  p-3">
        <h2 className="mb-1 text-sm font-semibold">IV smile — {effAsset} {expiry} (OTM options, both venues)</h2>
        {smileData.some((d) => (d as { x: number[] }).x.length) ? (
          <PlotlyChart data={smileData} layout={smileLayout} height={340} ariaLabel={`Implied volatility smile for ${effAsset} ${expiry}`} />
        ) : (
          <Empty>No IV points for this expiry.</Empty>
        )}
      </section>

      <div className={cn("surface overflow-auto", chain.stale && "opacity-60")} style={{ maxHeight: "70vh" }}>
        <table className="data-table">
          <thead>
            <tr>
              <th colSpan={8} className="text-center">Calls</th>
              <th className="text-center">Strike</th>
              <th colSpan={8} className="text-center">Puts</th>
            </tr>
            <tr>
              <th className="text-right">Θ/day</th>
              <th className="text-right">Vega</th>
              <th className="text-right">Δ</th>
              <th className="text-right" title="model mid IV (exchange mark IV)">IV</th>
              <th className="text-right">Bid qty</th>
              <th className="text-right">Bid</th>
              <th className="text-right">Ask</th>
              <th className="text-right">Ask qty</th>
              <th className="text-center" />
              <th className="text-right">Bid qty</th>
              <th className="text-right">Bid</th>
              <th className="text-right">Ask</th>
              <th className="text-right">Ask qty</th>
              <th className="text-right" title="model mid IV (exchange mark IV)">IV</th>
              <th className="text-right">Δ</th>
              <th className="text-right">Vega</th>
              <th className="text-right">Θ/day</th>
            </tr>
          </thead>
          <tbody>
            {(c?.rows ?? []).map((r) => {
              const itmCall = c?.forward != null && r.strike < c.forward;
              return (
                <tr key={r.strike} className={cn(r.strike === atm && "bg-white/[0.06]")}>
                  <CallCells s={r.call} itm={itmCall} />
                  <td className={cn("text-center font-semibold", r.strike === atm && "underline")}>{num(r.strike)}</td>
                  <PutCells s={r.put} itm={!itmCall} />
                </tr>
              );
            })}
          </tbody>
        </table>
        {chain.loading && <SkeletonRows rows={8} />}
      </div>
      <p className="text-muted-foreground mt-2 text-[11px]">
        Shaded cells are in the money (vs the forward). ATM row is highlighted. IV shows model mid; exchange mark IV in brackets. Vega per 1 vol
        point, theta per calendar day, in USD per 1 unit of underlying.
      </p>
    </div>
  );
}

function IvCell({ s }: { s: ChainSide | null }) {
  return (
    <td className="text-right">
      {iv(s?.iv_mid)}
      {s?.exch_iv != null && <span className="text-muted-foreground"> ({iv(s.exch_iv)})</span>}
    </td>
  );
}

function CallCells({ s, itm }: { s: ChainSide | null; itm: boolean }) {
  const bg = itm ? "bg-series-delta/[0.06]" : "";
  return (
    <>
      <td className={cn("text-muted-foreground text-right", bg)}>{num(s?.theta, 2)}</td>
      <td className={cn("text-muted-foreground text-right", bg)}>{num(s?.vega, 2)}</td>
      <td className={cn("text-right", bg)}>{num(s?.delta, 3)}</td>
      <IvCell s={s} />
      <td className={cn("text-muted-foreground text-right", bg)}>{qty(s?.bid_qty)}</td>
      <td className={cn("text-profit text-right", bg)}>{num(s?.bid)}</td>
      <td className={cn("text-loss text-right", bg)}>{num(s?.ask)}</td>
      <td className={cn("text-muted-foreground text-right", bg)}>{qty(s?.ask_qty)}</td>
    </>
  );
}

function PutCells({ s, itm }: { s: ChainSide | null; itm: boolean }) {
  const bg = itm ? "bg-series-delta/[0.06]" : "";
  return (
    <>
      <td className={cn("text-muted-foreground text-right", bg)}>{qty(s?.bid_qty)}</td>
      <td className={cn("text-profit text-right", bg)}>{num(s?.bid)}</td>
      <td className={cn("text-loss text-right", bg)}>{num(s?.ask)}</td>
      <td className={cn("text-muted-foreground text-right", bg)}>{qty(s?.ask_qty)}</td>
      <IvCell s={s} />
      <td className={cn("text-right", bg)}>{num(s?.delta, 3)}</td>
      <td className={cn("text-muted-foreground text-right", bg)}>{num(s?.vega, 2)}</td>
      <td className={cn("text-muted-foreground text-right", bg)}>{num(s?.theta, 2)}</td>
    </>
  );
}
