"""Alert rules against scanner rows (pure: no I/O).

A rule fires for a Cross Scanner row when every filter passes. The same opportunity
(rule, pair key, direction) is not sent again within the rule's cooldown, and one scan sends
at most MAX_PER_RULE_PER_SCAN rows per rule (the best by net profit at size), and no rule sends
more than MAX_PER_RULE_PER_HOUR in a rolling hour, so a loose rule cannot flood the chat.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

MAX_PER_RULE_PER_SCAN = 3
MAX_PER_RULE_PER_HOUR = 20


@dataclass(frozen=True, slots=True)
class RuleSpec:
    asset: str  # ALL | BTC | ETH | XAUT
    option_type: str  # ALL | C | P
    min_roi_pct: float  # return on capital (premium + fees + short margin), %
    min_net_usdt: Decimal  # net profit at the executable size
    min_qty: Decimal  # executable size, underlying units
    min_live_s: int  # continuously live for at least this long
    max_days: int | None  # only when the later leg settles within N days
    cooldown_min: int


@dataclass(frozen=True, slots=True)
class Candidate:
    key: str
    direction: str
    asset: str
    option_type: str
    net: Decimal  # per unit, after fees
    roc_pct: float | None
    net_at_qty: Decimal | None
    max_qty: Decimal | None
    live_for_s: float | None
    days_to_settle: float


def matches(rule: RuleSpec, c: Candidate) -> bool:
    if c.net <= 0:
        return False
    if rule.asset != "ALL" and c.asset != rule.asset:
        return False
    if rule.option_type != "ALL" and c.option_type != rule.option_type:
        return False
    if c.roc_pct is None or c.roc_pct < rule.min_roi_pct:
        return False
    if rule.min_net_usdt > 0 and (c.net_at_qty is None or c.net_at_qty < rule.min_net_usdt):
        return False
    if rule.min_qty > 0 and (c.max_qty is None or c.max_qty < rule.min_qty):
        return False
    if rule.min_live_s > 0 and (c.live_for_s is None or c.live_for_s < rule.min_live_s):
        return False
    return not (rule.max_days is not None and c.days_to_settle > rule.max_days)


def cooled_down(last_sent: datetime | None, now: datetime, cooldown_min: int) -> bool:
    return last_sent is None or now - last_sent >= timedelta(minutes=cooldown_min)


def pick(rule: RuleSpec, candidates: list[Candidate], last_sent: dict[tuple[str, str], datetime],
         now: datetime, sent_last_hour: int = 0) -> list[Candidate]:
    """Rows to send now for one rule: matching, out of cooldown, best first, capped."""
    budget = min(MAX_PER_RULE_PER_SCAN, MAX_PER_RULE_PER_HOUR - sent_last_hour)
    if budget <= 0:
        return []
    hits = [c for c in candidates
            if matches(rule, c) and cooled_down(last_sent.get((c.key, c.direction)), now, rule.cooldown_min)]
    hits.sort(key=lambda c: (c.net_at_qty if c.net_at_qty is not None else c.net), reverse=True)
    return hits[:budget]
