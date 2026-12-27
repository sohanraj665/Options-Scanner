# Shark Exchange: API Feasibility for an Options Arbitrage Analytics Platform

> **Status: REPLACED by Bybit (user decision, 2026-12-23).** This report is kept for the record. See [bybit.md](bybit.md).
> **Update 2026-12-26:** see [liquidity_source_shark_exchange.md](liquidity_source_shark_exchange.md). Shark's options run on Pi42's white-label options engine. Its public front-end code uses Bybit's exact option data schema (all 24 ticker fields, `lotSizeFilter`, `deliveryFeeRate`, Bybit symbol format `BTC-29JAN27-100000-C-USDT`) via Shark's own hosts. Bybit is the most likely price and hedge source (medium confidence); actual order routing to Bybit is **not proven**. No XAUT options on Shark.
> Follow-up check on 2026-12-23: Shark's official help pages and trading policy never mention Bybit. The trading policy states the Company is "the counterparty to all transactions". The claim that Shark sources its options liquidity from Bybit is **unverified**. Some specs match Bybit (settlement index averaged over 07:30–08:00 UTC, 0.015% delivery fee, USDT quoting), but these are also industry conventions shared by Deribit. Shark options settle in INR; Bybit options settle in USDT.

| Field | Value |
|---|---|
| Identified site | https://sharkexchange.in ("Shark Exchange", India-focused crypto derivatives venue) |
| Operator | Lightningnodes Technologies Private Limited ("Lightning Nodes Technologies Private Limited" on site), CIN U62099GJ2023PTC143842, Ahmedabad, Gujarat. The same legal entity and CIN operate **Pi42** (pi42.com). See https://sharkexchange.in/about-us and https://sharkexchange.in/legal/terms-and-conditions |
| API docs | https://docs.sharkexchange.in ("Shark API Reference Documentation", changelog dated 16-12-2025 to 29-01-2026) |
| REST base (documented) | https://api.sharkexchange.in/ |
| Public WebSocket (documented) | https://fawss.sharkexchange.in/ (Socket.IO, not raw WS) |
| Help centre (options) | https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043496-introduction-to-shark-exchange-options |
| Fee page | https://sharkexchange.in/fee-structure |
| Access date | 2026-12-23 (public API calls made at 2026-12-23 04:51 UTC) |
| Researcher scope | Analytics only, no keys used, no authenticated calls |

---

## Identification of the exchange

The name "Shark Exchange" is ambiguous. Candidates found:

| # | Candidate | Domain | Operator | What it offers | Evidence it is official / relevant |
|---|---|---|---|---|---|
| 1 | **Shark Exchange (India)** | https://sharkexchange.in | Lightningnodes Technologies Pvt Ltd (CIN U62099GJ2023PTC143842) | USDT- and INR-margined perpetual futures (~223 contracts), BTC/ETH options (web UI), metals perps (XAU, XAG, PAXG, XAUT) | Own site with legal pages, about-us, CIN, claimed FIU-IND REID VA00045558; iOS app "Shark Exchange" links to sharkexchange.in (https://apps.apple.com/in/app/shark-exchange/id6755816691); Google Play app com.sharkexchange.app linked from site; API docs at docs.sharkexchange.in; live public API responds |
| 2 | Pi42 (sister brand, same operator) | https://pi42.com | Same entity/CIN (per Pi42 KYC-AML page, https://pi42.com/kyc-aml, seen in search snippet; direct fetch returned HTTP 403) | Indian crypto futures exchange | Shark's own API responses and web page reference `storage.googleapis.com/pi42-dev-static/...` icon assets, i.e. shared/forked Pi42 stack |
| 3 | sharkexchange.com | https://sharkexchange.com | None | Domain redirects (HTTP 301) to a domain-for-sale listing at brandbucket.com | Not an exchange |
| 4 | "Anonymous Shark Exchange" | anonymouscryptoexchange.com | Unknown | Appears on Trustpilot (https://ca.trustpilot.com/review/anonymouscryptoexchange.com); not investigated further | Not a derivatives venue as far as found; unrelated |
| 5 | SHARK / Sharky / Money Sharks tokens | coingecko, mudrex listings | n/a | Tokens, not exchanges | Name collisions only |
| 6 | "Shark-fin options" | n/a | n/a | A structured-product type (e.g. mentioned in options market reports) | Not an exchange; possible source of confusion |

**Pick: Candidate 1, https://sharkexchange.in.** It is the only crypto venue found that trades under that name, is India-focused, lists options, and has public API docs and live endpoints. **Confidence: high** that this is the intended "Shark Exchange". Ambiguity is still flagged: it seems to be a second brand of Pi42's operator, not an independent exchange, and no other credible "Shark Exchange" derivatives venue was found.

---

## Executive summary

- Shark Exchange is an India-only, KYC-gated crypto derivatives venue launched around 2025 (site footer "© 2025–2026"). Its iOS listing calls it a crypto futures platform.
- **Options exist in the product UI** (BTC-USDT and ETH-USDT, European, cash-settled, quoted in USDT, margined and settled in INR per help centre). **The public API documentation covers futures (perpetuals) only.** There is no documented options instrument list, options chain, IV, Greeks, or options order book endpoint. The word "option" (as a product) does not appear in the API docs.
- The front-end JavaScript bundle references an undocumented host `https://api-options.sharkexchange.in` and authenticated paths such as `/v1/user/create-options-account`. Per the strict rules it was **not called** because it is not in official docs.
- Public, unauthenticated futures market data works: `exchangeInfo`, `depth`, `ticker24Hr`, `aggTrade`, `klines` (REST), and Socket.IO topics including `@markPrice` and `@depth_<grouping>`.
- Gold-linked **perpetual futures** exist (XAUUSDT, XAUINR, XAUTUSDT, PAXGUSDT, PAXGINR; also XAGUSDT/XAGINR). **No gold options.**
- Fees and contract parameters disagree across official sources (fee page vs API vs help centre), which hurts arbitrage accuracy.
- **Verdict:** Not usable for BTC/ETH options arbitrage via API today. It could be a limited source for INR/USDT perp and gold-perp analytics, but the ToS bans data gathering tools and limits use to India residents. Exclude from the options scanner. At most, list it as "monitor for an options API".

---

## Q1–Q15

| # | Question | Answer | Status | Source URL |
|---|---|---|---|---|
| 1 | BTC options listed? | Yes on the web UI (BTC-USDT options chain page, European, cash-settled). Not exposed in the documented API; contract fields on the public page rendered blank. | Partially verified | https://sharkexchange.in/options/btcusdt ; https://sharkexchange.in/fee-structure |
| 2 | ETH options listed? | Yes on the web UI (ETH-USDT). Same API caveat as Q1. | Partially verified | https://sharkexchange.in/options/ethusdt ; https://sharkexchange.in/fee-structure |
| 3 | Gold-linked options/derivatives? | No gold options found. Gold **perpetuals** exist: XAUUSDT, XAUINR (contractType `TRADIFI_PERPETUAL`), XAUTUSDT, PAXGUSDT, PAXGINR (`PERPETUAL`), max leverage 50–75x. | Verified (perps); options: Not documented | https://api.sharkexchange.in/v1/exchange/exchangeInfo |
| 4 | Public instrument discovery API? | Yes for futures: `GET /v1/exchange/exchangeInfo` returned 223 contracts (189 PERPETUAL, 34 TRADIFI_PERPETUAL), **0 options**. No options discovery endpoint documented. | Verified (futures); options: Not documented | https://docs.sharkexchange.in ; https://api.sharkexchange.in/v1/exchange/exchangeInfo |
| 5 | Live order book data? | Futures: yes, `GET /v1/market/depth/{pair}` (unauthenticated, live 200 response). Options: not documented. | Verified (futures); options: Not documented | https://docs.sharkexchange.in ; https://api.sharkexchange.in/v1/market/depth/BTCUSDT |
| 6 | WebSocket market data? | Futures: Socket.IO server `https://fawss.sharkexchange.in/`, topics `pair@depth_<grouping>`, `@kline_<i>`, `@markPrice`, `@aggTrade`, `@ticker`, `@marketInfo`, `markPriceArr`, `tickerArr`, `allContractDetails`. Options: not documented. Not connection-tested. | Verified from docs (not tested) | https://docs.sharkexchange.in |
| 7 | Mark price and index price? | Mark price: yes for futures (WS `@markPrice`, klines `priceType=MARK_PRICE`). Index price: no API field documented. The help centre says options settle on the average index price over the 30 min before expiry, but there is no index API. No option mark price is documented. | Partially verified | https://docs.sharkexchange.in ; https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043496-introduction-to-shark-exchange-options |
| 8 | IV and Greeks exposed? | UI only: the option chain has a "Greeks" tab (Delta, Gamma, Theta, Vega) and the help centre mentions IV. Not in the API. | Partially verified (UI); API: Not documented | https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043500-option-greeks-implied-volatility-explained |
| 9 | Greeks direct or calculated? | Not documented. The help article does not name a model or say whether the exchange computes them. You would have to calculate them yourself from prices, which you can't get via API. | Not documented | same as Q8 |
| 10 | Multiplier, settlement ccy, expiry, strike, option type fields? | Options: no API fields. Help centre: European, cash-settled, quoted USDT, margined/settled INR; final settlement uses the average index over 30 min before expiry; delivery window 1:00–1:30 PM IST; "Daily Options" exist. Contract size and strike grid: not documented. Futures exchangeInfo has precision, min/max qty, `contractType`, `marginAssetsSupported`, `conversionRates`, and no explicit multiplier. | Partially verified | https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043496-introduction-to-shark-exchange-options ; https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043498-shark-exchange-options-trading-fees-explained ; https://docs.sharkexchange.in |
| 11 | REST/WS rate limits? | REST: place-order 20/s; delete-order 30/min; "All other endpoints" 60/min. The docs say public endpoints are also rate-limited, with no separate figure. WS: no limits documented. | Verified (REST, as documented); WS: Not documented | https://docs.sharkexchange.in (section "API Rate Limits") |
| 12 | Public market data without auth? | Yes for futures. The docs list `/v1/market/klines`, `/depth`, `/aggTrade`, `/ticker24Hr` as no-key endpoints, and `exchangeInfo` also responded without auth. Options: no public API. | Verified (futures) | https://docs.sharkexchange.in ; live calls below |
| 13 | Fee schedule & conventions? | Fee page: perps 0.016% maker / 0.040% taker; options 0.010% maker/taker, cap 5% of premium, delivery 0.015% (ITM only; none on daily), liquidation 0.20% (sellers); +18% GST. Help centre: options 0.012%, fee = min(rate × index, cap% × premium) × size, cap 12.5%. API exchangeInfo: BTCUSDT makerFee 0.02 / takerFee 0.06; BTCINR 0.05 / 0.1. **The three sources conflict.** | Partially verified (conflicting) | https://sharkexchange.in/fee-structure ; https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043498-shark-exchange-options-trading-fees-explained ; https://api.sharkexchange.in/v1/exchange/exchangeInfo |
| 14 | Order-book depth & snapshot/delta rules? | REST depth returned 20 levels per side, with fields `U`, `u`, `pu` (first/last/previous update IDs, Binance-futures style). WS `@depth_<grouping>`; grouping from `depthGrouping`. No documented snapshot+delta sync procedure, depth-limit parameter, or sequencing guarantee. | Partially verified | https://docs.sharkexchange.in ; https://api.sharkexchange.in/v1/market/depth/BTCUSDT |
| 15 | Restrictions for India-based developer? | Accounts are for India residents (FEMA definition) aged 18+, with mandatory KYC (Aadhaar/PAN). Services are India-only. The ToS forbid data mining, robots, crawlers, and systematic extraction or database building, and ban redistribution without written consent. API keys need an account. Using public market data for analytics may conflict with the ToS; get written permission. | Verified (ToS text) | https://sharkexchange.in/legal/terms-and-conditions |

---

## Detailed notes

### Live public calls (2026-12-23 ~04:51 UTC, no auth, no keys)

| URL | Result |
|---|---|
| https://api.sharkexchange.in/v1/exchange/exchangeInfo | 200. `markets: ["INR","USDT"]`; 223 contracts; contractType counts: PERPETUAL 189, TRADIFI_PERPETUAL 34; no option contracts. `conversionRates.INR_MARGIN_USDT = 106`. Icon URLs under `storage.googleapis.com/pi42-dev-static/...` |
| https://api.sharkexchange.in/v1/exchange/exchangeInfo?market=USDT | 200, same structure |
| https://api.sharkexchange.in/v1/market/depth/BTCUSDT | 200. `e:"depthUpdate"`, 20 bids / 20 asks, best bid ~47299.8 / best ask ~47300.9, `U/u/pu` present, `st:1` (undocumented field) |
| https://api.sharkexchange.in/v1/market/ticker24Hr/BTCUSDT | 200. last `c:"47300.4"`, 24h volume `v:"360511.457"` |
| https://api.sharkexchange.in/v1/market/depth/XAUUSDT | 200. gold perp book, best bid ~3592.77 / ask ~3592.88 |
| https://api.sharkexchange.in/ | 404 `{"message":"Cannot GET /"}` (NestJS-style) |
| https://sharkexchange.com | 301 to a brandbucket.com domain-for-sale page |

Not called: `https://api-options.sharkexchange.in`. It appears only in the website's JS bundle and in no official doc.

### Options product (from UI/help centre, not API)
- The options chain page has tabs "Pricing", "Greeks", and "Volume & Open Interest", plus Calls/Puts filter, order book, and trade book. Contract fields (expiry, min size, tick, settlement asset) rendered "-" without login. Delivery method is "Cash settled on expiry", delivery time "01:30 PM" (help centre says IST). https://sharkexchange.in/options/btcusdt
- Underlyings are BTC-USDT and ETH-USDT only (https://sharkexchange.in/fee-structure).
- European, cash-settled, quoted in USDT, margined and settled in INR (https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043496-introduction-to-shark-exchange-options).
- Buyers are never liquidated; sellers pay a 0.20% liquidation fee.

### API docs character
- The docs follow a Binance-futures-like schema (`depthUpdate`, `aggTrade`, `24hrTicker`, HMAC-SHA256 signatures). The changelog says "Added: Futures REST and WebSocket APIs" (16-12-2025) and has no options entry through 29-01-2026.
- WebSocket is Socket.IO (`socket.io-client` / `python-socketio`), so you need a Socket.IO client, not a plain WebSocket.
- Klines are `POST /v1/market/klines` (not GET), with optional `priceType=MARK_PRICE|LAST_PRICE`.

---

## Red flags / due diligence

1. **Shared operator with Pi42.** Same company name and CIN as Pi42, and the backend serves `pi42-dev-static` assets. Shark is effectively a second brand on the Pi42 stack. That is not a red flag by itself, but check that the FIU-IND registration (REID VA00045558, self-declared on site) covers the Shark brand.
2. **FIU-IND registration not independently verified.** FIU-IND does not publish a live list of registered VASPs. Official counts: 54 registered as of 9 Mar 2026, per a Lok Sabha answer reported in secondary sources. Shark, Pi42 and Lightningnodes were **not** among the six named providers in the Sept 2026 FIU non-compliance action (https://newsonair.gov.in/fiu-ind-cracks-down-on-15-vda-service-providers-over-pmla-non-compliance/), but 9 of the 15 were unnamed.
3. **Recent launch.** Site copyright is 2025–2026, the API docs start Dec 2025, and app versions run from v2.2.0 (25 Mar) to v5.4.6 (Dec). The company was incorporated in 2023 (CIN year).
4. **Inconsistent official figures.** Fees differ between the fee page, help centre, and API. The fee page has an internal conflict on the delivery-fee cap (5% vs 7%). The help centre fee examples contain arithmetic errors. Leverage claims vary (150x vs examples).
5. **Thin and mixed reviews.** Trustpilot has very few reviews. A third-party aggregator reports a 2.9 rating from 6 reviews, mostly negative (https://tradersunion.com/reviews/sharkexchange-in/). App Store reviews mention slippage, SL/TP problems and slow withdrawals.
6. **The ToS forbid robots, data mining, and extraction.** This is a legal risk for scraping and possibly for API-based analytics without written consent.
7. **High leverage (up to 150x)** on retail perps, plus TradFi perps (NVDA, TSLA, CL, NATGAS) offered to Indian retail. The regulatory treatment of these products in India is unclear.

---

## Assumptions & caveats

- ASSUMPTION: sharkexchange.in is the "Shark Exchange" the user meant. No other credible venue with that name was found.
- ASSUMPTION: options run on a separate, undocumented backend (`api-options.sharkexchange.in`). This is inferred from the JS bundle and not verified.
- UNVERIFIED: whether an options API exists for account holders or whether the API key covers options.
- UNVERIFIED: depth level count is configurable. 20 levels was observed once, not documented.
- UNVERIFIED: FIU-IND REID VA00045558 (self-declared).
- Today's prices (BTC ~47.3k USDT) are recorded as returned by the API on the access date.
- The ToS were read only to ~100k of 110k characters. The governing-law clause was not captured.

## Open questions

1. Is there a public or private options market-data API (instrument list, chain, mark/IV/Greeks, order book)? Ask support or the API team.
2. What are the options contract size, strike grid, expiry calendar (daily/weekly/monthly), and expiry timestamp/timezone?
3. Which fee figures are authoritative: fee page 0.010%, help centre 0.012%, or API `makerFee` fields? What units are the API `makerFee/takerFee` in?
4. What is the depth snapshot/delta sync procedure on WS, and are there WS connection/subscription limits?
5. Does the ToS prohibition on data gathering tools apply to read-only use of the documented public API, and is redistribution of derived analytics allowed?
6. Is FIU-IND registration VA00045558 confirmed for Lightningnodes Technologies, and does it cover both the Pi42 and Shark brands?
7. Is there an official index price feed for BTC/ETH (used for options settlement)?
