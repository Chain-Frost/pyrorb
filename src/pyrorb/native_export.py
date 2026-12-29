"""Portable, relocatable RORB CMD V2 project export; no native process is launched.

The package layer consumes resolved immutable events. Import/editing and the
effective-event contract belong to the project owners; graphical CATG rendering
belongs to PyRomb. Source-exact unchanged CATG is usable before that writer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any, Literal, cast

from ryan_hydrology.bom_ifd import parse_bom_ifd_csv

from .arr_import import parse_arr_txt
from .arr_patterns import parse_pattern_csv
from .integration import parse_run_bytes
from .project_json import (
    MAX_SOURCE_BYTES,
    LegacyRunFiles,
    LoadedProject,
    SourceFile,
    load_project,
    project_to_dict,
    validate_project_relative_path,
)
from .rorb_codec import (
    FormatProblem,
    parse_catg,
    parse_cmd_par,
    serialize_cmd_par,
    serialize_design_stm,
)
from .rorb_model import PatternBasis, RunModel, StormModel, to_json

if TYPE_CHECKING:
    from .rorb_ge_authoring import GeDrawing

_EVENT_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}\Z")
_PROJECT_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
_TARGET_PROFILE = "cmd-6.44"


class NativeExportError(ValueError):
    """An unsupported or unsafe native export, never a native-execution verdict."""


@dataclass(frozen=True, slots=True)
class NativeCmdExportTarget:
    """Explicit CMD dialect/profile, not a choice of Python execution engine."""

    profile: str
    native_version: str = "6.44"

    def __post_init__(self) -> None:
        if self.profile != _TARGET_PROFILE or self.native_version != "6.44":
            message = "Portable native export currently supports only RORB CMD 6.44 / cmd-6.44"
            raise NativeExportError(message)


@dataclass(frozen=True, slots=True)
class NativeExportEvent:
    """Already-resolved effective event; the caller owns deriving its overrides."""

    event_id: str
    run: RunModel
    catchment_drawing: GeDrawing | None = None

    def __post_init__(self) -> None:
        if _EVENT_ID.fullmatch(self.event_id) is None:
            message = "Native export event IDs must be unique stable ASCII identifiers"
            raise NativeExportError(message)


@dataclass(frozen=True, slots=True)
class NativeExportReceipt:
    """A published input package; execution and numerical equivalence are not assessed."""

    destination: Path
    manifest_sha256: str
    event_ids: tuple[str, ...]
    target_profile: str
    native_execution: str = "not_run"
    numerical_equivalence: str = "not_assessed"

    def to_json(self) -> str:
        return (
            json.dumps(
                {
                    "destination": str(self.destination),
                    "manifest_sha256": self.manifest_sha256,
                    "event_ids": list(self.event_ids),
                    "target_profile": self.target_profile,
                    "native_execution": self.native_execution,
                    "numerical_equivalence": self.numerical_equivalence,
                },
                sort_keys=True,
                indent=2,
            )
            + "\n"
        )


@dataclass(frozen=True, slots=True)
class _OriginalInputs:
    files: LegacyRunFiles
    parameters: bytes
    catchment: bytes
    storm: bytes
    run: RunModel


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pinned(directory: Path, source: SourceFile) -> bytes:
    """Recheck containment, size and hash at copy time, not only at project-load time."""
    try:
        base = directory.resolve(strict=True)
        selected = (directory / source.path).resolve(strict=True)
        if not selected.is_relative_to(base) or not selected.is_file():
            message = f"Native export source escapes the project or is not a file: {source.path}"
            raise NativeExportError(message)
        size = selected.stat().st_size
        if size > MAX_SOURCE_BYTES:
            message = f"Native export source exceeds size limit: {source.path}"
            raise NativeExportError(message)
        payload = selected.read_bytes()
    except OSError as exc:
        message = f"Native export cannot read source: {source.path}"
        raise NativeExportError(message) from exc
    if len(payload) > MAX_SOURCE_BYTES or _sha256(payload) != source.sha256:
        message = f"Native export source changed or failed SHA-256: {source.path}"
        raise NativeExportError(message)
    return payload


def _original_inputs(loaded: LoadedProject, project_path: Path) -> _OriginalInputs:
    files = loaded.project.model_source
    if not isinstance(files, LegacyRunFiles) or loaded.project.rainfall_profile != "legacy-rorb":
        message = "CMD package export requires hash-pinned CMD PAR, graphical CATG and DESIGN STM sources"
        raise NativeExportError(message)
    if any(asset.role != "reference" for asset in loaded.project.assets):
        message = "Native export cannot package unresolved rainfall, temporal-pattern or curve assets"
        raise NativeExportError(message)
    if loaded.catchment_source_dialect in ("rorb_ge_652", "rorb_ge_645_ff"):
        profile = "6.52" if loaded.catchment_source_dialect == "rorb_ge_652" else "6.45 F F"
        message = f"Native CMD 6.44 export of GE {profile} CATG sources has not been qualified"
        raise NativeExportError(message)
    directory = project_path.absolute().parent
    parameters = _read_pinned(directory, files.parameters)
    catchment = _read_pinned(directory, files.catchment)
    storm = _read_pinned(directory, files.storm)
    try:
        run = parse_run_bytes(parameters, catchment, storm).model
    except (FormatProblem, TypeError, ValueError) as exc:
        message = f"Native CMD sources are not the characterised three-file model: {exc}"
        raise NativeExportError(message) from exc
    if run.storm.observed_hydrograph is not None or run.interstation_boundary is not None:
        message = "Generated native package export does not support fractional gauging controls"
        raise NativeExportError(message)
    if run.catchment.storages:
        message = "Native special-storage package export has not been qualified"
        raise NativeExportError(message)
    return _OriginalInputs(files, parameters, catchment, storm, run)


def _events(loaded: LoadedProject, events: tuple[NativeExportEvent, ...] | None) -> tuple[NativeExportEvent, ...]:
    selected = (NativeExportEvent("default", loaded.run),) if events is None else events
    if not selected:
        message = "Native export requires at least one selected event"
        raise NativeExportError(message)
    names: set[str] = set()
    for event in selected:
        folded = event.event_id.casefold()
        if folded in names:
            message = f"Duplicate native export event ID: {event.event_id}"
            raise NativeExportError(message)
        names.add(folded)
    return selected


def _written(root: Path, relative: Path, data: bytes) -> dict[str, Any]:
    file_path = root / relative
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("xb") as stream:
        stream.write(data)
    return {"path": relative.as_posix(), "sha256": _sha256(data), "bytes": len(data)}


def _role_record(
    source: SourceFile, original: bytes, output: dict[str, Any], data: bytes, *, mode: str
) -> dict[str, Any]:
    return {
        "original": {"path": source.path, "sha256": source.sha256, "bytes": len(original)},
        "exported": output,
        "mode": mode,
        "source_bytes_equal": data == original,
    }


def _reparse_staged(parameters: Path, catchment: Path, storm: Path, intended: RunModel) -> None:
    """Prove the actual staged PAR/CATG/STM recover the selected effective model."""
    try:
        recovered = parse_run_bytes(parameters.read_bytes(), catchment.read_bytes(), storm.read_bytes()).model
    except (OSError, FormatProblem, TypeError, ValueError) as exc:
        message = f"Emitted CMD inputs do not reparse: {exc}"
        raise NativeExportError(message) from exc
    if recovered != intended:
        message = "Emitted native files do not recover the selected effective model; export aborted"
        raise NativeExportError(message)


def _edited_catg(event: NativeExportEvent) -> bytes:
    """Use only #139's reviewed PyRomb adapter for edited graphical inputs."""
    drawing = event.catchment_drawing
    if drawing is None:
        message = (
            f"Event {event.event_id}: edited CATG needs an explicit verified GeDrawing "
            "for #139's PyRomb writer; unchanged CATG may be copied without one"
        )
        raise NativeExportError(message)
    from . import rorb_codec  # noqa: PLC0415 -- changed-input-only writer dependency

    if not hasattr(rorb_codec, "CatgWriterLossError"):
        message = "Edited CATG requires the reviewed #139 PyRomb adapter; no local CATG renderer is permitted"
        raise NativeExportError(message)
    from .rorb_ge_authoring import serialize_catg_with_drawing  # noqa: PLC0415 -- lazy pinned writer adapter

    try:
        result = serialize_catg_with_drawing(event.run.catchment, drawing)
        if parse_catg(result).model != event.run.catchment:
            message = "PyRomb export lost CATG computational ordering, lengths or print identity"
            raise NativeExportError(message)
    except (FormatProblem, ValueError) as exc:
        message = f"Event {event.event_id}: PyRomb cannot represent edited CATG: {exc}"
        raise NativeExportError(message) from exc
    return result


def _event_catchment(event: NativeExportEvent, source: _OriginalInputs) -> bytes:
    changed = event.run.catchment != source.run.catchment
    if event.catchment_drawing is not None and not changed:
        message = f"Event {event.event_id}: a catchment drawing was supplied without a CATG edit"
        raise NativeExportError(message)
    return _edited_catg(event) if changed else source.catchment


def _event_storm(event: NativeExportEvent, source: _OriginalInputs) -> bytes:
    model = event.run
    if model.storm.interval_depths_mm:
        message = "Native CMD package export has no qualified direct interval-depth DESIGN STM profile"
        raise NativeExportError(message)
    if model.storm == source.run.storm:
        return source.storm
    try:
        areas = tuple(area.area_km2 for area in model.catchment.subareas)
        return serialize_design_stm(model.storm, subarea_areas_km2=areas)
    except (NotImplementedError, TypeError, ValueError) as exc:
        message = f"Event {event.event_id}: effective DESIGN storm cannot be written: {exc}"
        raise NativeExportError(message) from exc


def _event_parameters(event: NativeExportEvent, cat_name: str, storm_name: str) -> tuple[bytes, RunModel]:
    model = event.run
    try:
        parameters = replace(model.parameters, catchment_reference=cat_name, storm_reference=storm_name)
        return serialize_cmd_par(parameters), RunModel(parameters, model.catchment, model.storm)
    except (NotImplementedError, TypeError, ValueError) as exc:
        message = f"Event {event.event_id}: effective CMD settings cannot be written: {exc}"
        raise NativeExportError(message) from exc


def _stage_event(root: Path, ordinal: int, event: NativeExportEvent, source: _OriginalInputs) -> dict[str, Any]:
    model = event.run
    changed_catchment = model.catchment != source.run.catchment
    cat_data = _event_catchment(event, source)
    cat_suffix = Path(source.files.catchment.path).suffix.lower()
    if cat_suffix not in {".cat", ".catg"}:
        message = "Only modern graphical .catg and characterised graphical .cat aliases can be exported"
        raise NativeExportError(message)
    cat_name = f"catchment{cat_suffix}"
    storm_changed = model.storm != source.run.storm
    stm_data = _event_storm(event, source)
    par_data, intended = _event_parameters(event, cat_name, "storm.stm")
    parameters = intended.parameters

    relative = Path("events") / f"{ordinal:03d}"
    event_dir = root / relative
    cat_output = _written(root, relative / cat_name, cat_data)
    stm_output = _written(root, relative / "storm.stm", stm_data)
    par_output = _written(root, relative / "model.par", par_data)
    _reparse_staged(event_dir / "model.par", event_dir / cat_name, event_dir / "storm.stm", intended)
    return {
        "event_id": event.event_id,
        "ordinal": ordinal,
        "effective_model_sha256": _sha256(to_json(model).encode("utf-8")),
        "native_effective_model_sha256": _sha256(to_json(intended).encode("utf-8")),
        "effective_settings": {
            "kc_m": [{"isa": v.isa, "kc": str(v.kc), "m": str(v.m)} for v in parameters.routing],
            "loss_model": int(parameters.loss_model),
            "losses": [
                {
                    "isa": v.isa,
                    "burst": v.burst,
                    "initial_loss_mm": str(v.initial_loss_mm),
                    "continuing": str(v.continuing),
                }
                for v in parameters.losses
            ],
            "verbosity": int(parameters.verbosity),
            "storm_timestep_hours": str(model.storm.timestep_hours),
            "calculation_increments": model.storm.calculation_increments,
        },
        "inputs": {
            "parameters": _role_record(
                source.files.parameters, source.parameters, par_output, par_data, mode="rebound"
            ),
            "catchment": _role_record(
                source.files.catchment,
                source.catchment,
                cat_output,
                cat_data,
                mode="semantic_edit" if changed_catchment else "source_exact",
            ),
            "storm": _role_record(
                source.files.storm,
                source.storm,
                stm_output,
                stm_data,
                mode="semantic_edit" if storm_changed else "source_exact",
            ),
        },
        "invocation": {
            "working_directory": relative.as_posix(),
            "argv": ["<operator-supplied RORB CMD 6.44 executable>", "model.par"],
        },
        "requested_outputs": {
            "directory": relative.as_posix(),
            "native_verbosity": int(parameters.verbosity),
            "actual_output_filenames": "not_characterised",
        },
        "native_execution": "not_run",
        "numerical_equivalence": "not_assessed",
    }


def _launcher(number_of_events: int) -> bytes:
    """Native Windows CMD launcher: neither Python nor a bundled executable is used."""
    lines = [
        "@echo off",
        "setlocal",
        'set "PACKAGE_ROOT=%~dp0"',
        'if "%~1"=="" (',
        '  echo Usage: run.cmd "C:\\full\\path\\to\\RORB_CMD.exe" 1>&2',
        "  exit /b 2",
        ")",
        'set "NATIVE_EXE=%~f1"',
        'if not exist "%NATIVE_EXE%" (',
        "  echo RORB CMD executable not found 1>&2",
        "  exit /b 2",
        ")",
        'set "FAILED=0"',
    ]
    for ordinal in range(1, number_of_events + 1):
        lines.extend((f'call :run_case "events\\{ordinal:03d}"', 'if not "%errorlevel%"=="0" set "FAILED=1"'))
    lines.extend(
        (
            "exit /b %FAILED%",
            ":run_case",
            'pushd "%PACKAGE_ROOT%%~1"',
            "if errorlevel 1 exit /b 2",
            '"%NATIVE_EXE%" "model.par"',
            'set "CASE_RESULT=%errorlevel%"',
            "popd",
            "exit /b %CASE_RESULT%",
        )
    )
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def _readme(target: NativeCmdExportTarget, selected: tuple[NativeExportEvent, ...]) -> bytes:
    lines = [
        f"Portable RORB CMD project inputs - native target {target.native_version} ({target.profile})",
        "",
        "This package contains native CMD inputs only. It does not include a RORB executable,",
        "Python, the original project directory or an executable fingerprint.",
        "",
        "On Windows, supply the actual local RORB CMD 6.44 executable:",
        '  run.cmd "C:\\full\\path\\to\\RORB_CMD.exe"',
        "",
        "The launcher changes working directory to each event folder and invokes",
        'the supplied native executable with exactly "model.par" as its argument.',
        "Each PAR references the CATG and STM in that same folder by relative name.",
        "For manual invocation, change into the event folder and run:",
        '  "C:\\full\\path\\to\\RORB_CMD.exe" "model.par"',
        "",
        "Event folders in stable request order:",
    ]
    lines.extend(
        f"  events/{ordinal:03d}  event_id={event.event_id}" for ordinal, event in enumerate(selected, start=1)
    )
    lines.extend(
        (
            "",
            "Output files, report content and optional verbosity-dependent artifacts are",
            "created by the installed native executable; names and availability have not",
            "been verified by export. Existing output files are not managed by this package.",
            "The manifest records the requested native verbosity without raising it to 3.",
            "",
            "Package creation re-parses each emitted native input and authenticates copied",
            "bytes, but no native command or numerical comparator has been run.",
            "For a native acceptance record execute the actual relocated model.par,",
            "preserve its SHA-256 before and after, and record the executable SHA-256,",
            "exact command, working directory, observed outputs and numerical findings.",
            "",
        )
    )
    return "\n".join(lines).encode("utf-8")


def export_cmd_package(
    project_path: Path,
    destination: Path,
    *,
    target: NativeCmdExportTarget,
    events: tuple[NativeExportEvent, ...] | None = None,
) -> NativeExportReceipt:
    """Stage, validate, then publish an exclusive native-only CMD input package.

    Original CATG is copied byte-exact. Edited CATG needs an explicit
    verified drawing and the reviewed #139 PyRomb adapter. No local renderer
    or string patching is permitted. No numerical engine is executed.
    """
    project = load_project(project_path)
    original = _original_inputs(project, project_path)
    selected = _events(project, events)
    chosen = destination.absolute()
    if chosen.exists() or chosen.is_symlink():
        message = f"Native export destination already exists: {chosen}"
        raise FileExistsError(message)
    parent = chosen.parent.resolve(strict=True)
    with TemporaryDirectory(prefix=".native-cmd-stage-", dir=parent) as scratch:
        staging = Path(scratch) / "package"
        staging.mkdir()
        records = tuple(_stage_event(staging, index, item, original) for index, item in enumerate(selected, start=1))
        # Reuse the #140 versioned project serializer. Local resolved_source
        # machine paths are intentionally not copied into a deliverable.
        persisted_bindings: object = project_to_dict(project.project).get("source_bindings")
        selected_bindings: list[dict[str, object]] = []
        if isinstance(persisted_bindings, list):
            for raw_binding in cast("list[object]", persisted_bindings):
                if not isinstance(raw_binding, dict):
                    message = "Invalid selected source binding in imported project"
                    raise NativeExportError(message)
                binding = cast("dict[str, object]", raw_binding)
                selected_bindings.append(
                    {
                        "role": binding["role"],
                        "origin": binding["origin"],
                        "declared_reference": binding["declared_reference"],
                        "selected_reference": binding["selected_reference"],
                    }
                )
        manifest: dict[str, Any] = {
            "format": "python-runoff-routing-native-cmd-package",
            "schema_version": 1,
            "target": {"dialect": "cmd_v2", "profile": target.profile, "native_version": target.native_version},
            "source_project": {
                "project_id": project.project.identifier,
                "sha256": _sha256(project.original_json_bytes),
                "stored_engine": project.project.engine.engine,
                "stored_engine_profile": project.project.engine.numerical_profile,
            },
            "required_input_roles": ["parameters", "catchment", "storm"],
            "selected_input_bindings": selected_bindings,
            "native_executable_included": False,
            "native_execution": "not_run",
            "numerical_equivalence": "not_assessed",
            "events": list(records),
        }
        serialized = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _written(staging, Path("manifest.json"), serialized)
        _written(staging, Path("README.txt"), _readme(target, selected))
        _written(staging, Path("run.cmd"), _launcher(len(selected)))
        if chosen.exists() or chosen.is_symlink():
            message = f"Native export destination appeared during staging: {chosen}"
            raise FileExistsError(message)
        # A same-filesystem rename publishes only complete, already-validated inputs.
        # stdlib rename's preflight is not an atomic no-replace guarantee against
        # another process racing to create an empty directory on POSIX.
        staging.rename(chosen)
    return NativeExportReceipt(chosen, _sha256(serialized), tuple(item.event_id for item in selected), target.profile)


ProjectApproach = Literal["ensemble", "climate_ensemble", "conditional_monte_carlo"]


@dataclass(frozen=True, slots=True)
class NativeProjectAsset:
    """An original, explicitly admitted input with project-relative hash and provenance."""

    role: str
    source: SourceFile
    provenance: str
    arr_legacy_profile: Literal["arr2016", "2019v1"] | None = None


@dataclass(frozen=True, slots=True)
class NativeProjectRainfall:
    """Adopted rainfall identity and applicability from the event preparation."""

    baseline: str
    arf_applicability: str
    pattern_kind: Literal["point", "areal"]
    pattern_region: str
    areal_pattern_category_km2: Decimal | None = None
    climate_horizon: str | None = None
    climate_ssp: str | None = None
    climate_policy: str | None = None
    ifd_source_sha256: str | None = None
    pattern_source_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class NativeProjectMember:
    """One effective deterministic member or one original conditional-MC event."""

    event: NativeExportEvent
    rainfall_aep_fraction: Decimal
    duration_min: int
    tp_number: int
    arr_tp_id: str
    arf: Decimal
    storm_initial_loss_mm: Decimal
    preburst_deduction_mm: Decimal
    loss_case_id: str | None = None
    sample_id: str | None = None

    def __post_init__(self) -> None:
        if not self.rainfall_aep_fraction.is_finite() or not 0 < self.rainfall_aep_fraction < 1:
            message = "Rainfall AEP must be a fraction strictly between zero and one"
            raise NativeExportError(message)
        ordinals = (self.duration_min, self.tp_number)
        if any(type(value) is not int or value <= 0 for value in ordinals) or not self.arr_tp_id.strip():
            message = "Native project members require a duration, TP ordinal and original ARR TP ID"
            raise NativeExportError(message)
        if any(
            not value.is_finite() or value < 0 for value in (self.storm_initial_loss_mm, self.preburst_deduction_mm)
        ):
            message = "Storm initial loss and deducted preburst must be finite nonnegative depths"
            raise NativeExportError(message)
        if not self.arf.is_finite() or not 0 < self.arf <= 1:
            message = "A common whole-catchment ARF must lie in (0, 1]"
            raise NativeExportError(message)
        model = self.event.run
        if model.storm.mode != "DESIGN" or model.storm.observations or model.storm.prescribed_hydrographs:
            message = "Standard project export requires a supplied DESIGN storm without flow observations or inflows"
            raise NativeExportError(message)
        storm = model.storm
        duration = Fraction(storm.timestep_hours) * 60 * (len(storm.percentages) - storm.preburst_bins)
        if duration != self.duration_min:
            message = "Declared burst duration does not match the effective DESIGN storm"
            raise NativeExportError(message)
        if storm.preburst_bins and self.preburst_deduction_mm:
            message = "Preburst rainfall in the STM and a separate PAR loss deduction would double count preburst"
            raise NativeExportError(message)
        effective_il = max(Fraction(0), Fraction(self.storm_initial_loss_mm) - Fraction(self.preburst_deduction_mm))
        if model.parameters.loss_model != 1 or len(model.parameters.losses) != 1:
            message = "Standard project export supports one lumped IL/CL record per event"
            raise NativeExportError(message)
        if Fraction(model.parameters.losses[0].initial_loss_mm) != effective_il:
            message = "Effective PAR initial loss must equal storm initial loss minus preburst, floored at zero"
            raise NativeExportError(message)


@dataclass(frozen=True, slots=True)
class NativeProjectRun:
    """A selected population sharing one catchment and explicit method provenance."""

    run_id: str
    approach: ProjectApproach
    rainfall: NativeProjectRainfall
    members: tuple[NativeProjectMember, ...]
    selection_rule: str | None = None
    scenario_id: str | None = None


_GIS_NAMES = ("Catchment", "Subareas", "Reaches", "Nodes", "Centroids")
_SOURCE_DESTINATIONS = {
    "bom_ifd": ("Data/IFD", ".csv"),
    "arr_datahub": ("Data/ARR_DataHub", ".txt"),
    "point_patterns": ("Data/ARR_DataHub", ".csv"),
    "areal_patterns": ("Data/ARR_DataHub", ".csv"),
    "areal_statistics": ("Data/ARR_DataHub", ".csv"),
}


def _component(name: str) -> str:
    if _PROJECT_COMPONENT.fullmatch(name) is None:
        message = f"Use a stable ASCII name for the portable file component: {name!r}"
        raise NativeExportError(message)
    validate_project_relative_path(name)
    return name


def _standard_directory(run: NativeProjectRun) -> Path:
    rainfall = run.rainfall
    climate = (rainfall.climate_horizon, rainfall.climate_ssp, rainfall.climate_policy)
    if any(value is not None for value in climate) and not all(value and value.strip() for value in climate):
        message = "Climate scenarios require a horizon, SSP and explicit adjustment policy"
        raise NativeExportError(message)
    climate_key = (
        f"{_component(rainfall.climate_horizon)}-{_component(rainfall.climate_ssp)}"
        if rainfall.climate_horizon is not None and rainfall.climate_ssp is not None
        else None
    )
    run_id = _component(run.run_id)
    match run.approach:
        case "ensemble" if climate_key is None and rainfall.baseline == "bom-ifd-2016" and run.scenario_id is None:
            return Path("Ensembles") / run_id
        case "climate_ensemble" if climate_key is not None and run.scenario_id is None:
            return Path("EnsemblesCC") / climate_key / run_id
        case "conditional_monte_carlo" if run.scenario_id is not None and (
            climate_key is None or run.scenario_id == climate_key
        ):
            return Path("MonteCarlo") / _component(run.scenario_id) / run_id
        case _:
            message = (
                "Invalid run approach/rainfall combination. RORBwin saved Monte Carlo PAR writing is unsupported; "
                "conditional Monte Carlo exports selected CMD event replays."
            )
            raise NativeExportError(message)


def _validate_project_members(
    run: NativeProjectRun, project: LoadedProject, assets: tuple[NativeProjectAsset, ...]
) -> None:
    rainfall = run.rainfall
    if not rainfall.baseline.strip() or not rainfall.arf_applicability.strip() or not rainfall.pattern_region.strip():
        message = "Record the rainfall baseline, ARF applicability and temporal-pattern region"
        raise NativeExportError(message)
    if rainfall.pattern_kind not in ("point", "areal"):
        message = "Use point or areal temporal-pattern inputs"
        raise NativeExportError(message)
    category = rainfall.areal_pattern_category_km2
    if rainfall.pattern_kind == "areal" and (category is None or not category.is_finite() or category <= 0):
        message = "Areal temporal patterns require an explicit positive area category in km2"
        raise NativeExportError(message)
    if rainfall.pattern_kind == "point" and category is not None:
        message = "Point temporal patterns cannot carry an areal category"
        raise NativeExportError(message)

    _validate_rainfall_sources(rainfall, assets)
    _events(project, tuple(member.event for member in run.members))
    monte_carlo = run.approach == "conditional_monte_carlo"
    if (monte_carlo and run.selection_rule is not None) or (
        not monte_carlo and not (run.selection_rule and run.selection_rule.strip())
    ):
        message = "Declare the median/critical selection rule for deterministic ensembles only"
        raise NativeExportError(message)
    for member in run.members:
        _component(member.event.event_id)
        if monte_carlo and member.loss_case_id is not None and member.sample_id and member.sample_id.strip():
            _component(member.loss_case_id)
        elif monte_carlo or member.loss_case_id is not None or member.sample_id is not None:
            message = "Original sample IDs and loss cases are required for conditional Monte Carlo events only"
            raise NativeExportError(message)
    _validate_member_identities(run.members, monte_carlo=monte_carlo)
    _validate_pattern_identities(run.members)


def _validate_rainfall_sources(rainfall: NativeProjectRainfall, assets: tuple[NativeProjectAsset, ...]) -> None:
    by_role = {(asset.role, asset.source.sha256) for asset in assets}
    bindings = (
        ("bom_ifd", rainfall.ifd_source_sha256),
        (f"{rainfall.pattern_kind}_patterns", rainfall.pattern_source_sha256),
    )
    for role, digest in bindings:
        if digest is not None and (role, digest) not in by_role:
            message = f"Adopted rainfall source hash is not bound to a packaged {role} input"
            raise NativeExportError(message)


def _effective_burst_depths(storm: StormModel) -> tuple[Decimal | Fraction, ...]:
    """Recover exact gross burst depths from the DESIGN weight convention."""
    if storm.pattern_basis != PatternBasis.COMBINED_PREBURST_PERCENT:
        return storm.depths_mm
    weights = tuple(map(Fraction, storm.percentages))
    burst_share = sum(weights[storm.preburst_bins :], Fraction(0)) / sum(weights, Fraction(0))
    return tuple(Fraction(depth) * burst_share for depth in storm.depths_mm)


def _validate_member_identities(members: tuple[NativeProjectMember, ...], *, monte_carlo: bool) -> None:
    seen: set[tuple[str | None, str | int | None, int, Decimal]] = set()
    fixed_rainfall: dict[tuple[int, Decimal], tuple[Decimal, tuple[Decimal | Fraction, ...]]] = {}
    for member in members:
        cell = (member.duration_min, member.rainfall_aep_fraction)
        effective_rainfall = (member.arf, _effective_burst_depths(member.event.run.storm))
        if fixed_rainfall.setdefault(cell, effective_rainfall) != effective_rainfall:
            message = "All ensemble members and sampled replays must share design rainfall within an AEP/duration cell"
            raise NativeExportError(message)
        identity = (member.loss_case_id, member.sample_id if monte_carlo else member.tp_number, *cell)
        if identity in seen:
            message = "Duplicate original sample or ensemble TP ordinal within the loss case and rainfall cell"
            raise NativeExportError(message)
        seen.add(identity)


def _validate_pattern_identities(members: tuple[NativeProjectMember, ...]) -> None:
    aliases: dict[tuple[int, Decimal, int], tuple[str, Decimal, tuple[Decimal, ...]]] = {}
    originals: dict[tuple[int, Decimal, str], int] = {}
    for member in members:
        cell = (member.duration_min, member.rainfall_aep_fraction)
        storm = member.event.run.storm
        pattern = (member.arr_tp_id, storm.timestep_hours, storm.percentages[storm.preburst_bins :])
        known_pattern = aliases.setdefault((*cell, member.tp_number), pattern)
        known_alias = originals.setdefault((*cell, member.arr_tp_id), member.tp_number)
        if known_pattern != pattern or known_alias != member.tp_number:
            message = "TP aliases must uniquely bind the original ARR IDs and effective burst patterns within a cell"
            raise NativeExportError(message)


def _standard_asset_path(asset: NativeProjectAsset) -> Path:
    name = Path(asset.source.path).name
    if asset.role in _GIS_NAMES and Path(name).suffix.casefold() == ".gpkg":
        return Path("GIS") / f"{asset.role}.gpkg"
    destination = _SOURCE_DESTINATIONS.get(asset.role)
    if destination is not None and Path(name).suffix.casefold() == destination[1]:
        return Path(destination[0]) / name
    message = f"Unrecognised source-input role or extension for {asset.role!r}"
    raise NativeExportError(message)


def _check_asset_format(asset: NativeProjectAsset, data: bytes) -> None:
    """Recognise established source grammar before copying rainfall and increment CSVs."""
    match asset.role:
        case "bom_ifd":
            parse_bom_ifd_csv(data)
        case "arr_datahub":
            parse_arr_txt(data, legacy_profile=asset.arr_legacy_profile)
        case "point_patterns":
            parse_pattern_csv(data, kind="point")
        case "areal_patterns":
            parse_pattern_csv(data, kind="areal")
        case _:
            pass


def _check_gpkg(source: Path, data: bytes) -> None:
    if not data.startswith(b"SQLite format 3\x00") or data[68:72] != b"GPKG":
        message = f"Adopted GIS source is not a modern GeoPackage: {source.name}"
        raise NativeExportError(message)
    physical = source.resolve(strict=True)
    if any(physical.with_name(f"{physical.name}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        message = f"Close and checkpoint the GeoPackage before exporting: {source.name}"
        raise NativeExportError(message)


def _stage_standard_assets(
    staging: Path, project_path: Path, assets: tuple[NativeProjectAsset, ...]
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    source_directory = project_path.absolute().parent
    seen: set[str] = set()
    gis = {asset.role for asset in assets if asset.role in _GIS_NAMES}
    if gis and gis != set(_GIS_NAMES):
        message = "An adopted GIS set requires Catchment, Subareas, Reaches, Nodes and Centroids GeoPackages"
        raise NativeExportError(message)
    for asset in assets:
        relative = _standard_asset_path(asset)
        if relative.as_posix().casefold() in seen or not asset.provenance.strip():
            message = f"Duplicate portable asset name or missing provenance for {relative}"
            raise NativeExportError(message)
        seen.add(relative.as_posix().casefold())
        data = _read_pinned(source_directory, asset.source)
        _check_asset_format(asset, data)
        if asset.role in _GIS_NAMES:
            _check_gpkg(source_directory / asset.source.path, data)
        records.append({"role": asset.role, "provenance": asset.provenance, **_written(staging, relative, data)})
    return records


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _standard_member_record(
    member: NativeProjectMember, intended: RunModel, par: dict[str, Any], storm: dict[str, Any]
) -> dict[str, object]:
    return {
        "event_id": member.event.event_id,
        "member_status": "exported_not_run",
        "rainfall_aep_fraction": str(member.rainfall_aep_fraction),
        "duration_min": member.duration_min,
        "tp_alias": f"TP{member.tp_number:02d}",
        "arr_tp_id": member.arr_tp_id,
        "whole_catchment_arf": str(member.arf),
        "loss_case_id": member.loss_case_id,
        "original_sample_id": member.sample_id,
        "storm_initial_loss_mm": str(member.storm_initial_loss_mm),
        "preburst_deduction_mm": str(member.preburst_deduction_mm),
        "effective_initial_loss_mm": str(intended.parameters.losses[0].initial_loss_mm),
        "continuing_loss_mm_h": str(intended.parameters.losses[0].continuing),
        "timestep_hours": str(intended.storm.timestep_hours),
        "calculation_increments": intended.storm.calculation_increments,
        "preburst_bins": intended.storm.preburst_bins,
        "storm_pattern_basis": str(intended.storm.pattern_basis),
        "routing": [{"isa": item.isa, "kc": str(item.kc), "m": str(item.m)} for item in intended.parameters.routing],
        "parameters": par,
        "storm": storm,
        "effective_model_sha256": _sha256(to_json(intended).encode("utf-8")),
    }


def _stage_standard_run(
    root: Path, folder: Path, run: NativeProjectRun, original: _OriginalInputs, model_name: str
) -> dict[str, object]:
    first = run.members[0].event
    cat_path = folder / f"{model_name}.catg"
    cat = _written(root, cat_path, _event_catchment(first, original))
    monte_carlo = run.approach == "conditional_monte_carlo"
    storm_folder = folder / ("Inputs" if monte_carlo else "Storms")
    storms: dict[str, dict[str, Any]] = {}
    records: list[dict[str, object]] = []
    (root / folder / "Results").mkdir()
    for member in run.members:
        event = member.event
        if event.run.catchment != first.run.catchment or (
            event.catchment_drawing is not None and event.catchment_drawing != first.catchment_drawing
        ):
            message = "All events in one run must share a single effective CATG"
            raise NativeExportError(message)
        storm_data = _event_storm(event, original)
        storm_hash = _sha256(storm_data)
        if storm_hash not in storms:
            storm_path = storm_folder / f"{event.event_id}.stm"
            storms[storm_hash] = _written(root, storm_path, storm_data)
        storm = storms[storm_hash]
        storm_path = Path(cast("str", storm["path"]))
        reference = str(PureWindowsPath(storm_path.relative_to(folder).as_posix()))
        par_data, intended = _event_parameters(event, cat_path.name, reference)
        par_path = folder / f"{event.event_id}.par"
        par = _written(root, par_path, par_data)
        _reparse_staged(root / par_path, root / cat_path, root / storm_path, intended)
        records.append(_standard_member_record(member, intended, par, storm))

    relative_register = (
        storm_folder / "replay.json" if monte_carlo else Path("Data/Adopted") / ("--".join(folder.parts) + ".json")
    )
    register = _written(
        root,
        relative_register,
        _json_bytes(
            {
                "preburst_policy": "deduct_declared_depth_from_storm_initial_loss_then_floor_at_zero",
                "selection_rule": run.selection_rule,
                "members": records,
            }
        ),
    )
    rainfall = asdict(run.rainfall)
    category = run.rainfall.areal_pattern_category_km2
    rainfall["areal_pattern_category_km2"] = str(category) if category is not None else None
    return {
        "approach": run.approach,
        "scenario_id": run.scenario_id,
        "folder": folder.as_posix(),
        "rainfall": rainfall,
        "catchment": cat,
        "catchment_source_bytes_equal": cat["sha256"] == original.files.catchment.sha256,
        "input_register": register,
        "results": {"folder": (folder / "Results").as_posix(), "status": "empty_inputs_only"},
    }


def _check_new_destination(path: Path) -> None:
    if path.exists() or path.is_symlink():
        message = f"Native export destination already exists: {path}"
        raise FileExistsError(message)


_STANDARD_README = b"""Portable RORB project inputs
CMD V2 PAR for a separately installed RORB CMD 6.44. Native execution: not run.
Numerical equivalence: not assessed. The package contains no earlier results.

Use manifest.json and the per-run input registers to identify effective inputs.
Copy the selected run folder to a fresh scratch location before each native
launch. From that folder, supply the selected .par to RORB_CMD.exe. Preserve
the CATG and Storms or Inputs tree. Store native OUT and CSV under Results
only after recording the native version, command, input and output hashes.
Keep any PyRORB summaries separately identified.

Ensembles uses the unadjusted 2016 BoM IFD baseline. EnsemblesCC holds
deterministic climate scenarios. MonteCarlo holds selected original events
from fixed-design-rainfall conditional sensitivity, including climate cases.
A CMD replay PAR is for one sampled event. RORBwin saved MC PAR generation and
native rainfall-frequency sampling are unsupported in this export.
"""


def _validate_run_paths(folders: tuple[Path, ...]) -> None:
    seen: dict[str, str] = {}
    for folder in folders:
        for candidate in (folder, *folder.parents):
            name = candidate.as_posix()
            previous = seen.setdefault(name.casefold(), name)
            if previous != name:
                message = f"Standard RORB export contains case-insensitive aliases: {previous}, {name}"
                raise NativeExportError(message)
    if len(set(folders)) != len(folders):
        message = "Standard RORB export run folders collide"
        raise NativeExportError(message)


def export_standard_cmd_project(
    project_path: Path,
    destination: Path,
    *,
    target: NativeCmdExportTarget,
    runs: tuple[NativeProjectRun, ...],
    assets: tuple[NativeProjectAsset, ...] = (),
) -> NativeExportReceipt:
    """Publish a new, inputs-only RORB project using the existing CMD V2 export contract."""
    chosen = destination.absolute()
    _check_new_destination(chosen)
    project = load_project(project_path)
    original = _original_inputs(project, project_path)
    model_name = _component(project.project.identifier)
    if not runs:
        message = "Standard RORB export requires at least one run"
        raise NativeExportError(message)
    folders = tuple(_standard_directory(run) for run in runs)
    _validate_run_paths(folders)
    for run in runs:
        _validate_project_members(run, project, assets)

    with TemporaryDirectory(prefix=".native-cmd-stage-", dir=chosen.parent.resolve(strict=True)) as scratch:
        staging = Path(scratch) / "RORB"
        for relative in (
            "Data/IFD",
            "Data/ARR_DataHub",
            "Data/Adopted",
            "GIS",
            "Ensembles",
            "EnsemblesCC",
            "MonteCarlo",
        ):
            (staging / relative).mkdir(parents=True, exist_ok=True)
        serialized = _json_bytes(
            {
                "format": "pyrorb-standard-native-project",
                "schema_version": 1,
                "target": {"dialect": "cmd_v2", "profile": target.profile, "native_version": target.native_version},
                "source_project": {
                    "project_id": project.project.identifier,
                    "sha256": _sha256(project.original_json_bytes),
                    "stored_engine": project.project.engine.engine,
                    "stored_engine_profile": project.project.engine.numerical_profile,
                },
                "native_execution": "not_run",
                "numerical_equivalence": "not_assessed",
                "rorbwin_saved_monte_carlo_par": "unsupported_writer",
                "assets": _stage_standard_assets(staging, project_path, assets),
                "runs": [
                    _stage_standard_run(staging, folder, run, original, model_name)
                    for folder, run in zip(folders, runs, strict=True)
                ],
            }
        )
        _written(staging, Path("manifest.json"), serialized)
        _written(staging, Path("README.txt"), _STANDARD_README)
        _check_new_destination(chosen)
        # Same-filesystem publication for a single writer, as in export_cmd_package.
        staging.rename(chosen)
    event_ids = tuple(member.event.event_id for run in runs for member in run.members)
    return NativeExportReceipt(chosen, _sha256(serialized), event_ids, target.profile)


def prepare_standard_cmd_event(
    parameter_path: Path,
    destination: Path,
    *,
    parameter_sha256: str,
    catchment_sha256: str,
    storm_sha256: str,
) -> Path:
    """Copy one selected PAR and its pinned dependencies into fresh operator scratch."""
    chosen = destination.absolute()
    _check_new_destination(chosen)
    source_dir = parameter_path.absolute().parent
    parameter_ref = SourceFile(parameter_path.name, parameter_sha256)
    par_data = _read_pinned(source_dir, parameter_ref)
    parameters = parse_cmd_par(par_data).model
    cat = PureWindowsPath(parameters.catchment_reference)
    storm = PureWindowsPath(parameters.storm_reference)
    catchment_ref = SourceFile(cat.as_posix(), catchment_sha256)
    storm_ref = SourceFile(storm.as_posix(), storm_sha256)
    if (
        Path(parameter_ref.path).suffix != ".par"
        or len(cat.parts) != 1
        or cat.suffix != ".catg"
        or len(storm.parts) != 2
        or storm.parts[0] not in {"Storms", "Inputs"}
        or storm.suffix != ".stm"
    ):
        message = "Expected a standard CMD PAR with a local CATG and one portable DESIGN STM dependency"
        raise NativeExportError(message)
    cat_data = _read_pinned(source_dir, catchment_ref)
    storm_data = _read_pinned(source_dir, storm_ref)
    intended = parse_run_bytes(par_data, cat_data, storm_data).model
    with TemporaryDirectory(prefix=".native-cmd-stage-", dir=chosen.parent.resolve(strict=True)) as scratch:
        staging = Path(scratch) / "event"
        par_path, cat_path, storm_path = map(Path, (parameter_ref.path, catchment_ref.path, storm_ref.path))
        _written(staging, par_path, par_data)
        _written(staging, cat_path, cat_data)
        _written(staging, storm_path, storm_data)
        _reparse_staged(staging / par_path, staging / cat_path, staging / storm_path, intended)
        _check_new_destination(chosen)
        staging.rename(chosen)
    return chosen / par_path


def _requested_events(project_path: Path, requests: Path) -> tuple[NativeExportEvent, ...]:
    """Consume #138's shared effective-event resolver, never a second override grammar."""
    from .project_batch import (  # noqa: PLC0415 -- CLI-only import avoids project dispatcher import loops
        ProjectEvent,
        load_event_request,
        resolve_effective_model,
    )

    loaded = load_project(project_path)
    selected: list[NativeExportEvent] = []
    for item in load_event_request(requests):
        request: ProjectEvent | dict[str, object]
        if isinstance(item, ProjectEvent):
            request = item
        elif isinstance(item, dict):
            request = cast("dict[str, object]", item)
        else:
            message = "Native export requires valid explicit-event objects"
            raise NativeExportError(message)
        resolved = resolve_effective_model(loaded.run, request)
        if resolved.event_id is None:
            message = "Native export events require an explicit event_id"
            raise NativeExportError(message)
        selected.append(NativeExportEvent(resolved.event_id, resolved.run))
    return tuple(selected)


def main(argv: list[str] | None = None) -> int:
    """Standalone CLI until the #140 project dispatcher integrates this handler."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.native_export")
    parser.add_argument("project", type=Path, help="hash-verified RORB CMD JSON project")
    parser.add_argument("destination", type=Path, help="new portable package directory, no overwrite")
    parser.add_argument("--target", choices=(_TARGET_PROFILE,), required=True)
    parser.add_argument("--events", type=Path, help="existing versioned #119 explicit event request")
    arguments = parser.parse_args(argv)
    try:
        target = NativeCmdExportTarget(arguments.target)
        events = _requested_events(arguments.project, arguments.events) if arguments.events is not None else None
        receipt = export_cmd_package(arguments.project, arguments.destination, target=target, events=events)
    except (OSError, TypeError, ValueError) as exc:
        print(f"Native CMD export failed: {exc}", file=sys.stderr)
        return 2
    print(receipt.to_json(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
