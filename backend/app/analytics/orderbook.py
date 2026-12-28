"""Order-book maths (pure, Decimal): spread, depth, liquidity and walking the book for a fill.

Sizes are in underlying units (1 = 1 BTC / ETH / XAUT); prices in USD (Delta India) or
USDT (Bybit), per unit. Bids are buy orders (best = highest), asks are sell orders (best =
lowest). A market order that buys walks the asks from the best price upwards; one that sells
walks the bids downwards:

    filled      = min(qty, total size on that side)
    vwap        = sum(price_i x take_i) / filled                (volume-weighted average price)
    slippage    = |vwap - best price|                            per unit
    spread      = best ask - best bid;   spread %  = spread / mid x 100
    imbalance   = (bid size - ask size) / (bid size + ask size)  in [-1, 1]

A limit price restricts the walk to levels at or better than it (buy: price <= limit, sell:
price >= limit), so a limit order never fills worse than the price the user typed.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.adapters.base import OrderBookLevel

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class Level:
    price: Decimal
    size: Decimal
    cum_size: Decimal  # size from the best price down to this level, inclusive
    notional: Decimal  # price x size
    cum_notional: Decimal


@dataclass(frozen=True, slots=True)
class BookStats:
    best_bid: Decimal | None
    best_ask: Decimal | None
    mid: Decimal | None
    spread: Decimal | None
    spread_pct: float | None
    bid_size: Decimal  # total size on the bid side (shown levels)
    ask_size: Decimal
    bid_notional: Decimal
    ask_notional: Decimal
    bid_levels: int
    ask_levels: int
    imbalance: float | None


@dataclass(frozen=True, slots=True)
class Walk:
    side: str  # "buy" (takes asks) | "sell" (takes bids)
    requested: Decimal
    filled: Decimal
    vwap: Decimal | None
    best: Decimal | None
    worst: Decimal | None  # last price level touched
    levels_used: int
    cost: Decimal  # sum of price x size taken (premium before fees)
    slippage: Decimal | None  # |vwap - best| per unit

    @property
    def complete(self) -> bool:
        return self.filled == self.requested


def sort_side(levels: list[OrderBookLevel], side: str) -> list[OrderBookLevel]:
    """Best price first, zero/negative sizes dropped (bids high->low, asks low->high)."""
    live = [lv for lv in levels if lv.size > 0 and lv.price > 0]
    return sorted(live, key=lambda lv: lv.price, reverse=(side == "bid"))


def ladder(levels: list[OrderBookLevel], side: str) -> list[Level]:
    out: list[Level] = []
    cum = cum_n = ZERO
    for lv in sort_side(levels, side):
        n = lv.price * lv.size
        cum += lv.size
        cum_n += n
        out.append(Level(lv.price, lv.size, cum, n, cum_n))
    return out


def stats(bids: list[OrderBookLevel], asks: list[OrderBookLevel]) -> BookStats:
    b, a = ladder(bids, "bid"), ladder(asks, "ask")
    best_bid = b[0].price if b else None
    best_ask = a[0].price if a else None
    mid = spread = None
    spread_pct = None
    if best_bid is not None and best_ask is not None:
        mid = (best_bid + best_ask) / 2
        spread = best_ask - best_bid
        spread_pct = float(spread / mid * 100) if mid > 0 else None
    bid_size = b[-1].cum_size if b else ZERO
    ask_size = a[-1].cum_size if a else ZERO
    total = bid_size + ask_size
    return BookStats(
        best_bid=best_bid, best_ask=best_ask, mid=mid, spread=spread, spread_pct=spread_pct,
        bid_size=bid_size, ask_size=ask_size,
        bid_notional=b[-1].cum_notional if b else ZERO, ask_notional=a[-1].cum_notional if a else ZERO,
        bid_levels=len(b), ask_levels=len(a),
        imbalance=float((bid_size - ask_size) / total) if total > 0 else None,
    )


def walk(
    bids: list[OrderBookLevel], asks: list[OrderBookLevel], side: str, qty: Decimal, limit: Decimal | None = None,
) -> Walk:
    """Fill `qty` against the book ("buy" takes asks, "sell" takes bids), optionally only up to `limit`."""
    levels = sort_side(asks if side == "buy" else bids, "ask" if side == "buy" else "bid")
    if limit is not None:
        levels = [lv for lv in levels if (lv.price <= limit if side == "buy" else lv.price >= limit)]
    left = qty
    cost = ZERO
    used = 0
    worst: Decimal | None = None
    for lv in levels:
        if left <= 0:
            break
        take = min(left, lv.size)
        cost += take * lv.price
        left -= take
        used += 1
        worst = lv.price
    filled = qty - max(left, ZERO)
    best = levels[0].price if levels else None
    vwap = cost / filled if filled > 0 else None
    slip = abs(vwap - best) if vwap is not None and best is not None else None
    return Walk(side=side, requested=qty, filled=filled, vwap=vwap, best=best, worst=worst,
                levels_used=used, cost=cost, slippage=slip)
