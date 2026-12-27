"""Validation and projection of typed run models onto the S2 computational subset."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from ..rorb_model import (
    CatchmentModel,
    PatternBasis,
    ReachType,
    RunModel,
    StorageElevationTable,
)
from .source import GAUGING_CONTROLS


@dataclass(frozen=True, slots=True)
class S2Payload:
    """Temporary numerical boundary; not a native-parity or solver acceptance statement."""

    controls: tuple[tuple[int, float], ...]
    areas_km2: tuple[float, ...]
    timestep_hours: float
    calculation_increments: int
    percentages: tuple[float, ...]
    depths_mm: tuple[float, ...]
    initial_loss_mm: float
    continuing_loss_mm_h: float
    kc: float
    m: float
    runoff_coefficient: float | None = None
    impervious_fractions: tuple[float, ...] = ()
    pattern_basis: PatternBasis = PatternBasis.PERCENT_OF_DEPTH
    preburst_bins: int = 0
    interval_depths_mm: tuple[float, ...] = ()
    translations: tuple[tuple[int, int], ...] = ()
    reach_profiles: tuple[tuple[ReachType, float | None], ...] = ()
    prescribed_transfers: tuple[tuple[int, int, tuple[float, ...]], ...] = ()
    formula_transfers: tuple[tuple[int, tuple[float, float, float, float]], ...] = ()
    table_transfers: tuple[tuple[int, tuple[tuple[float, float], ...]], ...] = ()


def _as_float(value: Decimal) -> float:
    number = float(value)
    if not math.isfinite(number):
        message = "Decimal boundary value cannot be represented as a finite float"
        raise ValueError(message)
    if value != 0 and number == 0.0:
        message = "Nonzero Decimal boundary value underflowed to zero"
        raise ValueError(message)
    return number


def _check_engineering_storage_scope(
    catchment: CatchmentModel, *, timestep_hours: Decimal, gauged: bool, conservative: bool
) -> None:
    for storage in catchment.storages:
        if (
            storage.weir is not None
            and storage.pipe is None
            and isinstance(storage.elevation_storage, StorageElevationTable)
        ):
            continue
        if (
            storage.kind == "parametric"
            and storage.ks is not None
            and storage.drawdown is None
            and storage.elevation_storage is None
            and (
                (storage.ms == 1 and timestep_hours <= 2 * storage.ks)
                or (storage.ms == Decimal("0.8") and storage.ks >= 2 and timestep_hours <= Decimal("0.5"))
            )
            and not gauged
            and (len(catchment.storages) == 1 or (not catchment.subareas and storage.ms == 1))
            and (conservative or not any(step.code in (8, 18) for step in catchment.controls))
        ):
            _as_float(storage.ks)
            continue
        message = (
            "The independent Python engine supports only fixed, tabulated free-weir storage "
            "or bounded ungauged parametric storage (zero drawdown, no elevation relation, "
            "ms=1 with timestep <= 2ks, or ms=0.8 with ks >= 2 and timestep <= 0.5 h); "
            "parametric storage with translations requires a conservative profile"
        )
        raise ValueError(message)


def _check_s2_controls(catchment: CatchmentModel, *, observed: bool, dummy_interstation: bool) -> None:
    """Refuse controls outside the independent engine's supported source profile."""
    if any(step.code == 18 for step in catchment.controls) and (observed or dummy_interstation):
        message = "The independent Python engine does not implement translation diagnostics with gauging"
        raise ValueError(message)
    if any(step.code in (11, 12, 14, 15) for step in catchment.controls):
        message = "The independent Python engine does not implement code-11 or extended routing diagnostic output"
        raise ValueError(message)
    if catchment.raw_excess_subarea_ids:
        message = "The independent Python engine does not implement selected raw rainfall-excess exports"
        raise ValueError(message)
    gauge_codes = tuple(step.code for step in catchment.controls if step.code in GAUGING_CONTROLS)
    if gauge_codes and not (observed or (dummy_interstation and set(gauge_codes) == {"7.2"})):
        message = "The independent Python engine does not implement fractional gauging controls"
        raise ValueError(message)


def _transfer_inputs(model: RunModel) -> tuple[tuple[int, int, tuple[float, ...]], ...]:
    """Validate the supplied exchange scope and bind event-local prescribed inputs."""
    catchment, storm = model.catchment, model.storm
    controls = tuple((index, step) for index, step in enumerate(catchment.controls) if step.code in (9, 19))
    if not controls:
        return ()
    if (
        storm.mode != "DESIGN"
        or storm.observations
        or storm.interval_depths_mm
        or catchment.unprinted_outlet_node is not None
        or any(step.code not in (1, 2, 3, 4, 5, 6, 7, "7.2", 8, 9, 16, 18, 19) for step in catchment.controls)
    ):
        message = "Engineering channel I/O requires supplied DESIGN without observed gauges or an unprinted outlet"
        raise ValueError(message)
    bound = tuple(
        zip(
            ((index, step) for index, step in controls if step.requires_prescribed_hydrograph),
            storm.prescribed_hydrographs,
            strict=True,
        )
    )
    if not catchment.subareas and catchment.reaches:
        if any(
            step.channel_io_type == 1 and inlet.start_increment == 0 and inlet.discharge_m3_s[0]
            for (_, step), inlet in bound
        ):
            message = "Area-free channel routing requires zero inflow at the first sample"
            raise ValueError(message)
        loss = model.parameters.losses[0]
        if model.parameters.loss_model != 1 or loss.initial_loss_mm != 0 or loss.continuing != 0:
            message = "Area-free channel routing requires zero IL/CL losses"
            raise ValueError(message)
    return tuple(
        (index, prescribed.start_increment, tuple(_as_float(value) for value in prescribed.discharge_m3_s))
        for (index, _), prescribed in bound
    )


def to_s2_payload(model: RunModel, *, conservative: bool = False) -> S2Payload:
    """Convert only the explicitly supported S2 single-storm subset, without importing S2."""
    parameters, catchment, storm = model.parameters, model.catchment, model.storm
    if storm.interval_depths_mm and storm.observations:
        message = "The independent Python engine does not implement direct DESIGN with observed gauges"
        raise ValueError(message)
    terminal_observation = (
        storm.mode == "DESIGN" and len(storm.observations) == 1 and catchment.controls[-1].code == "7.1"
    )
    dummy_interstation = storm.mode == "DESIGN" and bool(model.interstation_boundaries)
    observed_interstation = storm.mode == "TEST" and bool(model.interstation_boundaries) and bool(storm.observations)
    prescribed_transfers = _transfer_inputs(model)
    formula_transfers = tuple(
        (index, (_as_float(formula.a), _as_float(formula.b), _as_float(formula.c), _as_float(formula.d)))
        for index, step in enumerate(catchment.controls)
        if (formula := step.channel_io_formula) is not None
    )
    table_transfers = tuple(
        (index, tuple((_as_float(q), _as_float(transfer)) for q, transfer in table.pairs))
        for index, step in enumerate(catchment.controls)
        if (table := step.channel_io_table) is not None
    )
    _check_s2_controls(
        catchment, observed=terminal_observation or observed_interstation, dummy_interstation=dummy_interstation
    )
    _check_engineering_storage_scope(
        catchment,
        timestep_hours=storm.timestep_hours,
        gauged=bool(storm.observations or model.interstation_boundaries),
        conservative=conservative,
    )
    for observation in storm.observations:
        for value in observation.discharge_m3_s:
            _as_float(value)
    if parameters.loss_model not in (1, 2) or (
        not (dummy_interstation or observed_interstation) and (parameters.num_isa != 1 or not parameters.lumped_kc)
    ):
        message = "S2 adapter only accepts one-ISA, lumped, pervious IL/CL or IL/RoC inputs"
        raise ValueError(message)
    if parameters.loss_model == 2 and not 0 <= parameters.losses[0].continuing <= 1:
        message = "Runoff coefficient for IL/RoC must be a fraction in [0, 1]"
        raise ValueError(message)
    if storm.start_increment != 0:
        message = "S2 adapter needs rainfall starting in the first increment"
        raise ValueError(message)
    basis = PatternBasis(storm.pattern_basis)
    # The typed model validates the separate pre-burst and full burst segments.
    # Preserve their weights and split; S2 normalizes the complete event depth once.
    lengths = {item.identifier: item.length_km for item in catchment.reaches}
    steps = tuple(
        (
            7 if step.code in GAUGING_CONTROLS else int(step.code),
            _as_float(lengths[step.reach_id]) if step.reach_id is not None else 0.0,
        )
        for step in catchment.controls
    )
    return S2Payload(
        steps,
        tuple(_as_float(item.area_km2) for item in catchment.subareas),
        _as_float(storm.timestep_hours),
        storm.calculation_increments,
        tuple(_as_float(value) for value in storm.percentages),
        tuple(_as_float(value) for value in storm.depths_mm),
        _as_float(parameters.losses[0].initial_loss_mm),
        _as_float(parameters.losses[0].continuing) if parameters.loss_model == 1 else 0.0,
        _as_float(parameters.routing[0].kc),
        _as_float(parameters.routing[0].m),
        _as_float(parameters.losses[0].continuing) if parameters.loss_model == 2 else None,
        tuple(_as_float(area.impervious_fraction) for area in catchment.subareas),
        basis,
        storm.preburst_bins,
        tuple(_as_float(value) for value in storm.interval_depths_mm),
        tuple(
            (index, step.translation_increments)
            for index, step in enumerate(catchment.controls)
            if step.code in (8, 18) and step.translation_increments is not None
        ),
        tuple(
            (ReachType(reach.reach_type), None if reach.slope_percent is None else _as_float(reach.slope_percent))
            for reach in catchment.reaches
        ),
        prescribed_transfers,
        formula_transfers,
        table_transfers,
    )
