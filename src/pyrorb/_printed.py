"""Exact native print intervals. Decimal text and stored binary values stay distinct."""

from decimal import Context, Decimal, DecimalException, Inexact

from .rorb_readers.reader_types import exact_number

_DECIMAL_RANGE = Context()


def report_number(token: str) -> Decimal:
    """Reject exponents outside the reporting range before expanding an exact number."""
    value = exact_number(token)
    if int(value.as_tuple().exponent) < _DECIMAL_RANGE.Emin or value.adjusted() > _DECIMAL_RANGE.Emax:
        message = "Scalar exceeds the supported decimal exponent range"
        raise ValueError(message)
    return value


def printed_value(token: str, *, label: str = "Scalar") -> Decimal:
    """Retain all printed digits, including trailing zeroes and Fortran exponents."""
    if token != token.strip():
        message = f"{label} must retain one complete original numeric token"
        raise ValueError(message)
    try:
        value = report_number(token)
    except ValueError as exc:
        message = f"{label} must be finite and nonnegative within the supported decimal range"
        raise ValueError(message) from exc
    if value < 0:
        message = f"{label} must be finite and nonnegative"
        raise ValueError(message)
    return value


def half_print_unit(value: Decimal) -> Decimal:
    """Form 5 * 10^(exponent - 1) without any arithmetic in the caller's context."""
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int):
        message = "Scalar has no finite decimal precision"
        raise TypeError(message)
    return Decimal((0, (5,), exponent - 1))


def print_interval(value: Decimal) -> tuple[Decimal, Decimal]:
    """Inclusive physical interval. One additional digit represents both endpoints exactly."""
    if value < 0:
        message = "Scalar must be nonnegative"
        raise ValueError(message)
    context = Context(prec=len(value.as_tuple().digits) + 1)
    context.traps[Inexact] = True
    try:
        half = half_print_unit(value)
        return max(Decimal(0), context.subtract(value, half)), context.add(value, half)
    except DecimalException as exc:
        message = "Scalar print interval is outside the supported decimal range"
        raise ValueError(message) from exc
