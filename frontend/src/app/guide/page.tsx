"use client";

import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Compass,
  Layers,
  Percent,
  ScanSearch,
  ShieldCheck,
  Timer,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";

import { PageHeader, RiskBadge } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { GLOSSARY } from "@/lib/glossary";

const STEPS: { icon: LucideIcon; title: string; body: string; href: string; cta: string }[] = [
  {
    icon: ScanSearch,
    title: "Find a price gap",
    body: "The Cross Scanner compares the same option on Delta Exchange India and on your chosen Indian venue, every few seconds (one scan), after all fees.",
    href: "/scanner",
    cta: "Open Cross Scanner",
  },
  {
    icon: ShieldCheck,
    title: "Check the risk",
    body: "Each row shows a risk level. The two venues settle hours apart, so one leg is briefly open on its own. Prefer Low risk.",
    href: "/scanner",
    cta: "See risk levels",
  },
  {
    icon: Timer,
    title: "See how long edges last",
    body: "Persistence measures how quickly opportunities disappear, so you know whether you can realistically act on one.",
    href: "/persistence",
    cta: "Open Persistence",
  },
  {
    icon: Wallet,
    title: "Practise with 5,000 USDT",
    body: "Open any scanner row and press “Place paper trade”. It uses live prices and real fees, with virtual money.",
    href: "/paper",
    cta: "Open Paper Trading",
  },
];

const RISKS: { icon: LucideIcon; title: string; body: string }[] = [
  {
    icon: Clock,
    title: "Settlement gap",
    body: "CoinSwitch, Shark and CoinDCX settle at 08:00 UTC, Delta at 12:00 UTC (XAUT 16:00). For those hours one leg is unhedged.",
  },
  {
    icon: Timer,
    title: "Edges vanish fast",
    body: "Many gaps close within one scan. By the time you place both orders the price may have moved.",
  },
  {
    icon: Percent,
    title: "Fees and conversion",
    body: "Some venue fees are assumed, and the venue apps may add their own markups or deposit and withdrawal costs.",
  },
  {
    icon: AlertTriangle,
    title: "Proxy prices",
    body: "CoinSwitch, Shark and CoinDCX prices come from their shared options order book. Their own apps may show slightly different prices.",
  },
];

const GLOSSARY_ORDER = [
  "arbitrage", "bid", "ask", "executable", "diff", "fees", "net", "max_qty", "net_at_qty", "live_for",
  "settle_gap", "gap_risk", "edge_risk", "risk_level", "iv", "forward", "basis", "strategy_bound", "box",
  "survival", "paper", "margin", "proxy", "fee_assumed",
];

export default function GuidePage() {
  const { venue } = useVenue();
  return (
    <div className="space-y-8">
      <PageHeader
        icon={Compass}
        title="How the platform works"
        subtitle="A five-minute introduction: what the numbers mean, where to start, and why a price gap is not automatically free money."
      />

      <section aria-labelledby="steps-h">
        <h2 id="steps-h" className="mb-3 text-lg font-semibold">Start here: four steps</h2>
        <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="surface flex flex-col p-4">
              <div className="flex items-center gap-3">
                <span className="bg-brand-soft text-brand flex size-9 items-center justify-center rounded-lg">
                  <s.icon className="size-4.5" aria-hidden />
                </span>
                <span className="text-muted-foreground text-xs font-medium">Step {i + 1}</span>
              </div>
              <h3 className="mt-3 font-semibold">{s.title}</h3>
              <p className="text-muted-foreground mt-1 flex-1 text-sm leading-relaxed">{s.body}</p>
              <Link href={s.href} className="link mt-3 inline-flex items-center gap-1 text-sm font-medium">
                {s.cta} <ArrowRight className="size-3.5" aria-hidden />
              </Link>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="row-h" className="surface p-5">
        <h2 id="row-h" className="text-lg font-semibold">Reading one scanner row</h2>
        <p className="text-muted-foreground mt-1 text-sm">
          An illustrative example (not live data). The Simple view of the Cross Scanner shows exactly these columns.
        </p>
        <div className="mt-4 overflow-x-auto rounded-lg border">
          <table className="data-table">
            <thead>
              <tr>
                <th>Option</th>
                <th>Trade</th>
                <th className="text-right">Profit / unit</th>
                <th className="text-right">Max size</th>
                <th className="text-right">Profit at max size</th>
                <th>Risk</th>
                <th className="text-right">Live for</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <div className="font-medium">BTC 50,000 Call</div>
                  <div className="text-muted-foreground text-[11px]">expires 26 Mar 2027</div>
                </td>
                <td>
                  <span className="text-series-delta">Buy on Delta</span> at 4,982
                  <span className="text-muted-foreground"> → </span>
                  <span className="text-series-venue">Sell on {venue.name}</span> at 5,040
                </td>
                <td className="text-profit text-right font-semibold">+$42.31</td>
                <td className="text-right">2.1 BTC</td>
                <td className="text-profit text-right">+$88.84</td>
                <td>
                  <RiskBadge level="high" />
                </td>
                <td className="text-right">1m 50s</td>
              </tr>
            </tbody>
          </table>
        </div>
        <dl className="mt-4 grid gap-3 text-sm md:grid-cols-2 xl:grid-cols-3">
          {[
            ["Trade", "Buy where it is cheaper (at the ask), sell where it is dearer (at the bid). Colours: blue = Delta, orange = the Indian venue."],
            ["Profit / unit", "The gap (5,040 − 4,982 = $58) minus trading and settlement fees for both legs, for 1 BTC."],
            ["Max size", "How much is available at those prices on both order books, rounded to both venues' lot size."],
            ["Risk", "High here: the profit is smaller than a normal BTC move during the 4-hour settlement gap."],
            ["Live for", "How long the edge has stayed profitable. Short-lived edges are hard to catch by hand."],
            ["Click the row", "Opens every step of the calculation, both order books, the profit by size, and the paper-trade button."],
          ].map(([k, v]) => (
            <div key={k} className="bg-muted/60 rounded-lg border p-3">
              <dt className="font-medium">{k}</dt>
              <dd className="text-muted-foreground mt-0.5 text-[13px] leading-snug">{v}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section aria-labelledby="risk-h">
        <h2 id="risk-h" className="mb-3 text-lg font-semibold">Why a gap is not guaranteed profit</h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {RISKS.map((r) => (
            <div key={r.title} className="surface p-4">
              <r.icon className="text-warn size-5" aria-hidden />
              <h3 className="mt-2 font-semibold">{r.title}</h3>
              <p className="text-muted-foreground mt-1 text-sm leading-relaxed">{r.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="more-h" className="grid gap-3 md:grid-cols-2">
        <Link href="/strategies" className="surface group flex items-start gap-3 p-4 transition-colors hover:border-white/15">
          <Layers className="text-brand mt-0.5 size-5" aria-hidden />
          <span>
            <span className="font-semibold">Strategy Scanner</span>
            <span className="text-muted-foreground block text-sm">
              Looks for option combinations whose prices break a rule that must always hold (spreads, butterflies, boxes).
            </span>
          </span>
          <ArrowRight className="text-muted-foreground ml-auto size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
        </Link>
        <Link href="/methodology" className="surface group flex items-start gap-3 p-4 transition-colors hover:border-white/15">
          <Percent className="text-brand mt-0.5 size-5" aria-hidden />
          <span>
            <span className="font-semibold">Fees & Methodology</span>
            <span className="text-muted-foreground block text-sm">
              Every fee, formula and data source, including which numbers are verified and which are assumed.
            </span>
          </span>
          <ArrowRight className="text-muted-foreground ml-auto size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
        </Link>
      </section>

      <section aria-labelledby="gloss-h">
        <h2 id="gloss-h" className="mb-3 text-lg font-semibold">Glossary</h2>
        <p className="text-muted-foreground mb-3 text-sm">
          The same explanations appear when you hover or focus the <span className="kbd">i</span> icons across the platform.
        </p>
        <dl className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {GLOSSARY_ORDER.map((k) => {
            const g = GLOSSARY[k];
            return (
              <div key={k} id={`term-${k}`} className="surface p-3">
                <dt className="text-sm font-semibold">{g.term}</dt>
                <dd className="text-muted-foreground mt-0.5 text-[13px] leading-snug">
                  {g.short}
                  {g.long && <span className="mt-1 block">{g.long}</span>}
                </dd>
              </div>
            );
          })}
        </dl>
      </section>
    </div>
  );
}
