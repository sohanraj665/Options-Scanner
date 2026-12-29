"""Paper trading service end to end against the real database (simulated trades only).

Run with:  RUN_INTEGRATION=1 uv run pytest -m integration   (needs `alembic upgrade head`)
"""

import os
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import delete

from app.analytics.cross import match
from app.analytics.engine import ScanSnapshot
from app.analytics.paper import PaperError
from app.db.session import create_engine, create_sessionmaker
from app.models.paper import PaperAccount
from app.schemas.paper import OpenTradeIn
from app.services import paper as paper_service
from app.services.paper import PaperService
from app.venues.registry import DataSource
from tests.factories import NOW, quote
from tests.test_integration import _real_settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1"),
]

D = Decimal
KEY = "BTC|2027-01-29|38000|P"


def _snapshot(delta_ask: str = "537") -> ScanSnapshot:
    qs = [
        quote(DataSource.DELTA_INDIA, "38000", "P", bid="529", ask=delta_ask, bid_qty="2.5", ask_qty="0.257"),
        quote(DataSource.BYBIT, "38000", "P", bid="615", ask="620", bid_qty="1.37", ask_qty="3"),
    ]
    pairs = match(qs)
    return ScanSnapshot(
        generated_at=NOW, quotes=qs, pairs=pairs, strategies=[], forwards=[], counts={}, compute_ms=1.0,
        quotes_by_symbol={(q.source.value, q.symbol): q for q in qs}, pairs_by_key={p.key: p for p in pairs},
    )


@pytest.fixture
async def svc(monkeypatch):
    engine = create_engine(_real_settings().database_url)
    clock = {"now": NOW}
    monkeypatch.setattr(paper_service, "utc_now", lambda: clock["now"])
    service = PaperService(
        sessionmaker=create_sessionmaker(engine), ingestion=SimpleNamespace(snapshot=_snapshot()),
        starting_usdt=D("5000"), stale_s=60,
    )
    service.clock = clock  # type: ignore[attr-defined]
    created: list[str] = []
    orig = service.create_account

    async def tracked():
        acc_id = await orig()
        created.append(acc_id)
        return acc_id

    service.create_account = tracked  # type: ignore[method-assign]
    yield service
    async with engine.begin() as conn:
        await conn.execute(delete(PaperAccount).where(PaperAccount.id.in_(created)))
    await engine.dispose()


async def test_open_close_reset_flow(svc):
    acc = await svc.create_account()
    view = await svc.account_view(acc)
    assert view.cash_usdt == D("5000") and view.equity_usdt == D("5000") and view.pnl_usdt == 0

    req = OpenTradeIn(key=KEY, direction="buy_delta", venue="coinswitch", qty=D("0.25"))
    pv = await svc.preview(acc, req)
    assert pv.ok and pv.required_usdt == D("879.24355") and pv.available_usdt == D("5000")
    # 5000 / 76.019742 USDT per 0.01 = 65.77 steps
    assert pv.max_qty == D("0.25") and pv.max_affordable_qty == D("1.42")

    too_big = await svc.preview(acc, req.model_copy(update={"qty": D("5")}))
    assert not too_big.ok and "only 0.25" in (too_big.error or "")
    assert (too_big.qty_step, too_big.max_qty, too_big.max_affordable_qty) == (D("0.01"), D("0.25"), D("1.42"))

    trade_id = await svc.open_trade(acc, req)
    view = await svc.account_view(acc)
    assert view.cash_usdt == D("5015.75645")  # + entry cash -135.6365 + 151.39295
    assert view.margin_usdt == D("741.25")
    assert view.available_usdt == D("4274.50645")
    t = view.open_trades[0]
    assert (t.buy_on, t.sell_on, t.can_close) == ("Delta Exchange India", "CoinSwitch", True)
    # mark-to-market = closing now: +130.8635 (Delta) - 157.35705 (CoinSwitch)
    assert view.open_value_usdt == D("-26.49355")
    assert t.pnl_usdt == D("-10.7371")
    assert t.capital_usdt == pv.required_usdt  # same capital the preview asked for
    assert t.return_pct == pytest.approx(float(D("-10.7371") / D("879.24355") * 100))
    assert view.equity_usdt == D("4989.26290")

    # blocked margin shrinks what is affordable: 4274.50645 / 35.169742 = 121.54 steps
    assert (await svc.preview(acc, req)).max_affordable_qty == D("1.21")

    await svc.close_trade(acc, trade_id)
    view = await svc.account_view(acc)
    assert view.open_trades == [] and view.margin_usdt == 0
    closed = view.closed_trades[0]
    assert closed.close_reason == "manual"
    # -135.6365 + 151.39295 + 130.8635 - 157.35705
    assert closed.pnl_usdt == D("-10.7371")
    assert view.cash_usdt == D("4989.26290")
    assert view.stats.closed == 1 and view.stats.losers == 1
    assert view.stats.realized_usdt == D("-10.7371")
    assert view.stats.capital_closed_usdt == D("879.24355")
    assert view.stats.return_on_capital_pct == pytest.approx(closed.return_pct)

    with pytest.raises(PaperError, match="already closed"):
        await svc.close_trade(acc, trade_id)

    await svc.reset(acc)
    view = await svc.account_view(acc)
    assert view.cash_usdt == D("5000") and view.stats.trades == 0 and view.resets == 1


async def test_auto_settlement_each_leg_at_its_own_expiry(svc, monkeypatch):
    acc = await svc.create_account()
    await svc.open_trade(acc, OpenTradeIn(key=KEY, direction="buy_delta", venue="coinswitch", qty=D("0.01")))

    after = datetime(2027, 1, 29, 12, 10, tzinfo=UTC)  # past Bybit 08:00 and Delta 12:00 (+ grace)
    svc.clock["now"] = after

    async def fake_value(leg, now):  # BTC settles at 37000 on both venues -> put worth 1000
        return D("1000"), D("37000"), "official" if leg.source == "delta_india" else "index_twap"

    monkeypatch.setattr(svc, "_settlement_value", fake_value)
    assert await svc.settle_due([acc]) == 2
    view = await svc.account_view(acc)
    t = view.closed_trades[0]
    assert t.close_reason == "settled"
    methods = {lg.venue_code: lg.settle_method for lg in t.legs}
    assert methods == {"delta_india": "official", "coinswitch": "index_twap"}
    # long Delta receives 1000 x 0.01 = 10 USD minus its fee; short CoinSwitch pays 10 USDT plus its fee
    delta_leg = next(lg for lg in t.legs if lg.venue_code == "delta_india")
    assert D("9.9") < delta_leg.exit_cash_usd < D("10")
    cs_leg = next(lg for lg in t.legs if lg.venue_code == "coinswitch")
    assert cs_leg.exit_cash_usd < D("-10")
    assert t.pnl_usdt == sum((lg.entry_cash_usd + lg.exit_cash_usd for lg in t.legs), D(0))
    assert view.margin_usdt == 0
    assert await svc.settle_due([acc]) == 0  # idempotent


class _FakeBooks:
    """Live books for single-leg orders: one level per side at the snapshot's bid/ask."""

    def __init__(self, snap):
        from app.adapters.base import OrderBook, OrderBookLevel

        self._books = {
            (q.source.value, q.symbol): OrderBook(
                data_source=q.source, source_symbol=q.symbol, time=NOW,
                bids=[OrderBookLevel(price=q.bid, size=D("1"))], asks=[OrderBookLevel(price=q.ask, size=D("1"))],
            )
            for q in snap.quotes
        }

    async def book(self, source, symbol, max_age_s=None):
        return self._books[(source, symbol)]

    def cached_at(self, source, symbol):
        return NOW


async def test_single_leg_orders_on_two_venues(svc):
    from app.schemas.paper import SingleOrderIn

    svc.books = _FakeBooks(svc.ingestion.snapshot)
    acc = await svc.create_account()
    sell_cs = SingleOrderIn(key=KEY, venue="coinswitch", side="sell", qty=D("0.25"))
    pv = await svc.preview_single(acc, sell_cs)
    # CoinSwitch short at 615: cash 151.39295 after fee 2.35705; Bybit IM 2965/unit x 0.25 = 741.25
    assert pv.ok and pv.avg_price == D("615") and pv.levels_used == 1
    assert pv.entry.cash_usd == D("151.39295") and pv.margin_usdt == D("741.25")
    assert pv.required_usdt == D("743.60705") and pv.venue_name == "CoinSwitch" and pv.data_source == "bybit"
    placed = await svc.open_single(acc, sell_cs)
    assert placed.status == "filled" and placed.order_id is None
    t_short = placed.trade_id

    buy_delta = SingleOrderIn(key=KEY, venue="delta_india", side="buy", qty=D("0.25"))
    t_long = (await svc.open_single(acc, buy_delta)).trade_id  # Delta long at 537: cash -135.6365

    view = await svc.account_view(acc)
    assert {t.id: t.kind for t in view.open_trades} == {t_short: "single", t_long: "single"}
    assert view.cash_usdt == D("5000") + D("151.39295") - D("135.6365")
    assert view.margin_usdt == D("741.25")
    short_out = next(t for t in view.open_trades if t.id == t_short)
    assert short_out.venue_name == "CoinSwitch" and short_out.expected_net_usd is None
    assert short_out.capital_usdt == D("743.60705")

    await svc.close_trade(acc, t_short)  # buys back at the ask (620)
    view = await svc.account_view(acc)
    assert view.margin_usdt == 0 and [t.id for t in view.open_trades] == [t_long]
    closed = view.closed_trades[0]
    assert closed.kind == "single" and closed.close_reason == "manual"
    exit_leg = closed.legs[0]
    assert exit_leg.exit_price == D("620")
    assert closed.pnl_usdt == D("151.39295") + exit_leg.exit_cash_usd
    c = closed.costs  # all-in costs: opening fee at 615, closing fee at 620, no slippage (one level each)
    assert c is not None and c.net == closed.pnl_usdt and c.slippage == 0
    assert c.opening_fees == D("2.35705") and c.closing_fees == exit_leg.exit_fee_usd
    assert c.gross == c.net + c.total_costs == D("615") * D("0.25") - D("620") * D("0.25")
    assert c.roi_pct == pytest.approx(float(c.net / closed.capital_usdt * 100))
    long_out = view.open_trades[0]
    assert long_out.costs is None and long_out.costs_if_closed_now is not None
    assert long_out.costs_if_closed_now.net == long_out.pnl_usdt
    assert long_out.costs_if_held is not None and long_out.costs_if_held.opening_fees == D("1.3865")  # 5.546 x 0.25
    assert view.stats.costs_closed is not None and view.stats.costs_closed.net == view.stats.realized_usdt
    # pair-only "edge captured" inputs ignore single trades
    assert view.stats.expected_usd_closed == 0 and view.stats.realized_pairs_usdt == 0

    bad = await svc.preview_single(acc, SingleOrderIn(key=KEY, venue="delta_india", side="buy", qty=D("2")))
    assert not bad.ok and "only has 1" in (bad.error or "")


async def test_limit_orders_wait_fill_cancel_and_expire(svc):
    from app.schemas.paper import SingleOrderIn

    svc.books = _FakeBooks(svc.ingestion.snapshot)
    acc = await svc.create_account()
    buy = SingleOrderIn(
        key=KEY, venue="delta_india", side="buy", qty=D("0.1"), order_type="limit", limit_price=D("530")
    )
    pv = await svc.preview_single(acc, buy)
    assert pv.ok and not pv.fills_now and pv.reserved_usdt == D("53.5546")

    placed = await svc.open_single(acc, buy)
    assert placed.status == "pending" and placed.trade_id is None
    view = await svc.account_view(acc)
    assert view.reserved_usdt == D("53.5546") and view.available_usdt == D("5000") - D("53.5546")
    assert [o.id for o in view.pending_orders] == [placed.order_id] and view.open_trades == []
    delta = next(v for v in view.venues if v.venue_code == "delta_india")
    assert delta.pending_orders == 1 and delta.reserved_usdt == D("53.5546") and delta.open_positions == 0

    assert await svc.match_pending([acc]) == 0  # ask still 537

    # a second order is cancelled: its reserve comes back
    other = await svc.open_single(acc, buy.model_copy(update={"limit_price": D("500")}))
    await svc.cancel_order(acc, other.order_id)
    with pytest.raises(PaperError, match="already cancelled"):
        await svc.cancel_order(acc, other.order_id)
    assert (await svc.account_view(acc)).reserved_usdt == D("53.5546")

    # the market comes down to the limit: the order fills at 530 with the maker fee
    svc.ingestion.snapshot = _snapshot(delta_ask="530")
    svc.books = _FakeBooks(svc.ingestion.snapshot)
    assert await svc.match_pending([acc]) == 1
    view = await svc.account_view(acc)
    assert view.reserved_usdt == 0 and view.pending_orders == []
    assert view.cash_usdt == D("5000") - D("53.5546")  # 53 premium + 0.5546 fee (Delta maker = taker)
    (trade,) = view.open_trades
    assert trade.kind == "single" and trade.legs[0].entry_price == D("530")
    filled = next(o for o in view.recent_orders if o.id == placed.order_id)
    assert filled.status == "filled" and filled.trade_id == trade.id
    delta = next(v for v in view.venues if v.venue_code == "delta_india")
    assert delta.open_positions == 1 and delta.long_qty == D("0.1") and delta.short_qty == 0

    # an order still waiting when the contract expires is closed as expired
    late = await svc.open_single(acc, buy.model_copy(update={"limit_price": D("400")}))
    svc.clock["now"] = datetime(2027, 1, 30, tzinfo=UTC)
    await svc.match_pending([acc])
    view = await svc.account_view(acc)
    assert next(o for o in view.recent_orders if o.id == late.order_id).status == "expired"
    assert view.reserved_usdt == 0


async def test_sell_with_chosen_leverage(svc):
    from app.schemas.paper import SingleOrderIn

    svc.books = _FakeBooks(svc.ingestion.snapshot)
    acc = await svc.create_account()
    req = SingleOrderIn(key=KEY, venue="coinswitch", side="sell", qty=D("0.25"), leverage=D("5"))
    pv = await svc.preview_single(acc, req)
    # position 47000 x 0.25 = 11750; 5x -> 2350 margin (exchange minimum 741.25, max 15.85x)
    assert pv.position_value_usdt == D("11750") and pv.margin_usdt == D("2350")
    assert pv.exchange_margin_usdt == D("741.25") and pv.max_leverage == D("15.85") and pv.leverage == D("5")
    assert pv.wipeout_underlying == D("27985") and pv.max_loss_usdt == D("9346.25")
    t = (await svc.open_single(acc, req)).trade_id
    view = await svc.account_view(acc)
    assert view.margin_usdt == D("2350")
    leg = next(tr for tr in view.open_trades if tr.id == t).legs[0]
    assert leg.leverage == D("5") and leg.margin_usdt == D("2350")
    assert SingleOrderIn(key=KEY, venue="coinswitch", side="buy", qty=D("1"), leverage=D("5")).leverage is None
