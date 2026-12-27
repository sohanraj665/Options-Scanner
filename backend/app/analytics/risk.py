"""Settlement-gap risk for cross-venue trades.

Delta Exchange India settles BTC/ETH options at 12:00 UTC (XAUT 16:00 UTC) on the
30-minute TWAP of its own index; Bybit settles at 08:00 UTC. A "same expiry" pair is
therefore not a closed position: after the earlier venue settles, the later leg stays
open for the gap. Its P&L over the gap is approximately delta x dS, so the one-sigma
risk per unit of underlying is

    gap_risk_1sigma = |delta_open_leg| x S x sigma x sqrt(gap_years)

This is a linear (delta) approximation; near expiry gamma makes the true distribution
wider, so it is shown as an estimate.
"""

import math
from datetime import datetime

SECONDS_PER_YEAR = 365.0 * 24 * 3600


def gap_years(t1: datetime, t2: datetime) -> float:
    return abs((t2 - t1).total_seconds()) / SECONDS_PER_YEAR


def gap_risk_1sigma(delta_open_leg: float, spot: float, sigma: float, years: float) -> float:
    if years <= 0 or sigma <= 0 or spot <= 0:
        return 0.0
    return abs(delta_open_leg) * spot * sigma * math.sqrt(years)
