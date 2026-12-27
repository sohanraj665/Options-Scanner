"""CoinDCX public USDT/INR ticker (no API key). Used only for INR conversion in paper trading.

GET /exchange/ticker returns every spot market; the USDTINR entry carries bid/ask/timestamp.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from app.adapters.http import PublicHttp
from app.analytics.money import to_decimal

MARKET = "USDTINR"


@dataclass(frozen=True, slots=True)
class UsdtInrTicker:
    bid: Decimal
    ask: Decimal
    time: datetime


def parse_usdt_inr(rows: list[dict], now: datetime) -> UsdtInrTicker:
    row = next((r for r in rows if r.get("market") == MARKET), None)
    if row is None:
        raise ValueError("USDTINR missing from CoinDCX ticker")
    bid, ask = to_decimal(row.get("bid")), to_decimal(row.get("ask"))
    if bid is None or ask is None or bid <= 0 or ask < bid:
        raise ValueError(f"bad USDTINR quote bid={row.get('bid')} ask={row.get('ask')}")
    ts = row.get("timestamp")
    when = datetime.fromtimestamp(int(ts), UTC) if ts else now
    return UsdtInrTicker(bid=bid, ask=ask, time=when)


class CoinDcxFx:
    def __init__(self, base_url: str):
        self._http = PublicHttp(base_url, timeout_s=15.0)

    async def fetch_usdt_inr(self, now: datetime) -> UsdtInrTicker:
        rows = await self._http.get_json("/exchange/ticker")
        if not isinstance(rows, list):
            raise ValueError("unexpected CoinDCX ticker payload")
        return parse_usdt_inr(rows, now)

    async def close(self) -> None:
        await self._http.close()
