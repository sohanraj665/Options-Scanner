# Deploying

Two supported setups:

- **Option A: Render.** One click from `render.yaml`, everything on Render, one URL.
- **Option B: Netlify + an always-on server.** The website on Netlify, the backend on a
  free Oracle Cloud VM (or any Ubuntu VPS).

## Option A: Render (Blueprint)

`render.yaml` creates three resources in the **Frankfurt** region:

| Resource | Plan | What it is |
|---|---|---|
| `options-scanner` web service | free | `Dockerfile.render`: the API **and** the website's static export, served from one URL. No proxy or CORS is needed |
| `options-scanner-db` | free | PostgreSQL 16 (plain Postgres; the TimescaleDB step is skipped automatically) |
| `options-scanner-redis` | free | Key Value (Redis), reachable only inside the account |

The region is Frankfurt because Bybit refuses traffic from the US and Singapore, Render's
other regions. The region cannot be changed after creation.

### Steps

1. dashboard.render.com → sign in with GitHub.
2. **New → Blueprint** → choose the `Options-Scanner` repo → **Apply**.
3. Wait for the first build (about 5–10 minutes). The site is
   `https://options-scanner-xxxx.onrender.com`.
4. Check it: `/health/ready` returns `"status": "ok"`, and the dashboard's feed chips turn green.

Every push to `main` redeploys automatically.

### Free-plan limits (read before relying on it)

| Limit | Effect | What to do |
|---|---|---|
| The free web service **sleeps after 15 min without visitors**; waking takes about 1 min | No scanning or persistence data while asleep; paper trades settle late | Free uptime monitor (e.g. UptimeRobot) calling `/health/live` every 5 min, or upgrade the service to Starter ($7/month) |
| Free Postgres **expires 30 days** after creation | Database deleted unless upgraded | Upgrade (Basic, about $6/month), or create a free Neon database and set `DATABASE_URL` to it |
| 1 GB database | Snapshots alone would fill it in about a day | `SNAPSHOT_RETENTION_HOURS=6` keeps only the last 6 h (about 220 MB) |
| 0.1 CPU, 512 MB RAM | One scan takes about 0.6 s of a full core | `SCAN_INTERVAL_SECONDS=20` |
| Free Key Value is not persistent | Redis holds nothing that must survive a restart | none |

If the Bybit feed shows errors after deploying (dashboard → System status), Bybit is refusing
Render's IP range. Use Option B with an India region.

## Option B: Netlify + an always-on server

The platform has two halves:

| Part | What it does | Where it runs |
|---|---|---|
| Website (`frontend/`) | Pages, charts, paper-trading UI | **Netlify** (free) |
| Backend + TimescaleDB + Redis | Polls Bybit and Delta every 10 s, runs the scanner, stores history and paper accounts | **An always-on Linux server** |

Netlify cannot run the backend: it only hosts websites and short-lived functions, while the
backend must run 24x7 and needs a database. The free option for the server is
**Oracle Cloud Always Free** (an Ampere ARM VM with up to 4 cores / 24 GB RAM, free for good;
sign-up verifies a card but does not charge it). Any Ubuntu VPS works the same way.

```
Browser ──HTTPS──> Netlify (static website) ──/api/*, /health/* (_redirects proxy)──> http://<server-ip>:8000 (backend)
```

The browser only talks to the Netlify site, so the site stays HTTPS without a domain or a
certificate on the server.

### 1. Create the server (Oracle Cloud Always Free)

1. Sign up at cloud.oracle.com. As **home region** pick **India West (Mumbai)** or **India
   South (Hyderabad)**: Bybit refuses some regions (e.g. the US), and the home region cannot
   be changed later.
2. Compute → Instances → **Create instance**.
   - Image: **Canonical Ubuntu 24.04**.
   - Shape: **Ampere VM.Standard.A1.Flex**, 2 OCPU / 12 GB RAM (inside the free limits).
     If Ampere capacity is unavailable, retry later or use **VM.Standard.E2.1.Micro**
     (1 GB RAM: works, but slow to build).
   - Download the SSH key it offers.
3. Open port 8000 in Oracle's network: Instance → Subnet → Security List → **Add Ingress
   Rule**: source `0.0.0.0/0`, TCP, destination port `8000`.
4. Note the instance's **public IP**.

### 2. Start the backend on the server

```bash
ssh -i <key-file> ubuntu@<server-ip>
git clone https://github.com/sohanraj665/Options-Scanner.git
cd Options-Scanner
bash deploy/server-setup.sh
```

The script installs Docker, opens port 8000 in the server's own firewall, writes `.env` with
a random database password (never committed), and starts db, redis and backend with
`docker-compose.prod.yml`. When it finishes it prints the `BACKEND_ORIGIN` to use.

Check from your laptop: `http://<server-ip>:8000/health/ready` should return `"status": "ok"`.

### 3. Deploy the website on Netlify

1. app.netlify.com → **Add new site → Import an existing project → GitHub** →
   `Options-Scanner`. Leave the build settings empty: the repo's `netlify.toml` sets base
   `frontend`, a static export into `out/` and Node 22. If you typed values in the UI
   (base directory, publish directory, build command), clear them; wrong values there are
   the usual cause of Netlify's "Page not found".
2. Site configuration → **Environment variables** → add
   `BACKEND_ORIGIN` = `http://<server-ip>:8000` (no trailing slash).
3. **Deploy**. The site appears at `https://<name>.netlify.app`. Rename it under
   Site configuration → Change site name.

`BACKEND_ORIGIN` is read at build time to write `_redirects` (the `/api` proxy). Without it
the site still deploys, and the pages say "Live data is not connected yet" until you set it. After changing it, use **Deploys → Trigger
deploy → Clear cache and deploy site**.

If Netlify asks for a login when you open the site, turn off **Site configuration →
Access & security → Visitor access** (password / team-only protection).

## Accounts, payments and alerts (Phase 5)

Set these on Render (Environment) or in the server's `.env`. They are secrets: never commit them.

| Variable | What to put |
|---|---|
| `COOKIE_SECURE` | `true` on HTTPS (already in `render.yaml`) |
| `ADMIN_EMAILS` | your email, e.g. `you@example.com` (comma list allowed). Admins can grant plans with `POST /api/v1/billing/grant` |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay dashboard → Account & Settings → API keys. Start with **test mode** keys |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay → Webhooks → add `https://<your-site>/api/v1/billing/webhook`, events `payment.captured` and `order.paid`, and choose a secret |
| `TELEGRAM_BOT_TOKEN` | Create a bot with @BotFather (`/newbot`) and paste its token |
| `PUBLIC_SITE_URL` | `https://<your-site>`, used for links inside alerts |
| `PLANS_ENFORCED` | keep `false` until payments work end to end, then `true` |

Notes:
- Payments without keys are simply switched off (the pricing page says so).
- The Telegram bot uses long polling (`getUpdates`), so run **one** backend instance and do not set a webhook on the bot.
- Live payments need Razorpay account activation (KYC, website with terms, privacy, refund and contact pages).

## Updating

- Website: every push to `main` redeploys on Netlify automatically.
- Backend: on the server run
  ```bash
  cd Options-Scanner && git pull
  sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
  ```
  Migrations run on start.

## Operations

| Task | Command (on the server, in `Options-Scanner/`) |
|---|---|
| Status | `sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml ps` |
| Logs | `sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f backend` |
| Restart | `sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml restart backend` |
| DB backup | `sudo docker compose exec db pg_dump -U arb arb \| gzip > backup-$(date +%F).sql.gz` |

All containers restart by themselves after a crash or a server reboot.

## Public-site safeguards

- Request limits per visitor (`app/core/ratelimit.py`): 1200 reads/min, 120 POSTs/min,
  20 new paper accounts/hour, and 1000 new paper accounts/hour across all visitors. The
  pages wait and retry by themselves when they get a 429.
  The visitor is identified by the proxy's client-IP header (`CF-Connecting-IP`,
  `X-Nf-Client-Connection-Ip`, ...) or else the first `X-Forwarded-For` hop (`TRUST_PROXY_HEADERS=true`),
  so a client that calls the server directly can spoof it. The site-wide cap still
  bounds the damage.
- The database and Redis are not reachable from outside the server.
- No API keys exist anywhere: the backend reads public market data only and never
  places orders.
- The sidebar says the platform is analytics only and not investment advice.

## Limits of the free setup

- The backend is plain HTTP on port 8000. Visitors never see it (Netlify proxies it),
  but traffic between Netlify and the server is unencrypted. It is public market data and
  anonymous paper accounts only. With a domain, put Caddy in front for HTTPS.
- Oracle can reclaim Always Free instances that sit almost idle. This backend polls every
  10 s, so it normally stays active. Keep a DB backup anyway.
- Netlify free covers 100 GB bandwidth/month. The site polls the API every few seconds per
  open tab, so very heavy traffic needs a paid plan.
