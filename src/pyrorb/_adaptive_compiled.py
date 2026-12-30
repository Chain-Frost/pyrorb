"""Opt-in adaptive binary64 reach kernel. Keep network and reporting contracts in Python."""

from __future__ import annotations

import math
from array import array
from dataclasses import dataclass, field
from itertools import pairwise

from ._engineering_compiled import (
    _NUMBA_ERROR,  # pyright: ignore[reportPrivateUsage] -- shared optional JIT boundary
    _compile,  # pyright: ignore[reportPrivateUsage] -- cache=False, fastmath=False
    _extending,  # pyright: ignore[reportPrivateUsage] -- reuse registered storage overload
)
from .reach_routing import (
    ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
    MAX_ADAPTIVE_SUBSTEPS,
    MAX_ADAPTIVE_TICKS,
    AdaptiveFlow,
    AdaptiveSteps,
    FluxSegment,
    ReachImplementationUnavailableError,
    RoutingDomainError,
    RoutingNumericalError,
    _adaptive_newton_root,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_nonlinear_root,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_tiny_step,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_trials,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _check_nonnegative_finite,  # pyright: ignore[reportPrivateUsage] -- shared input validation
    _check_parameters,  # pyright: ignore[reportPrivateUsage] -- shared input validation
    _conservative_step,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _fixed_residual_budget,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _positive_ulp,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
)

for _function in (
    _fixed_residual_budget,
    _positive_ulp,
    _adaptive_newton_root,
    _adaptive_nonlinear_root,
    _adaptive_tiny_step,
    _conservative_step,
    _adaptive_trials,
):
    _extending.register_jitable(_function)


@_compile
def _route(
    forcing: array[float],
    samples: array[float],
    output: array[float],
    k: float,
    m: float,
    tick_hours: float,
    negligible: float,
    flux_shape: bool,
) -> tuple[int, int, int, int]:
    """Traverse each dyadic tree left first. At most six right siblings wait on the stack."""
    previous = samples[0]
    start = accepted = implicit_count = precision_count = interval = 0
    previous_count = max_segments = 0
    for offset in range(0, len(forcing), 3):
        end = int(forcing[offset])
        stack = [(start, end, forcing[offset + 1], forcing[offset + 2])]
        while stack:
            begin, stop, left, right = stack.pop()
            width = stop - begin
            step = tick_hours * width
            mean = 0.5 * left + 0.5 * right
            current, routed_mean, implicit = _conservative_step(previous, mean, k, m, step, True)
            precision = implicit and routed_mean != current
            if (
                width > 1
                and not precision
                and not (previous == left == right)
                and max(previous, left, right, current) > negligible
                and _adaptive_trials(previous, left, right, k, m, step, current, implicit, flux_shape)[0]
            ):
                middle = begin + width // 2
                stack.append((middle, stop, mean, right))
                stack.append((begin, middle, left, mean))
                continue
            # Numba array indexing is unchecked. Defend the write boundary
            # even if a caller supplied a mutated, invalid interval sequence.
            if 3 * accepted >= len(output) or interval + 1 >= len(samples):
                message = "Adaptive flux exceeds the reporting grid."
                raise RoutingDomainError(message)
            output[3 * accepted] = stop
            output[3 * accepted + 1] = routed_mean if implicit else previous
            output[3 * accepted + 2] = routed_mean if implicit else current
            previous = current
            accepted += 1
            implicit_count += int(implicit and not precision)
            precision_count += int(precision)
        start = end
        if end == MAX_ADAPTIVE_SUBSTEPS:
            max_segments = max(max_segments, accepted - previous_count)
            previous_count = accepted
            interval += 1
            samples[interval] = previous
            start = 0
    return accepted, implicit_count, precision_count, max_segments


if not hasattr(_route, "nopython_signatures"):
    # JIT may have been disabled after engineering-v1 was first imported.
    message = "Numba adaptive JIT is disabled"
    raise ImportError(message)


@_compile
def _interval_weights(segments: array[float], terms: array[float], offsets: array[int]) -> None:
    """Form binary64 terms and interval boundaries, leaving summation to Python."""
    start = interval = 0
    for j in range(len(terms)):
        i = 3 * j
        raw_end = segments[i]
        if not start < raw_end <= MAX_ADAPTIVE_SUBSTEPS:
            boundary_message = "Adaptive flux segments must form a dyadic partition."
            raise RoutingDomainError(boundary_message)
        end = int(raw_end)
        width = end - start
        if end != raw_end or width & (width - 1) or start % width:
            partition_message = "Adaptive flux segments must form a dyadic partition."
            raise RoutingDomainError(partition_message)
        terms[j] = width * (0.5 * segments[i + 1] + 0.5 * segments[i + 2])
        start = end
        if end == MAX_ADAPTIVE_SUBSTEPS:
            interval += 1
            if interval >= len(offsets):
                capacity_message = "Adaptive flux exceeds the reporting grid."
                raise RoutingDomainError(capacity_message)
            offsets[interval] = j + 1
            start = 0
    if start or interval != len(offsets) - 1:
        coverage_message = "Adaptive flux segments must cover the entire reporting interval."
        raise RoutingDomainError(coverage_message)


def _integrate_packed(segments: array[float], sample_count: int) -> tuple[float, ...]:
    """Allocate exact-size temporary buffers; sum each interval in original order."""
    ticks = (sample_count - 1) * MAX_ADAPTIVE_SUBSTEPS
    count, remainder = divmod(len(segments), 3)
    if remainder or not 0 <= ticks <= MAX_ADAPTIVE_TICKS or not sample_count - 1 <= count <= ticks:
        message = "Adaptive flux exceeds the reporting grid."
        raise RoutingDomainError(message)
    terms = array("d", [0.0]) * count
    offsets = array("q", [0]) * sample_count
    try:
        _interval_weights(segments, terms, offsets)
    except _NUMBA_ERROR as exc:
        message = "Numba adaptive interval weight compilation or execution failed"
        raise ReachImplementationUnavailableError(message) from exc
    view = memoryview(terms)
    return tuple(math.fsum(view[a:b]) for a, b in pairwise(offsets))


@dataclass(slots=True)
class PackedFlow:
    """Internal owned buffers; no caller can mutate or retain the workspace scratch."""

    samples_m3_s: array[float]
    segments: array[float]
    max_segments: int
    _volumes: tuple[float, ...] | None = field(default=None, init=False, repr=False)

    @classmethod
    def source(cls, samples: tuple[float, ...]) -> PackedFlow:
        if not samples or (len(samples) - 1) * MAX_ADAPTIVE_SUBSTEPS > MAX_ADAPTIVE_TICKS:
            message = "Adaptive routing requires a nonempty reporting grid within the bounded horizon."
            raise RoutingDomainError(message)
        for sample in samples:
            _check_nonnegative_finite(sample, "Adaptive sample")
        segments = array("d")
        for left, right in pairwise(samples):
            segments.extend((MAX_ADAPTIVE_SUBSTEPS, left, right))
        return cls(array("d", samples), segments, int(len(samples) > 1))

    @classmethod
    def pack(cls, inflow: AdaptiveFlow) -> PackedFlow:
        segments = array("d")
        for interval in inflow.intervals:
            for segment in interval:
                segments.extend((segment.end, segment.left, segment.right))
        return cls(array("d", inflow.samples_m3_s), segments, max(map(len, inflow.intervals), default=0))

    def unpack(self) -> AdaptiveFlow:
        intervals: list[tuple[FluxSegment, ...]] = []
        segments: list[FluxSegment] = []
        for index in range(0, len(self.segments), 3):
            end = int(self.segments[index])
            segments.append(FluxSegment(end, self.segments[index + 1], self.segments[index + 2]))
            if end == MAX_ADAPTIVE_SUBSTEPS:
                intervals.append(tuple(segments))
                segments.clear()
        return AdaptiveFlow(tuple(self.samples_m3_s), tuple(intervals))

    def volumes(self, hours: float) -> tuple[float, ...]:
        """Retain the reference fsum order and scaling, caching only integrated ticks."""
        if not math.isfinite(hours) or hours <= 0.0:
            message = "Adaptive flux timestep must be finite and positive."
            raise RoutingDomainError(message)
        weights = self._volumes
        if weights is None:
            weights = _integrate_packed(self.segments, len(self.samples_m3_s))
            self._volumes = weights
        factor = 3600.0 * hours / MAX_ADAPTIVE_SUBSTEPS
        volumes = tuple(factor * weight for weight in weights)
        if any(not math.isfinite(value) for value in volumes):
            message = "Adaptive flux volume overflowed."
            raise RoutingNumericalError(message)
        return volumes


class PackedWorkspace:
    """One bounded scratch buffer per event; retained flows own compact accepted prefixes."""

    def __init__(self, sample_count: int) -> None:
        ticks = (sample_count - 1) * MAX_ADAPTIVE_SUBSTEPS
        if not 0 <= ticks <= MAX_ADAPTIVE_TICKS:
            message = "Adaptive routing requires a nonempty reporting grid within the bounded horizon."
            raise RoutingDomainError(message)
        self._scratch = array("d", [0.0]) * (3 * ticks)

    def route(
        self, inflow: PackedFlow, k: float, m: float, hours: float, flux_shape: bool = False
    ) -> tuple[PackedFlow, AdaptiveSteps]:
        _check_parameters(k, m)
        if not math.isfinite(hours) or hours / MAX_ADAPTIVE_SUBSTEPS <= 0.0:
            message = "Adaptive routing timestep is not representable."
            raise RoutingDomainError(message)
        if k == 0.0:
            return inflow, AdaptiveSteps(0, 0, 0, inflow.max_segments)
        samples = inflow.samples_m3_s[:]
        try:
            count, implicit, precision, max_segments = _route(
                inflow.segments,
                samples,
                self._scratch,
                float(k),
                float(m),
                hours / MAX_ADAPTIVE_SUBSTEPS,
                max(samples) * ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
                flux_shape,
            )
        except _NUMBA_ERROR as exc:
            message = "Numba adaptive reach compilation or execution failed"
            raise ReachImplementationUnavailableError(message) from exc
        output = PackedFlow(samples, self._scratch[: 3 * count], max_segments)
        return output, AdaptiveSteps(count, count - len(inflow.segments) // 3, implicit, max_segments, precision)

    def combine(self, left: PackedFlow, right: PackedFlow, message: str) -> PackedFlow:
        from ._adaptive_join_compiled import join  # noqa: PLC0415 -- compiled-only dependency

        samples = array("d", (a + b for a, b in zip(left.samples_m3_s, right.samples_m3_s, strict=True)))
        if any(not math.isfinite(value) for value in samples):
            raise RoutingNumericalError(message)
        count, max_segments = join(left.segments, right.segments, self._scratch)
        return PackedFlow(samples, self._scratch[: 3 * count], max_segments)


def route(
    inflow: AdaptiveFlow, k: float, m: float, hours: float, flux_shape: bool
) -> tuple[AdaptiveFlow, AdaptiveSteps]:
    """The public reach API reconstructs immutable fluxes only at its API boundary."""
    packed, work = PackedWorkspace(len(inflow.samples_m3_s)).route(PackedFlow.pack(inflow), k, m, hours, flux_shape)
    return packed.unpack(), work
