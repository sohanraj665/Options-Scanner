# Where does CoinSwitch get its options liquidity? (BTC, ETH, XAUT)

**Question:** Where does CoinSwitch (coinswitch.co / CoinSwitch PRO, operated by Bitcipher Labs LLP) get the liquidity for its BTC, ETH and XAUT options (if XAUT options are listed)?
**Access date:** 25–26 Dec 2026. All URLs below were read on these dates.
**Labels:** **VERIFIED** means I read it directly in a first-party CoinSwitch source: legal text, API docs, or CoinSwitch's own public production web code. **REPORTED** means it comes from news or another secondary source. **INFERENCE** is my own reasoning.

---

## 1. Summary verdict

| Underlying | Verdict | Confidence |
|---|---|---|
| **BTC options** | Orders are routed to **Bybit**, and CoinSwitch shows Bybit's options order book and trades. CoinSwitch acts as a broker/aggregator, not as the exchange. | **High** |
| **ETH options** | Same as BTC: Bybit. | **High** |
| **XAUT options** | **Listed.** XAUT is in CoinSwitch's own options-underlying list in its production code, with Bybit's lot size (0.1) and Bybit's 08:00 UTC expiry. A third-party listing check also says "XAUT listed". Routed to Bybit. | **Medium-high.** I have no CoinSwitch announcement or help article that names XAUT options. The evidence is code plus a secondary source. |

**Why "high" and not "proven":** No CoinSwitch announcement, legal document or support article names Bybit as its options venue. CoinSwitch deliberately hides the venue: its UI and API docs call Bybit "Exchange 2". The identification comes from two things:
- **(a)** CoinSwitch's Terms of Use and Trading Policy say it places users' orders on third-party exchanges, including exchanges outside India (VERIFIED).
- **(b)** CoinSwitch's own public front-end JavaScript hard-codes the options exchange as `"BYBIT"` and subscribes to `v1.o.bybit.public.*` market-data streams (VERIFIED as code observation). The contract specs also match Bybit on all seven underlyings.

---

## 2. Official statements (first-party)

### 2.1 Terms of Use (Bitcipher Labs LLP), effective 10 Sep 2025 — https://coinswitch.co/bc/terms-of-use (VERIFIED)
- Definitions, "Cryptos": "...any derivatives of such assets including futures and options contracts or any other futures and options contracts **made available by any third party**."
- Cl. 1.2.1: "by aggregating the last traded price of Crypto on various third-party crypto platforms and thereby, executing transactions ... through or with such third-party Crypto platforms. In other words, **We are an aggregator of various third-party Crypto platforms** ... The actual buy / sell orders of Cryptos are placed by Us on relevant third party Crypto platforms ... and We execute the buy / sell orders instructions of its Users on such third party Crypto platforms"
- Cl. 1.4: "We act as an intermediary between the User and various third-party Crypto platforms. We may, acting on the specific instructions of the User, execute orders on third-party Crypto platforms."
- Preamble: "Certain elements of the above Services may be different for the services provided under the trade name 'CoinSwitch Pro'."
- The words "liquidity", "counterparty", "market maker", "hedging" and "order routing" do **not** appear in the ToU. No venue is named.

**Comparison with CoinDCX (as the coordinator asked):** CoinSwitch has the same kind of clause as CoinDCX's ToU H.6. It acts as an intermediary/aggregator that places orders on third-party platforms, and its definition explicitly covers futures and options contracts "made available by any third party". Unlike CoinDCX, the clause is generic (all Cryptos) and does not use the word "broker" for options specifically.

### 2.2 Trading Policy — https://coinswitch.co/bc/trading-policy (VERIFIED)
- Cl. 1.2.2: "...there is no transfer of title or possession that takes place between the User and the LLP. **Any transfer is always between the User and the counter-party on the third-party Crypto exchange.**"
- Cl. 2.2.5: "...execute multiple interrelated trades and transaction legs on third party Crypto exchanges, **whether in India or otherwise**..."
- Cl. 2.2.7: "...any order placed by the User through Bitcipher Services under CoinSwitch Pro, i.e. Instant Order and/ or Limit Order is **executed through such third party Crypto exchange as decided by the User.**"

### 2.3 Options-specific Terms (not readable)
- The PRO options page and the options web app link "Options TnCs": https://cs-support.coinswitch.co/views/subcategory-content-details.php?catName=General&subCat=Terms_Conditions&catId=7250&childId=30476 . They also link "Futures TnCs" (childId=30493) and a third T&C (childId=30917).
- **NOT READABLE.** The support portal serves only a shell to unauthenticated clients and redirects to `exit.php?k=nokey` without a support key. I could not read the options T&C, so I cannot quote it. This is the most important official document still unread.

### 2.4 Marketing / product pages (VERIFIED, but they contain no venue information)
- Launch post, 3 Jun 2025 — https://coinswitch.co/building-blocks/coinswitch-launches-crypto-options-with-lowest-fees/ : "You can trade BTC, ETH & SOL Options"; "11 expiry options, including daily, weekly, monthly, and quarterly"; minimum "as low as 1 USDT (approx. ₹90)"; fees from 0.015%; "Good liquidity, instant execution". No partner or market maker is named. The post does not mention XAUT.
- PRO page — https://coinswitch.co/pro/crypto-options-trading : "11 expiries spanning daily, weekly, monthly, and quarterly"; fees "0.015% - 0.020% (Lowest)"; "payout will be in cash at the time of expiry". Operator is Bitcipher Labs LLP; the platform is owned by Bitkuber Investments Pvt. Ltd.
- Guide — https://coinswitch.co/switch/crypto/inr-crypto-options-trading/ : "BTC, ETH, and SOL options with both INR and USDT funding"; "more than 1,100 contracts".
- Covered-call guide — https://coinswitch.co/switch/crypto-futures-derivatives/covered-call-writing-on-crypto-in-india/ : "crypto options on CoinSwitch Pro are cash-settled European-style ... Settlement happens at expiry based on the index price."
- CoinSwitch's own comparison blog — https://coinswitch.co/switch/crypto-futures-derivatives/crypto-options/ : "Delta Exchange and Deribit lead on depth". INFERENCE: CoinSwitch does not present itself as sharing Delta's or Deribit's book.
- None of these pages state the expiry clock time, settlement index or averaging window, strike interval, counterparty, liquidity partner or hedging.

### 2.5 API docs — https://api-trading.coinswitch.co (VERIFIED)
- Futures identifiers — https://api-trading.coinswitch.co/futures/concepts/exchange-identifiers : "EXCHANGE_2 is the only futures exchange identifier." No venue is named.
- Options — https://api-trading.coinswitch.co/options/access : options are a private beta, sent via the HFT API with `category: option`. The changelog (https://api-trading.coinswitch.co/resources/changelog) says "24 Jul 2025 – Options trading via API is now live for a select group of users."
- HFT — https://api-trading.coinswitch.co/hft/concepts/overview : base URL `https://dma.coinswitch.co` ("DMA"). Public data comes over Socket.IO path `/pro/realtime-rates-socket/futures/exchange_2`, namespace `/exchange_2`. The docs state: "It is the same book HFT orders execute against" (https://api-trading.coinswitch.co/hft/sockets/depth).
- The API docs never name the underlying exchange. Fingerprints that go beyond endpoint naming:
  - Error code `110043` "leverage not modified" (https://api-trading.coinswitch.co/hft/reference/set-leverage).
  - `retMsg` "All symbols switched successfully." (switch-position-mode).
  - Order payload values `"rejectReason":"EC_NoError"`, `"cancelType":"UNKNOWN"`, `"createType":"CreateByUser"` and execution `"seq"` (https://api-trading.coinswitch.co/hft/sockets/private).
  - WS auth frame `{"op":"auth","args":[api_key, expires, signature]}`.
  - The sample BTCUSDT instrument has `maxPrice "1999999.80"`, `tickSize "0.10"`, `minNotionalValue "5"`, `fundingInterval 480`. These are identical to live Bybit BTCUSDT (`api.bytick.com/v5/market/instruments-info?category=linear&symbol=BTCUSDT`). Binance's BTCUSDT perp uses `maxPrice 4529764`, `minNotional 50`.
  - These are Bybit-native internals, but on their own they could come from a Bybit-compatible gateway (INFERENCE).

### 2.6 CoinSwitch's own production web code (decisive, VERIFIED as code observation)
**What I read:** the public, unauthenticated static JS that `https://coinswitch.co/pro/options/orders` loads, build `files-pro.coinswitch.co/cspro/1798138083141/build/...`. This was a plain download of public assets. I called no CoinSwitch API.

**Options exchange and underlyings** — `_shared/chunk-CXWAX4N5.js`:
```
var i="OPTION",n="BYBIT",t="USDT",c=["BTC","ETH","SOL","XRP","MNT","DOGE","XAUT"],r="Asia/Kolkata";
... BTC:{...lotSize:.01}, ETH:{...lotSize:.1}, SOL:{...lotSize:1}, XRP:{...lotSize:10},
    MNT:{...lotSize:10}, DOGE:{...lotSize:100}, XAUT:{symbol:"XAUT/USDT",...,lotSize:.1}
```
The same file holds the three T&C links above, with default fees `maker_fee:1534e-7, taker_fee:2006e-7`.

**Other files:**
- **Options exchange function:** `chunk-77NUDYAS.js` contains `function Bt(t){return"BYBIT"}`.
- **Options order book and trades:** `chunk-6SXYAHSE.js` subscribes to `` `v1.o.bybit.public.depth-update.${asset}.${symbol}` ``. `chunk-TLJJK3UG.js` subscribes to `` `v1.o.bybit.public.ltp.${asset}.${symbol}` `` and reads Bybit-style fields (`isBlockTrade`).
- **Options charts:** `chunk-BV7ASJY2.js` sets `{path:"/pro/api/v1/futures/getDataForCandlestick",marketType:"OPTIONS",exchange:"bybit"}` and `listed_exchange:"bybit", timezone:"Etc/UTC"`.
- **Expiry time:** `chunk-744OBO3M.js` sets `re=new Set(["BTC","ETH","SOL","XRP","MNT","DOGE","XAUT"])` and computes days to expiry as `Date.parse(`${date}T08:00:00Z`)`. That is an **08:00 UTC expiry** (13:30 IST).
- **Venue aliases:** `chunk-U26GCQIL.js` has `{EXCHANGE_1:"BINANCE",EXCHANGE_2:"BYBIT"}` and `"X-Exchange-Id":"BYBIT"`. `chunk-MQFH6FHJ.js` / `chunk-UGYHD5UQ.js` have `{csx:"CoinSwitchX",wx:"WazirX",dcx:"CoinDCX",...,binance:"Exchange 3",bybit:"Exchange 2",...}`.
  - So the API's `EXCHANGE_2` and the UI's "Exchange 2" both mean **Bybit**. A Binance futures venue ("Exchange 3"/`EXCHANGE_1`) also exists in code; it relates to futures, not options.
- **Options layout:** `__options-layout-QOIRBA6B.js` opens its socket with `socketInit(..., "bybit")` on path `/pro/realtime-rates-socket/futures/bybit/public/`.

**Caveat:** Code labels show where CoinSwitch routes orders and where its data comes from. They are not a contract. The legal counterparty to the user, and whether CoinSwitch nets or internalises any flow before hedging on Bybit, are not shown (see §6).

---

## 3. Secondary reports (REPORTED)
- Cosmic Trade blog, 19 Dec 2026 (listings checked 17 Dec 2026) — https://cosmic.trade/blog/gold-silver-futures-platform-checklist-india : CoinSwitch row "XAU, XAG, PAXG | ... | **XAUT listed**".
- App Store listing — https://apps.apple.com/in/app/coinswitch-buy-bitcoin-crypto/id1540214951 : "Explore F&O contracts, US Stocks, tokenized Gold (XAUT), and Crude Oil futures contracts"; "Enjoy zero fees on CoinSwitch PRO Options". This is ambiguous about whether XAUT is an options product.
- A web-search summary mentioned a Play Store review about "XAUT options" on CoinSwitch. **I could not verify it** because the Play page was truncated. Not relied on.
- Press release, 3 Jun 2025 (PTI/CXOToday) — https://cxotoday.com/media-coverage/coinswitch-sets-new-standard-in-derivatives-trading-with-crypto-options-launching-at-lowest-fees/ : quotes VP Balaji Srihari. It says nothing about liquidity or partners. Ashish Singhal is not quoted.
- Futures launch, Oct 2024 — https://inc42.com/buzz/in-trading-push-coinswitch-unveils-crypto-futures-with-over-350-contracts/ and https://x.com/ashish343/status/1844595639285346730 : no liquidity partner named.
- Dealroom — https://app.dealroom.co/companies/coinswitch : "pools liquidity from ... exchanges in India and globally" (spot context).
- Indian Kanoon, Zanmai Labs v. Bitcipher Labs LLP, 7 Oct 2025 — https://indiankanoon.org/doc/163748366/ . The ruling describes Bitcipher as enabling clients' access to trading on the WazirX platform under a broker framework. This concerns spot, but it confirms that Bitcipher works as a broker onto other venues.
- **Nothing found:** no CoinSwitch–Bybit (or Binance, Deribit, OKX, Delta, Wintermute, GSR or B2C2) partnership announcement, and no founder statement on options liquidity.

---

## 4. Spec fingerprint comparison
Reference data comes from public GETs on 25–26 Dec 2026: Bybit `api.bytick.com/v5/market/instruments-info?category=option`, Deribit `get_instruments`, OKX `public/instruments?instType=OPTION`, Binance `eapi/v1/exchangeInfo`, Delta `api.india.delta.exchange/v2/products` and `api.delta.exchange/v2/products`.

| Spec | **CoinSwitch (code/pages)** | **Bybit** | Delta India | Delta global | Deribit | Binance EO | OKX |
|---|---|---|---|---|---|---|---|
| Settle / quote ccy | USDT (`t="USDT"`); INR display/funding | USDT | USD (INR margin) | USDT | BTC/ETH (inverse) + USDC linear | USDT | BTC/ETH (inverse) |
| Expiry time | **08:00 UTC** (code) | 08:00 UTC | 12:00 UTC (XAUT 16:00) | 12:00 UTC | 08:00 UTC | 08:00 UTC (XAU 22:00) | 08:00 UTC |
| BTC lot | **0.01** | **0.01** | 0.001 | 0.001 | 0.1 (contract 1 BTC) | 0.01 | 1 ct |
| ETH lot | **0.1** | **0.1** | 0.01 | 0.01 | 1 | 0.01 | 1 ct |
| SOL lot | **1** | **1** | n/a | n/a | USDC-linear | 0.01 (unit 1) | n/a |
| XRP / DOGE lot | **10 / 100** | **10 / 100** | n/a | n/a | XRP USDC-linear | 0.01 (unit 100 / 1000) | n/a |
| MNT options | **Yes (lot 10)** | **Yes (lot 10)** | No | No | No | No | No |
| XAUT options | **Yes (lot 0.1)** | **Yes (lot 0.1)** | Yes (contract 0.001, 16:00 UTC) | No | No (PAXG currency exists) | XAUUSDT (not XAUT) | No |
| Underlying set | BTC, ETH, SOL, XRP, MNT, DOGE, XAUT | BTC, ETH, SOL, XRP, MNT, DOGE, XAUT (all present) | BTC, ETH, XAUT | BTC, ETH | many | BTC, ETH, BNB, SOL, XRP, DOGE, XAU, XAG | BTC, ETH |
| Expiry count | "11 expiries" (marketing) | BTC: **11** live expiries today (ETH 12) | 9 | 5 | 13 | 12 | 13 |

**Result:** CoinSwitch matches Bybit on all seven underlyings for lot size, settle currency and expiry hour, and the MNT option exists only on Bybit. No other venue checked matches more than a couple of rows. MNT is Bybit's ecosystem token, and it is the single most venue-specific item.

**Fee fingerprint (the GST-adjusted test the coordinator asked for):**
- Bybit options fees (https://www.bybit.com/en/help-center/article/Bybit-Option-Fees-Explained):
  - Trading: maker 0.02%, taker 0.03% of index, capped at 7% of the option price.
  - Delivery: 0.015% for BTC/ETH and 0.02% for SOL/MNT/XRP/DOGE, capped at 12.5%. Daily options pay no delivery fee.
- CoinSwitch's marketed range "0.015% – 0.020%" is numerically **identical to Bybit's delivery-fee rates**, with no GST adjustment.
- CoinSwitch's code defaults are maker 0.01534% and taker 0.02006%. Divided by 1.18 (GST) they give exactly **0.0130% / 0.0170%**.
- These do **not** equal Bybit's non-VIP trading fees (0.02% / 0.03%). They are below them, which would fit a broker/VIP rate at Bybit (INFERENCE).
- So, unlike CoinDCX, the fee test shows no clean GST-adjusted equality with Bybit's published trading fees. The match to Bybit's delivery-fee numbers is suggestive but could be coincidence. **Fee evidence: weak and supporting only.**

---

## 5. Conclusion: proven vs inferred
- **Proven (VERIFIED first-party):**
  - CoinSwitch's legal model is an intermediary/aggregator that executes users' orders on third-party crypto exchanges, including exchanges outside India, and its definition of "Cryptos" covers futures/options contracts "made available by any third party".
  - CoinSwitch's own production options web app hard-codes the options exchange as `BYBIT`, takes options order-book and trade streams from `v1.o.bybit.public.*`, and charts options with `exchange:"bybit"`.
  - It maps `EXCHANGE_2` = Bybit.
  - Its options underlyings are BTC, ETH, SOL, XRP, MNT, DOGE and **XAUT**, with Bybit's lot sizes and an 08:00 UTC expiry.
- **Inferred (high confidence):** CoinSwitch's BTC, ETH and XAUT options liquidity is **Bybit's options order book**. CoinSwitch (Bitcipher Labs LLP) acts as a broker/DMA front end, converting INR and USDT at its own rate and adding its own fees.
- **Not established:**
  - The contractual counterparty: the user, Bitcipher, or a Bitcipher sub-account at Bybit.
  - Whether any flow is internalised or netted.
  - Whether a market maker is contracted.
  - The settlement index and averaging window (presumably Bybit's 30-minute TWAP before 08:00 UTC, but unconfirmed).
  - Strike intervals as shown in the CoinSwitch app.
  - The text of the options T&C (childId 30476).

---

## 6. How to confirm
**Questions for CoinSwitch (support@coinswitch.co / api@coinswitch.co):**
1. On which third-party exchange are CoinSwitch PRO options orders executed? Is "Exchange 2" Bybit?
2. Who is my legal counterparty on an options trade? Is my position held in a Bitcipher omnibus or sub-account at that exchange?
3. Is any options flow internalised, netted, or quoted by a CoinSwitch-contracted market maker?
4. What are the settlement index and averaging window, the expiry time (08:00 UTC?), and the strike intervals per underlying, including XAUT?
5. Please send the full Options Terms & Conditions (support article childId 30476) and any options risk disclosure.
6. Is the fee 0.015%–0.020% of the underlying, or of notional, before or after GST? Is there a delivery fee?

**Manual price-comparison method from the app (no API keys needed):**
1. In the CoinSwitch PRO options chain, set display to **USDT**. Pick 3–5 strikes on BTC, ETH and XAUT for the nearest daily and a monthly expiry.
2. For each strike, screenshot the best bid, best ask, sizes and last trade with the device clock visible.
3. Within the same ~5 seconds, query Bybit: `https://api.bytick.com/v5/market/tickers?category=option&baseCoin=BTC` (also `ETH`, `XAUT`) or `.../v5/market/orderbook?category=option&symbol=BTC-<DDMMMYY>-<strike>-C-USDT`.
4. Check whether the CoinSwitch top of book equals Bybit's bid/ask to the tick (tick 5 for BTC, 0.1 for ETH and XAUT), and whether the sizes equal or are a fixed fraction of Bybit's.
5. Check whether the CoinSwitch last-trade tape shows Bybit's trades and block trades (`isBlockTrade`).
6. Repeat with Deribit (`public/ticker`) and Delta India for contrast. Delta India's 12:00/16:00 UTC expiries and 0.001 lots will not even line up.
7. Optional: place a 1-lot far-OTM resting limit order on CoinSwitch at an unusual price, and check whether an order of matching size appears on Bybit's public book at that price.

Matching ticks and sizes across many strikes, together with the code evidence above, would put the conclusion beyond reasonable doubt.
