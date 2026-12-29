"use client";

import { ChevronRight, Columns3, Pause, Play, Rows3, ScanSearch, SlidersHorizontal, Sparkles, TrendingUp } from "lucide-react";
import { useMemo, useState } from "react";

import { PlanBanner } from "@/components/plan-bits";
import { CrossDetailDrawer } from "@/components/cross-detail";
import { Badge } from "@/components/ui/badge";
import {
  Empty,
  ErrorBanner,
  Field,
  FlagBadges,
  InfoTip,
  NumberInput,
  PageHeader,
  RiskBadge,
  Segmented,
  Select,
  SkeletonRows,
  SourceChips,
  StatCard,
  Th,
  Toggle,
  riskLevel,
} from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type CrossResponse, type CrossRow, type Direction, type Expiry, type MarketStatus } from "@/lib/api";
import { contractLabel, dateLabel, daysLeft, dur, iv, num, pairKeyLabel, pct, pnlClass, qty, secondsUntil, shortVenue, signedUsd, usd } from "@/lib/format";
import { useLocalStorage } from "@/lib/use-local-storage";
import { usePoll, useNow } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const SORTS = [
  { value: "net", label: "Profit per unit" },
  { value: "roc", label: "Highest return on capital" },
  { value: "net_pct", label: "Highest % on premium only" },
  { value: "profit_qty", label: "Profit at max size" },
  { value: "edge_risk", label: "Safest (edge / risk)" },
  { value: "diff", label: "Gross gap $" },
  { value: "diff_pct", label: "Gross gap %" },
  { value: "iv_diff", label: "IV difference" },
] as const;
type Sort = (typeof SORTS)[number]["value"];
type View = "simple" | "detailed";

export default function CrossScannerPage() {
  const { venue } = useVenue();
  const [view, setView] = useLocalStorage<View>("scanner:view", "simple");
  const [asset, setAsset] = useState("ALL");
  const [expiry, setExpiry] = useState("ALL");
  const [optType, setOptType] = useState<"ALL" | "C" | "P">("ALL");
  const [direction, setDirection] = useState<"both" | Direction>("both");
  const [sort, setSort] = useState<Sort>("net");
  const [minDiff, setMinDiff] = useState("0");
  const [minDiffPct, setMinDiffPct] = useState("0");
  const [minPrice, setMinPrice] = useState("0");
  const [netOnly, setNetOnly] = useState(true);
  const [moreFilters, setMoreFilters] = useState(false);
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
    return [{ value: "ALL", label: "All dates" }, ...dates.map((d) => ({ value: d, label: dateLabel(d) }))];
  }, [expiries.data]);

  const rows = cross.data?.rows ?? [];
  const netPositive = rows.filter((r) => r.net > 0).length;
  const lowRisk = rows.filter((r) => r.net > 0 && riskLevel(r) === "low").length;
  const nextIn = secondsUntil(status.data?.next_refresh_at, now);
  const advancedActive = minDiff !== "0" || minDiffPct !== "0" || minPrice !== "0";

  return (
    <div>
      <PageHeader
        icon={ScanSearch}
        title="Cross Scanner"
        subtitle={
          <>
            The same option on <span className="text-series-delta">Delta Exchange India</span> and{" "}
            <span className="text-series-venue">{venue.name}</span>, re-checked every few seconds. A row means you could buy on one and
            sell on the other for more — shown after every fee.
          </>
        }
        help={{
          id: "scanner",
          steps: [
            <>Each row is <b>one option on both venues</b>. “Trade” says where to buy (cheaper) and where to sell (dearer).</>,
            <><b>Profit / unit</b> is after trading and settlement fees for 1 BTC / ETH / XAUT. <b>Max size</b> is what both order books can fill.</>,
            <><b>Risk</b> compares the profit with a normal price move during the hours between the two settlements. Prefer <b>Low</b>.</>,
            <><b>Click any row</b> for the step-by-step maths, live order books and the <b>Paper trade</b> button.</>,
          ],
          tip: (
            <>
              Switch to <b>Detailed</b> view for bid/ask sizes, IV, gap risk in dollars and flags. {venue.name} prices come from its
              shared options order book ({venue.confidence} evidence) <InfoTip term="proxy" />
            </>
          ),
        }}
      >
        <Segmented
          label="Table view"
          value={view}
          onChange={setView}
          options={[
            { value: "simple", label: "Simple", icon: Rows3 },
            { value: "detailed", label: "Detailed", icon: Columns3 },
          ]}
        />
        <button
          type="button"
          onClick={() => setPaused((p) => !p)}
          className={cn("btn", paused ? "bg-warn/15 text-warn border-warn/40" : "btn-secondary")}
          aria-pressed={paused}
        >
          {paused ? <Play aria-hidden /> : <Pause aria-hidden />}
          {paused ? "Resume" : "Pause"}
        </button>
      </PageHeader>

      <div className="surface mb-4 p-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Asset" htmlFor="f-asset">
            <Select
              id="f-asset"
              value={effectiveAsset}
              onChange={(v) => {
                setAsset(v);
                setExpiry("ALL");
              }}
              options={[{ value: "ALL", label: "All assets" }, ...venue.assets.map((a) => ({ value: a, label: a }))]}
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
                { value: "both", label: "Both directions" },
                { value: "buy_delta", label: `Buy Delta → sell ${venue.name}` },
                { value: "sell_delta", label: `Buy ${venue.name} → sell Delta` },
              ]}
            />
          </Field>
          <Field label="Sort by" htmlFor="f-sort">
            <Select id="f-sort" value={sort} onChange={setSort} options={[...SORTS]} />
          </Field>
          <Toggle label="Profitable after fees only" checked={netOnly} onChange={setNetOnly} />
          <button
            type="button"
            className={cn("btn btn-ghost ml-auto", advancedActive && "text-brand")}
            onClick={() => setMoreFilters((v) => !v)}
            aria-expanded={moreFilters}
          >
            <SlidersHorizontal aria-hidden /> More filters{advancedActive ? " •" : ""}
          </button>
        </div>
        {moreFilters && (
          <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-white/5 pt-3">
            <Field label="Min gross gap $" htmlFor="f-md" term="diff">
              <NumberInput id="f-md" value={minDiff} onChange={setMinDiff} />
            </Field>
            <Field label="Min gross gap %" htmlFor="f-mdp">
              <NumberInput id="f-mdp" value={minDiffPct} onChange={setMinDiffPct} />
            </Field>
            <Field label="Min option price $" htmlFor="f-mp">
              <NumberInput id="f-mp" value={minPrice} onChange={setMinPrice} />
            </Field>
            {advancedActive && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setMinDiff("0");
                  setMinDiffPct("0");
                  setMinPrice("0");
                }}
              >
                Reset
              </button>
            )}
          </div>
        )}
      </div>

      <div className="mb-4 grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard
          icon={Sparkles}
          tone="profit"
          label="Profitable after fees"
          value={cross.data ? netPositive : "—"}
          valueClass="text-profit"
          sub={`of ${cross.data?.stats.matched ?? "—"} contracts listed on both venues`}
        />
        <StatCard
          icon={TrendingUp}
          label="Best profit per unit"
          term="net"
          value={signedUsd(cross.data?.stats.best_net)}
          valueClass={pnlClass(cross.data?.stats.best_net)}
          sub={pairKeyLabel(cross.data?.stats.best_net_key) ?? "per 1 BTC / ETH / XAUT"}
        />
        <StatCard
          label="Low-risk opportunities"
          term="risk_level"
          value={cross.data ? lowRisk : "—"}
          sub="profit ≥ 2× a normal settlement-gap move"
        />
        <StatCard
          label="Next update"
          value={paused ? "Paused" : nextIn === null ? "—" : `${nextIn}s`}
          valueClass={paused ? "text-warn" : undefined}
          sub={
            cross.data ? (
              <>
                {venue.name} fees{" "}
                {cross.data.venue_fees_verified ? "verified" : <span className="text-warn">partly assumed</span>} · Delta fees verified
              </>
            ) : (
              "…"
            )
          }
        />
      </div>

      <SourceChips status={status.data} now={now} venueName={venue.name} />
      <ErrorBanner error={cross.error ?? status.error} />
      <PlanBanner view={cross.data} />

      <div className={cn("surface overflow-auto", cross.stale && "opacity-60")} style={{ maxHeight: "68vh" }}>
        {view === "simple" ? (
          <SimpleTable rows={rows} venueName={venue.name} selected={selected} onSelect={setSelected} />
        ) : (
          <DetailedTable rows={rows} venueName={venue.name} selected={selected} onSelect={setSelected} />
        )}
        {cross.loading && <SkeletonRows rows={8} />}
        {!cross.loading && rows.length === 0 && (
          <Empty icon={ScanSearch}>
            No contracts match these filters right now.{" "}
            {netOnly && (
              <button type="button" className="link" onClick={() => setNetOnly(false)}>
                Show unprofitable gaps too
              </button>
            )}
          </Empty>
        )}
      </div>
      <p className="text-muted-foreground mt-2 text-xs">
        Prices are per 1 unit of the underlying (1 BTC / 1 ETH / 1 XAUT) in USD(T). {rows.length} rows shown.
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

type TableProps = {
  rows: CrossRow[];
  venueName: string;
  selected: { key: string; direction: Direction } | null;
  onSelect: (s: { key: string; direction: Direction }) => void;
};

function rowProps(r: CrossRow, selected: TableProps["selected"], onSelect: TableProps["onSelect"]) {
  const active = selected?.key === r.key && selected.direction === r.direction;
  const go = () => onSelect({ key: r.key, direction: r.direction });
  return {
    onClick: go,
    onKeyDown: (e: React.KeyboardEvent) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go()),
    tabIndex: 0,
    "aria-selected": active,
    className: cn("group cursor-pointer", active && "bg-brand-soft/50"),
  };
}

function LiveFor({ s }: { s: number | null | undefined }) {
  if (s == null) return <span className="text-muted-foreground">—</span>;
  if (s === 0) return <Badge variant="success">new</Badge>;
  return <>{dur(s)}</>;
}

function SimpleTable({ rows, selected, onSelect }: TableProps) {
  return (
    <table className="data-table text-[13px]">
      <thead>
        <tr>
          <th>Option</th>
          <Th term="executable">Trade</Th>
          <Th className="text-right" term="net">Profit / unit</Th>
          <Th className="text-right" term="return_pct">Net ROI</Th>
          <Th className="text-right" term="max_qty">Max size</Th>
          <Th className="text-right" term="net_at_qty">Profit at max size</Th>
          <Th term="risk_level">Risk</Th>
          <Th className="text-right" term="live_for">Live for</Th>
          <th aria-label="Open details" />
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const buyDelta = r.direction === "buy_delta";
          return (
            <tr key={`${r.key}|${r.direction}`} {...rowProps(r, selected, onSelect)}>
              <td>
                <div className="font-medium">{contractLabel(r.asset, r.strike, r.option_type)}</div>
                <div className="text-muted-foreground text-[11px]">expires {dateLabel(r.expiry_date)}</div>
              </td>
              <td>
                <div>
                  <span className="text-muted-foreground">Buy on </span>
                  <span className={buyDelta ? "text-series-delta" : "text-series-venue"}>{shortVenue(r.buy_on)}</span>
                  <span className="text-muted-foreground"> at </span>
                  {num(r.buy_price)}
                </div>
                <div>
                  <span className="text-muted-foreground">Sell on </span>
                  <span className={buyDelta ? "text-series-venue" : "text-series-delta"}>{shortVenue(r.sell_on)}</span>
                  <span className="text-muted-foreground"> at </span>
                  {num(r.sell_price)}
                </div>
              </td>
              <td className="text-right">
                <div className={cn("font-semibold", pnlClass(r.net))}>{signedUsd(r.net)}</div>
                <div className="text-muted-foreground text-[11px]">
                  gap {signedUsd(r.diff)} − fees {usd(r.trading_fees + r.settlement_fees)}
                </div>
              </td>
              <td className="text-right">
                <div className={cn("font-semibold", pnlClass(r.net))}>{pct(r.roc_pct, 2, true)}</div>
                <div className="text-muted-foreground text-[11px]">
                  on {usd(r.capital_unit)} capital · {daysLeft(r.days_to_settle)}
                </div>
                {r.annualized_pct != null && (
                  <div className="text-muted-foreground text-[11px]">≈ {pct(r.annualized_pct, 0, true)} / year</div>
                )}
              </td>
              <td className="text-right">
                {qty(r.max_qty)} <span className="text-muted-foreground text-[11px]">{r.asset}</span>
              </td>
              <td className={cn("text-right font-medium", pnlClass(r.net_at_qty))}>{signedUsd(r.net_at_qty)}</td>
              <td>
                <RiskBadge level={riskLevel(r)} />
                {r.gap_hours ? (
                  <div className="text-muted-foreground mt-0.5 text-[11px]">{num(Math.abs(r.gap_hours), 0)} h settle gap</div>
                ) : null}
              </td>
              <td className="text-right">
                <LiveFor s={r.live_for_s} />
              </td>
              <td className="w-8 text-right">
                <ChevronRight className="text-muted-foreground inline size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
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

function DetailedTable({ rows, venueName, selected, onSelect }: TableProps) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th>Asset</th>
          <th>Expiry</th>
          <th className="text-right">Strike</th>
          <th>C/P</th>
          <Th className="text-right" text="Delta Exchange India best bid / ask; sizes underneath in underlying units.">
            <span className="text-series-delta">●</span> Delta bid / ask
          </Th>
          <Th className="text-right" text={`${venueName} best bid / ask; sizes underneath in underlying units.`}>
            <span className="text-series-venue">●</span> {venueName} bid / ask
          </Th>
          <th>Buy on → Sell on</th>
          <Th className="text-right" term="diff">Diff $</Th>
          <th className="text-right">Diff %</th>
          <Th className="text-right" term="fees">Fees</Th>
          <Th className="text-right" term="net">Net</Th>
          <Th className="text-right" term="return_pct">Net ROI</Th>
          <Th className="text-right" term="days_to_settle">Days</Th>
          <Th className="text-right" term="max_qty">Max qty</Th>
          <Th className="text-right" term="net_at_qty">Net @ qty</Th>
          <Th className="text-right" term="live_for">Live for</Th>
          <Th className="text-right" term="iv">IV D / V (Δ)</Th>
          <Th className="text-right" term="gap_risk">Gap risk 1σ</Th>
          <Th className="text-right" term="edge_risk">Edge/risk</Th>
          <th>Flags</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const buyDelta = r.direction === "buy_delta";
          return (
            <tr key={`${r.key}|${r.direction}`} {...rowProps(r, selected, onSelect)}>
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
                <span className={buyDelta ? "text-series-delta" : "text-series-venue"}>{shortVenue(r.buy_on)}</span>
                <span className="text-muted-foreground"> → </span>
                <span className={buyDelta ? "text-series-venue" : "text-series-delta"}>{shortVenue(r.sell_on)}</span>
              </td>
              <td className={cn("text-right", pnlClass(r.diff))}>{signedUsd(r.diff)}</td>
              <td className="text-right">{pct(r.diff_pct)}</td>
              <td className="text-muted-foreground text-right">{usd(r.trading_fees + r.settlement_fees)}</td>
              <td className={cn("text-right font-semibold", pnlClass(r.net))}>{signedUsd(r.net)}</td>
              <td className={cn("text-right", pnlClass(r.net))} title={`${pct(r.net_pct, 1, true)} on premium only`}>
                {pct(r.roc_pct, 2, true)}
              </td>
              <td className="text-right">{daysLeft(r.days_to_settle)}</td>
              <td className="text-right">{qty(r.max_qty)}</td>
              <td className={cn("text-right", pnlClass(r.net_at_qty))}>{signedUsd(r.net_at_qty)}</td>
              <td className="text-right">
                <LiveFor s={r.live_for_s} />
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
        })}
      </tbody>
    </table>
  );
}
