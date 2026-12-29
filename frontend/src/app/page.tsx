"use client";

import {
  ArrowRight,
  ChevronRight,
  Compass,
  Layers,
  LayoutDashboard,
  Rocket,
  ScanSearch,
  ServerCog,
  ShieldCheck,
  Sparkles,
  Timer,
  TrendingUp,
  Wallet,
  X,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PlanBanner } from "@/components/plan-bits";
import { CrossDetailDrawer } from "@/components/cross-detail";
import { SystemStatus } from "@/components/system-status";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, PageHeader, RiskBadge, Section, SkeletonRows, SourceChips, StatCard, riskLevel } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type CrossResponse, type Direction, type MarketStatus, type StrategyResponse } from "@/lib/api";
import {
  KIND_LABELS,
  contractLabel,
  dateLabel,
  daysLeft,
  num,
  pairKeyLabel,
  pct,
  pnlClass,
  qty,
  shortVenue,
  signedUsd,
  timeAgo,
} from "@/lib/format";
import { feedErrorLabel } from "@/lib/friendly-error";
import { useLocalStorage } from "@/lib/use-local-storage";
import { useNow, usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const ONBOARDING = [
  { icon: ScanSearch, title: "Find a price gap", text: "Cross Scanner, after all fees", href: "/scanner" },
  { icon: ShieldCheck, title: "Check the risk", text: "Prefer Low-risk rows", href: "/guide" },
  { icon: Timer, title: "See how long it lasts", text: "Persistence analytics", href: "/persistence" },
  { icon: Wallet, title: "Practise with 5,000 USDT", text: "Paper trading, live prices", href: "/paper" },
];

export default function Dashboard() {
  const { venue } = useVenue();
  const now = useNow();
  const [onboarding, setOnboarding] = useLocalStorage<"show" | "hidden">("onboarding", "show");
  const [selected, setSelected] = useState<{ key: string; direction: Direction } | null>(null);
  const status = usePoll<MarketStatus>("/api/v1/market/status", 5000);
  const cross = usePoll<CrossResponse>(
    apiPath("/api/v1/scanner/cross", { venue: venue.code, sort: "net", net_positive_only: true, limit: 200 }),
    10_000,
  );
  const strategies = usePoll<StrategyResponse>(
    apiPath("/api/v1/scanner/strategies", { venue: venue.code, net_positive_only: true, include_soft: false, limit: 8 }),
    10_000,
  );

  const s = status.data;
  const rows = cross.data?.rows ?? [];
  const lowRisk = rows.filter((r) => riskLevel(r) === "low").length;
  const top = rows.slice(0, 8);

  return (
    <div className="space-y-6">
      <PageHeader
        icon={LayoutDashboard}
        title="Dashboard"
        subtitle={
          <>
            Live price gaps between <span className="text-series-delta">Delta Exchange India</span> and{" "}
            <span className="text-series-venue">{venue.name}</span> on BTC, ETH and XAUT options, after every fee. Analytics only — no
            orders are placed.
          </>
        }
      />

      {onboarding === "show" && (
        <section className="surface border-brand/30 relative overflow-hidden p-5" aria-labelledby="welcome-h">
          <div aria-hidden className="bg-brand/10 absolute -top-24 -right-24 size-64 rounded-full blur-3xl" />
          <button
            type="button"
            onClick={() => setOnboarding("hidden")}
            className="btn btn-ghost absolute top-3 right-3 h-8 px-2"
            aria-label="Hide getting started"
          >
            <X />
          </button>
          <div className="flex items-center gap-2">
            <Rocket className="text-brand size-5" aria-hidden />
            <h2 id="welcome-h" className="text-lg font-semibold">New here? Start in four steps</h2>
          </div>
          <p className="text-muted-foreground mt-1 max-w-2xl text-sm">
            The platform watches the same option on two exchanges and shows when one is cheaper than the other — and whether the
            gap survives fees and risk.
          </p>
          <ol className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {ONBOARDING.map((o, i) => (
              <li key={o.title}>
                <Link
                  href={o.href}
                  className="bg-muted/70 group flex items-center gap-3 rounded-lg border p-3 transition-colors hover:border-white/15"
                >
                  <span className="bg-brand-soft text-brand flex size-8 shrink-0 items-center justify-center rounded-lg text-xs font-semibold">
                    {i + 1}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-medium">{o.title}</span>
                    <span className="text-muted-foreground block text-xs">{o.text}</span>
                  </span>
                  <o.icon className="text-muted-foreground ml-auto size-4 shrink-0" aria-hidden />
                </Link>
              </li>
            ))}
          </ol>
          <Link href="/guide" className="link mt-4 inline-flex items-center gap-1 text-sm font-medium">
            <Compass className="size-4" aria-hidden /> Read the full guide
          </Link>
        </section>
      )}

      <ErrorBanner error={status.error ?? cross.error} />
      <PlanBanner view={cross.data} />

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard
          icon={Sparkles}
          tone="profit"
          label="Profitable right now"
          value={cross.data ? cross.data.stats.filtered : "—"}
          valueClass="text-profit"
          sub={`gaps that survive all fees vs ${venue.name}`}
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
          icon={ShieldCheck}
          label="Low-risk among them"
          term="risk_level"
          value={cross.data ? lowRisk : "—"}
          sub="edge covers ≥ 2× a normal gap move"
        />
        <StatCard
          icon={ScanSearch}
          label="Contracts compared"
          value={s ? num(s.matched_pairs) : "—"}
          sub={s ? `${num(s.quotes)} live quotes · refreshed ${timeAgo(s.generated_at, now)}` : "…"}
        />
      </div>

      <SourceChips status={s ?? null} now={now} venueName={venue.name} />

      <div className="grid gap-4 xl:grid-cols-5">
        <Section
          className="xl:col-span-3"
          icon={ScanSearch}
          title="Best cross-venue opportunities"
          description="Ranked by profit per unit after fees. Click one to see the full calculation or paper-trade it."
          action={
            <Link href="/scanner" className="btn btn-secondary h-8">
              Open scanner <ArrowRight aria-hidden />
            </Link>
          }
        >
          {cross.loading ? (
            <SkeletonRows rows={6} />
          ) : top.length === 0 ? (
            <Empty icon={ScanSearch}>No gap survives fees right now. The scanner checks again on the next scan, in a few seconds.</Empty>
          ) : (
            <ul className="divide-y divide-white/5">
              {top.map((r) => {
                const buyDelta = r.direction === "buy_delta";
                return (
                  <li key={`${r.key}${r.direction}`}>
                    <button
                      type="button"
                      onClick={() => setSelected({ key: r.key, direction: r.direction })}
                      className="group flex w-full items-center gap-4 px-4 py-3 text-left transition-colors hover:bg-white/[0.03]"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2">
                          <span className="font-medium">{contractLabel(r.asset, r.strike, r.option_type)}</span>
                          <span className="text-muted-foreground text-xs">{dateLabel(r.expiry_date)}</span>
                        </span>
                        <span className="text-muted-foreground mt-0.5 block truncate text-xs">
                          Buy on <span className={buyDelta ? "text-series-delta" : "text-series-venue"}>{shortVenue(r.buy_on)}</span> at{" "}
                          {num(r.buy_price)} → sell on{" "}
                          <span className={buyDelta ? "text-series-venue" : "text-series-delta"}>{shortVenue(r.sell_on)}</span> at{" "}
                          {num(r.sell_price)} · up to {qty(r.max_qty)} {r.asset}
                        </span>
                      </span>
                      <RiskBadge level={riskLevel(r)} />
                      <span className="w-28 text-right">
                        <span className={cn("block font-semibold tabular-nums", pnlClass(r.net))}>{signedUsd(r.net)}</span>
                        <span className="text-muted-foreground block text-[11px]">
                          per unit · <span className={pnlClass(r.net)}>{pct(r.roc_pct, 2, true)}</span> in {daysLeft(r.days_to_settle)}
                        </span>
                      </span>
                      <ChevronRight className="text-muted-foreground size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>

        <Section
          className="xl:col-span-2"
          icon={Layers}
          title="Mispriced combinations"
          description="Option combos that break a pricing rule, after fees (hard bounds only)."
          action={
            <Link href="/strategies" className="btn btn-secondary h-8">
              Open <ArrowRight aria-hidden />
            </Link>
          }
        >
          {strategies.loading ? (
            <SkeletonRows rows={5} />
          ) : (strategies.data?.rows ?? []).length === 0 ? (
            <Empty icon={Layers}>No combination breaks a hard pricing rule after fees right now.</Empty>
          ) : (
            <ul className="divide-y divide-white/5">
              {(strategies.data?.rows ?? []).map((r) => (
                <li key={r.key} className="flex items-center gap-3 px-4 py-2.5">
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium">{KIND_LABELS[r.kind] ?? r.kind}</span>
                    <span className="text-muted-foreground block truncate text-xs">
                      {r.asset} · {dateLabel(r.expiry_date)} · {r.venues.map(shortVenue).join(" + ")}
                    </span>
                  </span>
                  {r.annual_yield_pct != null && (
                    <Badge variant="secondary" title="Implied annual rate of the box">
                      {pct(r.annual_yield_pct, 2, true)} p.a.
                    </Badge>
                  )}
                  <span className={cn("w-20 text-right font-semibold tabular-nums", pnlClass(r.net))}>{signedUsd(r.net)}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <details className="surface group">
        <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-semibold">
          <ServerCog className="text-muted-foreground size-4" aria-hidden />
          System status
          <span className="text-muted-foreground text-xs font-normal">data feeds, database and cache — for operators</span>
          <ChevronRight className="text-muted-foreground ml-auto size-4 transition-transform group-open:rotate-90" aria-hidden />
        </summary>
        <div className="space-y-4 border-t p-4">
          <div className="grid gap-3 md:grid-cols-2">
            {(s?.sources ?? []).map((src) => {
              const down = !!src.last_error && (!src.last_success || (src.last_error_at ?? "") > src.last_success);
              return (
                <div key={src.source} className="bg-muted/60 rounded-lg border p-3 text-xs">
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-sm font-medium">
                      <span className={src.source === "bybit" ? "text-series-venue" : "text-series-delta"}>●</span> {src.label}
                      {src.source === "bybit" && <span className="text-muted-foreground"> → shown as {venue.name}</span>}
                    </span>
                    <Badge variant={down ? "destructive" : "success"}>{down ? "delayed" : "live"}</Badge>
                  </div>
                  <div className="text-muted-foreground grid grid-cols-2 gap-x-4 gap-y-0.5 tabular-nums">
                    <span>Last update: {timeAgo(src.last_success, now)}</span>
                    <span>Latency: {src.latency_ms != null ? `${Math.round(src.latency_ms)} ms` : "—"}</span>
                    {Object.keys(src.tickers).map((a) => (
                      <span key={a}>
                        {a}: {src.tickers[a]} quotes
                      </span>
                    ))}
                  </div>
                  {src.last_error && (
                    <p className="text-warn mt-1.5" title={src.last_error}>
                      Last issue: {feedErrorLabel(src.last_error)}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
          <SystemStatus />
        </div>
      </details>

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
