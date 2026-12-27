"""Delta Exchange India public option adapter (REST)."""

from decimal import Decimal

from app.adapters.base import MarketDataAdapter, NormalizedInstrument, NormalizedTicker, OrderBook
from app.adapters.delta_india import parse
from app.adapters.http import PublicHttp
from app.core.timeutil import utc_now
from app.venues.registry import DataSource

OPTION_TYPES = "call_options,put_options"


class DeltaIndiaAdapter(MarketDataAdapter):
    data_source = DataSource.DELTA_INDIA

    def __init__(self, base_url: str):
        self._http = PublicHttp(base_url)
        # symbol -> contract_value, needed to convert ticker sizes (contracts -> underlying)
        self._contract_values: dict[str, Decimal] = {}

    async def _get(self, path: str, params: dict | None = None) -> dict:
        body = await self._http.get_json(path, params)
        if body.get("success") is False:
            raise RuntimeError(f"Delta {path} error: {body.get('error')}")
        return body

    async def fetch_instruments(self, underlying: str) -> list[NormalizedInstrument]:
        out: list[NormalizedInstrument] = []
        after: str | None = None
        for _ in range(20):
            params = {
                "contract_types": OPTION_TYPES,
                "states": "live",
                "page_size": 500,
                "underlying_asset_symbols": underlying,
            }
            if after:
                params["after"] = after
            body = await self._get("/v2/products", params)
            for p in body.get("result", []):
                inst = parse.parse_product(p)
                if inst is not None and inst.underlying == underlying:
                    out.append(inst)
                    self._contract_values[inst.source_symbol] = inst.contract_size
            after = (body.get("meta") or {}).get("after")
            if not after:
                break
        return out

    async def fetch_tickers(self, underlying: str) -> list[NormalizedTicker]:
        body = await self._get(
            "/v2/tickers",
            {"contract_types": OPTION_TYPES, "underlying_asset_symbols": underlying},
        )
        now = utc_now()
        out = []
        for t in body.get("result", []):
            cv = self._contract_values.get(t["symbol"]) or parse.to_decimal(t.get("contract_value"))
            if cv:
                out.append(parse.parse_ticker(t, cv, now))
        return out

    async def fetch_orderbook(self, instrument: NormalizedInstrument, depth: int) -> OrderBook:
        body = await self._get(
            f"/v2/l2orderbook/{instrument.source_symbol}", {"depth": min(depth, 50)}
        )
        return parse.parse_orderbook(
            instrument.source_symbol, body["result"], instrument.contract_size, utc_now()
        )

    async def fetch_settlement_value(self, symbol: str) -> Decimal | None:
        """Official settlement value of an expired option, USD per 1 unit of underlying.

        /v2/products/{symbol} carries `settlement_price` once the contract has settled; for
        options it is the payoff itself (calls max(S-K,0), puts max(K-S,0)). None until settled.
        """
        body = await self._get(f"/v2/products/{symbol}")
        p = body.get("result") or {}
        if p.get("state") not in ("expired", "settled"):
            return None
        return parse.to_decimal(p.get("settlement_price"))

    async def close(self) -> None:
        await self._http.close()
