"""Decimal helpers for monetary values. Never construct Decimals from binary floats."""

from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

DEFAULT_QUANTUM = Decimal("0.000000000001")  # matches NUMERIC(28, 12)


def to_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Parse exchange values safely.

    Exchanges send numbers as strings ("949.61"), and sometimes "" or "0" for missing.
    Floats go through ``repr`` so 0.1 becomes Decimal("0.1"), not 0.1000000000000000055...
    """
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        value = repr(value)
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"non-finite number: {value!r}")
    return d


def quantize(value: Decimal, quantum: Decimal = DEFAULT_QUANTUM) -> Decimal:
    return value.quantize(quantum, rounding=ROUND_HALF_EVEN)
