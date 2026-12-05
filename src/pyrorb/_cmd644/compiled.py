"""Opt-in Numba execution of the bounded CMD arithmetic, without candidate histories.

Every operation follows the reference order. Binary64 is sufficient for the p53
operations on admitted binary32 operands (the intermediate exponent range is
strictly inside ordinary binary64). No transcendental replacement or fastmath.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
from importlib import import_module
from itertools import chain
from typing import ParamSpec, TypeVar, cast

from .geometry import Geometry, ReachGeometry
from .models import Control, Event, PrescribedIO
from .power import EXP_C, LOG_C, LOG_FACTOR, MAGIC, TABLE
from .precision import UnsupportedNumericPath, store
from .preparation import LossCrossing, Preparation
from .routing import (
    FixedStorageResult,
    NetworkResult,
    NetworkSites,
    PrintResult,
    ReachResult,
    fill_storage_deficit,
    prescribed_transfer,
)

_numpy = import_module("numpy")
_numba = import_module("numba")
if _numba.config.DISABLE_JIT:
    message = "Numba JIT is disabled"
    raise ImportError(message)
_f32 = cast("Callable[[float], float]", _numpy.float32)
_f64 = cast("Callable[[float], float]", _numpy.float64)
_NUMBA_ERROR = cast("type[Exception]", import_module("numba.core.errors").NumbaError)
_P = ParamSpec("_P")
_T = TypeVar("_T")


def _compile(function: Callable[_P, _T], *, nogil: bool = False) -> Callable[_P, _T]:
    decorator = cast("Callable[..., Callable[[Callable[_P, _T]], Callable[_P, _T]]]", _numba.njit)
    # Do not reuse a disk cache across revisions of the imported reference constants.
    return decorator(cache=False, fastmath=False, nogil=nogil)(function)


def _compile_network(function: Callable[_P, _T]) -> Callable[_P, _T]:
    """Release the GIL only at the full event-network boundary."""
    return _compile(function, nogil=True)


_LOG = tuple(float(value) for value in LOG_C)
_EXP = tuple(float(value) for value in EXP_C)
_FACTOR = float(LOG_FACTOR)
_MAGIC = float(MAGIC)
_TABLE = tuple(float(value) for value in TABLE)
_NORMALIZATION_THRESHOLD = float.fromhex("0x1.6a09ep-1")
_MIN_NORMAL = math.ldexp(1.0, -126)
_NORMAL_ROUND_THRESHOLD = _MIN_NORMAL - math.ldexp(1.0, -151)
_MIN_NORMAL64 = math.ldexp(1.0, -1022)
_SEPARATION = store(1e-30)
_ADJUSTMENT = store(0.9)
_MIN_BUDGET = store(1e-8)
_PEAK_FACTOR = store(0.001)
_MIN_STORAGE_STEP = store(0.003)


@_compile
def _safe(value: float) -> float:
    if not math.isfinite(value):
        message = "nonfinite binary64 result"
        raise UnsupportedNumericPath(message)
    if value != 0.0 and abs(value) < _MIN_NORMAL64:
        message = "binary64 subnormal result unsupported"
        raise UnsupportedNumericPath(message)
    return value


@_compile
def _normal(value: float) -> float:
    # nearest_binary(..., 24) rejects subnormal results, including the region
    # where ordinary IEEE binary32 rounding would promote to the minimum normal.
    if not math.isfinite(value) or (value != 0.0 and abs(value) < _NORMAL_ROUND_THRESHOLD):
        message = "outside finite normal binary32 range"
        raise UnsupportedNumericPath(message)
    rounded = _f64(_f32(value))
    if not math.isfinite(rounded):
        message = "outside finite normal binary32 range"
        raise UnsupportedNumericPath(message)
    return 0.0 if rounded == 0.0 else rounded


@_compile
def _store(value: float) -> float:
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        message = "negative zero is excluded"
        raise UnsupportedNumericPath(message)
    return _normal(value)


@_compile
def _internal(value: float) -> float:
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        message = "negative zero is excluded"
        raise UnsupportedNumericPath(message)
    if not math.isfinite(value):
        message = "nonfinite binary64 operand"
        raise UnsupportedNumericPath(message)
    rounded = _f64(_f32(value))
    if not math.isfinite(rounded):
        message = "internal binary32 overflow"
        raise UnsupportedNumericPath(message)
    return 0.0 if rounded == 0.0 else rounded


@_compile
def _scaled_log(base: float, exponent: float) -> float:
    normalized, order = math.frexp(base)
    if normalized < _NORMALIZATION_THRESHOLD:
        normalized *= 2.0
        order -= 1
    delta = normalized - 1.0
    ratio = delta / (normalized + 1.0)
    square = ratio * ratio
    p0, p1, p2 = _LOG
    poly = (p2 * square + p1) * square
    poly = poly + p0
    scale_y = exponent * _FACTOR
    odd = (square * ratio) * scale_y
    odd = poly * odd
    correction = (delta * ratio - delta) * scale_y
    return odd - (correction - exponent * order)


@_compile
def _power(base: float, exponent: float) -> float:
    if (
        not math.isfinite(exponent)
        or exponent < 0.0
        or _store(exponent) != exponent
        or not math.isfinite(base)
        or base < 0.0
    ):
        message = "power helper exponent/base outside supported domain"
        raise UnsupportedNumericPath(message)
    if _internal(base) != base:
        message = "power base must be previously stored binary32"
        raise UnsupportedNumericPath(message)
    if exponent == 0.0:
        return 1.0
    if base == 0.0:
        return 0.0
    if 1.0 <= exponent <= 7.0 and exponent == int(exponent):
        carried = base
        for _ in range(1, int(exponent)):
            carried = _internal(carried * base)
        return carried
    product = _scaled_log(base, exponent)
    if product < -127.0:
        return 0.0
    if product >= 128.0:
        message = "power helper logarithmic product outside ordinary range"
        raise UnsupportedNumericPath(message)
    magic_plus = product + _MAGIC
    # The magic constant has zero low word and spacing 1/16. Recover the
    # signed table index without a host-dependent bit reinterpretation.
    index = int((magic_plus - _MAGIC) * 16.0)
    position = index & 15
    leftover = (_MAGIC - magic_plus) + product
    scale = math.ldexp(1.0, (index - position) // 16)
    c0, c1, c2, c3 = _EXP
    high = (c3 * leftover + c2) * (leftover * leftover)
    low = c1 * leftover + c0
    polynomial = low + high
    polynomial = polynomial * (leftover * _TABLE[position])
    polynomial = polynomial + _TABLE[position]
    return _internal(polynomial * scale)


@_compile
def _residual(q: float, s: float, target: float, dt: float) -> float:
    return _safe(_safe(_safe(s / dt) + _safe(q * 0.5)) - target)


# array.array is not a runtime generic on all supported Python versions.
_StorageKnots = tuple["array[float]", "array[float]"]


@_compile
def _rating_lower_bound(value: float, axis: array[float]) -> int:
    left, right = 0, len(axis)
    while left < right:
        middle = (left + right) // 2
        if axis[middle] < value:
            left = middle + 1
        else:
            right = middle
    return left


@_compile
def _rating_value(value: float, axis: array[float], result: array[float]) -> float:
    if value <= axis[0]:
        return result[0]
    upper = _rating_lower_bound(value, axis)
    if upper == len(axis):
        message = "Fixed storage is outside its rated range"
        raise UnsupportedNumericPath(message)
    if value == axis[upper]:
        return result[upper]
    lower = upper - 1
    return _internal(
        result[lower] + (result[upper] - result[lower]) * ((value - axis[lower]) / (axis[upper] - axis[lower]))
    )


@_compile
def _from_q(
    q: float,
    target: float,
    a: float,
    dt: float,
    m: float,
    rating: _StorageKnots | None = None,
) -> tuple[float, float, float]:
    s = _internal(_safe(a * _power(q, m))) if rating is None else _rating_value(q, rating[1], rating[0])
    return q, s, _residual(q, s, target, dt)


@_compile
def _from_s(
    s: float,
    target: float,
    a: float,
    dt: float,
    m: float,
    rating: _StorageKnots | None = None,
) -> tuple[float, float, float]:
    if rating is not None:
        q = _rating_value(s, rating[0], rating[1])
        return q, s, _residual(q, s, target, dt)
    if m == 0.0:
        message = "zero-exponent inverse path is uncharacterized"
        raise UnsupportedNumericPath(message)
    q = _power(_internal(_safe(s / a)), _internal(_safe(1.0 / m)))
    return q, s, _residual(q, s, target, dt)


@_compile
def _iterate_step(
    pq: float,
    ps: float,
    before: float,
    current: float,
    a: float,
    dt: float,
    budget: float,
    m: float,
    limit: int,
    rating: _StorageKnots | None,
    discharge_first: bool,
    storage_interval_seconds: float,
) -> tuple[float, float, int, bool]:
    floor = 0.0 if rating is None else rating[0][0] / (storage_interval_seconds or dt)
    target = max(floor, _safe(_safe(ps / dt) + _safe(_safe(_safe(before + current) - pq) * 0.5)))
    anchor = (pq, ps, _residual(pq, ps, target, dt))
    seed = _internal(_safe(_safe(pq + current) * 0.5))
    if rating is not None:
        seed = min(seed, rating[1][-1])
    trial = _from_q(seed, target, a, dt, m, rating)
    attempt_limit = limit if storage_interval_seconds == 0.0 else limit + 1
    for iteration in range(1, attempt_limit + 1):
        if abs(trial[0] - anchor[0]) < _SEPARATION:
            trial = _from_q(_internal(_safe(trial[0] + _safe(budget * _ADJUSTMENT))), target, a, dt, m, rating)
        denominator = _safe(trial[2] - anchor[2])
        if abs(denominator) < _SEPARATION:
            candidate = _from_q(0.0, target, a, dt, m, rating)
        else:
            odd = (iteration % 2 == 1) == discharge_first
            coordinate, saved = (trial[0], anchor[0]) if odd else (trial[1], anchor[1])
            projected = _safe(coordinate - _safe(_safe(coordinate - saved) / denominator * trial[2]))
            proposal = _internal(max(0.0, projected))
            candidate = (
                _from_q(proposal, target, a, dt, m, rating) if odd else _from_s(proposal, target, a, dt, m, rating)
            )
        if abs(candidate[2]) < budget:
            return candidate[0], candidate[1], iteration, False
        if storage_interval_seconds and iteration == attempt_limit:
            discharge = _internal(_safe((trial[0] + candidate[0]) * 0.5))
            q, s, _ = _from_q(discharge, target, a, dt, m, rating)
            return q, s, iteration, True
        opposite = trial[2] < 0.0 < anchor[2] or anchor[2] < 0.0 < trial[2]
        keep = _safe(candidate[2] * anchor[2]) <= 0.0 if opposite else abs(trial[2]) >= abs(anchor[2])
        if not keep:
            anchor = trial
        trial = candidate
    return 0.0, 0.0, 0, False


@_compile
def _step(
    pq: float, ps: float, before: float, current: float, a: float, dt: float, budget: float, m: float, limit: int
) -> tuple[float, float, bool]:
    q, s, iterations, _ = _iterate_step(pq, ps, before, current, a, dt, budget, m, limit, None, True, 0.0)
    return q, s, iterations != 0


@_compile
def _nonlinear(
    incoming: array[float], q: array[float], s: array[float], a: float, dt: float, m: float, budget: float, limit: int
) -> int:
    q[0] = 0.0
    s[0] = a if m == 0.0 else 0.0
    for i in range(1, len(incoming)):
        before, current = incoming[i - 1], incoming[i]
        pq, ps = q[i - 1], s[i - 1]
        if before == 0.0 and current == 0.0 and pq == 0.0 and (ps == 0.0 or m == 0.0):
            q[i], s[i] = pq, ps
        else:
            q[i], s[i], accepted = _step(pq, ps, before, current, a, dt, budget, m, limit)
            if not accepted:
                return i
    return 0


@_compile
def _linear(incoming: array[float], q: array[float], s: array[float], k: float, hours: float) -> None:
    twice = _safe(k + k)
    denominator = _safe(twice + hours)
    if denominator <= 0.0:
        message = "linear denominator not positive"
        raise UnsupportedNumericPath(message)
    inflow_factor = _safe(hours / denominator)
    retention = _safe(_safe(twice - hours) / denominator)
    carried = incoming[0]
    q[0] = carried
    s[0] = _store(_safe(_safe(3600.0 * k) * carried))
    for i in range(1, len(incoming)):
        carried = max(
            0.0, _safe(_safe(_safe(incoming[i - 1] + incoming[i]) * inflow_factor) + _safe(carried * retention))
        )
        q[i] = _store(carried)
        s[i] = _store(_safe(_safe(3600.0 * k) * carried))


@_compile
def _flat_rating_span(discharge: float, rating: _StorageKnots) -> float:
    volume, outflow = rating
    first = _rating_lower_bound(discharge, outflow)
    last = first
    while last + 1 < len(outflow) and outflow[last + 1] == discharge:
        last += 1
    return volume[last] - volume[first] if last > first else 0.0


@_compile
def _storage_substeps(
    pq: float,
    ps: float,
    before: float,
    after: float,
    dt: float,
    a: float,
    exponent: float,
    budget: float,
    rating: _StorageKnots | None,
) -> tuple[float, float, bool]:
    step, remaining = dt, 1
    discharge_first = True
    checked_discharge = pq
    while remaining:
        inflow = before + (after - before) / remaining
        q, s, iterations, used_limit_fallback = _iterate_step(
            pq, ps, before, inflow, a, step, budget, exponent, 50, rating, discharge_first, dt
        )
        if iterations == 0:
            return 0.0, 0.0, False
        if iterations % 2 == 0:
            discharge_first = not discharge_first
        if not used_limit_fallback and abs(q - checked_discharge) >= 10 * budget:
            checked_discharge = _internal((pq + q) / 2)
            if step / dt >= _MIN_STORAGE_STEP and (
                rating is None or _flat_rating_span(checked_discharge, rating) <= budget * step
            ):
                _, midpoint_storage, _ = _from_q(checked_discharge, 0.0, a, step, exponent, rating)
                mean_inflow = (3 * before + inflow) / 4
                residual = (midpoint_storage - ps) * 2 / step + (checked_discharge + pq) / 2 - mean_inflow
                if abs(residual) >= budget:
                    remaining *= 2
                    step /= 2
                    continue
        pq, ps, before = q, s, inflow
        checked_discharge = q
        remaining -= 1
        while remaining and remaining % 2 == 0:
            step *= 2
            remaining //= 2
    return pq, ps, True


@_compile_network
def _storage_into(
    inlet: array[float],
    outflow: array[float],
    volume: array[float],
    hours: float,
    seconds: float,
    k: float,
    exponent: float,
    rating: _StorageKnots | None,
) -> int:
    if rating is None and exponent == 1.0:
        _linear(inlet, outflow, volume, k, hours)
        return 0
    peak = 0.0
    for i in range(1, len(inlet)):
        peak = max(peak, inlet[i])
    budget = max(_MIN_BUDGET, peak * _PEAK_FACTOR)
    a = _store(3600.0 * k)
    q = inlet[0]
    s = _from_q(q, 0.0, a, seconds, exponent, rating)[1]
    outflow[0] = q
    volume[0] = s
    for i in range(1, len(inlet)):
        before, after = inlet[i - 1], inlet[i]
        if before or after or q:
            q, s, accepted = _storage_substeps(q, s, before, after, seconds, a, exponent, budget, rating)
            if not accepted:
                return i
        outflow[i] = q
        volume[i] = s
    return 0


@_compile
def _validate(incoming: array[float]) -> None:
    if len(incoming) < 2 or incoming[0] != 0.0:
        message = "reach requires initial zero and nonempty horizon"
        raise UnsupportedNumericPath(message)
    for value in incoming:
        if not math.isfinite(value) or value < 0.0 or _internal(value) != value:
            message = "inflow must be finite nonnegative stored binary32"
            raise UnsupportedNumericPath(message)


@_compile
def _reach_into(
    incoming: array[float],
    q: array[float],
    s: array[float],
    coefficient: float,
    coefficient_seconds: float,
    copies_inflow: bool,
    seconds: float,
    exponent: float,
    hours: float,
    has_hours: bool,
    limit: int,
) -> tuple[float, float, float, float, float, float, bool, int]:
    _validate(incoming)
    m = _store(exponent)
    if m < 0.0:
        message = "negative exponents unsupported"
        raise UnsupportedNumericPath(message)
    k = _store(coefficient)
    h = _store(hours) if has_hours else 0.0
    # The residual budget depends on the complete incoming series, not a running maximum.
    peak = 0.0
    for i in range(1, len(incoming)):
        peak = max(peak, incoming[i])
    budget = max(_MIN_BUDGET, _safe(peak * _PEAK_FACTOR))
    a, dt = coefficient_seconds, seconds
    linear = m == 1.0 and not copies_inflow
    failed = 0
    if copies_inflow:
        if k != 0.0 or a != 0.0:
            message = "Copy reach has nonzero routing coefficient"
            raise UnsupportedNumericPath(message)
        for i in range(len(incoming)):
            q[i] = incoming[i]
            s[i] = 0.0
    elif linear:
        if not has_hours:
            message = "linear routing requires the actual stored input timestep hours"
            raise UnsupportedNumericPath(message)
        _linear(incoming, q, s, k, h)
    else:
        a, dt = _store(_safe(k * 3600.0)), _store(seconds)
        if a <= 0.0 or dt <= 0.0:
            message = "stored coefficient or duration not positive"
            raise UnsupportedNumericPath(message)
        failed = _nonlinear(incoming, q, s, a, dt, m, budget, limit)
    return k, a, dt, m, peak, budget, linear, failed


def _require_convergence(reach_id: int, failed: int, limit: int) -> None:
    if failed:
        message = f"reach {reach_id}, sample {failed}: sample {failed}: no candidate accepted within {limit} updates"
        raise UnsupportedNumericPath(message)


def route_reach_compiled(
    incoming: tuple[float, ...],
    geometry: ReachGeometry,
    seconds: float,
    membership: tuple[int, ...],
    *,
    exponent: float = 0.8,
    limit: int = 50,
    hours: float | None = None,
) -> ReachResult:
    """Return complete Q/S with no diagnostic State or candidate allocations."""
    if type(limit) is not int or not 1 <= limit <= 50:
        message = "iteration limit must be integer 1..50"
        raise UnsupportedNumericPath(message)
    values = array("d", incoming)
    q = array("d", [0.0]) * len(incoming)
    s = array("d", [0.0]) * len(incoming)
    k, a, dt, m, peak, budget, linear, failed = _reach_into(
        values,
        q,
        s,
        geometry.coefficient,
        geometry.coefficient_seconds,
        geometry.copies_inflow,
        seconds,
        exponent,
        hours if hours is not None else 0.0,
        hours is not None,
        limit,
    )
    _require_convergence(geometry.reach_id, failed, limit)
    return ReachResult(
        geometry.reach_id, k, a, dt, m, membership, incoming, peak, budget, tuple(q), tuple(s), (), (), linear
    )


@_compile
def _add(left: array[float], right: array[float]) -> list[float]:
    return [_internal(_safe(left[i] + right[i])) for i in range(len(left))]


def add_stored_compiled(left: tuple[float, ...], right: tuple[float, ...]) -> tuple[float, ...]:
    """Combine branches in the original order with the same binary32 store."""
    if len(left) != len(right):
        message = "branch horizons differ"
        raise UnsupportedNumericPath(message)
    return tuple(_add(array("d", left), array("d", right)))


@_compile
def _weight_total(weights: array[float]) -> float:
    total = 0.0
    for weight in weights:
        total = total + weight
    return _normal(total)


@_compile
def _source(
    weights: array[float],
    n: int,
    denominator: float,
    reciprocal_duration: float,
    allowance: float,
    area: float,
    depth: float,
    impervious: float,
    il: float,
    cl: float,
    mode: int,
) -> tuple[list[float], list[float], list[float], list[float], int, float, list[int]]:
    scale = (1000.0 * area) * reciprocal_duration
    pervious = 1.0 - impervious
    remaining = pervious * il
    effective_allowance = allowance * pervious
    crossing = 0
    equality: list[int] = []
    rain = [0.0] * len(weights)
    post = [0.0] * len(weights)
    excess = [0.0] * len(weights)
    flow = [0.0] * (n + 1)
    for i in range(len(weights)):
        amount = _normal((weights[i] / denominator) * depth)
        rain[i] = amount
        after = 0.0
        if crossing:
            after = amount
        else:
            remaining = remaining - amount
            if remaining < 0.0:
                crossing = i + 1
                after = _normal(-remaining)
            elif remaining == 0.0:
                equality.append(i + 1)
        post[i] = after
        excess[i] = _normal(after * cl if mode == 2 else max(0.0, after - effective_allowance))
        flow[i + 1] = _normal(excess[i] * scale)
    return rain, post, excess, flow, crossing, remaining, equality


@_compile
def _prepare_header(weights: array[float], n: int, hours: float, cl: float, mode: int) -> tuple[float, float, float]:
    if len(weights) > n:
        message = "rainfall weights exceed calculation horizon"
        raise UnsupportedNumericPath(message)
    denominator = _weight_total(weights)
    if denominator <= 0.0:
        message = "stored rainfall weight denominator nonpositive"
        raise UnsupportedNumericPath(message)
    duration = _normal(hours * 3600.0)
    if duration <= 0.0:
        message = "stored timestep duration nonpositive"
        raise UnsupportedNumericPath(message)
    if mode == 2 and not 0.0 <= cl <= 1.0:
        message = "runoff coefficient must be a fraction in [0, 1]"
        raise UnsupportedNumericPath(message)
    allowance = cl * hours if mode == 1 else 0.0
    return denominator, duration, allowance


@_compile
def _validate_impervious(value: float, source_id: int) -> None:
    if not 0.0 <= value <= 1.0:
        message = f"source {source_id}: impervious fraction outside [0, 1]"
        raise UnsupportedNumericPath(message)


def prepare_compiled(event: Event) -> Preparation:
    """Apply the existing loss equations using ordinary p53 operations and stores."""
    weights = array("d", (weight.stored for weight in event.weights))
    denominator, duration, allowance = _prepare_header(
        weights, event.n, event.h.stored, event.cl.stored, event.loss_model
    )
    all_rain: list[tuple[float, ...]] = []
    all_post: list[tuple[float, ...]] = []
    all_excess: list[tuple[float, ...]] = []
    all_flows: list[tuple[float, ...]] = []
    crossings: list[LossCrossing] = []
    for i, (area, depth, impervious) in enumerate(zip(event.areas, event.depths, event.impervious, strict=True), 1):
        _validate_impervious(impervious.stored, i)
        rain, post, excess, flow, crossing, remaining, equality = _source(
            weights,
            event.n,
            denominator,
            1.0 / duration,
            allowance,
            area.stored,
            depth.stored,
            impervious.stored,
            event.il.stored,
            event.cl.stored,
            event.loss_model,
        )
        all_rain.append(tuple(rain))
        all_post.append(tuple(post))
        all_excess.append(tuple(excess))
        all_flows.append(tuple(flow))
        crossings.append(LossCrossing(i, crossing or None, Fraction(remaining), tuple(equality)))
    return Preparation(
        denominator,
        tuple(all_rain),
        tuple(all_post),
        tuple(all_excess),
        tuple(all_flows),
        tuple(crossings),
        duration,
        Fraction(allowance),
    )


@dataclass(frozen=True, slots=True)
class _NetworkPlan:
    """Immutable original-order operations and bindings, without event hydraulic state."""

    operations: tuple[int, ...]
    reaches: tuple[tuple[int, int, tuple[int, ...]], ...]
    prints: tuple[tuple[int, int, tuple[int, ...]], ...]
    outlet: int


@lru_cache(maxsize=32)
def _network_plan(  # noqa: C901 -- mirror the ordered reference controls and branch guards
    codes: tuple[int, ...], source_count: int
) -> _NetworkPlan:
    if 6 in codes or 16 in codes:
        message = "Compiled CMD does not implement fixed storage routing"
        raise UnsupportedNumericPath(message)
    operations: list[int] = []
    reaches: list[tuple[int, int, tuple[int, ...]]] = []
    prints: list[tuple[int, int, tuple[int, ...]]] = []
    stack: list[tuple[int, tuple[int, ...]]] = []
    active = -1
    members: tuple[int, ...] = ()
    next_source = 0
    next_row = source_count
    for control_index, code in enumerate(codes, 1):
        if code == 2 and active < 0:
            message = "code-2 source needs an existing running hydrograph"
            raise UnsupportedNumericPath(message)
        if code in (1, 2, 11):
            if next_source >= source_count:
                message = "event not complete"
                raise UnsupportedNumericPath(message)
            if active < 0:
                active = next_source
            else:
                operations.extend((0, active, next_source))
                active = next_row
                next_row += 1
            next_source += 1
            members = (*members, next_source)
        elif code == 3:
            if active < 0:
                message = "invalid active branch"
                raise UnsupportedNumericPath(message)
            stack.append((active, members))
            active, members = -1, ()
        elif code == 4:
            if active < 0 or not stack:
                message = "invalid confluence"
                raise UnsupportedNumericPath(message)
            saved, saved_members = stack.pop()
            operations.extend((0, active, saved))
            active = next_row
            next_row += 1
            members = (*members, *saved_members)
        elif code == 7:
            if active < 0:
                message = "code-7 print has no active hydrograph"
                raise UnsupportedNumericPath(message)
            prints.append((control_index, active, members))
        if code in (1, 2, 5, 11):
            if active < 0:
                message = "reach has no active source"
                raise UnsupportedNumericPath(message)
            operations.extend((1, active, len(reaches)))
            reaches.append((active, next_row, members))
            active = next_row
            next_row += 1
    if active < 0 or stack or next_source != source_count:
        message = "event not complete"
        raise UnsupportedNumericPath(message)
    return _NetworkPlan(tuple(operations), tuple(reaches), tuple(prints), active)


@_compile_network
def _network_into(
    operations: array[int],
    coefficients: array[float],
    flows: array[float],
    storage: array[float],
    metadata: array[float],
    source_count: int,
    horizon: int,
    seconds: float,
    exponent: float,
    hours: float,
) -> tuple[int, int]:
    values = _numpy.frombuffer(flows, dtype=_numpy.float64).reshape((-1, horizon))
    stores = _numpy.frombuffer(storage, dtype=_numpy.float64).reshape((-1, horizon))
    details = _numpy.frombuffer(metadata, dtype=_numpy.float64).reshape((-1, 6))
    for operation in range(len(operations) // 3):
        kind, left, right = operations[operation * 3], operations[operation * 3 + 1], operations[operation * 3 + 2]
        out = values[source_count + operation]
        if kind == 0:
            for i in range(horizon):
                out[i] = _internal(_safe(values[left, i] + values[right, i]))
        else:
            k, a, dt, m, peak, budget, _, failed = _reach_into(
                values[left],
                out,
                stores[right],
                coefficients[right * 3],
                coefficients[right * 3 + 1],
                coefficients[right * 3 + 2] != 0.0,
                seconds,
                exponent,
                hours,
                True,
                50,
            )
            if failed:
                return right, failed
            details[right, 0] = k
            details[right, 1] = a
            details[right, 2] = dt
            details[right, 3] = m
            details[right, 4] = peak
            details[right, 5] = budget
    return 0, 0


@dataclass(frozen=True, slots=True)
class _NetworkBuffers:
    """Private event-owned buffers; no live storage is exposed across calls."""

    plan: _NetworkPlan
    operations: array[int]
    coefficients: array[float]
    flows: array[float]
    storage: array[float]
    metadata: array[float]


def _resolve_plan(event: Event) -> _NetworkPlan:
    if any(control.code in (8, 18) for control in event.controls):
        message = "Hydrograph translation requires the reference CMD implementation"
        raise UnsupportedNumericPath(message)
    event.validate_code11_layout()
    return _network_plan(tuple(control.code for control in event.controls), event.source_count)


def _allocate_network(
    event: Event, geometry: Geometry, plan: _NetworkPlan, source_flows: array[float] | None = None
) -> _NetworkBuffers:
    horizon = event.n + 1
    operation_count = len(plan.operations) // 3
    reach_count = len(plan.reaches)
    if reach_count > len(geometry.reaches):
        message = "event not complete"
        raise UnsupportedNumericPath(message)
    # Coefficients are bound from the actual geometry on every call, not cached by float equality.
    coefficients = array(
        "d",
        (
            value
            for reach in geometry.reaches[:reach_count]
            for value in (reach.coefficient, reach.coefficient_seconds, float(reach.copies_inflow))
        ),
    )
    flows = source_flows if source_flows is not None else array("d", [0.0]) * (event.source_count * horizon)
    flows.extend(array("d", [0.0]) * (operation_count * horizon))
    return _NetworkBuffers(
        plan,
        array("q", plan.operations),
        coefficients,
        flows,
        array("d", [0.0]) * (reach_count * horizon),
        array("d", [0.0]) * (reach_count * 6),
    )


def _route_buffers(event: Event, geometry: Geometry, preparation: Preparation) -> _NetworkBuffers:
    """Execute the full original network into event-owned numeric buffers."""
    plan = _resolve_plan(event)
    horizon = event.n + 1
    if len(preparation.hydrographs) != event.source_count or any(
        len(flow) != horizon for flow in preparation.hydrographs
    ):
        message = "branch horizons differ"
        raise UnsupportedNumericPath(message)
    buffers = _allocate_network(event, geometry, plan, array("d", chain.from_iterable(preparation.hydrographs)))
    failed_reach, failed_sample = _network_into(
        buffers.operations,
        buffers.coefficients,
        buffers.flows,
        buffers.storage,
        buffers.metadata,
        event.source_count,
        horizon,
        preparation.seconds,
        event.m.stored,
        event.h.stored,
    )
    if failed_sample:
        _require_convergence(geometry.reaches[failed_reach].reach_id, failed_sample, 50)
    return buffers


def route_network_compiled(event: Event, geometry: Geometry, preparation: Preparation) -> NetworkResult:
    """Execute immutable control bindings with complete immutable reach results."""
    buffers = _route_buffers(event, geometry, preparation)
    plan, flows, storage, metadata = buffers.plan, buffers.flows, buffers.storage, buffers.metadata
    horizon = event.n + 1
    operation_count = len(plan.operations) // 3
    # Box each distinct flow row only once, preserving immutable result ownership.
    series = [*preparation.hydrographs]
    series.extend(
        tuple(flows[row * horizon : (row + 1) * horizon].tolist())
        for row in range(event.source_count, event.source_count + operation_count)
    )
    reaches: list[ReachResult] = []
    for index, (incoming, out, members) in enumerate(plan.reaches):
        geom = geometry.reaches[index]
        k, a, dt, m, peak, budget = metadata[index * 6 : (index + 1) * 6]
        reaches.append(
            ReachResult(
                geom.reach_id,
                k,
                a,
                dt,
                m,
                members,
                series[incoming],
                peak,
                budget,
                series[out],
                tuple(storage[index * horizon : (index + 1) * horizon].tolist()),
                (),
                (),
                m == 1.0 and not geom.copies_inflow,
            )
        )
    return NetworkResult(
        tuple(reaches),
        series[plan.outlet],
        tuple(PrintResult(control, members, series[row]) for control, row, members in plan.prints),
    )


@_compile_network
def _prepare_route_into(
    operations: array[int],
    coefficients: array[float],
    flows: array[float],
    storage: array[float],
    metadata: array[float],
    sources: array[float],
    weights: array[float],
    horizon: int,
    hours: float,
    exponent: float,
    il: float,
    cl: float,
    mode: int,
) -> tuple[int, int]:
    denominator, duration, allowance = _prepare_header(weights, horizon - 1, hours, cl, mode)
    source_count = len(sources) // 3
    for i in range(source_count):
        area, depth, impervious = sources[3 * i], sources[3 * i + 1], sources[3 * i + 2]
        _validate_impervious(impervious, i + 1)
        _, _, _, flow, _, _, _ = _source(
            weights, horizon - 1, denominator, 1.0 / duration, allowance, area, depth, impervious, il, cl, mode
        )
        for j in range(horizon):
            flows[i * horizon + j] = flow[j]
    return _network_into(
        operations, coefficients, flows, storage, metadata, source_count, horizon, duration, exponent, hours
    )


def _prepared_route_buffers(event: Event, geometry: Geometry) -> _NetworkBuffers:
    """Run the shared source and reach kernels without boxing intermediate series."""
    plan = _resolve_plan(event)
    # The engine adapter has already validated the complete input model and controls.
    sources = array(
        "d",
        (value.stored for source in zip(event.areas, event.depths, event.impervious, strict=True) for value in source),
    )
    buffers = _allocate_network(event, geometry, plan)
    failed_reach, failed_sample = _prepare_route_into(
        buffers.operations,
        buffers.coefficients,
        buffers.flows,
        buffers.storage,
        buffers.metadata,
        sources,
        array("d", (weight.stored for weight in event.weights)),
        event.n + 1,
        event.h.stored,
        event.m.stored,
        event.il.stored,
        event.cl.stored,
        event.loss_model,
    )
    if failed_sample:
        _require_convergence(geometry.reaches[failed_reach].reach_id, failed_sample, 50)
    return buffers


def _materialise_sites(event: Event, geometry: Geometry, buffers: _NetworkBuffers) -> NetworkSites:
    """Copy only physical sites, outlet and required code-11 taps from complete buffers."""
    plan, flows, storage, metadata = buffers.plan, buffers.flows, buffers.storage, buffers.metadata
    horizon = event.n + 1

    def row(index: int) -> tuple[float, ...]:
        return tuple(flows[index * horizon : (index + 1) * horizon].tolist())

    first_source = None
    first_reach = None
    if event.controls and event.controls[0].code == 11 and plan.reaches:
        incoming, out, members = plan.reaches[0]
        geom = geometry.reaches[0]
        k, a, dt, m, peak, budget = metadata[:6]
        first_source = row(0)
        first_reach = ReachResult(
            geom.reach_id,
            k,
            a,
            dt,
            m,
            members,
            row(incoming),
            peak,
            budget,
            row(out),
            tuple(storage[:horizon].tolist()),
            (),
            (),
            m == 1.0 and not geom.copies_inflow,
        )
    prints = tuple(PrintResult(control, members, row(index)) for control, index, members in plan.prints)
    return NetworkSites(event.source_count, len(plan.reaches), row(plan.outlet), prints, first_source, first_reach)


def compute_compiled(event: Event, geometry: Geometry) -> tuple[Preparation, NetworkResult]:
    """Run the compact prepared event; compiler failures are explicit, never fallback."""
    try:
        preparation = prepare_compiled(event)
        network = route_network_compiled(event, geometry, preparation)
    except _NUMBA_ERROR as exc:
        message = f"Numba CMD compilation/execution unavailable: {exc}"
        raise ImportError(message) from exc
    return preparation, network


def _compiled_fixed_storage(event: Event, control: Control, incoming: tuple[float, ...]) -> FixedStorageResult:
    k = 0.0 if control.storage_ks is None else control.storage_ks.stored
    exponent = 1.0 if control.storage_ms is None else control.storage_ms.stored
    hours = event.h.stored
    seconds = store(hours * 3600.0)
    rating = control.resolve_storage_rating(incoming)
    if rating is None and (k <= 0 or exponent <= 0):
        message = "Fixed storage needs a supported positive relation and timestep"
        raise UnsupportedNumericPath(message)
    knots = None if rating is None else (array("d", rating.volume), array("d", rating.discharge))
    cease_to_flow = 0.0 if rating is None else rating.volume[0]
    inlet, filling_volume = incoming, ()
    if control.storage_deficit:
        inlet, filling_volume = fill_storage_deficit(incoming, control.storage_deficit, seconds, cease_to_flow)
    outflow = array("d", [0.0]) * len(inlet)
    volume = array("d", [0.0]) * len(inlet)
    failed = _storage_into(array("d", inlet), outflow, volume, hours, seconds, k, exponent, knots)
    if failed:
        message = f"Fixed storage sample {failed}: no candidate accepted within 50 updates"
        raise UnsupportedNumericPath(message)
    return FixedStorageResult(
        len(event.controls) - 1,
        incoming,
        tuple(outflow),
        filling_volume + tuple(volume[len(filling_volume) :]),
    )


def _compiled_storage_sites(event: Event, geometry: Geometry) -> NetworkSites:
    control = event.controls[-2]
    if control.code not in (6, 16) or event.controls[-1].code != 7:
        message = "Compiled fixed storage must immediately precede the terminal print"
        raise UnsupportedNumericPath(message)
    if event.areas:
        # The storage consumes the compiled prefix outlet. Keep all earlier
        # print identities and replace the temporary terminal print.
        prefix = replace(event, controls=(*event.controls[:-2], event.controls[-1]))
        sites = _materialise_sites(prefix, geometry, _prepared_route_buffers(prefix, geometry))
        storage = _compiled_fixed_storage(event, control, sites.outlet)
        terminal = replace(sites.prints[-1], q=storage.outflow, control_index_one_based=len(event.controls))
        return replace(sites, outlet=storage.outflow, prints=(*sites.prints[:-1], terminal), storage=storage)
    prescribed = event.controls[0].io_definition
    if not isinstance(prescribed, PrescribedIO) or tuple(c.code for c in event.controls) != (9, 7, control.code, 7):
        message = "Compiled area-free storage requires a prescribed inlet and two prints"
        raise UnsupportedNumericPath(message)
    incoming = prescribed_transfer(prescribed, event.n + 1)
    storage = _compiled_fixed_storage(event, control, incoming)
    prints = (PrintResult(2, (), incoming), PrintResult(4, (), storage.outflow))
    return NetworkSites(0, 0, storage.outflow, prints, None, None, storage)


def compute_compiled_sites(event: Event, geometry: Geometry) -> NetworkSites:
    """For validated engine inputs, retain full numeric routing but box only physical outputs."""
    try:
        if any(control.code in (6, 16) for control in event.controls):
            return _compiled_storage_sites(event, geometry)
        buffers = _prepared_route_buffers(event, geometry)
    except _NUMBA_ERROR as exc:
        message = f"Numba CMD compilation/execution unavailable: {exc}"
        raise ImportError(message) from exc
    return _materialise_sites(event, geometry, buffers)
