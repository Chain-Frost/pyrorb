"""Exact prepared rainfall magnitude and clock helpers shared by exchange writers."""

from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction


class RainfallExportError(ValueError):
    """Malformed, unsupported or ambiguous rainfall source or output selection."""


def bounded_nonnegative_decimal(value: Decimal) -> Decimal:
    """Bound printed decimals to an exactly representable working domain."""
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or abs(exponent) > 30 or value.adjusted() > 30 or value < 0:
        msg = "Rainfall values must be nonnegative finite decimals within the supported precision"
        raise RainfallExportError(msg)
    return value


def prepared_decimal(value: object) -> Decimal:
    if not isinstance(value, Decimal):
        msg = "Prepared interval depths must be Decimal values in mm"
        raise RainfallExportError(msg)
    return bounded_nonnegative_decimal(value)


def seconds_to_hours(seconds: int) -> Decimal:
    """Round each absolute edge, not the step; retain integer seconds in the receipt."""
    with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
        hours = (Decimal(seconds) / Decimal(3600)).quantize(Decimal("0.000000000000001")).normalize()
    # Guard binary64 consumption as well as decimal text precision.
    if abs(Fraction(float(hours)) * 3600 - seconds) > Fraction(1, 1_000_000):
        msg = "Prepared rainfall time cannot be represented within one microsecond"
        raise RainfallExportError(msg)
    return hours
