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
from app.analytics.fx import UsdtInrQuote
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


def _snapshot() -> ScanSnapshot:
    qs = [
        quote(DataSource.DELTA_INDIA, "38000", "P", bid="529", ask="537", bid_qty="2.5", ask_qty="0.257"),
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
        sessionmaker=create_sessionmaker(engine), ingestion=SimpleNamespace(snapshot=_snapshot()), fx_client=None,
        starting_inr=D("200000"), delta_rate=D("85"), margin_rate=D("0.15"), stale_s=60,
    )
    service.fx.usdt = UsdtInrQuote(bid=D("97.27"), ask=D("97.53"), as_of=NOW)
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
    assert view.cash_inr == D("200000") and view.equity_inr == D("200000") and view.pnl_inr == 0

    req = OpenTradeIn(key=KEY, direction="buy_delta", venue="coinswitch", qty=D("0.25"))
    pv = await svc.preview(acc, req)
    assert pv.ok and pv.required_inr == D("183654.9977535") and pv.available_inr == D("200000")
    assert pv.max_qty == D("0.25") and pv.max_affordable_qty == D("0.27")

    too_big = await svc.preview(acc, req.model_copy(update={"qty": D("5")}))
    assert not too_big.ok and "only 0.25" in (too_big.error or "")
    assert (too_big.qty_step, too_big.max_qty, too_big.max_affordable_qty) == (D("0.01"), D("0.25"), D("0.27"))

    trade_id = await svc.open_trade(acc, req)
    view = await svc.account_view(acc)
    assert view.cash_inr == D("203196.8897465")
    assert view.margin_inr == D("171896.625")
    assert view.available_inr == D("31300.2647465")
    t = view.open_trades[0]
    assert (t.buy_on, t.sell_on, t.can_close) == ("Delta Exchange India", "CoinSwitch", True)
    # mark-to-market = closing now: +11123.3975 (Delta) - 15347.0330865 (CoinSwitch)
    assert view.open_value_inr == D("-4223.6355865")
    assert t.pnl_inr == D("-1026.7458400")
    assert t.capital_inr == pv.required_inr  # same capital the preview asked for
    assert t.return_pct == pytest.approx(float(D("-1026.7458400") / D("183654.9977535") * 100))
    assert view.equity_inr == D("198973.2541600")

    with pytest.raises(PaperError, match="needs"):
        await svc.open_trade(acc, req)  # margin already blocks most of the balance

    await svc.close_trade(acc, trade_id)
    view = await svc.account_view(acc)
    assert view.open_trades == [] and view.margin_inr == 0
    closed = view.closed_trades[0]
    assert closed.close_reason == "manual"
    assert closed.pnl_inr == D("-1026.7458400")
    # USD: -135.6365 + 151.39295 + 130.8635 - 157.35705; INR differs because the venues' rates differ
    assert closed.pnl_usd == D("-10.7371")
    assert view.cash_inr == D("198973.2541600")
    assert view.stats.closed == 1 and view.stats.losers == 1
    assert view.stats.capital_closed_inr == D("183654.9977535")
    assert view.stats.return_on_capital_pct == pytest.approx(closed.return_pct)

    with pytest.raises(PaperError, match="already closed"):
        await svc.close_trade(acc, trade_id)

    await svc.reset(acc)
    view = await svc.account_view(acc)
    assert view.cash_inr == D("200000") and view.stats.trades == 0 and view.resets == 1


async def test_auto_settlement_each_leg_at_its_own_expiry(svc, monkeypatch):
    acc = await svc.create_account()
    await svc.open_trade(acc, OpenTradeIn(key=KEY, direction="buy_delta", venue="coinswitch", qty=D("0.01")))

    after = datetime(2027, 1, 29, 12, 10, tzinfo=UTC)  # past Bybit 08:00 and Delta 12:00 (+ grace)
    svc.clock["now"] = after
    svc.fx.usdt = UsdtInrQuote(bid=D("97"), ask=D("98"), as_of=after)

    async def fake_value(leg, now):  # BTC settles at 37000 on both venues -> put worth 1000
        return D("1000"), D("37000"), "official" if leg.source == "delta_india" else "index_twap"

    monkeypatch.setattr(svc, "_settlement_value", fake_value)
    assert await svc.settle_due() == 2
    view = await svc.account_view(acc)
    t = view.closed_trades[0]
    assert t.close_reason == "settled"
    methods = {lg.venue_code: lg.settle_method for lg in t.legs}
    assert methods == {"delta_india": "official", "coinswitch": "index_twap"}
    # long Delta receives 1000 x 0.01 = 10 USD at 85; short CoinSwitch pays 10 USD at ask 98 (+ fees)
    delta_leg = next(lg for lg in t.legs if lg.venue_code == "delta_india")
    assert delta_leg.exit_cash_usd < D("10") and delta_leg.exit_fx == D("85")
    cs_leg = next(lg for lg in t.legs if lg.venue_code == "coinswitch")
    assert cs_leg.exit_cash_usd < D("-10") and cs_leg.exit_fx == D("98")
    assert view.margin_inr == 0
    assert await svc.settle_due() == 0  # idempotent
