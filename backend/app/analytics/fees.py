"""Venue fee profiles and fee calculations (pure, Decimal).

All fees are computed per 1 unit of underlying (1 BTC / 1 ETH / 1 XAUT) and scale
linearly with quantity.

Trading fee (crossing the spread = taker):
    fee = min(taker_rate x index_price, premium_cap x option_price)      [per unit]
Settlement / delivery fee at expiry (cash-settled options):
    fee = min(delivery_rate x index_price, delivery_cap x settlement_value)
    - OTM options settle at 0, so the cap makes their fee 0.
    - CoinSwitch / Shark / CoinDCX charge no delivery fee on daily expiries.
GST (18%) is added on top unless the profile's rates already include it.

Sources and verification status are carried on every profile so the UI can show
which numbers are confirmed and which are assumptions.
"""

from dataclasses import dataclass
from decimal import Decimal

ZERO = Decimal("0")
ONE = Decimal("1")


@dataclass(frozen=True, slots=True)
class FeeProfile:
    venue_code: str
    label: str
    taker_rate: Decimal  # fraction of index notional
    maker_rate: Decimal
    premium_cap: Decimal  # fraction of option premium (trading fee cap)
    delivery_rate: Decimal  # fraction of index notional at settlement
    delivery_cap: Decimal  # fraction of settlement value
    daily_delivery_exempt: bool
    gst_rate: Decimal
    gst_included: bool  # True if the rates above already include GST
    verified: bool
    source: str
    notes: str

    @property
    def gst_multiplier(self) -> Decimal:
        return ONE if self.gst_included else ONE + self.gst_rate


GST = Decimal("0.18")

FEE_PROFILES: dict[str, FeeProfile] = {
    "delta_india": FeeProfile(
        venue_code="delta_india",
        label="Delta Exchange India",
        taker_rate=Decimal("0.0001"),
        maker_rate=Decimal("0.0001"),
        premium_cap=Decimal("0.035"),
        # "Settlement fee applies to all open contracts at the time of settlement
        # (Taker Fees will be charged)" - same rate and cap as trading.
        delivery_rate=Decimal("0.0001"),
        delivery_cap=Decimal("0.035"),
        daily_delivery_exempt=False,
        gst_rate=GST,
        gst_included=False,
        verified=True,
        source="https://www.delta.exchange/fees ; live product field taker_commission_rate=0.0001, "
        "product_specs.premium_commission_rate=0.035",
        notes="3.5% premium cap shown with 10% struck through (may be promotional).",
    ),
    "coinswitch": FeeProfile(
        venue_code="coinswitch",
        label="CoinSwitch",
        # Front-end defaults maker_fee 1534e-7, taker_fee 2006e-7 (GST-inclusive per analysis).
        taker_rate=Decimal("0.0002006"),
        maker_rate=Decimal("0.0001534"),
        premium_cap=Decimal("0.07"),  # ASSUMED = Bybit cap (not published by CoinSwitch)
        delivery_rate=Decimal("0.00015"),  # ASSUMED = Bybit delivery fee
        delivery_cap=Decimal("0.125"),
        daily_delivery_exempt=True,
        gst_rate=GST,
        gst_included=True,
        verified=False,
        source="docs/exchange-feasibility/liquidity_source_coinswitch.md ; "
        "https://coinswitch.co/pro/crypto-options-trading ('0.015% - 0.020%')",
        notes="Trading rates from CoinSwitch web-app defaults; caps and delivery fee assumed "
        "equal to the shared options order book's published values. Confirm with CoinSwitch.",
    ),
    "shark_exchange": FeeProfile(
        venue_code="shark_exchange",
        label="Shark Exchange",
        taker_rate=Decimal("0.00012"),  # help centre 0.012% (fee page says 0.010%) - conservative
        maker_rate=Decimal("0.00012"),
        premium_cap=Decimal("0.125"),  # help centre 12.5% (fee page says 5%) - conservative
        delivery_rate=Decimal("0.00015"),
        delivery_cap=Decimal("0.125"),
        daily_delivery_exempt=True,
        gst_rate=GST,
        gst_included=False,
        verified=False,
        source="https://support.sharkexchange.in/support/solutions/articles/1120000043498 ; "
        "https://sharkexchange.in/fee-structure",
        notes="Official Shark pages conflict (0.010% vs 0.012%, cap 5% vs 12.5%); the higher-fee "
        "reading is used.",
    ),
    "coindcx": FeeProfile(
        venue_code="coindcx",
        label="CoinDCX",
        taker_rate=Decimal("0.0001"),  # 0.01% maker/taker on notional (refunds ignored)
        maker_rate=Decimal("0.0001"),
        premium_cap=Decimal("0.07"),  # ASSUMED = Bybit cap (not published by CoinDCX)
        delivery_rate=Decimal("0.000127"),  # help centre 0.0127% BTC/ETH (ex-GST)
        delivery_cap=Decimal("0.125"),
        daily_delivery_exempt=True,
        gst_rate=GST,
        gst_included=False,
        verified=False,
        source="docs/exchange-feasibility/coindcx.md ; liquidity_source_coindcx.md",
        notes="Daily refunds that make fees ~0% up to 1M USDT notional are ignored (conservative). "
        "Trading-fee cap assumed equal to the shared options order book's (7%).",
    ),
    "bybit": FeeProfile(
        venue_code="bybit",
        label="Bybit (reference)",
        taker_rate=Decimal("0.0003"),
        maker_rate=Decimal("0.0002"),
        premium_cap=Decimal("0.07"),
        delivery_rate=Decimal("0.00015"),
        delivery_cap=Decimal("0.125"),
        daily_delivery_exempt=True,
        gst_rate=GST,
        gst_included=False,
        verified=True,
        source="https://www.bybit.com/en/help-center/article/Bybit-Option-Fees-Explained",
        notes="Reference only - Bybit data is displayed under Indian venue names.",
    ),
}


def get_fee_profile(venue_code: str) -> FeeProfile:
    try:
        return FEE_PROFILES[venue_code]
    except KeyError as exc:
        raise KeyError(f"no fee profile for venue {venue_code!r}") from exc


@dataclass(frozen=True, slots=True)
class FeeBreakdown:
    """Per-unit fee for one leg, with the numbers needed to show the formula."""

    notional_fee: Decimal  # rate x index
    cap_fee: Decimal  # cap x premium (or settlement value)
    fee_before_gst: Decimal  # min of the two
    gst: Decimal
    total: Decimal
    capped: bool


def _breakdown(rate: Decimal, cap: Decimal, index: Decimal, value: Decimal, p: FeeProfile):
    notional_fee = rate * index
    cap_fee = cap * value
    base = min(notional_fee, cap_fee)
    total = base * p.gst_multiplier
    return FeeBreakdown(
        notional_fee=notional_fee,
        cap_fee=cap_fee,
        fee_before_gst=base,
        gst=total - base,
        total=total,
        capped=cap_fee < notional_fee,
    )


def trading_fee(p: FeeProfile, option_price: Decimal, index_price: Decimal) -> FeeBreakdown:
    return _breakdown(p.taker_rate, p.premium_cap, index_price, option_price, p)


def maker_fee(p: FeeProfile, option_price: Decimal, index_price: Decimal) -> FeeBreakdown:
    """Fee for a resting (limit) order that another trader fills: maker rate, same premium cap."""
    return _breakdown(p.maker_rate, p.premium_cap, index_price, option_price, p)


def settlement_fee(
    p: FeeProfile,
    settlement_value: Decimal,
    index_price: Decimal,
    is_daily: bool,
    delivery_rate_override: Decimal | None = None,
) -> FeeBreakdown:
    if is_daily and p.daily_delivery_exempt:
        return FeeBreakdown(ZERO, ZERO, ZERO, ZERO, ZERO, False)
    rate = delivery_rate_override if delivery_rate_override is not None else p.delivery_rate
    return _breakdown(rate, p.delivery_cap, index_price, max(settlement_value, ZERO), p)
