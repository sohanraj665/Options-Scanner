"""Black-76 pricing, greeks and implied volatility for European options on a forward.

Model outputs (IV, greeks) are computed in float64 - they are estimates, not money.
Conventions (same for every venue, so cross-venue numbers are comparable):
    - zero interest rate (crypto option premia are settled at expiry-equivalent)
    - T in years, ACT/365
    - vega per 1 volatility point (0.01), theta per calendar day
"""

import math
from dataclasses import dataclass

from scipy.optimize import brentq

MIN_T = 1e-8
IV_LOW, IV_HIGH = 1e-4, 10.0
_SQRT2 = math.sqrt(2.0)
_INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)


class norm:  # noqa: N801 - tiny, fast stand-in for scipy.stats.norm (called ~100k times/cycle)
    @staticmethod
    def cdf(x: float) -> float:
        return 0.5 * (1.0 + math.erf(x / _SQRT2))

    @staticmethod
    def pdf(x: float) -> float:
        return _INV_SQRT_2PI * math.exp(-0.5 * x * x)


@dataclass(frozen=True, slots=True)
class Greeks:
    price: float
    delta: float
    gamma: float
    vega: float  # per 1 vol point
    theta: float  # per day


def _d1d2(f: float, k: float, t: float, sigma: float) -> tuple[float, float]:
    vs = sigma * math.sqrt(t)
    d1 = (math.log(f / k) + 0.5 * vs * vs) / vs
    return d1, d1 - vs


def price(f: float, k: float, t: float, sigma: float, is_call: bool) -> float:
    if t <= MIN_T or sigma <= 0:
        return max(f - k, 0.0) if is_call else max(k - f, 0.0)
    d1, d2 = _d1d2(f, k, t, sigma)
    if is_call:
        return f * norm.cdf(d1) - k * norm.cdf(d2)
    return k * norm.cdf(-d2) - f * norm.cdf(-d1)


def greeks(f: float, k: float, t: float, sigma: float, is_call: bool) -> Greeks:
    p = price(f, k, t, sigma, is_call)
    if t <= MIN_T or sigma <= 0:
        itm = (f > k) if is_call else (f < k)
        delta = (1.0 if is_call else -1.0) if itm else 0.0
        return Greeks(p, delta, 0.0, 0.0, 0.0)
    d1, _ = _d1d2(f, k, t, sigma)
    sqrt_t = math.sqrt(t)
    pdf = norm.pdf(d1)
    delta = norm.cdf(d1) if is_call else norm.cdf(d1) - 1.0
    gamma = pdf / (f * sigma * sqrt_t)
    vega = f * pdf * sqrt_t / 100.0
    theta = -(f * pdf * sigma) / (2.0 * sqrt_t) / 365.0
    return Greeks(p, delta, gamma, vega, theta)


def implied_vol(
    option_price: float, f: float, k: float, t: float, is_call: bool
) -> float | None:
    """Implied volatility, or None when the price is outside no-arbitrage bounds."""
    if option_price is None or option_price <= 0 or f <= 0 or k <= 0 or t <= MIN_T:
        return None
    intrinsic = max(f - k, 0.0) if is_call else max(k - f, 0.0)
    upper = f if is_call else k
    if option_price <= intrinsic + 1e-12 or option_price >= upper:
        return None

    def objective(s: float) -> float:
        return price(f, k, t, s, is_call) - option_price

    try:
        if objective(IV_LOW) > 0 or objective(IV_HIGH) < 0:
            return None
        return brentq(objective, IV_LOW, IV_HIGH, xtol=1e-7, maxiter=200)
    except (ValueError, RuntimeError):
        return None
