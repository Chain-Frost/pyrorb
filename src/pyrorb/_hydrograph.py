"""Physical hydrograph operations, independent of native reported volumes and routing fluxes."""

import math
from itertools import pairwise


def first_peak_index(values: tuple[float, ...], peak: float) -> int | None:
    """The first occurrence of a nonzero peak. Dry series have no peak time."""
    return values.index(peak) if peak else None


def trapezoids_m3(hours: tuple[float, ...], values: tuple[float, ...], *, half_first: bool = False) -> float:
    """Integrate validated samples, preserving historical overflow and subnormal behaviour.

    Batch reporting halves each discharge sum before multiplication. Calibration
    scales once after summation. The order is part of each persisted result contract.
    """
    intervals = zip(pairwise(hours), pairwise(values), strict=True)
    if half_first:
        return 3600.0 * math.fsum(0.5 * (x + y) * (b - a) for (a, b), (x, y) in intervals)
    return 1800 * math.fsum((b - a) * (x + y) for (a, b), (x, y) in intervals)


def physical_trapezoidal_volume_m3(physical_time_hours: tuple[str, ...], values: tuple[float, ...]) -> float | None:
    """Derived physical-time integral only; never call it CMD reported volume."""
    if len(values) < 2 or len(values) != len(physical_time_hours):
        return None
    try:
        times = tuple(float(value) for value in physical_time_hours)
    except ValueError:
        return None
    if not all(math.isfinite(value) for value in (*times, *values)):
        return None
    if any(b <= a for a, b in pairwise(times)):
        return None
    try:
        volume = trapezoids_m3(times, values, half_first=True)
    except OverflowError:
        return None
    return volume if math.isfinite(volume) else None
