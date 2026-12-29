"""Venue registry: the single source of truth for which venues the platform shows.

Two separate ideas are kept apart on purpose:

* **DataSource** - where market data is actually collected from (only Bybit and
  Delta Exchange India expose usable public options APIs).
* **Venue** - the name shown to the user. Indian exchanges whose options liquidity
  research traces back to Bybit (CoinSwitch, Shark Exchange, CoinDCX) are shown under
  their own names, but their data source stays `bybit` and the evidence confidence is
  always exposed so the UI never presents Bybit prices as first-party quotes from those
  apps. Venue fees + GST live in app.analytics.fees.

Evidence: docs/exchange-feasibility/liquidity_source_*.md (researched 2026-12-23..26).
"""

from dataclasses import dataclass
from enum import StrEnum


class DataSource(StrEnum):
    BYBIT = "bybit"
    DELTA_INDIA = "delta_india"


class SourceConfidence(StrEnum):
    DIRECT = "direct"  # the venue's own public API
    HIGH = "high"  # strong evidence the venue routes to this data source
    MEDIUM = "medium"  # circumstantial evidence only


_CONFIDENCE_RANK = {
    SourceConfidence.DIRECT: 3,
    SourceConfidence.HIGH: 2,
    SourceConfidence.MEDIUM: 1,
}

# User-facing labels. The UI never names the upstream feed behind the Indian venues; it shows
# the venue names and says the prices come from their shared options order book.
DATA_SOURCE_LABELS = {
    DataSource.BYBIT: "CoinSwitch / Shark / CoinDCX order book",
    DataSource.DELTA_INDIA: "Delta Exchange India",
}


@dataclass(frozen=True, slots=True)
class VenueProfile:
    code: str
    display_name: str
    data_source: DataSource
    source_confidence: SourceConfidence
    option_underlyings: tuple[str, ...]
    evidence_doc: str
    note: str
    is_active: bool = True

    @property
    def is_proxy(self) -> bool:
        """True when data comes from another venue's feed rather than the venue itself."""
        return self.source_confidence is not SourceConfidence.DIRECT


VENUES: tuple[VenueProfile, ...] = (
    VenueProfile(
        code="delta_india",
        display_name="Delta Exchange India",
        data_source=DataSource.DELTA_INDIA,
        source_confidence=SourceConfidence.DIRECT,
        option_underlyings=("BTC", "ETH", "XAUT"),
        evidence_doc="docs/exchange-feasibility/delta_exchange.md",
        note="Own order book via public REST and WebSocket API.",
    ),
    VenueProfile(
        code="coinswitch",
        display_name="CoinSwitch",
        data_source=DataSource.BYBIT,
        source_confidence=SourceConfidence.HIGH,
        option_underlyings=("BTC", "ETH", "XAUT"),
        evidence_doc="docs/exchange-feasibility/liquidity_source_coinswitch.md",
        note="Prices from the shared options order book CoinSwitch uses; lot sizes match.",
    ),
    VenueProfile(
        code="shark_exchange",
        display_name="Shark Exchange",
        data_source=DataSource.BYBIT,
        source_confidence=SourceConfidence.MEDIUM,
        option_underlyings=("BTC", "ETH"),
        evidence_doc="docs/exchange-feasibility/liquidity_source_shark_exchange.md",
        note="Pi42 engine using the shared options order book's data schema; routing unproven; "
        "no XAUT options.",
    ),
    VenueProfile(
        code="coindcx",
        display_name="CoinDCX",
        data_source=DataSource.BYBIT,
        source_confidence=SourceConfidence.MEDIUM,
        option_underlyings=("BTC", "ETH", "XAUT"),
        evidence_doc="docs/exchange-feasibility/liquidity_source_coindcx.md",
        note="Broker to unnamed third-party exchanges (ToU H.6); GST-adjusted fees match the "
        "shared options order book.",
    ),
)


def active_venues() -> list[VenueProfile]:
    return [v for v in VENUES if v.is_active]


def get_venue(code: str) -> VenueProfile:
    for v in VENUES:
        if v.code == code:
            return v
    raise KeyError(code)


def venues_for_source(source: DataSource) -> list[VenueProfile]:
    return sorted(
        (v for v in active_venues() if v.data_source is source),
        key=lambda v: _CONFIDENCE_RANK[v.source_confidence],
        reverse=True,
    )


def primary_venue_for_source(source: DataSource) -> VenueProfile:
    """The Indian venue that best matches a data source (Bybit -> CoinSwitch)."""
    candidates = venues_for_source(source)
    if not candidates:
        raise LookupError(f"no active venue for data source {source}")
    return candidates[0]
