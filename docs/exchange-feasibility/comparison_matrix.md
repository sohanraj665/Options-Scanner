# Exchange Feasibility – Comparison Matrix

Access date for all sources: **2026-12-23**. Rev 2: **Bybit replaces Shark Exchange** (user decision, 2026-12-23). The Shark report is kept for the record in [shark_exchange.md](shark_exchange.md).
Source URLs and the verification status of every claim are in the per-exchange reports:
[delta_exchange.md](delta_exchange.md) · [bybit.md](bybit.md) · [coinswitch.md](coinswitch.md) · [coindcx.md](coindcx.md)

How to read the matrix: **"Listed"** means the product can be traded on the exchange's app or website. **"API"** means its market data can be read through a documented API.

Legend: ✅ verified · ⚠️ partial / conditional · ❌ not available · ❓ not documented

## 1. Products

| # | Question | Delta Exchange (India) | Bybit | CoinSwitch | CoinDCX |
|---|---|---|---|---|---|
| 1 | BTC options | ✅ Listed and in API (610 products, 7 expiries to 26 Feb 2027) | ✅ Listed and in API (812 products, daily to 24 Sep 2027; 717 two-sided) | ✅ Listed / ⚠️ API only via private beta | ✅ Listed / ❌ not in API |
| 2 | ETH options | ✅ in API (289) | ✅ in API (638; 562 two-sided) | Same as BTC | Same as BTC |
| 3 | Gold-linked | ✅ XAUT options (3 short expiries) + XAUTUSD, PAXGUSD perps | ✅ **XAUT options (406, expiries to 29 Jan 2027)** + XAUTUSDT, PAXGUSDT, XAUUSDT, XAUTPERP perps | ⚠️ PAXG/USDT perp only | ✅ `B-XAU_USDT`, `B-PAXG_USDT` perps; XAUT options app-only |
| — | Settlement currency (options) | USD (INR deposits) | USDT (no USDC options listed any more) | ❓ INR vs USDT unclear | INR (app) |
| — | Options settlement time | 12:00 UTC (XAUT 16:00 UTC) | 08:00 UTC | ❓ | ❓ |

## 2. Market-data API capabilities

| # | Question | Delta Exchange | Bybit | CoinSwitch | CoinDCX |
|---|---|---|---|---|---|
| 4 | Instrument discovery | ✅ `/v2/products`, `/v2/tickers` (cursor paging) | ✅ `/v5/market/instruments-info` (≤1000/page, cursor), `/v5/market/option-base-coins` | ⚠️ signed; perps only documented | ✅ futures/spot only |
| 5 | Live order book | ✅ REST + WS | ✅ REST (docs say depth ≤25; 36 levels returned live) + WS | ⚠️ perps, signed | ✅ spot/perps only |
| 6 | WebSocket | ✅ native WS, public | ✅ `wss://stream.bybit.com/v5/public/option` (reachable); depth 25 @20 ms, depth 100 @100 ms, tickers @300 ms | ✅ Socket.IO (perps) | ✅ Socket.IO |
| 7 | Mark / index price | ✅ both + 30-min TWAP index | ✅ `markPrice`, `indexPrice`, `underlyingPrice`, `predictedDeliveryPrice` | ⚠️ perps only | ⚠️ mark only |
| 8 | IV & Greeks via API | ✅ bid/ask/mark IV, Δ Γ Θ ν ρ | ✅ bid/ask/mark IV, Δ Γ ν Θ (no rho) | ❌ | ❌ |
| 9 | Greeks direct vs computed | ✅ direct; ⚠️ model and units undocumented | ✅ direct; vega per 1% IV, theta per day (help centre); ⚠️ model undocumented | ❓ | ❓ |
| 10 | Contract fields | ✅ `contract_value`, `strike_price`, `settlement_time`, `contract_type` | ⚠️ `settleCoin`, `deliveryTime`, `optionsType`; **strike only inside the symbol name; no multiplier field** (lot BTC 0.01, ETH 0.1) | ❌ | ❌ |
| 11 | Rate limits | ✅ 20,000 per 5 min per IP (weight 3); WS 150 conn/5 min | ✅ 600 req per 5 s per IP (over → 403 + ≥10-min ban); WS 500 conn/5 min, 1000 conn per IP | ⚠️ 100/60 s per key | ⚠️ 16/s (FAQ) |
| 12 | Public data without auth | ✅ | ✅ | ❌ REST 401 | ✅ |
| 14 | Depth & sync rules | ✅ snapshot + 100 ms deltas, sequence numbers, checksum | ✅ snapshot + deltas; reset on snapshot or `u=1`; `seq` across depths; **no checksum**; REST and WS `u` are different counters | ⚠️ top-25 full snapshots | ⚠️ contradictory |
| — | Network reachability (user's ISP) | ✅ | ⚠️ `api.bybit.com` blocked; use documented `api.bytick.com`; WS `stream.bybit.com` OK | — | ✅ |

## 3. Fees, access and legal

| # | Question | Delta Exchange | Bybit | CoinSwitch | CoinDCX |
|---|---|---|---|---|---|
| 13 | Options fees | 0.01% of notional, cap 3.5% of premium, +18% GST | 0.02% maker / 0.03% taker × index, cap 7% of option price; delivery 0.015% (XAUT 0.02%), cap 12.5%, none on dailies; +18% GST for Indian users | ⚠️ 0.015–0.020%, basis unstated | 0.01%, effectively 0% to 1M USDT, +18% GST |
| 13 | Perp fees | 0.02% / 0.05% | 0.02% / 0.055% (⚠️) | ⚠️ per pair | 0.02% / 0.05% |
| 15 | India status | ✅ India entity, FIU-registered (REID VA00041101) | ⚠️ FIU-IND penalty ₹9.27 cr and URL blocking (Jan 2025); press says registered and restored by Sep 2025, **no official registration number found** | ⚠️ resident Indians, KYC, beta approval | ⚠️ KYC |
| — | Data-use terms | ❓ not reviewed | ❌ terms (UAE-entity version) ban scraping, commercial use and serving data to third parties | ❌ bans automated requests and commercial display without permission | ❌ API terms §2.3(c) ban third-party display |

## 4. Summary scorecard (options analytics)

| Exchange | Options in public API | IV/Greeks | No-auth | Overall |
|---|---|---|---|---|
| **Delta Exchange India** | ✅ | ✅ | ✅ | **Suitable** |
| **Bybit** | ✅ | ✅ | ✅ | **Suitable technically**; legal and access risk (India status, blocked domain, data terms) |
| CoinSwitch | ⚠️ gated beta | ❌ | ❌ | Not suitable now |
| CoinDCX | ❌ | ❌ | ✅ (perps) | Not suitable for options |

## 5. Delta ↔ Bybit cross-venue matching notes

Same-named expiries are **not identical contracts**:
- Settlement is 12:00 UTC on Delta vs 08:00 UTC on Bybit, a 4-hour gap. XAUT on Delta settles at 16:00 UTC.
- Delta settles in USD, Bybit in USDT. USDT/USD basis matters.
- Contract sizes differ: Delta BTC 0.001, ETH 0.01; Bybit BTC 0.01, ETH 0.1.
- Each venue uses its own settlement index.

Cross-venue "same strike, same date" arbitrage must model these differences explicitly.
