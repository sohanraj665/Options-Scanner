# Phase 1 – Feasibility Report & Recommendation (Rev 2)

**Scope:** analytics only, no order execution. **Assets:** BTC, ETH, gold-linked derivatives. **Access date:** 2026-12-23.
**Rev 2 change:** **Bybit replaces Shark Exchange** in the venue list (user decision, 2026-12-23). The Shark report is kept for the record.
Evidence: [comparison_matrix.md](comparison_matrix.md) and the per-exchange reports. Open items: [unresolved_questions.md](unresolved_questions.md).

## Key finding

Two venues expose BTC, ETH **and XAUT options** through documented public APIs with IV and Greeks: **Delta Exchange India** and **Bybit**. This makes **cross-venue options analytics feasible** (Delta ↔ Bybit), in addition to within-venue checks:
- put-call parity,
- box, vertical and calendar no-arbitrage bounds,
- IV-surface consistency,
- options against perps.

CoinSwitch and CoinDCX list options but do not expose them in a usable public API.

Caveat: Delta and Bybit contracts with the same expiry date are **not fungible**:
- Settlement is 12:00 UTC on Delta vs 08:00 UTC on Bybit.
- Delta settles in USD, Bybit in USDT.
- Contract sizes and settlement indices differ.

The engine must model these differences.

## A. BTC options arbitrage

| Exchange | Verdict | Notes |
|---|---|---|
| **Delta Exchange India** | ✅ Suitable | India-regulated (FIU REID VA00041101); WS with checksum |
| **Bybit** | ✅ Suitable technically, ⚠️ legal and access risk | Deepest book of the set (812 BTC options, to Sep 2027); public REST and WS; no checksum; `api.bybit.com` blocked on the user's network, so use `api.bytick.com` |
| CoinSwitch | ⏸ Deferred | Private beta, signed requests |
| CoinDCX | ❌ | No options in API |

## B. ETH options arbitrage

Same as A: **Delta India and Bybit**. Bybit has 638 ETH options vs Delta's 289.

## C. Gold derivatives analytics

| Exchange | Gold via API | Use |
|---|---|---|
| **Bybit** | **XAUT options (406, expiries to 29 Jan 2027)**; XAUTUSDT, PAXGUSDT, XAUUSDT, XAUTPERP perps | Best gold-options source; options ↔ perp analytics |
| Delta Exchange India | XAUT options (3 short expiries), XAUTUSD, PAXGUSD perps | Second XAUT options venue; cross-venue XAUT checks |
| CoinDCX | `B-XAU_USDT`, `B-PAXG_USDT` perps | Perp basis and funding |
| CoinSwitch | PAXG/USDT perp (signed) | Weak |

Bybit's XAUUSD CFD product is unavailable to Indian users and out of scope.

## D. Products requiring separate futures/perpetual logic

- Gold perps on all venues: XAUT, PAXG, XAU.
- BTC/ETH perps on CoinDCX and CoinSwitch (perp spreads, funding differentials).
- Delta and Bybit perps, also used inside the options engine as the hedge and forward leg.

## E. Exclusions (options analytics)

| Exchange | Status | Re-evaluation trigger |
|---|---|---|
| Shark Exchange | **Replaced by Bybit** | — |
| CoinDCX | Excluded from options; perps conditional on data-terms permission | Public options API or data licence |
| CoinSwitch | Excluded for now | Options beta approval, schema and permission |

## Options liquidity source of CoinSwitch and CoinDCX (added 2026-12-26)

Details: [liquidity_source_coinswitch.md](liquidity_source_coinswitch.md) · [liquidity_source_coindcx.md](liquidity_source_coindcx.md)

| Exchange | Legal text | Evidence pointing to Bybit | Confidence |
|---|---|---|---|
| CoinSwitch | Terms of Use: "aggregator" / "intermediary" of third-party crypto platforms, including F&O | Public options web-app code hard-codes `"BYBIT"`, uses `v1.o.bybit.public.*` streams and 08:00 UTC expiry; lot sizes match Bybit on 7 underlyings (incl. MNT, which only Bybit lists) | High (BTC/ETH), medium-high (XAUT). Strong evidence, no official statement |
| CoinDCX | Terms of Use H.6: acts as a "broker" and places options orders on "third-party exchanges" (unnamed) | GST-adjusted delivery fees equal Bybit's (incl. SOL-specific rate); Bybit is the only venue listing BTC/ETH/SOL/XAUT options | Medium (inference) |
| Shark Exchange (replaced; checked 2026-12-26, [details](liquidity_source_shark_exchange.md)) | Terms: may source liquidity from unnamed "third-party liquidity providers, market makers, exchanges"; Shark is counterparty to all trades | Pi42 white-label engine whose front-end uses Bybit's exact option data schema and symbol format via Shark's own servers; trading fees do **not** match Bybit (consistent with Shark pricing as counterparty). BTC/ETH only, no XAUT options | Pi42 engine: high. Bybit as price/hedge source: medium. Order routing to Bybit: unproven |

**Implications:**
- If confirmed, CoinSwitch and CoinDCX options are **not independent liquidity**. They are Bybit's book seen through an INR or broker layer, with each venue's fees, 18% GST and FX on top.
- Arbitrage "between" Bybit and these venues is then mostly a **fee/FX overlay**, not a separate price source.
- The Bybit adapter covers their underlying order book. Real app prices may still differ (markups, INR conversion). Verify manually before modelling.

## Risks to accept before Phase 2 (Bybit)

1. **India regulatory history:** FIU-IND penalty and URL blocking in Jan 2025. Press reports say it was restored by Sep 2025, but no official registration number was found.
2. **Network access:** the main API domain is blocked on the user's ISP, so we depend on the alternate domain `api.bytick.com`.
3. **Data terms:** Bybit's terms (UAE-entity version reviewed) ban scraping, commercial use and serving data to third parties. Personal analytics is lower risk; a multi-user or commercial product needs legal review or a licence.

## Recommended Phase 2 direction (pending approval)

1. Options engine: **Delta India and Bybit adapters**, WebSocket-first, behind a common exchange-adapter interface.
2. A normalisation layer:
   - parse strike from the Bybit symbol,
   - unify contract size, settlement time and settle currency,
   - recompute Greeks locally (Black-76) for cross-venue consistency.
3. Separate perp/basis module (Delta, Bybit, CoinDCX), including gold.
4. Send the P0 questions to CoinSwitch, CoinDCX and Bybit.

**No implementation has been started. Awaiting approval.**
