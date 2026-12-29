"""Application configuration.

All settings come from environment variables (or a local `.env` file that is never
committed). Secrets such as database passwords have no defaults in source code.
"""

import json
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Crypto Arbitrage Intelligence Platform"
    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"
    log_json: bool = True

    # Required - no defaults, so credentials never live in source code.
    database_url: str = Field(..., description="postgresql+asyncpg://user:pass@host:port/db")
    redis_url: str = Field(..., description="redis://host:port/db")

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Single-service hosting (Render): serve the website's static export from this
    # directory at "/" next to the API. Unset locally (the frontend has its own server).
    frontend_dir: str | None = None

    # Public deployment: per-client request limits (app/core/ratelimit.py). Trust the
    # X-Forwarded-For header only when the API sits behind a proxy such as Netlify.
    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False

    @field_validator("database_url")
    @classmethod
    def _asyncpg_driver(cls, v: str) -> str:
        """Hosts such as Render hand out postgres:// or postgresql:// URLs; use asyncpg."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix):]
        return v

    # Public market-data endpoints (no API keys are used anywhere in this project).
    # api.bybit.com is blocked on some Indian networks; api.bytick.com is Bybit's documented
    # alternative domain.
    bybit_rest_base_url: str = "https://api.bytick.com"
    bybit_ws_option_url: str = "wss://stream.bybit.com/v5/public/option"
    delta_rest_base_url: str = "https://api.india.delta.exchange"
    delta_ws_url: str = "wss://public-socket.india.delta.exchange"

    # Market-data ingestion
    ingestion_enabled: bool = True
    underlyings: list[str] = ["BTC", "ETH", "XAUT"]
    scan_interval_seconds: float = 10.0
    instrument_refresh_seconds: float = 600.0
    persist_interval_seconds: float = 60.0
    # Delete market snapshots older than this many hours (0 = keep everything). Small
    # hosted databases (e.g. Render's free 1 GB Postgres) fill up in about a day otherwise:
    # every minute stores ~2,500 rows. Keep at least 1 h: paper settlement needs the last
    # 30 min of index prices before each expiry.
    snapshot_retention_hours: float = Field(0.0, ge=0.0)
    stale_quote_seconds: float = 60.0
    # Live order books are fetched on demand and shared between viewers for this long.
    orderbook_cache_seconds: float = 1.5

    # Paper trading (simulated only - no orders ever leave the platform).
    paper_enabled: bool = True
    # Virtual wallet in USDT. Delta India's USD amounts are booked 1:1 (ASSUMPTION: 1 USD = 1 USDT).
    paper_starting_usdt: Decimal = Decimal("5000")
    settle_check_seconds: float = 60.0


    # Accounts, plans, payments and alerts (Phase 5). Secrets come only from the environment.
    session_days: int = 30
    cookie_secure: bool = False  # set true when served over HTTPS (Render / Netlify)
    # these accounts can grant plans from the API; "a@x.com,b@y.com" or a JSON list
    admin_emails: Annotated[list[str], NoDecode] = []
    # false: every visitor gets Pro features (useful before payments are live); true: plans apply.
    plans_enforced: bool = False
    price_pro_monthly_inr: int = 1199
    price_elite_monthly_inr: int = 3999
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None
    razorpay_base_url: str = "https://api.razorpay.com"
    telegram_bot_token: str | None = None
    telegram_base_url: str = "https://api.telegram.org"
    public_site_url: str | None = None  # links inside alert messages, e.g. https://example.onrender.com
    alerts_enabled: bool = True

    @field_validator("admin_emails", mode="before")
    @classmethod
    def _emails(cls, v: object) -> object:
        if isinstance(v, str):
            s = v.strip()
            if s.startswith("["):
                return [str(x).strip().lower() for x in json.loads(s)]
            return [x.strip().lower() for x in s.split(",") if x.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
