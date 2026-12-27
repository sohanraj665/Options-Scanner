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
