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

from .reach_routing import (
    ReachImplementationUnavailableError,
    RoutingNumericalError,
    _bracket_upper_bound,  # pyright: ignore[reportPrivateUsage] -- shared numerical implementation
    _next_outflow,  # pyright: ignore[reportPrivateUsage] -- shared numerical implementation
    _nonlinear_root,  # pyright: ignore[reportPrivateUsage] -- shared numerical implementation
    _residual,  # pyright: ignore[reportPrivateUsage] -- shared numerical implementation
    _storage_term,  # pyright: ignore[reportPrivateUsage] -- shared numerical implementation
)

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


# Numba's float64 power returns infinity instead of CPython's OverflowError.
# Preserve the storage expression and refusal class at this one language boundary.
_extending = import_module("numba.extending")


def _compiled_storage_term(discharge: float, coefficient_k: float, exponent_m: float) -> float:
    power = discharge**exponent_m
    if not math.isfinite(power):
        message = "The storage-discharge relation overflowed."
        raise RoutingNumericalError(message)
    value = coefficient_k * power
    if not math.isfinite(value):
        message = "The storage-discharge relation returned a non-finite value."
        raise RoutingNumericalError(message)
    return value


# Numba requires implementation argument names to match the overload signature.
def _storage_overload(
    discharge: object,  # noqa: ARG001
    coefficient_k: object,  # noqa: ARG001
    exponent_m: object,  # noqa: ARG001
) -> Callable[[float, float, float], float]:
    return _compiled_storage_term


_extending.overload(_storage_term, strict=False)(_storage_overload)
for _function in (_residual, _bracket_upper_bound, _nonlinear_root, _next_outflow):
    _extending.register_jitable(_function)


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
