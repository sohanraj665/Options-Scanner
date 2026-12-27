# CoinSwitch (CoinSwitch PRO): exchange feasibility for options analytics

| Item | Value |
|---|---|
| Exchange | CoinSwitch / CoinSwitch PRO (operator per ToU: Bitcipher Labs LLP; India) |
| Official site | https://coinswitch.co , https://coinswitch.co/pro |
| Options product page | https://coinswitch.co/pro/crypto-options-trading |
| API docs (official) | https://api-trading.coinswitch.co/ (Docusaurus site) |
| Key doc pages | API surfaces https://api-trading.coinswitch.co/get-started/api-surfaces · Options access https://api-trading.coinswitch.co/options/access · HFT categories https://api-trading.coinswitch.co/hft/concepts/categories · HFT REST reference https://api-trading.coinswitch.co/hft/reference/ · Futures WS https://api-trading.coinswitch.co/futures/websockets/connection · Rate limits https://api-trading.coinswitch.co/resources/errors-and-rate-limits · Changelog https://api-trading.coinswitch.co/resources/changelog |
| Access date | 2026-12-23 |
| Doc version | None shown. The changelog uses dates only, with no version numbers. Latest entry: **28 Aug 2025** (WebSocket sample update). Options entry: **24 Jul 2025**. |
| Live probing | Unauthenticated GETs only, with no API keys, on 2026-12-23 (results in Q12) |

---

## Executive summary

- **CoinSwitch does list crypto options** (BTC and ETH at minimum, plus SOL and possibly others) in its PRO app. They launched on 3 Jun 2025. This is **Verified** from official product pages and blogs. Contract details (multiplier, exercise style, settlement currency) are **not documented** consistently, and official pages contradict each other on INR vs USDT.
- **Options API = private beta, allowlisted per API key.** You request access by email (api@coinswitch.co). Options ride on the HFT API (`https://dma.coinswitch.co/v5/...`) with `category=option`. **No options-specific endpoints, fields, symbols, IV, Greeks or contract specs are documented.** Every HFT reference page documents `category=linear` (perps) only.
- **All REST market data requires Ed25519-signed requests** (HFT, Futures v2 and Spot v2). Live probes without keys returned HTTP 401 on every market-data endpoint. The only open endpoint is `GET /trade/api/v2/time`.
- **Public (no-auth) WebSocket exists only for futures/perps** (`wss://ws.coinswitch.co/`, Socket.IO v4, namespace `/exchange_2`). The docs never say options are streamed there.
- **Gold:** only **PAXG/USDT perpetual futures** (up to 50x, USDT-settled). There are no gold options.
- **ToU risk:** the Terms of Use forbid automated requests or scraping without permission and forbid displaying or commercially exploiting prices without written permission. Accounts are limited to Indian citizens resident in India.
- **Verdict:** CoinSwitch is not currently usable as a documented, keyless data source for BTC/ETH options arbitrage. It could be viable only after (a) KYC'd account + API key, (b) options-API beta allowlisting, (c) CoinSwitch confirming option field schemas, and (d) written permission for data use.

---

## Q1–Q15 summary table

| # | Question | Answer | Status | Source URL |
|---|---|---|---|---|
| 1 | BTC options listed? | Yes, in the PRO app (launched 3 Jun 2025). Via the API only under the allowlisted private beta. | Verified (listing) / Partially verified (API) | https://coinswitch.co/building-blocks/coinswitch-launches-crypto-options-with-lowest-fees ; https://api-trading.coinswitch.co/options/access |
| 2 | ETH options listed? | Yes, same as BTC. | Verified (listing) / Partially verified (API) | same as Q1 ; https://coinswitch.co/switch/crypto/inr-crypto-options-trading/ |
| 3 | Gold-linked options/derivatives? | No gold options found. PAXG/USDT perpetual futures exist (USDT-settled, up to 50x). | Verified (PAXG perp) / Not documented (gold options) | https://coinswitch.co/crypto-futures-market/pax-gold |
| 4 | Public instrument discovery API? | `GET /v5/market/instruments-info` (HFT) and `GET /trade/api/v2/futures/instrument_info` both exist but are **authenticated**. Documented for `linear`/perps only, with no documented option instrument schema. | Verified (auth required; no option schema) | https://api-trading.coinswitch.co/hft/reference/instruments-info ; https://api-trading.coinswitch.co/futures/reference/get-instrument-info |
| 5 | Live order book data? | REST `GET /v5/market/orderbook` (HFT, signed), `GET /trade/api/v2/futures/order_book` (signed). WS `FETCH_ORDER_BOOK_CS_PRO` (public). All documented for perps only. Options order books are not documented. | Verified for perps / Not documented for options | https://api-trading.coinswitch.co/hft/reference/orderbook ; https://api-trading.coinswitch.co/futures/websockets/order-book |
| 6 | WebSocket market data? | Yes: Socket.IO v4 at `wss://ws.coinswitch.co/`, path `/pro/realtime-rates-socket/futures/exchange_2`, namespace `/exchange_2`. Events: ticker, order book, trades, candles. Options are not mentioned. | Verified (perps) / Not documented (options) | https://api-trading.coinswitch.co/hft/sockets/overview |
| 7 | Mark price and index price? | `markPrice` and `indexPrice` appear in HFT tickers (`category=linear`). The WS ticker carries "mark, index" for perps. None documented for options. | Verified (perps) / Not documented (options) | https://api-trading.coinswitch.co/hft/reference/tickers |
| 8 | IV and Greeks exposed? | Not documented anywhere in the API docs. | Not documented | https://api-trading.coinswitch.co/hft/reference/tickers ; https://api-trading.coinswitch.co/options/access |
| 9 | Greeks direct or calculated? | No API Greeks are documented, so plan to calculate them yourself. | Not documented (assume calculate) | same as Q8 |
| 10 | Multiplier, settlement ccy, expiry, strike, option type fields? | None documented for options. Perp instrument fields include `settleCoin`, `contractType`, `lotSizeFilter`. Product pages conflict on settlement (INR vs USDT funded). | Not documented | https://api-trading.coinswitch.co/hft/reference/instruments-info ; https://coinswitch.co/switch/crypto/crypto-options-trading-india/ |
| 11 | REST & WS rate limits? | Futures v2 market data: 100 req/60s per key for order book, ticker, instrument info and trades; KLines 30/60s. Spot market data: unpublished, fair use only. HFT and options: no numbers published. WS: no limits published. | Partially verified | https://api-trading.coinswitch.co/resources/errors-and-rate-limits |
| 12 | Public market data without auth? | REST: **No**. All market-data endpoints probed returned 401 without a signature. Only `/trade/api/v2/time` is open. WS: **Yes**, futures public streams need "no API key or signature". | Verified (docs + live probe) | https://api-trading.coinswitch.co/get-started/authentication ; https://api-trading.coinswitch.co/futures/websockets/connection |
| 13 | Fee schedule (maker/taker, GST, TDS)? | Options are marketed at "0.015% – 0.020%" (basis and cap unspecified). Perps per the instrument_info sample: maker 0.00024, taker 0.00065. The API exposes per-pair `maker_fee_rate`/`taker_fee_rate` (futures) and `GET /trade/api/v2/tradingFee` (spot). GST is not documented officially. "TDS is charged on trading" (options page). A 1% TDS figure appears only in a blog. | Partially verified | https://coinswitch.co/pro/crypto-options-trading ; https://api-trading.coinswitch.co/futures/reference/get-instrument-info ; https://api-trading.coinswitch.co/resources/changelog |
| 14 | Depth & snapshot/delta rules? | WS order book: top 25 levels per side, **full snapshot on each push** (no deltas), "several times a second". On reconnect, discard the book and resubscribe. HFT REST book has `u` (update id) and `seq`. `limit` max is not stated. Perps only. | Verified (perps) / Not documented (options) | https://api-trading.coinswitch.co/futures/websockets/order-book ; https://api-trading.coinswitch.co/hft/sockets/overview ; https://api-trading.coinswitch.co/hft/reference/orderbook |
| 15 | Restrictions for an India-based developer? | Must be 18+, an Indian citizen and resident in India. Full KYC (PAN, OVD/Aadhaar, penny-drop, liveness, geolocation). FIU-IND registered. One key pair at a time. Options API needs per-key allowlisting by email. IP whitelisting is not documented. ToU bans automated requests and price redistribution without permission. | Verified (ToU/AML) / Not documented (IP whitelist) | https://coinswitch.co/bc/terms-of-use ; https://coinswitch.co/bc/aml-policy ; https://api-trading.coinswitch.co/get-started/generate-api-keys |

---

## Detailed findings

### Q1 / Q2: BTC and ETH options
- **Product listing (Verified):** the launch post (3 Jun 2025) says "You can trade BTC, ETH & SOL Options", with "11 expiry options" (daily/weekly/monthly/quarterly) and a minimum of "1 USDT (approx. ₹90)". Source: https://coinswitch.co/building-blocks/coinswitch-launches-crypto-options-with-lowest-fees
- The guide (published 2025-07-24, modified 2026-06-17) says there are "more than 1,100 contracts of BTC, ETH, and SOL" and that the Options Wallet is funded in INR or USDT. Source: https://coinswitch.co/switch/crypto/inr-crypto-options-trading/
- **API (Partially verified):** "Options trading via API" is a **private beta**, allowlisted per API key. To request it, email api@coinswitch.co from your registered email with the subject "Request for Options Trading API Access" and your public API key. Orders go via HFT endpoints with `category: option`. Sources: https://api-trading.coinswitch.co/options/access ; https://api-trading.coinswitch.co/get-started/api-surfaces (Options base URL: not listed, "private beta — email").
- HFT categories: `linear` = USDT-margined perps (default); `option` = "Contact your account manager to enable." Source: https://api-trading.coinswitch.co/hft/concepts/categories
- Changelog, 24 Jul 2025: options API "live for a select group of users". Source: https://api-trading.coinswitch.co/resources/changelog
- **Not documented:** option symbol format and option-specific market-data responses.

### Q3: Gold
- PAXG perpetual: "PAX Gold futures are perpetual contracts that track the price of PAX Gold (PAXG) without an expiry date". They are "settled in USDT", trade as PAXG/USDT, and offer up to 50x leverage with isolated margin. Source: https://coinswitch.co/crypto-futures-market/pax-gold
- No gold options were found on any official page. XAUT appears only as a spot asset in a blog (https://coinswitch.co/switch/crypto/gold-backed-crypto-tokens/). This is unverified as a derivative.

### Q4: Instrument discovery
- HFT: `GET https://dma.coinswitch.co/v5/market/instruments-info`. Params: `category` (required), `symbol`, `limit`. Auth: "Authenticated". Fields: `symbol, contractType, status, baseCoin, quoteCoin, settleCoin, leverageFilter{minLeverage,maxLeverage,leverageStep}, priceFilter{minPrice,maxPrice,tickSize}, lotSizeFilter{minOrderQty,maxOrderQty,qtyStep,minNotionalValue}, fundingInterval`. The only documented `contractType` is `LinearPerpetual`. Source: https://api-trading.coinswitch.co/hft/reference/instruments-info
- Futures v2: `GET /trade/api/v2/futures/instrument_info` (param `exchange=EXCHANGE_2`). `type` = `PERPETUAL_FUTURES` and the response includes `maker_fee_rate`/`taker_fee_rate`. Rate limit is 100/60s. Source: https://api-trading.coinswitch.co/futures/reference/get-instrument-info
- Live probe (no key) of `.../v5/market/instruments-info?category=option` returned HTTP 401 "Unauthorized: Signature validation failed". This confirms auth is required, but the probe cannot show whether the option category returns data.

### Q5 / Q14: Order book
- HFT REST: `GET /v5/market/orderbook`. Params: `category`, `symbol`, `limit` (default and max not stated). Response: `s, b, a, ts, u, seq`. The response is a point-in-time snapshot; `u` is an increasing update id and `seq` is for gap detection. Auth required. Source: https://api-trading.coinswitch.co/hft/reference/orderbook
- Futures v2 REST: `GET /trade/api/v2/futures/order_book`. Params: `exchange=EXCHANGE_2`, `symbol`, `l2Orderbook="true"` for the deeper view. There is no depth parameter. Response `data{symbol,timestamp,bids,asks}`. Source: https://api-trading.coinswitch.co/futures/reference/get-order-book
- WS: event `FETCH_ORDER_BOOK_CS_PRO`, subscribe with `{"event":"subscribe","pair":"BTCUSDT"}`. It sends the **top 25 levels/side** as a **full snapshot each push**: "Replace your local order book with each new message". Fields: `s, timestamp, bids, asks`. Source: https://api-trading.coinswitch.co/futures/websockets/order-book
- Reconnect: subscriptions are not persisted, so resubscribe, discard the local book and wait for the next snapshot. Source: https://api-trading.coinswitch.co/hft/sockets/overview

### Q6: WebSocket
- Connect to `wss://ws.coinswitch.co/` with Socket.IO v4. Handshake path `/pro/realtime-rates-socket/futures/exchange_2`, namespace `/exchange_2`. Events: `FETCH_TICKER_INFO_CS_PRO` (24h stats, best bid/ask, mark, index, funding, OI), `FETCH_ORDER_BOOK_CS_PRO`, `FETCH_TRADES_CS_PRO` ("recent sampled trades"), `FETCH_CANDLESTICK_CS_PRO` (`BTCUSDT_5`). Source: https://api-trading.coinswitch.co/hft/sockets/overview
- Spot WS path: `/pro/realtime-rates-socket/spot/{parameter}`. Source: https://api-trading.coinswitch.co/resources/changelog (9 Feb 2024)
- Private user streams exist for spot only (order updates, balance updates). Futures user sockets are "not available". Source: https://api-trading.coinswitch.co/futures/websockets/connection

### Q7–Q10: Mark/index, IV, Greeks, contract fields
- HFT tickers `GET /v5/market/tickers` (Authenticated) returns `lastPrice, indexPrice, markPrice, prevPrice24h, price24hPcnt, highPrice24h, lowPrice24h, volume24h, turnover24h, fundingRate, nextFundingTime, bid1Price, bid1Size, ask1Price, ask1Size`. Only `category=linear` is documented. Source: https://api-trading.coinswitch.co/hft/reference/tickers
- **None of these appear in the docs:** `markIv`, `bid1Iv`, `ask1Iv`, `delta`, `gamma`, `vega`, `theta`, `underlyingPrice`, strike, expiry/`deliveryTime`, `optionsType`, contract multiplier.
- The HFT field names (`retCode/retMsg/result`, `category`, `bid1Price`, `instruments-info`) are Bybit-v5-style. That does **not** prove that Bybit-style option fields exist (see Assumptions).
- Product-page conflicts on settlement: one CoinSwitch blog says "premium, margin, and P&L are all in Indian Rupees" (https://coinswitch.co/switch/crypto/crypto-options-trading-india/, 13 May 2026). The launch post and product page quote minimums in USDT, and the funding guide says INR or USDT. Exercise style (European/American) and contract size are not stated anywhere official.

### Q11: Rate limits
- Source: https://api-trading.coinswitch.co/resources/errors-and-rate-limits
- **Futures v2** (per key, per 60s): Get Instrument Info 100, Get Order Book 100, Get Ticker 100, Get All Pairs Ticker 100, KLines 30, Get Trades 100. Order and account endpoints are 10–20.
- **Spot** (per key, per 10s): Create Order 100, List Orders 10,000, Portfolio 5,000, TDS 25. Depth, tickers and candles are unpublished and fall under a global fair-use limit; on `429`, back off and contact support.
- **HFT:** no numbers published ("Treat HFT rate limits conservatively"). HFT errors return HTTP 200 with `retCode != 0` (e.g., 10001).
- **WebSocket:** no connection or subscription limits published.

### Q12: Auth for market data (critical)
- Signing uses Ed25519. Headers: `X-AUTH-APIKEY`, `X-AUTH-SIGNATURE`, `X-AUTH-EPOCH` (mandatory on HFT; drift must be within ±5,000 ms, and more than 60,000 ms is rejected). `GET /trade/api/v2/time` is "the one signed-API endpoint that does not require authentication". Source: https://api-trading.coinswitch.co/get-started/authentication
- The spot reference says market data has "no auth required for some, but signed for all in this doc". Source: https://api-trading.coinswitch.co/spot/reference/
- **Live probe 2026-12-23, no keys:**
  - `GET https://coinswitch.co/trade/api/v2/time`: 200 `{"serverTime":...}`
  - `GET .../v2/futures/order_book?exchange=EXCHANGE_2&symbol=BTCUSDT`: 401 "Invalid access"
  - `GET .../v2/futures/instrument_info?exchange=EXCHANGE_2`: 401
  - `GET .../v2/depth?exchange=coinswitchx&symbol=BTC/INR`: 401
  - `GET .../v2/24hr/ticker?...`: 401
  - `GET https://dma.coinswitch.co/v5/market/time`, `.../instruments-info?category=option`, `.../tickers?category=option`: all 401 "Signature validation failed". The HFT server-time endpoint also requires a signature.
- Futures public WS needs "no API key or signature". Source: https://api-trading.coinswitch.co/hft/sockets/overview. The WS was not probed live.

### Q13: Fees
- Options (official product page): "0.015% - 0.020% (Lowest)". The basis (premium vs notional), maker/taker split and cap are **not stated**. "TDS is charged on trading"; profits and losses are "treated as business income". Source: https://coinswitch.co/pro/crypto-options-trading
- Perps: `maker_fee_rate` "0.00024" and `taker_fee_rate` "0.00065" in the doc sample (illustrative). Read them live per pair from `instrument_info`. Source: https://api-trading.coinswitch.co/futures/reference/get-instrument-info
- Spot: `GET /trade/api/v2/tradingFee` (added 23 Jul 2024). A `discount` field was added on 25 Jul 2024. `GET` TDS endpoint (`/spot/reference/tds`). Source: https://api-trading.coinswitch.co/resources/changelog
- API marketing: "no* trading fees for 30 days" (promotional). Source: https://coinswitch.co/pro/api-trading
- **GST 18%:** not found in official docs (Unverified). **1% TDS (Sec. 194S):** stated only in a CoinSwitch blog for INR-settled options (https://coinswitch.co/switch/crypto/crypto-options-trading-india/). The blog cites no source, so treat it as Partially verified.

### Q15: Eligibility and restrictions
- Terms of Use (Effective 10 Sep 2025), cl. 2.1: users must be 18+, "an Indian citizen" and "a person resident in India" (FEMA/IT Act). Cl. 2.3 lists excluded jurisdictions. Cl. 4.2(h) forbids "automated requests of any kind to Us without express permission". Cl. 4.2.18 forbids commercially exploiting "the price of the Cryptos shown on the Services" without written permission. Source: https://coinswitch.co/bc/terms-of-use
- AML policy (updated 26 Feb 2026) states "registered with the Financial Intelligence Unit – India (FIU-IND) as a Reporting Entity". KYC covers PAN, OVD (Aadhaar/passport/DL/voter ID), penny-drop, geolocation/IP, liveness, and video KYC where required. Source: https://coinswitch.co/bc/aml-policy
- API keys are generated under PRO Profile > API Trading. There is one active Ed25519 key pair at a time, and a new pair invalidates the old one. IP whitelisting, key scopes (e.g., read-only) and expiry are **not documented**. Source: https://api-trading.coinswitch.co/get-started/generate-api-keys
- API docs licence: use only for integrating your own systems. Source: https://api-trading.coinswitch.co/resources/terms

---

## Assumptions & caveats
- **ASSUMPTION:** HFT field names mirror Bybit v5, so a `category=option` call *might* return Bybit-style option fields (`markIv`, `delta`, `deliveryTime`, `optionsType`). This is **unverified and must not be relied on**. Confirm it with CoinSwitch or a live allowlisted call.
- **ASSUMPTION:** an analytics-only (read-only) key still needs a fully KYC'd PRO account. No read-only scope is documented.
- **UNVERIFIED:** whether the public futures WS also serves option symbols. Nothing in the docs says so.
- Product pages disagree on the underlying set (BTC/ETH/SOL vs BTC/ETH only vs BTC, ETH, SOL, DOGE, XRP, MNT per a search snippet of the product page) and on settlement currency (INR vs USDT). Treat all contract specs as unverified.
- Fee figures come from marketing pages and doc samples, not a formal fee schedule. No official options fee schedule page was found.
- ToU clauses on automated access and price redistribution may restrict building a third-party analytics product even with API keys. Legal review is needed.
- The 401 responses carried auth-failure messages ("Invalid access", "Signature validation failed"), not geo-block messages.

## Open questions (for api@coinswitch.co)
1. What option symbol format and expiry/strike encoding does `category=option` use on `/v5/market/instruments-info`? Which fields does it return (strike, expiry, option type, multiplier, settleCoin)?
2. Does `/v5/market/tickers?category=option` return mark price, mark IV, bid/ask IV, Greeks and underlying/index price?
3. Are option order books and tickers available on the public WS (`/exchange_2` or another namespace)? If so, what are the depth and update semantics?
4. Can options market-data endpoints be allowlisted for a read-only / analytics use case without trading?
5. What are the HFT/options REST rate limits and the WS connection/subscription limits?
6. What is the official options fee schedule: basis (premium vs notional), maker/taker split, cap, 18% GST on fees, and how 1% TDS applies to option premiums and settlement?
7. What are the exercise style, settlement currency (INR vs USDT) and exact expiry time (IST/UTC) of options?
8. Is written permission available under ToU cl. 4.2 for automated access and for displaying derived analytics?
9. Are IP whitelisting or key permission scopes available?
