"use client";

import { InfoTip } from "@/components/ui-bits";
import type { CostSummary } from "@/lib/api";
import { pct, pnlClass } from "@/lib/format";
import { signedUsdt, usdt } from "@/lib/paper";
import { cn } from "@/lib/utils";

export type CostColumn = { label: string; sub?: string; summary: CostSummary | null };

/** Small amounts (fees of a few cents) keep 4 decimals so they never read as 0.00. */
const amt = (v: number) => (Math.abs(v) > 0 && Math.abs(v) < 1 ? `${v.toFixed(4)} USDT` : usdt(v));
const minus = (v: number) => (v === 0 ? usdt(0) : `−${amt(v)}`);

/**
 * Gross → every trading cost on both exchanges → net P&L and net ROI, for one or more scenarios
 * (e.g. "If closed now" vs "If held to expiry"), plus the per-exchange split of the costs.
 */
export function CostBreakdown({ columns, title = "Costs & net ROI" }: { columns: CostColumn[]; title?: string }) {
  const shown = columns.filter((c) => c.summary);
  if (shown.length === 0) return null;
  const rows: { key: string; label: React.ReactNode; cell: (s: CostSummary) => React.ReactNode; strong?: boolean }[] = [
    {
      key: "gross",
      label: (
        <>
          Gross P&amp;L <InfoTip term="gross_pnl" />
        </>
      ),
      cell: (s) => <span className={pnlClass(s.gross)}>{signedUsdt(s.gross)}</span>,
    },
    { key: "open", label: "− Opening fees (both exchanges)", cell: (s) => minus(s.opening_fees) },
    {
      key: "close",
      label: (
        <>
          − Closing fees <InfoTip term="closing_fees" />
        </>
      ),
      cell: (s) => minus(s.closing_fees),
    },
    {
      key: "slip",
      label: (
        <>
          − Slippage <InfoTip term="slippage" />
        </>
      ),
      cell: (s) => minus(s.slippage),
    },
    { key: "total", label: "= Total trading costs", cell: (s) => <b>{minus(s.total_costs)}</b> },
    {
      key: "net",
      label: "Net profit / loss",
      strong: true,
      cell: (s) => <span className={cn("font-semibold", pnlClass(s.net))}>{signedUsdt(s.net)}</span>,
    },
    { key: "capital", label: "Capital invested", cell: (s) => usdt(s.capital) },
    {
      key: "roi",
      label: (
        <>
          Net ROI <InfoTip term="net_roi" />
        </>
      ),
      strong: true,
      cell: (s) => <span className={cn("font-semibold", pnlClass(s.roi_pct))}>{pct(s.roi_pct, 2, true)}</span>,
    },
  ];
  const venues = shown[0].summary!.legs;
  return (
    <div className="bg-card @container rounded-lg border">
      <div className="border-b px-3 py-2 text-xs font-semibold">{title}</div>
      <div className="grid gap-0 @4xl:grid-cols-[minmax(0,1fr)_auto]">
        <table className="data-table">
          <thead>
            <tr>
              <th />
              {shown.map((c) => (
                <th key={c.label} className="text-right">
                  {c.label}
                  {c.sub && <div className="text-muted-foreground text-[10px] font-normal normal-case">{c.sub}</div>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className={r.strong ? "bg-white/[0.03]" : undefined}>
                <td className={cn("text-xs", r.strong && "font-semibold")}>{r.label}</td>
                {shown.map((c) => (
                  <td key={c.label} className="text-right whitespace-nowrap tabular-nums">
                    {r.cell(c.summary!)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="overflow-x-auto border-t @4xl:border-t-0 @4xl:border-l">
          <table className="data-table">
            <thead>
              <tr>
                <th>Costs by exchange{shown.length > 1 ? ` (${shown[0].label.toLowerCase()})` : ""}</th>
                <th className="text-right">Open</th>
                <th className="text-right">Close</th>
                <th className="text-right">Slippage</th>
                <th className="text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {venues.map((v, i) => (
                <tr key={`${v.venue_code}-${i}`}>
                  <td className="text-xs">
                    <span
                      className={cn(
                        "mr-1.5 inline-block size-2 rounded-full",
                        v.venue_code === "delta_india" ? "bg-series-delta" : "bg-series-venue",
                      )}
                      aria-hidden
                    />
                    {v.venue_name}
                    {v.side !== "both" && <span className="text-muted-foreground"> · {v.side}</span>}
                  </td>
                  <td className="text-right whitespace-nowrap">{amt(v.opening_fee)}</td>
                  <td className="text-right whitespace-nowrap">{amt(v.closing_fee)}</td>
                  <td className="text-right whitespace-nowrap">{amt(v.slippage)}</td>
                  <td className="text-right font-medium whitespace-nowrap">{amt(v.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
