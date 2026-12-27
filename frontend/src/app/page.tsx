"use client";

import Link from "next/link";

import { SystemStatus } from "@/components/system-status";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, PageHeader, SourceChips, StatCard } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type CrossResponse, type MarketStatus, type StrategyResponse } from "@/lib/api";
import { KIND_LABELS, num, pct, pnlClass, qty, secondsUntil, signedUsd, timeAgo, utcTime } from "@/lib/format";
import { useNow, usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

export default function Dashboard() {
  const { venue } = useVenue();
  const now = useNow();
  const status = usePoll<MarketStatus>("/api/v1/market/status", 5000);
  const cross = usePoll<CrossResponse>(
    apiPath("/api/v1/scanner/cross", { venue: venue.code, sort: "net", net_positive_only: true, limit: 10 }),
    10_000,
  );
  const strategies = usePoll<StrategyResponse>(
    apiPath("/api/v1/scanner/strategies", { venue: venue.code, net_positive_only: true, include_soft: false, limit: 8 }),
    10_000,
  );

  const s = status.data;
  const nextIn = secondsUntil(s?.next_refresh_at, now);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        subtitle={`Live view: Delta Exchange India vs ${venue.name} (Bybit data) · BTC, ETH, XAUT options · analytics only`}
      />
      <ErrorBanner error={status.error} />

      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Live quotes" value={s?.quotes ?? "—"} sub="options across both sources" />
        <StatCard label="Matched pairs" value={s?.matched_pairs ?? "—"} sub="same asset · date · strike · type" />
        <StatCard label="Profitable cross" value={cross.data?.stats.filtered ?? "—"} sub={`net > 0 after fees vs ${venue.name}`} valueClass="text-profit" />
        <StatCard
          label="Best net edge"
          value={signedUsd(cross.data?.stats.best_net)}
          valueClass={pnlClass(cross.data?.stats.best_net)}
          sub="per unit of underlying"
        />
        <StatCard label="Strategy candidates" value={s?.strategy_candidates ?? "—"} sub="boxes, flies, verticals, calendars" />
        <StatCard
          label="Next refresh"
          value={nextIn === null ? "—" : `${nextIn}s`}
          sub={`last scan ${utcTime(s?.generated_at)} · ${s?.compute_ms ?? "—"} ms`}
        />
      </div>

      <SourceChips status={s ?? null} now={now} venueName={venue.name} />

      <div className="grid gap-4 xl:grid-cols-2">
        <section className="bg-card rounded-lg border">
          <div className="flex items-center justify-between border-b px-3 py-2">
            <h2 className="text-sm font-semibold">Top cross-venue opportunities (net after fees)</h2>
            <Link href="/scanner" className="text-muted-foreground text-xs hover:underline">
              Open scanner →
            </Link>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Contract</th>
                <th>Buy → Sell</th>
                <th className="text-right">Diff</th>
                <th className="text-right">Net</th>
                <th className="text-right">Qty</th>
                <th className="text-right">Edge/risk</th>
              </tr>
            </thead>
            <tbody>
              {(cross.data?.rows ?? []).map((r) => (
                <tr key={`${r.key}${r.direction}`}>
                  <td>
                    {r.asset} {r.expiry_date} {num(r.strike)} {r.option_type}
                  </td>
                  <td className="text-muted-foreground">
                    {r.buy_on.replace("Delta Exchange India", "Delta")} → {r.sell_on.replace("Delta Exchange India", "Delta")}
                  </td>
                  <td className="text-right">{signedUsd(r.diff)}</td>
                  <td className={cn("text-right font-semibold", pnlClass(r.net))}>
                    {signedUsd(r.net)} <span className="text-muted-foreground font-normal">({pct(r.net_pct, 2)})</span>
                  </td>
                  <td className="text-right">{qty(r.max_qty)}</td>
                  <td className={cn("text-right", r.edge_to_risk != null && r.edge_to_risk < 1 && "text-warn")}>{num(r.edge_to_risk, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {cross.data && cross.data.rows.length === 0 && <Empty>No cross-venue edge survives fees right now.</Empty>}
        </section>

        <section className="bg-card rounded-lg border">
          <div className="flex items-center justify-between border-b px-3 py-2">
            <h2 className="text-sm font-semibold">Top hard-bound strategy violations (net after fees)</h2>
            <Link href="/strategies" className="text-muted-foreground text-xs hover:underline">
              Open strategies →
            </Link>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Strategy</th>
                <th>Asset · expiry</th>
                <th>Venue</th>
                <th className="text-right">Net</th>
                <th className="text-right">Yield p.a.</th>
              </tr>
            </thead>
            <tbody>
              {(strategies.data?.rows ?? []).map((r) => (
                <tr key={r.key}>
                  <td>{KIND_LABELS[r.kind] ?? r.kind}</td>
                  <td>
                    {r.asset} {r.expiry_date}
                  </td>
                  <td className="text-muted-foreground">{r.venues.join(" + ")}</td>
                  <td className={cn("text-right font-semibold", pnlClass(r.net))}>{signedUsd(r.net)}</td>
                  <td className="text-right">{r.annual_yield_pct != null ? pct(r.annual_yield_pct, 2, true) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {strategies.data && strategies.data.rows.length === 0 && <Empty>No hard-bound violation survives fees right now.</Empty>}
        </section>
      </div>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Feed health</h2>
        <div className="grid gap-2 md:grid-cols-2">
          {(s?.sources ?? []).map((src) => (
            <div key={src.source} className="bg-card rounded-lg border p-3 text-xs">
              <div className="mb-1 flex items-center justify-between">
                <span className="text-sm font-medium">
                  <span className={src.source === "bybit" ? "text-series-venue" : "text-series-delta"}>●</span> {src.label}
                  {src.source === "bybit" && <span className="text-muted-foreground"> → shown as {venue.name}</span>}
                </span>
                <Badge variant={src.last_error && (!src.last_success || (src.last_error_at ?? "") > src.last_success) ? "destructive" : "success"}>
                  {src.last_error && (!src.last_success || (src.last_error_at ?? "") > src.last_success) ? "✕ error" : "✓ live"}
                </Badge>
              </div>
              <div className="text-muted-foreground grid grid-cols-2 gap-x-4 gap-y-0.5 tabular-nums">
                <span>Last success: {timeAgo(src.last_success, now)}</span>
                <span>Latency: {src.latency_ms != null ? `${Math.round(src.latency_ms)} ms` : "—"}</span>
                {Object.keys(src.tickers).map((a) => (
                  <span key={a}>
                    {a}: {src.tickers[a]} tickers / {src.instruments[a] ?? 0} instruments
                  </span>
                ))}
              </div>
              {src.last_error && <p className="text-loss mt-1 break-all">Last error: {src.last_error}</p>}
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Infrastructure</h2>
        <SystemStatus />
      </section>
    </div>
  );
}
