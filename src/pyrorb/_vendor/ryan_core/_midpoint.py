"""Scalar selection using rounded binary64 midpoints for engineering reports.

The caller owns source identities, temporal coverage and cohort completeness.
The selected magnitude can correspond to several equally valid events.
"""

from bisect import bisect_left, bisect_right
from itertools import pairwise
from math import isfinite
from statistics import fmean, median
from typing import Literal, NamedTuple

from .numeric_validation import strict_finite_float

PeakStatistic = Literal["mean", "median", "median_lower", "median_upper"]
PeakRepresentative = Literal[
    "none", "nearest_lower", "nearest_upper", "at_or_above", "at_or_below", "lower_middle", "upper_middle"
]


class MidpointSummary(NamedTuple):
    """One statistic and an optional observed magnitude, without choosing an event."""

    value: float
    selected_value: float | None

    def ranking_value(self, basis: Literal["statistic", "representative"]) -> float:
        """Select the duration score only when the requested magnitude exists."""
        if basis == "statistic":
            return self.value
        if basis == "representative" and self.selected_value is not None:
            return self.selected_value
        msg = "Ranking requires a valid basis and an adopted event for representative ranking"
        raise ValueError(msg)


def _select(ordered: list[float], target: float, rule: PeakRepresentative) -> float | None:
    if rule == "none":
        return None
    if rule == "upper_middle":
        return ordered[len(ordered) // 2]
    if rule == "lower_middle":
        return ordered[(len(ordered) - 1) // 2]
    lower = ordered[bisect_right(ordered, target) - 1]
    upper = ordered[bisect_left(ordered, target)]
    if rule == "at_or_above":
        return upper
    if rule == "at_or_below":
        return lower
    if rule not in ("nearest_lower", "nearest_upper"):
        msg = "Expected an explicit representative rule"
        raise ValueError(msg)
    # An exact hit takes priority, even if the statistic rounded onto an endpoint.
    if lower == upper:
        return lower
    midpoint = median((lower, upper))
    if target == midpoint:
        return lower if rule == "nearest_lower" else upper
    return lower if target < midpoint else upper


def midpoint_peaks(
    ordered: list[float],
    statistic: PeakStatistic,
    representative: PeakRepresentative,
    *,
    observed_mean: float | None = None,
) -> MidpointSummary:
    """Summarise finite ascending peaks, optionally reusing their reported arithmetic mean.

    A caller supplying the previously calculated mean owns its provenance. Clamp
    the finite statistic to the observed range to absorb endpoint rounding.
    """
    if not ordered or any(isinstance(x, bool) or not isfinite(x) for x in ordered):
        msg = "Expected a nonempty group of finite peaks"
        raise ValueError(msg)
    if any(left > right for left, right in pairwise(ordered)):
        msg = "Expected ascending peaks"
        raise ValueError(msg)
    if observed_mean is not None and statistic != "mean":
        msg = "An observed mean requires the mean statistic"
        raise ValueError(msg)
    if statistic == "mean":
        value = fmean(ordered) if observed_mean is None else strict_finite_float(observed_mean, "Observed mean")
    elif statistic == "median_lower":
        value = ordered[(len(ordered) - 1) // 2]
    elif statistic == "median_upper":
        value = ordered[len(ordered) // 2]
    elif statistic == "median":
        value = median(ordered)
    else:
        msg = "Unknown peak statistic"
        raise ValueError(msg)
    if not isfinite(value):
        msg = "Non-finite ensemble statistic"
        raise ValueError(msg)
    value = min(ordered[-1], max(ordered[0], value))
    return MidpointSummary(value, _select(ordered, value, representative))
