"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Segmented } from "@/components/ui-bits";
import { daysLeft, num, pct, pnlClass, qty as fmtQty, utcDateTime } from "@/lib/format";
import { friendlyError } from "@/lib/friendly-error";
import {
  postJson,
  signedUsdt,
  usdt,
  usePaperAccountId,
  type OrderPlaced,
  type OrderType,
  type OrderVenue,
  type SinglePreview,
} from "@/lib/paper";
import { cn } from "@/lib/utils";

const REFRESH_MS = 5_000;

/**
 * Simulated order on ONE venue, priced against that venue's live order book. Each venue has its
 * own ticket, so a user can sell on one exchange and buy on another independently.
 *
 * Market: walks the book now. Limit: fills now if the book allows (never worse than the limit),
 * otherwise it waits as a pending order and fills at the limit (maker fee) once the market gets there.
 */
export function OrderTicket({
  contractKey,
  venue,
  venueName,
  lotStep,
  asset,
  bestBid,
  bestAsk,
  onPlaced,
}: {
  contractKey: string;
  venue: OrderVenue;
  venueName: string;
  /** Underlying per contract on this venue (CoinSwitch ETH 0.1, Delta ETH 0.01); null = enter underlying. */
  lotStep: number | null;
  asset: string;
  bestBid?: number | null;
  bestAsk?: number | null;
  onPlaced?: () => void;
}) {
  const account = usePaperAccountId();
  const [side, setSide] = useState<"buy" | "sell">("buy");
  // Quantity is typed in the exchange's own contracts, as in its app; the API takes underlying units.
  const [contractsText, setContractsText] = useState("1");
  const wholeContracts = lotStep == null || Number.isInteger(Number(contractsText));
  const qtyText = lotStep == null ? contractsText : contractsToQty(contractsText, lotStep);
  const toContracts = (v: number | null | undefined) =>
    v == null ? null : lotStep ? Math.round((v / lotStep) * 1e6) / 1e6 : v;
  const unit = lotStep ? "contracts" : asset;
  const [orderType, setOrderType] = useState<OrderType>("market");
  const [priceText, setPriceText] = useState("");
  const touchPrice = side === "buy" ? bestAsk : bestBid;
  const limitInvalid = orderType === "limit" && (!priceText || Number(priceText) <= 0);

  // Start a limit price at the price that would fill now (best ask to buy, best bid to sell).
  const chooseType = (t: OrderType) => {
    setOrderType(t);
    if (t === "limit" && !priceText && touchPrice) setPriceText(String(touchPrice));
  };
  const chooseSide = (s: "buy" | "sell") => {
    setSide(s);
    const touch = s === "buy" ? bestAsk : bestBid;
    if (orderType === "limit" && touch) setPriceText(String(touch));
  };
  const body = () => ({
    key: contractKey,
    venue,
    side,
    qty: qtyText,
    order_type: orderType,
    ...(orderType === "limit" ? { limit_price: priceText } : {}),
  });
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
    if (!account.id || !qtyText || Number(qtyText) <= 0 || limitInvalid) return;
    let alive = true;
    const t = setTimeout(() => {
      postJson<SinglePreview>(`/api/v1/paper/accounts/${account.id}/orders/preview`, body())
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [account.id, contractKey, venue, side, qtyText, orderType, priceText, limitInvalid, tick]);

  const place = async () => {
    if (!account.id) return;
    setBusy(true);
    setResult(null);
    try {
      const r = await postJson<OrderPlaced>(`/api/v1/paper/accounts/${account.id}/orders`, body());
      setResult(
        r.status === "filled"
          ? { ok: true, text: `Paper ${side} #${r.trade_id} opened on ${venueName}.` }
          : {
              ok: true,
              text: `Limit order #${r.order_id} is waiting on ${venueName} at ${priceText}. It fills when the market reaches your price.`,
            },
      );
      setTick((n) => n + 1);
      onPlaced?.();
    } catch (e) {
      setResult({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  };

  const p =
    preview &&
    preview.side === side &&
    preview.venue_code === venue &&
    preview.order_type === orderType &&
    (orderType === "market" || preview.limit_price === Number(priceText))
      ? preview
      : null;
  const qtyInvalid = !qtyText || Number(qtyText) <= 0 || !wholeContracts;
  const pending = p?.fills_now === false;
  const id = `qty-${venue}`;
  return (
    <section className="border-brand/35 bg-brand-soft/30 rounded-xl border p-4" aria-label={`Paper order on ${venueName}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Paper order on {venueName}</h3>
        <span className="text-muted-foreground text-[11px]">simulated · {orderType} order · virtual USDT</span>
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
          onChange={chooseSide}
          options={[
            { value: "buy", label: "Buy (long)" },
            { value: "sell", label: "Sell (short)" },
          ]}
        />
        <div className="flex flex-col gap-1">
          <label className="field-label" htmlFor={id}>
            Quantity ({unit})
          </label>
          <input
            id={id}
            type="number"
            inputMode="numeric"
            min={lotStep ? 1 : 0}
            step={lotStep ? 1 : "any"}
            className="control w-28 tabular-nums"
            value={contractsText}
            onChange={(e) => setContractsText(e.target.value)}
          />
          {lotStep != null && (
            <span className="text-muted-foreground text-[10px] tabular-nums">
              = {fmtQty(Number(qtyText) || 0)} {asset} · 1 contract = {fmtQty(lotStep)} {asset}
            </span>
          )}
        </div>
        <Segmented
          label="Order type"
          value={orderType}
          onChange={chooseType}
          options={[
            { value: "market", label: "Market" },
            { value: "limit", label: "Limit" },
          ]}
        />
        {orderType === "limit" && (
          <div className="flex flex-col gap-1">
            <label className="field-label" htmlFor={`px-${venue}`}>
              {side === "buy" ? "Max price (USDT)" : "Min price (USDT)"}
            </label>
            <input
              id={`px-${venue}`}
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              className="control w-28 tabular-nums"
              value={priceText}
              onChange={(e) => setPriceText(e.target.value)}
            />
          </div>
        )}
        <div className="text-muted-foreground pb-1.5 text-[11px] leading-relaxed">
          book can fill {fmtQty(toContracts(p?.book_max_qty))} · affordable {fmtQty(toContracts(p?.max_affordable_qty))}{" "}
          {unit}
          <br />
          available {usdt(p?.available_usdt ?? preview?.available_usdt)}
        </div>
        <button
          type="button"
          disabled={busy || qtyInvalid || limitInvalid || !p?.ok || !account.id}
          onClick={place}
          className="btn btn-primary ml-auto"
        >
          {busy ? "Placing…" : pending ? "Place limit order" : side === "buy" ? "Buy (paper)" : "Sell (paper)"}
        </button>
      </div>

      {pending && p && (
        <div className="bg-card mt-3 rounded-md border px-3 py-2 text-xs leading-relaxed">
          <span className="font-semibold">Will wait as a pending order.</span> {venueName}&apos;s book can&apos;t fill{" "}
          {fmtQty(p.qty)} {asset} at {side === "buy" ? "or below" : "or above"} {num(p.limit_price, 4)} right now (best{" "}
          {side === "buy" ? "ask" : "bid"} {num(touchPrice)}). {usdt(p.reserved_usdt)} is set aside from your wallet
          until it fills or you cancel it. When the market reaches your price it fills at exactly{" "}
          {num(p.limit_price, 4)} with the maker fee. Pending orders are on the{" "}
          <Link href="/paper" className="underline">
            Paper trading
          </Link>{" "}
          page.
        </div>
      )}

      {!wholeContracts && (
        <p role="alert" className="text-loss mt-2 text-xs">
          Enter a whole number of contracts (1 contract = {fmtQty(lotStep)} {asset}).
        </p>
      )}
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
            <Mini label="Margin blocked" value={p.margin_usdt ? usdt(p.margin_usdt) : "—"} sub={side === "sell" ? (p.margin_basis ?? "short-option formula") : "none for a long"} />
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
            Filled by walking {venueName}&apos;s live order book from the best price (volume-weighted average)
            {orderType === "limit" && ", using only levels at or better than your limit"}.
            {p.data_source === "bybit" && " Prices are Bybit's order book, shown for this venue."} A single option on its own
            is a directional bet, not an arbitrage.
          </p>
        </>
      )}
    </section>
  );
}

/** contracts x lot step as an exact decimal string (avoids 3 x 0.1 = 0.30000000000000004). */
function contractsToQty(contracts: string, lotStep: number): string {
  const n = Number(contracts);
  if (!contracts || !Number.isFinite(n)) return "";
  const decimals = (String(lotStep).split(".")[1] ?? "").length;
  const fixed = (n * lotStep).toFixed(decimals);
  return decimals > 0 ? fixed.replace(/\.?0+$/, "") : fixed;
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
