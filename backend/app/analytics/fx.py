"""INR conversion per venue (pure, Decimal).

Each venue books USD/USDT amounts into INR its own way:

* Delta Exchange India - a FIXED rate published in its user guide (1 USD = 85 INR). Balances
  stay in INR; no market conversion ever happens. Bid = ask = the fixed rate.
* CoinDCX - USDT/INR floats. Its own public ticker (no API key) gives bid/ask, so the rate is
  first-party.
* CoinSwitch, Shark Exchange - USDT/INR also floats, but neither publishes a key-free rate
  (CoinSwitch's ticker needs a signed request, which this project never makes). The CoinDCX
  public USDT/INR quote is used as a PROXY and labelled as such.

Executable side, like every price on the platform:
    paying USD (premium, fees, payoffs owed)  -> buy USDT with INR at the ASK
    receiving USD (premium, payoffs received) -> sell USDT for INR at the BID
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

RateKind = Literal["fixed", "live", "proxy"]

DELTA_FX_SOURCE = "https://guides.delta.exchange/delta-exchange-india-user-guide/account-setup/usd-inr-rate"
COINDCX_FX_SOURCE = "https://api.coindcx.com/exchange/ticker (USDTINR, public)"


@dataclass(frozen=True, slots=True)
class FxRate:
    """INR per 1 USD (or USDT) for one venue."""

    venue_code: str
    pair: str  # "USD/INR" | "USDT/INR"
    bid: Decimal  # INR received per USD sold
    ask: Decimal  # INR paid per USD bought
    kind: RateKind
    source: str
    as_of: datetime | None
    note: str

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / 2

    def to_inr(self, usd: Decimal) -> Decimal:
        """Signed USD cash flow -> signed INR cash flow, at the executable side."""
        return usd * (self.bid if usd >= 0 else self.ask)


@dataclass(frozen=True, slots=True)
class UsdtInrQuote:
    bid: Decimal
    ask: Decimal
    as_of: datetime


def fixed_rate(venue_code: str, rate: Decimal) -> FxRate:
    return FxRate(
        venue_code=venue_code, pair="USD/INR", bid=rate, ask=rate, kind="fixed", source=DELTA_FX_SOURCE,
        as_of=None, note=f"Fixed by the venue: 1 USD = {rate.normalize():f} INR for deposits, balances and P&L.",
    )


def usdt_rate(venue_code: str, q: UsdtInrQuote, first_party: bool) -> FxRate:
    note = (
        "CoinDCX's own public USDT/INR order book."
        if first_party
        else "Proxy: this venue publishes no key-free USDT/INR rate; CoinDCX's public USDT/INR quote is used."
    )
    return FxRate(
        venue_code=venue_code, pair="USDT/INR", bid=q.bid, ask=q.ask,
        kind="live" if first_party else "proxy", source=COINDCX_FX_SOURCE, as_of=q.as_of, note=note,
    )


def venue_rates(
    delta_rate: Decimal, usdt: UsdtInrQuote | None, bybit_venues: list[str]
) -> dict[str, FxRate]:
    """Rates for every venue that has one right now (Bybit-backed venues need a USDT/INR quote)."""
    out = {"delta_india": fixed_rate("delta_india", delta_rate)}
    if usdt is not None:
        for code in bybit_venues:
            out[code] = usdt_rate(code, usdt, first_party=code == "coindcx")
    return out
