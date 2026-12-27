# Liquidity / pricing source for Shark Exchange options (BTC, ETH, XAUT?)

| Field | Value |
|---|---|
| Question | Where does Shark Exchange (https://sharkexchange.in, Lightningnodes Technologies Pvt Ltd, the same company/CIN as Pi42) get liquidity and pricing for its options? Test the hypothesis "Shark gets its options liquidity from Bybit". |
| Access date | 2026-12-26 |
| Method | Official legal and help pages; the public HTML and the 52 static JS chunks loaded by https://sharkexchange.in/options/btcusdt; the same for https://pi42.com/options/btcusdt (56 chunks); news search; Bybit's public v5 API (api.bytick.com) and docs. **No** Shark/Pi42 API endpoints were called (including `api-options.*` and `fawss-options.*`), no sockets were opened and no credentials were used. |
| Labels | VERIFIED = first-party text read; VERIFIED-as-code = present in the public JS; REPORTED = third-party/press; INFERENCE = my reasoning |

---

## 1. Verdict per underlying

| Underlying | Listed on Shark? | Most likely source of liquidity/pricing | Confidence |
|---|---|---|---|
| BTC | Yes (BTC-USDT options) | **The Pi42 options engine** (shared code and hosts), with the Company as counterparty to every trade. Liquidity comes from approved "Qualifying Users" (market makers) plus third-party LPs/exchanges, as the ToS allow. **Bybit is the best-fitting external reference/hedge venue.** The front-end consumes data in Bybit's exact option data schema and symbol format. | **High** that Shark runs on Pi42's options stack. **Medium** that the price/liquidity reference is Bybit. **Not proven** that orders are routed to Bybit. |
| ETH | Yes (ETH-USDT options) | Same as BTC | Same as BTC |
| XAUT / gold | **No options.** The options menu in the code lists only BTC-USDT and ETH-USDT. Gold exists only as perpetual futures (XAU, XAUT, PAXG). | n/a | High (VERIFIED-as-code) |
| Other (SOL etc.) | No. Pi42's CEO talked about SOL in a pre-launch interview (REPORTED), but neither site's code lists it. | n/a | High |

---

## 2. Official statements (VERIFIED)

**Terms & Conditions, definitions** (https://sharkexchange.in/legal/terms-and-conditions). This is the most important new find:
> "In respect of transactions the Users accessing the sharkexchange.in Platform will be contracting with the Company, which will be the counter-party to all transactions except with regard to VDA incoming transfers into a User's Wallet … Note: Transactions executed through the sharkexchange.in Platform are subject to available liquidity sourced on a best-efforts basis, and to support efficient execution, the sharkexchange.in Platform **may source such liquidity from various third-party liquidity providers, market makers, exchanges, and other trading venues**."

- Also from the T&C: "The "Index Price" is an aggregate price derived from major spot exchanges. It is weighted by the relative volume of each exchange…"
- No exchange is named anywhere in the T&C. "Pi42" appears only in image paths.

**Trading Policy** (https://sharkexchange.in/legal/trading-policy):
- "Qualifying Users means Users whom the Company has agreed shall be permitted to provide liquidity in Options and to issue/write (and take short positions in respect of) Option Contracts…"
- "Where you are the Option Buyer, we act as the Option Seller, and vice versa." (cl. 6(b))
- "The Mark Price is determined by the Company through reference to the volume-weighted average of the spot prices of the Underlying Asset on the major spot market exchanges that the Company has determined shall constitute the "Price Index" (the "Spot Index Price"), and other parameters as determined by the Company."
- Hedging is mentioned only for defaults: "liquidating, accelerating, hedging, and/or closing out any outstanding Option Contract entered into by the Qualifying User".
- "You may choose a daily, weekly, monthly, or quarterly Expiry."
- The trading policy names no exchange. The linked "Option Specifications" Google Drive file still returns 404.

**Help centre, options liquidation** (https://sharkexchange.freshdesk.com/support/solutions/articles/1120000043499-liquidation-process-options-): "Shark Exchange uses OTC market makers to close positions", with "external market makers". Pi42's copy of the same article uses the same wording: "if insufficient, Pi42 uses OTC market makers to close positions and reduce risk" (https://support.pi42.exchange/support/solutions/articles/1070000137210-liquidation-process-options-).

**Risk disclosure** (https://sharkexchange.in/legal/risk-disclosure): no liquidity-provider, market-maker or exchange wording was found in the downloaded text. **No "market maker programme" page was found** for Shark.

**Summary.** Shark's own documents say three things: the Company is the counterparty; approved users write options and supply liquidity; and the platform *may* source liquidity from third-party LPs, market makers and exchanges. **None names Bybit or any other venue.**

---

## 3. Front-end code findings (VERIFIED-as-code, public static JS, 2026-12-26)

Files are under `https://sharkexchange.in/_next/static/chunks/…`.

1. **No exchange names.** A case-insensitive search of all 52 chunks plus the HTML for `bybit`, `bytick`, `binance`, `deribit`, `okx` found **zero hits**. `delta` appears only as the option Greek and in animation code. (CoinSwitch's JS, by contrast, hard-codes `"BYBIT"`.)
2. **Shark's own options backend.** `4358-0c6d40f10ae89de4.js`: `createAxiosInstance("https://api-options.sharkexchange.in")`. `app/options/layout-d27272d5b9a51a39.js` and `app/layout-5e23f091adfbccfa.js`: `io("https://fawss-options.sharkexchange.in",{withCredentials:!0,reconnection:!0})`. The browser gets option data from Shark's own Socket.IO server, not from Bybit directly.
3. **Option paths** (`4358-…js`): `GET_OPTIONS_BASE_PAIRS:"/v1/exchange/basePairs"`, `GET_DELIVERY_TIMES:"/v1/exchange/delivery-times"`, `GET_INSTRUMENT_INFO:"/v1/exchange/instrument-info"`, `GET_ORDER_BOOK:"/v1/market/orderBook"`, `GET_OPTIONS_WALLET_DETAILS:"/v1/wallet/options-wallet/details"`. These were not called.
4. **The ticker schema is Bybit's option-ticker schema, field for field.** `8248-fba7d54a253422a3.js`:
   ```
   generateOptionTickerDataFromInstruments=e=>e.map(e=>{let t={symbol:e.symbol,askIv:null,askPrice:null,askSize:null,bidIv:null,bidPrice:null,bidSize:null,change24h:null,delta:null,gamma:null,highPrice24h:null,indexPrice:null,lastPrice:null,lowPrice24h:null,markPrice:null,markPriceIv:null,openInterest:null,predictedDeliveryPrice:null,theta:null,totalTurnover:null,totalVolume:null,turnover24h:null,underlyingPrice:null,vega:null,volume24h:null,strikePrice:e.strikePrice,optionType:e.optionsType,deliveryTime:e.deliveryTime}
   ```
   These 24 data fields are **exactly** the 24 fields of Bybit's v5 WebSocket option ticker, sorted alphabetically: symbol, bidPrice, bidSize, bidIv, askPrice, askSize, askIv, lastPrice, highPrice24h, lowPrice24h, markPrice, indexPrice, markPriceIv, underlyingPrice, openInterest, turnover24h, volume24h, totalVolume, totalTurnover, delta, gamma, vega, theta, predictedDeliveryPrice, change24h (https://bybit-exchange.github.io/docs/v5/websocket/public/ticker). Bybit-specific names include `markPriceIv`, `predictedDeliveryPrice`, `totalTurnover` and `bidIv`/`askIv`. Deribit uses snake_case (`mark_iv`, `best_bid_price`, `greeks{}`). OKX and Binance use different names again.
5. **The instrument schema is Bybit's `instruments-info` schema.** `app/options/[symbol]/page-3710a83e475b9e30.js` uses `lotSizeFilter` (41×), `priceFilter` (15×), `qtyStep`, `settleCoin`, `optionsType` (17×), `deliveryFeeRate` (5×), `baseCoin`, `quoteCoin`, `deliveryTime`. For example:
   `` `1 Lot = ${t?.lotSizeFilter?.minOrderQty} ${t.baseCoin}`…settlementAsset:t?.settleCoin||"-",deliveryFee:t?.deliveryFeeRate?t.deliveryFeeRate+"%":"-" ``
   Bybit's option instrument object has exactly these keys (`optionsType, baseCoin, quoteCoin, settleCoin, deliveryTime, deliveryFeeRate, priceFilter{minPrice,maxPrice,tickSize}, lotSizeFilter{maxOrderQty,minOrderQty,qtyStep}`). See https://bybit-exchange.github.io/docs/v5/market/instrument and the live https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=BTC.
   - Nuance: Shark appends `"%"` to `deliveryFeeRate`, but Bybit returns a fraction (`"0.00015"`). So Shark's backend probably re-scales the value (INFERENCE). It is not an unmodified pass-through.
6. **The symbol format is Bybit's USDT-option format.** `8248-…js`: `validateOptionSymbol=e=>/^([A-Z]+)-(\d{1,2}[A-Z]{3}\d{2})-(\d+)-(C|P)-([A-Z]+)$/.test(e)`, with dates formatted `"dMMMyy"` (e.g. `BTC-29JAN27-100000-C-USDT`). Bybit's live symbols look like `BTC-24SEP27-35000-P-USDT`. Other venues use different formats: Deribit `BTC-29JAN27-100000-C` (no quote suffix), Binance `BTC-270129-100000-C`, OKX `BTC-USD-270129-100000-C`, Delta `C-BTC-100000-290127`.
7. **Underlying price definition** (`app/layout-…js` tooltip): `underlyingPrice:"The mark price of the futures contract matching this option's expiry…"` and `optionPair:"This is a European style options contract … settled under your Options wallet using INR as …"`. Bybit and Deribit both use per-expiry futures as the underlying.
8. **Settlement time.** `page-…js`: `l.deliveryTime?"01:30 PM":"-"`. 01:30 PM IST is 08:00 UTC, the same as Bybit, Deribit, OKX and Binance BTC/ETH, and not Delta India (12:00 UTC). No `T08:00` constant was found. The code takes expiry times from the backend (`deliveryTime`).
9. **Underlying list.** `app/not-found-…js`: `OPTIONS_PAGE("btcusdt"),label:"BTC-USDT"…OPTIONS_PAGE("ethusdt"),label:"ETH-USDT"`. Only these two appear, so there are **no XAUT options**.
10. **Multi-tenant Pi42 white-label.** `4520-b4add1b275d920f1.js`: `o.PI42="pi42",o.SHARKEX="sharkex",o.CRYPTX="cryptx",o.NIYAM="niyam"`, Android namespace `"exchange.pi42.app"` with package `"com.sharkexchange.app"`, assets at `storage.googleapis.com/pi42-prod-static`. Shark is one tenant of Pi42's platform.
11. **No lot sizes, strike grid or fee defaults are hard-coded.** All of them come from the backend at runtime and render as "-" when logged out.

---

## 4. Pi42 findings

- **Pi42 lists options.** INR-margined BTC and ETH options launched on 14 Oct 2025 (REPORTED: https://www.fintechbiznews.com/fintech-technology/pi42-launches-inr-margined-crypto-options-at-just-rs10 ; https://www.newsdrum.in/business/pi42-launches-inr-margined-crypto-options-with-entry-price-of-rs-10-10572961). The press release says "strike prices powered by real-time data from **global liquidity sources**", "11 types of Expiries … daily, weekly, monthly, and quarterly", "minimum contract lot sizes", and a roadmap including the "ability to dynamically delta hedge against futures". **No venue is named.**
- **Identical code** (VERIFIED-as-code). Pi42's options page JS has the same chunk modules (`4358-340687761ff90184.js`, `8248-4e691df81fd173c3.js`). It contains the same Bybit-schema ticker object, the same `validateOptionSymbol` regex, `createAxiosInstance("https://api-options.pi42.com")` and `io("https://fawss-options.pi42.com")`. It also has zero hits for bybit/binance/deribit/okx/bytick. **Shark options are the Pi42 options product with Shark branding.**
- **Pi42 white-label page** (https://pi42.com/white-labelling-offer, VERIFIED): "How is liquidity provided? You'll gain access to deep liquidity across 150+ contracts through our established liquidity network". This page is about futures. It does not name the network.
- Pi42 blog posts on options market-making and hedging (https://pi42.com/blog/options-market-making-crypto-guide/, https://pi42.com/blog/hedging-in-options-crypto/) are generic, per search snippets (the site returned 503 to direct fetch). They name no partner.

---

## 5. Secondary reports (REPORTED)

- **Nothing found** linking Shark or Pi42 options or futures to Bybit, Binance, Deribit, OKX or Delta, or naming a market maker (e.g. Wintermute, GSR, Amber). Searches covered news, Pi42 press, Avinash Shekhar and Nischal Shetty interviews, and market-maker announcements. The Invezz interview with Avinash Shekhar (https://invezz.com/news/2025/09/05/interview-india-could-emerge-as-a-global-leader-in-responsible-crypto-adoption-says-pi42-ceo-avinash-shekhar/) returned 403. A search snippet says it mentioned a phase-1 plan including SOL. No liquidity-venue statement was seen.
- A YourStory TechSparks 2026 listing has separate Shark and Pi42 speakers (https://yourstory.com/2026/11/cryptos-next-chapter-regulatory-sandboxes-ai-co-pilots-and-the-rise-of-derivatives). It contains no liquidity statement.

---

## 6. Spec fingerprint table

Venue data comes from public APIs on 25–26 Dec 2026 (Bybit live on 2026-12-26; others from [liquidity_source_coinswitch.md](liquidity_source_coinswitch.md)).

| Spec | **Shark / Pi42** | **Bybit** | Delta India | Deribit | Binance EO | OKX |
|---|---|---|---|---|---|---|
| Expiry time | 01:30 PM IST = **08:00 UTC** (UI code + help) | **08:00 UTC** (all 788 BTC / 610 ETH instruments) | 12:00 UTC (XAUT 16:00) | 08:00 UTC | 08:00 UTC | 08:00 UTC |
| Settlement index | Average over 30 min before expiry (help/policy) | 30-min average before delivery | Delta index | 30-min TWAP | Index | Index |
| Quote / settle ccy | Quoted USDT, **settled INR** | USDT / USDT | USD (INR margin) | BTC/ETH inverse; USDC linear | USDT | Coin-margined |
| Symbol format (code) | `BTC-29JAN27-100000-C-USDT` (regex) | `BTC-24SEP27-35000-P-USDT` | `C-BTC-…-ddmmyy` | `BTC-29JAN27-100000-C` | `BTC-270129-100000-C` | `BTC-USD-270129-100000-C` |
| Data schema field names | Bybit v5 (`markPriceIv`, `predictedDeliveryPrice`, `lotSizeFilter`, `deliveryFeeRate`…) | Same | different | snake_case | different | different |
| BTC / ETH lot | Not public ("1 Lot = minOrderQty", from backend) | 0.01 / 0.1 | 0.001 / 0.01 | 0.1 / 1 | 0.01 / 0.01 | 1 ct |
| Underlyings | BTC, ETH | BTC, ETH, SOL, XRP, MNT, DOGE, XAUT | BTC, ETH, XAUT | many (no XAUT) | BTC, ETH, BNB, SOL, XRP, DOGE, XAU, XAG | BTC, ETH |
| Expiries | "11 types" (Pi42 PR); daily/weekly/monthly/quarterly | BTC 12 live today incl. today's (26DEC26 … 24SEP27) → 11 forward | 9 | 13 | 12 | 13 |
| Trading fee | 0.010% (fee page) or 0.012% (help) × index, cap 5% or 12.5%, **+18% GST** | 0.02% maker / 0.03% taker × index, cap 7% | taker at settlement model | 0.03% × index, cap 12.5% | different | different |
| Delivery fee | 0.015% (ITM; none on dailies), +GST | **0.015%** BTC/ETH (`deliveryFeeRate 0.00015`), none on dailies, cap 12.5% | n/a | 0.015%, cap 12.5% | — | — |
| Strike grid | Not visible (backend) | — | — | — | — | — |

**Fee test (GST-adjusted).** Shark 0.010% × 1.18 = 0.0118% and 0.012% × 1.18 = 0.01416%. Neither equals Bybit's 0.02% or 0.03%, and neither ex-GST nor GST-inclusive matches. Unlike CoinDCX, **there is no fee equality with Bybit.** That fits a principal (counterparty) model where Shark sets its own fees. The 0.015% delivery fee, no delivery fee on dailies, and the 12.5% cap all match Bybit *nominally* (before GST). But Deribit uses the same convention, so this is weak evidence.

---

## 7. Conclusion: proven vs inferred

**Proven (VERIFIED / VERIFIED-as-code):**
- Shark options are Pi42's options product: same operator, same code modules and a parallel host set (`api-options.*`, `fawss-options.*`). The front-end defines tenants PI42/SHARKEX/CRYPTX/NIYAM.
- Shark is legally the counterparty to every trade. Approved Qualifying Users write options and provide liquidity. Shark "may source such liquidity from various third-party liquidity providers, market makers, exchanges, and other trading venues". Liquidations go to external OTC market makers.
- The front-end consumes option instruments and tickers in **Bybit's v5 field schema and Bybit's USDT-option symbol format**. No other venue checked uses either.
- Only BTC and ETH options exist. There are **no XAUT options**.
- No official or press source names Bybit, or any other venue, as the liquidity source.

**Inferred (not proven):**
- The Bybit-identical schema is best explained by one of two things. (a) Shark/Pi42's options backend ingests Bybit's option market data, either as a pricing/mark reference or as a book that market makers or Shark mirror. (b) Pi42 modelled its own options engine's API on Bybit's v5 schema. (a) is more likely. Building a schema with Bybit's exact 24 ticker fields, `predictedDeliveryPrice` and the `-USDT` symbol suffix is far more natural if the data comes from Bybit. The "real-time data from global liquidity sources" wording and the 08:00 UTC / 0.015% / dailies conventions point the same way. But (b) cannot be ruled out from static code, and the fees are not Bybit's.
- **On the hypothesis "Shark takes liquidity from Bybit":** **plausible and the best-supported candidate, but unproven.** The evidence supports "Shark's option data is modelled on, and probably derived from, Bybit". It does **not** prove that user orders are routed to or hedged on Bybit. Legally the user's counterparty is always Lightningnodes. Any Bybit exposure would sit behind Shark/Pi42 (hedging or LP), not be a pass-through brokerage like CoinDCX's. Confidence that Bybit is the reference/hedge venue: **medium**. Confidence of order routing to Bybit: **low to medium (unknown)**.

---

## 8. How to confirm

**Questions for Shark/Pi42 support or compliance:**
1. Which third-party liquidity providers, market makers or exchanges (per the T&C "Note" in the definitions) supply BTC/ETH options liquidity? Is Bybit one of them?
2. Are option mark prices, IVs and Greeks computed in-house or taken from an external venue? Which one?
3. Which spot exchanges make up the "Price Index", and with what weights?
4. Does Shark hedge net option exposure externally? On which venue?
5. Please provide the "Option Specifications" document (the Google Drive link in the Trading Policy returns 404): contract size, strike step and expiry calendar.

**Manual price comparison (no Shark API calls needed):**
1. Log in to Shark's web UI (a user's own account; this is normal use) and open the BTC options chain for one expiry. Record, for 5–10 strikes, bid/ask, mark price, mark IV and delta, and the "1 Lot =" value, with a timestamp.
2. At the same minute, fetch Bybit's public tickers: https://api.bytick.com/v5/market/tickers?category=option&baseCoin=BTC (and the instruments: https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=BTC).
3. Compare `markPrice`, `markIv`, `bid1Price`/`ask1Price` and `underlyingPrice` for the same symbol (`BTC-<dMMMyy>-<strike>-<C|P>-USDT`). Also compare the lot (Bybit BTC 0.01 / ETH 0.1) and the expiry list. If Shark's marks and IVs track Bybit's to within a few bps over repeated samples, especially when Bybit's book moves, and the lot sizes and expiry/strike sets match, that is strong evidence of Bybit-derived pricing. Repeat against Deribit (`public/ticker`) as a control. Delta India's 12:00 UTC expiries will not line up at all.
4. Check whether Shark's quotes ever show a strike or expiry Bybit does not list, or the reverse. A perfect subset relationship would support the Bybit-feed hypothesis.

*Limits: Shark's `api-options`/`fawss-options` hosts were deliberately not contacted, so live Shark quotes, lot sizes and strike grids were not observed. Pi42's site returned 403/503 to the fetch tool for some pages, but the white-label and options pages downloaded with a browser user-agent. The Shark risk disclosure was scanned by keyword only.*
