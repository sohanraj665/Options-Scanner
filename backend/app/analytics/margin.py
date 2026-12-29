"""Margin and return-on-capital maths for a sold (short) option leg (pure, Decimal).

Short-option initial margin follows Bybit's published USDT-options formula
(help centre "Initial and Maintenance Margin Calculation (Options)", updated 2026-05-22):

    OTM amount   call = max(0, strike - index)        put = max(0, index - strike)
    IM'          = max(MaxIM x index - OTM, MinIM x index) + max(entry price, mark)
    MM           = max(MM x index, MM x mark) + mark + liquidation fee rate x index
    position IM  = max(IM', MM)                                            (per unit)

Factors per asset (Bybit "Factors List"): BTC MM 3% / MaxIM 10% / MinIM 5%,
ETH 5% / 10% / 5%, XAUT 7.5% / 15% / 10%; liquidation fee rate 0.2%.

CoinSwitch (OBSERVED, not published): selling 1 ETH of an option on CoinSwitch blocked about
190-195 USDT at ETH ~ 1,547 (user observation, 2026-12-28), i.e. ~12.5% of the index notional,
far above Bybit's 5% floor for an out-of-the-money option. CoinSwitch ETH legs therefore use
max(Bybit formula, 12.5% x index) per unit. Other CoinSwitch assets (not observed yet), Shark
Exchange and CoinDCX keep the Bybit formula.

Delta Exchange India does not publish an option-specific margin formula, so a short leg on
Delta uses the same rule (ASSUMPTION, labelled in the UI). Deeper out-of-the-money options
need less margin, which is what both venues' risk engines do.

Return on capital:
    capital per unit = premium paid on the long leg + trading fees of both legs + short margin
    return %         = net edge / capital x 100
    annualised %     = return % x 365 / days to the last settlement   (simple, not compounded)
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_DOWN, Decimal

ZERO = Decimal(0)
SECONDS_PER_DAY = Decimal(86400)
DAYS_PER_YEAR = Decimal(365)
LIQUIDATION_FEE_RATE = Decimal("0.002")


@dataclass(frozen=True, slots=True)
class MarginFactors:
    mm: Decimal
    max_im: Decimal
    min_im: Decimal


FACTORS: dict[str, MarginFactors] = {
    "BTC": MarginFactors(Decimal("0.03"), Decimal("0.10"), Decimal("0.05")),
    "ETH": MarginFactors(Decimal("0.05"), Decimal("0.10"), Decimal("0.05")),
    "XAUT": MarginFactors(Decimal("0.075"), Decimal("0.15"), Decimal("0.10")),
}
# Unknown asset: the most conservative factors in the table above.
FALLBACK = MarginFactors(Decimal("0.075"), Decimal("0.15"), Decimal("0.10"))


def factors_for(underlying: str) -> MarginFactors:
    return FACTORS.get(underlying.upper(), FALLBACK)


def otm_amount(option_type: str, strike: Decimal, index: Decimal) -> Decimal:
    diff = strike - index if option_type == "C" else index - strike
    return max(diff, ZERO)


def short_margin_per_unit(
    underlying: str, option_type: str, strike: Decimal, index: Decimal, price: Decimal,
    mark: Decimal | None,
) -> Decimal:
    """Initial margin (USD per unit of underlying) for selling one option at `price`."""
    f = factors_for(underlying)
    m = mark if mark is not None else price
    otm = otm_amount(option_type, strike, index)
    im = max(f.max_im * index - otm, f.min_im * index) + max(price, m)
    mm = max(f.mm * index, f.mm * m) + m + LIQUIDATION_FEE_RATE * index
    return max(im, mm)


# Observed venue floors on top of the Bybit formula: (venue, asset) -> fraction of index per unit.
NOTIONAL_FLOOR: dict[tuple[str, str], Decimal] = {("coinswitch", "ETH"): Decimal("0.125")}


def venue_short_margin_per_unit(
    venue_code: str, underlying: str, option_type: str, strike: Decimal, index: Decimal, price: Decimal,
    mark: Decimal | None,
) -> Decimal:
    """Short margin per unit on a given venue: Bybit's formula, raised to the venue's observed floor."""
    base = short_margin_per_unit(underlying, option_type, strike, index, price, mark)
    floor = NOTIONAL_FLOOR.get((venue_code, underlying.upper()))
    return max(base, floor * index) if floor is not None else base


def margin_basis(venue_code: str, underlying: str) -> str:
    if (venue_code, underlying.upper()) in NOTIONAL_FLOOR:
        return "max(standard options margin formula, 12.5% x index): observed on CoinSwitch, not published"
    if venue_code == "delta_india":
        return "standard options margin formula (assumed; Delta India publishes none)"
    return "standard options margin formula"


# ------------------------------------------------------------------ user-chosen leverage (short leg)
LEVERAGE_Q = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class LeverageRisk:
    """Margin, position value and risk of a sold option at a chosen leverage.

    position value = index x qty. The exchange formula sets the minimum margin, so the highest
    leverage allowed is position value / minimum margin. Choosing a lower leverage posts more
    margin: margin = max(position value / leverage, minimum margin).
    """

    position_value: Decimal
    exchange_margin: Decimal  # minimum, from the exchange formula
    max_leverage: Decimal
    leverage: Decimal  # effective: position value / margin
    margin: Decimal
    capped: bool  # the requested leverage was above the maximum, so the minimum margin is used
    wipeout_underlying: Decimal | None  # underlying at expiry where the loss equals the margin posted
    wipeout_distance_pct: float | None  # how far that is from the index, % (negative = below)
    max_loss: Decimal | None  # puts: (strike - premium) x qty if the underlying goes to 0; calls: unlimited


def short_leverage(
    option_type: str, strike: Decimal, index: Decimal, price: Decimal, qty: Decimal,
    exchange_margin: Decimal, leverage: Decimal | None,
) -> LeverageRisk:
    """Leverage maths for selling qty options at `price` (leverage None = the exchange minimum)."""
    if leverage is not None and leverage <= 0:
        raise ValueError("leverage must be positive")
    position = index * qty
    max_lev = (position / exchange_margin).quantize(LEVERAGE_Q, ROUND_DOWN) if exchange_margin > 0 else Decimal(0)
    wanted = position / leverage if leverage is not None else exchange_margin
    capped = wanted < exchange_margin
    margin = max(wanted, exchange_margin)
    eff = (position / margin).quantize(LEVERAGE_Q, ROUND_DOWN) if margin > 0 else Decimal(0)
    # at expiry the short pays intrinsic and keeps the premium: loss = intrinsic - price per unit
    buffer = price + (margin / qty if qty > 0 else ZERO)
    wipe: Decimal | None = strike - buffer if option_type == "P" else strike + buffer
    if wipe is not None and wipe <= 0:
        wipe = None  # a put that can never lose more than the margin posted
    dist = float((wipe / index - 1) * 100) if wipe is not None and index > 0 else None
    max_loss = max(strike - price, ZERO) * qty if option_type == "P" else None
    return LeverageRisk(position, exchange_margin, max_lev, eff, margin, capped, wipe, dist, max_loss)


def capital_per_unit(premium_paid: Decimal, trading_fees: Decimal, margin: Decimal) -> Decimal:
    return premium_paid + trading_fees + margin


def return_on_capital_pct(net: Decimal, capital: Decimal) -> float | None:
    if capital <= 0:
        return None
    return float(net / capital * 100)


def days_between(start: datetime, end: datetime) -> Decimal:
    return Decimal(str((end - start).total_seconds())) / SECONDS_PER_DAY


def annualized_pct(ret_pct: float | None, days: Decimal) -> float | None:
    """Simple annualisation (not compounded). None when undefined or under one hour left."""
    if ret_pct is None or days * 24 < 1:
        return None
    return ret_pct * float(DAYS_PER_YEAR / days)
