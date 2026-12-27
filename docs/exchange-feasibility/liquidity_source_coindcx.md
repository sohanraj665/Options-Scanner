# CoinDCX options: where does the liquidity come from?

**Question:** Where does CoinDCX get liquidity for its INR-margined BTC, ETH and XAUT options (and SOL)?
**Accessed:** 25–26 Dec 2026 (all URLs and API calls).
**Labels:** **VERIFIED** = read in an official primary source or seen in a public API response. **REPORTED** = news or other secondary source. **INFERENCE** = my reasoning from the evidence.

---

## 1. Summary verdict

| Underlying | Most likely venue | Confidence | Basis |
|---|---|---|---|
| BTC | Third-party exchange(s). Bybit is the best fit; Deribit/Binance/OKX are not ruled out | **High** that orders go to a third-party exchange (official ToU). **Medium** that the venue is Bybit | ToU H.6, fee fingerprint, SOL+XAUT overlap |
| ETH | Same as BTC | Same as BTC | Same |
| XAUT | **Bybit** (the only checked venue that lists XAUT options *and* SOL options with multiple daily expiries) | **Medium–High** (inference; not stated anywhere) | API listings (Section 5). Delta India also lists XAUT but has no SOL options and only one daily and one weekly XAUT expiry |

**What changed from earlier findings:** CoinDCX's own Exchange Terms of Use now state outright that CoinDCX acts **as a broker for Options and fills them on third-party exchanges**. No official source names the exchange.

---

## 2. Official statements (VERIFIED)

### 2.1 Exchange Terms of Use, Part IV, section "H. OPTIONS" (effective 22 Sep 2026)
Source: https://coindcx.s3.amazonaws.com/static/documents/terms-of-use.pdf (linked from the support-site footer as "Terms & Conditions")

- **H.6:** "All orders placed through the Online Platforms will be subject to such order execution mechanisms as we, in our discretion, may choose and deploy. **You understand that we act as a broker on your behalf in connection with Options and place corresponding orders with third-party exchanges, which will be fulfilled on such third-party exchanges**, and you hereby authorise and instruct us to do so."
- **H.13:** "There is no guarantee of liquidity or of maintaining specific bid/ask spreads for any Options contracts. Market conditions may result in limited availability of counterparties, which could lead to delays in execution, partial fills, or outright rejection of your orders."
- **H.14:** "If due to market volatility, the collective margin of Users is less than required, we may suspend trading without any notice".
- **H.12:** "all contracts shall be subject to their respective expiry terms on a daily basis."
- **H.11:** "Options involve unlimited risk. Losses may exceed the margin blocked for a position…"
- The Futures section (I.4) uses the same broker/third-party wording, the same model CoinDesk describes for futures, where Binance is the main venue.
- Part IV §G.1 (Web3/trading of digital assets): "the Company merely offers a technology platform allowing you to trade with third parties on third party platforms, and the Company does not act as a counterparty to any trade".
- **No section names a liquidity partner, market maker, settlement index, expiry time or averaging window.**
- The Risk Disclosure PDF (https://coindcx.s3.amazonaws.com/static/documents/risk-disclosure.pdf) covers advisors and Earn only. It does not mention options.

### 2.2 Help-centre articles, category "Crypto Options"
Index: https://support.coindcx.com/categories/crypto-options/6a606f6d9e030c50a907f416

| Topic | Exact wording | URL |
|---|---|---|
| Underlyings | "You can now trade Options on Bitcoin (BTC), Ethereum (ETH), Solana (SOL) & Tether Gold (XAUT)" (updated ~4 months ago) | https://support.coindcx.com/articles/crypto-options/which-crypto-assets-are-available-for-options-trading/68fb27b73bd8773fb51e55e0 |
| Settlement | "All Options contracts are cash-settled in INR with no physical delivery, based on the final settlement price at expiry." | https://support.coindcx.com/articles/crypto-options/is-there-any-physical-delivery-of-the-asset/68fb27600f23d23d22d321ce |
| Margin | "You can trade in Options using INR Margin only." | https://support.coindcx.com/articles/crypto-options/which-margin-can-i-use-to-trade-in-options/68fb27ba3bd8773fb51e55f5 |
| Expiries | "Daily, Weekly, Monthly, Quarterly & Yearly expiries" | https://support.coindcx.com/articles/crypto-options/what-expiries-are-available-for-options-trading/68fb27a85b59c34a5c80cb87 |
| Trading fee | "A 0.01% Maker Fee and 0.01% Taker Fee are charged on all Options trades … refund … below 1 Million USDT" | https://support.coindcx.com/articles/crypto-options/what-are-the-charges-for-trading-in-options/68fb27bd8a5e2168365f3e9a |
| Delivery fee | "calculated on the notional value of your position (Quantity × Index Price) … BTC: 0.0127% ETH: 0.0127% SOL: 0.0169% The total Delivery Fee (including GST) is capped at a maximum of 12.5% of the premium traded value." | https://support.coindcx.com/articles/crypto-options/what-is-the-delivery-fee-charged-during-cash-settlement-at-expiry/68fb27abf2a88b1bd1e6539a |
| Liquidation fee | "0.1695% of the notional value of your position (Quantity × Index Price) … capped at a maximum of 4% of the premium traded value." | https://support.coindcx.com/articles/crypto-options/when-is-the-liquidation-clearance-fee-charged/68fb27a0f2a88b1bd1e65371 |
| Orders | "Market and Limit Orders are supported"; "only single-leg orders are supported" | …/what-order-types-can-i-use-while-placing-a-trade/68fb27c12444f66180187d77 ; …/can-i-place-advanced-trades-like-straddles-or-butterflies/68fb27c4cd43ca4ea7a2087f |

None of the 19 articles gives an expiry time, time zone, settlement index, averaging window, lot size, strike interval, counterparty, market maker or liquidity partner.

### 2.3 Blog and marketing pages
- Options landing page (https://coindcx.com/crypto-options-trading/) lists markets as "BTC • USDT", "ETH • USDT", "SOL • USDT" and promises "liquidity-focused design". It does not name a venue. Quoting in USDT matches USDT-quoted venues (Bybit, Binance), not Delta India (USD) or Deribit inverse (BTC/ETH).
- "₹0 brokerage" post, 10 Dec 2026 (https://coindcx.com/blog/announcements/crypto-options-trading-with-%E2%82%B90-brokerage-on-coindcx/): "Trading Fee = Minimum (Fee Rate × Index Price, Maximum Proportion × Option Price) × Quantity". The worked examples are priced in USDT, with quantities 0.5 BTC, 5 ETH and 0.01 BTC.
- XAUT launch post, 10 Dec 2026 (https://coindcx.com/blog/announcements/xaut-options-on-coindcx-trade-gold-with-zero-trading-fees/): "XAUT Options offer **multiple daily and weekly expiries**"; "Small XAUT Options lot sizes". No venue, lot size, expiry time or index is given.
- Expiry guide, 6 Jan 2026 (https://coindcx.com/blog/crypto-options-trading/crypto-options-expiry-time-in-india/) is generic: "Expiry timing is generally specified in … (UTC)"; the reference price is "usually derived from a recognised index or from the average price across multiple markets". It gives no CoinDCX-specific numbers.
- **Not found:** any official page with the expiry time, settlement index or averaging window. These are probably shown only inside the logged-in app's contract-info screen.

### 2.4 Oct 2026 Binance incident and options
- **No official notice or news report mentions options** being restricted. CoinDesk (link in brief) covers futures only; Deribit appears there only as a generic example of a global venue.
- BW Businessworld (https://www.businessworld.in/article/why-binance-s-6-3-bn-security-breach-matters-to-india-s-crypto-exchanges-631376) and Coingabbar (https://www.coingabbar.com/en/coindcx-futures-trading-resumes-binance-four-tokens-reduce-only) cover futures only. Futures resumed except SOPH, ERA, GTC and LA.
- **INFERENCE:** If options had also depended on Binance, a halt would probably have been reported or announced. The absence of any such report is weak evidence that options use a different venue. It does not prove it, since options volume is small and might not have drawn coverage.

---

## 3. Secondary reports (REPORTED)
- **CoinDCX OTC/sell-side sales doc** (unofficial Coda page with a CoinDCX staff contact, undated): https://docs.superhuman.com/@bhupendra-bule/coindcx-sell-side-offerings. It says "We stream order-books of multiple exchanges and place orders wherever we get the best price", "stream Binance's books for perpetuals", and names Binance, Bybit and OKX as offshore liquidity providers. **Options are not mentioned.**
- **July 2025:** Sumit Gupta announced that options were coming (reported via search snippets, e.g. https://tradersunion.com/news/market-voices/show/347836-coindcx-crypto-options; the page itself returned 403). No liquidity details.
- **Coinbase** invested at a $2.45B valuation (Oct 2025; https://www.theblock.co/post/374683/coinbase-invests-coindcx) and owns **Deribit** ("Deribit by Coinbase"). No source links CoinDCX options to Deribit. Deribit lists no XAUT options (Section 5), so it cannot be the XAUT source.
- 2021 OKEx partnership for futures (https://ffnews.com/newsarticle/coindcx-partners-with-global-cryptocurrency-exchange-okex-to-unveil-new-futures-product-dcxfutures/). This is historical and futures-only.
- **No founder post, press release or Ventures/B2B material that names an options venue or market maker was found.** The search covered Sumit Gupta, Neeraj Khandelwal, Coinbase and "liquidity services". The page https://coindcx.com/liquidity-services is client-rendered, and its content could not be read without running its JavaScript.

---

## 4. Spec fingerprint comparison

Venue data are from public APIs pulled 25–26 Dec 2026, except fee rows, which come from fee pages. CoinDCX data are from Section 2.

| Spec | CoinDCX | Bybit | Delta India | Delta Global | Deribit | Binance EO | OKX |
|---|---|---|---|---|---|---|---|
| Underlyings | BTC, ETH, SOL, **XAUT** | BTC, ETH, SOL, **XAUT** (+others) | BTC, ETH, **XAUT** (no SOL) | BTC, ETH | BTC, ETH inverse; BTC/ETH/SOL/HYPE/XRP/TRX/AVAX USDC | BTC, ETH, BNB, SOL, XRP, DOGE, **XAU**, XAG (+CL, BZ) | BTC, ETH, SOL, HYPE, **XAU** |
| Quote / settle | Shown in USDT; settles in INR | USDT / USDT | USD (INR margin) | USDT | BTC/ETH or USDC | USDT | USD (coin-margined XAU "UM") |
| Expiry time (UTC) | **Not published** | 08:00 (all, incl. XAUT) | 12:00; XAUT 16:00 | 12:00 | 08:00 | 08:00 (XAU 22:00) | 08:00 |
| BTC / ETH lot | Examples: 0.01 and 0.5 BTC, 5 ETH | 0.01 / 0.1 | 0.001 / 0.01 | 0.001 / 0.01 | 0.1 / 1 (inverse) | 0.01 / 0.01 | n/a |
| XAUT lot | "small" (not given) | 0.1 | 0.001 | none | none | XAU 0.01 (not XAUT) | XAU 0.01 mult (not XAUT) |
| XAUT expiries (25 Dec) | "multiple daily and weekly" | 3 daily, 3 weekly, 1 monthly | 26 Dec, 1 Jan only | — | — | XAU: 25 Dec, 1 Jan | XAU: 26–28 Dec, 1 Jan |
| Trading fee formula | min(rate×index, cap×premium)×qty; 0.01% | same; 0.02%/0.03%, cap 7% | % of notional, cap 3.5%/10% premium (page garbled) | — | similar (not re-verified) | — | — |
| **Delivery fee** | 0.0127% BTC/ETH, 0.0169% SOL, **+18% GST = 0.015% / 0.020%**; cap 12.5% | **0.015% BTC/ETH, 0.02% SOL**, cap **12.5%** | settlement = taker fee | — | not re-verified | — | — |
| **Liquidation fee** | 0.1695% **+GST = 0.200%**; cap 4% | **0.2%**, cap 7% | not shown | — | — | — | — |

Sources: Bybit fees https://www.bybit.com/en/help-center/article/Bybit-Option-Fees-Explained ; Delta India fees https://www.delta.exchange/fees ; APIs listed in Section 5.

**Fingerprint findings (INFERENCE):**
1. **Fee match.** CoinDCX's delivery fees, once 18% GST is added (0.0127%×1.18 = 0.0150%; 0.0169%×1.18 = 0.0199%; 0.1695%×1.18 = 0.2000%), match Bybit exactly: 0.015% for BTC/ETH, **0.02% for SOL** (Bybit's SOL-specific rate), the 12.5% cap, and the 0.2% liquidation fee. The 0.015% delivery rate and 12.5% cap are an industry convention that Deribit started. The **SOL 0.02% plus 0.2% liquidation** combination is Bybit's. Delta India charges taker fees at settlement instead, so its model differs.
2. **Underlying overlap.** CoinDCX's set {BTC, ETH, SOL, XAUT} is fully covered only by **Bybit**. Delta India has XAUT but no SOL. Deribit has SOL but no XAUT. Binance and OKX list XAU (a gold index), not XAUT.
3. **"Multiple daily" XAUT expiries.** Bybit has three daily XAUT expiries. Delta India has one.
4. **Quoting in USDT.** This matches Bybit and Binance, not Delta India (USD).
5. **Counter-signals and unknowns.** CoinDCX's 4% liquidation cap is not Bybit's 7%, so CoinDCX may set its own cap. CoinDCX advertises "Yearly" expiries; Bybit's furthest expiry is 24 Sep 2027, while Binance lists 31 Dec 2027. CoinDCX's expiry time, which would be decisive, could not be checked from public pages.

---

## 5. Which global venues list XAUT options (VERIFIED via public API, 25–26 Dec 2026)

| Venue | XAUT options? | Evidence |
|---|---|---|
| **Bybit** | **Yes**: 352 live contracts, USDT-settled, lot 0.1, 08:00 UTC, expiries 26/27/28 Dec, 1/8/15/29 Jan | `https://api.bytick.com/v5/market/instruments-info?category=option&baseCoin=XAUT&limit=1000` |
| **Delta Exchange India** | **Yes**: 40 contracts, lot 0.001, 16:00 UTC, expiries 26 Dec and 1 Jan | `https://api.india.delta.exchange/v2/products?contract_types=call_options,put_options&states=live&underlying_asset_symbols=XAUT` |
| Delta Exchange Global | No (BTC 255, ETH 52 only) | `https://api.delta.exchange/v2/products?contract_types=call_options,put_options&states=live` |
| Deribit | No (`currency=XAUT` → "invalid currency"; `PAXG` → empty; full list has none) | `https://www.deribit.com/api/v2/public/get_instruments?currency=any&kind=option` |
| OKX | No XAUT (`XAUT-USD` → "Index doesn't exist"). It lists **XAU-USD** options (138), a different underlying | `https://www.okx.com/api/v5/public/underlying?instType=OPTION` |
| Binance (EO) | No XAUT. It lists **XAUUSDT** options (48, 22:00 UTC) | `https://eapi.binance.com/eapi/v1/exchangeInfo` |

The brief's figure of 406 Bybit XAUT contracts was a different snapshot; the count changes as expiries roll.

---

## 6. Conclusion

**Proven (VERIFIED):**
- CoinDCX's ToU says it acts as a **broker** for Options and places "corresponding orders with third-party exchanges, which will be fulfilled on such third-party exchanges" (ToU H.6, effective 22 Sep 2026).
- CoinDCX options are INR-margined, cash-settled in INR, and use an index-price-based fee model.
- Delivery and liquidation fees, once GST is added, are numerically identical to Bybit's, including Bybit's SOL-specific delivery rate.
- Only Bybit and Delta India list XAUT options. Of those, only Bybit also lists SOL options.

**Not proven:**
- The name of the third-party exchange.
- Whether CoinDCX uses market makers, an internal book, or both on top of that venue.
- Expiry time and settlement index.
- Whether options were affected by the Oct 2026 Binance incident. Nothing was found either way.

**Inferred:** The options venue is most likely **Bybit** for XAUT and SOL, and probably for BTC and ETH too (medium confidence). Binance, which CoinDCX uses for futures, cannot be the XAUT source because it lists XAU, not XAUT, and it has no Bybit-style fee schedule match. Deribit, owned by CoinDCX investor Coinbase, cannot be the XAUT source either. A split model is possible (for example BTC/ETH on Deribit and XAUT on Bybit). The fee schedule being uniform across all assets argues against that.

---

## 7. How to confirm

**Questions for CoinDCX** (support chat / grievance desk / institutional team):
1. "Under ToU Part IV §H.6, which third-party exchange(s) fill BTC, ETH, SOL and XAUT options orders?"
2. "What is the expiry time (UTC/IST) and the settlement index for each underlying? Is it a 30-minute TWAP before expiry, as on Bybit/Deribit?"
3. "What are the lot size and strike step for XAUT, BTC and ETH options?"
4. "Is the option chain a mirror of an external order book, or does CoinDCX or a market maker quote it?"
5. "Were options affected by the 30 Oct 2026 liquidity-provider incident?"
6. "What is the XAUT delivery fee? Do daily options incur a delivery fee?" (Bybit charges none on daily options.)

**Empirical test the user can run manually (no API, no keys):**
1. In the CoinDCX app, open the contract info for one XAUT, one BTC and one ETH option. Note the **expiry time** (13:30 IST = 08:00 UTC points to Bybit; 17:30 IST = 12:00 UTC or 21:30 IST = 16:00 UTC for XAUT points to Delta India), the lot or minimum quantity (0.1 XAUT points to Bybit; 0.001 to Delta), and the strike list.
2. **Compare the strike grid.** For the nearest XAUT expiry, check whether CoinDCX's strikes match Bybit's set exactly (see the Bybit public page or the `api.bytick.com` URL above). Repeat against Delta India's 40 XAUT strikes.
3. **Compare quotes at the same moment.** Screenshot CoinDCX's bid/ask (convert INR to USDT at CoinDCX's displayed rate, or compare in USDT if shown) while loading `https://api.bytick.com/v5/market/tickers?category=option&baseCoin=XAUT`, which returns public bid1Price/ask1Price and IV. Do this for 10–20 strikes, 3 times a day, over 2–3 days. A consistent match after a fixed markup or rate conversion, and matching stale moments, would show which order book is being mirrored. Do the same with `https://api.india.delta.exchange/v2/tickers?contract_types=call_options,put_options&underlying_asset_symbols=XAUT` as a control.
4. **Check settlement.** After an expiry, compare CoinDCX's displayed settlement price with Bybit's delivery price and Delta India's settlement price for that expiry.
5. **Check listing timing.** Note when new strikes or expiries appear on CoinDCX. A lag of only seconds to minutes after the same strikes appear on Bybit strongly indicates a mirrored book.

*Limits: CoinDCX web pages returned 403 to the fetch tool but were downloaded with a standard browser user-agent. No CoinDCX API, authenticated endpoint or key was used. Deribit's fee page did not render, so Deribit fees were not re-verified.*
