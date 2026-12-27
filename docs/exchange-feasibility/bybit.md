# Bybit — API Feasibility for Options-Arbitrage Analytics (read-only)

| Item | Value |
|---|---|
| Exchange | **Bybit** (global site https://www.bybit.com). Operating entity for Indian users is **not documented**. FIU-IND's order names **Bybit Fintech Limited**. |
| API docs | V5 intro https://bybit-exchange.github.io/docs/v5/intro · Integration guide (base URLs) https://bybit-exchange.github.io/docs/v5/guide · Changelog https://bybit-exchange.github.io/docs/changelog/v5 |
| Doc version | V5 API. Latest changelog entry **2026-12-18**. The 2026-12-15 entry added `priceFilter.tickSizeStep` for `category=option`. |
| REST base used | `https://api.bytick.com`, listed in the official guide as a mainnet host next to `https://api.bybit.com` |
| WebSocket used | `wss://stream.bytick.com/v5/public/option` worked but is **not documented**. `wss://stream.bybit.com/v5/public/option` is documented and also worked from this network. |
| Access date | **2026-12-23** (live calls about 05:16–05:25 UTC, from the developer's machine) |
| Method | Official docs and help-center pages, plus public unauthenticated REST GET and WebSocket calls. **No API keys were used.** |
| Venue-list note | **Bybit replaces Shark Exchange** in the venue list, per the user's decision of 2026-12-23. `shark_exchange.md` is kept for history only. |

---

## Executive summary

- **BTC and ETH options are live and USDT-settled.** On 2026-12-23 the API listed 812 BTC and 638 ETH option instruments, all `settleCoin: USDT`. Expiries run from daily contracts out to **24SEP27**. Of these, 717/812 BTC and 562/638 ETH had a two-sided top of book.
- **No USDC-settled options are listed today.** `/v5/market/option-base-coins` reports `settleCoin: USDT` for all 17 option base coins. The docs still say "USDT/USDC Options" in places, which is legacy wording.
- **Gold:** there are **XAUT options**: 406 instruments, expiries 23DEC26 to 29JAN27, 284 of them two-sided. Gold perpetuals are `XAUTUSDT`, `PAXGUSDT`, `XAUUSDT` (base coin `XAU`) and `XAUTPERP` (USDC). There is also an `XAUTUSDT` spot pair. Bybit's TradFi/CFD product (MT5) is separate, and per Bybit's India FAQ it is **not available to Indian users**.
- **The exchange publishes IV and Greeks.** `markIv`, `bid1Iv`/`ask1Iv`, `delta`, `gamma`, `vega` and `theta` come on REST and WebSocket, with no authentication. Bybit's help center gives the units: vega per 1% IV, theta per day. IV is a decimal (0.7945 = 79.45%), which is observed but not stated in the docs.
- **Market data is public.** REST is limited to 600 requests per 5 s per IP. Exceeding it gives HTTP 403 and a wait of 10 minutes or more. A single options WebSocket connection can carry up to 2000 args. The order book stream sends a snapshot followed by deltas, with `u`/`seq`. **There is no checksum.**
- **Fees (non-VIP):** options cost 0.02% maker / 0.03% taker × index price, capped at 7% of the option price. The delivery fee is 0.015% for BTC/ETH (0.02% for XAUT per the API), capped at 12.5% of the option's value; daily options have no delivery fee. Perpetuals are 0.02% maker / 0.055% taker. Indian users pay **18% GST** on fees, and **1% TDS** applies to spot and convert trades.
- **India:** FIU-IND fined Bybit ₹9.27 crore on 31 Jan 2025 and had its websites blocked through MeitY. Bybit says it then registered as a reporting entity and restored full service by Sept 2025, and its India GST FAQ (updated 2026-11-25) lists options among products charged GST. **However, `api.bybit.com` still fails on the developer's network** (TLS reset, curl exit 35). `api.bytick.com` works and is officially documented.
- **Main risk:** the terms forbid scraping, commercial use of data and acting as a "service bureau". Redistributing data in a public or commercial product needs written permission from Bybit.

---

## Q1–Q15 summary table

| # | Question | Answer | Status | Source URL |
|---|---|---|---|---|
| 1 | BTC options listed? | Yes. 812 instruments, USDT-settled, daily to 24SEP27, lot 0.01 | Verified (live) | https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=BTC&limit=1000 |
| 2 | ETH options listed? | Yes. 638 instruments, USDT-settled, lot 0.1 | Verified (live) | https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=ETH&limit=1000 |
| 3 | Gold-linked options/derivatives? | XAUT options (406), plus `XAUTUSDT`, `PAXGUSDT`, `XAUUSDT` and `XAUTPERP` perps and `XAUTUSDT` spot. CFD/MT5 XAUUSD is separate and unavailable in India. | Verified (live). CFD part partially verified. | https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=XAUT&limit=1000 |
| 4 | Public instrument discovery API? | `GET /v5/market/instruments-info` with `category`, `symbol`, `baseCoin` (default BTC, `All` allowed), `status`, `limit` 1–1000 (default 500) and `cursor`. Also `GET /v5/market/option-base-coins`. | Verified | https://bybit-exchange.github.io/docs/v5/market/instrument |
| 5 | REST order book for options? | `GET /v5/market/orderbook?category=option&symbol=…&limit=`. Docs say 1–25, default 1. Live `limit=100` returned 36 asks. | Verified. The depth limit is inconsistent between docs and live. | https://bybit-exchange.github.io/docs/v5/market/orderbook |
| 6 | WebSocket market data? | `wss://stream.bybit.com/v5/public/option`. Topics `orderbook.25.{sym}` (20 ms), `orderbook.100.{sym}` (100 ms) and `tickers.{sym}` (300 ms, snapshot only). Up to 2000 args per connection. | Verified (docs and live) | https://bybit-exchange.github.io/docs/v5/ws/connect |
| 7 | Mark price and index price? | `markPrice`, `indexPrice`, `underlyingPrice` and `predictedDeliveryPrice` in option tickers | Verified | https://bybit-exchange.github.io/docs/v5/market/tickers |
| 8 | IV and Greeks? | REST: `markIv`, `bid1Iv`, `ask1Iv`, `delta`, `gamma`, `vega`, `theta`. WS: `markPriceIv`, `bidIv`, `askIv` plus the same Greeks. No rho. | Verified | https://bybit-exchange.github.io/docs/v5/websocket/public/ticker |
| 9 | Greeks direct or calculated; model and units? | Exchange-computed. Help center: delta per $1, vega per 1% IV, theta per day. The pricing model is **not documented**. | Partially verified | https://www.bybit.com/en/help-center/article/Option-Greeks |
| 10 | Multiplier, settlement, expiry, strike, type fields? | `settleCoin`, `deliveryTime` (ms), `optionsType`, `lotSizeFilter`, and the symbol `BASE-DDMMMYY-STRIKE-C/P-USDT`. There is no strike field and no multiplier field; quantity is in base-coin units. | Partially verified | https://bybit-exchange.github.io/docs/v5/market/instrument |
| 11 | REST and WS rate limits? | 600 requests per 5 s per IP. HTTP 403 means wait at least 10 minutes. WS: at most 500 connections per 5 minutes per domain, at most 1000 market-data connections per IP, args string at most 21,000 characters, ping every 20 s. | Verified | https://bybit-exchange.github.io/docs/v5/rate-limit |
| 12 | Public market data without auth? | Yes, on REST and WS | Verified (live) | https://api.bytick.com/v5/market/tickers?category=option&baseCoin=BTC |
| 13 | Fees? | Options: maker 0.02% / taker 0.03% × index, cap 7% of option price. Delivery fee 0.015% BTC/ETH, cap 12.5%, none on dailies. Perps: 0.02% / 0.055%. India: 18% GST on fees; 1% TDS on spot and convert. | Verified (help center). XAUT delivery rate from the API. | https://www.bybit.com/en/help-center/article/Bybit-Option-Fees-Explained |
| 14 | Snapshot/delta rules? | A snapshot is sent first, then deltas. A new snapshot or `u=1` means reset the book. Size 0 means delete the level. `seq` is a cross-sequence number. No checksum. | Verified | https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook |
| 15 | India status and ToS? | FIU-IND penalty and website blocking in Jan 2025, followed by reported registration and service restoration. Options appear available to Indian users. `api.bybit.com` is still blocked on the developer's network, and `api.bytick.com` is an official alternative host. The ToS restrict scraping, commercial use and service-bureau use. | Partially verified | https://fiuindia.gov.in/pdfs/judgements/Bybit_Order_15_2024.pdf |

---

## Detailed answers

### Q1/Q2 — BTC and ETH options (VERIFIED, live)

- Call: `GET https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=BTC&limit=1000`. Result: `retCode 0`, **812** instruments, all `settleCoin`/`quoteCoin` `USDT`, empty `nextPageCursor`.
- The same call with `baseCoin=ETH` returned **638** instruments, all USDT.
- Sample symbol: `BTC-24SEP27-35000-P-USDT` (`displayName` `BTCUSDT-24SEP27-35000-P`), with `deliveryTime 1821772800000` (2027-09-24 08:00 UTC), `deliveryFeeRate 0.00015`, `minOrderQty 0.01`, `maxOrderQty 500`, `tickSize 5`.
- The tick size steps up: 1 below a price of 100, then 5. This is the `priceFilter.tickSizeStep` field (changelog 2026-12-15).
- Liquidity snapshot from `GET /v5/market/tickers?category=option&baseCoin=BTC`: 717/812 BTC instruments had both bid and ask, with total `volume24h` of 31,313.84 contracts. ETH: 562/638 two-sided, `volume24h` 391,102.
- **USDC options:** none are currently listed.
  - `GET /v5/market/option-base-coins` returned 17 base coins, all `settleCoin USDT`: BTC, ETH, SOL, XRP, XAUT, MNT, DOGE, HYPE, plus stock underlyings with `underlyingType 2` (NVDA, TSLA, QQQ, MU, SNDK, SKHY, SOXL, ANT, SPCX).
  - Passing `settleCoin=USDC` still returned USDT instruments, so the filter appears to be ignored for options.
  - The old USDC-style symbol `BTC-25DEC26-100000-C` returned an empty list.
  - The docs still say "USDT/USDC Options" (WS connect page; GST FAQ). Treat that as legacy wording.
- Other base coins observed: SOL 340, XRP 242, MNT 312 and DOGE 246 instruments.

### Q3 — Gold (VERIFIED, live)

- **XAUT options:** `GET /v5/market/instruments-info?category=option&baseCoin=XAUT&limit=1000` returned **406** instruments.
  - Expiries: 23DEC26, 24DEC26, 25DEC26, 26DEC26, 1JAN27, 8JAN27 and 29JAN27. Settlement is USDT.
  - `minOrderQty 0.1`, `tickSize 0.1`, `deliveryFeeRate 0.0002`.
  - Example: `XAUT-29JAN27-4800-P-USDT`.
  - Tickers: 284/406 had a two-sided quote, with total `volume24h` of 2,896.1. Greeks and IV are populated; for example `XAUT-1JAN27-3650-P-USDT` showed `markIv 0.2451`, `vega 2.0076`, `underlyingPrice 3579.53`.
- **Gold perpetuals:** `GET /v5/market/instruments-info?category=linear&symbol=…` and `/v5/market/tickers?category=linear&symbol=…`.

  | Symbol | Base / settle | Max leverage | Last price | 24h turnover | Notes |
  |---|---|---|---|---|---|
  | `XAUTUSDT` | XAUT / USDT | 75x | 3573.12 | ≈16.8M | |
  | `PAXGUSDT` | PAXG / USDT | 75x | 3568.89 | ≈2.6M | |
  | `XAUUSDT` | XAU / USDT | 150x | 3593.40 | ≈140M | Launched 2026-03-09 |
  | `XAUTPERP` | XAUT / USDC | 50x | — | ≈39k | Thin |

  All four have `fundingInterval` 240 minutes.
- **Gold spot:** `XAUTUSDT` spot is listed. `PAXGUSDT` spot returned an empty list. No PAXG options exist (`baseCoin=PAXG` returned 0).
- **TradFi/MT5 XAUUSD CFD:** separate from crypto derivatives, and not researched further. Bybit's India FAQ lists "Bybit CFD" as **unavailable to Indian users** (https://www.bybit.com/en/help-center/article/FAQ-Goods-and-Services-Tax-GST-in-India).
- **Caveat:** whether `XAUUSDT` (a perp with base coin `XAU`) counts as a TradFi product restricted in India is **unverified**.

### Q4 — Instrument discovery (VERIFIED)

- Endpoint: `GET /v5/market/instruments-info`. Params:
  - `category=option`
  - `symbol`
  - `status` (default returns PreLaunch, Trading and Delivering)
  - `baseCoin`: defaults to BTC. `All` is supported (changelog 2026-09-10).
  - `limit`: 1–1000, default 500
  - `cursor`: pass `nextPageCursor` from the previous page
- Live check: `baseCoin=All&limit=1000` returned 1000 rows with cursor `0%2C1000`, so pagination is needed.
- Base-coin discovery: `GET /v5/market/option-base-coins` (changelog 2026-09-22).
- Fields used: `symbol`, `status`, `baseCoin`, `quoteCoin`, `settleCoin`, `optionsType`, `launchTime`, `deliveryTime`, `deliveryFeeRate`, `priceFilter{minPrice,maxPrice,tickSize,tickSizeStep}`, `lotSizeFilter{maxOrderQty,minOrderQty,qtyStep}`, `displayName` and `symbolId`.
- `GET /v5/market/tickers?category=option` requires `symbol` or `baseCoin`, and also accepts `expDate` (e.g. `25DEC22`).

### Q5 — REST order book (VERIFIED, with a discrepancy)

- Endpoint: `GET /v5/market/orderbook?category=option&symbol=BTC-23DEC26-47500-C-USDT&limit=N`. Docs: "`option`: [1, 25]. Default: 1".
- Live results: `limit=25` returned 16 bids / 25 asks; `limit=26` returned 26 asks; `limit=100` returned 36 asks (the whole book). The server accepts more than 25, but the docs say 25. **Do not rely on depth beyond 25.**
- Response fields: `s`, `b[[price,size]]`, `a[[price,size]]`, `ts`, `u`, `seq`, `cts`.
- On REST, option `u` equalled `seq` (e.g. `86737581574`). The WebSocket `u` is a different, per-topic counter (see Q14), so **do not stitch REST snapshots into WS deltas by `u`.**

### Q6 — WebSocket (VERIFIED, docs and live)

- Documented URL: `wss://stream.bybit.com/v5/public/option` ("USDT/USDC Options").
- `wss://stream.bytick.com/v5/public/option` is **not in the docs** but worked live. Both returned identical data.
- Subscribe message: `{"op":"subscribe","args":["orderbook.25.<sym>","tickers.<sym>"]}`. The reply is `{"success":true,...,"data":{"successTopics":[...],"failTopics":[]},"type":"COMMAND_RESP"}`.
- Order book depths for options: **25 (20 ms) and 100 (100 ms)** (https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook).
  - `orderbook.1.<option>` was accepted but sent no data during the test window.
- `tickers.{symbol}`: options push every **300 ms**, snapshot only (changelog 2026-11-26 changed 100 ms to 300 ms).
- Limits:
  - "Options can input up to 2000 args for a single connection"
  - The `args` string may be at most 21,000 characters
  - Send `ping` every 20 s
- **Live gotcha:** subscribing to a non-existent symbol (`tickers.BTC-25DEC26-100000-C`) still came back in `successTopics`. Validate symbols against instruments-info before subscribing.
- Full coverage: 812 + 638 + 406 instruments × 2 topics ≈ 3.7k args. That needs **2 or more connections** under the 2000-args cap, and probably more under the 21,000-character cap. See the Open questions.

### Q7 — Mark and index (VERIFIED)

- Option ticker fields:
  - `markPrice`
  - `indexPrice`: "Index price"
  - `underlyingPrice`: "Underlying price". Observed to differ from the index, e.g. 47595.3 vs 47183.7 for a Mar-27 expiry, so it acts as a forward/future-style underlying for each expiry.
  - `predictedDeliveryPrice`: "has a value 30 mins before delivery"
- Mark-price klines support options (changelog 2026-03-24).
- `GET /v5/market/delivery-price?category=option&baseCoin=BTC` returned an **empty list** today, with and without `settleCoin=USDT`. The reason is unverified.

### Q8/Q9 — IV and Greeks (VERIFIED fields; units partially verified)

- REST tickers: `markIv` ("Mark price iv"), `bid1Iv` and `ask1Iv`, plus `delta`, `gamma`, `vega` and `theta`. The API docs give no units.
- WS tickers use different names for the same data: `markPriceIv`, `bidIv`, `askIv`.
- The values are exchange-computed and served directly.
- Bybit help center "Option Greeks" (last updated 2026-09-13):
  - Delta: change per $1 move in the underlying
  - Gamma: change in delta per $1
  - Vega: price change "for a 1% change in the implied volatility"
  - Theta: value lost "each day"
- **The pricing model is not documented.** Black-Scholes/Black-76 is an assumption.
- **Assumptions:**
  - IV is a decimal fraction, based on live values such as 0.7945.
  - Greeks are per 1 unit of base coin (1 BTC, 1 ETH, 1 XAUT) and in USDT.
  - BTC Mar-27 30000C vega was 38.5 at an index around 47k, which is consistent with per-1-BTC, per-1-vol-point.

### Q10 — Contract specs (PARTIALLY VERIFIED)

- **Settlement:** `settleCoin` (all USDT).
- **Expiry:** `deliveryTime` in ms (08:00 UTC), plus the date in the symbol.
- **Option type:** `optionsType` (`Call`/`Put`).
- **Strike:** parse it from the symbol `BASE-DDMMMYY-STRIKE-C|P-USDT`. There is **no separate strike field**.
- **Multiplier:** there is no multiplier field. `lotSizeFilter` quantities are in base-coin units (BTC 0.01, ETH 0.1, XAUT 0.1).
- **Assumption:** 1 contract = 1 unit of the underlying, and the premium is quoted in USDT per unit. This is consistent with the fee formula on index price × size.
- **Exercise style:** European cash settlement in USDT is an assumption, not confirmed in the API docs.

### Q11 — Rate limits (VERIFIED)

Source: https://bybit-exchange.github.io/docs/v5/rate-limit and https://bybit-exchange.github.io/docs/v5/ws/connect

- **HTTP:** "600 requests within a 5-second window per IP".
  - On HTTP `403` "access too frequent", "terminate all HTTP sessions and wait for at least 10 minutes".
  - The listed domains are `api.bybit.com`, `api.bybick.com` (sic) and regional hosts. **`api.bytick.com` is not named.** Assume the same limit applies.
- **Per-UID limits:** `retCode 10006`. These apply to authenticated endpoints only.
- **WebSocket:**
  - At most 500 connections per 5 minutes, "counted per WebSocket domain"
  - At most 1,000 market-data connections per IP, counted separately for Spot, Linear, Inverse and Options
  - Avoid connecting and disconnecting frequently
  - Options args: at most 2000 per connection; `args` string at most 21,000 characters
  - Send `ping` every 20 s

### Q12 — Public access (VERIFIED, live)

All REST `/v5/market/*` calls above and both WS hosts worked **without authentication**. The response header `X-Amz-Cf-Pop: BOM78-P11` shows `api.bytick.com` is served through CloudFront Mumbai.

### Q13 — Fees (VERIFIED, help center)

**Options** (https://www.bybit.com/en/help-center/article/Bybit-Option-Fees-Explained, last updated 2026-08-19):
- **Trading fee:** maker 0.02%, taker 0.03% (non-VIP). Fee = min(rate × index price, 7% × option price) × size.
  - Pro caps: Pro 1 7%, Pro 2–4 6%, Pro 5–6 4%.
- **Delivery fee:** 0.015% for BTC/ETH; 0.02% for SOL, MNT, XRP and DOGE. "can not be higher than 12.5% of the Option's value". "Daily Options do not incur delivery fees."
  - XAUT is not in the article; the API shows `deliveryFeeRate 0.0002`.
- **Liquidation fee:** 0.2%.
- USDC options are not mentioned.

**Perpetuals/futures** (non-VIP): maker 0.02%, taker 0.055% (https://www.bybit.com/en/help-center/article/Trading-Fee-Structure; figures from the search summary, so treat them as partially verified).

**India** (https://www.bybit.com/en/help-center/article/FAQ-Goods-and-Services-Tax-GST-in-India, last updated 2026-11-25):
- **18% GST** "on top of the trading fees". The covered products include "USDT/USDC Options".
- **1% TDS** applies to crypto-to-fiat and crypto-to-crypto trades: spot, One-Click Sell, Convert, and some margin. Derivatives and options are **not listed** for TDS, but Bybit "may apply TDS" to scenarios not listed.

For analytics, model the fee drag on each leg as `min(0.0003×index, 0.07×premium)×1.18` for an Indian taker.

### Q14 — Order book snapshot/delta (VERIFIED, docs and live)

Source: https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook and https://bybit-exchange.github.io/docs/faq#how-can-i-process-websocket-snapshot-and-delta-messages

- **Message order:** after subscribing you get `type:"snapshot"`, then `type:"delta"` messages.
- **Any new snapshot:** reset the local book.
- **Delta handling:** size `0` means delete the level; an unknown price means insert it; otherwise update it.
- **`u=1`:** "snapshot data due to the restart of the service". Overwrite the book.
- **`seq`:** "Cross sequence"; a smaller value means older data. Use it to compare data across depths.
- **No checksum.**
- **Live observations:**
  - `u` increments by 1 per message within a topic (720028 → 720029 → 720030 for `orderbook.25`).
  - `orderbook.100` on the same symbol had its own `u` counter (554163…).
  - Messages carry `ts` (gateway time) and `cts` (matching-engine time).
- **Recommended handling:**
  - Treat a gap in `u` as a desync and resubscribe.
  - Drop messages whose `seq` is older than the book's.
- Top-of-book IVs are also in the ticker stream, which is a simpler source for arbitrage scans.

### Q15 — see "India access & legal" below

---

## India access & legal

| Topic | Finding | Status | Source |
|---|---|---|---|
| FIU-IND penalty | Order **15/DIRFIU-IND/2024** dated **31 Jan 2025**: ₹9,27,00,000 penalty on **Bybit Fintech Limited** under PMLA s.13, for operating as a VDA SP without registration or compliance | Verified (official PDF) | https://fiuindia.gov.in/pdfs/judgements/Bybit_Order_15_2024.pdf |
| URL blocking | The PIB release of 31 Jan 2025 says FIU-IND had Bybit's websites blocked under the IT Act, 2000, through MeitY | Partially verified (PIB text seen only as reproduced by news outlets) | https://inc42.com/buzz/fiu-slaps-inr-9-3-cr-penalty-on-crypto-platform-bybit/ |
| Suspension and return | Bybit suspended Indian services from 12 Jan 2025. It reportedly registered with FIU-IND as a reporting entity and partly resumed in Feb 2025. "Full" trading was restored on 8 Sep 2025, app first, website in phases. | Partially verified (press; no FIU-IND registration ID found) | https://www.coindesk.com/markets/2025/09/08/bybit-resumes-full-crypto-trading-in-india-after-paying-usd1m-fine-securing-compliance |
| Current onboarding and options for Indians | The India GST FAQ (2026-11-25) applies GST to "USDT/USDC Options" and derivatives. Its "unavailable in India" list is Card, Pay, Trading Bot, Legacy Crypto Loan, CFD and altcoin P2P. Options are **not** excluded, which implies they are available. | Partially verified | https://www.bybit.com/en/help-center/article/FAQ-Goods-and-Services-Tax-GST-in-India |
| India entity | No India-specific entity or registration number is documented | Not documented | — |
| `api.bybit.com` in India | Fails on the developer's network: curl exit 35 (TLS connect error/reset). `www.bybit.com` returned 403 to curl. `stream.bybit.com` WS **worked**. Whether this is a residual government block, an ISP block or bot protection is **unverified**. | Verified (as observed); cause unverified | Live test 2026-12-23 |
| `api.bytick.com` | **Officially documented** mainnet REST host: "`https://api.bybit.com` / `https://api.bytick.com`". `stream.bytick.com` is **not** documented but works. | Verified (REST) / Unverified (WS) | https://bybit-exchange.github.io/docs/v5/guide |
| ToS on automated access and data | The global ToS page could not be retrieved (403 to curl; JS-only to the fetcher). See the clauses below. | Partially verified | https://www.bybit.com/common-static/compliance/legal/BYBIT/b2e1c94c53ee5e12e165919de919337e.pdf |

The ToS clauses come from the **Bybit UAE (VARA) entity's** General T&C, "Last Updated: 23 January 2026":
- 6.1: use "solely for your own Account or your internal business purposes"
- 6.2: no providing access to third parties "nor act as a service bureau"
- 6.3(k): no "robot, spider … to download, retrieve, index, 'data mine', 'scrape'" the Platform
- 40.4(a): no "derivative works of … any data or content"
- 40.4(e): no "commercial use of the Site or Platform"

It is an **assumption** that the global terms that apply to Indian users are similar.

**Legal takeaway:** personal or internal analytics over the documented public API is the intended use. A public or commercial app that shows Bybit data to third parties should get written permission from Bybit, or limit itself to derived signals. Get legal review.

---

## Assumptions & caveats

1. Greeks are per 1 unit of underlying in USDT; IV is decimal; the pricing model is Black-style. None of these is stated in the API docs.
2. 1 contract = 1 unit of base coin (there is no multiplier field).
3. The REST order-book depth cap of 25 is documented, but the server returned more. This may change without notice.
4. `stream.bytick.com` is undocumented. Prefer `stream.bybit.com`, which worked here, and keep bytick as a fallback.
5. The `settleCoin` filter on option instruments appears to be ignored. Do not use it to separate USDT from USDC.
6. The cause of the `api.bybit.com` failure on the developer's network is not established. Indian blocking may vary by ISP.
7. Perp fee figures come from help-center search summaries; the page was not quoted in full.
8. The legal analysis relies on the UAE-entity T&C, not the global ToS.
9. Market numbers (prices around BTC 47k and gold around 3.57k) are a point-in-time live snapshot from 2026-12-23.

## Open questions

1. Does Bybit currently hold a valid FIU-IND registration, and what is the registration number? It is not found on an official FIU-IND page.
2. Is a government blocking order still in force against `bybit.com` domains, or was it lifted? Which ISPs block it?
3. What is the global ToS text, and is there a market-data redistribution licence for commercial display?
4. What pricing model do the Greeks use, and are they per contract or per unit? This needs confirmation from Bybit API support.
5. Why does `/v5/market/delivery-price` return empty for options?
6. Is `XAUUSDT` (base coin XAU) available to Indian users, given that CFDs are excluded?
7. How many option args fit on one connection in practice? The 21,000-character cap likely binds before 2000 args with long symbols such as `BTC-24SEP27-35000-P-USDT`.

## Verdict

- **(A) BTC options arbitrage: GO.** The chain is deep, two-sided, and comes with exchange-computed IV and Greeks, all public over REST and WS via `api.bytick.com` / `stream.bybit.com`.
- **(B) ETH options arbitrage: GO.** Same as BTC.
- **(C) Gold analytics: GO (data).** There are XAUT options (406, out to one month) and four gold perps, which allow cross-venue XAUT option comparison, e.g. with Delta India. The XAUUSD CFD is out of scope and unavailable in India.
- **(D) Futures/perps-only products: GO.** Linear USDT/USDC perps, including gold, are on the same public API.
- **(E) Reasons to exclude:** none technical. The risks are:
  - India regulatory history (2025 penalty and blocking)
  - The primary domain is still unreachable on the developer's network
  - ToS restrictions on commercial or redistribution use
