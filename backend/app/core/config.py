"""Application configuration.

All settings come from environment variables (or a local `.env` file that is never
committed). Secrets such as database passwords have no defaults in source code.
"""

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Public deployment: per-client request limits (app/core/ratelimit.py). Trust the
    # X-Forwarded-For header only when the API sits behind a proxy such as Netlify.
    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False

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
    stale_quote_seconds: float = 60.0

    # Paper trading (simulated only - no orders ever leave the platform).
    paper_enabled: bool = True
    paper_starting_inr: Decimal = Decimal("200000")
    # Delta Exchange India books every USD amount at a fixed INR rate (its user guide: 1 USD = 85 INR).
    delta_usd_inr_rate: Decimal = Decimal("85")
    # Public USDT/INR ticker (no key) used for the Bybit-backed venues; see app/analytics/fx.py.
    coindcx_rest_base_url: str = "https://api.coindcx.com"
    fx_refresh_seconds: float = 30.0
    # ASSUMPTION: margin blocked for a short option leg, as a fraction of index notional.
    paper_short_margin_rate: Decimal = Decimal("0.15")
    settle_check_seconds: float = 60.0


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
