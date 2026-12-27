# Delta Exchange — API Feasibility for Options-Arbitrage Analytics (read-only)

| Item | Value |
|---|---|
| Exchange | **Delta Exchange India** (primary). Operator: Excelium Technologies Private Limited, FIU-IND REID `VA00041101`. Global entity: Delta Exchange Global, run by Bit Protocol S.A. (Panama). |
| Official sites | India: https://www.delta.exchange/ (`https://india.delta.exchange/` returns 301 to it). Global: https://global.delta.exchange/ |
| API docs (India) | https://docs.delta.exchange/ (REST v2; changelog latest entry **16.10.26**) |
| API docs (Global) | Linked from the global site as `https://docs-global.delta.exchange/`, but that host **did not resolve (DNS ENOTFOUND)** on the access date. India changelog entry 20.02.25 says "Created separate documentation site for Indian and Global site". |
| REST base | India: `https://api.india.delta.exchange` · Testnet India: `https://cdn-ind.testnet.deltaex.org` · Global: `https://api.delta.exchange` (docs: "belongs to Delta Global and it can not used here") |
| WebSocket | India public: `wss://public-socket.india.delta.exchange` · India private/legacy: `wss://socket.india.delta.exchange` · Testnet public/private: `wss://socket-ind-pub.testnet.deltaex.org` / `wss://socket-ind.testnet.deltaex.org`. Global public `wss://public-socket.delta.exchange` worked in a live test (not seen in docs). |
| Fee pages | India: https://www.delta.exchange/fees · Global: https://global.delta.exchange/fees |
| Access date | **2026-12-23** (live calls run about 04:50 UTC) |
| Method | Official docs were read from the raw HTML. Public unauthenticated GET and WebSocket calls were made with no API keys. |

---

## Executive summary

- **India has live, two-sided BTC, ETH and XAUT (Tether Gold) options.** These are vanilla European-style calls and puts, settled in USD with INR as the funding rail. On 2026-12-23 the products endpoint reported `total_count` **1088** option products: BTC 610, ETH 289, XAUT 101. All 1088 option tickers had a best bid and a best ask.
- **Gold:** India lists **XAUT options** (expiries 231226, 241226 and 251226 only) plus `XAUTUSD`, `PAXGUSD` and `SILVERUSD` perpetuals. Global lists only a `PAXGUSDT` perpetual and no gold options.
- **Exchange-computed Greeks and IV are published on REST and WebSocket:** delta, gamma, theta, vega and rho, plus bid IV, ask IV and mark IV. Mark price, the spot index and the 30-minute TWAP settlement index are also exposed.
- **Market data is fully public.** It needs no authentication over REST or WebSocket. Order-book feeds come as a full-depth snapshot followed by incremental updates, with `seq` sequence numbers and a **CRC32 checksum**. I confirmed the checksum matches on a live snapshot.
- **Fees (India):** options 0.01% maker and 0.01% taker on underlying notional, capped at **3.5% of premium**, plus **18% GST**. BTC and ETH perpetuals are 0.02% maker and 0.05% taker. Fees on Global differ (see Q13).
- **Global entity:** its Terms of Use **exclude residents of India**, and the global site tells Indian users to sign up on Delta India. Global's option book is smaller: 352 option products, BTC and ETH only.
- **Watch out:** REST `/v2/tickers` responses are **CDN-cached** (`Cache-Control: public,max-age=10`). Use WebSocket for arbitrage-grade freshness. The legacy channels `l2_orderbook`, `l2_updates` and `v2/ticker` were scheduled for removal on 31 Oct 2026. Use `ob_l2`, `ob_updates` and `ticker` on the public endpoint instead.

---

## Q1–Q15 summary table

| # | Question | Answer | Status | Source URL |
|---|---|---|---|---|
| 1 | BTC options listed? | **Yes**, on India and Global. India had 313 calls and 297 puts with 7 expiries (231226 to 260227). Global had 290, with expiries to 010127. | Verified (live) | https://api.india.delta.exchange/v2/products?contract_types=call_options,put_options&states=live&page_size=1000 ; https://api.delta.exchange/v2/products?contract_types=call_options,put_options&states=live&page_size=1000 |
| 2 | ETH options listed? | **Yes**. India had 289 with 7 expiries. Global had 62 with 2 expiries. | Verified (live) | same as #1 |
| 3 | Gold-linked derivatives? | **India: XAUT options** (101, 3 expiries) plus `XAUTUSD` and `PAXGUSD` perpetuals (and `SILVERUSD`). **Global: `PAXGUSDT` perpetual only**, with no gold options. | Verified (live) | https://api.india.delta.exchange/v2/tickers?contract_types=call_options ; https://api.delta.exchange/v2/tickers?contract_types=perpetual_futures,futures,call_options,put_options&underlying_asset_symbols=XAUT,PAXG |
| 4 | Public instrument discovery API? | **Yes**. `GET /v2/products` (filters `contract_types`, `states`, `expiry`; cursor pagination), `GET /v2/products/{symbol}`, `/v2/assets`, `/v2/indices` | Verified (docs + live) | https://docs.delta.exchange/ |
| 5 | Live order book data? | **Yes**. REST `GET /v2/l2orderbook/{symbol}?depth=N` returned option books on India and Global. The WebSocket channels are `ob_l1`, `ob_l2` (top 15 levels) and `ob_updates` (full depth). | Verified (docs + live) | https://docs.delta.exchange/ ; https://api.india.delta.exchange/v2/l2orderbook/C-BTC-47400-241226?depth=5 |
| 6 | WebSocket market data? | **Yes**. Channels `ticker`, `ob_l1`, `ob_l2`, `ob_updates`, `trades`, `mark_price`, `candlestick_*`, `spot_price`, `spot_30mtwap_price`, `funding_rate`, `product_updates`, `system_status` | Verified (docs + live test) | https://docs.delta.exchange/ (Websocket Feed) |
| 7 | Mark price and index price? | **Yes**. Ticker fields `mark_price` and `spot_price`. WS `mark_price` takes `MARK:<symbol>`. WS `spot_price` covers `.DE…USD` indices such as `.DEXBTUSD`, `.DEETHUSD` and `.DEXAUTUSD`. `spot_30mtwap_price` is the options settlement index. | Verified (docs + live) | https://docs.delta.exchange/ |
| 8 | IV and Greeks exposed? | **Yes**. `quotes.bid_iv`, `quotes.ask_iv`, `quotes.mark_iv`, `mark_vol`, and `greeks.{delta,gamma,theta,vega,rho,spot}`. On WS these are `g`, `qiv` and `sp`. | Verified (docs + live) | https://docs.delta.exchange/ ; https://api.india.delta.exchange/v2/tickers?contract_types=call_options,put_options&underlying_asset_symbols=BTC |
| 9 | Greeks direct or calculated? | **Provided directly by the exchange.** The pricing model, units (theta per day? vega per 1 vol point?) and rate input are **not documented**. | Partially verified | https://docs.delta.exchange/ (Ticker schema) |
| 10 | Contract fields | `contract_value` (BTC 0.001, ETH 0.01, XAUT 0.001), `contract_unit_currency`, `settling_asset.symbol` (India `USD`; Global `USDT`), `settlement_time` (ISO, e.g. `2026-12-23T12:00:00Z`), `strike_price`, `contract_type` (`call_options`/`put_options`), `notional_type` (`vanilla`), `spot_index` | Verified (live + docs) | https://api.india.delta.exchange/v2/products?contract_types=call_options,put_options&states=live&page_size=1000 |
| 11 | Rate limits | REST: weighted quota of **20,000 per fixed 5-minute window**, per IP when unauthenticated. Products, orderbook, tickers and candles cost **3** each; unlisted endpoints cost 1. An overrun returns HTTP 429 with `X-RATE-LIMIT-RESET`. WS: **150 connections per 5 min per IP**, idle disconnect after 60 s, and at most **100 symbols per connection** for `ob_l2` and `ob_updates`. No documented WS message-rate limit. | Verified (docs) | https://docs.delta.exchange/ (Rate Limits; Websocket Feed) |
| 12 | Public data without auth? | **Yes**, for REST market endpoints and the public WS endpoint. All calls here were made without keys. | Verified (live) | https://docs.delta.exchange/ |
| 13 | Fee schedule | **India:** options 0.01% maker and taker on notional (contracts × lot × index price), capped at **3.5% of premium** (10% is struck through on the page), plus **18% GST** on fees. Settlement charges the taker fee. BTC perpetual 0.02% maker / 0.05% taker. **Global:** options 0.015% maker, taker and settlement, capped at **7.5% of premium**. **TDS: not documented** on any official page I read. | Verified (official fee pages + live `*_commission_rate`); TDS Not documented | https://www.delta.exchange/fees ; https://global.delta.exchange/fees |
| 14 | Order-book depth and update rules | `ob_updates` sends a full-depth `action:"snapshot"`, then `action:"update"` messages every 100 ms. `seq` must increase by exactly +1; on a gap, resubscribe. Size `0` deletes a level. `cs` is the CRC32 of the top 10 ask and bid levels. `ob_l2` sends the top 15 levels every 500 ms. Legacy `l2_orderbook` and `l2_updates` were deprecated on 31 Oct 2026. | Verified (docs + live checksum match) | https://docs.delta.exchange/ (ob_updates; Changelog 14.10.26) |
| 15 | Geographic and account restrictions | Indian users must use Delta India: FIU-registered, KYC via PAN, Aadhaar (DigiLocker) and a selfie, INR-only deposits and withdrawals. Global Terms exclude residents of India. Public market data needed no account. | Verified (official ToU, help center, live) | https://global.delta.exchange/terms-of-use ; https://www.delta.exchange/terms-of-use ; https://www.delta.exchange/support/solutions/articles/80001178028 |

---

## Detailed findings

### Q1 / Q2 / Q3 — Listings (live, 2026-12-23 ~04:50 UTC)

**India** (`GET https://api.india.delta.exchange/v2/products?contract_types=call_options,put_options&states=live&page_size=1000`). The call returned `meta.total_count: 1088`. The page returned 1000 items, so you **must paginate with `after`**. `/v2/tickers?contract_types=call_options,put_options` returned all 1088 tickers in one response.

| Underlying | Calls/Puts (first 1000 products) | Tickers | Expiry codes (DDMMYY) | `contract_value` | `spot_index` | Settlement time (UTC) |
|---|---|---|---|---|---|---|
| BTC | 313 / 297 | 666 | 231226, 241226, 251226, 010127, 080127, 290127, 260227 | 0.001 BTC | `.DEXBTUSD` | 12:00 |
| ETH | 147 / 142 | 321 | same 7 expiries | 0.01 ETH | `.DEETHUSD` | 12:00 |
| XAUT | 51 / 50 | 101 | 231226, 241226, 251226 | 0.001 XAUT | `.DEXAUTUSD` | **16:00** |

Sample symbols: `C-BTC-50200-231226`, `P-BTC-93000-290127`, `C-BTC-47400-241226`, `C-ETH-1660-241226`, `C-ETH-900-290127`, `C-XAUT-3580-251226`, `C-XAUT-3760-251226`. The format is `{C|P}-{UNDERLYING}-{STRIKE}-{DDMMYY}`.

India gold and metals perpetuals (`/v2/products?contract_types=perpetual_futures,futures,spot&states=live`, 254 products: 250 perpetuals and 4 spot):
- `XAUTUSD` (contract_value 0.001 XAUT)
- `PAXGUSD` (0.001 PAXG)
- `SILVERUSD` (0.1 SILVER)

All three are `perpetual_futures` settled in USD with maker and taker rates of 0.0001. I saw no dated `futures` on India.

**Global** (`https://api.delta.exchange/...`): 352 option products (BTC 145 calls and 145 puts, expiries 231226 to 010127; ETH 31 calls and 31 puts, expiries 231226 and 241226). They settle in `USDT` against the `.DEXBTUSDT` and `.DEETHUSDT` indices. The global perpetual and spot list has only 12 products, including `BTCUSDT`, `ETHUSDT`, `PAXGUSDT`, `SOLUSDT`, `XRPUSDT` and `DOGEUSDT`. Global has **no gold options**, and Global BTC options showed `oi: 0` and null 24h OHLC on the near-ATM strike tested, which suggests thin activity.

Liquidity snapshot (India, near-ATM): `C-BTC-47400-241226` showed bid 667 and ask 671, with `mark_iv` 0.604. `C-XAUT-3580-251226` showed bid 23.8 and ask 24.5, with `mark_iv` 0.226.

### Q4 — Instrument discovery

Docs: https://docs.delta.exchange/

- `GET /v2/products` takes `contract_types`, `states` (comma-separated: `upcoming,live,expired,settled`), `expiry` (YYYY-MM-DD), `after`, `before` and `page_size`. Pagination is cursor-based through `meta.after` and `meta.before`.
- `GET /v2/products/{symbol}`
- `GET /v2/tickers` takes `contract_types`, `underlying_asset_symbols` and `expiry_date` (DD-MM-YYYY). The documented option-chain form is `/v2/tickers?contract_types=call_options,put_options&underlying_asset_symbols=BTC&expiry_date=...`.
- `GET /v2/tickers/{symbol}` accepts at most 10 comma-separated symbols, per changelog 13.01.26.
- `/v2/assets` and `/v2/indices` are also listed.
- The ProductCategories enum is `call_options`, `put_options`, `move_options`, `spot`, `futures` and `perpetual_futures`.

Product keys observed live:

`annualized_funding, auction_finish_time, auction_start_time, barrier_price, basis_factor_max_limit, contract_type, contract_unit_currency, contract_value, default_leverage, description, disruption_reason, funding_method, id, impact_notional, impact_size, initial_margin, initial_margin_scaling_factor, insurance_fund_margin_contribution, is_quanto, launch_time, liquidation_penalty_factor, maintenance_margin, maintenance_margin_scaling_factor, maker_commission_rate, max_leverage_notional, notional_type, position_notional_limit, position_size_limit, price_band, product_specs, quoting_asset, settlement_price, settlement_time, settling_asset, short_description, spot_index, state, strike_price, symbol, taker_commission_rate, tick_size, trading_status, ui_config, underlying_asset`

On options, `product_specs` included `premium_commission_rate` (India 0.035, Global 0.075), `synth_fut_symbol` (e.g. `SYN-BTC-231226-1200`), `vol_calculation_method: "orderbook"`, `min_volatility` and `max_volatility`.

### Q5 / Q14 — Order book (REST and WebSocket)

**REST:** `GET /v2/l2orderbook/{symbol}?depth=N` needs no auth. The result has `buy[]` and `sell[]`, each level being `{price, size, depth}` where `depth` is cumulative. It also returns `last_updated_at` in microseconds and `symbol`. Live check: `https://api.india.delta.exchange/v2/l2orderbook/C-BTC-47400-241226?depth=5` returned 5 levels per side. The response was not CDN-cached (`Cache-Control: max-age=0, private`).

**WebSocket** (public endpoint, documented under "Websocket Feed" on https://docs.delta.exchange/):

| Channel | Content | Publish interval | Notes |
|---|---|---|---|
| `ob_l1` | best bid and ask: `ap, as, bp, bs, lts, ts` | 100 ms (max 5 s if unchanged) | Accepts an option-chain symbol such as `BTC-310326` |
| `ob_l2` | top **15** levels: `a`, `b`, `lts`, `ts` | 500 ms (max 10 s) | ≤100 symbols per connection; option-chain symbols not accepted |
| `ob_updates` | full-depth `snapshot`, then incremental `update` | 100 ms | ≤100 symbols per connection; not "all" or categories |

Rules for `ob_updates`, as documented:
- `"seq"` must be the previous value +1. On a mismatch, resubscribe and start again.
- Size `"0"` means delete the level; a different size replaces it; an unknown price is inserted.
- Asks are sorted ascending and bids descending.
- `action:"error"` means resubscribe after a few seconds.
- **Checksum `cs`:** build `price0:size0,…,price9:size9` for asks, then `|`, then the same for bids, using the top 10 levels per side. Take the CRC32 as an unsigned 32-bit integer.

**Live check:** I subscribed to `ob_updates` for `C-BTC-47400-241226` on `wss://public-socket.india.delta.exchange`. I received a snapshot with `seq` 53238 and `cs` 1870274361, then updates 53239 onward (17 updates in about 12 s). A local CRC32 over the snapshot's top 10 levels gave **1870274361, a match**.

Legacy channels: `l1_orderbook`, `l2_orderbook`, `l2_updates`, `v2/ticker`, `all_trades` and `v2/spot_price` on `wss://socket.india.delta.exchange`. Changelog 14.10.26 gives the "Final deprecation notice … fully deprecated on 31th Oct 2026". On Global's `wss://public-socket.delta.exchange`, `v2/ticker` and `l2_updates` were rejected ("subscription forbidden on this invalid channel"), while `ticker` worked.

### Q6 / Q7 / Q8 / Q9 — Ticker, mark, index, IV, Greeks

**REST `/v2/tickers` fields** (live):

`close, contract_type, contract_value, description, greeks, high, leverage, low, ltp_change_24h, mark_change_24h, mark_high_24h, mark_low_24h, mark_price, mark_vol, oi, oi_change_usd_6h, oi_contracts, oi_reduce_only_mode, oi_value, oi_value_symbol, oi_value_usd, open, price_band, product_id, product_trading_status, quotes, size, sort_priority, spot_price, strike_price, symbol, tags, tick_size, time, timestamp, top_tag, turnover, turnover_symbol, turnover_usd, underlying_asset_symbol, volume`

The nested objects are:
- `quotes = {best_bid, best_ask, bid_size, ask_size, bid_iv, ask_iv, mark_iv, impact_mid_price}`
- `greeks = {delta, gamma, theta, vega, rho, spot}`

Live example, `C-BTC-47400-241226` on India:
- `spot_price` 47374.3, `mark_price` 668.70
- `bid_iv` 0.6029, `ask_iv` 0.6065, `mark_iv` 0.6044
- `delta` 0.5012, `gamma` 0.000234, `theta` -262.36, `vega` 11.27, `rho` 0.82

IV is a decimal fraction, so 0.60 means 60%. The docs example shows `"mark_vol": "500"`, which conflicts with the live values.

**WS `ticker`** is published every **5 s**. It accepts single symbols or a chain symbol `ASSET-DDMMYY`, and uses compact keys:
- `g` = [delta, gamma, rho, theta, vega]
- `q` = [best_ask, ask_size, best_bid, bid_size, impact_mid]
- `qiv` = [ask_iv, bid_iv, mark_iv]
- `m` = mark, `sp` = spot, `i` = product_id
- `oi`, `pb`, `ohlc`, `to`, `ts` (µs)

I confirmed it live for `C-XAUT-3580-251226` on India and `C-BTC-47400-241226` on Global.

Other price channels:
- **`mark_price`:** symbol `MARK:<symbol>`, a chain such as `BTC-310524`, a category, or `all`. Publishes every 2 s. My live test subscription to `MARK:C-ETH-1530-241226` emitted nothing in 12 s; that strike may not exist for that expiry. I did not re-test.
- **`spot_price`:** `.DE<asset>USD` indices. Live, `.DEXAUTUSD` gave `p` 3574.808.
- **`spot_30mtwap_price`:** "This is the price used for settlement of options."

The **Greeks are exchange-provided.** The docs give only prose definitions; they do not state the model, units, rate or dividend inputs. For cross-exchange arbitrage, recompute Greeks locally from mark or quote IV so the comparison is consistent across venues.

### Q10 — Contract specification fields

Verified on live products:

| Field | Value |
|---|---|
| `contract_type` | `call_options` / `put_options` |
| `strike_price` | string, e.g. `"50200"` |
| `settlement_time` | e.g. `"2026-12-23T12:00:00Z"`; XAUT settles at `16:00:00Z` |
| `contract_value` | BTC `"0.001"`, ETH `"0.01"`, XAUT `"0.001"` |
| `contract_unit_currency` | `BTC` / `ETH` / `XAUT` |
| `settling_asset.symbol` / `quoting_asset.symbol` | India `USD`, with network `INR_BANKING`; Global `USDT` |
| `notional_type` | `vanilla` ("Contract is quoted, settled, and margined in the quote currency") |
| `is_quanto` | `false` |
| `tick_size` | BTC 0.1; ETH and XAUT 0.01 |
| `underlying_asset.symbol` | `BTC` / `ETH` / `XAUT` |

Exercise style is **not stated in the API docs**. Treat "European, cash-settled at the 30-min TWAP index" as an assumption. It rests only on the `spot_30mtwap_price` docs text and the presence of `settlement_time`.

### Q11 — Rate limits

Docs: https://docs.delta.exchange/ ("Rate Limits"; "Websocket Feed").

**REST:**
- "Default Quota is 20000 for a fixed 5 minute window."
- "We throttle unauthenticated api requests by IP address and authenticated requests by user ID."
- Weights: 3 for Get Products, Get Orderbook, Get Tickers and OHLC Candles (also for open orders, positions and balances); 5 for order placement, edit or delete; 10 for history, fills and transaction logs; 25 for batch orders; 1 for anything else.
- An overrun returns 429 with header `X-RATE-LIMIT-RESET` in ms.
- The matching-engine limit is 500 ops/s per product, which applies to trading only.

At weight 3, that is about 6,666 market-data calls per 5 minutes, or about 22 per second, per IP.

**WebSocket:**
- "limit of 150 connections every 5 minutes per IP address". Exceeding it returns 429; wait 5–10 minutes.
- A connection is closed after 60 s without activity. Heartbeat: send `enable_heartbeat`; the server sends a heartbeat every 30 s. Ping/pong is also supported.
- `ob_l2` and `ob_updates` allow at most 100 symbols per connection.
- The docs give no per-message or subscription-rate limit.

**CDN caching (live):** `/v2/tickers` returned `Cache-Control: public,max-age=10` with `X-Cache: Hit from cloudfront` and `Age: 5`. `/v2/products` returned `max-age=60`. REST ticker data can therefore be up to about 10 s stale.

### Q12 — Unauthenticated access

All REST calls above and both WS public endpoints worked **without API keys**. Docs: "Api endpoints that place orders or fetch account related information needs to authenticated". Private WS channels return "subscription forbidden … Unauthorized user" without `key-auth`.

### Q13 — Fees

**India** (https://www.delta.exchange/fees, read from the raw HTML):
- "18% GST is applicable on trading fees."
- "Option Fee is capped at **3.5%** ~~10%~~ of Option Premium." The 10% figure is in a `noteStrikethrough` span. The FAQ says: "Yes, the option fee is capped at 3.5% of the option premium."
- "Fees apply on Notional / Order Value (Example: An option trade on ₹10,000 notional value = ₹1 trading fee)." That works out to 0.01%.
- "Settlement fee applies to all open contracts at the time of settlement (Taker Fees will be charged)."
- Page formula: `Effective Trading Fees = Min (Trading Fee, {{percentage}}% premium cap)`, where the premium cap = `% x No of contracts x Lot size x Premium`.
- Perpetual example: "1000 x 0.001 x $100000 … $100000 x 0.02% = $20 … $20 x 1.18 = $23.6".
- The fee table itself is client-rendered. Its rows were not in the static HTML.

The live API agrees:
- India options: `maker_commission_rate "0.0001"`, `taker_commission_rate "0.0001"`, `product_specs.premium_commission_rate 0.035`
- `BTCUSD` and `ETHUSD` perpetuals: 0.0002 / 0.0005
- `XAUTUSD` and `PAXGUSD` perpetuals: 0.0001 / 0.0001

The page also mentions a "Scalper Offer" with up to 50% off futures and RWA fees, which is promotional.

**Global** (https://global.delta.exchange/fees):

| Category | Taker | Maker | Settlement |
|---|---|---|---|
| Options | 0.015% | 0.015% | 0.015% |
| BTC & ETH Futures, non-API | 0.01% | 0.01% | 0.01% |
| BTC & ETH Futures, API | 0.03% | 0.03% | 0.03% |
| Spot | 0.05% | 0.05% | NA |

Global caps option fees at **7.5% of premium**. Live global options agree: `0.00015` and `premium_commission_rate 0.075`.

**TDS:** not mentioned on any official page I accessed. India settles in INR and does not hold crypto (help article 80001178028), but how TDS applies is **not documented**.

### Q15 — Geography, entity and accounts

- **India entity.** Excelium Technologies Private Limited, Mumbai. "FIU (Govt. of India) registered entity with REID: VA00041101" (https://www.delta.exchange/fees footer). Under the India Terms of Use, "Restricted Jurisdiction" means anywhere outside India, and VPN circumvention is prohibited (https://www.delta.exchange/terms-of-use).
- **Global entity.** Bit Protocol S.A. (Panama). Its Terms §2.2 say it does not serve "residents of/ established or located in **India**, …" (https://global.delta.exchange/terms-of-use). The global site's strings include "Indian users need to sign up on Delta India".
- **INR only.** "you cannot deposit USDT or any other cryptocurrency … only INR deposits … IMPS, NEFT, RTGS, UPI … All deposits and withdrawals are processed in Indian Rupees (INR) only." (https://www.delta.exchange/support/solutions/articles/80001178028). Contracts are USD-denominated; the live `settling_asset` is `USD` on network `INR_BANKING`.
- **KYC.** DigiLocker, then Aadhaar and PAN, then a selfie (https://www.delta.exchange/support/solutions/articles/80001150767). Indian residents provide legal name, date of birth, phone, PAN and Aadhaar (https://www.delta.exchange/support/solutions/articles/80001140132; this article looks legacy because it also covers non-Indian tiers).
- **For analytics only:** public data needed no account or KYC. Market data from Global's public endpoints was reachable in testing, but Global's ToU excludes Indian residents from its *services*.

---

## Assumptions & caveats

1. Live listings are a snapshot from 2026-12-23. Expiries and strikes roll daily (new products had `launch_time` 2026-12-22). XAUT options showed only 3 short-dated expiries.
2. The meaning and units of IV and Greeks were inferred from live values: IV as a decimal, theta probably USD per day per 1 unit of underlying. They are **not documented**, and the docs example `mark_vol: "500"` conflicts with live values.
3. European exercise and cash settlement at the 30-minute TWAP are **assumptions**. The docs say only that `spot_30mtwap_price` "is the price used for settlement of options".
4. The India fee-table rows are JS-rendered. Rates were confirmed through the page's example text and the live `*_commission_rate` fields, not from the table itself.
5. The Global API docs site (`docs-global.delta.exchange`) did not resolve. Global's REST and WS behaviour (endpoint paths, public WS host, channel names) was **verified live only**, not in Global docs. Global rate limits are unverified.
6. WebFetch summaries were used only for discovery. Every number in this file comes from raw `curl` or WebSocket output, or from the raw docs HTML.
7. Whether redistributing or commercially using Delta market data is permitted was not reviewed. Check the API/data terms before building a product on it.
8. The `mark_price` WS channel was documented but not confirmed live (see Q7).

## Open questions

- Greeks units and conventions: theta per day or per year? vega per 1% IV? delta per contract or per 1 unit of underlying? Rate used? Not documented.
- Is the 3.5% India premium cap permanent or promotional? The 10% figure is struck through with no effective date.
- TDS or other Indian tax treatment of F&O P&L and fees on Delta India: not documented on official pages.
- Global API docs and rate limits: the docs host was unreachable, so confirm Global's quota and WS connection limits.
- How long is the WS `ticker` (5 s cadence) behind `ob_l1` and `ob_updates` (100 ms)? Should IV be recomputed from the order book for arbitrage signals?
- Are XAUT options listed continuously, or only as weekly short-dated series? Only expiries up to 251226 were live.
- Are there any terms limiting use or redistribution of public market data for a third-party analytics platform?
