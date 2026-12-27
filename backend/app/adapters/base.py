"""Exchange-agnostic adapter contract and normalised market-data types.

Normalisation rules (every adapter must follow them):
    - prices are per 1 unit of underlying (1 BTC / 1 ETH / 1 XAUT), quoted in USD(T)
    - sizes/quantities are in underlying units (Delta's contract counts are converted)
    - timestamps are timezone-aware UTC
    - money is Decimal
"""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.venues.registry import DataSource

OptionType = Literal["C", "P"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class NormalizedInstrument(_Frozen):
    data_source: DataSource
    source_symbol: str
    underlying: str
    kind: Literal["option", "perpetual", "future"] = "option"
    option_type: OptionType | None = None
    strike: Decimal | None = None
    expiry: AwareDatetime | None = None  # settlement time
    launch_time: AwareDatetime | None = None
    contract_size: Decimal  # underlying units per contract
    lot_step: Decimal  # smallest tradable increment, underlying units
    min_qty: Decimal  # minimum order, underlying units
    tick_size: Decimal | None = None
    quote_currency: str
    settle_currency: str
    delivery_fee_rate: Decimal | None = None  # per-instrument override if the venue publishes it


class NormalizedTicker(_Frozen):
    data_source: DataSource
    source_symbol: str
    time: AwareDatetime
    best_bid: Decimal | None = None
    best_bid_size: Decimal | None = None  # underlying units
    best_ask: Decimal | None = None
    best_ask_size: Decimal | None = None
    mark_price: Decimal | None = None
    index_price: Decimal | None = None  # spot index
    underlying_price: Decimal | None = None  # forward/underlying used by the venue
    bid_iv: Decimal | None = None  # fraction (0.6 = 60%)
    ask_iv: Decimal | None = None
    mark_iv: Decimal | None = None
    delta: Decimal | None = None
    gamma: Decimal | None = None
    vega: Decimal | None = None
    theta: Decimal | None = None
    rho: Decimal | None = None


class OrderBookLevel(_Frozen):
    price: Decimal
    size: Decimal  # underlying units


class OrderBook(_Frozen):
    data_source: DataSource
    source_symbol: str
    time: AwareDatetime
    bids: list[OrderBookLevel]
    asks: list[OrderBookLevel]


class MarketDataAdapter(ABC):
    """Read-only public market-data adapter for one data source."""

    data_source: DataSource

    @abstractmethod
    async def fetch_instruments(self, underlying: str) -> list[NormalizedInstrument]: ...

    @abstractmethod
    async def fetch_tickers(self, underlying: str) -> list[NormalizedTicker]: ...

    @abstractmethod
    async def fetch_orderbook(self, instrument: NormalizedInstrument, depth: int) -> OrderBook: ...

    async def close(self) -> None:  # noqa: B027 - optional hook
        return None
