"""Opt-in Numba execution of the bounded CMD arithmetic, without candidate histories.

Every operation follows the reference order. Binary64 is sufficient for the p53
operations on admitted binary32 operands (the intermediate exponent range is
strictly inside ordinary binary64). No transcendental replacement or fastmath.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable
from fractions import Fraction
from importlib import import_module
from typing import ParamSpec, TypeVar, cast

from .geometry import Geometry, ReachGeometry
from .models import Event
from .power import EXP_C, LOG_C, LOG_FACTOR, MAGIC, TABLE
from .precision import UnsupportedNumericPath, safe64, store
from .preparation import LossCrossing, Preparation
from .routing import NetworkResult, ReachResult, route_network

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


def _compile(function: Callable[_P, _T]) -> Callable[_P, _T]:
    decorator = cast("Callable[..., Callable[[Callable[_P, _T]], Callable[_P, _T]]]", _numba.njit)
    # Do not reuse a disk cache across revisions of the imported reference constants.
    return decorator(cache=False, fastmath=False)(function)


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


@_compile
def _from_q(q: float, target: float, a: float, dt: float, m: float) -> tuple[float, float, float]:
    s = _internal(_safe(a * _power(q, m)))
    return q, s, _residual(q, s, target, dt)


@_compile
def _from_s(s: float, target: float, a: float, dt: float, m: float) -> tuple[float, float, float]:
    if m == 0.0:
        message = "zero-exponent inverse path is uncharacterized"
        raise UnsupportedNumericPath(message)
    q = _power(_internal(_safe(s / a)), _internal(_safe(1.0 / m)))
    return q, s, _residual(q, s, target, dt)


@_compile
def _step(
    pq: float, ps: float, before: float, current: float, a: float, dt: float, budget: float, m: float, limit: int
) -> tuple[float, float, bool]:
    target = max(0.0, _safe(_safe(ps / dt) + _safe(_safe(_safe(before + current) - pq) * 0.5)))
    anchor = (pq, ps, _residual(pq, ps, target, dt))
    trial = _from_q(_internal(_safe(_safe(pq + current) * 0.5)), target, a, dt, m)
    for iteration in range(1, limit + 1):
        if abs(trial[0] - anchor[0]) < _SEPARATION:
            trial = _from_q(_internal(_safe(trial[0] + _safe(budget * _ADJUSTMENT))), target, a, dt, m)
        denominator = _safe(trial[2] - anchor[2])
        if abs(denominator) < _SEPARATION:
            candidate = _from_q(0.0, target, a, dt, m)
        else:
            odd = iteration % 2 == 1
            coordinate, saved = (trial[0], anchor[0]) if odd else (trial[1], anchor[1])
            projected = _safe(coordinate - _safe(_safe(coordinate - saved) / denominator * trial[2]))
            proposal = _internal(max(0.0, projected))
            candidate = _from_q(proposal, target, a, dt, m) if odd else _from_s(proposal, target, a, dt, m)
        if abs(candidate[2]) < budget:
            return candidate[0], candidate[1], True
        opposite = trial[2] < 0.0 < anchor[2] or anchor[2] < 0.0 < trial[2]
        keep = _safe(candidate[2] * anchor[2]) <= 0.0 if opposite else abs(trial[2]) >= abs(anchor[2])
        if not keep:
            anchor = trial
        trial = candidate
    return 0.0, 0.0, False


@_compile
def _nonlinear(
    incoming: array[float], a: float, dt: float, m: float, budget: float, limit: int
) -> tuple[list[float], list[float], int]:
    q = [0.0] * len(incoming)
    s = [0.0] * len(incoming)
    if m == 0.0:
        s[0] = a
    for i in range(1, len(incoming)):
        before, current = incoming[i - 1], incoming[i]
        pq, ps = q[i - 1], s[i - 1]
        if before == 0.0 and current == 0.0 and pq == 0.0 and (ps == 0.0 or m == 0.0):
            q[i], s[i] = pq, ps
        else:
            q[i], s[i], accepted = _step(pq, ps, before, current, a, dt, budget, m, limit)
            if not accepted:
                return q, s, i
    return q, s, 0


@_compile
def _linear(incoming: array[float], k: float, hours: float) -> tuple[list[float], list[float]]:
    twice = _safe(k + k)
    denominator = _safe(twice + hours)
    if denominator <= 0.0:
        message = "linear denominator not positive"
        raise UnsupportedNumericPath(message)
    inflow_factor = _safe(hours / denominator)
    retention = _safe(_safe(twice - hours) / denominator)
    q = [0.0] * len(incoming)
    s = [0.0] * len(incoming)
    carried = 0.0
    for i in range(1, len(incoming)):
        carried = max(
            0.0, _safe(_safe(_safe(incoming[i - 1] + incoming[i]) * inflow_factor) + _safe(carried * retention))
        )
        q[i] = _store(carried)
        s[i] = _store(_safe(_safe(3600.0 * k) * carried))
    return q, s


@_compile
def _validate(incoming: array[float]) -> None:
    for value in incoming:
        if not math.isfinite(value) or value < 0.0 or _internal(value) != value:
            message = "inflow must be finite nonnegative stored binary32"
            raise UnsupportedNumericPath(message)


def route_reach_compiled(  # noqa: C901 -- mirror reference reach type and input guards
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
    if len(incoming) < 2 or incoming[0] != 0.0:
        message = "reach requires initial zero and nonempty horizon"
        raise UnsupportedNumericPath(message)
    values = array("d", incoming)
    _validate(values)
    m = _store(exponent)
    if m < 0.0:
        message = "negative exponents unsupported"
        raise UnsupportedNumericPath(message)
    k = _store(geometry.coefficient)
    h = _store(hours) if hours is not None else 0.0
    peak = max(incoming[1:], default=0.0)
    budget = max(_MIN_BUDGET, safe64(peak * _PEAK_FACTOR))
    a, dt = geometry.coefficient_seconds, seconds
    linear = m == 1.0 and geometry.length_km != 0.0
    if geometry.length_km == 0.0:
        if k != 0.0 or a != 0.0:
            message = "zero-length copy reach has nonzero routing coefficient"
            raise UnsupportedNumericPath(message)
        q, s = incoming, (0.0,) * len(incoming)
    elif linear:
        if hours is None:
            message = "linear routing requires the actual stored input timestep hours"
            raise UnsupportedNumericPath(message)
        q_values, s_values = _linear(values, k, h)
        q, s = tuple(q_values), tuple(s_values)
    else:
        a, dt = _store(safe64(k * 3600.0)), _store(seconds)
        if a <= 0.0 or dt <= 0.0:
            message = "stored coefficient or duration not positive"
            raise UnsupportedNumericPath(message)
        q_values, s_values, failed = _nonlinear(values, a, dt, m, budget, limit)
        if failed:
            message = f"reach {geometry.reach_id}, sample {failed}: sample {failed}: no candidate accepted within {limit} updates"
            raise UnsupportedNumericPath(message)
        q, s = tuple(q_values), tuple(s_values)
    return ReachResult(geometry.reach_id, k, a, dt, m, membership, incoming, peak, budget, q, s, (), (), linear)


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


def prepare_compiled(event: Event) -> Preparation:
    """Apply the existing loss equations using ordinary p53 operations and stores."""
    if len(event.weights) > event.n:
        message = "rainfall weights exceed calculation horizon"
        raise UnsupportedNumericPath(message)
    weights = array("d", (weight.stored for weight in event.weights))
    denominator = _weight_total(weights)
    if denominator <= 0.0:
        message = "stored rainfall weight denominator nonpositive"
        raise UnsupportedNumericPath(message)
    duration = _normal(event.h.stored * 3600.0)
    if duration <= 0.0:
        message = "stored timestep duration nonpositive"
        raise UnsupportedNumericPath(message)
    if event.loss_model == 2 and not 0.0 <= event.cl.stored <= 1.0:
        message = "runoff coefficient must be a fraction in [0, 1]"
        raise UnsupportedNumericPath(message)
    allowance = event.cl.stored * event.h.stored if event.loss_model == 1 else 0.0
    all_rain: list[tuple[float, ...]] = []
    all_post: list[tuple[float, ...]] = []
    all_excess: list[tuple[float, ...]] = []
    all_flows: list[tuple[float, ...]] = []
    crossings: list[LossCrossing] = []
    for i, (area, depth, impervious) in enumerate(zip(event.areas, event.depths, event.impervious, strict=True), 1):
        if not 0.0 <= impervious.stored <= 1.0:
            message = f"source {i}: impervious fraction outside [0, 1]"
            raise UnsupportedNumericPath(message)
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


def compute_compiled(event: Event, geometry: Geometry) -> tuple[Preparation, NetworkResult]:
    """Run the compact prepared event; compiler failures are explicit, never fallback."""
    try:
        preparation = prepare_compiled(event)
        network = route_network(event, geometry, preparation, compiled=True)
    except _NUMBA_ERROR as exc:
        message = f"Numba CMD compilation/execution unavailable: {exc}"
        raise ImportError(message) from exc
    return preparation, network
