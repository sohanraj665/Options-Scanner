"use client";

import { BookOpen, Pause, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { OrderBookPanel } from "@/components/order-book";
import { OrderTicket } from "@/components/order-ticket";
import { Empty, ErrorBanner, Field, PageHeader, Select, SkeletonRows } from "@/components/ui-bits";
import { useVenue } from "@/components/venue-context";
import { apiPath, type Contract, type ContractBooks, type Expiry } from "@/lib/api";
import { num } from "@/lib/format";
import type { OrderVenue } from "@/lib/paper";
import { useNow, usePoll } from "@/lib/use-poll";

const BOOK_MS = 2_000;

/** Read ?key=BTC|2027-01-29|28000|P once (deep link from the scanner), without a Suspense boundary. */
function useInitialKey(): string | null {
  const [key, setKey] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => setKey(new URLSearchParams(window.location.search).get("key")), 0);
    return () => clearTimeout(t);
  }, []);
  return key;
}

export default function TradePage() {
  const { venue } = useVenue();
  const now = useNow(1000);
  const initialKey = useInitialKey();
  const [asset, setAsset] = useState("BTC");
  const [pickedExpiry, setPickedExpiry] = useState<string | null>(null);
  const [type, setType] = useState<"C" | "P">("C");
  const [pickedKey, setPickedKey] = useState<string | null>(null);
  const [paused, setPaused] = useState(false);
  const [applied, setApplied] = useState<string | null>(null);

  // Apply a deep link once: it sets asset, expiry, type and strike.
  if (initialKey && applied !== initialKey) {
    const [a, e, , t] = initialKey.split("|");
    if (a && e && (t === "C" || t === "P")) {
      setApplied(initialKey);
      setAsset(a);
      setPickedExpiry(e);
      setType(t);
      setPickedKey(initialKey);
    }
  }

  const effAsset = venue.assets.includes(asset) || asset === "BTC" ? asset : "BTC";
  const expiries = usePoll<Expiry[]>(apiPath("/api/v1/market/expiries", { asset: effAsset }), 60_000);
  const list = expiries.data ?? [];
  const expiry =
    pickedExpiry && list.some((e) => e.expiry_date === pickedExpiry)
      ? pickedExpiry
      : (list.find((e) => e.delta_india && e.bybit && now > 0 && new Date(e.expiry_date).getTime() > now + 86_400_000) ?? list[0])
          ?.expiry_date ?? null;

  const contracts = usePoll<Contract[]>(
    expiry ? apiPath("/api/v1/orderbook/contracts", { asset: effAsset, expiry, venue: venue.code }) : null,
    30_000,
  );
  const ofType = useMemo(() => (contracts.data ?? []).filter((c) => c.option_type === type), [contracts.data, type]);
  const fwdGuess = useMemo(() => {
    // default strike: the one whose call and put mids are closest (near the money)
    const all = contracts.data ?? [];
    const mid = (c: Contract) => {
      const b = c.delta_bid ?? c.venue_bid;
      const a = c.delta_ask ?? c.venue_ask;
      return b != null && a != null ? (a + b) / 2 : null;
    };
    let best: number | null = null;
    let gap = Infinity;
    for (const c of all.filter((x) => x.option_type === "C")) {
      const p = all.find((x) => x.option_type === "P" && x.strike === c.strike);
      const mc = mid(c);
      const mp = p ? mid(p) : null;
      if (mc != null && mp != null && Math.abs(mc - mp) < gap) {
        gap = Math.abs(mc - mp);
        best = c.strike;
      }
    }
    return best;
  }, [contracts.data]);
  const key =
    pickedKey && ofType.some((c) => c.key === pickedKey)
      ? pickedKey
      : (ofType.find((c) => c.strike === fwdGuess) ?? ofType[Math.floor(ofType.length / 2)])?.key ?? null;
  const contract = ofType.find((c) => c.key === key) ?? null;

  const books = usePoll<ContractBooks>(key ? apiPath("/api/v1/orderbook", { key, venue: venue.code }) : null, BOOK_MS, paused);
  const b = books.stale ? null : books.data;

  const venues: { code: OrderVenue; name: string }[] = [
    { code: "delta_india", name: "Delta Exchange India" },
    { code: venue.code, name: venue.name },
  ];

  return (
    <div>
      <PageHeader
        icon={BookOpen}
        title="Order Book & Trade"
        subtitle="Live buy and sell orders on each exchange for one option, with spread, depth and liquidity. Place simulated orders on each exchange separately from your virtual USDT wallet."
        help={{
          id: "trade",
          steps: [
            <>Pick an <b>asset, expiry, call/put and strike</b>. Both exchanges&apos; order books for that option load side by side and refresh every 2 seconds.</>,
            <><b>Asks</b> (top) are people selling — you buy from them. <b>Bids</b> (bottom) are people buying — you sell to them. The gap between the best two is the <b>spread</b>.</>,
            <><b>Total</b> shows how much is available from the best price down to that level; the bar length shows the same thing, so you can see where liquidity thins out.</>,
            <>Each exchange has its own <b>paper order</b> ticket. You can, for example, sell on Delta and buy on CoinSwitch as two separate trades. Bigger market orders fill across several levels at a worse average price (slippage). Choose <b>Limit</b> to set your own price: it fills now if the book allows, otherwise it waits (USDT reserved) until the market reaches your price.</>,
          ],
          tip: <>Single orders are simulated against the live book (market, or limit at your price; pending limits appear on the Paper Trading page). Delta India&apos;s book is its own; CoinSwitch, Shark and CoinDCX share one options order book, shown for the venue you pick.</>,
        }}
      >
        <button type="button" className="btn btn-secondary" onClick={() => setPaused((v) => !v)}>
          {paused ? <Play className="size-4" aria-hidden /> : <Pause className="size-4" aria-hidden />}
          {paused ? "Resume" : "Pause"}
        </button>
      </PageHeader>

      <div className="surface mb-4 flex flex-wrap items-end gap-3 p-3">
        <Field label="Asset" htmlFor="t-asset">
          <Select
            id="t-asset"
            value={effAsset}
            onChange={(v) => {
              setAsset(v);
              setPickedExpiry(null);
              setPickedKey(null);
            }}
            options={["BTC", "ETH", "XAUT"].map((a) => ({ value: a, label: a }))}
          />
        </Field>
        <Field label="Expiry" htmlFor="t-exp">
          <Select
            id="t-exp"
            value={expiry ?? ""}
            onChange={(v) => {
              setPickedExpiry(v);
              setPickedKey(null);
            }}
            options={list.map((e) => ({
              value: e.expiry_date,
              label: `${e.expiry_date}${e.delta_india && e.bybit ? "" : e.delta_india ? " (Delta only)" : ` (${venue.name} only)`}`,
            }))}
          />
        </Field>
        <Field label="Type" htmlFor="t-type">
          <Select
            id="t-type"
            value={type}
            onChange={(v) => setType(v as "C" | "P")}
            options={[
              { value: "C", label: "Call" },
              { value: "P", label: "Put" },
            ]}
          />
        </Field>
        <Field label="Strike" htmlFor="t-strike">
          <Select
            id="t-strike"
            value={key ?? ""}
            onChange={setPickedKey}
            options={ofType.map((c) => ({
              value: c.key,
              label: `${num(c.strike)}${c.delta_symbol && c.venue_symbol ? "" : c.delta_symbol ? " · Delta only" : ` · ${venue.name} only`}${c.strike === fwdGuess ? " · near the money" : ""}`,
            }))}
          />
        </Field>
        <div className="text-muted-foreground ml-auto text-[11px]">
          {paused ? "Paused" : "Live · every 2 s"}
          {contract && (
            <>
              {" "}
              · <Link className="underline" href={`/scanner`}>Cross Scanner</Link>
            </>
          )}
        </div>
      </div>

      <ErrorBanner error={expiries.error ?? contracts.error ?? books.error} />
      {!key && !contracts.loading && <Empty>No contracts for this expiry. Pick another one.</Empty>}
      {key && !b && <SkeletonRows rows={10} />}

      {b && (
        <div className="grid gap-4 xl:grid-cols-2">
          {b.books.map((book, i) => (
            <div key={book.venue_code} className="space-y-3">
              <OrderBookPanel book={book} now={now} asset={b.asset} />
              {book.listed && (
                <OrderTicket
                  contractKey={b.key}
                  venue={venues[i].code}
                  venueName={book.venue_name}
                  lotStep={book.lot_step}
                  asset={b.asset}
                  bestBid={book.stats?.best_bid}
                  bestAsk={book.stats?.best_ask}
                />
              )}
            </div>
          ))}
        </div>
      )}

      <p className="text-muted-foreground mt-4 text-[11px]">
        Order books come from each exchange&apos;s public API (no keys); they are fetched on demand and shared between viewers for
        about 1.5 s. Sizes are in {b?.asset ?? effAsset} (Delta contracts converted). Nothing is ever sent to an exchange.
      </p>
    </div>
  );
}
