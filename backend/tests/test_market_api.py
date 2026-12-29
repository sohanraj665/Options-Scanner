"""Market/scanner API on a fake in-memory snapshot (no network, DB or Redis)."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.analytics.cross import match
from app.analytics.engine import ScanSnapshot
from app.analytics.persistence import EpisodeTracker
from app.analytics.strategies import scan_strategies
from app.venues.registry import DataSource
from tests.factories import NOW, quote

DELTA, BYBIT = DataSource.DELTA_INDIA, DataSource.BYBIT


def _snapshot() -> ScanSnapshot:
    qs = [
        quote(DELTA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257"),
        quote(BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3"),
        quote(DELTA, "50000", "C", bid="900", ask="910"),
        quote(BYBIT, "50000", "C", bid="880", ask="890"),
        quote(BYBIT, "3600", "P", bid="10", ask="11", underlying="XAUT", index="3500", forward="3505"),
        quote(DELTA, "3600", "P", bid="9", ask="9.5", underlying="XAUT", index="3500", forward="3505", lot="0.001"),
    ]
    pairs = match(qs)
    strategies, forwards = scan_strategies(qs)
    return ScanSnapshot(
        generated_at=NOW, quotes=qs, pairs=pairs, strategies=strategies, forwards=forwards,
        counts={}, compute_ms=1.0,
        quotes_by_symbol={(q.source.value, q.symbol): q for q in qs},
        pairs_by_key={p.key: p for p in pairs},
    )


@pytest.fixture
async def market_client(client):
    app = client._transport.app  # type: ignore[attr-defined]
    tracker = EpisodeTracker()
    fake = SimpleNamespace(
        snapshot=_snapshot(), next_refresh_at=NOW, scan_interval_s=10.0, status={}, instruments={},
        tracker=tracker,
    )
    fake.snapshot_delayed = lambda delay_s, now: fake.snapshot if delay_s <= 0 else None
    app.state.ingestion = fake
    yield client
    app.state.ingestion = None


async def test_disabled_ingestion_returns_503(client):
    r = await client.get("/api/v1/scanner/cross")
    assert r.status_code == 503


async def test_cross_scanner_rows_and_stats(market_client):
    r = await market_client.get("/api/v1/scanner/cross", params={"direction": "buy_delta"})
    assert r.status_code == 200
    body = r.json()
    assert body["stats"]["matched"] == 3
    row = next(x for x in body["rows"] if x["key"] == "BTC|2027-01-29|38000|P")
    assert row["buy_on"] == "Delta Exchange India" and row["sell_on"] == "CoinSwitch"
    assert row["diff"] == 78.0
    assert row["max_qty"] == 0.25
    assert "settlement_gap" in row["flags"]


async def test_cross_sort_by_return_pct(market_client):
    r = await market_client.get(
        "/api/v1/scanner/cross", params={"sort": "net_pct", "net_only": "false", "limit": 50}
    )
    assert r.status_code == 200
    pcts = [x["net_pct"] for x in r.json()["rows"]]
    assert pcts and pcts == sorted(pcts, reverse=True)
    row = r.json()["rows"][0]
    assert row["net_pct"] == pytest.approx(row["net"] / row["buy_price"] * 100)


async def test_cross_return_on_capital_includes_short_margin(market_client):
    r = await market_client.get("/api/v1/scanner/cross", params={"sort": "roc", "net_only": "false", "limit": 50})
    assert r.status_code == 200
    rows = r.json()["rows"]
    rocs = [x["roc_pct"] for x in rows if x["roc_pct"] is not None]
    assert rocs and rocs == sorted(rocs, reverse=True)
    row = rows[0]
    # capital = premium paid + trading fees + short margin; return on it is far below net / premium
    assert row["margin_unit"] > 0
    assert row["capital_unit"] == pytest.approx(row["buy_price"] + row["trading_fees"] + row["margin_unit"])
    assert row["roc_pct"] == pytest.approx(row["net"] / row["capital_unit"] * 100)
    assert row["days_to_settle"] > 0
    assert row["annualized_pct"] == pytest.approx(row["roc_pct"] * 365 / row["days_to_settle"])


async def test_cross_sell_delta_direction(market_client):
    r = await market_client.get("/api/v1/scanner/cross", params={"direction": "sell_delta", "min_diff": "0.01"})
    rows = {x["key"]: x for x in r.json()["rows"]}
    # sell on Delta at bid 900, buy on CoinSwitch at ask 890 -> +10
    row = rows["BTC|2027-01-29|50000|C"]
    assert row["diff"] == 10.0 and row["buy_on"] == "CoinSwitch" and row["sell_on"] == "Delta Exchange India"
    assert "XAUT|2027-01-29|3600|P" not in rows  # 9 - 11 < 0
    assert "BTC|2027-01-29|38000|P" not in rows  # 529 - 620 < 0


async def test_shark_hides_xaut(market_client):
    r = await market_client.get("/api/v1/scanner/cross", params={"venue": "shark_exchange", "asset": "XAUT"})
    assert r.json()["stats"]["matched"] == 0


async def test_cross_detail_has_formulas_and_ladder(market_client):
    r = await market_client.get(
        "/api/v1/scanner/cross/detail",
        params={"key": "BTC|2027-01-29|38000|P", "direction": "buy_delta", "books": "false"},
    )
    assert r.status_code == 200
    d = r.json()
    assert len(d["legs"]) == 2 and "net" in d["formulas"]
    assert d["profit_ladder"][-1]["qty"] == 0.25


async def test_persistence_endpoint_and_live_age(market_client, monkeypatch):
    from datetime import timedelta

    from app.analytics.persistence import END_EDGE_GONE, Episode, Observation
    from app.api import market as market_api
    from app.core.timeutil import utc_now

    now = utc_now()
    stored = Episode(
        venue_code="coinswitch", pair_key="BTC|2027-01-29|38000|P", direction="buy_delta", asset="BTC",
        expiry_date="2027-01-29", strike=Decimal("38000"), option_type="P",
        first_seen=now - timedelta(minutes=10), last_seen=now - timedelta(minutes=9), scans=7,
        open_net=Decimal("50"), peak_net=Decimal("60"), last_net=Decimal("55"), open_gross=Decimal("70"),
        peak_gross=Decimal("78"), peak_net_at_qty=Decimal("15"), open_max_qty=Decimal("0.25"),
        open_edge_to_risk=0.4, gap_hours=4.0, ended_at=now - timedelta(minutes=8, seconds=50),
        end_reason=END_EDGE_GONE,
    )

    async def fake_load(*_a, **_k):
        return [stored]

    monkeypatch.setattr(market_api, "load_episodes", fake_load)
    app = market_client._transport.app  # type: ignore[attr-defined]
    tracker = app.state.ingestion.tracker
    o = Observation(
        venue_code="coinswitch", pair_key="BTC|2027-01-29|38000|P", direction="buy_delta", asset="BTC",
        expiry_date="2027-01-29", strike=Decimal("38000"), option_type="P", net=Decimal("62"),
        gross=Decimal("78"), net_at_qty=Decimal("15.5"), max_qty=Decimal("0.25"), edge_to_risk=0.4,
        gap_hours=4.0,
    )
    tracker.update([o], now - timedelta(seconds=30))
    tracker.update([o], now)

    r = await market_client.get("/api/v1/analytics/persistence", params={"hours": 1})
    assert r.status_code == 200
    body = r.json()
    assert (body["episodes"], body["ended"], body["open_now"]) == (2, 1, 1)
    assert body["recent"][0]["lower_s"] == 60.0 and body["recent"][0]["upper_s"] == 70.0
    assert body["open"][0]["lower_s"] == 30.0 and body["open"][0]["buy_on"] == "Delta Exchange India"
    assert body["observed_hours"] == pytest.approx(10 / 60, abs=0.01)

    rows = (await market_client.get("/api/v1/scanner/cross", params={"direction": "buy_delta"})).json()["rows"]
    row = next(x for x in rows if x["key"] == "BTC|2027-01-29|38000|P")
    assert row["live_for_s"] == 30.0


async def test_fees_and_unknown_venue(market_client):
    fees = (await market_client.get("/api/v1/fees")).json()
    assert {f["venue_code"] for f in fees} >= {"delta_india", "coinswitch", "shark_exchange", "coindcx"}
    assert (await market_client.get("/api/v1/scanner/cross", params={"venue": "bybit"})).status_code == 422
