# Unresolved Questions

Access date: 2026-12-23. These questions could not be answered from official documentation or from public unauthenticated endpoints. Each needs a written reply from the exchange, or a separate approved check, before implementation depends on it.

Priority: **P0** blocks the design · **P1** affects correctness · **P2** nice to know.

## Cross-cutting

| P | Question | Exchanges |
|---|---|---|
| P0 | Do the terms allow storing and showing market data, and analytics derived from it, to users of a third-party platform? Written permission is needed for CoinSwitch, CoinDCX and Shark; Delta's terms say nothing explicit. | All |
| P1 | How does 1% TDS (Sec. 194S) and 18% GST apply to options premium and fees on each venue? This matters for net-of-cost arbitrage edge. | All |

## Delta Exchange

| P | Question |
|---|---|
| P1 | Greeks model and units: is theta per day or per year? Is vega per 1 vol point? Which rate or forward is used? |
| P1 | Is the 3.5% premium cap on India options fees permanent? The page shows 10% struck through, with no effective date. |
| P1 | Are XAUT options listed on a continuing schedule, or only as occasional short-dated weekly series? |
| P2 | Global entity API docs host did not resolve, so Global rate limits are unverified. This only matters if Global is used; Global's terms exclude Indian residents anyway. |
| P2 | How fresh is REST `/v2/tickers` (cached up to ~10 s)? Confirm WebSocket is the authoritative real-time source. |

## CoinSwitch

| P | Question |
|---|---|
| P0 | Options API schema: symbol format, instrument fields (strike, expiry, type, multiplier), and whether IV, Greeks or mark price are returned. |
| P0 | Can a read-only, analytics-only API key be approved for the options beta? |
| P0 | Are options market data on the public WebSocket? |
| P1 | Rate limits for HFT, options and WebSocket. |
| P1 | Options fee basis and cap, and whether settlement is INR or USDT (CoinSwitch's own pages contradict each other). Exercise style. |
| P2 | Does the HFT API follow Bybit's v5 schema for options? This is only a guess from field-name similarity; do not rely on it. |

## CoinDCX

| P | Question |
|---|---|
| P0 | Is a public options API planned? If so, when? |
| P0 | Would CoinDCX license market data for display to other users (API terms §2.3(c))? |
| P1 | Options contract specs: lot size, settlement style, settlement index and currency. Is the options book CoinDCX's own or run by a partner? |
| P1 | Are Socket.io order-book events full snapshots or incremental? The docs contradict each other. Which socket.io version (2.4.0 vs 4.x)? |
| P1 | REST futures order-book `ts` lagged the price feed by about 18 minutes in testing. Is that expected? |
| P2 | Market-data and WebSocket rate limits. |

## Options liquidity source (added 2026-12-26)

| P | Question | Exchange |
|---|---|---|
| P1 | Please confirm officially that options orders are routed to Bybit (the web-app code says `BYBIT`). Who is the legal counterparty? Is any matching done internally? | CoinSwitch |
| P1 | Which third-party exchange(s) fill options orders under Terms of Use H.6? Is it Bybit for BTC, ETH and XAUT? | CoinDCX |
| P1 | Is any markup or spread added over the partner exchange's price? What INR/USDT conversion rate is used? | Both |
| P2 | Are option prices and hedges sourced from Bybit (the front-end uses Bybit's data schema)? Who are the "Qualifying Users" and market makers? | Shark Exchange (replaced) |

## Bybit (added 2026-12-23, replaces Shark Exchange)

| P | Question |
|---|---|
| P0 | What is Bybit's current FIU-IND registration number? Is the 2025 MeitY URL-blocking order still in force? `api.bybit.com` is still blocked on the user's network. |
| P0 | Which Terms of Service apply to an Indian user (global vs the UAE-entity version reviewed)? Is there a market-data licence for storing and displaying data to third parties? |
| P1 | Greeks pricing model. Are Greeks per contract or per 1 unit of the underlying? |
| P1 | Cross-venue matching with Delta: Bybit settles 08:00 UTC in USDT; Delta 12:00 UTC in USD. Confirm both settlement index compositions. |
| P1 | Why does `/v5/market/delivery-price` return an empty list for options? Settlement prices are needed for backtests. |
| P2 | Is `XAUUSDT` available to Indian users? |
| P2 | `stream.bytick.com` works but is undocumented. Is it supported as an alternative WebSocket host? |

## Shark Exchange (sharkexchange.in): REPLACED by Bybit, kept for the record

| P | Question |
|---|---|
| P0 | Is there an officially supported options market-data API? A host `api-options.sharkexchange.in` appears in the website's code but is undocumented and was deliberately **not** called. |
| P0 | Does the terms' ban on data mining apply to public API data and to derived analytics? |
| P1 | Which fee schedule is correct? The fee page, help centre and API disagree. |
| P1 | Options contract size, strike grid and expiry calendar. |
| P1 | How should REST order-book snapshots be synced with WebSocket updates? |
| P2 | Can the FIU-IND registration (VA00045558) be confirmed independently? What is the relationship to Pi42 (same company, Lightningnodes Technologies Pvt Ltd)? |
