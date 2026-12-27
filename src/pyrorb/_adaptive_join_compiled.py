"""Opt-in packed adaptive confluence on the common dyadic refinement."""

from __future__ import annotations

import math
from array import array

from ._engineering_compiled import (
    _NUMBA_ERROR,  # pyright: ignore[reportPrivateUsage] -- shared optional JIT boundary
    _compile,  # pyright: ignore[reportPrivateUsage] -- no disk cache or fastmath
    _extending,  # pyright: ignore[reportPrivateUsage] -- compile shared interpolation
)
from .reach_routing import (
    MAX_ADAPTIVE_SUBSTEPS,
    MAX_ADAPTIVE_TICKS,
    ReachImplementationUnavailableError,
    RoutingDomainError,
    RoutingNumericalError,
)


def _packed_value(left: float, right: float, start: int, end: int, tick: int) -> float:
    # Preserve the reference endpoint shortcuts and operation order.
    if tick == start:
        return left
    if tick == end:
        return right
    fraction = (tick - start) / (end - start)
    return (1.0 - fraction) * left + fraction * right


# Distinct message names prevent Numba 0.65.1 from reusing the wrong static
# exception text across branches in nopython mode.
def _segment_end(values: array[float], offset: int, start: int) -> int:
    if offset + 2 >= len(values):
        incomplete_message = "Adaptive flux segments must cover the entire reporting interval."
        raise RoutingDomainError(incomplete_message)
    raw_end = values[offset]
    if not math.isfinite(raw_end) or not start < raw_end <= MAX_ADAPTIVE_SUBSTEPS:
        end_message = "Adaptive flux segments must form a dyadic partition."
        raise RoutingDomainError(end_message)
    end = int(raw_end)
    width = end - start
    if end != raw_end or width <= 0 or width & (width - 1) or start % width:
        width_message = "Adaptive flux segments must form a dyadic partition."
        raise RoutingDomainError(width_message)
    for index in (offset + 1, offset + 2):
        if not math.isfinite(values[index]) or values[index] < 0.0:
            ordinate_message = "Adaptive segment must be finite and nonnegative."
            raise RoutingDomainError(ordinate_message)
    return end


for _function in (_packed_value, _segment_end):
    _extending.register_jitable(_function)


@_compile
def _join(  # noqa: C901 -- bounded ordered two-pointer traversal
    left: array[float], right: array[float], output: array[float]
) -> tuple[int, int]:
    i = j = written = interval_count = maximum = 0
    while i < len(left) and j < len(right):
        start = a_start = b_start = count = 0
        a_end = _segment_end(left, i, a_start)
        b_end = _segment_end(right, j, b_start)
        while start < MAX_ADAPTIVE_SUBSTEPS:
            end = min(a_end, b_end)
            low = _packed_value(left[i + 1], left[i + 2], a_start, a_end, start) + _packed_value(
                right[j + 1], right[j + 2], b_start, b_end, start
            )
            high = _packed_value(left[i + 1], left[i + 2], a_start, a_end, end) + _packed_value(
                right[j + 1], right[j + 2], b_start, b_end, end
            )
            if not math.isfinite(low) or not math.isfinite(high):
                overflow_message = "Adaptive confluence flux overflowed."
                raise RoutingNumericalError(overflow_message)
            if written + 2 >= len(output):
                capacity_message = "Adaptive confluence flux exceeds output capacity."
                raise RoutingDomainError(capacity_message)
            output[written] = end
            output[written + 1] = low
            output[written + 2] = high
            written += 3
            count += 1
            start = end
            if end == a_end:
                i += 3
                a_start = end
                if end < MAX_ADAPTIVE_SUBSTEPS:
                    a_end = _segment_end(left, i, a_start)
            if end == b_end:
                j += 3
                b_start = end
                if end < MAX_ADAPTIVE_SUBSTEPS:
                    b_end = _segment_end(right, j, b_start)
        maximum = max(maximum, count)
        interval_count += 1
        if interval_count * MAX_ADAPTIVE_SUBSTEPS > MAX_ADAPTIVE_TICKS:
            horizon_message = "Adaptive routing requires a reporting grid within the bounded horizon."
            raise RoutingDomainError(horizon_message)
    if i != len(left) or j != len(right):
        shape_message = "Adaptive confluence requires matching reporting grids."
        raise RoutingDomainError(shape_message)
    return written // 3, maximum


if not hasattr(_join, "nopython_signatures"):
    message = "Numba adaptive JIT is disabled"
    raise ImportError(message)


def join(left: array[float], right: array[float], output: array[float]) -> tuple[int, int]:
    """Write joined triples to exclusive scratch; return used triples and maximum interval length.

    Inputs may identify the same flow. Output must not alias either input. Only
    the reported prefix of output is meaningful after success; after refusal
    the scratch contents are unspecified.
    """
    if output is left or output is right:
        message = "Adaptive confluence output must not alias either input."
        raise RoutingDomainError(message)
    if any(values.typecode != "d" or len(values) % 3 for values in (left, right, output)):
        message = "Adaptive confluence requires binary64 end/left/right triples."
        raise RoutingDomainError(message)
    try:
        return _join(left, right, output)
    except _NUMBA_ERROR as exc:
        message = "Numba adaptive confluence compilation or execution failed"
        raise ReachImplementationUnavailableError(message) from exc
