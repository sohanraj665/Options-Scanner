"""Bybit public v5 option adapter (REST)."""

from app.adapters.base import MarketDataAdapter, NormalizedInstrument, NormalizedTicker, OrderBook
from app.adapters.bybit import parse
from app.adapters.http import PublicHttp
from app.core.timeutil import utc_now
from app.venues.registry import DataSource


class BybitAdapter(MarketDataAdapter):
    data_source = DataSource.BYBIT

    def __init__(self, base_url: str):
        self._http = PublicHttp(base_url)

    async def _get(self, path: str, params: dict) -> dict:
        body = await self._http.get_json(path, params)
        if body.get("retCode") != 0:
            raise RuntimeError(f"Bybit {path} retCode={body.get('retCode')} {body.get('retMsg')}")
        return body["result"]

    async def fetch_instruments(self, underlying: str) -> list[NormalizedInstrument]:
        out: list[NormalizedInstrument] = []
        cursor = ""
        for _ in range(20):  # hard stop on pagination
            params = {"category": "option", "baseCoin": underlying, "limit": 1000}
            if cursor:
                params["cursor"] = cursor
            result = await self._get("/v5/market/instruments-info", params)
            for row in result.get("list", []):
                inst = parse.parse_instrument(row)
                if inst is not None:
                    out.append(inst)
            cursor = result.get("nextPageCursor") or ""
            if not cursor:
                break
        return out

    async def fetch_tickers(self, underlying: str) -> list[NormalizedTicker]:
        result = await self._get("/v5/market/tickers", {"category": "option", "baseCoin": underlying})
        now = utc_now()
        return [parse.parse_ticker(row, now) for row in result.get("list", [])]

    async def fetch_orderbook(self, instrument: NormalizedInstrument, depth: int) -> OrderBook:
        result = await self._get(
            "/v5/market/orderbook",
            {"category": "option", "symbol": instrument.source_symbol, "limit": min(depth, 25)},
        )
        return parse.parse_orderbook(instrument.source_symbol, result, utc_now())

    async def close(self) -> None:
        await self._http.close()
