"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import type { UTCTimestamp } from "lightweight-charts";

import { TimeSeriesChart, type TimePoint } from "@/components/charts/time-series-chart";
import { CostBreakdown } from "@/components/cost-breakdown";
import { PaperTradePanel } from "@/components/paper-trade-panel";
import { Badge } from "@/components/ui/badge";
import { ErrorBanner, FlagBadges } from "@/components/ui-bits";
import type { VenueCode } from "@/components/venue-context";
import { apiPath, type Book, type CrossDetail, type Direction, type HistoryResponse, type Leg, type QuoteDetail } from "@/lib/api";
import { DASH, daysLeft, iv, num, pct, pnlClass, qty, signedUsd, usd, utcDateTime } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

export function CrossDetailDrawer({
  pairKey,
  direction,
  venueCode,
  onClose,
}: {
  pairKey: string;
  direction: Direction;
  venueCode: VenueCode;
  onClose: () => void;
}) {
  const [refresh, setRefresh] = useState(0);
  const [minutes, setMinutes] = useState(240);
  const detail = usePoll<CrossDetail>(
    apiPath("/api/v1/scanner/cross/detail", { key: pairKey, direction, venue: venueCode, r: refresh }),
    0,
  );
  const history = usePoll<HistoryResponse>(apiPath("/api/v1/history/pair", { key: pairKey, minutes }), 60_000);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const d = detail.stale ? null : detail.data;

  const series = useMemo<TimePoint[]>(() => {
    const pts = history.data?.points ?? [];
    const out: TimePoint[] = [];
    for (const p of pts) {
      const sell = direction === "buy_delta" ? p.venue_bid : p.delta_bid;
      const buy = direction === "buy_delta" ? p.delta_ask : p.venue_ask;
      if (sell == null || buy == null) continue;
      out.push({ time: Math.floor(new Date(p.time).getTime() / 1000) as UTCTimestamp, value: sell - buy });
    }
    return out;
  }, [history.data, direction]);

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Opportunity detail">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div className="bg-background relative flex h-full w-full max-w-3xl flex-col overflow-y-auto border-l shadow-2xl">
        <div className="bg-background sticky top-0 z-10 flex items-start justify-between gap-3 border-b px-5 py-3">
          <div>
            <div className="text-muted-foreground text-xs">{direction === "buy_delta" ? "Buy Delta → sell venue" : "Buy venue → sell Delta"}</div>
            <h2 className="text-lg font-semibold">{pairKey.replaceAll("|", " · ")}</h2>
          </div>
          <div className="flex gap-2">
            <Link href={`/trade?key=${encodeURIComponent(pairKey)}`} className="btn btn-secondary">
              Full order books
            </Link>
            <button type="button" className="btn btn-secondary" onClick={() => setRefresh((n) => n + 1)}>
              ↻ Refresh
            </button>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              ✕ Close
            </button>
          </div>
        </div>

        <div className="space-y-5 px-5 py-4">
          <ErrorBanner error={detail.error} />
          {!d && !detail.error && <div className="text-muted-foreground py-10 text-center text-sm">Loading calculation and live order books…</div>}
          {d && (
            <>
              <Summary d={d} />
              <PaperTradePanel
                pairKey={pairKey}
                direction={direction}
                venueCode={venueCode}
                defaultQty={d.profit_ladder[0]?.qty ?? null}
              />
              {d.costs && (
                <CostBreakdown
                  title={`All-in costs at ${qty(d.costs.qty)} ${d.row.asset} (held to expiry)`}
                  columns={[
                    {
                      label: "Estimate",
                      sub: d.costs.book_based ? "slippage from live books" : "best price assumed",
                      summary: d.costs,
                    },
                  ]}
                />
              )}
              <Steps d={d} />
              <QuoteCompare a={d.delta_quote} b={d.venue_quote} />
              <section>
                <H>Live order books (top 10)</H>
                <div className="grid gap-3 md:grid-cols-2">
                  {d.books.map((b, i) => (
                    <BookView key={b.symbol} book={b} color={i === 0 ? "text-series-delta" : "text-series-venue"} />
                  ))}
                </div>
              </section>
              <section>
                <H>Profit ladder — net after fees and slippage by trade size</H>
                <div className="overflow-x-auto">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th className="text-right">Quantity (underlying)</th>
                        <th className="text-right">Net (fees only)</th>
                        <th className="text-right">Slippage</th>
                        <th className="text-right">Total costs</th>
                        <th className="text-right">Net profit</th>
                        <th className="text-right">Net ROI</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.profit_ladder.map((p) => (
                        <tr key={p.qty} className={p.complete ? undefined : "opacity-50"}>
                          <td className="text-right">
                            {qty(p.qty)}
                            {p.qty === d.row.max_qty && <div className="text-muted-foreground text-[10px]">best-level size</div>}
                          </td>
                          <td className={cn("text-right", pnlClass(p.net))}>{signedUsd(p.net)}</td>
                          <td className="text-right">{p.slippage == null ? "—" : usd(p.slippage)}</td>
                          <td className="text-right">{p.total_costs == null ? "—" : usd(p.total_costs)}</td>
                          <td className={cn("text-right font-medium", pnlClass(p.net_after_costs))}>
                            {p.net_after_costs == null ? "—" : signedUsd(p.net_after_costs)}
                          </td>
                          <td className={cn("text-right", pnlClass(p.roi_pct))}>{pct(p.roi_pct, 2, true)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="text-muted-foreground mt-1 text-[11px]">
                  Each size is walked through both live order books: up to the best-level size there is no slippage; beyond
                  it the average fill gets worse and the edge shrinks. Costs = opening fees + settlement fees + slippage on
                  both exchanges. Faded rows are bigger than the books shown.
                </p>
              </section>
            </>
          )}

          <section>
            <div className="mb-2 flex items-center justify-between">
              <H className="mb-0">Diff $ history (sell bid − buy ask)</H>
              <select aria-label="History window" className="control h-7 text-xs" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>
                <option value={60}>1 h</option>
                <option value={240}>4 h</option>
                <option value={1440}>24 h</option>
                <option value={10080}>7 d</option>
              </select>
            </div>
            {series.length > 1 ? (
              <TimeSeriesChart data={series} color="#00a888" zeroLine ariaLabel="Executable price difference over time" />
            ) : (
              <p className="text-muted-foreground text-sm">
                History builds up as snapshots are stored (every 60 s). {series.length} point(s) so far.
              </p>
            )}
          </section>

          {d && (
            <>
              <section>
                <H>Formulas</H>
                <dl className="space-y-1.5 text-xs">
                  {Object.entries(d.formulas).map(([k, v]) => (
                    <div key={k} className="grid grid-cols-[110px_1fr] gap-2">
                      <dt className="text-muted-foreground font-mono">{k}</dt>
                      <dd className="font-mono">{v}</dd>
                    </div>
                  ))}
                </dl>
              </section>
              <section>
                <H>Notes & caveats</H>
                <ul className="text-muted-foreground list-disc space-y-1 pl-5 text-xs">
                  {d.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function H({ children, className }: { children: React.ReactNode; className?: string }) {
  return <h3 className={cn("mb-2 text-sm font-semibold", className)}>{children}</h3>;
}

function Summary({ d }: { d: CrossDetail }) {
  const r = d.row;
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <Tile label="Gross diff" value={signedUsd(r.diff)} cls={pnlClass(r.diff)} />
      <Tile label="Total fees" value={usd(r.trading_fees + r.settlement_fees)} />
      <Tile label="Net / unit" value={signedUsd(r.net)} cls={pnlClass(r.net)} />
      <Tile label={`Net @ ${qty(r.max_qty)}`} value={signedUsd(r.net_at_qty)} cls={pnlClass(r.net_at_qty)} />
      <div className="col-span-full flex flex-wrap items-center gap-2 text-xs">
        <FlagBadges flags={r.flags} />
      </div>
    </div>
  );
}

function Tile({ label, value, cls }: { label: string; value: string; cls?: string }) {
  return (
    <div className="bg-card rounded-md border px-3 py-2">
      <div className="field-label">{label}</div>
      <div className={cn("text-lg font-semibold tabular-nums", cls)}>{value}</div>
    </div>
  );
}

/** Step-by-step: every number the net is built from, in order. */
function Steps({ d }: { d: CrossDetail }) {
  const r = d.row;
  const buy = d.legs.find((l) => l.side === "buy");
  const sell = d.legs.find((l) => l.side === "sell");
  const tradingTotal = r.trading_fees;
  const settleTotal = r.settlement_fees;
  return (
    <section>
      <H>Step-by-step calculation (per 1 unit of underlying)</H>
      <ol className="bg-card space-y-3 rounded-lg border p-4 text-xs tabular-nums">
        <Step n={1} title="Gross edge">
          <Eq>
            sell on {sell?.venue_name} at bid <b>{num(r.sell_price)}</b> − buy on {buy?.venue_name} at ask <b>{num(r.buy_price)}</b> ={" "}
            <b className={pnlClass(r.diff)}>{signedUsd(r.diff)}</b> ({num(r.diff_pct, 3)}% of buy price)
          </Eq>
        </Step>
        {d.legs.map((l, i) => (
          <Step key={l.symbol} n={2 + i} title={`${l.side === "buy" ? "Buy" : "Sell"} leg fees — ${l.venue_name}`}>
            <LegFees leg={l} />
          </Step>
        ))}
        <Step n={2 + d.legs.length} title="Net edge">
          <Eq>
            {signedUsd(r.diff)} − trading {usd(tradingTotal, 4)} − settlement {usd(settleTotal, 4)} ={" "}
            <b className={pnlClass(r.net)}>{signedUsd(r.net, 4)}</b>
          </Eq>
        </Step>
        <Step n={3 + d.legs.length} title="Capital needed and return (per unit)">
          <Eq>
            premium paid {usd(r.buy_price)} + trading fees {usd(r.trading_fees, 4)} + short-leg margin{" "}
            {usd(r.margin_unit)} = <b>{usd(r.capital_unit)}</b> capital
          </Eq>
          <Eq>
            return = {signedUsd(r.net, 4)} ÷ {usd(r.capital_unit)} ={" "}
            <b className={pnlClass(r.net)}>{pct(r.roc_pct, 2, true)}</b> in {daysLeft(r.days_to_settle)}
            {r.annualized_pct != null && <> (≈ {pct(r.annualized_pct, 0, true)} a year, simple)</>}
          </Eq>
          <p className="text-muted-foreground mt-1 text-[11px]">
            On the premium alone it would read {pct(r.net_pct, 1, true)}, but selling the other leg blocks margin
            (Bybit&apos;s published formula; assumed for Delta India), so that figure overstates the return.
          </p>
        </Step>
        <Step n={4 + d.legs.length} title="Executable size">
          <Eq>
            min({buy?.venue_name} ask size {qty(buy?.qty_available)}, {sell?.venue_name} bid size {qty(sell?.qty_available)}),
            rounded down to the common lot step (LCM of {qty(d.delta_quote.lot_step)} and {qty(d.venue_quote.lot_step)}) ={" "}
            <b>{qty(r.max_qty)}</b>
          </Eq>
          <Eq>
            net @ size = {signedUsd(r.net, 4)} × {qty(r.max_qty)} = <b className={pnlClass(r.net_at_qty)}>{signedUsd(r.net_at_qty)}</b>
          </Eq>
        </Step>
        <Step n={5 + d.legs.length} title="Settlement-gap risk">
          {r.gap_hours ? (
            <>
              <Eq>
                legs settle {num(Math.abs(r.gap_hours), 1)} h apart. 1σ move of the open leg = |Δ| × spot × IV × √(hours / 8760) ≈{" "}
                <b>{usd(r.gap_risk_1sigma, 2)}</b>
              </Eq>
              <Eq>
                edge / risk = {signedUsd(r.net)} / {usd(r.gap_risk_1sigma)} ={" "}
                <b className={r.edge_to_risk != null && r.edge_to_risk < 1 ? "text-warn" : undefined}>{num(r.edge_to_risk, 3)}</b>
                {r.edge_to_risk != null && r.edge_to_risk < 1 && " — a normal move in the gap can wipe out the edge"}
              </Eq>
            </>
          ) : (
            <Eq>Both legs settle at the same time: no gap risk.</Eq>
          )}
        </Step>
      </ol>
    </section>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[22px_1fr] gap-2">
      <span className="bg-secondary flex size-5 items-center justify-center rounded-full text-[10px] font-semibold">{n}</span>
      <div className="space-y-1">
        <div className="text-foreground font-medium">{title}</div>
        {children}
      </div>
    </li>
  );
}

function Eq({ children }: { children: React.ReactNode }) {
  return <div className="text-muted-foreground leading-relaxed [&_b]:text-foreground [&_b]:font-semibold">{children}</div>;
}

function LegFees({ leg }: { leg: Leg }) {
  const t = leg.trading_fee;
  const s = leg.settlement_fee;
  return (
    <>
      <div className="text-muted-foreground">
        {leg.symbol} · {leg.side} {num(leg.price)} · settles {utcDateTime(leg.expiry)}
        {leg.is_daily && <Badge variant="secondary" className="ml-1">daily</Badge>}
      </div>
      <Eq>
        trading = min(taker rate × index {num(leg.fee_index)} = <b>{num(t.notional_fee, 4)}</b>, premium cap × price ={" "}
        <b>{num(t.cap_fee, 4)}</b>) = {num(t.fee_before_gst, 4)}
        {t.capped && " (capped)"} + GST {num(t.gst, 4)} = <b>{usd(t.total, 4)}</b>
      </Eq>
      <Eq>
        settlement (est.) = intrinsic at forward {num(leg.settlement_value_est)} → min(delivery rate × index ={" "}
        {num(s.notional_fee, 4)}, cap × intrinsic = {num(s.cap_fee, 4)}) + GST {num(s.gst, 4)} = <b>{usd(s.total, 4)}</b>
        {leg.settlement_value_est === 0 && " (expires worthless at today’s forward → no delivery fee)"}
      </Eq>
    </>
  );
}

function QuoteCompare({ a, b }: { a: QuoteDetail; b: QuoteDetail }) {
  const rows: [string, (q: QuoteDetail) => string][] = [
    ["Symbol", (q) => q.symbol],
    ["Settlement", (q) => utcDateTime(q.expiry)],
    ["Bid × size", (q) => `${num(q.bid)} × ${qty(q.bid_qty)}`],
    ["Ask × size", (q) => `${num(q.ask)} × ${qty(q.ask_qty)}`],
    ["Mark", (q) => num(q.mark)],
    ["Spot index", (q) => num(q.index)],
    ["Forward used", (q) => num(q.model_forward)],
    ["Lot step", (q) => qty(q.lot_step)],
    ["Time to expiry", (q) => (q.model_t_years != null ? `${num(q.model_t_years * 365, 2)} d` : DASH)],
    ["IV bid / mid / ask (model)", (q) => `${iv(q.model_iv_bid)} / ${iv(q.model_iv_mid)} / ${iv(q.model_iv_ask)}`],
    ["IV mark (exchange)", (q) => iv(q.exch_mark_iv)],
    ["Delta (model / exch.)", (q) => `${num(q.model_delta, 4)} / ${num(q.exch_delta, 4)}`],
    ["Gamma", (q) => num(q.model_gamma, 8)],
    ["Vega (per vol pt)", (q) => num(q.model_vega, 2)],
    ["Theta (per day)", (q) => num(q.model_theta, 2)],
    ["Quote time", (q) => utcDateTime(q.quote_time)],
  ];
  return (
    <section>
      <H>Quotes side by side (Black-76, r = 0)</H>
      <table className="data-table">
        <thead>
          <tr>
            <th />
            <th className="text-right">
              <span className="text-series-delta">●</span> {a.venue_name}
            </th>
            <th className="text-right">
              <span className="text-series-venue">●</span> {b.venue_name} <span className="opacity-60">(Bybit)</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, f]) => (
            <tr key={label}>
              <td className="text-muted-foreground">{label}</td>
              <td className="text-right">{f(a)}</td>
              <td className="text-right">{f(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function BookView({ book, color }: { book: Book; color: string }) {
  const n = Math.max(book.bids.length, book.asks.length);
  return (
    <div className="bg-card rounded-md border">
      <div className="border-b px-2 py-1.5 text-xs font-medium">
        <span className={color}>●</span> {book.venue_name} <span className="text-muted-foreground font-mono">{book.symbol}</span>
      </div>
      {book.error ? (
        <p className="text-loss p-2 text-xs">Order book unavailable: {book.error}</p>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th className="text-right">Bid size</th>
              <th className="text-right">Bid</th>
              <th className="text-right">Ask</th>
              <th className="text-right">Ask size</th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: n }, (_, i) => (
              <tr key={i}>
                <td className="text-muted-foreground text-right">{qty(book.bids[i]?.size)}</td>
                <td className="text-profit text-right">{num(book.bids[i]?.price)}</td>
                <td className="text-loss text-right">{num(book.asks[i]?.price)}</td>
                <td className="text-muted-foreground text-right">{qty(book.asks[i]?.size)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
