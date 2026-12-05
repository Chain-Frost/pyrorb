"""Read-only, research-exposed CMD 6.44 v6 routing and ordered network execution.

The stored candidate is a transcription of owner-authorised reconstructed procedures,
not independent native decoding. No filesystem or process effects occur in these kernels.
"""

import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from itertools import pairwise

from ..engine_types import DiagnosticFlowKind
from .geometry import Geometry, ReachGeometry
from .models import Control, DischargeFormula, DischargeTable, Event, PrescribedIO, StorageRating
from .power import bounded_power
from .precision import UnsupportedNumericPath, internal_store, safe64, store
from .preparation import Preparation


@dataclass(frozen=True, slots=True)
class State:
    """Actual accepted Q/S (binary32), plus target-dependent binary64 residual."""

    q: float
    s: float
    r: float


@dataclass(frozen=True, slots=True)
class CandidateRecord:
    """An actually executed alternating-coordinate candidate update."""

    iteration: int
    coordinate: str
    trial: State
    anchor: State
    candidate: State
    budget: float
    accepted: bool


@dataclass(frozen=True, slots=True)
class StepRecord:
    """An active or leading-zero nonlinear sample, with its actual carry."""

    index: int
    target: float
    previous_q: float
    previous_s: float
    previous_i: float
    current_i: float
    candidates: tuple[CandidateRecord, ...]
    carried_q: float
    carried_s: float
    carried_i: float


@dataclass(frozen=True, slots=True)
class ReachResult:
    """Complete reached horizon in original encounter order."""

    reach_id: int
    coefficient: float
    coefficient_seconds: float
    duration_seconds: float
    exponent: float
    membership: tuple[int, ...]
    incoming: tuple[float, ...]
    processed_peak: float
    epsilon: float
    q: tuple[float, ...]
    s: tuple[float, ...]
    states: tuple[State, ...]
    steps: tuple[StepRecord, ...]
    is_linear: bool


@dataclass(frozen=True, slots=True)
class PrintResult:
    """One code-7 print in the immutable original control order."""

    control_index_one_based: int
    membership: tuple[int, ...]
    q: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class TranslationResult:
    """Pre- and post-translation snapshots at one code-18 control."""

    control_index_one_based: int
    before: tuple[float, ...]
    after: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class ChannelIOResult:
    """Code-19 taps in native order, with actual (potentially limited) transfer."""

    control_index_one_based: int
    downstream: tuple[float, ...]
    transfer: tuple[float, ...]
    reach_index_one_based: int | None = None


@dataclass(frozen=True, slots=True)
class FixedStorageResult:
    """Full output-grid state of a single fixed storage operation."""

    control_index_one_based: int
    inflow: tuple[float, ...]
    outflow: tuple[float, ...]
    volume: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class DiagnosticTap:
    """Requested state at an ordered control boundary."""

    control_index: int
    kind: DiagnosticFlowKind
    q: tuple[float, ...]
    branch_membership: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class NetworkResult:
    """All routed states, every code-7 print and the final outlet."""

    reaches: tuple[ReachResult, ...]
    outlet: tuple[float, ...]
    prints: tuple[PrintResult, ...]
    translations: tuple[TranslationResult, ...] = ()
    channel_io: tuple[ChannelIOResult, ...] = ()
    storages: tuple[FixedStorageResult, ...] = ()
    diagnostic_taps: tuple[DiagnosticTap, ...] = ()


@dataclass(frozen=True, slots=True)
class NetworkSites:
    """Physical output projection of a completed network, including code-11 taps if requested."""

    source_count: int
    reach_count: int
    outlet: tuple[float, ...]
    prints: tuple[PrintResult, ...]
    first_source: tuple[float, ...] | None
    first_reach: ReachResult | None
    storages: tuple[FixedStorageResult, ...] = ()
    translations: tuple[TranslationResult, ...] = ()
    channel_io: tuple[ChannelIOResult, ...] = ()


def _residual(q: float, s: float, target: float, dt: float) -> float:
    return safe64(safe64(safe64(s / dt) + safe64(q * 0.5)) - target)


def storage_interpolate(value: float, axis: tuple[float, ...], output: tuple[float, ...]) -> float:
    """Interpolate stored data within its characterised range."""
    if value <= axis[0]:
        return output[0]
    upper = bisect_left(axis, value)
    if upper == len(axis):
        message = "Fixed storage is outside its rated range"
        raise UnsupportedNumericPath(message)
    if value == axis[upper]:
        return output[upper]
    lower = upper - 1
    return internal_store(
        output[lower] + (output[upper] - output[lower]) * ((value - axis[lower]) / (axis[upper] - axis[lower]))
    )


def _from_q(q: float, target: float, a: float, dt: float, m: float, rating: StorageRating | None = None) -> State:
    storage = (
        internal_store(safe64(a * bounded_power(q, m)))
        if rating is None
        else storage_interpolate(q, rating.discharge, rating.volume)
    )
    return State(q, storage, _residual(q, storage, target, dt))


def _from_s(s: float, target: float, a: float, dt: float, m: float, rating: StorageRating | None = None) -> State:
    if rating is not None:
        discharge = storage_interpolate(s, rating.volume, rating.discharge)
        return State(discharge, s, _residual(discharge, s, target, dt))
    if m == 0:
        message = "zero-exponent inverse path is uncharacterized"
        raise UnsupportedNumericPath(message)
    discharge = bounded_power(internal_store(safe64(s / a)), internal_store(safe64(1 / m)))
    return State(discharge, s, _residual(discharge, s, target, dt))


def _choose_anchor(trial: State, anchor: State, candidate: State) -> State:
    opposite = trial.r < 0 < anchor.r or anchor.r < 0 < trial.r
    keep_anchor = safe64(candidate.r * anchor.r) <= 0 if opposite else abs(trial.r) >= abs(anchor.r)
    return anchor if keep_anchor else trial


def _one_step(
    previous: State,
    before: float,
    current: float,
    a: float,
    dt: float,
    budget: float,
    m: float,
    limit: int,
    sample: int,
    *,
    rating: StorageRating | None = None,
    discharge_first: bool = True,
    storage_interval_seconds: float | None = None,
) -> tuple[State, float, tuple[CandidateRecord, ...]]:
    # The fixed-storage table floor is established before the substep loop.
    minimum_target = 0.0 if rating is None else rating.volume[0] / (storage_interval_seconds or dt)
    target = max(
        minimum_target,
        safe64(safe64(previous.s / dt) + safe64(safe64(safe64(before + current) - previous.q) * 0.5)),
    )
    anchor = State(previous.q, previous.s, _residual(previous.q, previous.s, target, dt))
    seed = internal_store(safe64(safe64(previous.q + current) * 0.5))
    if rating is not None:
        seed = min(seed, rating.discharge[-1])
    trial = _from_q(seed, target, a, dt, m, rating)
    candidates: list[CandidateRecord] = []
    separation = internal_store(1e-30)
    adjustment = internal_store(0.9)
    attempt_limit = limit if storage_interval_seconds is None else limit + 1
    for iteration in range(1, attempt_limit + 1):
        # Repeated before *every* update, including the first; preserve iteration parity.
        if abs(trial.q - anchor.q) < separation:
            trial = _from_q(internal_store(safe64(trial.q + safe64(budget * adjustment))), target, a, dt, m, rating)
        denominator = safe64(trial.r - anchor.r)
        if abs(denominator) < separation:
            candidate = _from_q(0.0, target, a, dt, m, rating)
            chosen_coordinate = "q-fallback"
        else:
            odd = (iteration % 2 == 1) == discharge_first
            trial_coordinate, saved = (trial.q, anchor.q) if odd else (trial.s, anchor.s)
            projected = safe64(trial_coordinate - safe64(safe64(trial_coordinate - saved) / denominator * trial.r))
            proposal = internal_store(max(0.0, projected))
            chosen_coordinate = "q" if odd else "s"
            candidate = (
                _from_q(proposal, target, a, dt, m, rating) if odd else _from_s(proposal, target, a, dt, m, rating)
            )
        accepted = abs(candidate.r) < budget
        candidates.append(CandidateRecord(iteration, chosen_coordinate, trial, anchor, candidate, budget, accepted))
        if accepted:
            return candidate, target, tuple(candidates)
        anchor = _choose_anchor(trial, anchor, candidate)
        trial = candidate
    if storage_interval_seconds is not None:
        last = candidates[-1]
        discharge = internal_store(safe64((last.trial.q + last.candidate.q) * 0.5))
        fallback = _from_q(discharge, target, a, dt, m, rating)
        candidates.append(
            CandidateRecord(attempt_limit + 1, "limit-midpoint", last.trial, last.anchor, fallback, budget, False)
        )
        return fallback, target, tuple(candidates)
    message = f"sample {sample}: no candidate accepted within {limit} updates"
    raise UnsupportedNumericPath(message)


def _linear_states(incoming: tuple[float, ...], k: float, hours: float) -> tuple[State, ...]:
    # Retain live p53 Q between updates: do NOT carry the emitted binary32 value.
    twice = safe64(k + k)
    denominator = safe64(twice + hours)
    if denominator <= 0:
        message = "linear denominator not positive"
        raise UnsupportedNumericPath(message)
    inflow_factor = safe64(hours / denominator)
    retention = safe64(safe64(twice - hours) / denominator)
    carried = incoming[0]
    states = [State(carried, store(safe64(safe64(3600 * k) * carried)), 0.0)]
    for before, current in pairwise(incoming):
        carried = max(0.0, safe64(safe64(safe64(before + current) * inflow_factor) + safe64(carried * retention)))
        states.append(State(store(carried), store(safe64(safe64(3600 * k) * carried)), 0.0))
    return tuple(states)


def fill_storage_deficit(
    incoming: tuple[float, ...],
    deficit: float,
    seconds: float,
    cease_to_flow: float = 0.0,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Return the effective inlet and storage before surcharge routing."""
    filled = 0.0
    filling_volume: list[float] = []
    for index, discharge in enumerate(incoming):
        filled += discharge * seconds
        remaining = deficit - filled
        if remaining <= 0:
            excess = 0.0 if remaining == 0.0 else store(-remaining / seconds)
            return (0.0,) * index + (excess,) + incoming[index + 1 :], tuple(filling_volume)
        filling_volume.append(store(cease_to_flow - remaining))
    return (0.0,) * len(incoming), tuple(filling_volume)


def _route_linear_storage(
    active: tuple[float, ...] | None,
    k: float | None,
    hours: float,
    index: int,
    seconds: float,
    deficit: float,
) -> FixedStorageResult:
    if active is None or k is None or k <= 0.0:
        message = "Linear storage needs a running hydrograph and positive ks"
        raise UnsupportedNumericPath(message)
    inlet, signed_storage = (active, ()) if deficit == 0.0 else fill_storage_deficit(active, deficit, seconds)
    states = _linear_states(inlet, k, hours)
    volume = signed_storage + tuple(state.s for state in states[len(signed_storage) :])
    return FixedStorageResult(index, active, tuple(state.q for state in states), volume)


def _midpoint_requires_halving(
    discharge: float,
    previous: State,
    before: float,
    after: float,
    step: float,
    budget: float,
    coefficient: float,
    exponent: float,
    rating: StorageRating | None,
) -> bool:
    if rating is not None:
        first = bisect_left(rating.discharge, discharge)
        last = bisect_right(rating.discharge, discharge) - 1
        # A flat release segment has no unique inverse storage for the midpoint test.
        if last > first and rating.volume[last] - rating.volume[first] > budget * step:
            return False
    midpoint_storage = _from_q(discharge, 0.0, coefficient, step, exponent, rating).s
    mean_inflow = (3 * before + after) / 4
    residual = (midpoint_storage - previous.s) * 2 / step + (discharge + previous.q) / 2 - mean_inflow
    return abs(residual) >= budget


def _subdivide_storage(
    previous: State,
    before: float,
    after: float,
    dt: float,
    budget: float,
    coefficient: float,
    exponent: float,
    rating: StorageRating | None,
    sample: int,
) -> State:
    step, remaining = dt, 1
    discharge_first = True
    checked_discharge = previous.q
    while remaining:
        inflow = before + (after - before) / remaining
        candidate, _, updates = _one_step(
            previous,
            before,
            inflow,
            coefficient,
            step,
            budget,
            exponent,
            50,
            sample,
            rating=rating,
            discharge_first=discharge_first,
            storage_interval_seconds=dt,
        )
        used_limit_fallback = not updates[-1].accepted
        if (len(updates) - int(used_limit_fallback)) % 2 == 0:
            discharge_first = not discharge_first
        if not used_limit_fallback and abs(candidate.q - checked_discharge) >= 10 * budget:
            checked_discharge = internal_store((previous.q + candidate.q) / 2)
            if step / dt >= internal_store(0.003) and _midpoint_requires_halving(
                checked_discharge, previous, before, inflow, step, budget, coefficient, exponent, rating
            ):
                remaining *= 2
                step /= 2
                continue
        previous, before = candidate, inflow
        checked_discharge = candidate.q
        remaining -= 1
        while remaining and remaining % 2 == 0:
            step *= 2
            remaining //= 2
    return previous


def _route_fixed_storage(
    active: tuple[float, ...] | None, control: Control, hours: float, seconds: float, index: int
) -> FixedStorageResult:
    k = control.storage_ks.stored if control.storage_ks is not None else None
    exponent = control.storage_ms.stored if control.storage_ms is not None else 1.0
    rating = None if active is None else control.resolve_storage_rating(active)
    if rating is None and exponent == 1:
        return _route_linear_storage(active, k, hours, index, seconds, control.storage_deficit)
    if active is None or (rating is None and (k is None or k <= 0 or exponent <= 0)):
        message = "Fixed storage needs a running hydrograph and a supported positive relation"
        raise UnsupportedNumericPath(message)
    coefficient = store(3600 * k) if k is not None else 0.0
    cease_to_flow = 0.0 if rating is None else rating.volume[0]
    deficit = control.storage_deficit
    inlet, filling_volume = (
        (active, ()) if deficit == 0.0 else fill_storage_deficit(active, deficit, seconds, cease_to_flow)
    )
    budget = max(internal_store(1e-8), max(inlet[1:], default=0.0) * internal_store(0.001))
    previous = _from_q(inlet[0], 0.0, coefficient, seconds, exponent, rating)
    states = [previous]
    for sample, (first, last) in enumerate(pairwise(inlet), 1):
        if first or last or previous.q:
            previous = _subdivide_storage(previous, first, last, seconds, budget, coefficient, exponent, rating, sample)
        states.append(previous)
    volume = filling_volume + tuple(state.s for state in states[len(filling_volume) :])
    return FixedStorageResult(index, active, tuple(state.q for state in states), volume)


def route_reach(
    incoming: tuple[float, ...],
    geometry: ReachGeometry,
    seconds: float,
    membership: tuple[int, ...],
    *,
    exponent: float = 0.8,
    limit: int = 50,
    hours: float | None = None,
    allow_wet_start: bool = False,
) -> ReachResult:
    """Return a complete v6 reach and actual histories; no native fallback."""
    _validate_reach_input(incoming, limit, allow_wet_start=allow_wet_start)
    m = store(exponent)
    if m < 0:
        message = "negative exponents unsupported"
        raise UnsupportedNumericPath(message)
    k = store(geometry.coefficient)
    h = store(hours) if hours is not None else 0.0
    peak = max(incoming[1:], default=0.0)
    budget = max(store(1e-8), safe64(peak * store(0.001)))
    if geometry.copies_inflow:
        if k != 0.0 or geometry.coefficient_seconds != 0.0:
            message = "Copy reach has nonzero routing coefficient"
            raise UnsupportedNumericPath(message)
        # Drowned reaches copy at any ordinary position. Zero-length natural
        # copies remain subject to the typed model's terminal code-5 guard.
        states = tuple(State(q, 0.0, 0.0) for q in incoming)
        return ReachResult(
            geometry.reach_id,
            k,
            geometry.coefficient_seconds,
            seconds,
            m,
            membership,
            incoming,
            peak,
            budget,
            incoming,
            (0.0,) * len(incoming),
            states,
            (),
            False,
        )
    if m == 1.0 and hours is None:
        message = "linear routing requires the actual stored input timestep hours"
        raise UnsupportedNumericPath(message)
    if m == 1.0:
        states = _linear_states(incoming, k, h)
        return ReachResult(
            geometry.reach_id,
            k,
            geometry.coefficient_seconds,
            seconds,
            m,
            membership,
            incoming,
            peak,
            budget,
            tuple(s.q for s in states),
            tuple(s.s for s in states),
            states,
            (),
            True,
        )
    a = store(safe64(k * 3600))
    dt = store(seconds)
    if a <= 0 or dt <= 0:
        message = "stored coefficient or duration not positive"
        raise UnsupportedNumericPath(message)
    # A backward translation can put flow at elapsed time zero. CMD starts
    # the following reach in equilibrium with that first inflow ordinate.
    initial = incoming[0]
    initial_storage = a if m == 0.0 else internal_store(safe64(a * bounded_power(initial, m)))
    states = [State(initial, initial_storage, 0.0)]
    steps: list[StepRecord] = []
    for index, current in enumerate(incoming[1:], 1):
        before, prev = incoming[index - 1], states[-1]
        if before == 0 and current == 0 and prev.q == 0 and (prev.s == 0 or m == 0):
            nxt, target, candidates = prev, 0.0, ()
        else:
            try:
                nxt, target, candidates = _one_step(prev, before, current, a, dt, budget, m, limit, index)
            except UnsupportedNumericPath as e:
                message = f"reach {geometry.reach_id}, sample {index}: {e}"
                raise UnsupportedNumericPath(message) from e
        states.append(nxt)
        steps.append(StepRecord(index, target, prev.q, prev.s, before, current, candidates, nxt.q, nxt.s, current))
    return ReachResult(
        geometry.reach_id,
        k,
        a,
        dt,
        m,
        membership,
        incoming,
        peak,
        budget,
        tuple(state.q for state in states),
        tuple(state.s for state in states),
        tuple(states),
        tuple(steps),
        False,
    )


def _add_stored(left: tuple[float, ...], right: tuple[float, ...]) -> tuple[float, ...]:
    if len(left) != len(right):
        message = "branch horizons differ"
        raise UnsupportedNumericPath(message)
    return tuple(internal_store(safe64(a + b)) for a, b in zip(left, right, strict=True))


def _require_code_two_running_branch(code: int, active: tuple[float, ...] | None) -> None:
    """Code 2 adds to an existing running branch; it cannot initialise one."""
    if code in (2, 12) and active is None:
        message = "code-2 source needs an existing running hydrograph"
        raise UnsupportedNumericPath(message)


def _translate(incoming: tuple[float, ...], increments: int) -> tuple[float, ...]:
    distance = abs(increments)
    overlap = len(incoming) - distance
    if not distance or overlap <= 0:
        return incoming
    # CMD clears at most one sample per copied ordinate. For a large shift
    # the gap between the copied and cleared ranges retains its old values.
    padding = (0.0,) * min(distance, overlap)
    if increments > 0:
        return padding + incoming[len(padding) : distance] + incoming[:overlap]
    return incoming[distance:] + incoming[overlap : len(incoming) - len(padding)] + padding


def prescribed_transfer(prescribed: PrescribedIO, count: int) -> tuple[float, ...]:
    finish = prescribed.start_increment + len(prescribed.discharge)
    if not 0 <= prescribed.start_increment < finish <= count:
        message = "Prescribed input does not fit the calculation grid"
        raise UnsupportedNumericPath(message)
    return (0.0,) * prescribed.start_increment + prescribed.discharge + (0.0,) * (count - finish)


def interpolate_channel_io(q: float, table: DischargeTable) -> float:
    """Evaluate a stored table within its characterised native discharge domain."""
    if q <= table.discharge[0]:
        return 0.0
    upper = bisect_left(table.discharge, q)
    if upper == len(table.discharge):
        message = f"Discharge {q} m3/s is outside the channel I/O table range"
        raise UnsupportedNumericPath(message)
    lower = upper - 1
    fraction = (q - table.discharge[lower]) / (table.discharge[upper] - table.discharge[lower])
    return store(table.transfer[lower] + fraction * (table.transfer[upper] - table.transfer[lower]))


def _apply_channel_io(
    control: Control,
    active: tuple[float, ...] | None,
    saved: dict[int, tuple[float, ...]],
    count: int,
    control_index: int,
) -> tuple[tuple[float, ...], ChannelIOResult]:
    if active is None:
        if control.io_type != 1 or (not control.reuse_io and not isinstance(control.io_definition, PrescribedIO)):
            message = "Channel I/O needs a running hydrograph at this control"
            raise UnsupportedNumericPath(message)
        transfer = downstream = _requested_transfer(control, (0.0,) * count, saved)
    else:
        requested = _requested_transfer(control, active, saved)
        downstream, transfer = _apply_transfer(active, requested, inflow=control.io_type == 1)
    if control.io_id and not control.reuse_io:
        saved[control.io_id] = downstream if control.io_type == -1 else transfer
    return (transfer if control.io_type == -1 else downstream), ChannelIOResult(control_index, downstream, transfer)


def _requested_transfer(
    control: Control, active: tuple[float, ...], saved: dict[int, tuple[float, ...]]
) -> tuple[float, ...]:
    if control.reuse_io:
        try:
            return saved[control.io_id]
        except KeyError as exc:
            message = f"Unresolved channel I/O hydrograph ID {control.io_id}"
            raise UnsupportedNumericPath(message) from exc
    definition = control.io_definition
    if isinstance(definition, DischargeFormula):
        a, b, c, d = definition.a, definition.b, definition.c, definition.d
        return tuple(store(a + c * bounded_power(store(max(0.0, q - b)), d)) for q in active)
    if isinstance(definition, DischargeTable):
        return tuple(interpolate_channel_io(q, definition) for q in active)
    if isinstance(definition, PrescribedIO):
        return prescribed_transfer(definition, len(active))
    message = "Channel I/O needs a transfer definition"
    raise UnsupportedNumericPath(message)


def _apply_transfer(
    active: tuple[float, ...], requested: tuple[float, ...], *, inflow: bool
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    if inflow:
        return _add_stored(active, requested), requested
    actual = tuple(min(q, demand) for q, demand in zip(active, requested, strict=True))
    downstream = tuple(store(q - removed) for q, removed in zip(active, actual, strict=True))
    return downstream, actual


@dataclass(frozen=True, slots=True)
class LateralIO:
    """A single reach's half-length share of the active channel transfer."""

    control: Control
    control_index: int
    half_share: float


def _lateral_reaches(event: Event, geometry: Geometry) -> dict[int, LateralIO]:
    lateral: dict[int, LateralIO] = {}
    reach_index = 0
    for control_index, control in enumerate(event.controls, 1):
        if control.code in (1, 2, 5, 11):
            reach_index += 1
        if not control.io_reaches:
            continue
        end = (
            event.reach_count if control.io_reaches == -1 else min(reach_index + control.io_reaches, event.reach_count)
        )
        population = geometry.reaches[reach_index:end]
        total = 0.0
        for reach in population:
            total = store(total + reach.length_km)
        if total <= 0 or reach_index >= end:
            message = "Invalid distributed channel I/O reach population"
            raise UnsupportedNumericPath(message)
        for reach in population:
            if reach.reach_id in lateral:
                message = "Distributed channel I/O reach populations overlap"
                raise UnsupportedNumericPath(message)
            lateral[reach.reach_id] = LateralIO(control, control_index, store(reach.length_km / total / 2))
    return lateral


def _apply_lateral_half(
    lateral: LateralIO, active: tuple[float, ...], saved: dict[int, tuple[float, ...]]
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    requested = _requested_transfer(lateral.control, active, saved)
    half = tuple(store(q * lateral.half_share) for q in requested)
    return _apply_transfer(active, half, inflow=lateral.control.io_type == 1)


def route_network(  # noqa: C901 -- preserve explicit ordered CMD source/branch/print control cases
    event: Event,
    geometry: Geometry,
    preparation: Preparation,
    *,
    compiled: bool = False,
    collect_diagnostics: bool = True,
) -> NetworkResult:
    """Execute ordered controls, retaining the characterised first-source code 11."""
    if compiled:
        from .compiled import (  # noqa: PLC0415 -- optional dependency
            route_fixed_storage_compiled,
            route_network_compiled,
            route_reach_compiled,
        )

        if not event.needs_ordered_compiled_routing:
            return route_network_compiled(event, geometry, preparation)
        storage_solver = route_fixed_storage_compiled
        reach_solver = partial(route_reach_compiled, allow_wet_start=True)
    else:
        storage_solver, reach_solver = _route_fixed_storage, partial(route_reach, allow_wet_start=True)
    event.validate_code11_layout()
    active: tuple[float, ...] | None = None
    members: tuple[int, ...] = ()
    stack: list[tuple[tuple[float, ...], tuple[int, ...]]] = []
    reaches: list[ReachResult] = []
    prints: list[PrintResult] = []
    translations: list[TranslationResult] = []
    channel_io: list[ChannelIOResult] = []
    saved_io: dict[int, tuple[float, ...]] = {}
    lateral_reaches = _lateral_reaches(event, geometry) if any(c.io_reaches for c in event.controls) else {}
    storages: list[FixedStorageResult] = []
    taps: list[DiagnosticTap] = []
    next_source = 0
    next_reach = 0
    for control_index, control in enumerate(event.controls, start=1):
        _require_code_two_running_branch(control.code, active)
        if control.code in (1, 2, 11, 12):
            source = preparation.hydrographs[next_source]
            next_source += 1
            if collect_diagnostics and control.code == 12 and active is not None:
                taps.extend(
                    (
                        DiagnosticTap(control_index, "subarea_upstream_flow", active),
                        DiagnosticTap(control_index, "rainfall_excess_flow", source),
                    )
                )
            if active is None:
                active = source
                members = (next_source,)
            else:
                active = _add_stored(active, source)
                members = (*members, next_source)
        elif control.code == 3:
            if active is None:
                message = "invalid active branch"
                raise UnsupportedNumericPath(message)
            stack.append((active, members))
            active = None
            members = ()
        elif control.code in (4, 14):
            active, members = _join_branch(
                active,
                members,
                stack,
                diagnostic_taps=taps if collect_diagnostics and control.code == 14 else None,
                control_index=control_index,
            )
        elif control.code in (9, 19) and not control.io_reaches:
            active, result = _apply_channel_io(control, active, saved_io, event.n + 1, control_index)
            if control.code == 19:
                channel_io.append(result)
        elif control.code in (6, 16):
            storage = storage_solver(active, control, event.h.stored, preparation.seconds, control_index)
            storages.append(storage)
            active = storage.outflow
        elif control.code == 7:
            if active is None:
                message = "code-7 print has no active hydrograph"
                raise UnsupportedNumericPath(message)
            prints.append(PrintResult(control_index, members, active))
        elif control.code in (8, 18):
            if active is None or control.translation_increments is None:
                message = "Translation requires an active hydrograph and signed increment count"
                raise UnsupportedNumericPath(message)
            after = _translate(active, control.translation_increments)
            if control.code == 18:
                translations.append(TranslationResult(control_index, active, after))
            active = after
        if control.code in (1, 2, 5, 11, 12, 15):
            if active is None:
                message = "reach has no active source"
                raise UnsupportedNumericPath(message)
            geom = geometry.reaches[next_reach]
            next_reach += 1
            lateral = lateral_reaches.get(next_reach)
            before = ()
            if lateral is not None:
                active, before = _apply_lateral_half(lateral, active, saved_io)
            downstream = event.downstream
            exponent = (
                downstream.m.stored
                if downstream is not None and next_reach > downstream.upstream_reach_count
                else event.m.stored
            )
            reached = reach_solver(
                active,
                geom,
                preparation.seconds,
                members,
                exponent=exponent,
                hours=event.h.stored,
            )
            reaches.append(reached)
            if collect_diagnostics and control.code in (12, 15):
                taps.extend(
                    (
                        DiagnosticTap(control_index, "reach_downstream_flow", reached.q),
                        DiagnosticTap(control_index, "reach_upstream_flow", active),
                    )
                )
            active = reached.q
            if lateral is not None:
                active, after = _apply_lateral_half(lateral, active, saved_io)
                if lateral.control.code == 19:
                    channel_io.append(
                        ChannelIOResult(lateral.control_index, active, _add_stored(before, after), next_reach)
                    )
    if active is None or stack or next_source != event.source_count:
        message = "event not complete"
        raise UnsupportedNumericPath(message)
    return NetworkResult(
        tuple(reaches), active, tuple(prints), tuple(translations), tuple(channel_io), tuple(storages), tuple(taps)
    )


def _validate_reach_input(incoming: tuple[float, ...], limit: int, *, allow_wet_start: bool) -> None:
    if type(limit) is not int or not 1 <= limit <= 50:
        message = "iteration limit must be integer 1..50"
        raise UnsupportedNumericPath(message)
    if len(incoming) < 2 or (not allow_wet_start and incoming[0] != 0):
        message = "reach requires initial zero and nonempty horizon"
        raise UnsupportedNumericPath(message)
    if any(not math.isfinite(x) or x < 0 or internal_store(x) != x for x in incoming):
        message = "inflow must be finite nonnegative stored binary32"
        raise UnsupportedNumericPath(message)


def _join_branch(
    active: tuple[float, ...] | None,
    members: tuple[int, ...],
    stack: list[tuple[tuple[float, ...], tuple[int, ...]]],
    add: Callable[[tuple[float, ...], tuple[float, ...]], tuple[float, ...]] = _add_stored,
    *,
    diagnostic_taps: list[DiagnosticTap] | None = None,
    control_index: int = 0,
) -> tuple[tuple[float, ...], tuple[int, ...]]:
    if active is None or not stack:
        message = "invalid confluence"
        raise UnsupportedNumericPath(message)
    saved, saved_members = stack.pop()
    if diagnostic_taps is not None:
        diagnostic_taps.extend(
            (
                DiagnosticTap(control_index, "confluence_running_flow", active, members),
                DiagnosticTap(control_index, "confluence_stored_flow", saved, saved_members),
            )
        )
    active = add(active, saved)
    members = (*members, *saved_members)
    return active, members
