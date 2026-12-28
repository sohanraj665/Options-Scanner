"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Segmented } from "@/components/ui-bits";
import { daysLeft, num, pct, pnlClass, qty as fmtQty, utcDateTime } from "@/lib/format";
import { friendlyError } from "@/lib/friendly-error";
import { postJson, signedUsdt, usdt, usePaperAccountId, type OrderVenue, type SinglePreview } from "@/lib/paper";
import { cn } from "@/lib/utils";

const REFRESH_MS = 5_000;

/**
 * Simulated market order on ONE venue, priced against that venue's live order book. Each
 * venue has its own ticket, so a user can sell on one exchange and buy on another independently.
 */
export function OrderTicket({
  contractKey,
  venue,
  venueName,
  defaultQty,
  onPlaced,
}: {
  contractKey: string;
  venue: OrderVenue;
  venueName: string;
  defaultQty: number | null;
  onPlaced?: () => void;
}) {
  const account = usePaperAccountId();
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [qtyText, setQtyText] = useState(defaultQty ? String(defaultQty) : "");
  const [preview, setPreview] = useState<SinglePreview | null>(null);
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
      postJson<SinglePreview>(`/api/v1/paper/accounts/${account.id}/orders/preview`, {
        key: contractKey,
        venue,
        side,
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
  }, [account.id, contractKey, venue, side, qtyText, tick]);

  const place = async () => {
    if (!account.id) return;
    setBusy(true);
    setResult(null);
    try {
      const r = await postJson<{ trade_id: number }>(`/api/v1/paper/accounts/${account.id}/orders`, {
        key: contractKey,
        venue,
        side,
        qty: qtyText,
      });
      setResult({ ok: true, text: `Paper ${side} #${r.trade_id} opened on ${venueName}.` });
      setTick((n) => n + 1);
      onPlaced?.();
    } catch (e) {
      setResult({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  };

  const p = preview && preview.side === side && preview.venue_code === venue ? preview : null;
  const qtyInvalid = !qtyText || Number(qtyText) <= 0;
  const id = `qty-${venue}`;
  return (
    <section className="border-brand/35 bg-brand-soft/30 rounded-xl border p-4" aria-label={`Paper order on ${venueName}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Paper order on {venueName}</h3>
        <span className="text-muted-foreground text-[11px]">simulated · market order · virtual USDT</span>
      </div>

      {account.error && (
        <p role="alert" className="text-loss mb-2 text-xs">
          Paper account unavailable: {friendlyError(account.error).title}.{" "}
          <button type="button" className="underline" onClick={account.retry}>
            Try again
          </button>
        </p>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <Segmented
          label="Order side"
          value={side}
          onChange={setSide}
          options={[
            { value: "buy", label: "Buy (long)" },
            { value: "sell", label: "Sell (short)" },
          ]}
        />
        <div className="flex flex-col gap-1">
          <label className="field-label" htmlFor={id}>
            Quantity
          </label>
          <input
            id={id}
            type="number"
            inputMode="decimal"
            min={0}
            step={p?.qty_step ?? "any"}
            className="control w-28 tabular-nums"
            value={qtyText}
            onChange={(e) => setQtyText(e.target.value)}
          />
        </div>
        <div className="text-muted-foreground pb-1.5 text-[11px] leading-relaxed">
          step {fmtQty(p?.qty_step ?? preview?.qty_step)} · book can fill {fmtQty(p?.book_max_qty)} · affordable{" "}
          {fmtQty(p?.max_affordable_qty)}
          <br />
          available {usdt(p?.available_usdt ?? preview?.available_usdt)}
        </div>
        <button
          type="button"
          disabled={busy || qtyInvalid || !p?.ok || !account.id}
          onClick={place}
          className="btn btn-primary ml-auto"
        >
          {busy ? "Placing…" : side === "buy" ? "Buy (paper)" : "Sell (paper)"}
        </button>
      </div>

      {(previewError || p?.error) && (
        <p role="alert" className="text-loss mt-2 text-xs">
          {previewError ?? p?.error}
        </p>
      )}
      {result && (
        <p role="status" className={cn("mt-2 text-xs", result.ok ? "text-profit" : "text-loss")}>
          {result.text}{" "}
          {result.ok && (
            <Link href="/paper" className="underline">
              View position
            </Link>
          )}
        </p>
      )}

      {p?.entry && (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Mini label="Average fill" value={num(p.avg_price, 4)} sub={`best ${num(p.best_price)} · ${p.levels_used} level${p.levels_used === 1 ? "" : "s"}`} />
            <Mini label="Slippage" value={`${num(p.slippage_usd, (p.slippage_usd ?? 0) < 1 ? 4 : 2)} USDT`} sub={`${num(p.slippage_unit, 4)} per unit vs best`} />
            <Mini label="Fee (incl. GST)" value={`${num(p.entry.fee_usd, p.entry.fee_usd < 1 ? 4 : 2)} USDT`} />
            <Mini label="Cash now" value={signedUsdt(p.entry.cash_usd)} cls={pnlClass(p.entry.cash_usd)} sub={side === "buy" ? "premium paid + fee" : "premium received − fee"} />
            <Mini label="Margin blocked" value={p.margin_usdt ? usdt(p.margin_usdt) : "—"} sub={side === "sell" ? "short-option formula" : "none for a long"} />
            <Mini label="Capital needed" value={usdt(p.required_usdt)} />
            <Mini
              label="If held to expiry"
              value={`${signedUsdt(p.expected_usdt)} (${pct(p.expected_return_pct, 1, true)})`}
              cls={pnlClass(p.expected_usdt)}
              sub="at today's forward"
            />
            <Mini label="Expiry in" value={daysLeft(p.days_to_settle)} sub={p.settles_at ? utcDateTime(p.settles_at) : undefined} />
          </div>
          {p.warnings.length > 0 && (
            <ul className="text-warn mt-2 list-disc space-y-0.5 pl-5 text-[11px]">
              {p.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
          <p className="text-muted-foreground mt-2 text-[11px]">
            Filled by walking {venueName}&apos;s live order book from the best price (volume-weighted average).
            {p.data_source === "bybit" && " Prices are Bybit's order book, shown for this venue."} A single option on its own
            is a directional bet, not an arbitrage.
          </p>
        </>
      )}
    </section>
  );
}

function Mini({ label, value, sub, cls }: { label: string; value: string; sub?: string; cls?: string }) {
  return (
    <div className="bg-card rounded-md border px-2.5 py-1.5">
      <div className="field-label">{label}</div>
      <div className={cn("text-sm font-semibold tabular-nums", cls)}>{value}</div>
      {sub && <div className="text-muted-foreground text-[10px]">{sub}</div>}
    </div>
  );
}
