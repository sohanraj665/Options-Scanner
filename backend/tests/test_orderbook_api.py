"""Order-book API and cache on a fake snapshot and a fake adapter (no network, DB or Redis)."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.adapters.base import OrderBook, OrderBookLevel
from app.services.orderbook import BookUnavailable, OrderBookService
from app.venues.registry import DataSource
from tests.test_market_api import _snapshot

D = Decimal
KEY = "BTC|2027-01-29|38000|P"


class FakeAdapter:
    def __init__(self, source: DataSource, fail: bool = False):
        self.source, self.fail, self.calls = source, fail, 0

    async def fetch_orderbook(self, inst, depth):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        lv = lambda p, s: OrderBookLevel(price=D(p), size=D(s))  # noqa: E731
        return OrderBook(
            data_source=self.source, source_symbol=inst.source_symbol, time=_snapshot().generated_at,
            bids=[lv("529", "0.2"), lv("530", "0.1")], asks=[lv("537", "0.25")],
        )


def _ingestion(fail_bybit: bool = False):
    snap = _snapshot()
    adapters = {"delta_india": FakeAdapter(DataSource.DELTA_INDIA), "bybit": FakeAdapter(DataSource.BYBIT, fail_bybit)}
    instruments = {
        (q.source.value, q.symbol): SimpleNamespace(source_symbol=q.symbol) for q in snap.quotes
    }
    return SimpleNamespace(snapshot=snap, instruments=instruments, adapter=lambda s: adapters[s], adapters=adapters)


@pytest.fixture
async def book_client(client):
    app = client._transport.app  # type: ignore[attr-defined]
    ing = _ingestion(fail_bybit=True)
    app.state.books = OrderBookService(ing, ttl_s=60)
    yield client, ing
    app.state.books = None


async def test_contract_books_both_venues(book_client):
    client, ing = book_client
    r = await client.get("/api/v1/orderbook", params={"key": KEY, "venue": "coinswitch"})
    assert r.status_code == 200
    body = r.json()
    assert body["key"] == KEY and body["strike"] == 38000.0
    delta, venue = body["books"]
    assert delta["venue_name"] == "Delta Exchange India" and delta["source_confidence"] == "direct"
    assert [b["price"] for b in delta["bids"]] == [530.0, 529.0]  # best first
    assert delta["bids"][1]["cum_size"] == pytest.approx(0.3)
    assert delta["stats"]["spread"] == 7.0 and delta["stats"]["best_ask"] == 537.0
    # the Bybit fetch fails: the venue still appears, labelled, with an error and no levels
    assert venue["venue_name"] == "CoinSwitch" and venue["data_source"] == "bybit"
    assert venue["error"] and venue["bids"] == [] and venue["stats"] is None


async def test_contract_books_cached_between_requests(book_client):
    client, ing = book_client
    for _ in range(3):
        assert (await client.get("/api/v1/orderbook", params={"key": KEY})).status_code == 200
    assert ing.adapters["delta_india"].calls == 1


async def test_unlisted_venue_and_bad_keys(book_client):
    client, _ = book_client
    # Shark Exchange lists no XAUT options
    r = await client.get("/api/v1/orderbook", params={"key": "XAUT|2027-01-29|3600|P", "venue": "shark_exchange"})
    assert r.status_code == 200
    assert r.json()["books"][1]["listed"] is False
    assert (await client.get("/api/v1/orderbook", params={"key": "BTC|2027-01-29|99999|C"})).status_code == 404
    assert (await client.get("/api/v1/orderbook", params={"key": "DOGE|x|1|C"})).status_code == 422


async def test_contracts_list(book_client):
    client, _ = book_client
    r = await client.get("/api/v1/orderbook/contracts", params={"asset": "BTC", "expiry": "2027-01-29"})
    assert r.status_code == 200
    rows = {x["key"]: x for x in r.json()}
    assert rows[KEY]["delta_ask"] == 537.0 and rows[KEY]["venue_bid"] == 615.0


async def test_orderbook_disabled_returns_503(client):
    assert (await client.get("/api/v1/orderbook", params={"key": KEY})).status_code == 503


async def test_service_rejects_unknown_symbols():
    svc = OrderBookService(_ingestion())
    with pytest.raises(BookUnavailable):
        await svc.book("bybit", "NOT-A-SYMBOL")
