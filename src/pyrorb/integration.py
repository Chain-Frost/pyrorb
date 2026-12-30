"""S1 typed-input to S2 offline solver integration, without native RORB.

Parsing, source evidence and canonical writers belong to S1. All numerical
conversion is made at S1's one-ISA payload boundary. A calculation is never
an assertion of native compatibility or numerical parity.
"""

from __future__ import annotations

import csv
import io
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Literal, cast

from ._cmd644.precision import UnsupportedNumericPath
from ._cmd644.routing import FixedStorageResult
from ._engine_warnings import formula_transfer_warnings
from .cmd_engine import CmdBoundaryError, route_tabulated_free_weir
from .engine_types import EngineWarning
from .parity_metrics import PrintedParity, assess_printed_parity
from .reach_routing import ReachImplementation, RoutingDomainError, RoutingNumericalError, route_reach, storage_volume
from .rorb_codec import (
    CatgWriterLossError,
    FormatProblem,
    ParsedDocument,
    S2Payload,
    bind_stm,
    parse_catg,
    parse_cmd_par,
    serialize_catg,
    serialize_cmd_par,
    serialize_design_stm,
    to_s2_payload,
    write_new,
)
from .rorb_model import (
    CatchmentModel,
    ParameterSet,
    ReachType,
    RunModel,
    Storage,
    StormModel,
    from_json,
    interstation_membership,
)
from .single_storm import (
    Catchment,
    ConservativeStormResult,
    Control,
    ControlCode,
    InterstationRouting,
    Losses,
    PreparedCatchment,
    PreparedRainfallStorm,
    Storm,
    StormResult,
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    calculate_prepared_storm,
    prepare_catchment,
    represented_storm_rainfalls,
)

InputStatus = Literal["invalid", "unsupported"]
InputRole = Literal["parameters", "catchment", "storm", "run"]


@dataclass(frozen=True, slots=True)
class InputDiagnostic:
    """The input role is explicit; line numbers always refer to the original source."""

    status: InputStatus
    code: str
    message: str
    role: InputRole
    line: int | None = None


class RunInputError(ValueError):
    """Fail-closed validation error with a machine-readable diagnostic."""

    def __init__(
        self, status: InputStatus, code: str, message: str, *, role: InputRole = "run", line: int | None = None
    ) -> None:
        super().__init__(message)
        self.diagnostic = InputDiagnostic(status, code, message, role, line)
        self.status = status
        self.code = code
        self.role = role
        self.line = line


@dataclass(frozen=True, slots=True)
class ParsedRun:
    """Complete parsed input with exact original bytes and field-level S1 source maps."""

    model: RunModel
    parameters: ParsedDocument[ParameterSet]
    catchment: ParsedDocument[CatchmentModel]
    storm: ParsedDocument[StormModel]


def parse_run_bytes(par: bytes, catg: bytes, stm: bytes) -> ParsedRun:
    """Parse three explicit source blobs; embedded .par references are never dereferenced."""
    try:
        parameters = parse_cmd_par(par)
    except FormatProblem as exc:
        error = RunInputError(cast("InputStatus", exc.status), exc.code, str(exc), role="parameters", line=exc.line)
        raise error from exc
    try:
        catchment = parse_catg(catg)
    except FormatProblem as exc:
        error = RunInputError(cast("InputStatus", exc.status), exc.code, str(exc), role="catchment", line=exc.line)
        raise error from exc
    try:
        storm = bind_stm(stm, catchment.model)
    except FormatProblem as exc:
        error = RunInputError(cast("InputStatus", exc.status), exc.code, str(exc), role="storm", line=exc.line)
        raise error from exc
    try:
        model = RunModel(parameters.model, catchment.model, storm.model)
    except ValueError as exc:
        error = RunInputError("invalid", "cross_document_mismatch", str(exc))
        raise error from exc
    return ParsedRun(model, parameters, catchment, storm)


def read_run_files(par_path: Path, catg_path: Path, stm_path: Path) -> ParsedRun:
    """Read only explicitly provided paths; never trust source-relative paths."""
    return parse_run_bytes(par_path.read_bytes(), catg_path.read_bytes(), stm_path.read_bytes())


def read_run_json(source: str) -> RunModel:
    """Require a versioned S1 *run* document rather than an incomplete model."""
    try:
        parsed = from_json(source)
    except (TypeError, ValueError) as exc:
        error = RunInputError("invalid", "json_schema", str(exc))
        raise error from exc
    if not isinstance(parsed, RunModel):
        message = "An executable input must be a schema-1 run, not an individual document"
        error = RunInputError("unsupported", "incomplete_run", message)
        raise error
    return parsed


def canonical_run_bytes(model: RunModel) -> tuple[bytes, bytes, bytes]:
    """Emit a complete canonical run only if reparsing preserves typed semantics.

    The legacy format cannot represent arbitrary authored labels/IDs. Refuse
    silent data loss before writing a set of canonical RORB source files.
    """
    try:
        par = serialize_cmd_par(model.parameters)
        catg = serialize_catg(model.catchment)
        stm = serialize_design_stm(model.storm)
    except CatgWriterLossError as exc:
        message = f"Canonical legacy files would discard typed labels or other model semantics: {exc}"
        error = RunInputError("unsupported", "canonical_loss", message)
        raise error from exc
    except ValueError as exc:
        error = RunInputError("unsupported", "canonical_unsupported", str(exc))
        raise error from exc
    try:
        restored = parse_run_bytes(par, catg, stm).model
    except RunInputError as exc:
        error = RunInputError("unsupported", "canonical_reparse", str(exc))
        raise error from exc
    if restored != model:
        message = "Canonical legacy files would discard typed labels or other model semantics"
        error = RunInputError("unsupported", "canonical_loss", message)
        raise error
    return par, catg, stm


@dataclass(frozen=True, slots=True)
class PrintedHydrograph:
    """Computed print identity and original S1 label, never an inferred native HydNNN."""

    print_id: str
    label: str
    discharge_m3_s: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class RunResult:
    """Calculated series and provenance; parity is always unassessed here."""

    prints: tuple[PrintedHydrograph, ...]
    numerical: StormResult
    parity_status: Literal["unassessed"] = "unassessed"
    output_time_convention: Literal["model_elapsed_from_zero"] = "model_elapsed_from_zero"
    storages: tuple[FixedStorageResult, ...] = ()
    warnings: tuple[EngineWarning, ...] = ()

    def to_json(self) -> str:
        """JSON offline report with clearly marked, unverified model time coordinates."""
        data = asdict(self)
        data["numerical"] = self.numerical.to_diagnostics()
        if not self.warnings:
            del data["warnings"]
        if not self.storages:
            del data["storages"]
        return json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"

    def to_csv(self) -> str:
        """Long-form CSV. Elapsed time is calculated, not copied from native labels."""
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\n")
        warning_columns = ("warning_codes", "warning_control_indices_one_based") if self.warnings else ()
        warning_cells = (
            (
                ";".join(item.code for item in self.warnings),
                ";".join(",".join(map(str, item.control_indices_one_based)) for item in self.warnings),
            )
            if self.warnings
            else ()
        )
        writer.writerow(
            ("print_id", "print_label", "sample_index", "model_elapsed_hours", "discharge_m3_s", *warning_columns)
        )
        for item in self.prints:
            for index, discharge in enumerate(item.discharge_m3_s):
                writer.writerow(
                    (item.print_id, item.label, index, index * self.numerical.dt_hours, discharge, *warning_cells)
                )
        return buffer.getvalue()


def _checked_positive(value: float, field: str, role: InputRole) -> None:
    if not math.isfinite(value) or value <= 0:
        message = f"{field} underflows, overflows or is not strictly positive at the float boundary"
        error = RunInputError("unsupported", "float_boundary", message, role=role)
        raise error


def _validated_solver_inputs(
    model: RunModel,
    *,
    conservative: bool = False,
) -> tuple[
    Catchment, Storm | PreparedRainfallStorm, Losses, float, float, tuple[tuple[int, int, tuple[float, ...]], ...]
]:
    """One normalization boundary: source Decimal -> S1 payload -> pure S2 classes."""
    try:
        payload = to_s2_payload(model, conservative=conservative)
    except (ValueError, OverflowError) as exc:
        message = str(exc)
        error = RunInputError("unsupported", "unsupported_s2_profile", message)
        raise error from exc
    for index, value in enumerate(payload.areas_km2, start=1):
        _checked_positive(value, f"Subarea {index} area", "catchment")
    for index, command in enumerate(payload.controls):
        if command[0] in (1, 2, 5):
            if index == len(payload.controls) - 2 and command[0] == 5 and command[1] == 0.0:
                # The typed model admits only this terminal zero-length copy.
                # Never promote a positive Decimal rounded to zero: to_s2_payload
                # rejects such underflow before this boundary.
                continue
            _checked_positive(command[1], "Natural reach length", "catchment")
    _checked_positive(payload.timestep_hours, "Storm timestep", "storm")
    _checked_positive(payload.kc, "Routing kc", "parameters")
    _checked_positive(payload.m, "Routing exponent m", "parameters")
    if not math.isfinite(payload.initial_loss_mm) or not math.isfinite(payload.continuing_loss_mm_h):
        message = "Loss values cannot be represented at the finite float boundary"
        error = RunInputError("unsupported", "float_boundary", message, role="parameters")
        raise error
    if any(code not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 18, 19) for code, _ in payload.controls):
        message = "An uncharacterised control code reached the S2 input boundary"
        error = RunInputError("unsupported", "control_code", message, role="catchment")
        raise error
    translations = dict(payload.translations)
    formulas = dict(payload.formula_transfers)
    tables = dict(payload.table_transfers)
    profiles = iter(payload.reach_profiles)
    storages = {storage.identifier: storage for storage in model.catchment.storages}
    controls: list[Control] = []
    for index, ((code, length), step) in enumerate(zip(payload.controls, model.catchment.controls, strict=True)):
        reach_type, slope = next(profiles) if code in (1, 2, 5) else (ReachType.NATURAL, None)
        storage = storages[step.storage_id] if step.storage_id is not None else None
        controls.append(
            Control(
                cast("ControlCode", code),
                length,
                translations.get(index),
                reach_type,
                slope,
                storage,
                step.channel_io_type,
                formulas.get(index),
                channel_io_table=tables.get(index, ()),
                channel_io_id=step.channel_io_id,
                reuse_channel_io=step.reuse_channel_io,
                channel_io_reaches=step.channel_io_reaches,
            )
        )
    catchment = Catchment(
        tuple(controls),
        payload.areas_km2,
        payload.impervious_fractions,
        model.catchment.unprinted_outlet_node,
        _engineering_interstation_areas(model),
    )
    if payload.interval_depths_mm:
        storm: Storm | PreparedRainfallStorm = PreparedRainfallStorm(
            payload.timestep_hours, payload.calculation_increments, payload.interval_depths_mm, len(payload.areas_km2)
        )
    else:
        storm = _weighted_solver_storm(model.storm, payload)
    losses = Losses(payload.initial_loss_mm, payload.continuing_loss_mm_h, payload.runoff_coefficient)
    return catchment, storm, losses, payload.kc, payload.m, payload.prescribed_transfers


def _weighted_solver_storm(model: StormModel, payload: S2Payload) -> Storm:
    if not payload.areas_km2:
        # The typed DESIGN grammar binds prescribed-only events without rainfall.
        return Storm(payload.timestep_hours, payload.calculation_increments, (), ())
    try:
        total_weights = math.fsum(payload.percentages)
    except OverflowError as exc:
        message = "S2 storm requires a finite positive source pattern denominator"
        error = RunInputError("unsupported", "storm_precision", message, role="storm")
        raise error from exc
    if not math.isfinite(total_weights) or total_weights <= 0:
        message = "S2 storm requires a finite positive source pattern denominator"
        error = RunInputError("unsupported", "storm_precision", message, role="storm")
        raise error
    if payload.pattern_basis == "percent_of_depth" and (
        not Decimal("99.99") <= sum(model.percentages, Decimal(0)) <= Decimal("100.01")
        or not 99.99 <= total_weights <= 100.01
    ):
        message = "S2 requires percentages to total 100 within its 0.01 numerical tolerance"
        error = RunInputError("unsupported", "storm_precision", message, role="storm")
        raise error
    if payload.pattern_basis in ("relative_weights", "combined_preburst_percent"):
        # The original Decimal ratios, not the rounded absolute magnitudes,
        # establish the source storm. Equal subnormal floats may conceal
        # materially different source weights and fabricate a new event.
        source_total = sum(model.percentages, Decimal(0))
        for source, converted in zip(model.percentages, payload.percentages, strict=True):
            source_share = source / source_total
            converted_share = Decimal(converted / total_weights)
            if source_share > 0 and abs(converted_share / source_share - 1) > Decimal("1e-12"):
                message = "Relative storm weights lose their original proportions at the S2 float boundary"
                error = RunInputError("unsupported", "storm_precision", message, role="storm")
                raise error
    return Storm(
        payload.timestep_hours,
        payload.calculation_increments,
        payload.percentages,
        payload.depths_mm,
        payload.pattern_basis,
        payload.preburst_bins,
    )


def _engineering_interstation_areas(model: RunModel) -> tuple[InterstationRouting, ...]:
    boundaries = model.interstation_boundaries
    if not boundaries:
        return ()
    stops = (*boundaries, len(model.catchment.controls) - 1)
    try:
        memberships = interstation_membership(model.catchment, stops)
    except ValueError as exc:
        error = RunInputError("unsupported", "interstation_membership", str(exc), role="catchment")
        raise error from exc
    hours = float(model.storm.timestep_hours)
    volumes = tuple(
        math.fsum(map(float, observed.discharge_m3_s)) * hours * 3600 for observed in model.storm.observations
    )
    areas: list[InterstationRouting] = []
    for index, (stop, (sources, reaches, upstream), route, loss) in enumerate(
        zip(stops, memberships, model.parameters.routing, model.parameters.losses, strict=True)
    ):
        kc, exponent = float(route.kc), float(route.m)
        _checked_positive(kc, "Interstation kc", "parameters")
        _checked_positive(exponent, "Interstation exponent", "parameters")
        initial, continuing = float(loss.initial_loss_mm), float(loss.continuing)
        for source, value in ((loss.initial_loss_mm, initial), (loss.continuing, continuing)):
            if not math.isfinite(value) or (source != 0 and value == 0.0):
                message = "Interstation losses are outside the engineering float domain."
                error = RunInputError("unsupported", "float_boundary", message, role="parameters")
                raise error
        target = volumes[index] - math.fsum(volumes[i] for i in upstream) if volumes else None
        areas.append(InterstationRouting(stop, sources, reaches, kc, exponent, Losses(initial, continuing), target))
    return tuple(areas)


def prepare_model_gross_rainfall(model: RunModel) -> tuple[tuple[tuple[float, ...], ...], Losses]:
    """Use the existing typed source conversion and gross-bin arithmetic without routing."""
    if model.interstation_boundaries:
        message = "A single loss pair cannot represent interstation rainfall preparation."
        error = RunInputError("unsupported", "interstation_rainfall", message, role="parameters")
        raise error
    catchment, storm, losses, _kc, _m, _transfers = _validated_solver_inputs(model)
    return represented_storm_rainfalls(catchment, storm), losses


def prepare_run_model(model: RunModel) -> PreparedCatchment:
    """Resolve fixed S1 geometry and routing coefficients for in-memory event batches.

    A prepared catchment is immutable. Event rainfall, losses, routing and
    hydrograph state are never cached; supported event validation remains in
    run_model, including when a prepared catchment is supplied.
    """
    return prepare_routing_source(model).geometry


@dataclass(frozen=True, slots=True)
class PreparedRoutingSource:
    """One immutable source binding. Never store generated event state here."""

    model: RunModel
    geometry: PreparedCatchment
    transfers: tuple[tuple[int, int, tuple[float, ...]], ...]


def prepare_routing_source(model: RunModel) -> PreparedRoutingSource:
    """Normalise fixed model operands once per prepared transfer worker."""
    catchment, _storm, _losses, kc, m, transfers = _validated_solver_inputs(model)
    try:
        return PreparedRoutingSource(model, prepare_catchment(catchment, kc=kc, m=m), transfers)
    except (RoutingNumericalError, ArithmeticError) as exc:
        error = RunInputError("unsupported", "solver_numerical", str(exc))
        raise error from exc
    except (RoutingDomainError, ValueError) as exc:
        error = RunInputError("unsupported", "solver_domain", str(exc))
        raise error from exc


def run_model(
    model: RunModel,
    *,
    prepared: PreparedCatchment | None = None,
    reach_implementation: ReachImplementation = "reference",
) -> RunResult:
    """Execute only S1-validated, S2-supported models; no native engine or I/O.

    Unsupported configurations raise RunInputError *before* calculation.
    Printed identities follow S1 control order; no native output associations,
    print-time offsets or hidden routing conventions are guessed.
    """
    catchment, storm, losses, kc, m, transfers = _validated_solver_inputs(model)
    if prepared is not None and (prepared.catchment != catchment or prepared.kc != kc or prepared.m != m):
        error = RunInputError("invalid", "prepared_mismatch", "Prepared geometry or routing parameters differ")
        raise error
    storages: list[FixedStorageResult] = []

    def route_storage(storage: Storage, incoming: tuple[float, ...], position: int) -> tuple[float, ...]:
        if storage.kind == "parametric" and storage.ks is not None and storage.ms is not None:
            # The S2 boundary admits only bounded no-deficit parametric profiles.
            coefficient = float(storage.ks)
            exponent = float(storage.ms)
            outgoing = route_reach(
                incoming,
                coefficient_k=coefficient,
                exponent_m=exponent,
                time_step_hours=storm.timestep_hours,
                implementation=reach_implementation,
            )
            volumes = tuple(storage_volume(q, coefficient_k=coefficient, exponent_m=exponent) for q in outgoing)
            result = FixedStorageResult(position, incoming, outgoing, volumes)
        else:
            result = route_tabulated_free_weir(storage, incoming, model.storm.timestep_hours, position)
        storages.append(result)
        return result.outflow

    try:
        prepared = prepare_catchment(catchment, kc=kc, m=m) if prepared is None else prepared
        numerical = calculate_prepared_storm(
            prepared,
            storm,
            losses=losses,
            route_storage=route_storage if model.catchment.storages else None,
            reach_implementation=reach_implementation,
            prescribed_transfers=transfers,
        )
        if isinstance(numerical, ConservativeStormResult):
            _require_conservative_system_balance(numerical)
    except (RoutingNumericalError, ArithmeticError, CmdBoundaryError, UnsupportedNumericPath) as exc:
        error = RunInputError("unsupported", "solver_numerical", str(exc))
        raise error from exc
    except (RoutingDomainError, ValueError) as exc:
        error = RunInputError("unsupported", "solver_domain", str(exc))
        raise error from exc
    return replace(_bind_result(model, numerical), storages=tuple(storages))


def _require_conservative_system_balance(numerical: ConservativeStormResult) -> None:
    """Check actual flux and storage at the physical terminal, not sampled outlet Q."""
    terminal = numerical.unprinted_outlet_interval_volumes_m3
    if terminal is None:
        terminal = numerical.outlet_interval_volumes_m3[-1]
    balances = (
        *numerical.reach_balances,
        *numerical.translation_balances,
        *(storage.continuity for storage in numerical.fixed_storage_balances),
    )
    source_volume = math.fsum(
        (left / 2 + right / 2) * 3600 * numerical.dt_hours
        for series in numerical.source_hydrographs_m3_s
        for left, right in pairwise(series)
    )
    if numerical.channel_transfer_balances:
        external_volume = math.fsum(
            value
            for balance in numerical.channel_transfer_balances
            if balance.external_sign == 1
            for value in balance.transfer_volume_m3
        )
        source_volume = math.fsum((source_volume, external_volume))
        for index, outgoing in enumerate(terminal):
            rainfall = math.fsum(
                (series[index] / 2 + series[index + 1] / 2) * 3600 * numerical.dt_hours
                for series in numerical.source_hydrographs_m3_s
            )
            external = math.fsum(
                balance.external_sign * balance.transfer_volume_m3[index]
                for balance in numerical.channel_transfer_balances
            )
            diverted = math.fsum(
                balance.diverted_storage_change_m3[index]
                for balance in numerical.channel_transfer_balances
                if balance.diverted_storage_change_m3
            )
            incoming = math.fsum((rainfall, external))
            reach_changes = tuple(reach.storage_m3[index + 1] - reach.storage_m3[index] for reach in balances)
            change = math.fsum(reach_changes)
            interval_residual = math.fsum((incoming, -outgoing, -change, -diverted))
            # Compose the existing local continuity budgets. Large opposite
            # storage changes can cancel while each reach remains at its
            # independently enforced relative precision; net system flow
            # alone is not a sound interval error scale.
            scale = math.fsum(
                (
                    max(abs(incoming), outgoing, abs(change), abs(diverted), 1e-12),
                    *(
                        max(abs(delta), reach.inflow_volume_m3[index], reach.outflow_volume_m3[index], 1e-12)
                        for reach, delta in zip(balances, reach_changes, strict=True)
                    ),
                    *(
                        max(
                            balance.upstream_volume_m3[index],
                            balance.downstream_volume_m3[index],
                            balance.transfer_volume_m3[index],
                            1e-12,
                        )
                        for balance in numerical.channel_transfer_balances
                    ),
                )
            )
            if not math.isfinite(interval_residual) or abs(interval_residual) > 1e-9 * scale:
                message = "Conservative whole-system source-interval flux/storage continuity exceeds the tolerance."
                raise RoutingNumericalError(message)
    storage_change = math.fsum(reach.storage_m3[-1] - reach.storage_m3[0] for reach in balances)
    withdrawn = math.fsum(
        value
        for balance in numerical.channel_transfer_balances
        if balance.external_sign == -1
        for value in balance.transfer_volume_m3
    )
    retained = math.fsum(
        value for balance in numerical.channel_transfer_balances for value in balance.diverted_storage_change_m3
    )
    residual = math.fsum((source_volume, -math.fsum(terminal), -storage_change, -withdrawn, -retained))
    if not math.isfinite(residual) or abs(residual) > 1e-9 * source_volume:
        message = "Conservative whole-system flux/storage continuity exceeds the relative tolerance."
        raise RoutingNumericalError(message)


def _check_adaptive_mode(adaptive: bool | Literal["flux-shape"]) -> None:
    if not isinstance(adaptive, bool) and adaptive != "flux-shape":
        message = "Adaptive routing requires a Boolean or 'flux-shape'."
        error = RunInputError("invalid", "routing_profile", message)
        raise error


def run_conservative_model(
    model: RunModel,
    *,
    routing_substeps: int | None,
    prepared: PreparedCatchment | None = None,
    adaptive: bool | Literal["flux-shape"] = False,
    reach_implementation: ReachImplementation = "reference",
) -> RunResult:
    """Explicit candidate routing on a declared subgrid, retaining source and print identities.

    This API does not change persisted engineering-v1 or CMD engine selections.
    The returned numerical diagnostics contain actual interval volumes and storage.
    Use ``adaptive=True`` for v1 or ``adaptive="flux-shape"`` for v2.
    """
    _check_adaptive_mode(adaptive)
    if bool(adaptive) == (routing_substeps is not None):
        error = RunInputError("invalid", "routing_profile", "Select either fixed substeps or adaptive routing")
        raise error
    if routing_substeps is not None and reach_implementation != "reference":
        error = RunInputError(
            "invalid", "unused_reach_implementation", "Fixed conservative routing requires reference reaches"
        )
        raise error
    catchment, storm, losses, kc, m, transfers = _validated_solver_inputs(model, conservative=True)
    if prepared is not None and (prepared.catchment != catchment or prepared.kc != kc or prepared.m != m):
        error = RunInputError("invalid", "prepared_mismatch", "Prepared geometry or routing parameters differ")
        raise error
    try:
        if prepared is None:
            prepared = prepare_catchment(catchment, kc=kc, m=m)
        numerical: ConservativeStormResult
        if routing_substeps is None:
            numerical = calculate_prepared_adaptive_storm(
                prepared,
                storm,
                flux_shape=adaptive == "flux-shape",
                losses=losses,
                reach_implementation=reach_implementation,
                prescribed_transfers=transfers,
            )
        else:
            numerical = calculate_prepared_conservative_storm(
                prepared, storm, losses=losses, routing_substeps=routing_substeps, prescribed_transfers=transfers
            )
        _require_conservative_system_balance(numerical)
    except (RoutingNumericalError, ArithmeticError) as exc:
        error = RunInputError("unsupported", "solver_numerical", str(exc))
        raise error from exc
    except (RoutingDomainError, ValueError) as exc:
        error = RunInputError("unsupported", "solver_domain", str(exc))
        raise error from exc
    return _bind_result(model, numerical)


def _generated_transfers(
    model: RunModel,
    prepared: PreparedCatchment,
    storm: PreparedRainfallStorm,
    timestep_min: int | None,
    transfer_source: PreparedRoutingSource | None,
) -> tuple[tuple[int, int, tuple[float, ...]], ...]:
    """Keep the fixed external series on its exact original clock for every draw."""
    transfers: tuple[tuple[int, int, tuple[float, ...]], ...] = ()
    if transfer_source is not None:
        if transfer_source.model is not model or transfer_source.geometry is not prepared:
            message = "Generated transfer geometry differs from the source"
            error = RunInputError("invalid", "prepared_geometry", message)
            raise error
        transfers = transfer_source.transfers
        if model.storm.prescribed_hydrographs and (
            type(timestep_min) is not int
            or Fraction(model.storm.timestep_hours) * 60 != timestep_min
            or storm.timestep_hours != timestep_min / 60
            or any(item.finish_increment > storm.calculation_increments for item in model.storm.prescribed_hydrographs)
        ):
            message = "Generated storm must retain the complete prescribed series on its exact source grid"
            error = RunInputError("invalid", "prescribed_transfer_grid", message)
            raise error
    elif any(step.code in (9, 19) for step in model.catchment.controls):
        message = "Generated routing requires a verified channel transfer source"
        error = RunInputError("unsupported", "prepared_network", message)
        raise error
    return transfers


def run_prepared_rainfall(
    model: RunModel,
    prepared: PreparedCatchment,
    storm: PreparedRainfallStorm,
    losses: Losses,
    *,
    timestep_min: int | None = None,
    transfer_source: PreparedRoutingSource | None = None,
    routing_substeps: int | None = None,
    adaptive: bool | Literal["flux-shape"] = False,
    reach_implementation: ReachImplementation = "reference",
) -> RunResult:
    """Route admitted direct forcing against its verified prepared source geometry.

    The project-event boundary verifies the model identity and supported source
    subset before constructing the prepared catchment. Do not rebuild an STM
    or revalidate the original supplied storm for each generated event.
    A declared subdivision selects the explicit conservative candidate;
    the historical default remains engineering-v1. Adaptive routing accepts
    ``True`` for v1 or ``"flux-shape"`` for v2.
    """
    _check_adaptive_mode(adaptive)
    if adaptive and routing_substeps is not None:
        error = RunInputError("invalid", "routing_profile", "Select either fixed substeps or adaptive routing")
        raise error
    if routing_substeps is not None and reach_implementation != "reference":
        error = RunInputError(
            "invalid", "unused_reach_implementation", "Fixed conservative routing requires reference reaches"
        )
        raise error
    transfers = _generated_transfers(model, prepared, storm, timestep_min, transfer_source)
    try:
        numerical: StormResult
        if adaptive:
            adaptive_result = calculate_prepared_adaptive_storm(
                prepared,
                storm,
                flux_shape=adaptive == "flux-shape",
                losses=losses,
                prescribed_transfers=transfers,
                reach_implementation=reach_implementation,
            )
            _require_conservative_system_balance(adaptive_result)
            numerical = adaptive_result
        elif routing_substeps is None:
            numerical = calculate_prepared_storm(
                prepared,
                storm,
                losses=losses,
                prescribed_transfers=transfers,
                reach_implementation=reach_implementation,
            )
            if isinstance(numerical, ConservativeStormResult):
                _require_conservative_system_balance(numerical)
        else:
            conservative = calculate_prepared_conservative_storm(
                prepared, storm, losses=losses, prescribed_transfers=transfers, routing_substeps=routing_substeps
            )
            _require_conservative_system_balance(conservative)
            numerical = conservative
    except (RoutingNumericalError, ArithmeticError) as exc:
        error = RunInputError("unsupported", "solver_numerical", str(exc))
        raise error from exc
    except (RoutingDomainError, ValueError) as exc:
        error = RunInputError("unsupported", "solver_domain", str(exc))
        raise error from exc
    return _bind_result(model, numerical)


def _bind_result(model: RunModel, numerical: StormResult) -> RunResult:
    """Share output validation and original print identities across both inputs."""
    terminal = numerical.unprinted_outlet_m3_s
    if any(
        not math.isfinite(value) or value < 0
        for series in (
            *numerical.outlets_m3_s,
            *numerical.rainfall_excess_mm,
            *numerical.source_hydrographs_m3_s,
            terminal or (),
        )
        for value in series
    ):
        message = "Solver produced non-finite or negative discharge or rainfall excess"
        error = RunInputError("unsupported", "nonfinite_result", message)
        raise error
    if len(numerical.outlets_m3_s) != len(model.catchment.print_locations):
        message = "Solver output count differs from the explicit ordered S1 print locations"
        error = RunInputError("invalid", "print_count", message, role="catchment")
        raise error
    if model.catchment.unprinted_outlet_node is not None:
        horizon = (
            len(numerical.source_hydrographs_m3_s[0])
            if numerical.source_hydrographs_m3_s
            else model.storm.calculation_increments + 1
        )
        if terminal is None or len(terminal) != horizon:
            message = "Solver did not retain the complete unprinted physical outlet"
            error = RunInputError("invalid", "outlet_horizon", message, role="catchment")
            raise error
    prints = tuple(
        PrintedHydrograph(location.identifier, location.label, values)
        for location, values in zip(model.catchment.print_locations, numerical.outlets_m3_s, strict=True)
    )
    storages = ()
    if isinstance(numerical, ConservativeStormResult):
        storages = tuple(
            FixedStorageResult(
                item.control_index_one_based, item.inflow_m3_s, item.outflow_m3_s, item.continuity.storage_m3
            )
            for item in numerical.fixed_storage_balances
        )
    profile = numerical.routing_method if isinstance(numerical, ConservativeStormResult) else "engineering-v1"
    return RunResult(
        prints,
        numerical,
        storages=storages,
        warnings=formula_transfer_warnings(model.catchment, "python", profile),
    )


def assess_recorded_print(result: RunResult, native_discharge_tokens: Sequence[str], *, print_id: str) -> PrintedParity:
    """Reuse S2's all-ordinate comparator for an *explicitly identified* print.

    The caller must independently establish native column identity, phase,
    timestamps and source fingerprints. A comparison is not parity acceptance.
    """
    matching = tuple(item for item in result.prints if item.print_id == print_id)
    if len(matching) != 1:
        message = f"The print_id {print_id!r} does not uniquely identify a calculated outlet"
        error = RunInputError("invalid", "print_identity", message, role="catchment")
        raise error
    return assess_printed_parity(
        matching[0].discharge_m3_s, native_discharge_tokens, dt_hours=result.numerical.dt_hours
    )


def write_result_json(path: Path, result: RunResult) -> None:
    """Write one report with exclusive-create semantics (never clobber)."""
    write_new(path, result.to_json().encode("utf-8"))


def write_result_csv(path: Path, result: RunResult) -> None:
    """Write one CSV with exclusive-create semantics (never clobber)."""
    write_new(path, result.to_csv().encode("utf-8"))
