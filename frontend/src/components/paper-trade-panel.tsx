"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import type { VenueCode } from "@/components/venue-context";
import type { Direction } from "@/lib/api";
import { num, pct, pnlClass, qty as fmtQty, signedUsd, usd } from "@/lib/format";
import { inr, postJson, signedInr, usePaperAccountId, type Preview } from "@/lib/paper";
import { friendlyError } from "@/lib/friendly-error";
import { cn } from "@/lib/utils";

const REFRESH_MS = 10_000;

/** Simulated trade on this pair: live preview (prices, fees, INR, margin), then one click to open it. */
export function PaperTradePanel({
  pairKey,
  direction,
  venueCode,
  defaultQty,
}: {
  pairKey: string;
  direction: Direction;
  venueCode: VenueCode;
  defaultQty: number | null;
}) {
  const account = usePaperAccountId();
  const [qtyText, setQtyText] = useState(defaultQty ? String(defaultQty) : "");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (!account.id || !qtyText || Number(qtyText) <= 0) return;
    let alive = true;
    const t = setTimeout(() => {
      postJson<Preview>(`/api/v1/paper/accounts/${account.id}/preview`, {
        key: pairKey,
        direction,
        venue: venueCode,
        qty: qtyText,
      })
        .then((p) => {
          if (!alive) return;
          setPreview(p);
          setPreviewError(null);
        })
        .catch((e: unknown) => alive && setPreviewError(e instanceof Error ? e.message : String(e)));
    }, 300);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [account.id, pairKey, direction, venueCode, qtyText, tick]);

  const place = async () => {
    if (!account.id) return;
    setBusy(true);
    setResult(null);
    try {
      const r = await postJson<{ trade_id: number }>(`/api/v1/paper/accounts/${account.id}/trades`, {
        key: pairKey,
        direction,
        venue: venueCode,
        qty: qtyText,
      });
      setResult({ ok: true, text: `Paper trade #${r.trade_id} opened.` });
      setTick((n) => n + 1);
    } catch (e) {
      setResult({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  };

  const p = preview;
  const qtyInvalid = !qtyText || Number(qtyText) <= 0;
  return (
    <section className="border-brand/35 bg-brand-soft/40 rounded-xl border p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">
          Paper trade <Badge variant="secondary" className="ml-1">simulated · virtual ₹</Badge>
        </h3>
        <Link href="/paper" className="text-xs text-sky-300 underline-offset-2 hover:underline">
          Open Paper Trading →
        </Link>
      </div>

      {account.error && (
        <p role="alert" className="text-loss text-xs" title={account.error}>
          Paper account unavailable: {friendlyError(account.error).title}. {friendlyError(account.error).hint}{" "}
          <button type="button" className="underline" onClick={account.retry}>
            Try again
          </button>
        </p>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label className="field-label" htmlFor="paper-qty">
            Quantity (underlying)
          </label>
          <input
            id="paper-qty"
            type="number"
            inputMode="decimal"
            min={0}
            step={p?.qty_step ?? "any"}
            className="control w-28 tabular-nums"
            value={qtyText}
            onChange={(e) => setQtyText(e.target.value)}
          />
        </div>
        <div className="text-muted-foreground pb-1.5 text-xs leading-relaxed">
          step {fmtQty(p?.qty_step)} · top-of-book max {fmtQty(p?.max_qty)} · affordable max{" "}
          {fmtQty(p?.max_affordable_qty)}
          <br />
          available {inr(p?.available_inr)}
        </div>
        <button
          type="button"
          disabled={busy || qtyInvalid || !p?.ok || !account.id}
          onClick={place}
          className="btn btn-primary ml-auto"
        >
          {busy ? "Placing…" : "Place paper trade"}
        </button>
      </div>

      {(previewError || p?.error) && (
        <p role="alert" className="text-loss mt-2 text-xs">
          {previewError ?? p?.error}
        </p>
      )}
      {result && (
        <p role="status" className={cn("mt-2 text-xs", result.ok ? "text-profit" : "text-loss")}>
          {result.text} {result.ok && <Link href="/paper" className="underline">View position</Link>}
        </p>
      )}

      {p && p.legs.length > 0 && (
        <>
          <table className="data-table mt-3">
            <thead>
              <tr>
                <th>Leg</th>
                <th className="text-right">Price</th>
                <th className="text-right">Fee (USD)</th>
                <th className="text-right">Cash (USD)</th>
                <th className="text-right">INR rate</th>
                <th className="text-right">Cash (INR)</th>
                <th className="text-right">Margin (INR)</th>
              </tr>
            </thead>
            <tbody>
              {p.legs.map((l) => (
                <tr key={l.symbol}>
                  <td>
                    <span className={l.data_source === "delta_india" ? "text-series-delta" : "text-series-venue"} aria-hidden>
                      ●{" "}
                    </span>
                    {l.side === "long" ? "Buy" : "Sell"} on {l.venue_name}
                  </td>
                  <td className="text-right">{num(l.entry.price)}</td>
                  <td className="text-right">{usd(l.entry.fee_usd, 4)}</td>
                  <td className={cn("text-right", pnlClass(l.entry.cash_usd))}>{signedUsd(l.entry.cash_usd)}</td>
                  <td className="text-right" title={l.fx_kind}>
                    {num(l.entry.fx, 2)} <span className="text-muted-foreground text-[10px]">{l.fx_kind}</span>
                  </td>
                  <td className={cn("text-right", pnlClass(l.entry.cash_inr))}>{signedInr(l.entry.cash_inr)}</td>
                  <td className="text-right">{l.margin_inr ? inr(l.margin_inr) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Mini label="Scanner net (USD)" value={signedUsd(p.expected_net_usd)} cls={pnlClass(p.expected_net_usd)} />
            <Mini label="Needs (premium+fees+margin)" value={inr(p.required_inr)} />
            <Mini label="Margin blocked" value={inr(p.margin_inr)} />
            <Mini
              label="Expected INR if held to expiry"
              value={
                p.expected_inr != null && p.required_inr
                  ? `${signedInr(p.expected_inr)} (${pct((p.expected_inr / p.required_inr) * 100, 2, true)})`
                  : signedInr(p.expected_inr)
              }
              cls={pnlClass(p.expected_inr)}
            />
          </div>
          {p.warnings.length > 0 && (
            <ul className="text-warn mt-2 list-disc space-y-0.5 pl-5 text-[11px]">
              {p.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
          <p className="text-muted-foreground mt-2 text-[11px]">
            Filled at the best bid/ask of the latest scan. INR uses each venue&apos;s own rate. &quot;Expected INR&quot;
            assumes settlement at today&apos;s forward and today&apos;s rates.
          </p>
        </>
      )}
    </section>
  );
}

function Mini({ label, value, cls }: { label: string; value: string; cls?: string }) {
  return (
    <div className="bg-card rounded-md border px-2.5 py-1.5">
      <div className="field-label">{label}</div>
      <div className={cn("text-sm font-semibold tabular-nums", cls)}>{value}</div>
    </div>
  );
}
