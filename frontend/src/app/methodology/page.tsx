"use client";

import { Calculator } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { ErrorBanner, PageHeader } from "@/components/ui-bits";
import { VenueList } from "@/components/venue-list";
import type { FeeProfile } from "@/lib/api";
import { FLAG_INFO, rate } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";

const FORMULAS: { title: string; lines: string[]; why?: string }[] = [
  {
    title: "Executable prices",
    lines: ["buy price = best ask", "sell price = best bid", "all prices per 1 unit of underlying (1 BTC / 1 ETH / 1 XAUT), USD or USDT"],
    why: "Mid or mark prices cannot be traded. Every edge on this platform uses prices you could actually hit.",
  },
  {
    title: "Cross-venue edge (Cross Scanner)",
    lines: [
      "Diff $ = sell-venue bid − buy-venue ask",
      "Diff % = Diff $ / buy price × 100",
      "Both directions are checked: buy Delta → sell venue, and buy venue → sell Delta",
    ],
  },
  {
    title: "Trading fee (per leg, per unit)",
    lines: [
      "notional fee = taker rate × spot index",
      "cap fee = premium cap × option price",
      "fee = min(notional fee, cap fee)",
      "total = fee × (1 + 18% GST)   — unless the venue's quoted rate already includes GST",
    ],
    why: "Options fees are charged on the underlying's notional, but capped at a share of the premium so cheap options are not over-charged.",
  },
  {
    title: "Settlement (delivery) fee — estimate",
    lines: [
      "intrinsic at expiry ≈ max(F − K, 0) for calls, max(K − F, 0) for puts, using today's forward F",
      "fee = min(delivery rate × index, delivery cap × intrinsic) × (1 + GST)",
      "OTM at today's forward → intrinsic 0 → fee 0",
      "CoinSwitch, Shark and CoinDCX charge no delivery fee on daily expiries",
    ],
    why: "The true fee depends on where the price settles; today's forward is the unbiased estimate.",
  },
  {
    title: "Net edge",
    lines: ["Net = Diff $ − trading fees (both legs) − estimated settlement fees (both legs)", "Net % = Net / buy price × 100"],
  },
  {
    title: "Executable size",
    lines: [
      "max qty = min(ask size on buy venue, bid size on sell venue)",
      "rounded down to the LCM of both lot steps (e.g. Delta BTC 0.001, CoinSwitch BTC 0.01 → 0.01)",
      "Net @ qty = Net × max qty",
      "Delta sizes arrive in contracts and are converted: contracts × contract value (BTC 0.001, ETH 0.01, XAUT 0.001)",
    ],
  },
  {
    title: "Settlement-gap risk",
    lines: [
      "CoinSwitch / Shark / CoinDCX settle 08:00 UTC; Delta 12:00 UTC (XAUT 16:00 UTC) → same-date contracts are NOT identical",
      "after the first leg settles, the other leg is open for the gap",
      "gap risk (1σ) = |delta of the open leg| × spot × IV × √(gap hours / 8760)",
      "edge / risk = Net / gap risk — below ~1 a normal move in the gap can erase the edge",
    ],
    why: "This is the main reason a cross-venue 'arbitrage' is not risk-free here.",
  },
  {
    title: "Paper trading (simulated, virtual 5,000 USDT)",
    lines: [
      "pair fill: long leg at best ask, short leg at best bid of the latest scan; qty ≤ top-of-book size, multiple of the common lot step",
      "single-leg fill (Order Book & Trade): market order against that venue's live order book; price = Σ(price × size taken) ÷ qty over the levels consumed (buy takes asks from the lowest, sell takes bids from the highest); slippage = |average − best| × qty; closing walks the opposite side",
      "limit order: buy at most / sell at least the limit price; it fills now only if the levels at or better than the limit cover the whole quantity (book prices, taker fee); otherwise it waits with reserve = premium + taker fee + short margin at the limit set aside, and fills at exactly the limit with the maker fee once the live book reaches it (checked every 5 s); unfilled orders expire with the contract",
      "all-in costs and net ROI: opening fees + closing fees (trading fee to close early, or settlement fee at expiry) + slippage (|average fill − best price| × qty, at opening and closing) on both exchanges = total costs; net P&L = gross − total costs; net ROI = net ÷ (premium paid + opening fees + short margin) × 100. The scanner walks both live books at each size; paper trades use their recorded fills",
      "leverage when selling: position value = index × qty; the exchange margin formula is the minimum margin, so max leverage = position value ÷ minimum margin; at leverage L the margin posted is max(position value ÷ L, minimum); risk shown = underlying price at expiry where the loss equals the margin (put: strike − premium − margin per unit; call: strike + premium + margin per unit) and max loss (put: (strike − premium) × qty; call: unlimited)",
      "per-exchange P&L: every leg counts on the exchange it traded on; unrealised = open legs if closed now, realised = closed or settled legs; available = cash − margin − reserved",
      "order book: spread = best ask − best bid (% of mid); depth = Σ size per side; imbalance = (bid size − ask size) ÷ (bid size + ask size)",
      "wallet in USDT: CoinSwitch / Shark / CoinDCX legs settle in USDT; Delta India's USD amounts count 1:1 (assumption: 1 USD = 1 USDT)",
      "margin per short leg (standard published options margin formula) = max(max(MaxIM × index − OTM amount, MinIM × index) + max(price, mark), MM × index + mark + 0.2% × index) × qty; BTC/ETH 10%/5%, XAUT 15%/10%; Delta India publishes none, so the same rule is assumed",
      "return on capital = net ÷ (premium paid + fees + short margin); annualised = return × 365 ÷ days to the last settlement (simple)",
      "close now: long sells at bid, short buys at ask, trading fee + GST again",
      "expiry: each leg settles at its own time; Delta = official settlement price, CoinSwitch / Shark / CoinDCX = est. 30-min index average",
      "trade P&L (USDT) = sum of every leg cash flow; return % = P&L ÷ capital tied up (premium + fees + margin)",
    ],
    why: "Shows whether a scanner edge survives the round trip: spread on exit, fees on both sides and the settlement gap.",
  },
  {
    title: "Implied volatility & greeks (Black-76, r = 0)",
    lines: [
      "IV solved from bid, ask and mid with Brent's method on each expiry's forward",
      "forward: CoinSwitch / Shark / CoinDCX = the order book's underlying price; Delta = put-call parity F = K + C_mid − P_mid (median of the 3 most ATM strikes), spot index as fallback",
      "greeks from mid IV (exchange mark IV as fallback)",
      "vega per 1 vol point; theta per calendar day",
      "IV and greeks are float model outputs; all money stays Decimal on the server",
    ],
  },
  {
    title: "Strategy bounds (Strategy Scanner)",
    lines: [
      "Vertical monotonicity: C(K1) ≥ C(K2) and P(K1) ≤ P(K2) for K1 < K2",
      "Vertical bound: C(K1) − C(K2) ≤ K2 − K1 (puts alike)",
      "Butterfly convexity: C(K2) ≤ w·C(K1) + (1−w)·C(K3), w = (K3−K2)/(K3−K1)",
      "Box: (C1 − C2) + (P2 − P1) pays K2 − K1 at expiry; implied yield = (width / cost − 1) / years",
      "Calendar (soft): near time value (bid − intrinsic at near F) should not exceed far time value (ask − intrinsic at far F)",
      "Cross-venue synthetic: F = K + C − P bought on one venue and sold on the other",
    ],
  },
  {
    title: "Synthetic forward & basis",
    lines: [
      "buy F = K + C.ask − P.bid ; sell F = K + C.bid − P.ask (best strike chosen for each)",
      "basis = synthetic mid / spot index − 1 ; annualized = basis × 365 / days",
    ],
  },
];

export default function MethodologyPage() {
  const fees = usePoll<FeeProfile[]>("/api/v1/fees", 0);

  return (
    <div className="max-w-6xl space-y-6">
      <PageHeader icon={Calculator} title="Fees & Methodology" subtitle="Every number on this platform, and where it comes from: fees, formulas, data sources and their confidence." />

      <section>
        <h2 className="mb-2 text-base font-semibold">Fee profiles</h2>
        <ErrorBanner error={fees.error} />
        <div className="surface overflow-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Venue</th>
                <th>Status</th>
                <th className="text-right">Taker</th>
                <th className="text-right">Maker</th>
                <th className="text-right">Premium cap</th>
                <th className="text-right">Delivery rate</th>
                <th className="text-right">Delivery cap</th>
                <th>Daily exempt</th>
                <th>GST</th>
                <th>Source / notes</th>
              </tr>
            </thead>
            <tbody>
              {(fees.data ?? []).map((f) => (
                <tr key={f.venue_code}>
                  <td className="font-medium">{f.label}</td>
                  <td>
                    <Badge variant={f.verified ? "success" : "warning"}>{f.verified ? "✓ verified" : "! assumed"}</Badge>
                  </td>
                  <td className="text-right">{rate(f.taker_rate)}</td>
                  <td className="text-right">{rate(f.maker_rate)}</td>
                  <td className="text-right">{rate(f.premium_cap)}</td>
                  <td className="text-right">{rate(f.delivery_rate)}</td>
                  <td className="text-right">{rate(f.delivery_cap)}</td>
                  <td>{f.daily_delivery_exempt ? "yes" : "no"}</td>
                  <td>{f.gst_included ? "included in rate" : `+${rate(f.gst_rate)}`}</td>
                  <td className="text-muted-foreground max-w-md min-w-80 text-xs leading-relaxed break-words whitespace-normal [overflow-wrap:anywhere]">
                    {f.source}
                    {f.notes && <div className="mt-0.5">{f.notes}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-muted-foreground mt-1 text-[11px]">
          “Assumed” values come from public pages or app defaults that could not be confirmed. Treat their net edges as estimates. Deposit,
          withdrawal and USD/USDT conversion costs are not included.
        </p>
      </section>

      <section>
        <h2 className="mb-2 text-base font-semibold">Formulas</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {FORMULAS.map((f) => (
            <div key={f.title} className="surface  p-3">
              <h3 className="mb-1.5 text-sm font-semibold">{f.title}</h3>
              <ul className="space-y-1 font-mono text-xs">
                {f.lines.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
              {f.why && <p className="text-muted-foreground mt-2 text-xs">{f.why}</p>}
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-base font-semibold">Row flags</h2>
        <div className="surface ">
          <table className="data-table">
            <tbody>
              {Object.entries(FLAG_INFO).map(([k, f]) => (
                <tr key={k}>
                  <td className="w-32">
                    <Badge variant={f.tone === "destructive" ? "destructive" : f.tone === "warning" ? "warning" : "secondary"}>{f.label}</Badge>
                  </td>
                  <td className="text-muted-foreground whitespace-normal">{f.help}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-base font-semibold">Data sources & venues</h2>
        <p className="text-muted-foreground mb-3 text-sm">
          Market data comes from public sources only. Delta Exchange India is read from its own order book. CoinSwitch, Shark Exchange
          and CoinDCX are shown with the shared options order book that the evidence points to as their liquidity source. The
          confidence label says how strong that evidence is. These are not first-party quotes from those apps, so their own apps may
          show slightly different prices.
        </p>
        <VenueList />
      </section>
    </div>
  );
}
