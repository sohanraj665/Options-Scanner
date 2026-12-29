"""Alert rule matching (pure)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.analytics import alerts as al

D = Decimal
NOW = datetime(2027, 1, 10, 9, tzinfo=UTC)
RULE = al.RuleSpec(asset="ALL", option_type="ALL", min_roi_pct=1.0, min_net_usdt=D("0"), min_qty=D("0"),
                   min_live_s=0, max_days=None, cooldown_min=30)
ROW = al.Candidate(key="BTC|2027-01-29|38000|P", direction="buy_delta", asset="BTC", option_type="P",
                   net=D("70"), roc_pct=2.5, net_at_qty=D("17.99"), max_qty=D("0.257"), live_for_s=40.0,
                   days_to_settle=19.1)


def test_basic_match_and_each_filter():
    assert al.matches(RULE, ROW)
    assert not al.matches(RULE, replace(ROW, net=D("0")))
    assert not al.matches(replace(RULE, asset="ETH"), ROW)
    assert al.matches(replace(RULE, asset="BTC"), ROW)
    assert not al.matches(replace(RULE, option_type="C"), ROW)
    assert not al.matches(replace(RULE, min_roi_pct=2.51), ROW)
    assert al.matches(replace(RULE, min_roi_pct=2.5), ROW)
    assert not al.matches(RULE, replace(ROW, roc_pct=None))
    assert not al.matches(replace(RULE, min_net_usdt=D("18")), ROW)
    assert al.matches(replace(RULE, min_net_usdt=D("17.99")), ROW)
    assert not al.matches(replace(RULE, min_qty=D("0.3")), ROW)
    assert not al.matches(replace(RULE, min_live_s=41), ROW)
    assert not al.matches(replace(RULE, min_live_s=10), replace(ROW, live_for_s=None))
    assert not al.matches(replace(RULE, max_days=19), ROW)
    assert al.matches(replace(RULE, max_days=20), ROW)


def test_cooldown():
    assert al.cooled_down(None, NOW, 30)
    assert not al.cooled_down(NOW - timedelta(minutes=29), NOW, 30)
    assert al.cooled_down(NOW - timedelta(minutes=30), NOW, 30)


def test_pick_skips_recent_and_caps_best_first():
    rows = [replace(ROW, key=f"BTC|2027-01-29|{k}|P", net_at_qty=D(k)) for k in ("1", "5", "3", "4", "2")]
    last = {("BTC|2027-01-29|5|P", "buy_delta"): NOW - timedelta(minutes=5)}
    got = al.pick(RULE, rows, last, NOW)
    assert [c.net_at_qty for c in got] == [D("4"), D("3"), D("2")]
    assert len(got) == al.MAX_PER_RULE_PER_SCAN


def test_hourly_cap():
    rows = [replace(ROW, key=f"BTC|2027-01-29|{k}|P") for k in range(5)]
    assert len(al.pick(RULE, rows, {}, NOW, sent_last_hour=al.MAX_PER_RULE_PER_HOUR - 2)) == 2
    assert al.pick(RULE, rows, {}, NOW, sent_last_hour=al.MAX_PER_RULE_PER_HOUR) == []
