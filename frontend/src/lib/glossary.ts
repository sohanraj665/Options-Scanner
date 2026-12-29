// Plain-language explanations shown in tooltips and on the Guide page.
// Keep each one short: what it is, and why it matters to the user.

export type Term = { term: string; short: string; long?: string };

export const GLOSSARY: Record<string, Term> = {
  arbitrage: {
    term: "Cross-venue arbitrage",
    short: "Buying an option where it is cheap and selling the same option where it is dear, at the same moment.",
    long: "Here the two places are Delta Exchange India and an Indian venue (CoinSwitch, Shark or CoinDCX). The profit is the price gap minus every fee.",
  },
  bid: { term: "Bid", short: "The best price someone will pay right now. You SELL at the bid." },
  ask: { term: "Ask", short: "The cheapest price someone will sell at right now. You BUY at the ask." },
  executable: {
    term: "Executable price",
    short: "A price you could actually trade at: buy at the ask, sell at the bid. Never the mid or mark price.",
  },
  diff: {
    term: "Gross gap (Diff $)",
    short: "Sell-venue bid minus buy-venue ask, per 1 BTC / ETH / XAUT, before fees.",
  },
  fees: {
    term: "Fees",
    short: "Trading fees on both legs plus the estimated settlement fee at expiry, including 18% GST.",
  },
  net: {
    term: "Net profit per unit",
    short: "Gross gap minus all fees, for 1 unit of the underlying (1 BTC, 1 ETH or 1 XAUT). This is the number that matters.",
  },
  return_pct: {
    term: "Net ROI (return on capital)",
    short: "Net profit after opening fees and settlement (closing) fees on both exchanges ÷ the capital one unit ties up × 100, where capital = premium paid + trading fees + margin blocked for the leg you sell. At the best-level size there is no slippage; open a row to see slippage at bigger sizes. Cheap options can look like 100%+ on premium alone; the margin is what really ties up your money.",
  },
  leverage: {
    term: "Leverage (selling)",
    short: "Position value (index × quantity) ÷ margin you post. The exchange's margin formula sets the minimum margin, so it also sets the maximum leverage. Choosing less leverage blocks more margin and moves the price at which a loss would use it all up further away.",
  },
  gross_pnl: {
    term: "Gross P&L",
    short: "The result at the best prices with no costs at all: premium received − premium paid, plus what the options pay out. Everything below it is subtracted to get what you really keep.",
  },
  closing_fees: {
    term: "Closing fees",
    short: "Fees for getting out: the trading fee if you close early, or the exchange's settlement (delivery) fee if you hold to expiry. Counted on both exchanges.",
  },
  slippage: {
    term: "Slippage",
    short: "Extra cost when an order is bigger than the best price level and fills deeper in the book: (average fill − best price) × quantity, at opening and closing.",
  },
  net_roi: {
    term: "Net ROI",
    short: "Net profit after every fee and slippage ÷ capital invested × 100. Capital = premium paid + opening fees + margin for the leg you sell.",
  },
  limit_order: {
    term: "Limit order",
    short: "You choose the worst price you accept: at most this much to buy, at least this much to sell. If the book can fill it now it fills at book prices (never worse than your limit). Otherwise it waits as a pending order and fills at exactly your price, with the maker fee, once the market gets there.",
  },
  reserved: {
    term: "Reserved",
    short: "USDT set aside for your pending limit orders: what the fill would cost at your limit price (premium + fee + margin for a short). It comes back when the order fills, is cancelled or expires.",
  },
  venue_pnl: {
    term: "P&L by exchange",
    short: "Each leg counts on the exchange it was traded on. Unrealised = open legs if closed now (at bid for longs, ask for shorts), net of the entry fee. Realised = closed or settled legs.",
  },
  best_bid: {
    term: "Best bid",
    short: "The highest price someone is currently willing to pay. If you sell right now with a market order, this is the first price you get.",
  },
  best_ask: {
    term: "Best ask",
    short: "The lowest price someone is currently willing to sell at. If you buy right now with a market order, this is the first price you pay.",
  },
  spread: {
    term: "Bid-ask spread",
    short: "Best ask − best bid. Buying and immediately selling would lose this much per unit; % is of the mid price. Wide spreads make round trips expensive.",
  },
  depth: {
    term: "Market depth",
    short: "Total size waiting on that side of the book across the levels shown, and its value (price × size). More depth means bigger orders fill closer to the best price.",
  },
  imbalance: {
    term: "Order-book imbalance",
    short: "Share of the shown size that sits on the bid side. Well above 50% means more buyers are waiting than sellers; it is a snapshot, not a forecast.",
  },
  days_to_settle: {
    term: "Days to settlement",
    short: "Time until the later of the two legs settles, i.e. how long your capital stays tied up if you hold to expiry.",
  },
  annualized: {
    term: "Annualised return",
    short: "Return on capital × 365 ÷ days to settlement. Simple (not compounded) and only a comparison aid: a 1-day trade's annual figure assumes you find the same edge every day.",
  },
  trade_return: {
    term: "Return on capital",
    short: "Trade P&L (USDT) ÷ the USDT the trade tied up × 100. Capital = premium and fees paid at entry + margin blocked for the short leg.",
  },
  max_qty: {
    term: "Max size",
    short: "How much you can trade at these prices: the smaller of the two order-book sizes, rounded to both venues' lot size.",
  },
  net_at_qty: { term: "Profit at max size", short: "Net profit per unit × max size: the most this edge can pay right now." },
  live_for: {
    term: "Live for",
    short: "How long this edge has stayed profitable after fees, measured on every scan (every few seconds).",
  },
  settle_gap: {
    term: "Settlement gap",
    short: "CoinSwitch, Shark and CoinDCX options settle at 08:00 UTC, Delta at 12:00 UTC (XAUT 16:00). In between, one leg is open on its own and the price can move.",
  },
  gap_risk: {
    term: "Gap risk (1σ)",
    short: "A typical (one standard deviation) price move of the open leg during the settlement gap, in USD per unit.",
  },
  edge_risk: {
    term: "Edge / risk",
    short: "Net profit ÷ gap risk. Above 2 the edge comfortably covers a normal move; below 1 a normal move can wipe it out.",
  },
  risk_level: {
    term: "Risk level",
    short: "Low: edge ≥ 2× a normal gap move (or no gap). Medium: 1–2×. High: below 1×, or a stale / very wide quote.",
  },
  iv: {
    term: "Implied volatility (IV)",
    short: "The volatility that makes the option model match the market price. Higher IV = more expensive option.",
  },
  forward: {
    term: "Forward",
    short: "The market's price for the underlying at the expiry date. Options are priced against it, not against spot.",
  },
  basis: {
    term: "Basis",
    short: "How far the forward is above spot. Annualised, it is roughly the funding rate the market charges.",
  },
  strategy_bound: {
    term: "No-arbitrage bound",
    short: "A price relationship that must always hold (e.g. a call spread can never be worth more than its width). A break can be a free edge.",
  },
  box: {
    term: "Box",
    short: "Call spread + put spread that pays exactly the strike width at expiry. Its 'profit' is usually just an interest rate.",
  },
  survival: {
    term: "Survival curve",
    short: "The share of opportunities still alive after t seconds. Steep drop = edges vanish fast.",
  },
  paper: {
    term: "Paper trading",
    short: "Practice with virtual money at real live prices. Nothing is ever sent to an exchange.",
  },
  proxy: {
    term: "Proxy data",
    short: "CoinSwitch, Shark and CoinDCX are shown with the shared options order book that research points to as their liquidity source. They are not first-party quotes from those apps, so the apps may show slightly different prices.",
  },
  fee_assumed: {
    term: "Assumed fees",
    short: "Some fee numbers could not be confirmed from official pages. Treat net profit on those venues as an estimate.",
  },
  margin: {
    term: "Margin",
    short: "Money blocked while you hold a short (sold) option. We use the standard published options margin formula: about 10% of the index (5% minimum) for BTC/ETH, 15%/10% for XAUT, reduced for out-of-the-money options, plus the option price. Delta India publishes no formula, so the same rule is assumed there. CoinSwitch ETH: at least 12.5% of the index, as observed in the CoinSwitch app (1 ETH short ≈ 190–195 USDT), not published.",
  },
};

export function term(key: string): Term | undefined {
  return GLOSSARY[key];
}
