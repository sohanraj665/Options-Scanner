# CLAUDE.md

Guidance for Claude Code working in this repository.

## Product

This is an analytics-only crypto options arbitrage platform for BTC, ETH and XAUT. **Never add order execution, private endpoints or API-key handling.** Public market data only.

## Phase discipline

The project moves in user-approved phases:
1. Exchange feasibility research is done; see `docs/exchange-feasibility/`.
2. The foundation is in place.
3. Market data + analytics platform (requested by the user, modelled on their reference "Options Cross Scanner"): REST ingestion for both sources, cross scanner, strategy scanner, option chain/IV smile, synthetic forwards, fees & methodology. Built and running.

4. Paper trading (requested by the user): a virtual 5,000 USDT wallet for practising Cross Scanner pairs. Built.

5. Accounts, plans, payments, alerts (approved by the user): email + password login, Free / Pro / Elite plans, Razorpay billing, Telegram alerts. Built.

Do not start the next phase without explicit approval.

## Platform map

- Ingestion: `app/ingestion/service.py` polls REST every `SCAN_INTERVAL_SECONDS` (10 s), refreshes instruments every 600 s, runs `app.analytics.engine.run_scan` in a worker thread, persists snapshots to the hypertable every 60 s. `INGESTION_ENABLED=false` turns it off (tests do this).
- Analytics (pure): `options.py` (quote + model; Delta forward from put-call parity), `black76.py`, `fees.py`, `pricing.py` (legs, fees, LCM lot sizing), `cross.py`, `strategies.py`, `risk.py` (settlement-gap risk).
- `app/services/views.py` turns a snapshot plus the selected Indian venue into API view models; `app/api/market.py` only orchestrates.
- Persistence: `app/analytics/persistence.py` (pure episode tracker + Kaplan-Meier) is fed each scan by the ingestion service through `app/services/persistence.py`. "Live" uses the scanner's own numbers (`views.cross_row`) per venue. Ended episodes go to `opportunity_episodes`. Source failures and shutdowns close episodes as censored, never as "ended". The backend container must run uvicorn via `exec` so SIGTERM reaches it.
- Paper trading (simulated only, virtual 5,000 USDT):
  - The maths is in `app/analytics/paper.py`; `app/services/paper.py` holds accounts, fills from the server's own latest scan, mark-to-market and auto-settlement; routes are in `app/api/paper.py`.
  - Each anonymous account is a UUID kept in the browser's localStorage.
  - The wallet and all P&L are in USDT, with no INR conversion. Delta India's USD amounts count 1:1 as USDT (an assumption the UI states). Migration 0004 reset accounts to 5,000 USDT and cleared old INR trades.
  - Settlement: Delta legs use the official `settlement_price` from `/v2/products/{symbol}`; Bybit-backed legs use a 30-minute TWAP of the stored Bybit index.
  - Short-leg margin follows Bybit's published options IM formula (`app/analytics/margin.py`); for Delta India legs it is an assumption. CoinSwitch ETH short legs use max(that formula, 12.5% × index), observed in the CoinSwitch app (`NOTIONAL_FLOOR` in `margin.py`). Order tickets take quantity in each exchange's contracts (= lot step: CoinSwitch ETH 0.1, Delta ETH 0.01) and send underlying units to the API. Return % everywhere (scanner and paper) is on capital = premium + fees + short margin, never on premium alone.
  - Never let a client send prices.
  - Limit orders (`paper_orders`, migration 0006): a single-leg limit fills at once if the book covers it within the limit (taker fee); otherwise it is stored as `pending` with `reserved_usdt` (fill cost at the limit, taker fee, plus short margin) taken out of available. A `paper_match` loop (every 5 s) fills pending orders at exactly the limit with the maker fee when the live book reaches it, and expires them at contract expiry. Available = cash − margin − reserved. The account view also returns per-exchange summaries (`venues`).
  - All-in costs (`app/analytics/costs.py`): opening fees + closing fees (early-close fee or settlement fee) + slippage, per exchange → gross, net, net ROI. The scanner drawer walks both live books per size (`CrossDetail.costs`, ladder); paper trades store slippage per leg (`entry_slippage_usd` / `exit_slippage_usd`, migration 0007) and return `costs` (closed) or `costs_if_closed_now` / `costs_if_held` (open), plus `stats.costs_closed`.
  - Leverage on sells (`short_leverage` in `margin.py`, migration 0008): position value = index × qty; the exchange margin formula is the minimum, so max leverage = position value ÷ minimum margin; a chosen leverage L posts max(position value ÷ L, minimum) (above the max it is capped with a warning). The preview returns position value, margin, max/effective leverage, the underlying price at expiry where the loss equals the margin, and max loss (puts; calls unlimited). Leverage is stored on the leg and on pending orders.
  - Two kinds of paper trade (`paper_trades.kind`): `pair` (Cross Scanner pair, top-of-book fills from the scan) and `single` (one leg on one venue, filled by walking that venue's live order book; closing walks the opposite side). One shared USDT wallet funds both.
- Accounts and plans (Phase 5):
  - Login is email + password (`app/core/security.py`: scrypt, sha256 session-token hashes); the session is the httpOnly cookie `aip_session` (`app/api/deps.py`, `app/services/auth.py`). Frontend fetches use `credentials: "include"`.
  - Plans live in `app/core/plans.py`. Free = scanners delayed `FREE_DELAY_S` (from `IngestionService.history`) + BTC only; Pro = live, every asset, order books/single-leg paper orders/costs; Elite = Pro + alerts. With `PLANS_ENFORCED=false` visitors get Pro and signed-in users Elite. A 402 `upgrade_required:<plan>: ...` is what the frontend turns into an upgrade notice.
  - Billing (`app/services/billing.py`): Razorpay orders server to server, Checkout in the browser, activation through `/verify` (HMAC of `order|payment` with the key secret) or the webhook (HMAC of the raw body), idempotent; a period is 30/365 days and stacks after the current one. Prices in paise.
  - Alerts (`app/analytics/alerts.py` pure, `app/services/alerts.py`): rules match the scanner's own `cross_view` rows after each scan (cooldown per rule+pair+direction, max 3 per rule per scan), stored as `alert_events` and sent by the Telegram bot (`app/services/telegram.py`, long polling, `/start <code>` links a chat).
  - Razorpay and Telegram secrets are site billing/notification credentials from env, never exchange keys; nothing here places orders.
- Live order books: `app/services/orderbook.py` fetches public depth on demand for instruments the ingestion service already knows, shared between viewers through a ~1.5 s cache (`ORDERBOOK_CACHE_SECONDS`); maths in `app/analytics/orderbook.py` (ladder, spread, depth, imbalance, VWAP walk); routes in `app/api/orderbook.py`.
- Frontend pages: `/` dashboard, `/scanner`, `/persistence`, `/trade` (order books + single-leg paper orders), `/paper`, `/strategies`, `/chain`, `/forwards`, `/pricing`, `/alerts`, `/account`, `/login`, `/signup`, `/guide`, `/methodology`. Plain-language help: every page has a `PageHeader` help panel, column headers use `Th`/`InfoTip` fed by `lib/glossary.ts`, and errors go through `lib/friendly-error.ts`. Brand violet (`--brand`) is for UI chrome only, never for chart series. The venue selector (CoinSwitch / Shark / CoinDCX) is global (`components/venue-context.tsx`).
- Chart colours follow the data-viz reference palette (dark steps): Delta = `#338ced`, Bybit-backed venue = `#e76624`. Keep that mapping on every chart.

- Render: `render.yaml` + `Dockerfile.render` builds one service in which FastAPI serves the static export (`FRONTEND_DIR`, mounted last) next to the API; `SNAPSHOT_RETENTION_HOURS` prunes snapshots on small databases; `DATABASE_URL` in `postgres://` form is normalised to asyncpg.
- Deployment: website on Netlify as a static export (`STATIC_EXPORT=1` turns off cacheComponents; `frontend/scripts/write-redirects.mjs` writes `_redirects` proxying `/api/*` and `/health/*` to `BACKEND_ORIGIN`); backend + db + redis on a server via `docker-compose.prod.yml` (see `docs/DEPLOY.md`). The public API is rate limited per client (`app/core/ratelimit.py`).

## Data sources vs venues (important)

- Data is collected **only** from `bybit` and `delta_india`. See `DataSource` in `backend/app/venues/registry.py`.
- The UI shows Indian venue names: CoinSwitch, Shark Exchange and CoinDCX map to Bybit data; Delta Exchange India maps to its own data.
- CoinSwitch is the primary display venue for Bybit (highest evidence confidence).
- Always expose `data_source` and `source_confidence` alongside a proxied venue. Never present Bybit prices as first-party quotes of another app.
- User-facing text (UI, API labels/notes, alerts) never names Bybit (user request, 2026-12-29): say "CoinSwitch / Shark / CoinDCX" or the selected venue, and describe the data as their "shared options order book" with its confidence label and a note that the apps' own prices may differ. Internal identifiers (`DataSource.BYBIT`, the `bybit` API values, the adapter, code comments) stay as they are.
- Venue fees + 18% GST are modelled in `app/analytics/fees.py`; profiles marked `verified=False` contain assumptions and the UI says so. Scanners and paper trading work in USD/USDT; there is no INR conversion anywhere.
- Instruments belong to the data source, not the venue (`instruments.data_source`).

## Architecture rules

- Modular monolith. Each adapter under `backend/app/adapters/<source>/` is independent: adapters never import each other or `app.analytics`.
- `app/ingestion` (fetch, persist, publish) is separate from `app/analytics` (pure calculations, no I/O).
- API routes in `app/api` only orchestrate. Calculations live in `app/analytics`; probes live in `app/db`.
- Strongly typed Pydantic schemas at every boundary (`app/schemas`, `app/adapters/base.py`).
- Use `Decimal` for prices, sizes and fees; `NUMERIC(28,12)` in the DB. Parse exchange strings with `app.analytics.money.to_decimal`. No floats for money. Exchange-published IV/greeks are stored as Decimal; our own Black-76 IV, greeks and gap risk are float model outputs and never feed back into money.
- Every edge uses executable prices (buy at ask, sell at bid), never mid or mark.
- Use timezone-aware UTC (`app.core.timeutil`); `TIMESTAMPTZ` in the DB.
- Use structured logging via `app.core.logging.get_logger`, with key-value events and no f-string messages.
- Config comes from env via `app.core.config.Settings`. Secrets are never in code; `.env` is git-ignored.

## Exchange facts to remember

- `api.bybit.com` is blocked on the user's network. Use `https://api.bytick.com` (REST); `wss://stream.bybit.com/v5/public/option` works.
- Bybit options settle 08:00 UTC in USDT; Delta India settles 12:00 UTC (XAUT 16:00) in USD. Contract sizes differ, so same-date contracts are not fungible.
- Bybit options have no strike field; parse it from the symbol, e.g. `BTC-29JAN27-48000-C-USDT`.
- Delta ticker sizes are in contracts: multiply by `contract_value` (BTC 0.001, ETH 0.01, XAUT 0.001). Bybit sizes are already in underlying units.
- Delta tickers carry no expiry (join to `/v2/products` → `settlement_time`) and no per-expiry forward (use put-call parity). Delta sends junk IVs like 0.01 on deep ITM strikes; drop IV < 0.02.
- Same-date cross-venue pairs settle hours apart, so they carry settlement-gap risk: always show it. Positive-gross boxes are mostly the funding rate, so show their implied yield. Compare calendars on time value, not raw price.

## Commands

```bash
docker compose up -d db redis          # services
cd backend && uv sync && uv run alembic upgrade head
uv run uvicorn app.main:app --reload
uv run pytest                          # unit
RUN_INTEGRATION=1 uv run pytest        # integration (db + redis + migrations)
uv run ruff check .
uv run alembic revision --autogenerate -m "..."   # new migration; review before committing
cd frontend && npm run dev | npm run lint | npm run typecheck | npm run build
```

## Testing expectations

- Every analytics function gets unit tests with exact `Decimal` expectations.
- Unit tests must not need network, DB or Redis. Anything that does is marked `integration`.
