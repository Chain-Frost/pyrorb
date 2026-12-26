"""Independent reference numerics for one nonlinear RORB-style reach.

This module is a mathematical prototype, not a validated RORB-compatible solver.
No file parsing, random draws, network traversal or process behaviour belongs here.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from itertools import chain, pairwise
from typing import Literal

ReachImplementation = Literal["reference", "numba"]


class RoutingDomainError(ValueError):
    """Inputs or a timestep do not permit a finite nonnegative routed flow."""


class RoutingNumericalError(RoutingDomainError):
    """A finite input reached an unstable/nonconvergent numerical operation."""


class ReachImplementationUnavailableError(RuntimeError):
    """The explicitly selected optional compiled reach implementation is unavailable."""


def reach_implementation_identity(implementation: ReachImplementation) -> dict[str, str]:
    """Record explicit runtime identity without importing optional packages."""
    if implementation == "reference":
        return {}
    identity = {"reach_implementation": implementation}
    for distribution in ("numba", "numpy", "llvmlite"):
        try:
            identity[f"reach_{distribution}_version"] = version(distribution)
        except PackageNotFoundError:
            identity[f"reach_{distribution}_version"] = "unavailable"
    return identity


@dataclass(frozen=True, slots=True)
class ReachRuntimeIdentity:
    """Immutable distribution identity captured for one prepared execution context."""

    implementation: ReachImplementation
    entries: tuple[tuple[str, str], ...] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", tuple(reach_implementation_identity(self.implementation).items()))


def validate_reach_implementation(implementation: ReachImplementation) -> None:
    """Check the explicit selection before routing, including no-storage inputs."""
    if implementation == "reference":
        return
    if implementation != "numba":
        message = "Unknown engineering reach implementation"
        raise RoutingDomainError(message)
    try:
        import_module("._engineering_compiled", __package__)
    except ImportError as exc:
        message = "Numba engineering reach requires the available pyrorb[compiled] dependencies"
        raise ReachImplementationUnavailableError(message) from exc


def translate_hydrograph(incoming: tuple[float, ...], increments: int) -> tuple[float, ...]:
    """Apply the observed fixed-horizon CMD operation without recalculating discharge."""
    distance = abs(increments)
    overlap = len(incoming) - distance
    if not distance or overlap <= 0:
        return incoming
    padding = (0.0,) * min(distance, overlap)
    if increments > 0:
        return padding + incoming[len(padding) : distance] + incoming[:overlap]
    return incoming[distance:] + incoming[overlap : len(incoming) - len(padding)] + padding


def storage_volume(discharge_m3_s: float, *, coefficient_k: float, exponent_m: float) -> float:
    """Return reach storage in m³ under S = 3600 k Q**m.

    k is RORB's *combined* kc * kr, with dimensional units that depend on m.
    Only nonnegative, finite discharges and valid parameters are accepted.
    """
    _check_parameters(coefficient_k, exponent_m)
    _check_nonnegative_finite(discharge_m3_s, "Discharge")
    storage = 3600.0 * _storage_term(discharge_m3_s, coefficient_k, exponent_m)
    if not math.isfinite(storage):
        message = "The storage-discharge relation overflowed."
        raise RoutingNumericalError(message)
    return storage


def _check_nonnegative_finite(value: float, name: str) -> None:
    if not math.isfinite(value) or value < 0.0:
        message = f"{name} must be finite and nonnegative."
        raise RoutingDomainError(message)


def _check_parameters(coefficient_k: float, exponent_m: float) -> None:
    _check_nonnegative_finite(coefficient_k, "Storage coefficient k")
    if not math.isfinite(exponent_m) or exponent_m <= 0.0:
        message = "Storage exponent m must be finite and positive."
        raise RoutingDomainError(message)


def _storage_term(discharge: float, coefficient_k: float, exponent_m: float) -> float:
    try:
        value = coefficient_k * discharge**exponent_m
    except OverflowError as exc:
        message = "The storage-discharge relation overflowed."
        raise RoutingNumericalError(message) from exc
    if not math.isfinite(value):
        message = "The storage-discharge relation returned a non-finite value."
        raise RoutingNumericalError(message)
    return value


def _residual(outflow: float, coefficient_k: float, exponent_m: float, half_step: float, target: float) -> float:
    return _storage_term(outflow, coefficient_k, exponent_m) + half_step * outflow - target


def _bracket_upper_bound(
    coefficient_k: float,
    exponent_m: float,
    half_step: float,
    target: float,
    previous_outflow: float,
    previous_inflow: float,
    current_inflow: float,
) -> tuple[float, float]:
    """Return the finite upper bracket and its already evaluated residual."""
    upper = max(previous_outflow, previous_inflow, current_inflow)
    # Start near the input scale, without a 1 m³/s floor. Trapezoidal
    # discretisation can overshoot endpoint flow, so expand the upper bound.
    for _ in range(64):
        residual = _residual(
            upper, coefficient_k=coefficient_k, exponent_m=exponent_m, half_step=half_step, target=target
        )
        if not math.isfinite(residual):
            message = "Non-finite residual while bracketing a routed discharge."
            raise RoutingNumericalError(message)
        if residual >= 0.0:
            return upper, residual
        upper *= 2.0
    message = "Unable to bracket a nonnegative routed discharge."
    raise RoutingNumericalError(message)


def _nonlinear_root(
    coefficient_k: float,
    exponent_m: float,
    half_step: float,
    target: float,
    previous_outflow: float,
    previous_inflow: float,
    current_inflow: float,
) -> float:
    """Solve the monotone storage-continuity residual by bracketed false position.

    Illinois endpoint damping avoids false-position stagnation. The residual
    budget scales with target storage/time, including sub-unit hydrographs.
    The algorithm and its strict tolerance are *not* claimed to reproduce RORB's
    historical iteration stopping/convergence decisions.
    """
    lower = 0.0
    f_lower = -target
    upper, f_upper = _bracket_upper_bound(
        coefficient_k=coefficient_k,
        exponent_m=exponent_m,
        half_step=half_step,
        target=target,
        previous_outflow=previous_outflow,
        previous_inflow=previous_inflow,
        current_inflow=current_inflow,
    )
    side = 0
    tolerance = 1e-12 * target
    for _ in range(256):
        candidate = (lower * f_upper - upper * f_lower) / (f_upper - f_lower)
        if not lower < candidate < upper:
            candidate = 0.5 * (lower + upper)
        residual = _residual(
            candidate, coefficient_k=coefficient_k, exponent_m=exponent_m, half_step=half_step, target=target
        )
        if abs(residual) <= tolerance:
            return candidate
        if residual < 0.0:
            lower, f_lower = candidate, residual
            if side == -1:
                f_upper *= 0.5
            side = -1
        else:
            upper, f_upper = candidate, residual
            if side == 1:
                f_lower *= 0.5
            side = 1
    message = "Nonlinear reach routing did not converge within the iteration limit."
    raise RoutingNumericalError(message)


def _next_outflow(
    previous_inflow: float,
    current_inflow: float,
    previous_outflow: float,
    coefficient_k: float,
    exponent_m: float,
    half_step: float,
    recession_floor: bool,
) -> float:
    target = _storage_term(previous_outflow, coefficient_k, exponent_m) + half_step * (
        previous_inflow + current_inflow - previous_outflow
    )
    if recession_floor and math.isfinite(target) and target < 0.0:
        # CMD bounds the ordinary-reach trapezoidal target at zero.
        return 0.0
    if not math.isfinite(target) or target < 0.0:
        message = "The timestep produces an invalid negative/non-finite routing target; reduce the timestep."
        raise RoutingNumericalError(message)
    if target == 0.0:
        return 0.0
    if exponent_m == 1.0:
        return target / (coefficient_k + half_step)
    return _nonlinear_root(
        coefficient_k=coefficient_k,
        exponent_m=exponent_m,
        half_step=half_step,
        target=target,
        previous_outflow=previous_outflow,
        previous_inflow=previous_inflow,
        current_inflow=current_inflow,
    )


def _validate_reach_shape(
    inflow_m3_s: Sequence[float], coefficient_k: float, exponent_m: float, time_step_hours: float
) -> None:
    _check_parameters(coefficient_k, exponent_m)
    if not math.isfinite(time_step_hours) or time_step_hours <= 0.0:
        message = "Timestep must be finite and positive, in hours."
        raise RoutingDomainError(message)
    if len(inflow_m3_s) == 0:
        message = "At least one inflow ordinate is required."
        raise RoutingDomainError(message)


def route_reach(
    inflow_m3_s: Sequence[float],
    *,
    coefficient_k: float,
    exponent_m: float,
    time_step_hours: float,
    recession_floor: bool = False,
    implementation: ReachImplementation = "reference",
) -> tuple[float, ...]:
    """Route one prescribed hydrograph with trapezoidal storage continuity.

    The time grid is uniform, and RORB's documented convention Qout[0] = Qin[0]
    is used. A zero-storage reach passes the complete input through unchanged.

    This solves the *documented* relationship, but the exact RORB time-step,
    convergence and reporting conventions still require native acceptance.
    """
    _validate_reach_shape(inflow_m3_s, coefficient_k, exponent_m, time_step_hours)
    for index, value in enumerate(inflow_m3_s):
        if not math.isfinite(value) or value < 0.0:
            message = f"Inflow ordinate {index} must be finite and nonnegative."
            raise RoutingDomainError(message)
    validate_reach_implementation(implementation)
    if coefficient_k == 0.0:
        return tuple(inflow_m3_s)
    if implementation == "numba":
        from ._engineering_compiled import route  # noqa: PLC0415 -- optional dependency is lazy

        return route(
            inflow_m3_s,
            coefficient_k=coefficient_k,
            exponent_m=exponent_m,
            time_step_hours=time_step_hours,
            recession_floor=recession_floor,
        )
    half_step = 0.5 * time_step_hours
    output = [inflow_m3_s[0]]
    for previous_inflow, current_inflow in pairwise(inflow_m3_s):
        # For a fully dry interval the validated recurrence has exactly zero
        # target and returns positive zero, regardless of k, m or timestep.
        if previous_inflow == current_inflow == output[-1] == 0.0:
            output.append(0.0)
            continue
        output.append(
            _next_outflow(
                previous_inflow=previous_inflow,
                current_inflow=current_inflow,
                previous_outflow=output[-1],
                coefficient_k=coefficient_k,
                exponent_m=exponent_m,
                half_step=half_step,
                recession_floor=recession_floor,
            )
        )
    return tuple(output)


@dataclass(frozen=True, slots=True)
class ConservativeFlow:
    """Instantaneous samples and conservative interval-average fluxes on one grid."""

    samples_m3_s: tuple[float, ...]
    interval_means_m3_s: tuple[float, ...]


def linear_source_flow(inflow: Sequence[float], *, substeps: int) -> ConservativeFlow:
    """Explicitly subdivide linearly interpolated source ordinates without changing their integral."""
    if type(substeps) is not int or not 1 <= substeps <= 256:
        message = "Routing substeps must be an explicit integer in [1, 256]."
        raise RoutingDomainError(message)
    if len(inflow) == 0:
        message = "At least one inflow ordinate is required."
        raise RoutingDomainError(message)
    if (len(inflow) - 1) * substeps > 1_000_000:
        message = "Explicit routing grid exceeds one million increments."
        raise RoutingDomainError(message)
    for value in inflow:
        _check_nonnegative_finite(value, "Inflow")
    samples = [inflow[0]]
    for previous, current in pairwise(inflow):
        samples.extend(previous + (current - previous) * (index / substeps) for index in range(1, substeps))
        samples.append(current)
    means = tuple(0.5 * previous + 0.5 * current for previous, current in pairwise(samples))
    return ConservativeFlow(tuple(samples), means)


def _conservative_step(
    previous: float, mean_inflow: float, *, k: float, m: float, step: float
) -> tuple[float, float, bool]:
    """Use trapezoidal flux unless its constant-forcing step crosses equilibrium.

    The explicitly selected monotonic theta policy uses backward Euler in that
    case. In both cases the actual integrated flux is transferred downstream.
    """
    if previous == mean_inflow:
        return previous, previous, False
    stored = _storage_term(previous, k, m)
    equilibrium = _storage_term(mean_inflow, k, m)
    half_step = 0.5 * step
    implicit = abs(equilibrium - stored) < half_step * abs(mean_inflow - previous)
    weight = step if implicit else half_step
    target = stored + step * mean_inflow if implicit else stored + step * (mean_inflow - 0.5 * previous)
    if not math.isfinite(target) or target < 0.0:
        message = "Nonrepresentable conservative routing target."
        raise RoutingNumericalError(message)
    if target == 0.0:
        outflow = 0.0
    elif m == 1.0:
        outflow = target / (k + weight)
    else:
        outflow = _nonlinear_root(
            coefficient_k=k,
            exponent_m=m,
            half_step=weight,
            target=target,
            previous_outflow=previous,
            previous_inflow=mean_inflow,
            current_inflow=mean_inflow,
        )
    mean_outflow = outflow if implicit else 0.5 * previous + 0.5 * outflow
    if not math.isfinite(outflow) or outflow < 0.0:
        message = "Nonrepresentable conservative routed discharge."
        raise RoutingNumericalError(message)
    return outflow, mean_outflow, implicit


def route_conservative_reach(
    inflow: ConservativeFlow, *, coefficient_k: float, exponent_m: float, time_step_hours: float
) -> tuple[ConservativeFlow, int]:
    """Route interval-average forcing with a conservative monotonic theta method.

    The supplied timestep is the explicit routing grid, not a rainfall grid.
    Return the actual downstream interval means and number of implicit-Euler
    steps. Never infer these means from output endpoint samples.
    """
    _check_parameters(coefficient_k, exponent_m)
    if not math.isfinite(time_step_hours) or time_step_hours <= 0.0:
        message = "Routing timestep must be finite and positive, in hours."
        raise RoutingDomainError(message)
    if not inflow.samples_m3_s or len(inflow.samples_m3_s) != len(inflow.interval_means_m3_s) + 1:
        message = "Conservative forcing requires one interval mean between each pair of samples."
        raise RoutingDomainError(message)
    for value in chain(inflow.samples_m3_s, inflow.interval_means_m3_s):
        _check_nonnegative_finite(value, "Conservative inflow")
    if coefficient_k == 0.0:
        return inflow, 0
    samples = [inflow.samples_m3_s[0]]
    means: list[float] = []
    implicit_steps = 0
    for mean_inflow in inflow.interval_means_m3_s:
        discharge, mean, implicit = _conservative_step(
            samples[-1], mean_inflow, k=coefficient_k, m=exponent_m, step=time_step_hours
        )
        samples.append(discharge)
        means.append(mean)
        implicit_steps += int(implicit)
    return ConservativeFlow(tuple(samples), tuple(means)), implicit_steps
