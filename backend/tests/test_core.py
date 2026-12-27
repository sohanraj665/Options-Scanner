from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.analytics.money import quantize, to_decimal
from app.core.config import Settings
from app.core.timeutil import ensure_utc, from_epoch_ms


def test_to_decimal_parses_exchange_strings():
    assert to_decimal("949.61532257") == Decimal("949.61532257")
    assert to_decimal("") is None
    assert to_decimal(None) is None


def test_to_decimal_float_has_no_binary_noise():
    assert to_decimal(0.1) == Decimal("0.1")


@pytest.mark.parametrize("bad", ["abc", "NaN", "Infinity"])
def test_to_decimal_rejects_bad(bad):
    with pytest.raises(ValueError):
        to_decimal(bad)


def test_quantize_bankers_rounding():
    assert quantize(Decimal("1.0000000000005")) == Decimal("1.000000000000")
    assert quantize(Decimal("1.0000000000015")) == Decimal("1.000000000002")


def test_epoch_ms_is_utc():
    dt = from_epoch_ms("1821772800000")
    assert dt.tzinfo is UTC
    assert dt == datetime(2027, 9, 24, 8, 0, tzinfo=UTC)


def test_ensure_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    assert ensure_utc(datetime(2026, 1, 1, 13, 30, tzinfo=ist)).hour == 8
    with pytest.raises(ValueError):
        ensure_utc(datetime(2026, 1, 1))


def test_settings_require_database_and_redis(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_bybit_default_uses_reachable_domain():
    s = Settings(database_url="x", redis_url="y", _env_file=None)  # type: ignore[call-arg]
    assert s.bybit_rest_base_url == "https://api.bytick.com"


def test_database_url_gets_asyncpg_driver():
    from app.core.config import Settings

    for raw in ("postgres://u:p@h/db", "postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"):
        s = Settings(database_url=raw, redis_url="redis://x")
        assert s.database_url == "postgresql+asyncpg://u:p@h/db"


async def test_frontend_dir_is_served_after_api_routes(tmp_path):
    from httpx import ASGITransport, AsyncClient

    from app.core.config import Settings
    from app.main import create_app

    (tmp_path / "index.html").write_text("<h1>home</h1>")
    (tmp_path / "404.html").write_text("<h1>missing</h1>")
    (tmp_path / "scanner").mkdir()
    (tmp_path / "scanner" / "index.html").write_text("<h1>scanner</h1>")
    app = create_app(
        Settings(database_url="postgresql://u:p@127.0.0.1:1/test", redis_url="redis://127.0.0.1:1/0",
                 frontend_dir=str(tmp_path), ingestion_enabled=False, paper_enabled=False)
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/")).text == "<h1>home</h1>"
        assert (await c.get("/scanner/")).text == "<h1>scanner</h1>"
        assert (await c.get("/health/live")).json()["status"] == "ok"
        missing = await c.get("/nope/")
        assert missing.status_code == 404 and "missing" in missing.text
