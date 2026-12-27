"""Actual-flux transfers on bounded dyadic partitions."""

import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, InvalidOperation, Overflow, localcontext
from itertools import pairwise

from .reach_routing import (
    MAX_ADAPTIVE_SUBSTEPS,
    AdaptiveFlow,
    ConservativeFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
)


def _mean(left: float, right: float) -> float:
    return left / 2 + right / 2


def _interpolate(left: float, right: float, fraction: float) -> float:
    return (1 - fraction) * left + fraction * right


@dataclass(frozen=True, slots=True)
class FormulaFlux:
    """A nonnegative power-law demand as a function of available discharge."""

    offset: float
    threshold: float
    coefficient: float
    exponent: float

    def __call__(self, q: float) -> float:
        value = self.offset
        if self.coefficient:
            value += self.coefficient * max(q - self.threshold, 0.0) ** self.exponent
        if not math.isfinite(value):
            message = "Channel I/O formula overflowed."
            raise RoutingNumericalError(message)
        return value

    def mean(self, low: float, high: float) -> float:
        """Analytic average on a discharge interval already split at the threshold."""
        if high <= self.threshold or low == high or not self.coefficient or not self.exponent:
            return self(low)
        span = high - self.threshold
        start = max(0.0, low - self.threshold)
        degree = 1 + self.exponent
        relative_width = (span - start) / span
        if relative_width == 0:
            return self(low)
        fraction = 1.0 if relative_width == 1 else -math.expm1(degree * math.log1p(-relative_width))
        return self.offset + self.coefficient * span**self.exponent * (fraction / relative_width / degree)

    def breaks(self, low: float, high: float, *, inflow: bool) -> tuple[float, ...]:
        """Separate the power-law threshold and the single possible clipping extremum."""
        if not self.coefficient or not self.exponent:
            return ()
        threshold = (self.threshold,) if low < self.threshold < high else ()
        if inflow or self.exponent == 1 or high <= self.threshold:
            return threshold
        log_critical = -(math.log(self.coefficient) + math.log(self.exponent)) / (self.exponent - 1)
        if log_critical > math.log(high - self.threshold):
            return threshold
        critical = self.threshold + math.exp(log_critical)
        return (*threshold, critical) if max(low, self.threshold) < critical < high else threshold


@dataclass(frozen=True, slots=True)
class TableFlux:
    """A bounded piecewise-affine demand with zero transfer below its first knot."""

    discharges: tuple[float, ...]
    transfers: tuple[float, ...]

    def __call__(self, q: float) -> float:
        if q <= self.discharges[0]:
            return 0.0
        upper = bisect_left(self.discharges, q)
        if upper == len(self.discharges):
            message = f"Discharge {q} m3/s is outside the channel I/O table range."
            raise RoutingDomainError(message)
        q0, q1 = self.discharges[upper - 1], self.discharges[upper]
        return _interpolate(self.transfers[upper - 1], self.transfers[upper], (q - q0) / (q1 - q0))

    def breaks(self, low: float, high: float) -> tuple[float, ...]:
        return self.discharges[bisect_right(self.discharges, low) : bisect_left(self.discharges, high)]

    def mean(self, low: float, high: float) -> float:
        return _mean(self(low), self(high))


_Law = FormulaFlux | TableFlux


def _crossing(low: float, high: float, law: _Law) -> float:
    """Find the single crossing in a monotone piece of Q minus demand."""
    depth = low - law(low)
    other = high - law(high)
    if isinstance(law, TableFlux) or law.exponent == 1:
        scale = max(abs(depth), abs(other))
        fraction = (abs(depth) / scale) / (abs(depth) / scale + abs(other) / scale)
        return _interpolate(low, high, fraction)
    capped_at_low = depth < 0
    for _ in range(64):
        mid = _mean(low, high)
        if mid in (low, high):
            break
        if (mid < law(mid)) == capped_at_low:
            low = mid
        else:
            high = mid
    return _mean(low, high)


def _law_mean(low: float, high: float, law: _Law, *, inflow: bool, breaks: tuple[float, ...]) -> float:
    """Integrate physical demand or clipped withdrawal on all within-segment pieces."""
    if low == high:
        demand = law(low)
        return demand if inflow else min(low, demand)
    spans: list[float] = []
    for left, right in pairwise((low, *breaks, high)):
        left_depth, right_depth = left - law(left), right - law(right)
        if inflow or min(left_depth, right_depth) >= 0:
            piece = law.mean(left, right) * ((right - left) / (high - low))
        elif max(left_depth, right_depth) <= 0:
            piece = _mean(left, right) * ((right - left) / (high - low))
        else:
            at = _crossing(left, right, law)
            if left_depth < 0:
                a, b = _mean(left, at), law.mean(at, right)
            else:
                a, b = law.mean(left, at), _mean(at, right)
            piece = a * ((at - left) / (high - low)) + b * ((right - at) / (high - low))
        spans.append(piece)
    return math.fsum(spans)


def _affine_exchange(
    q: tuple[float, float], demand: tuple[float, float], *, inflow: bool
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Split two affine fluxes, including an exact off-grid clipped withdrawal integral."""
    if inflow:
        return demand, (q[0] + demand[0], q[1] + demand[1])
    a, b = q[0] - demand[0], q[1] - demand[1]
    if min(a, b) >= 0:
        return demand, (a, b)
    if max(a, b) <= 0:
        return q, (0.0, 0.0)
    available = max(a, b)
    fraction = 1.0 / (1.0 + abs(min(a, b)) / available)
    # Integrate the positive triangular remainder. A constant in the one
    # crossing tick preserves its integral without inventing negative Q.
    remainder = (available / 2) * fraction
    # Integrate both branches directly. Subtracting from the upstream mean
    # can erase a small but representable withdrawal next to large flows.
    left_weight, right_weight = (fraction, 1 - fraction) if a > 0 else (1 - fraction, fraction)
    crossing = min(_interpolate(*q, left_weight), _interpolate(*demand, left_weight))
    transfer = left_weight * _mean(min(q[0], demand[0]), crossing)
    transfer += right_weight * _mean(crossing, min(q[1], demand[1]))
    return (transfer, transfer), (remainder, remainder)


_REMAINDER_CONTEXT = Context(
    prec=72, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999, traps=[InvalidOperation, DivisionByZero, Overflow]
)


def _precise_remainder(low: float, high: float, law: FormulaFlux, breaks: tuple[float, ...]) -> float:
    """Integrate small positive Q minus demand without subtracting rounded volume totals."""
    with localcontext(_REMAINDER_CONTEXT):
        a, threshold, c, d = map(Decimal.from_float, (law.offset, law.threshold, law.coefficient, law.exponent))
        left, right = map(Decimal.from_float, (low, high))
        zero = Decimal(0)

        def power(q: Decimal, exponent: Decimal) -> Decimal:
            if not exponent:
                return Decimal(1)
            return max(q - threshold, zero) ** exponent

        def remainder(q: Decimal) -> Decimal:
            return q - a - c * power(q, d)

        if left == right:
            return float(max(remainder(left), zero))
        volume = zero
        for lo, hi in pairwise((left, *map(Decimal.from_float, breaks), right)):
            start, end = lo, hi
            first, last = remainder(start), remainder(end)
            if max(first, last) <= 0:
                continue
            if min(first, last) < 0:
                at = _decimal_crossing(start, end, remainder, first < 0)
                start, end = (at, end) if first < 0 else (start, at)
            width = end - start
            exponent = d + 1
            demand = c * width if not d else c * (power(end, exponent) - power(start, exponent)) / exponent
            volume += max(zero, ((start + end) / 2 - a) * width - demand)
        return float(volume / (right - left))


def _decimal_crossing(
    left: Decimal,
    right: Decimal,
    difference: Callable[[Decimal], Decimal],
    capped_at_left: bool,
) -> Decimal:
    for _ in range(128):
        mid = (left + right) / 2
        if mid in (left, right):
            break
        if (difference(mid) <= 0) == capped_at_left:
            left = mid
        else:
            right = mid
    return (left + right) / 2


def _law_exchange(
    q: tuple[float, float], law: _Law, *, inflow: bool
) -> tuple[tuple[float, float], tuple[float, float]]:
    low, high = sorted(q)
    breaks = law.breaks(low, high, inflow=inflow) if isinstance(law, FormulaFlux) else law.breaks(low, high)
    q_mean = _mean(*q)
    if _affine_law(q, law):
        transfer, downstream = _affine_exchange(q, (law(q[0]), law(q[1])), inflow=inflow)
    else:
        mean = _law_mean(low, high, law, inflow=inflow, breaks=breaks)
        actual = mean if inflow else min(q_mean, mean)
        remaining = q_mean + actual if inflow else q_mean - actual
        transfer, downstream = (actual, actual), (remaining, remaining)
    if (
        not inflow
        and isinstance(law, FormulaFlux)
        and law.coefficient
        and high
        and _mean(*downstream) < 1e-8 * q_mean
        and any(value - law(value) >= -1e-12 * high for value in (low, *breaks, high))
    ):
        remaining = min(q_mean, _precise_remainder(low, high, law, breaks))
        actual = q_mean - remaining
        return (actual, actual), (remaining, remaining)
    return transfer, downstream


def _value(segment: FluxSegment, start: int, tick: int) -> float:
    return _interpolate(segment.left, segment.right, (tick - start) / (segment.end - start))


def _refine(
    segments: tuple[FluxSegment, ...], other: tuple[FluxSegment, ...]
) -> list[tuple[int, int, tuple[float, float], tuple[float, float]]]:
    """Traverse the exact union grid, retaining one-sided values at discontinuities."""
    parts: list[tuple[int, int, tuple[float, float], tuple[float, float]]] = []
    i = j = start = q_start = request_start = 0
    while start < MAX_ADAPTIVE_SUBSTEPS:
        q, request = segments[i], other[j]
        end = min(q.end, request.end)
        parts.append(
            (
                start,
                end,
                (_value(q, q_start, start), _value(q, q_start, end)),
                (_value(request, request_start, start), _value(request, request_start, end)),
            )
        )
        start = end
        if end == q.end:
            q_start = end
            i += 1
        if end == request.end:
            request_start = end
            j += 1
    return parts


def partition_exchange(
    upstream: AdaptiveFlow,
    forcing: AdaptiveFlow | _Law,
    *,
    inflow: bool,
    transfer_samples: tuple[float, ...],
    downstream_samples: tuple[float, ...],
) -> tuple[AdaptiveFlow, AdaptiveFlow]:
    """Preserve exact interval volume while projecting curved/kinked pieces to dyadic ticks."""
    actual: list[tuple[FluxSegment, ...]] = []
    downstream: list[tuple[FluxSegment, ...]] = []
    if isinstance(forcing, AdaptiveFlow):
        partitions = (_refine(a, b) for a, b in zip(upstream.intervals, forcing.intervals, strict=True))
    else:
        partitions = (
            [
                (start, segment.end, (segment.left, segment.right), (0.0, 0.0))
                for start, segment in zip((0, *(part.end for part in interval[:-1])), interval, strict=True)
            ]
            for interval in upstream.intervals
        )
    for pieces in partitions:
        take: list[FluxSegment] = []
        remain: list[FluxSegment] = []
        for start, end, q, demand in pieces:
            _append_piece(take, remain, start, end, q, demand, forcing, inflow=inflow)
        actual.append(tuple(take))
        downstream.append(tuple(remain))
    return AdaptiveFlow(transfer_samples, tuple(actual)), AdaptiveFlow(downstream_samples, tuple(downstream))


def _append_piece(
    take: list[FluxSegment],
    remain: list[FluxSegment],
    start: int,
    end: int,
    q: tuple[float, float],
    demand: tuple[float, float],
    forcing: AdaptiveFlow | _Law,
    *,
    inflow: bool,
) -> None:
    affine = isinstance(forcing, AdaptiveFlow) or _affine_law(q, forcing)
    if affine and not isinstance(forcing, AdaptiveFlow):
        demand = forcing(q[0]), forcing(q[1])
    crossing = not inflow and ((q[0] < demand[0] and q[1] > demand[1]) or (q[0] > demand[0] and q[1] < demand[1]))
    q_mid, demand_mid = _mean(*q), _mean(*demand)
    if isinstance(forcing, AdaptiveFlow) and (
        not crossing
        or end - start == 1
        or (q[0] != q[1] and q_mid in q)
        or (demand[0] != demand[1] and demand_mid in demand)
    ):
        transfer, downstream = _affine_exchange(q, demand, inflow=inflow)
    elif not isinstance(forcing, AdaptiveFlow) and (end - start == 1 or (affine and not crossing) or q_mid in q):
        # If the midpoint rounded to an endpoint, subdivision would erase
        # the input slope. Integrate over the original interval instead.
        transfer, downstream = _law_exchange(q, forcing, inflow=inflow)
    else:
        mid = (start + end) // 2
        _append_piece(take, remain, start, mid, (q[0], q_mid), (demand[0], demand_mid), forcing, inflow=inflow)
        _append_piece(take, remain, mid, end, (q_mid, q[1]), (demand_mid, demand[1]), forcing, inflow=inflow)
        return
    take.append(FluxSegment(end, *transfer))
    remain.append(FluxSegment(end, *downstream))


def _affine_law(q: tuple[float, float], law: _Law) -> bool:
    low, high = sorted(q)
    if low == high:
        return True
    if isinstance(law, TableFlux):
        return not law.breaks(low, high)
    if not law.coefficient or law.exponent == 0 or high <= law.threshold:
        return True
    return law.exponent == 1 and low >= law.threshold


def scale_transfer(value: float, weight: float) -> float:
    """Reject an unrepresentable positive physical share."""
    weighted = value * weight
    if value > 0 and weight > 0 and weighted == 0:
        message = "Positive distributed channel exchange underflowed at the half-share."
        raise RoutingNumericalError(message)
    return weighted


def scale_adaptive_flux(forcing: AdaptiveFlow, share: float) -> AdaptiveFlow:
    return AdaptiveFlow(
        tuple(scale_transfer(q, share) for q in forcing.samples_m3_s),
        tuple(
            tuple(FluxSegment(s.end, scale_transfer(s.left, share), scale_transfer(s.right, share)) for s in part)
            for part in forcing.intervals
        ),
    )


def scale_fixed_flux(forcing: ConservativeFlow, share: float) -> ConservativeFlow:
    edges = tuple((scale_transfer(a, share), scale_transfer(b, share)) for a, b in forcing.interval_fluxes_m3_s)
    return ConservativeFlow(
        tuple(scale_transfer(q, share) for q in forcing.samples_m3_s),
        tuple(_mean(a, b) for a, b in edges),
        edges,
    )


def fixed_exchange(
    upstream: ConservativeFlow, forcing: ConservativeFlow | _Law, *, inflow: bool
) -> tuple[ConservativeFlow, ConservativeFlow]:
    """Apply exact cell integrals and project onto the existing uniform grid."""
    q_edges = upstream.interval_fluxes_m3_s
    if len(q_edges) != len(upstream.interval_means_m3_s):
        message = "Fixed-grid channel exchange needs retained physical flux shapes."
        raise RoutingDomainError(message)
    if isinstance(forcing, ConservativeFlow):
        edges = tuple(
            _affine_exchange(q, d, inflow=inflow) for q, d in zip(q_edges, forcing.interval_fluxes_m3_s, strict=True)
        )
        demands = forcing.samples_m3_s
    else:
        edges = tuple(_law_exchange(q, forcing, inflow=inflow) for q in q_edges)
        demands = tuple(forcing(q) for q in upstream.samples_m3_s)
    transfer = demands if inflow else tuple(min(q, d) for q, d in zip(upstream.samples_m3_s, demands, strict=True))
    sign = 1 if inflow else -1
    downstream = tuple(q + sign * d for q, d in zip(upstream.samples_m3_s, transfer, strict=True))
    return _fixed_flow(transfer, tuple(pair[0] for pair in edges)), _fixed_flow(
        downstream, tuple(pair[1] for pair in edges)
    )


def _fixed_flow(samples: tuple[float, ...], edges: tuple[tuple[float, float], ...]) -> ConservativeFlow:
    if any(not math.isfinite(value) for value in samples) or any(
        not math.isfinite(left) or not math.isfinite(right) for left, right in edges
    ):
        message = "Conservative channel I/O flux overflowed."
        raise RoutingNumericalError(message)
    return ConservativeFlow(samples, tuple(_mean(left, right) for left, right in edges), edges)
