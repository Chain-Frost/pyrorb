"""Opt-in adaptive binary64 reach kernel. Keep network and reporting contracts in Python."""

from __future__ import annotations

from array import array

from ._engineering_compiled import (
    _NUMBA_ERROR,  # pyright: ignore[reportPrivateUsage] -- shared optional JIT boundary
    _compile,  # pyright: ignore[reportPrivateUsage] -- cache=False, fastmath=False
    _extending,  # pyright: ignore[reportPrivateUsage] -- reuse registered storage overload
)
from .reach_routing import (
    ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
    MAX_ADAPTIVE_SUBSTEPS,
    AdaptiveFlow,
    AdaptiveSteps,
    FluxSegment,
    ReachImplementationUnavailableError,
    RoutingDomainError,
    _adaptive_newton_root,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_nonlinear_root,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_tiny_step,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _adaptive_trials,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _conservative_step,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
    _positive_ulp,  # pyright: ignore[reportPrivateUsage] -- compile shared equations
)

for _function in (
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
) -> tuple[int, int, int]:
    """Traverse each dyadic tree left first. At most six right siblings wait on the stack."""
    previous = samples[0]
    start = accepted = implicit_count = precision_count = interval = 0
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
                and _adaptive_trials(previous, left, right, k, m, step, current, implicit)[0]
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
            interval += 1
            samples[interval] = previous
            start = 0
    return accepted, implicit_count, precision_count


if not hasattr(_route, "nopython_signatures"):
    # JIT may have been disabled after engineering-v1 was first imported.
    message = "Numba adaptive JIT is disabled"
    raise ImportError(message)


def route(inflow: AdaptiveFlow, k: float, m: float, hours: float) -> tuple[AdaptiveFlow, AdaptiveSteps]:
    """Pack validated end/left/right triples and reconstruct only accepted physical fluxes."""
    forcing = array("d")
    for interval in inflow.intervals:
        for segment in interval:
            forcing.extend((segment.end, segment.left, segment.right))
    samples = array("d", inflow.samples_m3_s)
    output = array("d", [0.0]) * (3 * MAX_ADAPTIVE_SUBSTEPS * len(inflow.intervals))
    try:
        count, implicit, precision = _route(
            forcing,
            samples,
            output,
            float(k),
            float(m),
            hours / MAX_ADAPTIVE_SUBSTEPS,
            max(samples) * ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
        )
    except _NUMBA_ERROR as exc:
        message = "Numba adaptive reach compilation or execution failed"
        raise ReachImplementationUnavailableError(message) from exc
    intervals: list[tuple[FluxSegment, ...]] = []
    segments: list[FluxSegment] = []
    for index in range(0, 3 * count, 3):
        end = int(output[index])
        segments.append(FluxSegment(end, output[index + 1], output[index + 2]))
        if end == MAX_ADAPTIVE_SUBSTEPS:
            intervals.append(tuple(segments))
            segments.clear()
    # Every split replaces one input leaf by two children.
    work = AdaptiveSteps(count, count - len(forcing) // 3, implicit, max(map(len, intervals), default=0), precision)
    return AdaptiveFlow(tuple(samples), tuple(intervals)), work
