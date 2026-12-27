"use client";

import { RotateCcw, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Empty, ErrorBanner, InfoTip, PageHeader, StatCard, Th } from "@/components/ui-bits";
import { DASH, num, pct, pnlClass, qty, signedUsd, usd, utcDateTime } from "@/lib/format";
import {
  inr,
  postJson,
  SETTLE_METHOD_LABEL,
  signedInr,
  usePaperAccountId,
  type PaperAccount,
  type PaperLeg,
  type PaperTrade,
} from "@/lib/paper";
import { usePoll } from "@/lib/use-poll";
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
  const [busy, setBusy] = useState<number | "reset" | null>(null);
  const a = poll.data;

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
    if (!window.confirm("Reset the paper account to ₹2,00,000? All paper trades will be deleted.")) return;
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
            <>Open the <Link className="link" href="/scanner">Cross Scanner</Link>, click an opportunity and use <b>Paper trade this pair</b> in the drawer.</>,
            <>The trade fills at the <b>live executable prices</b> (buy at ask, sell at bid), with venue fees + GST, converted to INR at each venue&apos;s own rate.</>,
            <>Open trades are marked to market every few seconds. You can <b>close</b> them early or let them <b>settle</b> automatically at expiry.</>,
            <>Your account lives in this browser only. <b>Reset</b> any time to start again with ₹2,00,000.</>,
          ],
          tip: <>Compare the P&amp;L at entry with the P&amp;L after settlement: the difference is the settlement-gap risk in action.</>,
        }}
        title="Paper Trading"
        subtitle={
          <>
            Practise the Cross Scanner opportunities with a virtual {inr(a?.starting_inr ?? 200000)}. Simulated fills at
            live executable prices, venue fees + GST, each venue&apos;s own INR rate, auto-settlement at expiry.{" "}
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
          Reset to {inr(a?.starting_inr ?? 200000)}
        </button>
      </PageHeader>

      <ErrorBanner error={account.error ?? poll.error ?? actionError} />
      {!a && !poll.error && !account.error && <Empty>Opening your paper account…</Empty>}

      {a && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Equity" value={inr(a.equity_inr)} sub="cash + open positions if closed now" />
            <StatCard
              label="Total P&L"
              value={signedInr(a.pnl_inr)}
              valueClass={pnlClass(a.pnl_inr)}
              sub={`${pct(a.pnl_pct, 2, true)} of ${inr(a.starting_inr)}`}
            />
            <StatCard label="Cash" value={inr(a.cash_inr)} sub="after every premium, fee and payoff" />
            <StatCard label="Margin blocked" value={inr(a.margin_inr)} sub={`short legs · ${num(a.margin_rate * 100)}% of notional (assumed)`} />
            <StatCard label="Available" value={inr(a.available_inr)} sub="cash − blocked margin" />
            <StatCard
              label="Closed trades"
              value={a.stats.closed ? `${a.stats.winners} / ${a.stats.closed} won` : DASH}
              sub={a.stats.win_rate != null ? `win rate ${pct(a.stats.win_rate * 100, 0)}` : "no closed trades yet"}
            />
          </div>

          <Verdict a={a} />

          <section>
            <h2 className="mb-2 text-sm font-semibold">INR conversion by venue</h2>
            <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-4">
              {a.fx.rates.map((r) => (
                <div key={r.venue_code} className="surface  px-3 py-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium">{r.venue_name}</span>
                    <Badge variant={r.kind === "proxy" ? "warning" : "secondary"}>{r.kind}</Badge>
                  </div>
                  <div className="mt-1 text-lg font-semibold tabular-nums">
                    {r.bid === r.ask ? `₹${num(r.bid, 2)}` : `₹${num(r.bid, 2)} / ₹${num(r.ask, 2)}`}
                    <span className="text-muted-foreground ml-1 text-xs font-normal">per 1 {r.pair.split("/")[0]}</span>
                  </div>
                  <p className="text-muted-foreground mt-1 text-[11px] leading-snug">{r.note}</p>
                </div>
              ))}
            </div>
            {a.fx.usdt_inr_error && (
              <p className="text-loss mt-2 text-xs">
                USDT/INR rate unavailable ({a.fx.usdt_inr_error}): trades on Bybit-backed venues are paused until it
                returns.
              </p>
            )}
            <p className="text-muted-foreground mt-2 text-[11px]">
              Money received converts at the bid, money paid at the ask. Because Delta books USD at a fixed ₹85 while
              USDT trades near the market rate, a cross trade can win in USD and lose in INR (or the reverse).
            </p>
          </section>

          <section>
            <h2 className="mb-2 text-sm font-semibold">Open positions ({a.open_trades.length})</h2>
            {a.open_trades.length === 0 ? (
              <Empty>
                No open paper trades. Open a row in the <Link href="/scanner" className="underline">Cross Scanner</Link>{" "}
                and use &quot;Place paper trade&quot;.
              </Empty>
            ) : (
              <div className="space-y-3">
                {a.open_trades.map((t) => (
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
        between scans, the settlement gap and INR conversion.
      </div>
    );
  }
  const captured = s.expected_usd_closed !== 0 ? (s.realized_usd / s.expected_usd_closed) * 100 : null;
  return (
    <div className="surface grid gap-3 px-4 py-3 text-sm sm:grid-cols-2 lg:grid-cols-5">
      <div>
        <div className="field-label">Scanner promised (closed)</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.expected_usd_closed))}>{signedUsd(s.expected_usd_closed)}</div>
      </div>
      <div>
        <div className="field-label">Realised (USD)</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.realized_usd))}>{signedUsd(s.realized_usd)}</div>
      </div>
      <div>
        <div className="field-label">Realised (INR)</div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.realized_inr))}>{signedInr(s.realized_inr)}</div>
      </div>
      <div>
        <div className="field-label flex items-center gap-1">
          Return on capital <InfoTip term="trade_return" />
        </div>
        <div className={cn("font-semibold tabular-nums", pnlClass(s.return_on_capital_pct))}>
          {s.return_on_capital_pct != null ? pct(s.return_on_capital_pct, 2, true) : DASH}
        </div>
        <div className="text-muted-foreground text-[11px]">realised INR ÷ {inr(s.capital_closed_inr)} used</div>
      </div>
      <div>
        <div className="field-label">Edge captured</div>
        <div className="font-semibold tabular-nums">{captured != null ? pct(captured, 0) : DASH}</div>
        <div className="text-muted-foreground text-[11px]">realised USD ÷ promised USD · fees paid {usd(s.fees_usd)}</div>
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
            Buy on {t.buy_on} → sell on {t.sell_on} · qty {qty(t.qty)} · opened {utcDateTime(t.opened_at)}
            {t.gap_hours ? ` · legs settle ${num(Math.abs(t.gap_hours), 1)} h apart` : ""}
          </div>
        </div>
        <div className="flex items-center gap-4 text-right">
          <div>
            <div className="field-label">Scanner net</div>
            <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.expected_net_usd))}>{signedUsd(t.expected_net_usd)}</div>
          </div>
          <div>
            <div className="field-label">P&amp;L if closed now</div>
            <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.pnl_inr))}>{signedInr(t.pnl_inr)}</div>
            <div className={cn("text-[11px] tabular-nums", pnlClass(t.pnl_usd))}>{signedUsd(t.pnl_usd)}</div>
          </div>
          <div>
            <div className="field-label flex items-center justify-end gap-1">
              Return <InfoTip term="trade_return" />
            </div>
            <div className={cn("text-sm font-semibold tabular-nums", pnlClass(t.return_pct))}>
              {t.return_pct != null ? pct(t.return_pct, 2, true) : DASH}
            </div>
            <div className="text-muted-foreground text-[11px] tabular-nums">
              on {inr(t.capital_inr)}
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
          const exitInr = open ? l.now_cash_inr : l.exit_cash_inr;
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
                <div className="text-muted-foreground text-[10px]">fee {usd(l.entry_fee_usd, 4)} · ₹{num(l.entry_fx, 2)}</div>
              </td>
              <td className={cn("text-right", pnlClass(l.entry_cash_inr))}>
                {signedInr(l.entry_cash_inr)}
                <div className="text-[10px]">{signedUsd(l.entry_cash_usd)}</div>
              </td>
              <td className="text-right">
                {num(open ? l.now_price : l.exit_price)}
                <div className="text-muted-foreground text-[10px]">
                  {open ? (l.now_basis === "executable" ? "close at bid/ask" : l.now_basis ?? "") : l.exit_fx ? `₹${num(l.exit_fx, 2)}` : ""}
                </div>
              </td>
              <td className={cn("text-right", pnlClass(exitInr))}>
                {signedInr(exitInr)}
                <div className="text-[10px]">{signedUsd(exitUsd)}</div>
              </td>
              <td>
                <Badge variant={open ? "secondary" : l.status === "settled" ? "warning" : "secondary"}>{l.status}</Badge>
                {l.settle_method && (
                  <div className="text-muted-foreground text-[10px]">{SETTLE_METHOD_LABEL[l.settle_method] ?? l.settle_method}</div>
                )}
                {open && <div className="text-muted-foreground text-[10px]">settles {utcDateTime(l.expiry)}</div>}
                {l.margin_inr > 0 && open && (
                  <div className="text-muted-foreground text-[10px]">margin {inr(l.margin_inr)}</div>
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
            <th className="text-right">Realised USD</th>
            <th className="text-right">Realised INR</th>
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
  const win = (t.pnl_inr ?? 0) > 0;
  return (
    <>
      <tr className="cursor-pointer hover:bg-white/5" onClick={onToggle}>
        <td>
          <button type="button" className="text-left" aria-expanded={expanded}>
            {expanded ? "▾" : "▸"} #{t.id} {t.asset} {num(t.strike)} {t.option_type} · {t.expiry_date}
          </button>
        </td>
        <td className="text-muted-foreground text-xs">
          {t.buy_on} → {t.sell_on}
        </td>
        <td className="text-right">{qty(t.qty)}</td>
        <td className={cn("text-right", pnlClass(t.expected_net_usd))}>{signedUsd(t.expected_net_usd)}</td>
        <td className={cn("text-right", pnlClass(t.pnl_usd))}>{signedUsd(t.pnl_usd)}</td>
        <td className={cn("text-right font-medium", pnlClass(t.pnl_inr))}>{signedInr(t.pnl_inr)}</td>
        <td className={cn("text-right font-medium", pnlClass(t.return_pct))}>
          {t.return_pct != null ? pct(t.return_pct, 2, true) : DASH}
          <div className="text-muted-foreground text-[10px]">on {inr(t.capital_inr)}</div>
        </td>
        <td>
          <Badge variant={win ? "secondary" : "destructive"}>{win ? "profit" : "loss"}</Badge>{" "}
          <span className="text-muted-foreground text-[11px]">{t.close_reason}</span>
        </td>
        <td className="text-muted-foreground text-xs">{utcDateTime(t.closed_at)}</td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={9} className="p-0">
            <LegTable legs={t.legs} />
          </td>
        </tr>
      )}
    </>
  );
}
