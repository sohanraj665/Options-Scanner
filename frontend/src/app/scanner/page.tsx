"use client";

import { useMemo, useState } from "react";

import { CrossDetailDrawer } from "@/components/cross-detail";
import {
  Empty,
  ErrorBanner,
  Field,
  FlagBadges,
  NumberInput,
  PageHeader,
  Select,
  SourceChips,
  StatCard,
  Toggle,
} from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type CrossResponse, type CrossRow, type Direction, type Expiry, type MarketStatus } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { dur, iv, num, pct, pnlClass, qty, secondsUntil, signedUsd, usd } from "@/lib/format";
import { usePoll, useNow } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const SORTS = [
  { value: "net", label: "Net (after fees)" },
  { value: "diff", label: "Diff $" },
  { value: "diff_pct", label: "Diff %" },
  { value: "profit_qty", label: "Net @ max qty" },
  { value: "edge_risk", label: "Edge / gap risk" },
  { value: "iv_diff", label: "IV difference" },
] as const;
type Sort = (typeof SORTS)[number]["value"];

export default function CrossScannerPage() {
  const { venue } = useVenue();
  const [asset, setAsset] = useState("ALL");
  const [expiry, setExpiry] = useState("ALL");
  const [optType, setOptType] = useState<"ALL" | "C" | "P">("ALL");
  const [direction, setDirection] = useState<"both" | Direction>("both");
  const [sort, setSort] = useState<Sort>("net");
  const [minDiff, setMinDiff] = useState("0");
  const [minDiffPct, setMinDiffPct] = useState("0");
  const [minPrice, setMinPrice] = useState("0");
  const [netOnly, setNetOnly] = useState(false);
  const [paused, setPaused] = useState(false);
  const [selected, setSelected] = useState<{ key: string; direction: Direction } | null>(null);
  const now = useNow();

  const effectiveAsset = asset !== "ALL" && !venue.assets.includes(asset) ? "ALL" : asset;

  const status = usePoll<MarketStatus>("/api/v1/market/status", 5000, paused);
  const expiries = usePoll<Expiry[]>(apiPath("/api/v1/market/expiries", { asset: effectiveAsset }), 60_000);
  const cross = usePoll<CrossResponse>(
    apiPath("/api/v1/scanner/cross", {
      venue: venue.code,
      asset: effectiveAsset,
      expiry,
      option_type: optType,
      direction,
      sort,
      min_diff: minDiff || "0",
      min_diff_pct: minDiffPct || "0",
      min_price: minPrice || "0",
      net_positive_only: netOnly,
      limit: 500,
    }),
    5000,
    paused,
  );

  const expiryOptions = useMemo(() => {
    const both = (expiries.data ?? []).filter((e) => e.delta_india && e.bybit);
    const dates = [...new Set(both.map((e) => e.expiry_date))].sort();
    return [{ value: "ALL", label: "All matched" }, ...dates.map((d) => ({ value: d, label: d }))];
  }, [expiries.data]);

  const rows = cross.data?.rows ?? [];
  const dearer = rows.filter((r) => r.direction === "buy_delta").length;
  const netPositive = rows.filter((r) => r.net > 0).length;
  const nextIn = secondsUntil(status.data?.next_refresh_at, now);

  return (
    <div>
      <PageHeader
        title="Options Cross Scanner"
        subtitle={
          <>
            <span className="text-series-delta">●</span> Delta Exchange India vs <span className="text-series-venue">●</span>{" "}
            {venue.name} <span className="opacity-70">(Bybit order book, {venue.confidence} evidence)</span> · executable
            prices, fees, size and settlement risk
          </>
        }
      >
        <button
          type="button"
          onClick={() => setPaused((p) => !p)}
          className={cn(
            "h-8 rounded-md border px-3 text-sm font-medium",
            paused ? "bg-warn/15 text-warn border-warn/40" : "bg-secondary hover:bg-white/10",
          )}
          aria-pressed={paused}
        >
          {paused ? "▶ Resume" : "❚❚ Pause"}
        </button>
      </PageHeader>

      {/* filters - one row, like the reference scanner */}
      <div className="bg-card mb-3 flex flex-wrap items-end gap-3 rounded-lg border p-3">
        <Field label="Asset" htmlFor="f-asset">
          <Select
            id="f-asset"
            value={effectiveAsset}
            onChange={(v) => {
              setAsset(v);
              setExpiry("ALL");
            }}
            options={[{ value: "ALL", label: "All" }, ...venue.assets.map((a) => ({ value: a, label: a }))]}
          />
        </Field>
        <Field label="Expiry" htmlFor="f-exp">
          <Select id="f-exp" value={expiry} onChange={setExpiry} options={expiryOptions} />
        </Field>
        <Field label="Type" htmlFor="f-type">
          <Select
            id="f-type"
            value={optType}
            onChange={setOptType}
            options={[
              { value: "ALL", label: "Calls + Puts" },
              { value: "C", label: "Calls" },
              { value: "P", label: "Puts" },
            ]}
          />
        </Field>
        <Field label="Direction" htmlFor="f-dir">
          <Select
            id="f-dir"
            value={direction}
            onChange={setDirection}
            options={[
              { value: "both", label: "Both ways" },
              { value: "buy_delta", label: `Buy Delta → sell ${venue.name}` },
              { value: "sell_delta", label: `Buy ${venue.name} → sell Delta` },
            ]}
          />
        </Field>
        <Field label="Sort" htmlFor="f-sort">
          <Select id="f-sort" value={sort} onChange={setSort} options={[...SORTS]} />
        </Field>
        <Field label="Min diff $" htmlFor="f-md">
          <NumberInput id="f-md" value={minDiff} onChange={setMinDiff} />
        </Field>
        <Field label="Min diff %" htmlFor="f-mdp">
          <NumberInput id="f-mdp" value={minDiffPct} onChange={setMinDiffPct} />
        </Field>
        <Field label="Min price $" htmlFor="f-mp">
          <NumberInput id="f-mp" value={minPrice} onChange={setMinPrice} />
        </Field>
        <Toggle label="Net > 0 only" checked={netOnly} onChange={setNetOnly} />
      </div>

      <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Matched contracts" value={cross.data?.stats.matched ?? "—"} sub="same asset, date, strike, type" />
        <StatCard
          label={`${venue.name} dearer than Delta`}
          value={dearer}
          sub={`buy Delta ask < ${venue.name} bid`}
        />
        <StatCard label="Rows shown" value={rows.length} sub={`${netPositive} profitable after fees`} />
        <StatCard
          label="Best net edge"
          value={signedUsd(cross.data?.stats.best_net)}
          valueClass={pnlClass(cross.data?.stats.best_net)}
          sub={cross.data?.stats.best_net_key?.replaceAll("|", " ") ?? "per 1 unit of underlying"}
        />
        <StatCard
          label="Next refresh"
          value={paused ? "paused" : nextIn === null ? "—" : `${nextIn}s`}
          sub={`scan every ${status.data?.scan_interval_s ?? "—"}s · compute ${status.data?.compute_ms ?? "—"} ms`}
        />
        <StatCard
          label="Fee profile"
          value={cross.data ? (cross.data.venue_fees_verified ? "verified" : "assumed") : "—"}
          valueClass={cross.data && !cross.data.venue_fees_verified ? "text-warn" : undefined}
          sub={`${venue.name} fees · Delta verified`}
        />
      </div>

      <SourceChips status={status.data} now={now} venueName={venue.name} />
      <ErrorBanner error={cross.error ?? status.error} />

      <div className={cn("bg-card overflow-auto rounded-lg border", cross.stale && "opacity-60")} style={{ maxHeight: "68vh" }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Asset</th>
              <th>Expiry</th>
              <th className="text-right">Strike</th>
              <th>C/P</th>
              <th className="text-right" title="Delta Exchange India best bid / ask (qty in underlying units)">
                <span className="text-series-delta">●</span> Delta bid / ask
              </th>
              <th className="text-right" title={`${venue.name} = Bybit best bid / ask`}>
                <span className="text-series-venue">●</span> {venue.name} bid / ask
              </th>
              <th>Buy on → Sell on</th>
              <th className="text-right" title="sell-venue bid − buy-venue ask">Diff $</th>
              <th className="text-right" title="Diff / buy price">Diff %</th>
              <th className="text-right" title="Trading + estimated settlement fees, both legs (incl. GST)">Fees</th>
              <th className="text-right" title="Diff − fees, per 1 unit of underlying">Net</th>
              <th className="text-right">Net %</th>
              <th className="text-right" title="min(ask size, bid size) rounded down to the common lot step">Max qty</th>
              <th className="text-right" title="Net × max qty">Net @ qty</th>
              <th className="text-right" title="How long this edge has been continuously live after fees (scan resolution). See the Persistence page.">
                Live for
              </th>
              <th className="text-right" title="Black-76 mid IV: Delta / venue, (venue − Delta) in vol points">IV D / V (Δ)</th>
              <th className="text-right" title="1σ move of the open leg during the settlement gap">Gap risk 1σ</th>
              <th className="text-right" title="Net / gap risk">Edge/risk</th>
              <th>Flags</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <Row
                key={`${r.key}|${r.direction}`}
                r={r}
                active={selected?.key === r.key && selected.direction === r.direction}
                onSelect={() => setSelected({ key: r.key, direction: r.direction })}
              />
            ))}
          </tbody>
        </table>
        {cross.loading && <Empty>Loading live scan…</Empty>}
        {!cross.loading && rows.length === 0 && <Empty>No contracts match these filters right now.</Empty>}
      </div>
      <p className="text-muted-foreground mt-2 text-[11px]">
        All prices are per 1 unit of underlying (1 BTC / 1 ETH / 1 XAUT) in USD(T). Bybit legs settle 08:00 UTC; Delta
        settles 12:00 UTC (XAUT 16:00 UTC), so same-date contracts are not identical — see “settle gap”. Click a row for
        the full step-by-step calculation.
      </p>

      {selected && (
        <CrossDetailDrawer
          pairKey={selected.key}
          direction={selected.direction}
          venueCode={venue.code}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function BidAsk({ bid, ask, bidQty, askQty, hiBid, hiAsk }: {
  bid: number | null; ask: number | null; bidQty: number | null; askQty: number | null; hiBid: boolean; hiAsk: boolean;
}) {
  return (
    <span className="inline-flex flex-col items-end leading-tight">
      <span>
        <span className={cn(hiBid && "text-profit font-semibold")}>{num(bid)}</span>
        <span className="text-muted-foreground"> / </span>
        <span className={cn(hiAsk && "text-profit font-semibold")}>{num(ask)}</span>
      </span>
      <span className="text-muted-foreground text-[10px]">
        {qty(bidQty)} / {qty(askQty)}
      </span>
    </span>
  );
}

function Row({ r, active, onSelect }: { r: CrossRow; active: boolean; onSelect: () => void }) {
  const buyDelta = r.direction === "buy_delta";
  return (
    <tr
      onClick={onSelect}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect())}
      tabIndex={0}
      aria-selected={active}
      className={cn("cursor-pointer focus-visible:outline-1 focus-visible:outline-white/40", active && "bg-white/[0.06]")}
    >
      <td className="font-medium">{r.asset}</td>
      <td>{r.expiry_date}</td>
      <td className="text-right">{num(r.strike)}</td>
      <td>{r.option_type}</td>
      <td className="text-right">
        <BidAsk bid={r.delta_bid} ask={r.delta_ask} bidQty={r.delta_bid_qty} askQty={r.delta_ask_qty} hiBid={!buyDelta} hiAsk={buyDelta} />
      </td>
      <td className="text-right">
        <BidAsk bid={r.venue_bid} ask={r.venue_ask} bidQty={r.venue_bid_qty} askQty={r.venue_ask_qty} hiBid={buyDelta} hiAsk={!buyDelta} />
      </td>
      <td>
        <span className={buyDelta ? "text-series-delta" : "text-series-venue"}>{r.buy_on}</span>
        <span className="text-muted-foreground"> → </span>
        <span className={buyDelta ? "text-series-venue" : "text-series-delta"}>{r.sell_on}</span>
      </td>
      <td className={cn("text-right", pnlClass(r.diff))}>{signedUsd(r.diff)}</td>
      <td className="text-right">{pct(r.diff_pct)}</td>
      <td className="text-muted-foreground text-right">{usd(r.trading_fees + r.settlement_fees)}</td>
      <td className={cn("text-right font-semibold", pnlClass(r.net))}>{signedUsd(r.net)}</td>
      <td className={cn("text-right", pnlClass(r.net))}>{pct(r.net_pct, 2, true)}</td>
      <td className="text-right">{qty(r.max_qty)}</td>
      <td className={cn("text-right", pnlClass(r.net_at_qty))}>{signedUsd(r.net_at_qty)}</td>
      <td className="text-right">
        {r.live_for_s == null ? (
          <span className="text-muted-foreground">—</span>
        ) : r.live_for_s === 0 ? (
          <Badge variant="success">new</Badge>
        ) : (
          dur(r.live_for_s)
        )}
      </td>
      <td className="text-right">
        {iv(r.iv_delta)} / {iv(r.iv_venue)}
        {r.iv_diff_pts != null && <span className="text-muted-foreground"> ({r.iv_diff_pts > 0 ? "+" : ""}{num(r.iv_diff_pts, 1)})</span>}
      </td>
      <td className="text-muted-foreground text-right">{r.gap_risk_1sigma ? usd(r.gap_risk_1sigma, 0) : "—"}</td>
      <td className={cn("text-right", r.edge_to_risk != null && r.edge_to_risk < 1 && "text-warn")}>
        {r.edge_to_risk != null ? num(r.edge_to_risk, 2) : "—"}
      </td>
      <td>
        <FlagBadges flags={r.flags} />
      </td>
    </tr>
  );
}
