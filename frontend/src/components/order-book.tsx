"use client";

import { InfoTip } from "@/components/ui-bits";
import type { DepthLevel, VenueBook } from "@/lib/api";
import { DASH, num, pct, qty, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const SHOWN = 12;

/** Identity colour of a venue's series (Delta = slot 1 blue, CoinSwitch / Shark / CoinDCX = slot 2 orange). */
export function seriesClass(b: Pick<VenueBook, "data_source">, kind: "bg" | "text") {
  const delta = b.data_source === "delta_india";
  if (kind === "text") return delta ? "text-series-delta" : "text-series-venue";
  return delta ? "bg-series-delta" : "bg-series-venue";
}

/** Live depth of one venue: stats, then asks (best nearest the middle), the spread, and bids. */
export function OrderBookPanel({ book, now, asset }: { book: VenueBook; now: number; asset: string }) {
  const unit = book.data_source === "delta_india" ? "USD" : "USDT";
  const s = book.stats;
  const asks = book.asks.slice(0, SHOWN);
  const bids = book.bids.slice(0, SHOWN);
  // One scale for both sides so bar lengths compare across the spread.
  const maxCum = Math.max(asks.at(-1)?.cum_size ?? 0, bids.at(-1)?.cum_size ?? 0, 1e-12);

  return (
    <div className="surface overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2 font-medium">
            <span aria-hidden className={cn("size-2.5 rounded-full", seriesClass(book, "bg"))} />
            {book.venue_name}
            {book.data_source !== "delta_india" && (
              <span className="text-muted-foreground text-[11px] font-normal">
                shared options order book · {book.source_confidence} confidence
              </span>
            )}
          </div>
          <div className="text-muted-foreground truncate font-mono text-[11px]">{book.symbol ?? DASH}</div>
        </div>
        <div className="text-muted-foreground text-[11px]">
          {book.fetched_at && now ? `updated ${timeAgo(book.fetched_at, now)}` : ""}
        </div>
      </div>

      {!book.listed || book.error || !s ? (
        <p className="text-muted-foreground px-4 py-8 text-center text-sm">{book.error ?? "No order book."}</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 border-b px-4 py-3 text-xs sm:grid-cols-4">
            <Stat label="Best bid" term="best_bid" value={num(s.best_bid)} sub={s.best_bid != null ? `${qty(bids[0]?.size)} available` : undefined} />
            <Stat label="Best ask" term="best_ask" value={num(s.best_ask)} sub={s.best_ask != null ? `${qty(asks[0]?.size)} available` : undefined} />
            <Stat label="Spread" term="spread" value={s.spread != null ? num(s.spread) : DASH} sub={s.spread_pct != null ? `${pct(s.spread_pct, 2)} of mid ${num(s.mid)}` : undefined} />
            <Stat
              label="Imbalance"
              term="imbalance"
              value={s.imbalance != null ? `${pct(((1 + s.imbalance) / 2) * 100, 0)} bids` : DASH}
              sub={s.imbalance != null ? (s.imbalance > 0.2 ? "more buyers waiting" : s.imbalance < -0.2 ? "more sellers waiting" : "balanced") : undefined}
            />
            <Stat label="Bid depth" term="depth" value={`${qty(s.bid_size)} ${asset}`} sub={`${num(s.bid_notional, 0)} ${unit} · ${s.bid_levels} levels`} />
            <Stat label="Ask depth" term="depth" value={`${qty(s.ask_size)} ${asset}`} sub={`${num(s.ask_notional, 0)} ${unit} · ${s.ask_levels} levels`} />
            <Stat label="Mark" value={num(book.mark)} sub="exchange mark price" />
            <Stat label="Lot step" value={qty(book.lot_step)} sub={`min ${qty(book.min_qty)}`} />
          </dl>

          <table className="w-full text-xs tabular-nums" aria-label={`${book.venue_name} order book`}>
            <thead className="text-muted-foreground text-[11px]">
              <tr>
                <th className="px-4 py-1.5 text-left font-medium">Price ({unit})</th>
                <th className="px-2 py-1.5 text-right font-medium">Size</th>
                <th className="px-2 py-1.5 text-right font-medium">Total</th>
                <th className="px-4 py-1.5 text-right font-medium">Value ({unit})</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td colSpan={4} className="text-muted-foreground px-4 pt-1 text-[10px] tracking-wide uppercase">
                  Asks · sell orders (you buy here)
                </td>
              </tr>
              {[...asks].reverse().map((l) => (
                <LevelRow key={`a${l.price}`} l={l} maxCum={maxCum} book={book} side="ask" unit={unit} />
              ))}
              <tr className="bg-muted/40">
                <td colSpan={4} className="px-4 py-1.5 text-center text-[11px]">
                  spread <b>{num(s.spread)}</b>
                  {s.spread_pct != null && <span className="text-muted-foreground"> ({pct(s.spread_pct, 2)})</span>}
                  <span className="text-muted-foreground"> · mid {num(s.mid)}</span>
                </td>
              </tr>
              {bids.map((l) => (
                <LevelRow key={`b${l.price}`} l={l} maxCum={maxCum} book={book} side="bid" unit={unit} />
              ))}
              <tr>
                <td colSpan={4} className="text-muted-foreground px-4 pb-2 text-[10px] tracking-wide uppercase">
                  Bids · buy orders (you sell here)
                </td>
              </tr>
            </tbody>
          </table>
          {(book.asks.length > SHOWN || book.bids.length > SHOWN) && (
            <p className="text-muted-foreground border-t px-4 py-1.5 text-[11px]">
              Showing the best {SHOWN} levels per side; totals and depth above use all {book.bids.length} bid and{" "}
              {book.asks.length} ask levels returned.
            </p>
          )}
        </>
      )}
    </div>
  );
}

function LevelRow({
  l,
  maxCum,
  book,
  side,
  unit,
}: {
  l: DepthLevel;
  maxCum: number;
  book: VenueBook;
  side: "bid" | "ask";
  unit: string;
}) {
  const w = Math.max(2, (l.cum_size / maxCum) * 100);
  return (
    <tr
      className="hover:bg-muted/50 relative"
      title={`${side === "ask" ? "Sell order" : "Buy order"} at ${l.price} ${unit}: ${l.size} here, ${l.cum_size} in total from the best price (${l.cum_notional.toFixed(2)} ${unit})`}
    >
      <td className="relative px-4 py-[3px] font-medium">
        {/* cumulative depth bar, anchored left, rounded at its data end */}
        <span
          aria-hidden
          className={cn("absolute inset-y-[3px] left-0 rounded-r opacity-25", seriesClass(book, "bg"))}
          style={{ width: `${w}%`, maxWidth: "100%" }}
        />
        <span className="relative">
          {num(l.price)}
          <span className="text-muted-foreground ml-1 text-[10px]">{side === "ask" ? "ask" : "bid"}</span>
        </span>
      </td>
      <td className="px-2 py-[3px] text-right">{qty(l.size)}</td>
      <td className="text-muted-foreground px-2 py-[3px] text-right">{qty(l.cum_size)}</td>
      <td className="text-muted-foreground px-4 py-[3px] text-right">{num(l.cum_notional, 0)}</td>
    </tr>
  );
}

function Stat({ label, value, sub, term }: { label: string; value: string; sub?: string; term?: string }) {
  return (
    <div>
      <dt className="field-label flex items-center gap-1">
        {label} {term && <InfoTip term={term} />}
      </dt>
      <dd className="font-semibold">{value}</dd>
      {sub && <dd className="text-muted-foreground text-[11px]">{sub}</dd>}
    </div>
  );
}
