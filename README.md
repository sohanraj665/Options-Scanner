# Crypto Arbitrage Intelligence Platform

An analytics-only platform for crypto options arbitrage on BTC, ETH and XAUT (gold). **No order execution and no exchange API keys.** It reads public market data only.

> Status: **Phase 3 – live analytics platform.** Both data sources are ingested every 10 s and the platform shows every calculation behind each number.

## What the platform shows

| Page | What it does |
|---|---|
| **Dashboard** `/` | Live KPIs, feed health per source, top cross-venue edges and strategy violations after fees, infrastructure status |
| **Cross Scanner** `/scanner` | Delta Exchange India vs the selected Indian venue for every matching contract, in both directions. Columns: executable bid/ask with size, Diff $ / %, fees (trading + estimated settlement, incl. GST), **net**, max executable qty (common lot step), net at qty, Black-76 IV on both venues, settlement-gap risk, edge/risk, flags. Filters, sort, pause and a refresh countdown. Click a row for the **step-by-step calculation**, per-leg fee breakdown, live order books, profit ladder and Diff $ history |
| **Persistence** `/persistence` | How long each cross-venue edge stays tradable after fees: survival curve (Kaplan-Meier, censoring-aware), duration histogram, share lasting longer than 10 s / 1 min / 5 min, breakdown by asset and edge size, live and recently ended opportunities, and a plain-language verdict on whether alert-based trading can work. The Cross Scanner also shows a "Live for" age per row |
| **Order Book & Trade** `/trade` | Live order books for one option on Delta Exchange India and the selected Bybit-backed venue, side by side, refreshed every 2 s: every bid/ask level with cumulative size and value, best bid/ask, spread (and % of mid), depth per side, imbalance and lot size. Each exchange has its own **paper order ticket**: buy or sell one option on that exchange alone (e.g. short on Delta, long on CoinSwitch as two separate trades). Market orders fill by walking the live book (volume-weighted price, slippage shown). **Limit orders** take your own price: they fill now if the book allows (never worse than the limit, taker fee), otherwise they wait as pending orders with their capital reserved and fill at the limit (maker fee) once the market reaches it; cancel any time, and unfilled orders expire with the contract. When selling you can pick **leverage** (1x–20x or the maximum the exchange margin allows) and see the position value, required margin, the price at which a loss would use up the margin, and the max loss before placing it. Every trade and every scanner opportunity shows its **all-in costs**: opening fees, closing fees and slippage on both exchanges, gross → net P&L and net ROI. The Paper Trading page tracks each exchange separately (positions, long/short qty, margin, unrealised/realised P&L, fees, pending orders, reserved USDT). Books are fetched on demand from public endpoints and shared through a ~1.5 s cache. **Simulated only** |
| **Paper Trading** `/paper` | Practise Cross Scanner pairs with a **virtual 5,000 USDT wallet** per browser (no login). "Place paper trade" in a scanner row's detail opens both legs at the live best bid/ask, with venue fees + GST. Everything is in USDT: Bybit-backed legs are USDT-settled and Delta India's USD amounts count 1:1 (an assumption). Short legs block margin by Bybit's published short-option formula (deeper OTM = less margin; Delta India publishes none, so the same rule is assumed there). Each trade shows the capital needed, the expected profit and return %, days to expiry and the annualised return. Close at any time at executable prices, or let each leg settle automatically at its own expiry. Shows realised and mark-to-market P&L in USDT, return % on the capital tied up, and how much of the scanner's promised edge was actually captured. **Simulated only: no order is ever sent** |
| **Strategy Scanner** `/strategies` | No-arbitrage bound violations on executable prices: vertical monotonicity / width bound, butterfly convexity, box long/short (with implied yield), calendar (time value, soft), cross-venue synthetic forward. Fees for every leg |
| **Option Chain** `/chain` | Calls/puts with model IV (exchange IV alongside), delta, vega, theta, plus an IV smile comparing both venues |
| **Synthetic Forwards** `/forwards` | Put-call-parity forwards per expiry, basis and annualized basis term structure, cross-venue forward edge |
| **Plans & Pricing** `/pricing` | Free (scanners delayed 60 s, BTC only, paper trading), Pro (live scanners, every asset, order books, all-in costs) and Elite (Pro + Telegram alerts), monthly or yearly (a year costs 10 months). Paid in INR through **Razorpay Checkout**; each payment buys a fixed 30/365-day period, no auto-renewal. Payments buy access to this analytics site only |
| **Alerts** `/alerts` | Elite: rules on Cross Scanner rows (exchange pair, asset, calls/puts, minimum return on capital, net at size, size, how long live, days to expiry, cooldown). Checked after every scan; matches go to a linked **Telegram** chat and to an in-app history |
| **Account** `/account`, `/login`, `/signup` | Email + password login (scrypt hash, httpOnly session cookie), plan and billing history, password change. A browser's paper wallet moves to the account on signup |
| **Guide** `/guide` | Four-step start, an annotated scanner row, why a gap is not guaranteed profit, full glossary |
| **Fees & Methodology** `/methodology` | Fee profiles (verified vs assumed), every formula, flag glossary, venue/data-source mapping |

Key modelling choices:
- Prices are always executable: buy at ask, sell at bid.
- Bybit settles 08:00 UTC and Delta 12:00 UTC (XAUT 16:00 UTC). Same-date pairs carry **settlement-gap risk** = |Δ| × spot × IV × √(gap/8760), and the platform shows it next to the edge.
- Delta publishes no per-expiry forward, so its forward comes from put-call parity.
- Settlement fees are estimated from intrinsic value at today's forward.
- Paper trades settle on Delta's official settlement price. For Bybit-backed legs they use a 30-minute average of the stored Bybit index, as an estimate.

## Data sources vs. displayed venues

Phase 1 research is in [`docs/exchange-feasibility/`](docs/exchange-feasibility/final_recommendation.md). It found that only two venues expose usable public options APIs: **Bybit** and **Delta Exchange India**.

Market data is collected only from those two **data sources**. The UI shows Indian **venues**, as defined in [`backend/app/venues/registry.py`](backend/app/venues/registry.py):

| Venue shown | Data source | Evidence confidence | Option underlyings |
|---|---|---|---|
| Delta Exchange India | Delta Exchange India | direct (own API) | BTC, ETH, XAUT |
| CoinSwitch (primary for Bybit) | Bybit | high | BTC, ETH, XAUT |
| Shark Exchange | Bybit | medium | BTC, ETH |
| CoinDCX | Bybit | medium | BTC, ETH, XAUT |

Every proxied venue is labelled with its real data source and confidence. Bybit prices are therefore never presented as first-party quotes from those apps. Each venue's trading/delivery fees and 18% GST are applied per leg (`backend/app/analytics/fees.py`). Profiles not confirmed from official sources are marked **assumed** in the UI. The scanners and Paper Trading all work in USD/USDT; there is no INR conversion (Delta India's USD is treated as 1 USDT).

## Stack

| Layer | Tech |
|---|---|
| Frontend | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TradingView Lightweight Charts, Plotly |
| Backend | Python 3.12+, FastAPI, Pydantic v2, asyncio, SQLAlchemy 2 (async), Alembic, NumPy, SciPy, structlog |
| Data | PostgreSQL 16 + TimescaleDB, Redis 7 |
| Tooling | Docker Compose, uv, Pytest, Ruff, GitHub Actions |

## Repository layout

```
backend/
  app/
    core/        config (env-based settings), structured logging, UTC helpers
    db/          async engine/session, Redis client, health probes, declarative base
    models/      SQLAlchemy models: venues, instruments, market_snapshots (hypertable), opportunity_episodes,
                 paper_accounts / paper_trades / paper_legs
    schemas/     Pydantic API schemas
    api/         FastAPI routes (health, venues, market/scanner/chain/fees/history). Routes only orchestrate.
    venues/      venue registry (data source -> displayed venue) and DB sync
    adapters/    public REST adapters: base contract, bybit/, delta_india/ (parse.py = pure parsers)
    ingestion/   polling service, snapshot persistence (separate from analytics)
    analytics/   pure calculations: options (quotes + Black-76 model), fees, pricing, cross, strategies, risk,
                 persistence (episode tracker + Kaplan-Meier), paper (simulated fills), engine
    services/    snapshot -> API view models for the selected Indian venue; persistence episodes load/save;
                 paper trading (accounts, simulated fills, auto-settlement)
  alembic/       migrations
  tests/         unit + integration tests
frontend/        Next.js platform: dashboard, cross scanner, persistence, paper trading, strategies, chain, forwards, methodology
docs/            Phase 1 exchange feasibility research
docker-compose.yml, .env.example, .github/workflows/ci.yml
```

## Setup

### Prerequisites

| To do this | You need |
|---|---|
| Run the platform (Docker, option A) | [Git](https://git-scm.com/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/), running |
| Develop or run the apps locally (option B), run tests | also Python 3.12+ with [uv](https://docs.astral.sh/uv/) and Node.js 22+ |

No exchange account or API key is needed. The platform reads public market data only.

### 1. Clone

```bash
git clone https://github.com/sohanraj665/Options-Scanner.git
cd Options-Scanner
```

### 2. Create `.env`

```bash
cp .env.example .env                 # bash / Git Bash
Copy-Item .env.example .env          # PowerShell
```

Open `.env` and set your own `POSTGRES_PASSWORD`. Use the same password in the host-side `DATABASE_URL`:

```dotenv
POSTGRES_PASSWORD=my-local-password
DATABASE_URL=postgresql+asyncpg://arb:my-local-password@127.0.0.1:5432/arb
```

`.env` is git-ignored. Never commit it. Under Docker, the backend builds its own database URL from `POSTGRES_*`, so the host-side `DATABASE_URL` matters only for option B and for tests.

### 3A. Run everything in Docker (recommended)

```bash
docker compose up -d --build
docker compose ps                    # wait until db, redis and backend show "healthy"
```

The first build takes a few minutes. The backend runs `alembic upgrade head` on every start, so the database schema is created automatically.

| Service | URL |
|---|---|
| Platform (frontend) | http://localhost:3000 |
| Backend API docs | http://localhost:8000/docs |
| Liveness / readiness | http://localhost:8000/health/live · http://localhost:8000/health/ready |

**Check that it works:**
- `/health/ready` reports the database and Redis as ok.
- Within about 20 s the dashboard shows both feeds (Bybit, Delta India) as healthy, and the Cross Scanner fills with rows.
- The Persistence page needs a few minutes of scans before its numbers mean anything. It improves as history builds up.

### 3B. Or run the apps locally (DB and Redis in Docker)

Use this for development (hot reload).

```bash
docker compose up -d db redis

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload          # http://localhost:8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                                    # http://localhost:3000
```

### Everyday commands

```bash
docker compose ps                    # status
docker compose logs -f backend       # follow backend logs
docker compose stop                  # stop; data is kept
docker compose up -d                 # start again
docker compose down -v               # remove containers AND all stored data (snapshots, episodes)
```

To update to the latest code:

```bash
git pull
docker compose up -d --build         # migrations run automatically
```

Stop the backend with `docker compose stop`, not by killing it. A clean stop lets it record open persistence episodes as "shutdown" (censored) rather than losing them.

### Troubleshooting

| Problem | Fix |
|---|---|
| `POSTGRES_PASSWORD: set in .env` error | `.env` is missing or a `POSTGRES_*` value is empty. Do step 2 |
| `port is already allocated` | Another app uses that port. See [Port conflicts](#port-conflicts) |
| Bybit feed down, Delta works | `api.bybit.com` is blocked on some Indian ISPs. Keep `BYBIT_REST_BASE_URL=https://api.bytick.com` (the default). See [Network note](#network-note-india) |
| Frontend loads but shows no data | Check http://localhost:8000/health/ready and `docker compose logs backend`. If you changed `NEXT_PUBLIC_API_BASE_URL`, rebuild the frontend with `docker compose up -d --build frontend`, because the value is baked in at build time |
| Changed `POSTGRES_PASSWORD` after the first run | The database keeps its original password. Either change it back, or reset the database with `docker compose down -v` (this deletes stored data) |

### Tests

```bash
cd backend
uv run pytest                                  # unit tests (no services needed)
RUN_INTEGRATION=1 uv run pytest                # + integration tests (needs db, redis, migrations)
uv run ruff check .

cd ../frontend
npm run lint && npm run typecheck && npm run build
```

On PowerShell use `$env:RUN_INTEGRATION=1; uv run pytest`.

## Deployment

Render (one click): `render.yaml` deploys the API and the website as one service with Postgres and Key Value. Alternative free setup: the website on Netlify (`netlify.toml`) and the backend, database and Redis on an always-on server (`docker-compose.prod.yml`, `deploy/server-setup.sh`). Step by step: [docs/DEPLOY.md](docs/DEPLOY.md).

## Port conflicts

All ports are bound to `127.0.0.1` only. If 5432 or 6379 is already used by another project, set `POSTGRES_PORT` / `REDIS_PORT` in `.env` and update the host-side `DATABASE_URL` / `REDIS_URL` to match, for example `55440` and `56390`. The same applies to `BACKEND_PORT` (8000) and `FRONTEND_PORT` (3000). If you change `BACKEND_PORT`, also set `NEXT_PUBLIC_API_BASE_URL` and add the frontend origin to `CORS_ORIGINS` if the frontend port changes. Use `127.0.0.1` rather than `localhost` in those URLs: on Windows, `localhost` tries IPv6 first and adds about 2 s per connection.

## Network note (India)

`api.bybit.com` is blocked on some Indian ISPs. The default `BYBIT_REST_BASE_URL` is Bybit's documented alternative domain `https://api.bytick.com`.

## Conventions

- Money and sizes: `Decimal` in Python and `NUMERIC(28,12)` in the database. Never float. Our own Black-76 IV/greeks are float model outputs and never feed back into money.
- Ingestion settings (env): `INGESTION_ENABLED`, `UNDERLYINGS`, `SCAN_INTERVAL_SECONDS` (10), `INSTRUMENT_REFRESH_SECONDS` (600), `PERSIST_INTERVAL_SECONDS` (60), `STALE_QUOTE_SECONDS` (60).
- Paper trading settings (env): `PAPER_ENABLED`, `PAPER_STARTING_USDT` (5000), `SETTLE_CHECK_SECONDS` (60).
- Time: timezone-aware UTC everywhere, `TIMESTAMPTZ` in the database.
- Secrets: only in `.env`. It is git-ignored and has no defaults in code.
- Logs: structured JSON (`LOG_JSON=false` for console format).
