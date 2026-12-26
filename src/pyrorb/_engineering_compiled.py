"""Opt-in binary64 compilation of the ordinary engineering-v1 reach recurrence.

Keep the reference solver readable and its operation order, bracket bounds,
Illinois damping and convergence budget unchanged. No fastmath or disk cache.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable, Sequence
from importlib import import_module
from typing import ParamSpec, TypeVar, cast

from .reach_routing import ReachImplementationUnavailableError, RoutingNumericalError

_numba = import_module("numba")
if _numba.config.DISABLE_JIT:
    message = "Numba JIT is disabled"
    raise ImportError(message)
_NUMBA_ERROR = cast("type[Exception]", import_module("numba.core.errors").NumbaError)
_P = ParamSpec("_P")
_T = TypeVar("_T")


def _compile(function: Callable[_P, _T]) -> Callable[_P, _T]:
    decorator = cast("Callable[..., Callable[[Callable[_P, _T]], Callable[_P, _T]]]", _numba.njit)
    return decorator(cache=False, fastmath=False)(function)


@_compile
def _storage_term(q: float, k: float, m: float) -> float:
    power = q**m
    if not math.isfinite(power):
        message = "The storage-discharge relation overflowed."
        raise RoutingNumericalError(message)
    value = k * power
    if not math.isfinite(value):
        message = "The storage-discharge relation returned a non-finite value."
        raise RoutingNumericalError(message)
    return value


@_compile
def _residual(q: float, k: float, m: float, half_step: float, target: float) -> float:
    return _storage_term(q, k, m) + half_step * q - target


@_compile
def _bracket(k: float, m: float, half_step: float, target: float, upper: float) -> tuple[float, float]:
    for _ in range(64):
        residual = _residual(upper, k, m, half_step, target)
        if not math.isfinite(residual):
            message = "Non-finite residual while bracketing a routed discharge."
            raise RoutingNumericalError(message)
        if residual >= 0.0:
            return upper, residual
        upper *= 2.0
    message = "Unable to bracket a nonnegative routed discharge."
    raise RoutingNumericalError(message)


@_compile
def _root(k: float, m: float, half_step: float, target: float, upper: float) -> float:
    lower = 0.0
    f_lower = -target
    upper, f_upper = _bracket(k, m, half_step, target, upper)
    side = 0
    tolerance = 1e-12 * target
    for _ in range(256):
        candidate = (lower * f_upper - upper * f_lower) / (f_upper - f_lower)
        if not lower < candidate < upper:
            candidate = 0.5 * (lower + upper)
        residual = _residual(candidate, k, m, half_step, target)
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


@_compile
def _next_outflow(
    previous_inflow: float,
    current_inflow: float,
    previous_outflow: float,
    k: float,
    m: float,
    half_step: float,
    recession_floor: bool,
) -> float:
    target = _storage_term(previous_outflow, k, m) + half_step * (previous_inflow + current_inflow - previous_outflow)
    if recession_floor and math.isfinite(target) and target < 0.0:
        return 0.0
    if not math.isfinite(target) or target < 0.0:
        message = "The timestep produces an invalid negative/non-finite routing target; reduce the timestep."
        raise RoutingNumericalError(message)
    if target == 0.0:
        return 0.0
    if m == 1.0:
        return target / (k + half_step)
    return _root(k, m, half_step, target, max(previous_outflow, previous_inflow, current_inflow))


@_compile
def _route(incoming: array[float], output: array[float], k: float, m: float, dt: float, recession_floor: bool) -> None:
    output[0] = incoming[0]
    half_step = 0.5 * dt
    for index in range(1, len(incoming)):
        output[index] = _next_outflow(
            incoming[index - 1], incoming[index], output[index - 1], k, m, half_step, recession_floor
        )


def route(
    incoming: Sequence[float], *, coefficient_k: float, exponent_m: float, time_step_hours: float, recession_floor: bool
) -> tuple[float, ...]:
    """Called only after the common reach input validation; never fall back."""
    values = array("d", incoming)
    result = array("d", [0.0]) * len(values)
    try:
        _route(values, result, float(coefficient_k), float(exponent_m), float(time_step_hours), recession_floor)
    except _NUMBA_ERROR as exc:
        message = "Numba engineering reach compilation or execution failed"
        raise ReachImplementationUnavailableError(message) from exc
    return tuple(result)
