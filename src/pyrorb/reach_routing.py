"""Independent reference numerics for one nonlinear RORB-style reach.

The ordinary, conservative and adaptive methods use the same storage law.
The PyRORB docs describe engine selection (ENGINES.md), the independent
engineering method (ENGINEERING_METHOD.md) and native qualification
(COMPATIBILITY.md and CMD_FEATURE_MATRIX.md).
"""

import math
import sys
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


class NegativeRoutingTargetError(RoutingNumericalError):
    """A finite trapezoidal target has no nonnegative outflow solution."""


class ReachImplementationUnavailableError(RuntimeError):
    """The explicitly selected optional compiled reach implementation is unavailable."""


def reach_implementation_identity(implementation: ReachImplementation) -> dict[str, str]:
    """Record the selected reach runtime using distribution metadata.

    Parameters
    ----------
    implementation : {"reference", "numba"}
        Selected implementation of the independent reach solver.

    Returns
    -------
    dict of str to str
        Empty for the reference implementation. For Numba, contains the
        implementation name and versions of Numba, NumPy and llvmlite.
        Missing distribution metadata is recorded as "unavailable".

    See Also
    --------
    validate_reach_implementation : Check whether the selected runtime can be imported.
    """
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
    """Capture immutable runtime metadata for a prepared execution context.

    Parameters
    ----------
    implementation : {"reference", "numba"}
        Selected reach implementation.

    Attributes
    ----------
    entries : tuple of tuple of str
        Implementation and dependency version key-value pairs. Empty for the
        reference implementation.
    """

    implementation: ReachImplementation
    entries: tuple[tuple[str, str], ...] = field(init=False)

    def __post_init__(self) -> None:
        """Capture distribution metadata for the selected implementation."""
        object.__setattr__(self, "entries", tuple(reach_implementation_identity(self.implementation).items()))


def validate_reach_implementation(implementation: ReachImplementation, *, adaptive: bool = False) -> None:
    """Check that the explicitly selected reach runtime can be used.

    Parameters
    ----------
    implementation : {"reference", "numba"}
        Requested independent reach implementation.
    adaptive : bool, default=False
        Check the compiled adaptive routing and confluence modules when true.
        Otherwise check the compiled ordinary routing module.

    Raises
    ------
    RoutingDomainError
        If the implementation name is unknown.
    ReachImplementationUnavailableError
        If the requested compiled modules cannot be imported.

    Notes
    -----
    The selection is checked even for zero-storage routing. The reference
    implementation needs no compiled runtime.
    """
    if implementation == "reference":
        return
    if implementation != "numba":
        message = "Unknown engineering reach implementation"
        raise RoutingDomainError(message)
    try:
        import_module("._adaptive_compiled" if adaptive else "._engineering_compiled", __package__)
        if adaptive:
            import_module("._adaptive_join_compiled", __package__)
    except ImportError as exc:
        message = "Numba engineering reach requires the available pyrorb[compiled] dependencies"
        raise ReachImplementationUnavailableError(message) from exc


def translate_hydrograph(incoming: tuple[float, ...], increments: int) -> tuple[float, ...]:
    """Shift a sampled hydrograph using the observed CMD boundary operation.

    Parameters
    ----------
    incoming : tuple of float
        Discharge ordinates in cubic metres per second on a fixed uniform grid.
    increments : int
        Shift in grid increments. A positive value delays the series and a
        negative value advances it.

    Returns
    -------
    tuple of float
        Discharge on the original grid, with the same length as the input.

    Notes
    -----
    A zero shift or a shift without overlap leaves the input unchanged. Where
    overlap exists but is shorter than the shift, the boundary retains some
    original ordinates alongside zero padding. The finite horizon can change
    the volume represented by the returned ordinates.
    """
    distance = abs(increments)
    overlap = len(incoming) - distance
    if not distance or overlap <= 0:
        return incoming
    padding = (0.0,) * min(distance, overlap)
    if increments > 0:
        return padding + incoming[len(padding) : distance] + incoming[:overlap]
    return incoming[distance:] + incoming[overlap : len(incoming) - len(padding)] + padding


def storage_volume(discharge_m3_s: float, *, coefficient_k: float, exponent_m: float) -> float:
    """Evaluate the nonlinear reach storage relation.

    Parameters
    ----------
    discharge_m3_s : float
        Finite nonnegative discharge in cubic metres per second.
    coefficient_k : float
        Finite nonnegative combined reach coefficient, equal to ``kc * kr``.
        Its units depend on ``exponent_m``.
    exponent_m : float
        Finite positive dimensionless storage exponent.

    Returns
    -------
    float
        Stored water volume in cubic metres.

    Raises
    ------
    RoutingDomainError
        If the discharge or a storage parameter lies outside its domain.
    RoutingNumericalError
        If the evaluated storage is non-finite.

    Notes
    -----
    The relation is ``S = 3600 * k * Q**m``. The factor 3600 converts the
    hour-based coefficient to the time basis used by discharge. For the
    linear case ``m = 1``, ``k`` is measured in hours.

    References
    ----------
    .. [1] RORB Version 6 User Manual, January 2010, sections 2.2 and 2.4
           (R1 in docs/SOURCES.md).

    Examples
    --------
    At 4 cubic metres per second, a linear reach with a half-hour coefficient
    stores 7200 cubic metres.

    >>> storage_volume(4.0, coefficient_k=0.5, exponent_m=1.0)
    7200.0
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
    maximum_residual: float = math.inf,
) -> float:
    """Solve the monotone storage-continuity residual by bracketed false position.

    Illinois endpoint damping avoids false-position stagnation. The residual
    budget scales with target storage/time, including sub-unit hydrographs,
    and callers can cap it when a stricter residual is needed.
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
    tolerance = min(1e-12 * target, maximum_residual)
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


def _adaptive_newton_root(
    coefficient_k: float,
    exponent_m: float,
    half_step: float,
    target: float,
    upper: float,
    f_upper: float,
    tolerance: float,
) -> float | None:
    """Try bounded Newton iterations without changing the Illinois bracket."""
    if f_upper <= tolerance:
        return upper
    candidate = upper * (target / (f_upper + target))
    for _ in range(6):
        if not 0.0 < candidate < upper:
            break
        storage = _storage_term(candidate, coefficient_k, exponent_m)
        flux = half_step * candidate
        residual = storage + flux - target
        if abs(residual) <= tolerance:
            return candidate
        # Compute Q * F'(Q) using the storage already evaluated.
        slope_times_discharge = exponent_m * storage + flux
        if slope_times_discharge <= 0.0:
            break
        candidate -= (residual / slope_times_discharge) * candidate
    return None


def _positive_ulp(value: float) -> float:
    """Spacing for finite nonnegative targets, including zero and the largest float."""
    upper = math.nextafter(value, math.inf)
    return upper - value if math.isfinite(upper) else value - math.nextafter(value, 0.0)


def _adaptive_nonlinear_root(
    coefficient_k: float,
    exponent_m: float,
    half_step: float,
    target: float,
    previous_outflow: float,
    previous_inflow: float,
    current_inflow: float,
    maximum_residual: float = math.inf,
) -> float:
    """Adaptive root with safeguarded Newton and precision-boundary handling.

    Keep the JIT-compatible legacy root unchanged: binary64 ulp/adjacency
    checks belong to the independent conservative methods.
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
    tolerance = min(maximum_residual, max(1e-12 * target, 8.0 * _positive_ulp(target)))
    # The Newton trial is for powers near one and stays away from the
    # precision boundary. Near equilibrium, retain Illinois: reaching exact
    # equality earlier can alter the downstream adaptive grid. The 1e-6
    # algorithm-selection guard is the square root of the relative root
    # residual budget, not a relaxed convergence tolerance.
    if (
        0.5 <= exponent_m <= 1.5
        and 1e-150 <= target <= 1e150
        and abs(previous_outflow - previous_inflow) > 1e-6 * max(previous_outflow, previous_inflow)
    ):
        root = _adaptive_newton_root(coefficient_k, exponent_m, half_step, target, upper, f_upper, tolerance)
        if root is not None:
            return root
    side = 0
    for _ in range(256):
        # Avoid products of tiny discharge and residual (which can underflow).
        candidate = lower + (upper - lower) * (-f_lower / (f_upper - f_lower))
        if not lower < candidate < upper:
            if target < 1e-150 and math.nextafter(lower, upper) == upper:
                # No representable interior discharge. The conservative caller
                # uses the actual flux from the lower stored state.
                return lower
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
        if math.isfinite(target):
            raise NegativeRoutingTargetError(message)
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
    """Route one reach using trapezoidal storage continuity.

    Parameters
    ----------
    inflow_m3_s : sequence of float
        Nonempty instantaneous inflow ordinates in cubic metres per second.
        Values must be finite and nonnegative. The first sample sets the
        initial outflow and storage.
    coefficient_k : float
        Finite nonnegative combined reach coefficient, ``kc * kr``.
        A zero coefficient passes all input ordinates through.
    exponent_m : float
        Finite positive dimensionless storage exponent.
    time_step_hours : float
        Finite positive interval between adjacent ordinates, in hours.
    recession_floor : bool, default=False
        Floor a finite negative trapezoidal target at zero to reproduce the
        ordinary CMD reach recession operation. This can change continuity.
    implementation : {"reference", "numba"}, default="reference"
        Explicit reach implementation. The compiled implementation requires
        the optional compiled dependencies.

    Returns
    -------
    tuple of float
        Instantaneous outflow ordinates in cubic metres per second, one per
        input sample at its original time. No recession tail is appended.

    Raises
    ------
    RoutingDomainError
        If the grid, coefficients, inflow or implementation name is invalid.
    RoutingNumericalError
        If continuity produces a negative or non-finite target or the
        nonlinear solve fails.
    ReachImplementationUnavailableError
        If the selected compiled runtime cannot be loaded.

    Notes
    -----
    This independent solver uses the storage relation in
    `storage_volume` and integrates net inflow with the trapezoidal rule.
    Native CMD agreement is assessed separately for specific configurations.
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
    """Represent instantaneous discharge and conservative flux on one grid.

    Parameters
    ----------
    samples_m3_s : tuple of float
        Instantaneous discharge in cubic metres per second at grid points,
        including the initial sample.
    interval_means_m3_s : tuple of float
        Average flux in cubic metres per second over each interval. There is
        one fewer interval mean than sample. Multiply a mean by the interval
        duration in seconds to obtain the volume.
    interval_fluxes_m3_s : tuple of tuple of float, optional
        Left and right fluxes for each interval in cubic metres per second.
        Empty if the caller does not need the within-interval representation.
    """

    samples_m3_s: tuple[float, ...]
    interval_means_m3_s: tuple[float, ...]
    # Present only when a downstream control needs the actual within-cell shape.
    interval_fluxes_m3_s: tuple[tuple[float, float], ...] = ()


def linear_source_flow(inflow: Sequence[float], *, substeps: int, retain_flux: bool = False) -> ConservativeFlow:
    """Subdivide linearly interpolated inflow without changing its integral.

    Parameters
    ----------
    inflow : sequence of float
        Nonempty base-grid inflow ordinates in cubic metres per second,
        including the initial sample. Values must be finite and nonnegative.
    substeps : int
        Number of equal subdivisions per base interval, from 1 through 256.
    retain_flux : bool, default=False
        Include left and right fluxes for each subdivision when true.

    Returns
    -------
    ConservativeFlow
        Interpolated samples and interval means on the subdivided grid. For
        ``N`` input ordinates there are ``(N - 1) * substeps`` interval means
        and one additional sample.

    Raises
    ------
    RoutingDomainError
        If the inflow or subdivision count is invalid or the subdivided grid
        exceeds one million increments.
    """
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
    return ConservativeFlow(tuple(samples), means, tuple(pairwise(samples)) if retain_flux else ())


_MIN_NORMAL_DISCHARGE = sys.float_info.min


def _fixed_residual_budget(previous: float, mean_inflow: float, step: float, m: float, target: float) -> float:
    # The reporting balance is scaled by interval flux and storage change.
    # Limit accumulated substep defects even when stored volume is much larger.
    flux_budget = 1e-12 * (step * max(previous, mean_inflow))
    # The storage power can amplify rounding in the discharge by m.
    roundoff = (8.0 * _positive_ulp(target)) * max(1.0, m)
    return max(flux_budget, roundoff)


def _adaptive_tiny_step(
    previous: float,
    mean_inflow: float,
    k: float,
    m: float,
    step: float,
    stored: float,
    weight: float,
    target: float,
    implicit: bool,
    maximum_residual: float,
) -> tuple[float, float, bool]:
    """Resolve a vanishing root without losing unrepresentable water."""
    smallest = _positive_ulp(0.0)
    if m == 1.0:
        # The linear storage law needs neither the general power evaluation
        # nor repeated calls through the nonlinear residual helper.
        outflow = 0.0 if k * smallest + weight * smallest > target else target / (k + weight)
        residual = k * outflow + weight * outflow - target
    else:
        outflow = (
            0.0
            if _storage_term(smallest, k, m) + weight * smallest > target
            else _adaptive_nonlinear_root(k, m, weight, target, previous, mean_inflow, mean_inflow, maximum_residual)
        )
        residual = _residual(outflow, k, m, weight, target)
    if abs(residual) <= min(maximum_residual, max(1e-12 * target, 8.0 * _positive_ulp(target))):
        return outflow, outflow if implicit else 0.5 * previous + 0.5 * outflow, implicit
    # The lower representable state keeps storage within available volume.
    # Explicitly forward its actual interval flux, even if endpoint Q is zero.
    actual_mean = (stored - _storage_term(outflow, k, m)) / step + mean_inflow
    if not math.isfinite(actual_mean) or actual_mean < 0.0:
        message = "Nonrepresentable adaptive precision-boundary flux."
        raise RoutingNumericalError(message)
    return outflow, actual_mean, True


def _conservative_step(
    previous: float, mean_inflow: float, k: float, m: float, step: float, adaptive_precision: bool = False
) -> tuple[float, float, bool]:
    """Use trapezoidal flux unless its constant-forcing step crosses equilibrium.

    The explicitly selected monotonic theta policy uses backward Euler in that
    case. In both cases the actual integrated flux is transferred downstream.
    """
    if previous == mean_inflow:
        return previous, previous, False
    if adaptive_precision and m == 1.0:
        stored = k * previous
        equilibrium = k * mean_inflow
        if not (math.isfinite(stored) and math.isfinite(equilibrium)):
            message = "The storage-discharge relation returned a non-finite value."
            raise RoutingNumericalError(message)
    else:
        stored = _storage_term(previous, k, m)
        equilibrium = _storage_term(mean_inflow, k, m)
    half_step = 0.5 * step
    implicit = abs(equilibrium - stored) < half_step * abs(mean_inflow - previous)
    weight = step if implicit else half_step
    target = stored + step * mean_inflow if implicit else stored + step * (mean_inflow - 0.5 * previous)
    if not math.isfinite(target) or target < 0.0:
        message = "Nonrepresentable conservative routing target."
        raise RoutingNumericalError(message)
    # At a dry front adjacent subnormal discharges can straddle the
    # root. Keep the fixed-grid residual budget even after the first
    # nonzero sample and transfer unresolved volume as interval flux.
    if 0.0 < target < 1e-150 and (
        adaptive_precision or (m < 1.0 and target < _storage_term(_MIN_NORMAL_DISCHARGE, k, m))
    ):
        limit = (
            math.inf
            if adaptive_precision
            else min(1e-12 * target, _fixed_residual_budget(previous, mean_inflow, step, m, target))
        )
        return _adaptive_tiny_step(previous, mean_inflow, k, m, step, stored, weight, target, implicit, limit)
    if target == 0.0:
        outflow = 0.0
    elif m == 1.0:
        outflow = target / (k + weight)
    elif adaptive_precision:
        outflow = _adaptive_nonlinear_root(k, m, weight, target, previous, mean_inflow, mean_inflow)
    else:
        maximum_residual = _fixed_residual_budget(previous, mean_inflow, step, m, target)
        outflow = _nonlinear_root(k, m, weight, target, previous, mean_inflow, mean_inflow, maximum_residual)
    mean_outflow = outflow if implicit else 0.5 * previous + 0.5 * outflow
    if not math.isfinite(outflow) or outflow < 0.0:
        message = "Nonrepresentable conservative routed discharge."
        raise RoutingNumericalError(message)
    return outflow, mean_outflow, implicit


def route_conservative_reach(
    inflow: ConservativeFlow, *, coefficient_k: float, exponent_m: float, time_step_hours: float
) -> tuple[ConservativeFlow, int]:
    """Route interval-average forcing with a conservative monotonic theta method.

    Parameters
    ----------
    inflow : ConservativeFlow
        Upstream discharge samples and interval means in cubic metres per
        second on the explicit routing grid. The first sample sets the
        initial outflow.
    coefficient_k : float
        Finite nonnegative combined reach coefficient, ``kc * kr``.
        Zero bypasses routing.
    exponent_m : float
        Finite positive dimensionless storage exponent.
    time_step_hours : float
        Finite positive duration of one routing interval in hours. If a
        source grid was subdivided, use the duration after subdivision.

    Returns
    -------
    flow : ConservativeFlow
        Downstream samples and actual interval-average fluxes on the same
        routing grid. The interval means are the values to use for volume.
    implicit_steps : int
        Number of implicit Euler or precision-boundary flux steps. Zero for a
        zero-storage reach.

    Raises
    ------
    RoutingDomainError
        If grid size, timestep, parameters or forcing are invalid.
    RoutingNumericalError
        If a continuity step fails or produces non-finite values.

    Notes
    -----
    The method uses trapezoidal flux when the step stays on the same side of
    equilibrium and implicit Euler when needed for monotonicity. Endpoint
    sample trapezoids can differ from actual flux on implicit steps.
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
    fluxes: list[tuple[float, float]] = []
    implicit_steps = 0
    for mean_inflow in inflow.interval_means_m3_s:
        previous = samples[-1]
        discharge, mean, implicit = _conservative_step(
            previous, mean_inflow, k=coefficient_k, m=exponent_m, step=time_step_hours
        )
        if inflow.interval_fluxes_m3_s:
            fluxes.append((mean, mean) if implicit else (previous, discharge))
        samples.append(discharge)
        means.append(mean)
        implicit_steps += int(implicit)
    return ConservativeFlow(tuple(samples), tuple(means), tuple(fluxes)), implicit_steps


MAX_ADAPTIVE_SUBSTEPS = 64
MAX_ADAPTIVE_TICKS = 1_000_000
ADAPTIVE_LOCAL_RELATIVE_TOLERANCE = 0.001
ADAPTIVE_SHAPE_TOLERANCE = 0.00025
ADAPTIVE_NEGLIGIBLE_FLOW_RATIO = 1e-10


@dataclass(frozen=True, slots=True)
class FluxSegment:
    """Represent a linear flux segment within a reporting interval.

    Parameters
    ----------
    end : int
        End tick measured from the start of the reporting interval. The full
        interval spans 64 ticks.
    left : float
        Flux at the start of the segment in cubic metres per second.
    right : float
        Flux at the end of the segment in cubic metres per second.
    """

    end: int
    left: float
    right: float


@dataclass(frozen=True, slots=True)
class AdaptiveFlow:
    """Represent reporting ordinates and the flux between them.

    Parameters
    ----------
    samples_m3_s : tuple of float
        Instantaneous discharge in cubic metres per second at each
        reporting time, including the initial sample.
    intervals : tuple of tuple of FluxSegment
        One partition into dyadic flux segments between each adjacent
        pair of samples. Segment endpoint fluxes give the actual
        integrated volume, including when implicit steps use constant flux.

    Raises
    ------
    RoutingDomainError
        If the samples or interval partitions are invalid or the reporting
        horizon exceeds the bounded grid.

    See Also
    --------
    adaptive_interval_volumes : Integrate the piecewise-linear flux on this grid.
    """

    samples_m3_s: tuple[float, ...]
    intervals: tuple[tuple[FluxSegment, ...], ...]
    # A flow is immutable; cached integration weights are independent of the
    # reporting timestep and are excluded from numerical identity/equality.
    _integrated_ticks: tuple[float, ...] | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Validate the reporting grid and the dyadic flux intervals."""
        if type(self.samples_m3_s) is not tuple or type(self.intervals) is not tuple:
            message = "Adaptive forcing requires immutable tuples."
            raise RoutingDomainError(message)
        if len(self.intervals) * MAX_ADAPTIVE_SUBSTEPS > MAX_ADAPTIVE_TICKS:
            message = "Adaptive routing requires a reporting grid within the bounded horizon."
            raise RoutingDomainError(message)
        if not self.samples_m3_s or len(self.samples_m3_s) != len(self.intervals) + 1:
            message = "Adaptive forcing requires one flux interval between each pair of reporting samples."
            raise RoutingDomainError(message)
        for sample in self.samples_m3_s:
            _check_nonnegative_finite(sample, "Adaptive sample")
        for interval in self.intervals:
            self._validate_interval(interval)

    @staticmethod
    def _validate_interval(interval: tuple[FluxSegment, ...]) -> None:
        if type(interval) is not tuple:
            message = "Adaptive flux intervals require immutable tuples."
            raise RoutingDomainError(message)
        start = 0
        for segment in interval:
            if type(segment) is not FluxSegment:
                message = "Adaptive flux intervals require FluxSegment values."
                raise RoutingDomainError(message)
            width = segment.end - start
            if (
                type(segment.end) is not int
                or not 0 < width <= MAX_ADAPTIVE_SUBSTEPS
                or width & (width - 1)
                or start % width
                or segment.end > MAX_ADAPTIVE_SUBSTEPS
            ):
                message = "Adaptive flux segments must form a dyadic partition."
                raise RoutingDomainError(message)
            _check_nonnegative_finite(segment.left, "Adaptive segment")
            _check_nonnegative_finite(segment.right, "Adaptive segment")
            start = segment.end
        if start != MAX_ADAPTIVE_SUBSTEPS:
            message = "Adaptive flux segments must cover the entire reporting interval."
            raise RoutingDomainError(message)

    @property
    def integrated_ticks(self) -> tuple[float, ...]:
        """Return each interval integral in tick units before timestep scaling."""
        weights = self._integrated_ticks
        if weights is None:
            weights = tuple(_integrated_interval_ticks(interval) for interval in self.intervals)
            # The frozen flux is immutable and this memo is deterministic.
            object.__setattr__(self, "_integrated_ticks", weights)
        return weights


@dataclass(frozen=True, slots=True)
class AdaptiveSteps:
    """Report step counts and interval refinement for an adaptive reach.

    Parameters
    ----------
    accepted : int
        Number of accepted routing substeps, including implicit steps and
        precision-boundary steps.
    splits : int
        Number of trial segments recursively bisected.
    implicit : int
        Number of accepted implicit Euler steps excluding precision-boundary
        steps.
    max_segments : int
        Largest number of flux segments in any reporting interval.
    precision_steps : int, default=0
        Number of accepted steps that represent a precision-boundary flux
        separately from the routed endpoint state.
    """

    accepted: int
    splits: int
    implicit: int
    max_segments: int
    precision_steps: int = 0


def adaptive_source_flow(inflow: tuple[float, ...]) -> AdaptiveFlow:
    """Represent source ordinates by linear interpolation.

    Parameters
    ----------
    inflow : tuple of float
        Nonempty finite nonnegative discharge ordinates in cubic metres per
        second, including the initial sample.

    Returns
    -------
    AdaptiveFlow
        The original reporting samples and one linear flux segment per
        reporting interval.

    Raises
    ------
    RoutingDomainError
        If the inflow is invalid or the reporting grid exceeds the bounded
        adaptive horizon.
    """
    if not inflow or (len(inflow) - 1) * MAX_ADAPTIVE_SUBSTEPS > MAX_ADAPTIVE_TICKS:
        message = "Adaptive routing requires a nonempty reporting grid within the bounded horizon."
        raise RoutingDomainError(message)
    return AdaptiveFlow(inflow, tuple((FluxSegment(MAX_ADAPTIVE_SUBSTEPS, a, b),) for a, b in pairwise(inflow)))


def _integrated_interval_ticks(interval: tuple[FluxSegment, ...]) -> float:
    """Sum the exact existing dyadic flux weights in computational order."""
    if len(interval) == MAX_ADAPTIVE_SUBSTEPS:
        # Validated full grids have unit widths; no boundary list is needed.
        return math.fsum(0.5 * segment.left + 0.5 * segment.right for segment in interval)
    start = 0
    weights: list[float] = []
    for segment in interval:
        weights.append((segment.end - start) * (0.5 * segment.left + 0.5 * segment.right))
        start = segment.end
    return math.fsum(weights)


def adaptive_interval_volumes(flow: AdaptiveFlow, hours: float) -> tuple[float, ...]:
    """Integrate the actual piecewise-linear adaptive flux.

    Parameters
    ----------
    flow : AdaptiveFlow
        Reporting samples with the accepted flux segments in each interval.
    hours : float
        Finite positive reporting interval duration in hours.

    Returns
    -------
    tuple of float
        Water volume in cubic metres for each reporting interval, giving one
        fewer volume than there are reporting samples.

    Raises
    ------
    RoutingDomainError
        If the interval duration is invalid.
    RoutingNumericalError
        If scaling an interval integral produces a nonfinite volume.
    OverflowError
        If summing the weighted segment fluxes overflows before scaling.

    Notes
    -----
    Each segment contributes its mean endpoint flux times its duration in
    seconds. Trapezoids using only reporting samples can give different
    volumes.
    """
    if not math.isfinite(hours) or hours <= 0.0:
        message = "Adaptive flux timestep must be finite and positive."
        raise RoutingDomainError(message)
    factor = 3600.0 * hours / MAX_ADAPTIVE_SUBSTEPS
    volumes = tuple(factor * weight for weight in flow.integrated_ticks)
    if any(not math.isfinite(value) for value in volumes):
        message = "Adaptive flux volume overflowed."
        raise RoutingNumericalError(message)
    return volumes


def _value(segment: FluxSegment, start: int, tick: int) -> float:
    if tick == start:
        return segment.left
    if tick == segment.end:
        return segment.right
    fraction = (tick - start) / (segment.end - start)
    return (1.0 - fraction) * segment.left + fraction * segment.right


def _join_interval(a: tuple[FluxSegment, ...], b: tuple[FluxSegment, ...]) -> tuple[FluxSegment, ...]:
    # The common refinement has at most MAX_ADAPTIVE_SUBSTEPS segments, not a
    # Cartesian product of the two independently refined partitions.
    if len(a) == len(b) and (len(a) == MAX_ADAPTIVE_SUBSTEPS or all(x.end == y.end for x, y in zip(a, b, strict=True))):
        # No interpolation is necessary on an identical grid, including
        # the common fully refined dry-tail intervals.
        aligned = tuple(FluxSegment(x.end, x.left + y.left, x.right + y.right) for x, y in zip(a, b, strict=True))
        if any(not (math.isfinite(s.left) and math.isfinite(s.right)) for s in aligned):
            message = "Adaptive confluence flux overflowed."
            raise RoutingNumericalError(message)
        return aligned
    i = j = start = a_start = b_start = 0
    combined: list[FluxSegment] = []
    while start < MAX_ADAPTIVE_SUBSTEPS:
        x, y = a[i], b[j]
        end = min(x.end, y.end)
        left = _value(x, a_start, start) + _value(y, b_start, start)
        right = _value(x, a_start, end) + _value(y, b_start, end)
        if not math.isfinite(left) or not math.isfinite(right):
            message = "Adaptive confluence flux overflowed."
            raise RoutingNumericalError(message)
        combined.append(FluxSegment(end, left, right))
        start = end
        if end == x.end:
            i += 1
            a_start = end
        if end == y.end:
            j += 1
            b_start = end
    return tuple(combined)


def combine_adaptive_flows(left: AdaptiveFlow, right: AdaptiveFlow, message: str) -> AdaptiveFlow:
    """Sum two adaptive hydrographs on a common reporting grid.

    Parameters
    ----------
    left : AdaptiveFlow
        First contribution in cubic metres per second.
    right : AdaptiveFlow
        Second contribution in cubic metres per second on the same reporting
        clock and horizon. Its dyadic segments may differ.
    message : str
        Error text to use if summing the reporting samples overflows.

    Returns
    -------
    AdaptiveFlow
        Summed reporting samples and fluxes joined on the union of both
        sets of dyadic boundaries in each interval.

    Raises
    ------
    ValueError
        If the reporting grids contain different numbers of samples.
    RoutingNumericalError
        If the summed reporting discharge or segment flux overflows.
    """
    samples = tuple(a + b for a, b in zip(left.samples_m3_s, right.samples_m3_s, strict=True))
    if any(not math.isfinite(value) for value in samples):
        raise RoutingNumericalError(message)
    return AdaptiveFlow(
        samples, tuple(_join_interval(a, b) for a, b in zip(left.intervals, right.intervals, strict=True))
    )


def _route_unit_interval(
    interval: tuple[FluxSegment, ...],
    output: list[FluxSegment],
    *,
    previous: float,
    k: float,
    m: float,
    tick_hours: float,
) -> tuple[float, int, int]:
    """Route a fully refined interval without recursive accuracy trials."""
    implicit_count = precision_count = 0
    for segment in interval:
        current, routed_mean, implicit = _conservative_step(
            previous, 0.5 * segment.left + 0.5 * segment.right, k, m, tick_hours, True
        )
        output.append(
            FluxSegment(segment.end, routed_mean if implicit else previous, routed_mean if implicit else current)
        )
        precision = implicit and routed_mean != current
        implicit_count += implicit and not precision
        precision_count += precision
        previous = current
    return previous, implicit_count, precision_count


_Trial = tuple[float, float, bool]


def _adaptive_trials(
    previous: float,
    left: float,
    right: float,
    k: float,
    m: float,
    step: float,
    current: float,
    implicit: bool,
    flux_shape: bool,
) -> tuple[bool, _Trial | None, _Trial | None]:
    """Compare the accepted candidate against two half steps, retaining reusable states."""
    if implicit:
        return True, None, None
    middle = 0.5 * left + 0.5 * right
    half = step * 0.5
    first = _conservative_step(previous, 0.5 * left + 0.5 * middle, k, m, half, True)
    second = _conservative_step(first[0], 0.5 * middle + 0.5 * right, k, m, half, True)
    scale = max(previous, left, right, current, first[0], second[0])
    # A nearly exact endpoint can still send a poor linear approximation to
    # the next reach. Reuse the first half-step to check that chord in v2.
    limit = (ADAPTIVE_SHAPE_TOLERANCE if flux_shape else ADAPTIVE_LOCAL_RELATIVE_TOLERANCE) * scale
    split = first[2] or second[2] or abs(current - second[0]) > limit
    if flux_shape and not split:
        split = abs(0.5 * previous + 0.5 * current - first[0]) > limit
    return split, first, second


def route_adaptive_reach(
    inflow: AdaptiveFlow,
    *,
    coefficient_k: float,
    exponent_m: float,
    time_step_hours: float,
    implementation: ReachImplementation = "reference",
    flux_shape: bool = False,
) -> tuple[AdaptiveFlow, AdaptiveSteps]:
    """Refine unstable or locally inaccurate storage-continuity steps.

    Parameters
    ----------
    inflow : AdaptiveFlow
        Upstream forcing in cubic metres per second on the reporting grid,
        with the piecewise-linear flux within each interval. The first sample
        sets the initial outflow.
    coefficient_k : float
        Finite nonnegative combined reach coefficient, ``kc * kr``.
        A zero coefficient passes the inflow through.
    exponent_m : float
        Finite positive dimensionless storage exponent.
    time_step_hours : float
        Duration of the reporting interval in hours. It must be finite and
        yield a positive representable duration at the minimum substep.
    implementation : {"reference", "numba"}, default="reference"
        Explicit adaptive reach implementation.
    flux_shape : bool, default=False
        Select v2 endpoint and midpoint refinement for the outgoing flux.

    Returns
    -------
    flow : AdaptiveFlow
        Downstream reporting samples on the input clock and accepted flux
        segments within those intervals, in cubic metres per second.
    steps : AdaptiveSteps
        Counts of refinements and accepted numerical steps within the reach.

    Raises
    ------
    RoutingDomainError
        If a parameter, timestep or implementation name is invalid.
    RoutingNumericalError
        If a continuity step fails or produces non-finite values.
    ReachImplementationUnavailableError
        If the selected compiled runtime cannot be loaded.

    Notes
    -----
    For steps eligible for refinement, the method compares one full step
    with two half steps using the local discharge scale. A trial that
    requires implicit Euler triggers subdivision. The method skips this
    comparison at the minimum step, at the precision limit, for steady
    flow or when flows are negligible relative to the incoming reporting
    peak. It retains storage and discharge through the recession.
    The local comparison does not
    guarantee a global hydrograph accuracy tolerance. This calculation is
    part of the independent Python engine. Native CMD agreement is assessed
    separately for specific configurations.

    See Also
    --------
    adaptive_interval_volumes : Integrate accepted flux for a continuity audit.
    """
    _check_parameters(coefficient_k, exponent_m)
    if not math.isfinite(time_step_hours) or time_step_hours / MAX_ADAPTIVE_SUBSTEPS <= 0.0:
        message = "Adaptive routing timestep is not representable."
        raise RoutingDomainError(message)
    validate_reach_implementation(implementation, adaptive=True)
    if coefficient_k == 0.0:
        return inflow, AdaptiveSteps(0, 0, 0, max(map(len, inflow.intervals), default=0))
    if implementation == "numba":
        from ._adaptive_compiled import route  # noqa: PLC0415 -- load only on explicit selection

        return route(inflow, coefficient_k, exponent_m, time_step_hours, flux_shape)
    k, m = coefficient_k, exponent_m
    samples = [inflow.samples_m3_s[0]]
    intervals: list[tuple[FluxSegment, ...]] = []
    splits = implicit_count = accepted = precision_count = 0
    previous = samples[0]
    tick_hours = time_step_hours / MAX_ADAPTIVE_SUBSTEPS
    # Use a reach-relative discharge budget only to stop refinement once
    # every endpoint is negligible. Never zero discharge or discard volume.
    negligible_flow = max(inflow.samples_m3_s) * ADAPTIVE_NEGLIGIBLE_FLOW_RATIO

    def route_segment(
        start: int, end: int, left: float, right: float, output: list[FluxSegment], trial: _Trial | None = None
    ) -> None:
        nonlocal previous, splits, implicit_count, accepted, precision_count
        width = end - start
        step = tick_hours * width
        current, routed_mean, implicit = (
            _conservative_step(previous, 0.5 * left + 0.5 * right, k, m, step, True) if trial is None else trial
        )
        precision = implicit and routed_mean != current
        if (
            width > 1
            and not precision
            and not (previous == left == right)
            and max(previous, left, right, current) > negligible_flow
        ):
            split, left_trial, right_trial = _adaptive_trials(
                previous, left, right, k, m, step, current, implicit, flux_shape
            )
            if split:
                splits += 1
                middle = start + width // 2
                middle_flux = 0.5 * left + 0.5 * right
                route_segment(start, middle, left, middle_flux, output, left_trial)
                # Refining the first child can change the right child's initial
                # discharge. Reuse only when the actual half-step state agrees.
                route_segment(
                    middle,
                    end,
                    middle_flux,
                    right,
                    output,
                    right_trial if left_trial is not None and previous == left_trial[0] else None,
                )
                return
        output.append(FluxSegment(end, routed_mean if implicit else previous, routed_mean if implicit else current))
        previous = current
        accepted += 1
        implicit_count += implicit and not precision
        precision_count += precision

    for interval in inflow.intervals:
        start = 0
        output: list[FluxSegment] = []
        if len(interval) == MAX_ADAPTIVE_SUBSTEPS:
            previous, implicit_steps, precision_steps = _route_unit_interval(
                interval, output, previous=previous, k=k, m=m, tick_hours=tick_hours
            )
            implicit_count += implicit_steps
            precision_count += precision_steps
            accepted += MAX_ADAPTIVE_SUBSTEPS
        else:
            for segment in interval:
                route_segment(start, segment.end, segment.left, segment.right, output)
                start = segment.end
        intervals.append(tuple(output))
        samples.append(previous)
    return AdaptiveFlow(tuple(samples), tuple(intervals)), AdaptiveSteps(
        accepted, splits, implicit_count, max(map(len, intervals), default=0), precision_count
    )
