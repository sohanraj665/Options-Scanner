"""Pure account helpers: password hashing, tokens, signatures, plans and prices."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest

from app.core import plans
from app.core.security import (
    hash_password,
    hmac_sha256_hex,
    new_link_code,
    new_token,
    signature_ok,
    token_hash,
    verify_password,
)

PRICES = {"pro": 1199, "elite": 3999}


# ------------------------------------------------------------------ security
def test_hash_and_verify_password():
    stored = hash_password("correct horse")
    assert stored.startswith("scrypt$16384$8$1$")
    assert verify_password("correct horse", stored)
    assert not verify_password("correct horsE", stored)


def test_hash_is_salted_but_deterministic_for_a_salt():
    assert hash_password("pw123456") != hash_password("pw123456")
    salt = b"\x00" * 16
    assert hash_password("pw123456", salt) == hash_password("pw123456", salt)


@pytest.mark.parametrize("stored", ["", "bcrypt$x", "scrypt$1$2$3$zz$zz", "scrypt$a$b$c$d$e", "plain"])
def test_malformed_hash_never_verifies(stored):
    assert verify_password("anything", stored) is False


def test_tokens_and_hashes():
    t1, t2 = new_token(), new_token()
    assert t1 != t2 and len(t1) >= 40
    assert token_hash("abc") == hashlib.sha256(b"abc").hexdigest()
    assert new_link_code() != new_link_code()


def test_razorpay_style_signature():
    sig = hmac_sha256_hex("secret", "order_1|pay_1")
    assert sig == hmac.new(b"secret", b"order_1|pay_1", hashlib.sha256).hexdigest()
    assert signature_ok("secret", "order_1|pay_1", sig)
    assert not signature_ok("secret", "order_1|pay_2", sig)
    assert not signature_ok("other", "order_1|pay_1", sig)


# ------------------------------------------------------------------ plans
def test_entitlements_enforced():
    free = plans.entitlements("free", enforced=True)
    assert (free.scanner_delay_s, free.assets, free.order_books, free.alerts) == (60.0, ("BTC",), False, False)
    assert free.allows_asset("BTC") and not free.allows_asset("ETH")
    pro = plans.entitlements("pro", enforced=True)
    assert (pro.scanner_delay_s, pro.assets, pro.order_books, pro.alerts) == (0.0, None, True, False)
    assert pro.allows_asset("XAUT")
    elite = plans.entitlements("elite", enforced=True)
    assert (elite.alerts, elite.max_alert_rules) == (True, 20)


def test_entitlements_not_enforced_opens_everything():
    assert plans.entitlements("free", enforced=False).plan == "pro"
    assert plans.entitlements("free", enforced=False, signed_in=True).plan == "elite"


def test_prices_in_paise():
    assert plans.price_paise("pro", "monthly", PRICES) == 119_900
    assert plans.price_paise("pro", "yearly", PRICES) == 1_199_000
    assert plans.price_paise("elite", "monthly", PRICES) == 399_900
    assert plans.price_paise("elite", "yearly", PRICES) == 3_999_000
    with pytest.raises(ValueError):
        plans.price_paise("free", "monthly", PRICES)
    with pytest.raises(ValueError):
        plans.price_paise("pro", "weekly", PRICES)


def test_upgrade_message():
    assert plans.needs("pro", "Order books") == "upgrade_required:pro: Order books is part of the Pro plan"


def test_next_period_starts_now_or_after_the_current_one():
    now = datetime(2027, 1, 1, tzinfo=UTC)
    assert plans.next_period(now, None, 30) == (now, now + timedelta(days=30))
    later = now + timedelta(days=10)
    assert plans.next_period(now, later, 365) == (later, later + timedelta(days=365))
    earlier = now - timedelta(days=1)
    assert plans.next_period(now, earlier, 30) == (now, now + timedelta(days=30))
