# CoinDCX: exchange feasibility for an analytics-only crypto options platform

| Item | Value |
|---|---|
| Exchange | CoinDCX (Neblio Technologies Pvt Ltd, FIU-registered, India; API terms also name Primestack Pte. Limited) |
| Official site | https://coindcx.com |
| API docs | https://docs.coindcx.com/ (single-page Slate doc) |
| REST bases | `https://api.coindcx.com`, `https://public.coindcx.com` |
| WebSocket (Socket.io) | Spot `wss://stream-spot.coindcx.com`; Futures `wss://stream.coindcx.com` |
| Options product page | https://coindcx.com/crypto-options-trading/ |
| Fee page | https://coindcx.com/fees |
| Access date | 2026-12-23 (live endpoint calls ~04:51 UTC; server `ts` = 1798001473956) |
| Doc version | **No version or "last updated" date in the docs.** The only version notes are "python version used for API samples is 3.8 and 3.10.6" and "Documentation Powered by Slate". |

---

## Executive summary

- **CoinDCX does list crypto options, but only in its app and web terminal.** The options page advertises "Trade BTC, ETH, SOL Options" in INR with "Daily, Weekly, Monthly Expiries". XAUT (Tether Gold) options were announced on 10 Dec 2026.
- **The public API does not cover options.** docs.coindcx.com has no options endpoints, option chain, strike/expiry/type fields, IV or Greeks. The futures glossary says: *"CoinDCX only supports perpetual contracts for now, so this value will always be 'perpetual'"*.
- **Live public endpoints show no options.** None of the following returned an option-style symbol: futures active-instruments (506 instruments), the futures RT price feed (554 pairs), spot `markets_details` (962 markets) and `ticker` (963 markets).
- **What the API does cover:** USDT-quoted linear perpetuals with USDT or INR margin, including BTC, ETH and two gold perps (`B-XAU_USDT`, `B-PAXG_USDT`). There is a mark price (`mp`) but no index price field.
- **Licence problem:** the API terms (§2.3(c)) forbid redistributing, displaying or disseminating Market Data or "analytics, research, or other works ... derived from the Market Data to any third party". Any multi-user analytics product needs written permission from CoinDCX.
- **Verdict:** not usable as an options data source for BTC, ETH or gold. At most it is a perp/spot reference venue (mark, funding, order book) for personal or internal use.

---

## Q1–Q15 answer table

| # | Question | Answer | Status | Source URL |
|---|---|---|---|---|
| 1 | BTC options listed? | **App/web: yes.** BTC options in INR, with daily, weekly and monthly expiries. **API: no** options endpoints or instruments. | Verified (app: official marketing page; API absence: docs and live endpoints) | https://coindcx.com/crypto-options-trading/ ; https://docs.coindcx.com/ |
| 2 | ETH options listed? | Same as BTC: yes in the app/web, not in the API. | Verified (same basis) | same as #1 |
| 3 | Gold-linked derivatives? | **Perps (API, live):** `B-XAU_USDT` and `B-PAXG_USDT`, `kind: perpetual`, USDT settle, funding every 4h. No XAUT perp. **XAUT options:** announced 10 Dec 2026, app only (daily and weekly expiries), not in the API. Spot `B-XAUT_USDT`, `I-XAUT_INR`, `B-PAXG_USDT`, `I-PAXG_INR` and `B-PAXG_BTC` also exist. | Perps: Verified (live). XAUT options: Verified as announced (blog); not in API | https://api.coindcx.com/exchange/v1/derivatives/futures/data/instrument?pair=B-XAU_USDT&margin_currency_short_name=USDT ; https://coindcx.com/blog/product-updates/xaut-options-on-coindcx-trade-gold-with-zero-trading-fees |
| 4 | Public instrument discovery API? | Yes for futures/perps (`GET /exchange/v1/derivatives/futures/data/active_instruments`, `.../instrument`) and spot (`GET /exchange/v1/markets_details`). **None for options.** | Verified (live) | https://docs.coindcx.com/#get-active-instruments |
| 5 | Live order book data? | Yes for spot and perps (REST and WebSocket). None for options. | Verified (live) | https://public.coindcx.com/market_data/v3/orderbook/B-BTC_USDT-futures/50 |
| 6 | WebSocket market data, Socket.io-based? | Yes. Socket.io is "the only officially supported library". Spot and futures use separate hosts. | Verified (docs) | https://docs.coindcx.com/#spot-sockets ; https://docs.coindcx.com/#futures-sockets |
| 7 | Mark price and index price? | Mark price yes: `mp` in the futures RT feed and socket. **No index price field** in the API. Index price is only named in the options fee text ("Qty x Index price"). | Mark: Verified (live). Index: Not documented | https://public.coindcx.com/market_data/v3/current_prices/futures/rt |
| 8 | IV and Greeks exposed? | Not in the API. The web option chain can be filtered by "Greeks", per the blog. | Not documented (API) | https://coindcx.com/blog/product-updates/crypto-options-trading-on-web-a-step-by-step-guide-for-equity-options-traders |
| 9 | Greeks direct or calculated? | Not applicable. There is no options data in the API to compute from. | Not documented | https://docs.coindcx.com/ |
| 10 | Multiplier, settlement currency, expiry, strike, option type | Perps: `unit_contract_value` (=1), `settle_currency_short_name` (USDT), `margin_currency_short_name` (USDT/INR), `settlement` ("never"), `expiry_time` ("Ignore this"). **No strike or option-type fields.** Options lot size, settlement and style are not documented anywhere. | Perps: Verified. Options: Not documented | https://api.coindcx.com/exchange/v1/derivatives/futures/data/instrument?pair=B-BTC_USDT&margin_currency_short_name=USDT |
| 11 | REST / WS rate limits | FAQ: "16/sec, 960/min". Spot order endpoints: 2000/60s (most), 300/60s for some, 30/60s for Cancel All. HTTP 429 "Too Many Requests". **No limits documented for public market data or WebSocket.** | Partially verified | https://docs.coindcx.com/#faq ; https://docs.coindcx.com/#spot-api-rate-limits |
| 12 | Public market data without auth? | Yes. FAQ: public REST endpoints, and "In Websockets, the order book and market data is available without authentication". Confirmed with live unauthenticated GETs. | Verified | https://docs.coindcx.com/#faq |
| 13 | Fees (maker/taker, GST, TDS) | Options: 0.01% maker/taker on notional (Qty x Index price), with 0% effective fee via daily refunds up to 1M USDT notional; capped at a % of premium. Delivery fee 0.0127% (BTC/ETH). 18% GST. Futures: Regular tier maker 0.02% / taker 0.05%; the API `maker_fee` 0.0236 and `taker_fee` 0.059 include GST. Gold/commodity perps: flat 0.01%/0.01%. **TDS is not stated** on the fee page ("Taxes will be levied as per applicable law"). | Fees and GST: Verified. TDS: Not documented by CoinDCX | https://coindcx.com/fees |
| 14 | Depth and snapshot/delta rules | REST spot depth levels 1–200 (default 50). Futures REST/WS depth 10/20/50. FAQ says WS order-book events are "snapshot updates only" with up to 50 levels, **but** the spot `depth-update` example shows zero-qty levels, which looks like deltas. These conflict. | Partially verified (doc contradiction) | https://docs.coindcx.com/#get-depth-update-order-book ; https://docs.coindcx.com/#faq |
| 15 | Geo/account restrictions (India dev) | Indian platform, INR rails, KYC mandatory for derivatives/options. Public data needs no account. API terms: Indian law, Mumbai courts, **no redistribution of Market Data or derived analytics to third parties**. No read-only API keys (FAQ). | Partially verified | https://docs.coindcx.com/ (Terms §2.3, §12, FAQ) ; https://coindcx.com/crypto-options-trading/ |

---

## Detailed findings

### Q1 / Q2: BTC and ETH options
- **Listed on the platform (VERIFIED, official marketing page).** https://coindcx.com/crypto-options-trading/ (fetched 2026-12-23) says: "Start Crypto Options Trading in INR ... Daily, Weekly, Monthly Expiries · Trade BTC, ETH, SOL Options". It lists markets "BTC • USDT, ETH • USDT, SOL • USDT". The FAQ says: "Bitcoin (BTC) and Ethereum (ETH) are the primary assets available for crypto options trading". KYC is mandatory and margin is INR-based.
- The web guide (dated 29 Jan 2026) describes a web option chain where users "filter contracts by Expiry, Strike price, Greeks", with "Daily / Weekly / Monthly / Yearly Expiries": https://coindcx.com/blog/product-updates/crypto-options-trading-on-web-a-step-by-step-guide-for-equity-options-traders
- **Not in the API (VERIFIED by absence).**
  - The docs table of contents has only these sections: Spot public endpoints, Spot orders, Lend, Margin, Spot Sockets, "Futures End Points", "Futures Sockets", FAQ and Errors. There is no options section.
  - A full-text search of the docs for strike, greek, implied, volatility, option_type and call/put found nothing. The only "options" matches are code variables and `time_in_force_options`.
  - The futures glossary (`kind`) says: "CoinDCX only supports perpetual contracts for now".
- **Live checks on 2026-12-23 found no option-like symbols.** Each list was checked for strike or expiry patterns:
  - `GET https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments?margin_currency_short_name[]=USDT` returned 506 pairs, all `B-<X>_USDT`. The `[]=INR` call returned the same set.
  - `GET https://public.coindcx.com/market_data/v3/current_prices/futures/rt` returned 554 pairs, all `B-<X>_USDT`.
  - `GET https://api.coindcx.com/exchange/v1/markets_details` returned 962 spot markets with `ecode` values {B, G, I, KC}.
  - `GET https://api.coindcx.com/exchange/ticker` returned 963 markets.
- No options endpoints were guessed or probed, per the research rules.

### Q3: Gold-linked derivatives
- **Perpetuals (VERIFIED, live):**
  - `B-XAU_USDT`: `underlying_currency_short_name: XAU`, `kind: perpetual`, `settlement: never`, `settle_currency_short_name: USDT`, `unit_contract_value: 1.0`, `maker_fee/taker_fee: 0.0118`, `funding_frequency: 4`, `status: active`. Live RT: `ls` 3592.79, `mp` 3592.65, `mkt: XAUUSDT`.
  - `B-PAXG_USDT`: same structure. Live RT: `ls` 3570.22, `mp` 3570.36, `fr` 5e-05.
  - **There is no XAUT perpetual.**
- The fee page lists "Commodity Futures Fees ... Gold (XAU), Gold (PAXG), Silver (XAG), Crude Oil (CL), Brent Crude Oil (BZ), Natural Gas (NATGAS)": https://coindcx.com/fees
- **XAUT options (VERIFIED as announced, app only):** the blog post dated 10 Dec 2026 says "XAUT Options offer multiple daily and weekly expiries", "zero effective trading fees on XAUT Options through daily fee rebates" and "Small XAUT Options lot sizes". No lot size number is given. The options fee page lists delivery fees only for BTC/ETH and SOL, not XAUT. https://coindcx.com/blog/product-updates/xaut-options-on-coindcx-trade-gold-with-zero-trading-fees
- **Spot (live `markets_details`):** `B-XAUT_USDT`, `I-XAUT_INR`, `B-PAXG_USDT`, `I-PAXG_INR`, `B-PAXG_BTC`.

### Q4: Instrument discovery
- **Futures (all public GET, VERIFIED live):**
  - `GET https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments?margin_currency_short_name[]={USDT|INR}` returns an array of pair strings.
  - `GET https://api.coindcx.com/exchange/v1/derivatives/futures/data/instrument?pair={pair}&margin_currency_short_name={USDT|INR}` returns an `instrument` object.
- **Spot:** `GET https://api.coindcx.com/exchange/v1/markets_details`. Fields include `pair`, `symbol`, `ecode`, `min_quantity`, `max_quantity`, `base_currency_precision`, `target_currency_precision`, `order_types` and `status`.
- Options: none.

### Q5 / Q14: Order books
- **Spot REST:** `GET https://public.coindcx.com/market_data/orderbook?pair=B-BTC_USDT` (docs: "GET /market_data/orderbook", `pair` from Market Details). Depth parameter levels are [1, 5, 10, 20, 50, 100, 200], default 50.
- **Futures REST:** `GET https://public.coindcx.com/market_data/v3/orderbook/{instrument}-futures/{10|20|50}`. Response fields: `ts`, `vs` (version), `asks`, `bids`. Price levels are a `{price: qty}` map of strings, not sorted.
  - Live: `.../B-BTC_USDT-futures/50` returned 50 asks and 50 bids.
  - In the live call, `ts` was about 18 minutes older than the RT price feed `ts`. This suggests the REST book may be cached or stale. Treat it as UNVERIFIED and re-test.
- **Spot WebSocket:** channel `{pair}@orderbook@{10|20|50}`.
  - Event `depth-snapshot` is described as "changes in the orderbook data of the pair as a snapshot".
  - Event `depth-update` is described as "changes in the orderbook data ... when the depth ... changes". Its example includes quantity `"0"` levels, which implies deltas.
- **Futures WebSocket:** channel `{instrument}@orderbook@{10|20|50}-futures`, event `depth-snapshot` (only one event documented).
- **The FAQ conflicts with the spot example.** It says "On orderbook related data on CoinDCX Websockets are snapshot updates only" and "Every new update event will have upto 50 recent orders". This contradicts the delta-looking spot `depth-update` example.
  - Recommended handling: treat each futures event as a full top-N snapshot. For spot, apply zero-qty removals, and resync by `vs` (version).
- No sequence-gap or checksum rules are documented. No update frequency is documented.

### Q6: WebSocket
- Socket.io only. The FAQ says: "CoinDCX Websockets are currently implemented via Socket.io. This is the only officially supported library".
- **Version conflict in the docs:** Setup says "only version 2.4.0 of this module would work with our Websockets", while the examples say "tested with ... socket.io-4.x.x.js".
- **Hosts:** spot `wss://stream-spot.coindcx.com`, futures `wss://stream.coindcx.com`. Subscribe with `['join', {'channelName': ...}]`. The docs say "Ping check is required to keep the socket connection alive"; the sample pings every 25s.
- **Futures public channels:**
  - `{inst}@orderbook@50-futures`
  - `currentPrices@futures@rt` (event `currentPrices@futures#update`)
  - `{inst}@trades-futures` (event `new-trade`)
  - `{inst}@prices-futures` (LTP)
  - `{inst}_1m-futures` / `_1h-futures` / `_1d-futures` (event `candlestick`)
- **Spot public channels:** `{pair}@trades`, `{pair}@prices`, `{pair}_1m`, `currentPrices@spot@10s`, `priceStats@spot@60s`.

### Q7: Mark and index price
- **Mark price (VERIFIED):** the glossary says "mp - mark price". It appears in `GET https://public.coindcx.com/market_data/v3/current_prices/futures/rt` and the `currentPrices@futures@rt` socket.
  - Live per-pair keys: `fr, h, l, v, ls, pc, mkt, btST, ctRT, skw, mp, efr, bmST, cmRT`.
  - Live `B-BTC_USDT`: `mp` 47312.58, `ls` 47310, `fr` 0.0001.
  - The docs give no description for `fr`, `efr`, `skw`, `ctRT` or `cmRT`.
  - `bmST` is "TPE mark price send time (The timestamp at which Third-Party exchange sent this event)". This implies the mark price is sourced from a third-party exchange (TPE), and `mkt` (e.g. `BTCUSDT`) looks like an external symbol. The sourcing reading is an ASSUMPTION.
  - The position `mark_price` field is "not real-time and is only for reference purpose".
- **Index price: NOT DOCUMENTED** as any API field.

### Q8 / Q9: IV and Greeks
- The API has no IV or Greeks fields and no options data to compute them from.
- The UI apparently shows Greeks (per the blog). That is UNVERIFIED for API purposes, and screen-scraping is out of scope and likely restricted by the terms.

### Q10: Contract fields
- Perp `instrument` fields, verified live:
  - `settle_currency_short_name`, `quote_currency_short_name`, `underlying_currency_short_name`, `position_currency_short_name`, `margin_currency_short_name` (USDT/INR)
  - `kind` (`perpetual`), `settlement` (`never`), `unit_contract_value` (1.0), `quanto_to_settle_multiplier` (1)
  - `price_increment`, `quantity_increment`, `min_quantity`, `max_quantity`, `min_notional`
  - `maker_fee`, `taker_fee`, `funding_frequency`, `expiry_time` (doc: "Ignore this")
- INR-margined perps are still USDT-settled. The live BTC INR call returned `settle_currency_short_name: USDT`, `margin_currency_short_name: INR`. The docs note "fee_amount and ideal_margin values are in USDT for INR Futures".
- **Options: strike, expiry, option type, multiplier and settlement style are not documented anywhere**, in the API or on the product pages. The only marketing statements are "No minimum lot size requirements, Trade with as low as ₹100" and that daily-expiry options auto-settle if ITM (fee page).

### Q11: Rate limits
- **FAQ:** "What are the rate limits applicable on CoinDCX APIs: 16/sec, 960/min".
- **Spot table (per 60s):** Create Order 2000, Create Order Multiple 2000, Order Status 2000, Multiple Order Status 2000, Cancel 2000, Edit Price 2000, Cancel Multiple by ID 300, Active Order 300, Cancel All 30.
- **Error:** `429 Too Many Requests`.
- Not documented: limits for public/market-data REST, the futures API, and WebSocket connections or subscriptions.

### Q12: Unauthenticated access
- The FAQ says public REST endpoints and WS "order book and market data" need no authentication. Only private channel `coindcx` needs `apiKey` + `authSignature`.
- All live calls in this report were unauthenticated GETs that returned HTTP 200.

### Q13: Fees (https://coindcx.com/fees, 2026-12-23)
- **Options:**
  - "Enjoy 0% Maker & Taker fees via daily fees refunds. Valid till 1M USDT notional volume."
  - Maker and taker are each 0.01% "Charged on the notional value (Qty x Index price)", with total (incl. GST) capped at a % of premium. The page shows "7% 4%", i.e. a struck-through old value; read it as 4%.
  - Delivery fee: BTC/ETH 0.0127%, SOL 0.0169%, capped at 12.5% of premium. "Daily expiry Options do not incur delivery fees."
  - Liquidation fee 0.1695%.
  - "18% GST is applicable on maker, taker, delivery & liquidation fees". "No ... STT/CTT & stamp duty".
  - Options tier volume bands: below 10M, 10M–20M, and so on, all showing 0.01%/0.01%.
- **Futures (USDT):** Regular maker 0.02% / taker 0.05%, down to VIP7 at 0.007% / 0.030%. "*18% GST on fees is applicable". Live API `maker_fee` 0.0236 = 0.02 × 1.18 and `taker_fee` 0.059 = 0.05 × 1.18, so the API values include GST (an inference that matches exactly).
- **Commodity perps (XAU, PAXG etc.):** flat 0.01% / 0.01% plus GST. Live API shows 0.0118.
- **Spot INR:** 0.50% for Regular 1. C2C 0.17%.
- **API usage:** "presently no fees or charges are levied by CoinDCX for the use of CoinDCX API" (Terms §3.1).
- **TDS:** not stated by CoinDCX. 1% TDS on VDA transfers under Indian Income-tax Act s.194S is general Indian law, an ASSUMPTION as applied to options premiums.
- Fee tier is not available via API (FAQ).

### Q15: Restrictions
- **Platform:** India-focused (INR deposits, KYC mandatory for derivatives/options). Operated by Neblio Technologies Pvt Ltd (FIU-registered).
- **API terms:**
  - Governing law is India, with Mumbai courts and Mumbai arbitration (§11–12).
  - The licence is "non-exclusive, non-transferable ... restricted" (§2.1).
  - **§2.3(c): no redistribution or display of Market Data or derived analytics to any third party.**
  - Records must be kept for 5 years (§6.6).
- **FAQ:** "No, we currently don't have Read Only APIs."
- An India-based developer can call the public endpoints without an account. Displaying the data to other users of a platform needs CoinDCX's permission.

---

## Assumptions & caveats
- Product pages (coindcx.com) returned HTTP 403 to the WebFetch tool. They were retrieved via plain HTTPS GET with a browser User-Agent on 2026-12-23. These are marketing pages, not API docs.
- **Doc contradictions:**
  - The FAQ says "Is Futures trading available through Public APIs: No, currently this feature is not available", yet the docs list futures order endpoints.
  - socket.io 2.4.0 vs 4.x.
  - Snapshot-only vs `depth-update` deltas.
  - Several "POST" endpoints (Pair Stats, Conversions) have GET samples.
- The meaning of `fr`/`efr` (likely current and estimated funding rate) and of `skw` is ASSUMED. They are undocumented.
- That mark price is sourced from a third-party exchange (TPE) is an ASSUMPTION based on the `bmST` description and `mkt` values.
- No options endpoints were guessed or probed, so an undocumented internal options API may exist. It is not a supported or usable source.
- Live prices are recorded only as observed (e.g. BTC `ls` 47310 at ts 1798001473956). They were not cross-checked.

## Open questions
1. Does CoinDCX plan a public options API (chain, strikes, expiries, IV/Greeks, index price)? Ask CoinDCX API support.
2. Options contract specs: lot size or multiplier, European/cash settlement, settlement index and time, settlement currency (INR vs USDT)? Not published.
3. Is the options book CoinDCX-native or routed to a partner or third-party venue? Not stated.
4. Will CoinDCX grant written permission or a data licence for displaying derived analytics to third parties (Terms §2.3(c))?
5. What are the rate limits for public market-data REST and WebSocket (connections, subscriptions)?
6. Are WS order-book events snapshots or deltas? Is the REST futures book stale (~18 min lag seen)?
7. How is TDS treated on options premiums and settlements, and on INR-margined futures?
