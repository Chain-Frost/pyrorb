"""Project saved single-event discharge peaks onto explicitly selected GIS features."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Literal, Never, TypedDict

from ._hydrograph import first_peak_index
from ._json import decode_json, require_list, require_object
from .engine_execution import create_engine_outcome_base
from .engine_types import EngineSelection, ResultStatus
from .preparation_profile import model_clock_hours
from .project_json import LegacyRunFiles, load_project, read_bounded_source_bytes

if TYPE_CHECKING:
    from collections.abc import Sequence
    from decimal import Decimal
    from pathlib import Path

    from .engine_execution import SelectionSource
    from .engine_types import EngineOutcome

SpatialRole = Literal["reaches", "centroids", "confluences", "basins"]
_ROLES = ("reaches", "centroids", "confluences", "basins")


@dataclass(frozen=True, slots=True)
class SpatialBinding:
    """Associate a stable saved print ID with one exact feature ID in a named GIS layer."""

    role: SpatialRole
    feature_id: str
    series_id: str

    def __post_init__(self) -> None:
        if self.role not in _ROLES:
            _fail(f"Unknown spatial role: {self.role!r}")
        _text(self.feature_id, "Feature ID")
        _text(self.series_id, "Series ID")


class SpatialResultRow(TypedDict):
    role: SpatialRole
    feature_id: str
    series_id: str
    peak_m3s: float
    peak_time_hours: float | None


class SpatialSelection(TypedDict):
    engine: str
    numerical_profile: str


class SpatialProvenance(TypedDict):
    result_sha256: str
    project_sha256: str
    effective_model_sha256: str
    source_file_hashes: list[list[str]]
    implementation_revision: str | None
    package_version: str | None
    verified_wheel_sha256: str | None
    native_executable_sha256: str | None
    native_observed_version: str | None
    native_output_sha256: str | None
    native_clock_convention: str | None
    native_parity_status: Literal["not_assessed"]
    numerical_acceptance: Literal["unassessed"]


class SpatialResults(TypedDict):
    """Versioned JSON-ready exchange. The top-level model hash is the exact CATG byte hash."""

    schema: Literal["pyrorb.spatial.v1"]
    model_sha256: str
    project_id: str
    event_id: str
    status: Literal["computed_unvalidated"]
    stored_selection: SpatialSelection
    effective_selection: SpatialSelection
    selection_source: SelectionSource
    rainfall_profile: str
    effective_inputs: dict[str, str | int]
    warnings: list[dict[str, object]]
    provenance: SpatialProvenance
    rows: list[SpatialResultRow]


def _fail(message: str) -> Never:
    raise ValueError(message)


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _fail(f"{label} must be a nonempty string")
    return value


def _optional_text(value: object, label: str) -> str | None:
    return None if value is None else _text(value, label)


def _optional_hash(value: object, label: str) -> str | None:
    digest = _optional_text(value, label)
    if digest is not None and re.fullmatch(r"[a-f0-9]{64}", digest) is None:
        _fail(f"{label} must be a lowercase SHA-256 digest")
    return digest


def _read_result(path: Path) -> tuple[dict[str, object], str]:
    data = read_bounded_source_bytes(path)
    try:
        record = require_object(decode_json(data.decode("utf-8-sig"), ValueError, finite_floats=True), "Result")
    except (ValueError, RecursionError) as exc:
        message = f"Malformed single-project result JSON: {exc}"
        raise ValueError(message) from exc
    return record, hashlib.sha256(data).hexdigest()


def _selection(record: dict[str, object], field: str) -> EngineSelection:
    value = require_object(record.get(field), field)
    if value.keys() != {"engine", "numerical_profile"}:
        _fail(f"Invalid {field} fields")
    return EngineSelection.for_engine(_text(value["engine"], field), _text(value["numerical_profile"], field))


def _selection_source(record: dict[str, object]) -> SelectionSource:
    value = record.get("selection_source")
    if value == "project":
        return "project"
    if value == "api_override":
        return "api_override"
    if value == "cli_override":
        return "cli_override"
    _fail("Invalid saved selection source")


def _validate_result_identity(record: dict[str, object], base: EngineOutcome, stored: EngineSelection) -> None:
    expected = {
        "project_id": base.project_id,
        "event_id": base.event_id,
        "project_sha256": base.project_sha256,
        "model_sha256": base.model_sha256,
        "source_file_hashes": [list(pair) for pair in base.source_file_hashes],
        "rainfall_profile": base.rainfall_profile,
        "requested_print_ids": list(base.requested_print_ids),
    }
    for key, value in expected.items():
        if record.get(key) != value:
            _fail(f"Saved result {key} does not match the project")
    controls = require_list(record.get("control_order"), "Control order")
    if controls != list(base.control_order) or any(type(control) not in (int, str) for control in controls):
        _fail("Saved result control order does not match the project")
    if stored != base.stored_selection or (base.selection_source == "project" and base.effective_selection != stored):
        _fail("Saved engine selections do not match the project or recorded override source")


def _settings(record: dict[str, object], base: EngineOutcome) -> dict[str, str | int]:
    settings: dict[str, str | int] = {}
    for key, value in require_object(record.get("effective_inputs"), "Effective inputs").items():
        if not isinstance(value, (int, str)) or isinstance(value, bool):
            _fail(f"Invalid saved effective input {key!r}")
        settings[key] = value
    if any(settings.get(key) != value for key, value in base.effective_inputs.items()):
        _fail("Saved effective inputs do not match the project and selected profile")
    return settings


def _number(value: object, label: str) -> float:
    if not isinstance(value, (float, int)) or isinstance(value, bool):
        _fail(f"{label} must be a finite nonnegative number")
    try:
        number = float(value)
    except OverflowError:
        _fail(f"{label} must be a finite nonnegative number")
    if not math.isfinite(number) or number < 0:
        _fail(f"{label} must be a finite nonnegative number")
    return number


def _clock(record: dict[str, object], step: Decimal, count: int, selection: EngineSelection) -> tuple[float, ...]:
    tokens = tuple(_text(value, "Clock sample") for value in require_list(record.get("physical_time_hours"), "Clock"))
    if len(tokens) != count or (selection.engine != "rorb-cmd" and tokens != model_clock_hours(step, count)):
        _fail("Saved physical clock does not match the complete project horizon")
    # Native elapsed clocks retain their recorded profile-specific samples.
    hours = tuple(_number(float(token), "Clock sample") for token in tokens)
    if any(start >= end for start, end in pairwise(hours)):
        _fail("Saved physical clock must be strictly increasing")
    return hours


def _peaks(record: dict[str, object], hours: tuple[float, ...]) -> dict[str, tuple[float, float | None]]:
    peaks: dict[str, tuple[float, float | None]] = {}
    for raw in require_list(record.get("hydrographs"), "Hydrographs"):
        graph = require_object(raw, "Hydrograph")
        series = _text(graph.get("print_id"), "Print ID")
        if series in peaks or graph.get("units") != "m3/s":
            _fail(f"Duplicate hydrograph ID or invalid discharge units: {series}")
        label = f"Discharge for {series}"
        values = tuple(_number(value, label) for value in require_list(graph.get("discharge_m3_s"), label))
        if not values or len(values) != len(hours):
            _fail(f"Incomplete discharge horizon for {series}")
        peak = max(values)
        index = first_peak_index(values, peak)
        peaks[series] = (peak, None if index is None else hours[index])
    return peaks


def _rows(
    bindings: Sequence[SpatialBinding], peaks: dict[str, tuple[float, float | None]], print_ids: tuple[str, ...]
) -> list[SpatialResultRow]:
    if not bindings:
        _fail("Supply at least one explicit spatial binding")
    if not peaks.keys() >= set(print_ids):
        _fail("Saved result is missing requested computed print series")
    seen: set[tuple[SpatialRole, str]] = set()
    rows: list[SpatialResultRow] = []
    for binding in bindings:
        key = (binding.role, binding.feature_id)
        if key in seen:
            _fail(f"Duplicate GIS feature binding: {key}")
        if binding.series_id not in print_ids:
            _fail(f"Unknown computed print ID: {binding.series_id}")
        peak, time = peaks[binding.series_id]
        rows.append(
            {
                "role": binding.role,
                "feature_id": binding.feature_id,
                "series_id": binding.series_id,
                "peak_m3s": peak,
                "peak_time_hours": time,
            }
        )
        seen.add(key)
    return rows


def _warnings(record: dict[str, object], selection: EngineSelection, control_count: int) -> list[dict[str, object]]:
    warnings: list[dict[str, object]] = []
    for raw in require_list(record.get("warnings", []), "Warnings"):
        warning = require_object(raw, "Warning")
        if warning.keys() != {
            "code",
            "message",
            "evidence_id",
            "action",
            "control_indices_one_based",
            "engine",
            "numerical_profile",
        }:
            _fail("Invalid saved warning fields")
        for key in ("code", "message", "evidence_id", "action"):
            _text(warning.get(key), f"Warning {key}")
        controls = require_list(warning.get("control_indices_one_based"), "Warning control indices")
        if any(type(index) is not int or not 1 <= index <= control_count for index in controls):
            _fail("Invalid saved warning control indices")
        if warning.get("engine") != selection.engine or warning.get("numerical_profile") != selection.numerical_profile:
            _fail("Saved warning does not match the effective engine and profile")
        warnings.append(warning)
    return warnings


def _provenance(record: dict[str, object], result_hash: str, base: EngineOutcome) -> SpatialProvenance:
    if record.get("native_parity_status") != "not_assessed" or record.get("numerical_acceptance") != "unassessed":
        _fail("Unexpected qualification status in the saved result")
    return {
        "result_sha256": result_hash,
        "project_sha256": base.project_sha256,
        "effective_model_sha256": base.model_sha256,
        "source_file_hashes": [list(pair) for pair in base.source_file_hashes],
        "implementation_revision": _optional_text(record.get("implementation_revision"), "Implementation revision"),
        "package_version": _optional_text(record.get("package_version"), "Package version"),
        "verified_wheel_sha256": _optional_hash(record.get("verified_wheel_sha256"), "Verified wheel hash"),
        "native_executable_sha256": _optional_hash(record.get("native_executable_sha256"), "Native executable hash"),
        "native_observed_version": _optional_text(record.get("native_observed_version"), "Native observed version"),
        "native_output_sha256": _optional_hash(record.get("native_output_sha256"), "Native output hash"),
        "native_clock_convention": _optional_text(record.get("native_clock_convention"), "Native clock convention"),
        "native_parity_status": "not_assessed",
        "numerical_acceptance": "unassessed",
    }


def project_spatial_results(
    project_path: Path, result_path: Path, bindings: Sequence[SpatialBinding]
) -> SpatialResults:
    """Validate a saved result against its CATG-backed project and project explicitly bound peaks.

    The first occurrence of a nonzero peak uses the saved physical clock in hours.
    A zero discharge peak has no defined peak time. The source files are read-only.
    """
    loaded = load_project(project_path)
    source = loaded.project.model_source
    if not isinstance(source, LegacyRunFiles) or loaded.original_run is None:
        _fail("Spatial results require a CATG-backed project")
    if loaded.run.catchment != loaded.original_run.catchment:
        _fail("Effective catchment differs from the hash-verified CATG")
    record, result_hash = _read_result(result_path)
    status = ResultStatus.COMPUTED_UNVALIDATED
    if "format" in record or record.get("status") != status or record.get("calculation_status", status) != status:
        _fail("Expected one successful saved single-project result (computed_unvalidated)")
    if record.get("diagnostics") != []:
        _fail("Expected a successful saved result without failure diagnostics")
    stored = _selection(record, "stored_selection")
    effective = _selection(record, "effective_selection")
    origin = _selection_source(record)
    base = create_engine_outcome_base(loaded, effective, origin)
    _validate_result_identity(record, base, stored)
    settings = _settings(record, base)
    storm = loaded.run.storm
    peaks = _peaks(record, _clock(record, storm.timestep_hours, storm.calculation_increments + 1, effective))
    return {
        "schema": "pyrorb.spatial.v1",
        "model_sha256": source.catchment.sha256,
        "project_id": base.project_id,
        "event_id": base.event_id,
        "status": "computed_unvalidated",
        "stored_selection": {"engine": str(stored.engine), "numerical_profile": stored.numerical_profile},
        "effective_selection": {"engine": str(effective.engine), "numerical_profile": effective.numerical_profile},
        "selection_source": origin,
        "rainfall_profile": base.rainfall_profile,
        "effective_inputs": settings,
        "warnings": _warnings(record, effective, len(base.control_order)),
        "provenance": _provenance(record, result_hash, base),
        "rows": _rows(bindings, peaks, base.requested_print_ids),
    }
