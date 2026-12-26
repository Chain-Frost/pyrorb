"""Compare native reported sample-sum volume with physical-horizon integration.

The result is a reporting-convention diagnostic, not a routing or mass-balance
acceptance test. Original printed tokens and native clocks are never rewritten.
No files, native executables or numerical routing kernels are used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from itertools import pairwise

from ._printed import half_print_unit, print_interval, printed_value


@dataclass(frozen=True, slots=True)
class VolumeConventionAudit:
    """Explicit, separate sample-sum and physical-horizon statistics."""

    sample_count: int
    timestep_hours: Decimal
    inclusive_sample_sum_m3: Decimal
    physical_trapezoid_m3: Decimal
    endpoint_weight_difference_m3: Decimal
    sample_sum_printing_bound_m3: Decimal
    trapezoid_printing_bound_m3: Decimal
    reported_native_volume_m3: Decimal | None
    reported_native_half_unit_m3: Decimal | None
    sample_sum_consistent_with_report: bool | None
    trapezoid_consistent_with_report: bool | None
    sample_index_centroid_hours: Decimal | None
    sample_index_elapsed_hours: tuple[Decimal, ...]
    raw_native_time_tokens: tuple[str, ...] | None


def _printed_token(token: str, *, label: str) -> tuple[Decimal, Decimal]:
    """Parse exact decimal text and its own half-last-place print unit."""
    # This legacy audit takes decimal/E text only, not native Fortran-D tokens.
    if "D" in token or "d" in token:
        message = f"{label} is not a decimal print token"
        raise ValueError(message)
    value = printed_value(token, label=label)
    return value, half_print_unit(value)


def _overlaps_print_intervals(candidate: Decimal, candidate_bound: Decimal, reported: Decimal) -> bool:
    """Compare the propagated sample uncertainty with the independent, exact volume interval."""
    low, high = print_interval(reported)
    return candidate - candidate_bound <= high and low <= candidate + candidate_bound


def audit_volume_conventions(
    discharge_tokens: Sequence[str],
    *,
    timestep_hours: Decimal,
    native_reported_volume_text: str | None = None,
    raw_native_time_tokens: Sequence[str] | None = None,
) -> VolumeConventionAudit:
    """Audit distinct native summary and physical-horizon volume candidates.

    Inclusive sample-sum: 3600*h*sum(q[0..N]).
    Physical horizon: 3600*h*sum((q[i]+q[i+1])/2).

    Only source print precision is propagated. A consistency result supports
    or excludes a *reporting* hypothesis for this series, never native solver
    equivalence, hydrological mass balance or the interpretation of raw times.
    """
    if not timestep_hours.is_finite() or timestep_hours <= 0:
        message = "Timestep must be a positive finite Decimal number of hours"
        raise ValueError(message)
    tokens = tuple(discharge_tokens)
    if not tokens:
        message = "At least one printed discharge sample is required"
        raise ValueError(message)
    parsed = tuple(_printed_token(token, label=f"Discharge sample {index}") for index, token in enumerate(tokens))
    values = tuple(value for value, _ in parsed)
    uncertainties = tuple(bound for _, bound in parsed)
    raw_times = tuple(raw_native_time_tokens) if raw_native_time_tokens is not None else None
    if raw_times is not None and (len(raw_times) != len(values) or any(not value for value in raw_times)):
        message = "Raw native time labels must be present for every discharge sample"
        raise ValueError(message)

    # Retain every discharge place through summation, halving and scaling by 3600*h.
    places = max(q.adjusted() for q in values) - min(int(q.as_tuple().exponent) for q in values) + 1
    precision = places + len(str(len(values))) + len(timestep_hours.as_tuple().digits) + 6
    with localcontext(Context(prec=max(28, precision), rounding=ROUND_HALF_EVEN)) as context:
        factor = Decimal(3600) * timestep_hours
        inclusive = factor * sum(values, Decimal(0))
        trapezoid = factor * sum(((before + after) / 2 for before, after in pairwise(values)), Decimal(0))
        inclusive_bound = factor * sum(uncertainties, Decimal(0))
        trapezoid_bound = factor * sum(((before + after) / 2 for before, after in pairwise(uncertainties)), Decimal(0))
        reported = reported_bound = None
        sample_sum_consistent = trapezoid_consistent = None
        if native_reported_volume_text is not None:
            reported, reported_bound = _printed_token(native_reported_volume_text, label="Native volume")
            sample_sum_consistent = _overlaps_print_intervals(inclusive, inclusive_bound, reported)
            trapezoid_consistent = _overlaps_print_intervals(trapezoid, trapezoid_bound, reported)

        endpoint_difference = inclusive - trapezoid
        # Preserve the original elapsed-time and centroid reporting policy.
        context.prec = 28
        elapsed = tuple(timestep_hours * index for index in range(len(values)))
        total = sum(values, Decimal(0))
        centroid: Decimal | None = None
        if total:
            centroid = sum((time * flow for time, flow in zip(elapsed, values, strict=True)), Decimal(0)) / total
        return VolumeConventionAudit(
            sample_count=len(values),
            timestep_hours=timestep_hours,
            inclusive_sample_sum_m3=inclusive,
            physical_trapezoid_m3=trapezoid,
            endpoint_weight_difference_m3=endpoint_difference,
            sample_sum_printing_bound_m3=inclusive_bound,
            trapezoid_printing_bound_m3=trapezoid_bound,
            reported_native_volume_m3=reported,
            reported_native_half_unit_m3=reported_bound,
            sample_sum_consistent_with_report=sample_sum_consistent,
            trapezoid_consistent_with_report=trapezoid_consistent,
            sample_index_centroid_hours=centroid,
            sample_index_elapsed_hours=elapsed,
            raw_native_time_tokens=raw_times,
        )
