"use client";

import { RotateCcw, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CostBreakdown } from "@/components/cost-breakdown";
import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, InfoTip, PageHeader, Segmented, StatCard, Th } from "@/components/ui-bits";
import { DASH, countdown, daysLeft, num, pct, pnlClass, qty, secondsUntil, utcDateTime } from "@/lib/format";
import {
  postJson,
  SETTLE_METHOD_LABEL,
  signedUsdt,
  usdt,
  usePaperAccountId,
  type PaperAccount,
  type PaperLeg,
  type PaperOrder,
  type PaperTrade,
} from "@/lib/paper";
import { useNow, usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

const REFRESH_MS = 10_000;

export default function PaperTradingPage() {
  const account = usePaperAccountId();
  const [refresh, setRefresh] = useState(0);
  const poll = usePoll<PaperAccount>(
    account.id ? `/api/v1/paper/accounts/${account.id}?r=${refresh}` : null,
    REFRESH_MS,
  );
  const formulas = usePoll<{ formulas: Record<string, string> }>("/api/v1/paper/methodology", 0);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | string | null>(null);
  const [venueFilter, setVenueFilter] = useState<string>("all");
  const a = poll.data;
  const shownTrades =
    a && venueFilter !== "all"
      ? a.open_trades.filter((t) => t.legs.some((l) => l.venue_code === venueFilter))
      : (a?.open_trades ?? []);

  const cancelOrder = async (o: PaperOrder) => {
    if (!account.id) return;
    setBusy(`order-${o.id}`);
    setActionError(null);
    try {
      await postJson(`/api/v1/paper/accounts/${account.id}/orders/${o.id}/cancel`);
      setRefresh((n) => n + 1);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const closeTrade = async (t: PaperTrade) => {
    if (!account.id) return;
    setBusy(t.id);
    setActionError(null);
    try {
      await postJson(`/api/v1/paper/accounts/${account.id}/trades/${t.id}/close`);
      setRefresh((n) => n + 1);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const reset = async () => {
    if (!account.id) return;
    if (!window.confirm("Reset the paper account to 5,000 USDT? All paper trades will be deleted.")) return;
    setBusy("reset");
    setActionError(null);
    try {
      await postJson(`/api/v1/paper/accounts/${account.id}/reset`);
      setRefresh((n) => n + 1);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        icon={Wallet}
        help={{
          id: "paper",
          steps: [
            <>Trade a <b>pair</b> from the <Link className="link" href="/scanner">Cross Scanner</Link> drawer, or open the <Link className="link" href="/trade">Order Book &amp; Trade</Link> page to <b>buy or sell on one exchange at a time</b> (e.g. short on Delta, long on CoinSwitch as two separate trades).</>,
            <>The trade fills at the <b>live executable prices</b> (buy at ask, sell at bid), with venue fees + GST, all in USDT. On the Order Book page you can also set <b>your own price</b> with a limit order: it waits until the market reaches it.</>,
            <>The <b>By exchange</b> cards show what you hold on each exchange separately: positions, quantities, margin, unrealised and realised P&amp;L, pending orders.</>,
            <>Open trades are marked to market every few seconds. You can <b>close</b> them early or let them <b>settle</b> automatically at expiry.</>,
            <>Your account lives in this browser only. <b>Reset</b> any time to start again with 5,000 USDT.</>,
          ],
          tip: <>Compare the P&amp;L at entry with the P&amp;L after settlement: the difference is the settlement-gap risk in action.</>,
        }}
        title="Paper Trading"
        subtitle={
          <>
            Practise the Cross Scanner opportunities with a virtual {usdt(a?.starting_usdt ?? 5000)} wallet. Simulated
            fills at live executable prices, venue fees + GST, auto-settlement at expiry, everything in USDT.{" "}
            <b>No real orders are ever placed.</b>
          </>
        }
      >
        <button
          type="button"
          onClick={reset}
          disabled={!a || busy === "reset"}
          className="btn btn-secondary"
        >
          <RotateCcw className="size-4" aria-hidden />
          Reset to {usdt(a?.starting_usdt ?? 5000)}
        </button>
      </PageHeader>

      <ErrorBanner error={account.error ?? poll.error ?? actionError} />
      {!a && !poll.error && !account.error && <Empty>Opening your paper account…</Empty>}

      {a && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Equity" value={<Amount text={usdt(a.equity_usdt)} />} sub="cash + open positions if closed now" />
            <StatCard
              label="Total P&L"
              value={<Amount text={signedUsdt(a.pnl_usdt)} />}
              valueClass={pnlClass(a.pnl_usdt)}
              sub={`${pct(a.pnl_pct, 2, true)} of ${usdt(a.starting_usdt)}`}
            />
            <StatCard label="Cash" value={<Amount text={usdt(a.cash_usdt)} />} sub="after every premium, fee and payoff" />
            <StatCard label="Margin blocked" value={<Amount text={usdt(a.margin_usdt)} />} sub="short legs · options margin formula" />
            <StatCard label="Available" value={<Amount text={usdt(a.available_usdt)} />} sub={a.reserved_usdt > 0 ? `after margin and ${usdt(a.reserved_usdt)} reserved` : "cash − blocked margin"} />
            <StatCard
              label="Closed trades"
              value={a.stats.closed ? `${a.stats.winners} / ${a.stats.closed} won` : DASH}
              sub={a.stats.win_rate != null ? `win rate ${pct(a.stats.win_rate * 100, 0)}` : "no closed trades yet"}
            />
          </div>

          <Verdict a={a} />

          {a.stats.costs_closed && (
            <CostBreakdown
              title={`All closed trades: costs on both exchanges and net ROI (${a.stats.closed} trade${a.stats.closed === 1 ? "" : "s"})`}
              columns={[{ label: "Realised", summary: a.stats.costs_closed }]}
            />
          )}

          <p className="border-brand/25 bg-brand-soft/40 text-muted-foreground rounded-xl border px-4 py-2.5 text-xs">
            <b className="text-foreground">Wallet in USDT.</b> CoinSwitch, Shark and CoinDCX trade
            in USDT; Delta Exchange India quotes options in USD, counted 1:1 as USDT (no conversion cost is modelled).
          </p>

          {a.venues.length > 0 && (
            <section>
              <h2 className="mb-2 flex items-center gap-1 text-sm font-semibold">
                By exchange <InfoTip term="venue_pnl" />
              </h2>
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {a.venues.map((v) => (
                  <VenueCard key={v.venue_code} v={v} />
                ))}
              </div>
            </section>
          )}

          {a.pending_orders.length > 0 && (
            <section>
              <h2 className="mb-2 flex items-center gap-1 text-sm font-semibold">
                Pending limit orders ({a.pending_orders.length}) <InfoTip term="limit_order" /> <InfoTip term="reserved" />
              </h2>
              <OrdersTable orders={a.pending_orders} onCancel={cancelOrder} busy={busy} />
            </section>
          )}

          <section>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Open positions ({shownTrades.length})</h2>
              {a.venues.filter((v) => v.open_positions > 0).length > 1 && (
                <Segmented
                  label="Filter open positions by exchange"
                  value={venueFilter}
                  onChange={setVenueFilter}
                  options={[
                    { value: "all", label: "All" },
                    ...a.venues.filter((v) => v.open_positions > 0).map((v) => ({ value: v.venue_code, label: v.venue_name })),
                  ]}
                />
              )}
            </div>
            {shownTrades.length === 0 ? (
              <Empty>
                No open paper trades. Trade a pair from the <Link href="/scanner" className="underline">Cross Scanner</Link>{" "}
                (&quot;Place paper trade&quot;), or buy / sell on one exchange at a time from the{" "}
                <Link href="/trade" className="underline">Order Book &amp; Trade</Link> page.
              </Empty>
            ) : (
              <div className="space-y-3">
                {shownTrades.map((t) => (
                  <TradeCard key={t.id} t={t} onClose={() => closeTrade(t)} busy={busy === t.id} />
                ))}
              </div>
            )}
          </section>

          <section>
            <h2 className="mb-2 text-sm font-semibold">Closed trades ({a.stats.closed})</h2>
            {a.closed_trades.length === 0 ? (
              <Empty>Closed and settled trades appear here with their realised P&amp;L.</Empty>
            ) : (
              <ClosedTable trades={a.closed_trades} />
            )}
          </section>

          {a.recent_orders.some((o) => o.status !== "pending") && (
            <section>
              <h2 className="mb-2 text-sm font-semibold">Limit order history</h2>
              <OrdersTable orders={a.recent_orders.filter((o) => o.status !== "pending")} />
            </section>
          )}

          <section className="grid gap-4 lg:grid-cols-2">
            <div>
              <h2 className="mb-2 text-sm font-semibold">How paper trades are calculated</h2>
              <dl className="space-y-1.5 text-xs">
                {Object.entries(formulas.data?.formulas ?? {}).map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[100px_1fr] gap-2">
                    <dt className="text-muted-foreground font-mono">{k}</dt>
                    <dd className="font-mono">{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div>
              <h2 className="mb-2 text-sm font-semibold">Limits of the simulation</h2>
              <ul className="text-muted-foreground list-disc space-y-1 pl-5 text-xs">
                {a.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

/** Did the scanner's promised edge survive? Closed trades only (realised numbers). */
function Verdict({ a }: { a: PaperAccount }) {
  const s = a.stats;
  if (!s.closed) {
    return (
      <div className="surface text-muted-foreground px-4 py-3 text-sm">
        Close or settle a few trades to see whether the scanner&apos;s edges turn into real profit after fees, slippage
        between scans and the settlement gap.
      </div>
    );
  }
  // Only Cross Scanner pairs carry a promise; single-leg orders are excluded from "captured".
  const captured = s.expected_usd_closed !== 0 ? (s.realized_pairs_usdt / s.expected_usd_closed) * 100 : null;
  return (
    <div className="surface grid gap-3 px-4 py-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
      <div>
        <div className="field-label">Scanner promised (closed)</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.expected_usd_closed))}>{signedUsdt(s.expected_usd_closed)}</div>
      </div>
      <div>
        <div className="field-label">Realised</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.realized_usdt))}>{signedUsdt(s.realized_usdt)}</div>
      </div>
      <div>
        <div className="field-label flex items-center gap-1">
          Return on capital <InfoTip term="trade_return" />
        </div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.return_on_capital_pct))}>
          {s.return_on_capital_pct != null ? pct(s.return_on_capital_pct, 2, true) : DASH}
        </div>
        <div className="text-muted-foreground text-[11px]">realised ÷ {usdt(s.capital_closed_usdt)} used</div>
      </div>
      <div>
        <div className="field-label">Edge captured</div>
        <div className="font-semibold tabular-nums">{captured != null ? pct(captured, 0) : DASH}</div>
        <div className="text-muted-foreground text-[11px]">realised ÷ promised · fees paid {usdt(s.fees_usd)}</div>
      </div>
    </div>
  );
}

function TradeCard({ t, onClose, busy }: { t: PaperTrade; onClose: () => void; busy: boolean }) {
  return (
    <div className="surface ">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-2.5">
        <div>
          <div className="font-medium">
            #{t.id} · {t.asset} {num(t.strike)} {t.option_type === "C" ? "Call" : "Put"} · {t.expiry_date}
          </div>
          <div className="text-muted-foreground text-xs">
            <RouteText t={t} /> · qty {qty(t.qty)} {t.asset} · opened {utcDateTime(t.opened_at)}
            {t.gap_hours ? ` · legs settle ${num(Math.abs(t.gap_hours), 1)} h apart` : ""}
          </div>
        </div>
        <div className="flex items-center gap-4 text-right">
          {t.kind === "pair" && (
            <div>
              <div className="field-label">Scanner net</div>
              <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.expected_net_usd))}>{signedUsdt(t.expected_net_usd)}</div>
            </div>
          )}
          <div>
            <div className="field-label">P&amp;L if closed now</div>
            <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.pnl_usdt))}>{signedUsdt(t.pnl_usdt)}</div>
          </div>
          <div>
            <div className="field-label flex items-center justify-end gap-1">
              Return <InfoTip term="trade_return" />
            </div>
            <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.return_pct))}>
              {t.return_pct != null ? pct(t.return_pct, 2, true) : DASH}
            </div>
            <div className="text-muted-foreground text-[11px] tabular-nums">
              on {usdt(t.capital_usdt)}
              {t.expected_return_pct != null && ` · expected ${pct(t.expected_return_pct, 2, true)}`}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={!t.can_close || busy}
            title={t.close_blocker ?? "Close both open legs at the current bid/ask"}
            className="btn btn-secondary"
          >
            {busy ? "Closing…" : "Close now"}
          </button>
        </div>
      </div>
      <HoldPlan t={t} />
      <div className="px-4 py-3">
        <CostBreakdown
          columns={[
            { label: "If closed now", sub: "at today's bid/ask", summary: t.costs_if_closed_now },
            { label: "If held to expiry", sub: "settles at today's forward", summary: t.costs_if_held },
          ]}
        />
      </div>
      <LegTable legs={t.legs} />
      <div className="text-muted-foreground px-4 py-2 text-[11px]">
        {t.close_blocker ? `Cannot close now: ${t.close_blocker}. ` : ""}
        Not closed manually, each leg settles automatically at its own venue&apos;s expiry
        {t.next_settlement ? ` (next: ${utcDateTime(t.next_settlement)})` : ""}.
      </div>
    </div>
  );
}

function LegTable({ legs }: { legs: PaperLeg[] }) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th>Leg</th>
          <th className="text-right">Entry</th>
          <th className="text-right">Entry cash</th>
          <th className="text-right">Now / exit</th>
          <th className="text-right">Exit cash</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {legs.map((l) => {
          const open = l.status === "open";
          const exitUsd = open ? l.now_cash_usd : l.exit_cash_usd;
          return (
            <tr key={l.id}>
              <td>
                <span className={l.data_source === "delta_india" ? "text-series-delta" : "text-series-venue"} aria-hidden>
                  ●{" "}
                </span>
                {l.side === "long" ? "Long" : "Short"} {l.venue_name}
                <div className="text-muted-foreground font-mono text-[10px]">{l.symbol}</div>
              </td>
              <td className="text-right">
                {num(l.entry_price)}
                <div className="text-muted-foreground text-[10px]">fee {num(l.entry_fee_usd, 4)} USDT</div>
              </td>
              <td className={cn("text-right", pnlClass(l.entry_cash_usd))}>{signedUsdt(l.entry_cash_usd)}</td>
              <td className="text-right">
                {num(open ? l.now_price : l.exit_price)}
                <div className="text-muted-foreground text-[10px]">
                  {open ? (l.now_basis === "executable" ? "close at bid/ask" : l.now_basis ?? "") : ""}
                </div>
              </td>
              <td className={cn("text-right", pnlClass(exitUsd))}>{signedUsdt(exitUsd)}</td>
              <td>
                <Badge variant={open ? "secondary" : l.status === "settled" ? "warning" : "secondary"}>{l.status}</Badge>
                {l.settle_method && (
                  <div className="text-muted-foreground text-[10px]">{SETTLE_METHOD_LABEL[l.settle_method] ?? l.settle_method}</div>
                )}
                {open && <div className="text-muted-foreground text-[10px]">settles {utcDateTime(l.expiry)}</div>}
                {l.margin_usdt > 0 && open && (
                  <div className="text-muted-foreground text-[10px]">
                    margin {usdt(l.margin_usdt)}
                    {l.leverage != null && ` · ${num(l.leverage, 2)}x leverage`}
                  </div>
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function ClosedTable({ trades }: { trades: PaperTrade[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="surface overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th>Trade</th>
            <th>Route</th>
            <th className="text-right">Qty</th>
            <th className="text-right">Scanner net</th>
            <th className="text-right">Realised</th>
            <Th className="text-right" term="trade_return">Return</Th>
            <th>Result</th>
            <th>Closed</th>
          </tr>
        </thead>
        <tbody>
          {trades.map((t) => (
            <ClosedRow key={t.id} t={t} expanded={open === t.id} onToggle={() => setOpen(open === t.id ? null : t.id)} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ClosedRow({ t, expanded, onToggle }: { t: PaperTrade; expanded: boolean; onToggle: () => void }) {
  const win = (t.pnl_usdt ?? 0) > 0;
  return (
    <>
      <tr className="cursor-pointer hover:bg-white/5" onClick={onToggle}>
        <td>
          <button type="button" className="text-left" aria-expanded={expanded}>
            {expanded ? "▾" : "▸"} #{t.id} {t.asset} {num(t.strike)} {t.option_type} · {t.expiry_date}
          </button>
        </td>
        <td className="text-muted-foreground text-xs">
          <RouteText t={t} />
        </td>
        <td className="text-right">{qty(t.qty)}</td>
        <td className={cn("text-right", pnlClass(t.expected_net_usd))}>
          {t.kind === "pair" ? signedUsdt(t.expected_net_usd) : <span className="text-muted-foreground text-[11px]">single leg</span>}
        </td>
        <td className={cn("text-right font-medium", pnlClass(t.pnl_usdt))}>{signedUsdt(t.pnl_usdt)}</td>
        <td className={cn("text-right font-medium", pnlClass(t.return_pct))}>
          {t.return_pct != null ? pct(t.return_pct, 2, true) : DASH}
          <div className="text-muted-foreground text-[10px]">on {usdt(t.capital_usdt)}</div>
        </td>
        <td>
          <Badge variant={win ? "secondary" : "destructive"}>{win ? "profit" : "loss"}</Badge>{" "}
          <span className="text-muted-foreground text-[11px]">{t.close_reason}</span>
        </td>
        <td className="text-muted-foreground text-xs">{utcDateTime(t.closed_at)}</td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={8} className="p-0">
            {t.costs && (
              <div className="px-3 py-3">
                <CostBreakdown columns={[{ label: "Actual", sub: t.close_reason ?? undefined, summary: t.costs }]} />
              </div>
            )}
            <LegTable legs={t.legs} />
          </td>
        </tr>
      )}
    </>
  );
}

/** Series colour of the data source behind a venue (Delta blue, CoinSwitch / Shark / CoinDCX orange). */
const sourceDot = (source: string) => (source === "delta_india" ? "bg-series-delta" : "bg-series-venue");

/** One exchange's slice of the shared wallet. */
function VenueCard({ v }: { v: PaperAccount["venues"][number] }) {
  return (
    <div className="surface p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <span className={cn("size-2.5 rounded-full", sourceDot(v.data_source))} aria-hidden />
          {v.venue_name}
        </div>
        <span className="text-muted-foreground text-[11px]">
          {v.data_source === "bybit" ? "shared order book" : "own data"}
        </span>
      </div>
      <dl className="grid grid-cols-3 gap-x-3 gap-y-1.5 text-xs">
        <Kv k="Open legs" v={String(v.open_positions)} />
        <Kv k="Long qty" v={qty(v.long_qty)} />
        <Kv k="Short qty" v={qty(v.short_qty)} />
        <Kv k="Margin" v={usdt(v.margin_usdt)} />
        <Kv k="Unrealised" v={signedUsdt(v.unrealized_usdt)} cls={pnlClass(v.unrealized_usdt)} />
        <Kv k="Realised" v={signedUsdt(v.realized_usdt)} cls={pnlClass(v.realized_usdt)} />
        <Kv k="Fees paid" v={usdt(v.fees_usdt)} />
        <Kv k="Pending orders" v={String(v.pending_orders)} />
        <Kv k="Reserved" v={usdt(v.reserved_usdt)} />
      </dl>
    </div>
  );
}

function Kv({ k, v, cls }: { k: string; v: string; cls?: string }) {
  return (
    <div>
      <dt className="text-muted-foreground text-[10px]">{k}</dt>
      <dd className={cn("font-medium tabular-nums", cls)}>{v}</dd>
    </div>
  );
}

const ORDER_STATUS: Record<PaperOrder["status"], string> = {
  pending: "waiting",
  filled: "filled",
  cancelled: "cancelled",
  expired: "expired",
};

/** Limit orders: pending ones (with Cancel) or the history. */
function OrdersTable({
  orders,
  onCancel,
  busy,
}: {
  orders: PaperOrder[];
  onCancel?: (o: PaperOrder) => void;
  busy?: number | string | null;
}) {
  return (
    <div className="surface overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th>Order</th>
            <th>Exchange</th>
            <th>Side</th>
            <th className="text-right">Qty</th>
            <th className="text-right">Limit</th>
            {onCancel ? (
              <th className="text-right">Market now</th>
            ) : (
              <th>Result</th>
            )}
            {onCancel && <th className="text-right">Reserved</th>}
            <th>Placed</th>
            {onCancel && <th />}
          </tr>
        </thead>
        <tbody>
          {orders.map((o) => {
            const [asset, expiry, strike, type] = o.contract_key.split("|");
            const touch = o.side === "buy" ? o.best_ask : o.best_bid;
            return (
              <tr key={o.id}>
                <td>
                  #{o.id} {asset} {num(Number(strike))} {type} · {expiry}
                </td>
                <td>
                  <span className="inline-flex items-center gap-1.5">
                    <span className={cn("size-2 rounded-full", sourceDot(o.data_source))} aria-hidden />
                    {o.venue_name}
                  </span>
                </td>
                <td className={o.side === "buy" ? "text-profit" : "text-loss"}>{o.side === "buy" ? "Buy" : "Sell"}</td>
                <td className="text-right">{qty(o.qty)}</td>
                <td className="text-right">{num(o.limit_price, 4)}</td>
                {onCancel ? (
                  <td className="text-right">
                    {num(touch)}
                    <div className="text-muted-foreground text-[10px]">best {o.side === "buy" ? "ask" : "bid"}</div>
                  </td>
                ) : (
                  <td>
                    <Badge variant={o.status === "filled" ? "secondary" : "outline"}>{ORDER_STATUS[o.status]}</Badge>{" "}
                    <span className="text-muted-foreground text-[11px]">
                      {o.trade_id ? `trade #${o.trade_id}` : (o.note ?? "")}
                    </span>
                  </td>
                )}
                {onCancel && <td className="text-right">{usdt(o.reserved_usdt)}</td>}
                <td className="text-muted-foreground text-xs">{utcDateTime(o.created_at)}</td>
                {onCancel && (
                  <td className="text-right">
                    <button
                      type="button"
                      className="btn btn-secondary h-7 px-2 text-xs"
                      disabled={busy === `order-${o.id}`}
                      onClick={() => onCancel(o)}
                    >
                      Cancel
                    </button>
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Big stat value with a smaller unit, so "4,997.59 USDT" stays on one line. */
function Amount({ text }: { text: string }) {
  const unit = text.endsWith(" USDT");
  return (
    <span className="whitespace-nowrap">
      {unit ? text.slice(0, -5) : text}
      {unit && <span className="text-muted-foreground ml-1 text-xs font-medium">USDT</span>}
    </span>
  );
}

/** What holding this trade to expiry should give, and how long until it is all settled. */
function HoldPlan({ t }: { t: PaperTrade }) {
  const now = useNow(30_000);
  const left = secondsUntil(t.final_settlement, now);
  return (
    <div className="bg-brand-soft/30 grid grid-cols-2 gap-x-6 gap-y-2 border-b px-4 py-2.5 text-xs sm:grid-cols-4">
      <div>
        <div className="field-label">Invested (capital tied up)</div>
        <div className="font-semibold tabular-nums">{usdt(t.capital_usdt)}</div>
        <div className="text-muted-foreground text-[11px]">premium + fees + short-leg margin</div>
      </div>
      <div>
        <div className="field-label">Expected at expiry</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(t.expected_usdt))}>
          {signedUsdt(t.expected_usdt)} ({pct(t.expected_return_pct, 2, true)})
        </div>
        <div className="text-muted-foreground text-[11px]">
          {t.expected_annualized_pct != null && t.expected_annualized_pct > 0
            ? `≈ ${pct(t.expected_annualized_pct, 1, true)} a year (simple)`
            : "if both legs settle at today's forward"}
        </div>
      </div>
      <div>
        <div className="field-label flex items-center gap-1">
          Time to expiry <InfoTip term="days_to_settle" />
        </div>
        <div className="font-semibold tabular-nums">{left != null ? countdown(left) : daysLeft(t.days_left)}</div>
        <div className="text-muted-foreground text-[11px]">all legs settled by {utcDateTime(t.final_settlement)}</div>
      </div>
      <div>
        <div className="field-label">Held so far</div>
        <div className="font-semibold tabular-nums">{daysLeft(t.held_days)}</div>
        <div className="text-muted-foreground text-[11px]">
          closing early pays the bid/ask spread again, so &quot;P&amp;L if closed now&quot; is usually below expected
        </div>
      </div>
    </div>
  );
}

/** "Buy on Delta → sell on CoinSwitch" for a pair; "Short on CoinSwitch · single leg" for one order. */
function RouteText({ t }: { t: PaperTrade }) {
  if (t.kind === "single") {
    const short = t.legs[0]?.side === "short";
    return (
      <>
        <Badge variant="outline" className="mr-1 px-1.5 py-0 text-[10px]">
          single leg
        </Badge>
        {short ? "Short (sold)" : "Long (bought)"} on {t.venue_name}
      </>
    );
  }
  return (
    <>
      Buy on {t.buy_on} → sell on {t.sell_on}
    </>
  );
}
