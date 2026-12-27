"""Typed S1 RunModel -> bounded CMD 6.44 whole-event computation.

This adapter does not reinterpret legacy files, import research data or reuse
the improved Python engine's rainfall, coefficient or routing calculations.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from functools import lru_cache, partial
from importlib.metadata import PackageNotFoundError, version
from itertools import pairwise
from typing import Literal, Never

from ._cmd644.geometry import Geometry, compute_geometry
from ._cmd644.models import (
    Control,
    DischargeFormula,
    DischargeTable,
    Event,
    InterstationArea,
    NumberInput,
    PrescribedIO,
    StorageRating,
)
from ._cmd644.native_diagnostics import DIAGNOSTIC_PROFILE, TargetOperands, target_diagnostic
from ._cmd644.power import bounded_power
from ._cmd644.precision import UnsupportedNumericPath, store
from ._cmd644.preparation import fit_observed_losses, rainfall_denominator, weighted_depth
from ._cmd644.reporting import CONTRACT_ID, CandidateResult, execute
from ._cmd644.routing import (
    ChannelIOResult,
    FixedStorageResult,
    NetworkSites,
    TranslationResult,
    fill_storage_deficit,
    route_fixed_storage,
    storage_interpolate,
)
from ._engine_warnings import formula_transfer_warnings
from .engine_types import (
    DiagnosticFlowKind,
    EngineDiagnosticFlow,
    EngineHydrograph,
    EngineRawRainfallExcess,
    EngineStatus,
    EngineWarning,
    bind_observed_output,
)
from .preparation_profile import model_clock_hours
from .project_json import LoadedProject
from .rorb_model import (
    MAX_FIXED_OUTLETS,
    CatchmentModel,
    ControlStep,
    FreeWeir,
    InitialStorageElevation,
    ObservedHydrograph,
    PipeOutlet,
    ReachMode,
    ReachType,
    RoutingValue,
    RunModel,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    StormModel,
    VolumeDrawdown,
    interstation_membership,
    storage_data,
    to_json,
)

CMD_PROFILE = "cmd-6.44"
CmdImplementation = Literal["reference", "numba"]
CANDIDATE_SOURCE = "fea9c80c521127325b779ea0ea87ddf77795b290"

_INVALID_INPUT: EngineStatus = "invalid_input"
_UNSUPPORTED_FEATURE: EngineStatus = "unsupported_feature"
_NUMERICAL_ERROR: EngineStatus = "numerical_error"
_INCOMPLETE_OUTPUT: EngineStatus = "incomplete_output"
_UNAVAILABLE_ENGINE: EngineStatus = "unavailable_engine"


@lru_cache(maxsize=1)
def _compiled_runtime_versions() -> tuple[tuple[str, str], ...]:
    versions: list[tuple[str, str]] = []
    for distribution in ("numba", "numpy", "llvmlite"):
        try:
            installed_version = version(distribution)
        except PackageNotFoundError:
            installed_version = "unavailable"
        versions.append((f"cmd_{distribution}_version", installed_version))
    return tuple(versions)


def cmd_implementation_identity(implementation: CmdImplementation) -> dict[str, str]:
    """Record explicit compiler identity without importing optional packages."""
    if implementation == "reference":
        return {}
    return {"cmd_implementation": implementation, **dict(_compiled_runtime_versions())}


class CmdBoundaryError(ValueError):
    """A typed rejection before calculation or failure in bounded arithmetic."""

    def __init__(self, status: EngineStatus, code: str, description: str) -> None:
        super().__init__(description)
        self.status: EngineStatus = status
        self.code = code


@dataclass(frozen=True, slots=True)
class CmdComputed:
    """Common result shape without claiming completed native equivalence."""

    hydrographs: tuple[EngineHydrograph, ...]
    physical_time_hours: tuple[str, ...]
    diagnostics: dict[str, object]
    diagnostic_flows: tuple[EngineDiagnosticFlow, ...] = ()
    raw_rainfall_excess: tuple[EngineRawRainfallExcess, ...] = ()
    warnings: tuple[EngineWarning, ...] = ()


@dataclass(frozen=True, slots=True)
class PreparedCmdModel:
    """One source/control/area/coefficient interpretation, not event hydraulic state."""

    catchment: CatchmentModel
    routing: tuple[RoutingValue, ...]
    geometry: Geometry


def prepare_cmd_model(loaded: LoadedProject) -> PreparedCmdModel:
    """Precompute existing CMD geometry once for invariant CATG and kc/m."""
    event = adapt_event(loaded)
    try:
        geometry = compute_geometry(event)
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_arithmetic", str(exc)) from exc
    return PreparedCmdModel(loaded.run.catchment, loaded.run.parameters.routing, geometry)


def _unsupported(code: str, description: str) -> Never:
    raise CmdBoundaryError(_UNSUPPORTED_FEATURE, code, description)


def _number(value: Decimal) -> NumberInput:
    """Use public typed decimal representation and candidate f64->stored-f32 rule."""

    lexeme = str(value)
    try:
        widened = float(lexeme)
    except (OverflowError, ValueError) as exc:
        raise CmdBoundaryError(_INVALID_INPUT, "cmd_decimal_input", f"Cannot convert {lexeme!r}") from exc
    if not math.isfinite(widened):
        raise CmdBoundaryError(_INVALID_INPUT, "cmd_nonfinite_input", "Nonfinite binary64 CMD operand")
    if value != 0 and widened == 0:
        raise CmdBoundaryError(
            _UNSUPPORTED_FEATURE, "cmd_input_representation", "Nonzero CMD decimal operand underflows binary64"
        )
    # Keep the exact spelling in the key, including signed zero and trailing
    # zeros. The finite/underflow checks above still execute for every operand.
    # Very long decimal tokens are not retained in the bounded cache.
    if len(lexeme) <= 128:
        return _cached_stored_number(lexeme, widened)
    return _stored_number(lexeme, widened)


def _stored_number(lexeme: str, widened: float) -> NumberInput:
    try:
        stored = store(widened)
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_UNSUPPORTED_FEATURE, "cmd_input_representation", str(exc)) from exc
    return NumberInput(lexeme, widened, stored)


_cached_stored_number = lru_cache(maxsize=4096)(_stored_number)


def iter_cmd_rainfall(storm: StormModel) -> Iterator[tuple[int, int, float]]:
    """Yield nonzero gross mm by zero-based subarea and physical interval, without routing."""
    if storm.interval_depths_mm:
        direct = tuple(_number(value).stored for value in storm.interval_depths_mm)
        for source in range(len(storm.subarea_ids)):
            for index, amount in enumerate(direct, storm.start_increment):
                if amount:
                    yield source, index, amount
        return
    weights = tuple(_number(value) for value in storm.percentages)
    denominator = rainfall_denominator(weights)
    for source, value in enumerate(storm.depths_mm):
        depth = _number(value).stored
        for index, weight in enumerate(weights, storm.start_increment):
            amount = weighted_depth(weight.stored, denominator, depth)
            if amount:
                yield source, index, amount


def _check_code11_scope(loaded: LoadedProject) -> None:
    """Keep diagnostic execution within the observed pervious natural IL/CL profile."""
    run = loaded.run
    if run.catchment.controls[0].code != 11:
        return
    if (
        run.parameters.loss_model != 1
        or run.parameters.routing[0].m != Decimal("0.8")
        or run.storm.start_increment != 0
        or any(area.impervious_fraction != 0 for area in run.catchment.subareas)
        or any(reach.length_km <= 0 for reach in run.catchment.reaches)
    ):
        _unsupported(
            "cmd_code11_profile", "Code 11 requires the observed pervious, positive natural-reach IL/CL profile (m=0.8)"
        )


def _uses_reporting_elevation_table(storage: Storage) -> bool:
    """Identify the witnessed tables used only to report water elevation."""
    return isinstance(storage.elevation_storage, StorageElevationTable) and (
        (storage.kind == "tabulated" and storage.drawdown is None)
        or (storage.ms == 1 and isinstance(storage.drawdown, VolumeDrawdown))
    )


def _check_storage_scope(loaded: LoadedProject) -> None:
    catchment = loaded.run.catchment
    codes = (step.code for step in catchment.controls if step.storage_id is not None)
    for storage, code in zip(catchment.storages, codes, strict=True):
        _check_storage_relation(storage, code)


def _check_storage_relation(storage: Storage, code: int | str) -> None:
    relation = storage.elevation_storage
    if storage.weir is not None:
        if not isinstance(relation, (StorageElevationTable, StorageElevationFormula)):
            _unsupported("cmd_weir_elevation", "Free-weir routing requires an elevation-storage relation")
    elif relation is not None and not isinstance(storage.drawdown, InitialStorageElevation):
        formula = isinstance(relation, StorageElevationFormula)
        if code != 16 or not (formula or _uses_reporting_elevation_table(storage)):
            _unsupported("cmd_storage_initial_state", "Elevation reporting requires a supported code-16 relation")


def _check_area_free_channel_scope(run: RunModel) -> None:
    """Validate the prescribed-flow event grid without creating rainfall sources."""
    if run.catchment.subareas or not run.catchment.reaches:
        return
    routing = run.parameters.routing[0]
    loss = run.parameters.losses[0]
    if any(inlet.start_increment == 0 and inlet.discharge_m3_s[0] for inlet in run.storm.prescribed_hydrographs):
        _unsupported("cmd_area_free_inlet", "Area-free channel routing requires zero inflow at the first sample")
    if routing.m <= 0 or run.parameters.loss_model != 1 or loss.initial_loss_mm != 0 or loss.continuing != 0:
        _unsupported(
            "cmd_area_free_profile",
            "Area-free routing needs positive m and zero losses",
        )


def check_direct_cmd_scope(run: RunModel) -> None:
    """Bound the direct-depth profile to the observed lumped natural-reach IL/CL events."""
    if not run.storm.interval_depths_mm:
        return
    catchment, params = run.catchment, run.parameters
    observed = bool(run.storm.observations)
    fixed_fit = run.storm.mode == "FIT"
    allowed = (1, 2, 3, 4, 5, 8, "7.1") if observed else (1, 2, 3, 4, 5, 7)
    shifts = tuple(step.translation_increments for step in catchment.controls if step.code == 8)
    if (
        (not params.lumped_kc and not run.uses_distributed_direct_design)
        or params.loss_model != 1
        or params.num_isa != (3 if run.uses_distributed_direct_design else 1)
        or (catchment.unprinted_outlet_node is not None and (observed or len(catchment.print_locations) != 1))
        or catchment.raw_excess_subarea_ids
        or any(step.code not in allowed for step in catchment.controls)
        or any(reach.reach_type != ReachType.NATURAL for reach in catchment.reaches)
        or (
            observed
            and (shifts != (() if fixed_fit else (2,)) or any(area.impervious_fraction for area in catchment.subareas))
        )
    ):
        _unsupported(
            "cmd_direct_depth_stm", "Direct CMD DESIGN requires the characterised lumped natural IL/CL profile"
        )


def _check_scope(loaded: LoadedProject) -> None:
    """Reject every input dimension not present in the qualified event path."""

    run = loaded.run
    parameters = run.parameters
    storm = run.storm
    catchment = run.catchment
    check_direct_cmd_scope(run)
    if loaded.project.rainfall_profile not in ("explicit", "legacy-rorb"):
        _unsupported("cmd_rainfall_profile", "CMD requires a supplied explicit DESIGN storm")
    if any(asset.role != "reference" for asset in loaded.project.assets):
        _unsupported("cmd_external_assets", "External storm and rainfall assets are not yet converted to CMD events")
    if run.interstation_boundary is None and (
        parameters.num_isa != 1
        or parameters.num_bursts != 1
        or not parameters.lumped_kc
        or parameters.loss_model not in (1, 2)
        or len(parameters.routing) != 1
        or len(parameters.losses) != 1
    ):
        _unsupported("cmd_parameters", "Only lumped kc, one ISA/burst and pervious IL/CL or IL/RoC are implemented")
    if parameters.loss_model == 2 and parameters.losses[0].continuing > Decimal(1):
        raise CmdBoundaryError(_INVALID_INPUT, "cmd_runoff_coefficient", "Runoff coefficient must not exceed 1")
    if (storm.pluviograph_count, storm.isa_count, storm.burst_count) != (int(bool(catchment.subareas)), 1, 1):
        _unsupported("cmd_storm", "Only the characterised supplied DESIGN grid is supported")
    _check_area_free_channel_scope(run)
    _check_storage_scope(loaded)
    if sum(step.code in (7, "7.1", "7.2") for step in catchment.controls) != len(catchment.print_locations):
        _unsupported("cmd_print_sites", "Every code-7 print needs a distinct explicit physical site")
    if (catchment.unprinted_outlet_node is None and catchment.controls[-1].code not in (7, "7.1", "7.2")) or any(
        step.code not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 18, 19, "7.1", "7.2")
        for step in catchment.controls
    ):
        _unsupported("cmd_controls", "Unknown control order or non-terminal outlet")
    if storm.start_increment + len(storm.percentages) > storm.calculation_increments:
        _unsupported("cmd_horizon", "Event calculation horizon does not include all rainfall bins")
    _check_routing_diagnostic_scope(loaded)


def _check_routing_diagnostic_scope(loaded: LoadedProject) -> None:
    _check_code11_scope(loaded)
    catchment, parameters = loaded.run.catchment, loaded.run.parameters
    if (catchment.raw_excess_subarea_ids or any(step.code in (12, 14, 15) for step in catchment.controls)) and (
        catchment.storages
        or any(step.code in (8, 9, 18, 19) for step in catchment.controls)
        or any(reach.reach_type != ReachType.NATURAL for reach in catchment.reaches)
    ):
        _unsupported("cmd_diagnostic_combination", "Extended diagnostic combinations are unqualified")
    if any(step.code in (12, 14, 15) for step in catchment.controls) and (
        catchment.reach_mode != "implicit_natural"
        or parameters.loss_model != 1
        or any(area.impervious_fraction for area in catchment.subareas)
        or any(reach.length_km <= 0 for reach in catchment.reaches)
    ):
        _unsupported(
            "cmd_routing_diagnostic_profile",
            "Codes 12/14/15 require positive implicit natural reaches and pervious IL/CL",
        )


def _stored_io_table(
    pairs: tuple[tuple[Decimal, Decimal], ...],
) -> DischargeTable:
    discharge = tuple(_number(q).stored for q, _ in pairs)
    if any(left >= right for left, right in pairwise(discharge)):
        _unsupported("cmd_io_table_precision", "Channel I/O discharge knots coincide after CMD storage")
    return DischargeTable(discharge, tuple(_number(transfer).stored for _, transfer in pairs))


def _stored_elevation_relation(relation: StorageElevationTable) -> tuple[tuple[float, ...], tuple[float, ...]]:
    elevation, volume = zip(*((_number(h).stored, _number(s).stored) for h, s in relation.pairs), strict=True)
    if any(h0 >= h1 or s0 >= s1 for (h0, s0), (h1, s1) in pairwise(zip(elevation, volume, strict=True))):
        _unsupported("cmd_storage_elevation", "Storage elevation needs strictly increasing stored knots")
    return elevation, volume


def _formula_storage_power(level: float, relation: StorageElevationFormula) -> float:
    datum = _number(relation.zero_storage_elevation_m).stored
    exponent = _number(relation.b).stored
    return bounded_power(store(max(0.0, level - datum)), exponent)


def _formula_storage_volume(level: float, relation: StorageElevationFormula) -> float:
    return store(_number(relation.a).stored * _formula_storage_power(level, relation))


def _storage_deficit(storage: Storage, rating: StorageRating | None) -> float:
    drawdown, relation = storage.drawdown, storage.elevation_storage
    if isinstance(drawdown, VolumeDrawdown):
        return _number(drawdown.volume_m3).stored
    if not isinstance(drawdown, InitialStorageElevation):
        return 0.0
    initial = _number(drawdown.elevation_m).stored
    cease_to_flow = 0.0 if rating is None else rating.volume[0]
    if isinstance(relation, StorageElevationTable):
        elevation, volume = _stored_elevation_relation(relation)
        deficit = store(cease_to_flow - storage_interpolate(initial, elevation, volume))
    elif isinstance(relation, StorageElevationFormula):
        datum = _number(relation.zero_storage_elevation_m).stored
        if initial < datum:
            _unsupported("cmd_storage_initial_state", "Initial elevation is below the elevation-storage formula datum")
        if storage.weir is None:
            deficit = store(cease_to_flow - _formula_storage_volume(initial, relation))
        else:
            outlet = storage.weir.crest_m if storage.pipe is None else storage.pipe.invert_m
            difference = _formula_storage_power(_number(outlet).stored, relation) - _formula_storage_power(
                initial, relation
            )
            deficit = store(_number(relation.a).stored * difference)
    else:
        _unsupported("cmd_storage_initial_state", "Initial elevation requires an elevation-storage relation")
    if deficit <= 0:
        _unsupported("cmd_storage_initial_state", "The stored initial elevation must lie below cease-to-flow")
    return deficit


def _rating_levels(start: float, top: float, *, deep_zone: bool = False) -> tuple[float, ...]:
    points = [start]
    stages = ((10, 0.10), (6, 0.25), (15, 0.50))
    if deep_zone:
        stages = (*stages, (10, 1.0))
    for count, spacing in stages:
        step = max(1.0, store(0.1) * (top - points[-1]) + store(0.1)) if spacing == 1.0 else store(spacing)
        for _ in range(count):
            node = store(points[-1] + step)
            if node <= points[-1]:
                _unsupported("cmd_weir_rating", "Outlet elevation steps coincide after CMD storage")
            if node >= top - store(0.01):
                return (*points, top)
            points.append(node)
    return (*points, top)


def _pipe_release(
    pipe: PipeOutlet, levels: tuple[float, ...], *, outlet_capacity_only: bool = False
) -> tuple[float, ...]:
    length, grade, invert, diameter, entrance, bend = (
        _number(value).stored
        for value in (
            pipe.length_m,
            pipe.slope_percent,
            pipe.invert_m,
            pipe.diameter_m,
            pipe.entrance_loss,
            pipe.bend_loss,
        )
    )
    roughness = store(0.00015)
    if min(length, grade) <= 0 or diameter <= 2 * roughness:
        _unsupported("cmd_pipe_rating", "Pipe length, grade and diameter lie outside the stored roughness domain")
    # RORB manual eqs. 2-11 to 2-14 for a circular pipe with a free downstream exit.
    slope_factor = bounded_power(store(grade * store(0.025)), store(0.05))
    shallow = store(1.5) * pipe.count * slope_factor * bounded_power(diameter, store(0.6))
    deep = store(1.38) * pipe.count * slope_factor * diameter
    friction = store(0.868) * store(math.log(diameter / (2 * roughness))) + store(1.74)
    outlet = store(
        diameter
        * diameter
        * pipe.count
        * store(0.785)
        * store(math.sqrt(store(19.6) / (1 + entrance + bend + length / (diameter * friction * friction))))
    )
    fall = length * grade * store(0.01)
    tailwater = store(invert + diameter - fall)
    outlet_at_full = outlet * store(math.sqrt(fall))
    outlet_controls = False
    release: list[float] = []
    for level in levels:
        if outlet_capacity_only:
            release.append(outlet * store(math.sqrt(max(0.0, level - tailwater))))
            continue
        head = level - invert
        if head <= 0.0:
            release.append(0.0)
            continue
        if head <= diameter * store(0.8):
            inlet_capacity = shallow * bounded_power(store(head), store(1.9))
        else:
            inlet_capacity = deep * head * store(math.sqrt(head))
        if level <= store(invert + diameter):
            capacity = min(inlet_capacity, outlet_at_full)
            outlet_controls |= inlet_capacity > outlet_at_full
        else:
            outlet_capacity = outlet * store(math.sqrt(level - tailwater))
            outlet_controls |= outlet_capacity < inlet_capacity
            capacity = outlet_capacity if outlet_controls else inlet_capacity
        release.append(capacity)
    return tuple(release)


def _weir_release(weir: FreeWeir, levels: tuple[float, ...]) -> tuple[float, ...]:
    crest = _number(weir.crest_m).stored
    factor = _number(weir.coefficient).stored * _number(weir.length_m).stored
    heads = (max(0.0, height - crest) for height in levels)
    return tuple(factor * head * store(math.sqrt(head)) for head in heads)


def _outlet_release(
    levels: tuple[float, ...],
    weirs: tuple[FreeWeir, ...],
    pipes: tuple[PipeOutlet, ...],
) -> tuple[float, ...]:
    discharge = (0.0,) * len(levels)
    contributions = (
        *(_pipe_release(pipe, levels) for pipe in pipes),
        *(_weir_release(weir, levels) for weir in weirs),
    )
    for contribution in contributions:
        discharge = tuple(store(a + b) for a, b in zip(discharge, contribution, strict=True))
    return discharge


def _formula_rating_top(storage: Storage, weir: FreeWeir, crest: float, incoming: tuple[float, ...]) -> float:
    peak = max(incoming)
    levels = tuple(store(crest + head) for head in range(1, 21))
    spillway = _weir_release(weir, levels)
    pipe = storage.pipe
    pipe_release = (0.0,) * len(levels) if pipe is None else _pipe_release(pipe, levels, outlet_capacity_only=True)
    for level, weir_flow, pipe_flow in zip(levels, spillway, pipe_release, strict=True):
        if weir_flow + pipe_flow > peak:
            return level
    return store(crest + 21)


def _weir_rating(
    storage: Storage, incoming: tuple[float, ...] = (), *, deficit: float = 0.0, seconds: float = 0.0
) -> StorageRating:
    weir = storage.weir
    relation = storage.elevation_storage
    if weir is None or not isinstance(relation, (StorageElevationTable, StorageElevationFormula)):
        _unsupported("cmd_weir_elevation", "Free-weir routing requires an elevation-storage relation")
    weirs = (weir, *storage.additional_weirs)
    pipes = () if storage.pipe is None else (storage.pipe, *storage.additional_pipes)
    if len(weirs) > MAX_FIXED_OUTLETS or len(pipes) > MAX_FIXED_OUTLETS:
        _unsupported("cmd_weir_rating", f"At most {MAX_FIXED_OUTLETS} spillways or pipe groups are supported")
    crests = tuple(_number(item.crest_m).stored for item in weirs)
    inverts = tuple(_number(item.invert_m).stored for item in pipes)
    if any(item.coefficient != weir.coefficient for item in weirs) or (
        storage.pipe is not None
        and any(
            (item.entrance_loss, item.bend_loss) != (storage.pipe.entrance_loss, storage.pipe.bend_loss)
            for item in pipes
        )
    ):
        _unsupported("cmd_weir_rating", "Weirs share their coefficient and pipe groups share their loss coefficients")
    crest = crests[0]
    start = crest if not inverts else inverts[0]
    if isinstance(relation, StorageElevationFormula):
        minimum = _number(relation.zero_storage_elevation_m).stored
        effective_inlet = fill_storage_deficit(incoming, deficit, seconds)[0] if deficit else incoming
        maximum = _formula_rating_top(storage, weir, crest, effective_inlet)
    else:
        minimum, maximum = relation.pairs[0][0], relation.pairs[-1][0]
        minimum, maximum = _number(minimum).stored, _number(maximum).stored
    if (
        not minimum <= start <= crest < maximum
        or (isinstance(relation, StorageElevationTable) and max(crest - start, maximum - crest) > 10)
        or any(not crest <= value < maximum for value in crests)
        or any(not start <= value < maximum for value in inverts)
    ):
        _unsupported(
            "cmd_weir_rating", "Lowest outlets must be first and lie within the supported elevation-storage grid"
        )
    points = _rating_levels(crest, maximum, deep_zone=isinstance(relation, StorageElevationFormula))
    if start < crest:
        points = _rating_levels(start, crest, deep_zone=isinstance(relation, StorageElevationFormula))[:-1] + points
    if isinstance(relation, StorageElevationFormula):
        stored = tuple(_formula_storage_volume(h, relation) for h in points)
    else:
        elevation, volume = _stored_elevation_relation(relation)
        stored = tuple(storage_interpolate(h, elevation, volume) for h in points)
    if stored[0] < 0:
        _unsupported("cmd_weir_rating", "Storage volume at the lowest outlet cannot be negative")
    release = _outlet_release(points, weirs, pipes)
    if any(v0 >= v1 or q0 > q1 for (v0, q0), (v1, q1) in pairwise(zip(stored, release, strict=True))):
        _unsupported("cmd_weir_rating", "Outlet rating needs increasing stored volumes and nondecreasing discharge")
    return StorageRating(stored, release)


def _tabulated_storage_rating(storage: Storage) -> StorageRating:
    volume, discharge = zip(
        *((_number(s).stored, _number(q).stored) for s, q in storage.storage_discharge), strict=True
    )
    if volume[-2] == volume[-1] or any(
        s0 > s1 or q0 >= q1 for (s0, q0), (s1, q1) in pairwise(zip(volume, discharge, strict=True))
    ):
        _unsupported(
            "cmd_storage_rating",
            "Stored discharge must increase; repeated volumes require a positive-width terminal interval",
        )
    return StorageRating(volume, discharge)


def _storage_rating_and_deficit(
    storage: Storage | None,
    step_hours: NumberInput,
) -> tuple[StorageRating | None, float, Callable[[tuple[float, ...]], StorageRating] | None]:
    if storage is None:
        return None, 0.0, None
    try:
        rating = None
        if storage.kind == "tabulated":
            rating = _tabulated_storage_rating(storage)
        elif storage.weir is not None:
            if isinstance(storage.elevation_storage, StorageElevationFormula):
                deficit = _storage_deficit(storage, None)
                seconds = store(step_hours.stored * 3600)
                return None, deficit, partial(_weir_rating, storage, deficit=deficit, seconds=seconds)
            rating = _weir_rating(storage)
        return rating, _storage_deficit(storage, rating), None
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_storage_relation", str(exc)) from exc


def _supports_mixed_storage_shifts(run: RunModel, translations: tuple[ControlStep, ...]) -> bool:
    """The serial, pervious storage and formula-withdrawal profile witnessed in #396."""
    catchment, storm = run.catchment, run.storm
    shifts = tuple(step.translation_increments or 0 for step in translations)
    if len(shifts) not in (1, 2) or not 0 < shifts[0] <= storm.calculation_increments:
        return False
    # The repeated witness reverses past the first shift with full edge clearing at each step.
    if len(shifts) == 2 and not -((storm.calculation_increments + 1) // 2) <= shifts[1] < -shifts[0]:
        return False
    codes = tuple(step.code for step in catchment.controls)
    if codes != (1, 16, 19, 5, 5, 7, *(18,) * len(shifts), 5, 7) or len(catchment.storages) != 1:
        return False
    withdrawal = catchment.controls[2]
    (storage,) = catchment.storages
    return (
        catchment.reach_mode == ReachMode.EXPLICIT_REACH_TYPES
        and tuple(reach.reach_type for reach in catchment.reaches)
        == (ReachType.NATURAL, ReachType.UNLINED, ReachType.LINED, ReachType.UNLINED)
        and all(reach.length_km > 0 for reach in catchment.reaches)
        and withdrawal.channel_io_type == 0
        and withdrawal.channel_io_formula is not None
        and withdrawal.channel_io_reaches == 2
        and storage.kind == "parametric"
        and storage.ms == 1
        and storage.drawdown is None
        and storage.elevation_storage is None
        and storm.mode == "DESIGN"
        and storm.start_increment == 0
        and storm.pattern_basis == "relative_weights"
        and run.parameters.loss_model == 1
        and all(area.impervious_fraction == 0 for area in catchment.subareas)
    )


def route_tabulated_free_weir(
    source: Storage, incoming: tuple[float, ...], timestep_hours: Decimal, position: int
) -> FixedStorageResult:
    """Use the shared fixed-storage kernel on an independently routed inlet."""
    hours = _number(timestep_hours)
    rating, deficit, _ = _storage_rating_and_deficit(source, hours)
    control = Control(6, _number(Decimal(0)), storage_rating=rating, storage_deficit=deficit)
    return route_fixed_storage(incoming, control, hours.stored, store(hours.stored * 3600), position)


def _check_channel_io_combination(run: RunModel) -> None:
    catchment = run.catchment
    channel_controls = tuple(step for step in catchment.controls if step.code in (9, 19))
    if not catchment.subareas or not channel_controls:
        return
    explicit_reaches = any(reach.reach_type != ReachType.NATURAL for reach in catchment.reaches)
    translations = tuple(step for step in catchment.controls if step.code in (8, 18))
    if translations and (
        not catchment.storages
        or (
            explicit_reaches
            and (
                len(translations) != 1
                or translations[0].code != 18
                or (translations[0].translation_increments or 0) >= 0
            )
            and not _supports_mixed_storage_shifts(run, translations)
        )
    ):
        _unsupported("cmd_channel_io_combination", "Channel I/O with these translation controls is unqualified")
    if explicit_reaches and not all(
        step.channel_io_reaches
        and (
            step.requires_prescribed_hydrograph
            or step.channel_io_formula is not None
            or step.channel_io_table is not None
        )
        for step in channel_controls
    ):
        _unsupported("cmd_channel_io_combination", "These channel controls with explicit reach types are unqualified")


def _supports_mixed_translation_witness(catchment: CatchmentModel) -> bool:
    return (
        tuple(step.code for step in catchment.controls) == (1, 8, 5, 7, 18, 7, 5, 5, 7)
        and tuple(step.translation_increments for step in catchment.controls if step.code in (8, 18)) == (2, -2)
        and tuple(reach.reach_type for reach in catchment.reaches)
        == (ReachType.NATURAL, ReachType.UNLINED, ReachType.LINED, ReachType.DROWNED)
        and len(catchment.subareas) == 1
        and catchment.subareas[0].impervious_fraction == 0
    )


def adapt_event(loaded: LoadedProject) -> Event:
    """Convert the existing public typed model once; never parse a second grammar."""

    _check_scope(loaded)
    run = loaded.run
    if (
        run.catchment.subareas
        and not run.catchment.storages
        and any(step.code in (8, 18) for step in run.catchment.controls)
        and any(reach.reach_type != ReachType.NATURAL for reach in run.catchment.reaches)
        and not _supports_mixed_translation_witness(run.catchment)
    ):
        _unsupported("cmd_translation_reach_type", "Translation with extended reach types is not yet characterised")
    _check_channel_io_combination(run)
    control_values: list[Control] = []
    step_hours = _number(run.storm.timestep_hours)
    storages = {storage.identifier: storage for storage in run.catchment.storages}
    reach_index = 0
    prescribed = iter(run.storm.prescribed_hydrographs)
    for step in run.catchment.controls:
        if step.reach_id is not None:
            reach = run.catchment.reaches[reach_index]
            slope = None if reach.slope_percent is None else _number(reach.slope_percent)
            control_values.append(Control(int(step.code), _number(reach.length_km), ReachType(reach.reach_type), slope))
            reach_index += 1
        else:
            channel_io = None
            formula = step.channel_io_formula
            if formula is not None:
                channel_io = DischargeFormula(
                    *(_number(value).stored for value in (formula.a, formula.b, formula.c, formula.d))
                )
            elif step.channel_io_table is not None:
                channel_io = _stored_io_table(step.channel_io_table.pairs)
            elif step.requires_prescribed_hydrograph:
                hydrograph = next(prescribed)
                channel_io = PrescribedIO(
                    hydrograph.start_increment,
                    tuple(_number(value).stored for value in hydrograph.discharge_m3_s),
                )
            storage = storages.get(step.storage_id) if step.storage_id is not None else None
            ks = None if storage is None or storage.ks is None else _number(storage.ks)
            ms = None if storage is None or storage.ms is None else _number(storage.ms)
            rating, deficit, rating_for_inflow = _storage_rating_and_deficit(storage, step_hours)
            control_values.append(
                Control(
                    7 if step.code in ("7.1", "7.2") else int(step.code),
                    _number(Decimal(0)),
                    translation_increments=step.translation_increments,
                    io_type=step.channel_io_type,
                    io_definition=channel_io,
                    io_id=step.channel_io_id,
                    reuse_io=step.reuse_channel_io,
                    io_reaches=step.channel_io_reaches,
                    storage_ks=ks,
                    storage_ms=ms,
                    storage_rating=rating,
                    storage_deficit=deficit,
                    storage_rating_for_inflow=rating_for_inflow,
                )
            )
    if reach_index != len(run.catchment.reaches):
        raise CmdBoundaryError(_INVALID_INPUT, "cmd_reach_order", "Reach/control count differs")
    pattern = (Decimal(0),) * run.storm.start_increment + run.storm.percentages
    weights = tuple(_number(value) for value in pattern)
    if run.catchment.subareas and not run.storm.interval_depths_mm and not any(weight.stored > 0 for weight in weights):
        _unsupported("cmd_zero_pattern", "All rainfall pattern weights vanished after CMD storage")
    parameters = run.parameters
    native_loss_mode: Literal[1, 2] = 1 if parameters.loss_model == 1 else 2
    original_model_json = to_json(run)
    return Event(
        loaded.project.identifier,
        hashlib.sha256(original_model_json.encode("utf-8")).hexdigest(),
        original_model_json,
        tuple(control_values),
        tuple(_number(item.area_km2) for item in run.catchment.subareas),
        tuple(_number(value) for value in run.storm.depths_mm),
        tuple(_number(item.impervious_fraction) for item in run.catchment.subareas),
        weights,
        step_hours,
        _number(parameters.routing[0].kc),
        _number(parameters.routing[0].m),
        _number(parameters.losses[0].initial_loss_mm),
        _number(parameters.losses[0].continuing),
        run.storm.calculation_increments,
        native_loss_mode,
        _interstation_areas(loaded),
        interval_depths=tuple(_number(value) for value in run.storm.interval_depths_mm),
        lumped_interstation_routing=bool(
            run.storm.mode == "DESIGN"
            and run.storm.interval_depths_mm
            and run.storm.observations
            and parameters.lumped_kc
        ),
    )


def _interstation_areas(loaded: LoadedProject) -> tuple[InterstationArea, ...]:
    run = loaded.run
    if (
        run.storm.mode == "DESIGN"
        and run.storm.interval_depths_mm
        and run.storm.observations
        and run.parameters.lumped_kc
    ):
        return _direct_observed_areas(run)
    boundaries = run.interstation_boundaries
    if not boundaries:
        return ()
    controls = run.catchment.controls
    stops = (*boundaries, len(controls) - 1)
    try:
        members = interstation_membership(run.catchment, stops)
    except ValueError as exc:
        _unsupported("cmd_interstation_membership", str(exc))
    return tuple(
        InterstationArea(
            stop,
            sources,
            reaches,
            upstream,
            _number(k.kc),
            _number(k.m),
            _number(loss.initial_loss_mm),
            _number(loss.continuing),
        )
        for stop, (sources, reaches, upstream), k, loss in zip(
            stops, members, run.parameters.routing, run.parameters.losses, strict=True
        )
    )


def _direct_observed_areas(run: RunModel) -> tuple[InterstationArea, ...]:
    stops = tuple(i for i, step in enumerate(run.catchment.controls) if step.code == "7.1")
    (routing,) = run.parameters.routing
    (losses,) = run.parameters.losses
    kc, m = _number(routing.kc), _number(routing.m)
    first_il, first_cl = _number(losses.initial_loss_mm), _number(losses.continuing)
    zero = _number(Decimal(0))
    try:
        membership = interstation_membership(run.catchment, stops)
    except ValueError as exc:
        _unsupported("cmd_interstation_membership", str(exc))
    return tuple(
        InterstationArea(
            stop, sources, reaches, upstream, kc, m, first_il if i == 0 else zero, first_cl if i == 0 else zero
        )
        for i, (stop, (sources, reaches, upstream)) in enumerate(zip(stops, membership, strict=True))
    )


def _network_sites(result: CandidateResult) -> NetworkSites:
    """Project the full reference result onto the same physical output contract."""
    sources, network = result.preparation.hydrographs, result.network
    return NetworkSites(
        len(sources),
        len(network.reaches),
        network.outlet,
        network.prints,
        sources[0] if sources else None,
        network.reaches[0] if network.reaches else None,
        network.storages,
        network.translations,
        network.channel_io,
    )


def _code11_flows(loaded: LoadedProject, event: Event, sites: NetworkSites) -> tuple[EngineDiagnosticFlow, ...]:
    """Bind the four observed first-control taps to actual computed source/reach state."""
    first = loaded.run.catchment.controls[0]
    if first.code != 11:
        return ()
    source, reach = sites.first_source, sites.first_reach
    if (
        first.subarea_id is None
        or first.reach_id is None
        or sites.source_count != event.source_count
        or source is None
        or reach is None
    ):
        raise CmdBoundaryError(
            _INCOMPLETE_OUTPUT, "cmd_code11_identity", "Missing first-control diagnostic source/reach"
        )
    if reach.reach_id != 1 or reach.membership != (1,) or reach.incoming != source:
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_code11_identity", "First reach does not carry the first source")
    if any(
        len(values) != event.n + 1 or any(not math.isfinite(value) or value < 0 for value in values)
        for values in (source, reach.incoming, reach.q)
    ):
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_code11_values", "Incomplete or invalid diagnostic flow series")
    # The admitted control occurs before any branch exists: upstream inflow
    # is structurally zero, independently of the observed all-zero Hyd001.
    upstream = (0.0,) * len(source)
    return (
        EngineDiagnosticFlow(
            "code11:1:subarea_upstream_flow", "subarea_upstream_flow", 1, first.subarea_id, None, upstream
        ),
        EngineDiagnosticFlow(
            "code11:1:rainfall_excess_flow", "rainfall_excess_flow", 1, first.subarea_id, None, source
        ),
        EngineDiagnosticFlow(
            "code11:1:reach_downstream_flow", "reach_downstream_flow", 1, None, first.reach_id, reach.q
        ),
        EngineDiagnosticFlow(
            "code11:1:reach_upstream_flow", "reach_upstream_flow", 1, None, first.reach_id, reach.incoming
        ),
    )


def _translation_flows(event: Event, translations: tuple[TranslationResult, ...]) -> tuple[EngineDiagnosticFlow, ...]:
    expected = tuple(index for index, control in enumerate(event.controls, start=1) if control.code == 18)
    if tuple(record.control_index_one_based for record in translations) != expected:
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_translation_identity", "Code-18 diagnostic order differs")
    flows: list[EngineDiagnosticFlow] = []
    for record in translations:
        index = record.control_index_one_based
        pairs: tuple[tuple[DiagnosticFlowKind, tuple[float, ...]], ...] = (
            ("translation_after_flow", record.after),
            ("translation_before_flow", record.before),
        )
        for kind, values in pairs:
            if len(values) != event.n + 1 or any(not math.isfinite(value) or value < 0 for value in values):
                raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_translation_values", "Invalid code-18 diagnostic grid")
            flows.append(EngineDiagnosticFlow(f"code18:{index}:{kind}", kind, index, None, None, values))
    return tuple(flows)


def _code19_flows(results: tuple[ChannelIOResult, ...], catchment: CatchmentModel) -> tuple[EngineDiagnosticFlow, ...]:
    flows: list[EngineDiagnosticFlow] = []
    for record in results:
        index = record.control_index_one_based
        reach = record.reach_index_one_based
        reach_id = catchment.reaches[reach - 1].identifier if reach is not None else None
        prefix = f"code19:{index}:{reach_id}" if reach_id is not None else f"code19:{index}"
        tap_values: tuple[tuple[DiagnosticFlowKind, tuple[float, ...]], ...] = (
            ("channel_io_downstream_flow", record.downstream),
            ("channel_io_transfer_flow", record.transfer),
        )
        flows.extend(
            EngineDiagnosticFlow(f"{prefix}:{kind}", kind, index, None, reach_id, values) for kind, values in tap_values
        )
    return tuple(flows)


def _validate_cmd_implementation(event: Event, implementation: CmdImplementation, detailed_diagnostics: bool) -> None:
    if implementation not in ("reference", "numba"):
        raise CmdBoundaryError(_INVALID_INPUT, "cmd_implementation", "Unknown CMD implementation")
    if implementation == "numba":
        translations = tuple(control for control in event.controls if control.code in (8, 18))
        if (
            translations
            and not event.has_two_area_forward_translation
            and (
                not any(control.code in (6, 16) for control in event.controls)
                or any(not control.translation_increments for control in translations)
            )
        ):
            _unsupported(
                "cmd_compiled_translation",
                "Compiled translation requires fixed storage with a nonzero shift or the supported two-area forward shift",
            )
    if implementation == "numba" and detailed_diagnostics:
        raise CmdBoundaryError(
            _UNSUPPORTED_FEATURE, "cmd_compiled_diagnostics", "Compiled CMD requires compact diagnostics"
        )


def _execute_cmd(
    event: Event,
    revision: str,
    geometry: Geometry | None,
    implementation: CmdImplementation,
    *,
    collect_diagnostics: bool,
) -> CandidateResult | NetworkSites:
    """Retain full reference histories and explicit compiled physical output."""
    try:
        if implementation == "reference":
            if not collect_diagnostics and any(step.code in (12, 14, 15) for step in event.controls):
                return execute(event, revision, geometry=geometry, collect_diagnostics=False)
            return execute(event, revision, geometry=geometry)
        try:
            resolved_geometry = compute_geometry(event) if geometry is None else geometry
            from ._cmd644.compiled import compute_compiled_sites  # noqa: PLC0415 -- optional dependency

            return compute_compiled_sites(event, resolved_geometry)
        except ImportError as exc:
            raise CmdBoundaryError(_UNAVAILABLE_ENGINE, "cmd_compiled_dependency", str(exc)) from exc
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_arithmetic", str(exc)) from exc


def run_cmd_model(
    loaded: LoadedProject,
    implementation_revision: str,
    *,
    prepared: PreparedCmdModel | None = None,
    detailed_diagnostics: bool = True,
    implementation: CmdImplementation = "reference",
) -> CmdComputed:
    """Calculate fresh CMD events using an explicit implementation of the same profile.

    Compact execution omits extended diagnostic and raw excess selections.
    The existing code-11 projection is available in both modes.
    """

    event = adapt_event(loaded)
    if implementation == "numba" and event.interval_depths:
        _unsupported("cmd_compiled_direct_depth", "Direct DESIGN requires the reference CMD implementation")
    if implementation == "numba" and loaded.run.storm.observed_hydrograph is not None:
        _unsupported("cmd_compiled_gauging", "Actual observed gauges require the reference CMD implementation")
    if prepared is not None and (
        prepared.catchment != loaded.run.catchment or prepared.routing != loaded.run.parameters.routing
    ):
        raise CmdBoundaryError(_INVALID_INPUT, "prepared_mismatch", "Prepared CATG/routing parameters differ")
    _validate_cmd_implementation(event, implementation, detailed_diagnostics)
    # The direct-depth FIT profile uses the saved fixed losses, as witnessed
    # by the native echo and the complete calculated series.
    if loaded.run.storm.mode != "DESIGN" and not event.interval_depths:
        event = _fit_observed_event(loaded, event)
    if implementation == "numba" and loaded.run.catchment.raw_excess_subarea_ids:
        _unsupported(
            "cmd_compiled_raw_excess", "Selected raw rainfall excess requires the reference CMD implementation"
        )
    if implementation == "numba" and any(step.code in (12, 14, 15) for step in event.controls):
        _unsupported("cmd_compiled_routing_diagnostics", "Codes 12/14/15 require the reference CMD implementation")
    result = _execute_cmd(
        event,
        implementation_revision,
        prepared.geometry if prepared is not None else None,
        implementation,
        collect_diagnostics=detailed_diagnostics,
    )
    sites = _network_sites(result) if isinstance(result, CandidateResult) else result
    return _checked_cmd_output(
        loaded, event, sites, result if isinstance(result, CandidateResult) else None, detailed_diagnostics
    )


def _fit_observed_event(loaded: LoadedProject, event: Event) -> Event:
    storm, catchment = loaded.run.storm, loaded.run.catchment
    if (
        not storm.observations
        or (event.interstation and event.loss_model != 1)
        or storm.start_increment != 0
        or storm.pattern_basis != "percent_of_depth"
        or any(area.impervious_fraction != 0 for area in catchment.subareas)
    ):
        _unsupported(
            "cmd_observed_loss_profile",
            "FIT/TEST loss balance requires supplied pervious forcing and distributed IL/CL where applicable",
        )
    flows = tuple(tuple(_number(q).stored for q in observed.discharge_m3_s) for observed in storm.observations)
    try:
        rates = tuple(_number(Decimal(rate)) for rate in fit_observed_losses(event, flows))
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_observed_loss_balance", str(exc)) from exc
    areas = (
        tuple(replace(area, cl=rate) for area, rate in zip(event.interstation, rates, strict=True))
        if event.interstation
        else ()
    )
    return replace(event, cl=rates[0], interstation=areas)


def _check_cmd_prints(catchment: CatchmentModel, sites: NetworkSites, horizon: int) -> None:
    if len(sites.prints) != len(catchment.print_locations) or any(len(record.q) != horizon for record in sites.prints):
        raise CmdBoundaryError(
            _INCOMPLETE_OUTPUT, "cmd_print_sites", "One or more requested prints are absent or truncated"
        )
    if any(not math.isfinite(value) or value < 0 for record in sites.prints for value in record.q):
        raise CmdBoundaryError(
            _INCOMPLETE_OUTPUT, "cmd_print_values", "Computed physical print contains non-finite or negative discharge"
        )
    expected_print_positions = tuple(
        index for index, step in enumerate(catchment.controls, start=1) if step.code in (7, "7.1", "7.2")
    )
    if tuple(record.control_index_one_based for record in sites.prints) != expected_print_positions:
        raise CmdBoundaryError(
            _INCOMPLETE_OUTPUT, "cmd_print_order", "Computed prints no longer follow original code-7 control order"
        )
    if any(not math.isfinite(value) or value < 0 for value in sites.outlet):
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_outlet_values", "Computed outlet has invalid discharge")
    if catchment.unprinted_outlet_node is None and sites.prints[-1].q != sites.outlet:
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_final_print", "Final print does not match connected outlet")


def _checked_cmd_output(
    loaded: LoadedProject,
    event: Event,
    sites: NetworkSites,
    full_result: CandidateResult | None,
    detailed_diagnostics: bool,
) -> CmdComputed:
    """Apply the existing physical result checks to either materialisation path."""
    if len(sites.outlet) != event.n + 1:
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_horizon", "CMD backend returned a truncated horizon")
    if sites.reach_count != event.reach_count:
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_reach_count", "CMD backend omitted a physical reach")
    catchment = loaded.run.catchment
    print_locations = catchment.print_locations
    _check_cmd_prints(catchment, sites, event.n + 1)
    diagnostics = (
        _detailed_cmd_diagnostics(loaded, event, full_result)
        if detailed_diagnostics and full_result is not None
        else {}
    )
    if not print_locations:
        diagnostics["unprinted_outlet_node"] = loaded.run.catchment.unprinted_outlet_node
        diagnostics["unprinted_outlet_m3_s"] = sites.outlet
    storage_flows = _storage_diagnostics(loaded, event, sites, diagnostics)
    hydrographs = tuple(
        EngineHydrograph(location.identifier, location.label, record.q)
        for location, record in zip(print_locations, sites.prints, strict=True)
    )
    clock = model_clock_hours(loaded.run.storm.timestep_hours, event.n + 1)
    storm = loaded.run.storm
    if storm.observations:
        hydrographs = _observed_output(storm.observations, hydrographs, diagnostics, event, storm.mode)
    if event.interstation and full_result is not None:
        diagnostics["interstation_areas"] = _interstation_diagnostics(loaded, event.interstation, full_result.geometry)
    return CmdComputed(
        hydrographs,
        clock,
        diagnostics,
        _code11_flows(loaded, event, sites)
        + _translation_flows(event, sites.translations)
        + _code19_flows(sites.channel_io, loaded.run.catchment)
        + storage_flows
        + (_routing_diagnostic_flows(loaded, event, full_result) if detailed_diagnostics else ()),
        _raw_rainfall_excess(loaded.run.catchment, full_result) if detailed_diagnostics else (),
        formula_transfer_warnings(catchment, "python-cmd", CMD_PROFILE),
    )


def _channel_io_locations(run: RunModel) -> dict[int, str]:
    prescribed = iter(run.storm.prescribed_hydrographs)
    stored: dict[int, str] = {}
    locations: dict[int, str] = {}
    for index, step in enumerate(run.catchment.controls, 1):
        if step.channel_io_type is None:
            continue
        if step.reuse_channel_io:
            locations[index] = stored[step.channel_io_id]
            continue
        label = next(prescribed).label if step.requires_prescribed_hydrograph else step.label
        locations[index] = label
        if step.channel_io_id:
            stored[step.channel_io_id] = label
    return locations


def _storage_diagnostics(
    loaded: LoadedProject, event: Event, sites: NetworkSites, diagnostics: dict[str, object]
) -> tuple[EngineDiagnosticFlow, ...]:
    catchment = loaded.run.catchment
    positions = tuple(index for index, step in enumerate(catchment.controls, 1) if step.storage_id is not None)
    if positions != tuple(result.control_index_one_based for result in sites.storages):
        raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_storage_state", "Computed storage order differs from the model")
    states: list[dict[str, object]] = []
    flows: list[EngineDiagnosticFlow] = []
    for source, result in zip(catchment.storages, sites.storages, strict=True):
        if any(len(series) != event.n + 1 for series in (result.inflow, result.outflow, result.volume)):
            raise CmdBoundaryError(
                _INCOMPLETE_OUTPUT, "cmd_storage_state", "Computed fixed-storage state is incomplete"
            )
        states.append(_storage_state(source, result))
        index = result.control_index_one_based
        if event.controls[index - 1].code == 16:
            flows.extend(
                (
                    EngineDiagnosticFlow(
                        f"{source.identifier}_outflow", "storage_outflow", index, None, None, result.outflow
                    ),
                    EngineDiagnosticFlow(
                        f"{source.identifier}_inflow", "storage_inflow", index, None, None, result.inflow
                    ),
                )
            )
    if len(states) == 1:
        diagnostics["fixed_storage"] = states[0]
    elif states:
        diagnostics["fixed_storages"] = tuple(states)
    return tuple(flows)


def _storage_state(source: Storage, result: FixedStorageResult) -> dict[str, object]:
    storage_state: dict[str, object] = {
        "storage_id": source.identifier,
        "control_index_one_based": result.control_index_one_based,
        "inflow_m3_s": result.inflow,
        "outflow_m3_s": result.outflow,
        "volume_m3": result.volume,
        "peak_discharge_m3_s": max(result.outflow),
        "peak_volume_m3": max(result.volume),
        "parameters": storage_data(source),
    }
    relation = source.elevation_storage
    if isinstance(relation, StorageElevationFormula):
        levels = _formula_storage_elevations(result.volume, relation)
        storage_state["elevation_m"] = levels
        storage_state["peak_elevation_m"] = max((level for level in levels if level is not None), default=None)
    elif isinstance(relation, StorageElevationTable):
        elevation, volume = _stored_elevation_relation(relation)
        if all(volume[0] <= s <= volume[-1] for s in result.volume):
            storage_state["elevation_m"] = tuple(storage_interpolate(s, volume, elevation) for s in result.volume)
            storage_state["peak_elevation_m"] = storage_interpolate(max(result.volume), volume, elevation)
        elif _uses_reporting_elevation_table(source):
            raise CmdBoundaryError(
                _NUMERICAL_ERROR, "cmd_storage_elevation", "Fixed storage state is outside its elevation table"
            )
    return storage_state


def _formula_storage_elevations(
    volume: tuple[float, ...], relation: StorageElevationFormula
) -> tuple[float | None, ...]:
    """Invert the supplied storage?elevation law for reporting."""
    coefficient = _number(relation.a).stored
    datum = _number(relation.zero_storage_elevation_m).stored
    order = _number(relation.b).stored
    if coefficient <= 0 or order <= 0:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_storage_elevation", "Stored elevation formula must be positive")
    try:
        if order == 1:
            return tuple(store(datum + sample / coefficient) if sample >= 0 else None for sample in volume)
        exponent = store(1 / order)
        return tuple(
            store(datum + bounded_power(store(sample / coefficient), exponent)) if sample >= 0 else None
            for sample in volume
        )
    except UnsupportedNumericPath as exc:
        raise CmdBoundaryError(_NUMERICAL_ERROR, "cmd_storage_elevation", str(exc)) from exc


def _raw_rainfall_excess(model: CatchmentModel, result: CandidateResult | None) -> tuple[EngineRawRainfallExcess, ...]:
    """Project explicitly selected source flows without another loss or routing calculation."""
    if result is None or not model.raw_excess_subarea_ids:
        return ()
    selected = set(model.raw_excess_subarea_ids)
    return tuple(
        EngineRawRainfallExcess(area.identifier, area.label, index, flow)
        for index, (area, flow) in enumerate(zip(model.subareas, result.preparation.hydrographs, strict=True), start=1)
        if area.identifier in selected
    )


def _routing_diagnostic_flows(
    loaded: LoadedProject, event: Event, result: CandidateResult | None
) -> tuple[EngineDiagnosticFlow, ...]:
    """Bind only requested routing states to the original ordered control and model identities."""
    if result is None:
        return ()
    model = loaded.run.catchment
    taps = result.network.diagnostic_taps
    expected_counts: dict[int | str, int] = {12: 4, 14: 2, 15: 2}
    expected_indexes = tuple(
        index for index, step in enumerate(model.controls, start=1) for _ in range(expected_counts.get(step.code, 0))
    )
    if tuple(tap.control_index for tap in taps) != expected_indexes:
        raise CmdBoundaryError(
            _INCOMPLETE_OUTPUT, "cmd_routing_diagnostic_order", "Missing or reordered diagnostic flows"
        )
    flows: list[EngineDiagnosticFlow] = []
    for tap in taps:
        if len(tap.q) != event.n + 1 or any(not math.isfinite(value) or value < 0 for value in tap.q):
            raise CmdBoundaryError(_INCOMPLETE_OUTPUT, "cmd_routing_diagnostic_values", "Invalid diagnostic flow")
        step = model.controls[tap.control_index - 1]
        reach_flow = tap.kind in ("reach_downstream_flow", "reach_upstream_flow")
        flows.append(
            EngineDiagnosticFlow(
                f"code{int(step.code)}:{tap.control_index}:{tap.kind}",
                tap.kind,
                tap.control_index,
                None if reach_flow else step.subarea_id,
                step.reach_id if reach_flow else None,
                tap.q,
                branch_subarea_ids=tuple(model.subareas[index - 1].identifier for index in tap.branch_membership),
            )
        )
    return tuple(flows)


def _interstation_diagnostics(
    loaded: LoadedProject, areas: tuple[InterstationArea, ...], geometry: Geometry
) -> tuple[dict[str, object], ...]:
    catchment, parameters = loaded.run.catchment, loaded.run.parameters
    source_ids = tuple(item.identifier for item in catchment.subareas)
    reach_ids = tuple(item.identifier for item in catchment.reaches)
    direct = bool(loaded.run.storm.interval_depths_mm)
    return tuple(
        {
            "isa": index + 1,
            "downstream_site_id": catchment.controls[area.end_control].print_id,
            "source_ids": tuple(source_ids[source_id - 1] for source_id in area.source_ids),
            "reach_ids": tuple(reach_ids[reach_id - 1] for reach_id in area.reach_ids),
            "local_source_distances_km": tuple(geometry.interstation_distances[i - 1] for i in area.source_ids),
            "local_mean_distance_km": geometry.interstation_means[index],
            "routing_coefficients_hours": tuple(geometry.reaches[i - 1].coefficient for i in area.reach_ids),
            "kc": area.kc.lexeme if direct else str(parameters.routing[index].kc),
            "m": area.m.lexeme if direct else str(parameters.routing[index].m),
            "initial_loss_mm": area.il.lexeme if direct else str(parameters.losses[index].initial_loss_mm),
            "continuing_loss_mm_h": area.cl.lexeme if direct else str(parameters.losses[index].continuing),
            "continuing_loss_mm_h_stored": areas[index].cl.stored,
        }
        for index, area in enumerate(areas)
    )


def _observed_output(
    observations: tuple[ObservedHydrograph, ...],
    hydrographs: tuple[EngineHydrograph, ...],
    diagnostics: dict[str, object],
    event: Event,
    mode: str,
) -> tuple[EngineHydrograph, ...]:
    if len(observations) == 1:
        return _observed_comparison(observations[0], hydrographs[0], diagnostics, event, mode)
    pairs: list[EngineHydrograph] = []
    sites: list[dict[str, object]] = []
    for observed, graph, area in zip(observations, hydrographs, event.interstation, strict=True):
        local: dict[str, object] = {}
        inputs = replace(event, kc=area.kc, m=area.m, il=area.il, cl=area.cl)
        pairs.extend(_observed_comparison(observed, graph, local, inputs, mode))
        sites.append(local)
    diagnostics["observed_sites"] = tuple(sites)
    return tuple(pairs)


def _observed_comparison(
    observed: ObservedHydrograph,
    calculated: EngineHydrograph,
    diagnostics: dict[str, object],
    event: Event,
    mode: str,
) -> tuple[EngineHydrograph, EngineHydrograph]:
    raw = tuple(_number(value).stored for value in observed.discharge_m3_s)
    graphs, diagnostics["observed_comparison"] = bind_observed_output(observed, calculated, raw)
    if mode != "DESIGN":
        loss_field = "continuing_loss_mm_h_stored" if event.loss_model == 1 else "runoff_coefficient_stored"
        diagnostics["observed_loss_fit"] = {
            "mode": mode,
            "initial_loss_mm_stored": event.il.stored,
            loss_field: event.cl.stored,
            "routing_kc_stored": event.kc.stored,
            "routing_m_stored": event.m.stored,
            "full_observed_volume_m3": math.fsum(raw) * event.h.stored * 3600,
        }
        diagnostics["observed_fit_statistics"] = _fit_statistics(
            calculated.discharge_m3_s, graphs[1].discharge_m3_s, event
        )
    return graphs


def _fit_statistics(calculated: tuple[float, ...], actual: tuple[float, ...], event: Event) -> dict[str, object]:
    hours = event.h.stored
    weights = tuple(weight.stored for weight in (event.interval_depths or event.weights))
    total_rainfall = math.fsum(weights)
    rainfall_centroid = (
        hours * math.fsum((i + 0.5) * weight for i, weight in enumerate(weights)) / total_rainfall
        if total_rainfall
        else None
    )
    pairs = tuple(_fit_series_statistics(series, hours, rainfall_centroid) for series in (calculated, actual))
    mae = math.fsum(abs(model - observed) for model, observed in zip(calculated, actual, strict=True)) / len(actual)
    mean_actual = math.fsum(actual) / len(actual)
    return {
        "calculated": pairs[0],
        "actual": pairs[1],
        "average_absolute_ordinate_error_m3_s": mae,
        "average_absolute_ordinate_error_percent": 100 * mae / mean_actual if mean_actual else None,
    }


def _fit_series_statistics(
    series: tuple[float, ...], hours: float, rainfall_centroid: float | None
) -> dict[str, float | None]:
    total = math.fsum(series)
    peak = max(series)
    peak_time = series.index(peak) * hours if peak else None
    centroid = hours * math.fsum(i * value for i, value in enumerate(series)) / total if total else None
    return {
        "peak_m3_s": peak,
        "time_to_peak_hours": peak_time,
        "native_inclusive_volume_m3": total * hours * 3600,
        "time_to_centroid_hours": centroid,
        "lag_to_peak_hours": peak_time - rainfall_centroid
        if peak_time is not None and rainfall_centroid is not None
        else None,
        "centroid_lag_hours": centroid - rainfall_centroid
        if centroid is not None and rainfall_centroid is not None
        else None,
    }


def _detailed_cmd_diagnostics(loaded: LoadedProject, event: Event, result: CandidateResult) -> dict[str, object]:
    """Build full report-only diagnostics after numerical and output checks."""
    print_locations = loaded.run.catchment.print_locations
    reach_ids = tuple(item.identifier for item in loaded.run.catchment.reaches)
    per_reach: list[dict[str, object]] = []
    for reach, reach_id in zip(result.network.reaches, reach_ids, strict=True):
        target_views = [
            asdict(
                target_diagnostic(
                    TargetOperands(
                        step.index,
                        reach.exponent,
                        step.previous_q,
                        step.previous_s,
                        step.previous_i,
                        step.current_i,
                        reach.duration_seconds,
                        step.target,
                    )
                )
            )
            for step in reach.steps
        ]
        per_reach.append(
            {
                "reach_id": reach_id,
                "source_membership_one_based": reach.membership,
                "coefficient_hours_stored": reach.coefficient,
                "coefficient_seconds_stored": reach.coefficient_seconds,
                "inflows_m3_s_stored": reach.incoming,
                "Q_m3_s_stored": reach.q,
                "S_m3_stored": reach.s,
                "historical_model_targets_and_separate_native_views": target_views,
                "iteration_counts": tuple(len(step.candidates) for step in reach.steps),
                "linear_routing": reach.is_linear,
                "zero_length_terminal_copy": loaded.run.catchment.reaches[len(per_reach)].length_km == 0,
                **(
                    {"drowned_reach_copy": True}
                    if loaded.run.catchment.reaches[len(per_reach)].reach_type == ReachType.DROWNED
                    else {}
                ),
            }
        )
    io_locations = _channel_io_locations(loaded.run) if result.network.channel_io else {}
    source_ids = tuple(item.identifier for item in loaded.run.catchment.subareas)
    crossings = tuple(
        {
            "source_id": crossing.source_id,
            "bin_one_based": crossing.bin_one_based,
            "signed_remaining_exact": str(crossing.signed_remaining),
            "equality_bins_before_crossing": crossing.equality_bins_before_crossing,
        }
        for crossing in result.preparation.crossings
    )
    return {
        "cmd_profile": CMD_PROFILE,
        "loss_model": event.loss_model,
        "continuing_loss_mm_h_stored": event.cl.stored if event.loss_model == 1 and not event.interstation else None,
        "runoff_coefficient_stored": event.cl.stored if event.loss_model == 2 else None,
        "candidate_contract": CONTRACT_ID,
        "candidate_source": CANDIDATE_SOURCE,
        "native_target_diagnostic_profile": DIAGNOSTIC_PROFILE,
        "native_parity": "not_assessed_for_this_public_source_or_wheel",
        "model_input_sha256": event.input_sha256,
        "ordered_source_ids": source_ids,
        "ordered_reach_ids": reach_ids,
        **(
            {
                "unprinted_outlet_node": loaded.run.catchment.unprinted_outlet_node,
                "unprinted_outlet_m3_s": result.network.outlet,
            }
            if loaded.run.catchment.unprinted_outlet_node is not None
            else {}
        ),
        "print_sites": tuple(
            {
                "print_id": location.identifier,
                "label": location.label,
                "control_index_one_based": record.control_index_one_based,
                "source_membership_one_based": record.membership,
                "source_membership_ids": tuple(source_ids[index - 1] for index in record.membership),
                "Q_m3_s_stored": record.q,
            }
            for location, record in zip(print_locations, result.network.prints, strict=True)
        ),
        "source_rainfall_mm_stored": result.preparation.rain,
        "source_rainfall_excess_mm_stored": result.preparation.excess,
        "source_inflow_m3_s_stored": result.preparation.hydrographs,
        "source_loss_crossings": crossings,
        **(
            {
                "channel_io_sites": tuple(
                    {
                        "control_index_one_based": item.control_index_one_based,
                        "location": io_locations[item.control_index_one_based],
                        "io_type": event.controls[item.control_index_one_based - 1].io_type,
                        "hydrograph_id": event.controls[item.control_index_one_based - 1].io_id,
                        "reach_index_one_based": item.reach_index_one_based,
                    }
                    for item in result.network.channel_io
                )
            }
            if io_locations
            else {}
        ),
        "source_distances_km_stored": result.geometry.distances,
        "mean_distance_km_stored": result.geometry.mean_distance if event.source_count else None,
        **(
            {
                "relative_delay_basis": "reach_length",
                "relative_delays": tuple(reach.relative_delay for reach in result.geometry.reaches),
            }
            if not event.source_count and result.geometry.reaches
            else {}
        ),
        "reaches": per_reach,
        "native_reporting_and_physical_conservation": "not_assessed_for_this_public_source_or_wheel",
    }
