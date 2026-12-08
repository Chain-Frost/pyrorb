"""Opt-in native RORB CMD product adapter built on the original S0 capture machinery.

Only fingerprinted, bounded CMD 6.44 DESIGN profiles are enabled.
This module never runs an executable at import, inspection or configuration time.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any, cast

from .cmd_engine import CmdBoundaryError, check_direct_cmd_scope
from .engine_types import EngineHydrograph, EngineStatus
from .project_json import LegacyRunFiles, LoadedProject, SourceFile, load_project, write_project
from .project_native_review import (
    _check_capture_settings,  # pyright: ignore[reportPrivateUsage] -- reuse S5 evidence contract
)
from .reference import capture_cmd, fingerprint, verify_manifest
from .regression_metrics import token_interval
from .rorb_codec import parse_cmd_par
from .rorb_documents import HydrographReport, RorbSource
from .rorb_model import ObservedHydrograph, RunModel
from .rorb_out import checked_canonical_report, inspect_output
from .rorb_readers.output_reader import bind_output_site_columns
from .rorb_readers.reader_types import RorbDocument

_SUPPORTED_PROFILE = "cmd-6.44"
_SHA256 = re.compile(r"[a-f0-9]{64}\Z")
_HYDRO = re.compile(r"Hyd[0-9]+\Z")


class NativeBoundaryError(ValueError):
    """Fail-closed native preflight or inspection with stable machine-readable status."""

    def __init__(self, message: str, *, status: EngineStatus, code: str, manifest: Path | None = None) -> None:
        super().__init__(message)
        self.status: EngineStatus = status
        self.code = code
        self.manifest = manifest


@dataclass(frozen=True, slots=True)
class NativeConfiguration:
    """Local-only executable profile and caller-established model print mapping."""

    executable: Path
    executable_sha256: str
    observed_version: str
    observed_banner: str
    numerical_profile: str
    output_root: Path
    print_columns: tuple[tuple[str, str], ...]
    timeout_seconds: float = 180.0

    def __post_init__(self) -> None:
        if self.numerical_profile != _SUPPORTED_PROFILE or self.observed_version != "6.44":
            message = "Only the observed cmd-6.44 native profile is characterised for this adapter"
            raise ValueError(message)
        if _SHA256.fullmatch(self.executable_sha256) is None or not self.observed_banner.strip():
            message = "Native configuration requires a reviewed executable SHA-256 and observed banner"
            raise ValueError(message)
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            message = "Native timeout must be a positive finite number"
            raise ValueError(message)
        sites = [site for site, _ in self.print_columns]
        columns = [column for _, column in self.print_columns]
        if (
            not sites
            or len(set(sites)) != len(sites)
            or len(set(columns)) != len(columns)
            or any(not site or _HYDRO.fullmatch(column) is None for site, column in self.print_columns)
        ):
            message = "Native print_columns must be unique model IDs mapped one-to-one to HydNNN columns"
            raise ValueError(message)

    @classmethod
    def from_file(cls, path: Path) -> NativeConfiguration:
        """Read a machine-local configuration; relative paths belong to that file."""
        data: object = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            message = "Native configuration must be a JSON object"
            raise TypeError(message)
        raw = cast("dict[str, object]", data)
        fields = {
            "schema_version",
            "executable",
            "executable_sha256",
            "observed_version",
            "observed_banner",
            "numerical_profile",
            "output_root",
            "print_columns",
            "timeout_seconds",
        }
        if set(raw) != fields or type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
            message = "Native configuration expects exact schema-1 fields"
            raise ValueError(message)
        names = (
            "executable",
            "executable_sha256",
            "observed_version",
            "observed_banner",
            "numerical_profile",
            "output_root",
        )
        if any(not isinstance(raw[name], str) or not raw[name] for name in names):
            message = "Native configuration has missing or invalid string fields"
            raise ValueError(message)
        mapping = raw["print_columns"]
        if not isinstance(mapping, dict):
            message = "Native print_columns must be a JSON object"
            raise TypeError(message)
        print_map = cast("dict[object, object]", mapping)
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in print_map.items()):
            message = "Native print_columns must be a string-to-string mapping"
            raise ValueError(message)
        timeout = raw["timeout_seconds"]
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            message = "Native timeout_seconds must be a number"
            raise TypeError(message)
        base = path.absolute().parent

        def local_path(name: str) -> Path:
            selected = Path(cast("str", raw[name]))
            return (selected if selected.is_absolute() else base / selected).absolute()

        return cls(
            local_path("executable"),
            cast("str", raw["executable_sha256"]),
            cast("str", raw["observed_version"]),
            cast("str", raw["observed_banner"]),
            cast("str", raw["numerical_profile"]),
            local_path("output_root"),
            tuple(cast("dict[str, str]", mapping).items()),
            float(timeout),
        )


@dataclass(frozen=True, slots=True)
class NativeObservation:
    """Inspected native result, not a substituted Python hydrograph."""

    hydrographs: tuple[EngineHydrograph, ...]
    physical_time_hours: tuple[str, ...]
    raw_increment_tokens: tuple[str, ...]
    raw_time_tokens: tuple[str, ...]
    executable_sha256: str
    observed_version: str
    output_sha256: str
    manifest_path: str
    prepared_package_manifest: str | None = None
    prepared_package_sha256: str | None = None


def guard_native_rainfall(loaded: LoadedProject) -> None:
    """Check native rainfall applicability independently of executable availability."""
    try:
        check_direct_cmd_scope(loaded.run)
    except CmdBoundaryError as exc:
        raise NativeBoundaryError(str(exc), status="unsupported_feature", code="native_direct_depth_stm") from exc


def _guard_native_effective_sources(loaded: LoadedProject) -> None:
    """Reject native capture runs that would misattribute edited source assets."""
    model = loaded.run
    guard_native_rainfall(loaded)
    if not _direct_observed(model) and any(step.code in (8, 18) for step in model.catchment.controls):
        message = "Hydrograph translation is supported by the python-cmd reference implementation"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_translation")
    if model.catchment.storages:
        message = "Native special-storage output capture has not been qualified for this adapter"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_storage_output")
    if model.catchment.raw_excess_subarea_ids:
        message = "Native CMD 6.44 does not emit the selected RORBwin raw rainfall-excess CSV"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_raw_excess")
    if any(step.code in (12, 14, 15) for step in model.catchment.controls):
        message = "Selected native adapter does not yet bind extended routing diagnostic output"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_routing_diagnostics")
    if any(step.code == 11 for step in model.catchment.controls):
        message = "Native code-11 diagnostic capture is not yet supported by the selected adapter"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_code11_output")
    if any(step.code == 19 for step in model.catchment.controls):
        message = "Native code-19 diagnostic capture is not yet supported by the selected adapter"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_code19_output")
    # The S0 native capture regenerates only the effective parameter scalars;
    # it reads original immutable CATG/STM byte streams directly. A persisted
    # edit or selected event must never be attributed to stale original inputs.
    original = loaded.original_run
    if original is None:
        message = "Native CMD requires the independently verified original source model"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_source_model_unknown")
    if not loaded.original_inputs_match_effective():
        message = (
            "Native capture cannot execute edited catchment/storm inputs from immutable source files. "
            "Use python-cmd or export a separately validated native package."
        )
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_effective_source_mismatch")
    if model.parameters.verbosity != 3:
        message = "Native capture forces verbosity 3; use native package export for the requested verbosity"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_verbosity_unsupported")


def _preflight(loaded: LoadedProject, config: NativeConfiguration) -> LegacyRunFiles:
    model = loaded.run
    source = loaded.project.model_source
    if not isinstance(source, LegacyRunFiles) or loaded.project.rainfall_profile != "legacy-rorb":
        message = "Native CMD requires verified original .par/.catg/.stm file-backed legacy-rorb inputs"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_source_boundary")
    if any(asset.role != "reference" for asset in loaded.project.assets):
        message = "Native adapter cannot silently prepare external rainfall/curve data"
        raise NativeBoundaryError(message, status="unsupported_feature", code="unprepared_rainfall")
    if loaded.parameter_source_kind == "rorbwin_saved_par":
        message = "Native CMD conversion from a RORBwin saved PAR has not been qualified"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_saved_par_source")
    if loaded.catchment_source_dialect == "rorb_ge_652" or (
        loaded.catchment_source_dialect == "rorb_ge_645_ff" and not _direct_observed(model)
    ):
        profile, code = (
            ("6.52", "native_ge652_source")
            if loaded.catchment_source_dialect == "rorb_ge_652"
            else ("6.45 F F", "native_ge645_ff_source")
        )
        message = f"Native CMD 6.44 execution of GE {profile} CATG sources has not been qualified"
        raise NativeBoundaryError(message, status="unsupported_feature", code=code)
    _guard_native_effective_sources(loaded)
    params = model.parameters
    storm = model.storm
    if model.interstation_boundary is None and (
        not params.lumped_kc
        or params.num_isa != 1
        or params.num_bursts != 1
        or params.loss_model != 1
        or storm.isa_count != 1
        or storm.burst_count != 1
        or storm.pluviograph_count != 1
        or storm.start_increment != 0
    ):
        message = "CMD adapter supports one ISA/burst/pluviograph, lumped kc, IL/CL and zero event start"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_model_boundary")
    expected = {site.identifier for site in model.catchment.print_locations}
    supplied = {site for site, _ in config.print_columns}
    if expected != supplied or len(expected) != len(config.print_columns):
        message = "Native print mapping must cover every requested S1 site exactly once"
        raise NativeBoundaryError(message, status="invalid_input", code="print_site_mapping")
    exe = config.executable
    if not exe.is_file() or exe.is_symlink():
        message = "Configured native executable is missing, a symlink or not a regular file"
        raise NativeBoundaryError(message, status="unavailable_engine", code="native_executable")
    if fingerprint(exe)["sha256"] != config.executable_sha256:
        message = "Native executable bytes do not match the reviewed profile fingerprint"
        raise NativeBoundaryError(message, status="unavailable_engine", code="native_fingerprint")
    if config.output_root.is_symlink():
        message = "Native output parent must not be a symlink"
        raise NativeBoundaryError(message, status="invalid_input", code="native_output_parent")
    return source


def validate_native_event_source(loaded: LoadedProject, config: NativeConfiguration) -> LegacyRunFiles:
    """Check original file-backed inputs before creating a generated-event package."""
    if loaded.run.storm.observed_hydrograph is not None or loaded.run.interstation_boundary is not None:
        message = "Generated native events do not support the fractional gauging controls"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_observed_event_export")
    if loaded.original_run is None:
        message = "Native event materialisation requires hash-pinned original CMD files"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_event_source")
    return _preflight(replace(loaded, run=loaded.original_run), config)


def _native_print_mapping(loaded: LoadedProject, config: NativeConfiguration) -> dict[str, str]:
    mapping = {column: f"caller_asserted:{site}" for site, column in config.print_columns}
    if loaded.run.storm.observations:
        supplied = dict(config.print_columns)
        for index, location in enumerate(loaded.run.catchment.print_locations):
            calculated = f"Hyd{2 * index + 1:03d}"
            if supplied.get(location.identifier) != calculated:
                message = f"Code 7.1 requires {calculated} for calculated site {location.identifier}"
                raise NativeBoundaryError(message, status="invalid_input", code="native_observed_columns")
            mapping[f"Hyd{2 * index + 2:03d}"] = f"observed:{location.identifier}"
    return mapping


def _direct_observed(model: RunModel) -> bool:
    return bool(model.storm.interval_depths_mm and model.storm.observations)


def _make_spec(
    loaded: LoadedProject, config: NativeConfiguration, source: LegacyRunFiles, root: Path, source_root: Path
) -> Path:
    model = loaded.run
    params = model.parameters

    def original(relative: str) -> str:
        return str((source_root / relative).absolute())

    mapping = _native_print_mapping(loaded, config)
    project_hash = hashlib.sha256(loaded.original_json_bytes).hexdigest()
    document: dict[str, Any] = {
        "schema_version": 1,
        "case_id": f"{loaded.project.identifier[:40]}-{project_hash[:12]}",
        "engine_kind": "RORB_CMD",
        "executable": str(config.executable.absolute()),
        "observed_banner": config.observed_banner,
        "observed_version": config.observed_version,
        "documentation_version": None,
        "catchment": original(source.catchment.path),
        "storm": original(source.storm.path),
        "parameters": {
            "kc": str(params.routing[0].kc),
            "m": str(params.routing[0].m),
            "loss_model": params.loss_model,
            "initial_loss_mm": str(params.losses[0].initial_loss_mm),
            "continuing": str(params.losses[0].continuing),
        },
        "timeout_seconds": config.timeout_seconds,
        "provenance": {"source": "hash-verified JSON project", "redistribution": "operator-managed; not bundled"},
        "generator": {
            "name": "python-runoff-routing",
            "revision": "project-schema-2",
            "event_to_file": loaded.project.identifier,
        },
        "effective_settings": {
            "timestep_hours": str(model.storm.timestep_hours),
            "horizon": model.storm.calculation_increments,
            "isa_mapping": list(range(1, params.num_isa + 1)),
            "burst_mapping": [1],
            "calculation_order": [step.code for step in model.catchment.controls],
        },
        "requested_print_locations": mapping,
        "expected_steps": model.storm.calculation_increments + 1,
    }
    if model.interstation_boundary is not None:
        del document["parameters"]
    spec_path = root / "native-spec.json"
    spec_path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return spec_path


def _inspect(  # noqa: C901 -- report verification deliberately checks each independent native failure state
    manifest_path: Path, loaded: LoadedProject, config: NativeConfiguration
) -> NativeObservation:
    if verify_manifest(manifest_path):
        message = "S0 evidence inventory or staged input fingerprint failed verification"
        raise NativeBoundaryError(message, status="incomplete_output", code="native_manifest", manifest=manifest_path)
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    outcome: object = manifest.get("outcome")
    if outcome not in ("success", "zero_runoff"):
        status: EngineStatus = (
            "incomplete_output"
            if outcome in ("incomplete_output", "missing_output", "captured_unverified")
            else "native_execution_failed"
        )
        message = f"S0 native capture did not validate: {outcome}; see retained manifest diagnostics"
        raise NativeBoundaryError(message, status=status, code="native_capture_outcome", manifest=manifest_path)
    if (
        manifest.get("provenance_gaps")
        or manifest.get("diagnostics") != {"errors": [], "warnings": []}
        or manifest.get("expected_steps") != loaded.run.storm.calculation_increments + 1
        or manifest["requested_print_locations"] != _native_print_mapping(loaded, config)
    ):
        message = "S0 reported missing identity evidence or native diagnostic errors/warnings"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_diagnostics", manifest=manifest_path
        )
    if manifest["engine"]["executable"]["sha256"] != config.executable_sha256:
        message = "Captured native executable fingerprint differs from configuration"
        raise NativeBoundaryError(
            message, status="native_execution_failed", code="native_executable_changed", manifest=manifest_path
        )
    source = loaded.project.model_source
    if not isinstance(source, LegacyRunFiles):
        message = "Native source identity is no longer file-backed"
        raise TypeError(message)
    try:
        _check_native_capture_inputs(manifest_path, manifest, source, loaded)
    except (ValueError, KeyError, TypeError) as exc:
        raise NativeBoundaryError(
            str(exc), status="incomplete_output", code="effective_input_mismatch", manifest=manifest_path
        ) from exc
    outputs = manifest["outputs"]
    reports = [item for item in outputs if str(item["path"]).lower().endswith(".out")]
    if len(reports) != 1:
        message = "Native CMD must produce exactly one retained .out report"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_report_count", manifest=manifest_path
        )
    target = manifest_path.absolute().parent / str(reports[0]["path"])
    source_report = RorbSource.read(target)
    inspected = inspect_output(source_report)
    if any(item.code == "cmd_diagnostic_report" for item in inspected.diagnostics):
        message = "CMD diagnostic columns require a separate typed output contract; ordinary print mapping is invalid"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_diagnostic_columns", manifest=manifest_path
        )
    report = inspected.hydrographs
    expected_rows = loaded.run.storm.calculation_increments + 1
    required_columns = set(_native_print_mapping(loaded, config))
    if (
        report is None
        or report.time_increment_hours != loaded.run.storm.timestep_hours
        or report.reported_duration_increments != loaded.run.storm.calculation_increments
        or len(report.rows) != expected_rows
        or set(report.columns) != required_columns
        or len(report.columns) != len(required_columns)
    ):
        message = "Native output timestep, duration, columns or complete horizon failed S1 inspection"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_report_shape", manifest=manifest_path
        )
    if source_report.sha256 != reports[0]["sha256"]:
        message = "Native output bytes changed since S0 inventory"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_report_hash", manifest=manifest_path
        )
    for index, row in enumerate(report.rows, start=1):
        if row.increment != index:
            message = "CMD 6.44 output must retain the observed 1-based increment convention"
            raise NativeBoundaryError(
                message, status="incomplete_output", code="native_clock_convention", manifest=manifest_path
            )
        if any(flow < 0 for flow in row.values):
            message = "Native printed discharge contains negative values"
            raise NativeBoundaryError(
                message, status="incomplete_output", code="native_negative_flow", manifest=manifest_path
            )
        # Allow only the printed clock resolution; preserve the unrounded raw token separately.
        target_hour = index * loaded.run.storm.timestep_hours
        resolution = Decimal(1).scaleb(int(row.time_hours.as_tuple().exponent))
        if abs(row.time_hours - target_hour) > resolution / 2:
            message = "Native raw time token does not match the declared CMD 6.44 clock convention"
            raise NativeBoundaryError(
                message, status="incomplete_output", code="native_clock_convention", manifest=manifest_path
            )
    raw = tuple(source_report.lines[row.line - 1].split() for row in report.rows)
    outputs_by_site: list[EngineHydrograph] = []
    for location in loaded.run.catchment.print_locations:
        column = dict(config.print_columns)[location.identifier]
        position = report.columns.index(column)
        tokens = tuple(items[position + 2] for items in raw)
        values = tuple(float(row.values[position]) for row in report.rows)
        if any(not math.isfinite(value) for value in values):
            message = "Native discharge overflows the common finite float boundary"
            raise NativeBoundaryError(
                message, status="incomplete_output", code="native_float_boundary", manifest=manifest_path
            )
        outputs_by_site.append(EngineHydrograph(location.identifier, location.label, values, column, tokens))
    physical_clock = tuple(str(row.time_hours) for row in report.rows)
    if loaded.run.interstation_boundary is not None and not loaded.run.storm.observations:
        _check_interstation_report(loaded, source_report, config, manifest_path)
        physical_clock = tuple(str((row.increment - 1) * loaded.run.storm.timestep_hours) for row in report.rows)
    if loaded.run.storm.observed_hydrograph is not None:
        comparison = _native_observed_pairs(loaded, source_report, report, manifest_path)
        outputs_by_site = list(comparison)
        physical_clock = tuple(str((row.increment - 1) * loaded.run.storm.timestep_hours) for row in report.rows)
    return NativeObservation(
        tuple(outputs_by_site),
        physical_clock,
        tuple(fields[0] for fields in raw),
        tuple(row.raw_time for row in report.rows),
        config.executable_sha256,
        config.observed_version,
        source_report.sha256,
        str(manifest_path.absolute()),
    )


def _check_native_capture_inputs(
    manifest_path: Path, manifest: dict[str, Any], source: LegacyRunFiles, loaded: LoadedProject
) -> None:
    if loaded.run.interstation_boundary is None:
        _check_capture_settings(manifest, source, loaded.run)
        return
    inputs = manifest["inputs"]
    staged = parse_cmd_par((manifest_path.parent / "reference.par").read_bytes()).model
    effective = replace(loaded.run.parameters, catchment_reference="catchment.catg", storm_reference="storm.stm")
    settings = manifest["effective_settings"]
    if (
        staged != effective
        or inputs["catchment"]["source_fingerprint"]["sha256"] != source.catchment.sha256
        or inputs["storm"]["source_fingerprint"]["sha256"] != source.storm.sha256
        or Decimal(str(settings["timestep_hours"])) != loaded.run.storm.timestep_hours
        or settings["isa_mapping"] != list(range(1, effective.num_isa + 1))
        or settings["burst_mapping"] != [1]
    ):
        message = "Captured inputs differ from the expected interstation areas and effective settings"
        raise ValueError(message)


def _check_interstation_report(
    loaded: LoadedProject, source: RorbSource, config: NativeConfiguration, manifest: Path
) -> None:
    """Bind physical output labels and all separately echoed parameter rows."""
    model = loaded.run
    document = checked_canonical_report(source)
    columns = bind_output_site_columns(document)
    *gauges, outlet = model.catchment.print_locations
    mapping = dict(config.print_columns)
    expected = {
        mapping[gauge.identifier]: f"Calc. hyd. for ungauged interstation site at: {gauge.label}" for gauge in gauges
    }
    expected[mapping[outlet.identifier]] = f"Calculated hydrograph,  {outlet.label}"
    if {item.column: item.description for item in columns} != expected:
        message = "Native interstation areas or physical print locations do not match the source"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_interstation_binding", manifest=manifest
        )
    _check_distributed_parameters(model, document, (*(gauge.label for gauge in gauges), "Catchment outlet"), manifest)


def _check_distributed_parameters(
    model: RunModel, document: RorbDocument, area_names: tuple[str, ...], manifest: Path
) -> None:
    """Verify the ordered distributed routing and loss rows for either gauge profile."""
    try:
        table = document.section("interstation_losses")
    except StopIteration as exc:
        message = "Native report is missing its interstation routing and loss table"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_interstation_binding", manifest=manifest
        ) from exc
    if (
        not table.valid
        or tuple(row["area"] for row in table.rows) != area_names
        or not {"kc", "m", "IL", "CL"}.issubset(table.columns)
    ):
        message = "Native interstation areas or physical print locations do not match the source"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_interstation_binding", manifest=manifest
        )
    for tokens, routing, losses in zip(
        table.source_tokens, model.parameters.routing, model.parameters.losses, strict=True
    ):
        for key, value in (
            ("kc", routing.kc),
            ("m", routing.m),
            ("IL", losses.initial_loss_mm),
            ("CL", losses.continuing),
        ):
            lower, upper = token_interval(tokens[key])
            if not lower <= Fraction(value) <= upper:
                message = f"Native interstation {tokens['area']} reports a different {key}"
                raise NativeBoundaryError(
                    message, status="incomplete_output", code="native_interstation_parameters", manifest=manifest
                )


def _native_observed_pairs(
    loaded: LoadedProject, source: RorbSource, report: HydrographReport, manifest: Path
) -> tuple[EngineHydrograph, ...]:
    model = loaded.run
    document = checked_canonical_report(source)
    columns = bind_output_site_columns(document)
    expected = tuple(
        (f"Hyd{2 * index + offset:03d}", f"Gauging station at: {gauge.label} - {role}")
        for index, gauge in enumerate(model.storm.observations)
        for offset, role in ((1, "Calculated"), (2, "Actual"))
    )
    if tuple((item.column, item.description) for item in columns) != expected:
        message = "Native gauging station labels differ from the source-bound comparison"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_observed_binding", manifest=manifest
        )
    if model.uses_distributed_direct_design:
        _check_distributed_parameters(
            model, document, tuple(gauge.label for gauge in model.storm.observations), manifest
        )
    elif _direct_observed(model):
        _check_lumped_observed_losses(model, document, manifest)
    return tuple(
        hydrograph
        for index, (site, observed) in enumerate(
            zip(model.catchment.print_locations, model.storm.observations, strict=True)
        )
        for hydrograph in _native_observed_pair(source, report, manifest, site.identifier, observed, 2 * index)
    )


def _check_lumped_observed_losses(model: RunModel, document: RorbDocument, manifest: Path) -> None:
    try:
        table = document.section("interstation_losses")
    except StopIteration as exc:
        message = "Native direct observed DESIGN report has no echoed interstation loss table"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_observed_parameters", manifest=manifest
        ) from exc
    observed = model.storm.observations
    (first,) = model.parameters.losses
    (routing,) = model.parameters.routing
    echoed_routing = tuple(tokens for tokens in document.section("parameters").source_tokens if "kc" in tokens)
    if len(echoed_routing) != 1 or not all(
        (bounds := token_interval(echoed_routing[0][key]))[0] <= Fraction(value) <= bounds[1]
        for key, value in (("kc", routing.kc), ("m", routing.m))
    ):
        message = "Native direct observed DESIGN reports different lumped routing parameters"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_observed_parameters", manifest=manifest
        )
    expected = ((first.initial_loss_mm, first.continuing), *((Decimal(0), Decimal(0)),) * (len(observed) - 1))
    if not table.valid or tuple(row["area"] for row in table.rows) != tuple(item.label for item in observed):
        message = "Native direct observed DESIGN loss areas differ from the ordered source gauges"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_observed_parameters", manifest=manifest
        )
    for tokens, values in zip(table.source_tokens, expected, strict=True):
        for key, value in zip(("IL", "CL"), values, strict=True):
            lower, upper = token_interval(tokens[key])
            if not lower <= Fraction(value) <= upper:
                message = "Native direct observed DESIGN reports different interstation losses"
                raise NativeBoundaryError(
                    message, status="incomplete_output", code="native_observed_parameters", manifest=manifest
                )


def _native_observed_pair(
    source: RorbSource, report: HydrographReport, manifest: Path, site: str, observed: ObservedHydrograph, index: int
) -> tuple[EngineHydrograph, EngineHydrograph]:
    labels = (f"{observed.label} - Calculated", f"{observed.label} - Actual")
    actual = tuple(row.values[index + 1] for row in report.rows)
    aligned = tuple(
        observed.discharge_m3_s[index - observed.start_increment]
        if observed.start_increment <= index <= observed.finish_increment
        else Decimal(0)
        for index in range(len(actual))
    )
    if any(
        abs(value - expected) > Decimal(1).scaleb(int(value.as_tuple().exponent)) / 2
        for value, expected in zip(actual, aligned, strict=True)
    ):
        message = "Native actual ordinates differ from the source-bound comparison"
        raise NativeBoundaryError(
            message, status="incomplete_output", code="native_observed_binding", manifest=manifest
        )
    return (
        EngineHydrograph(
            site,
            labels[0],
            tuple(float(row.values[index]) for row in report.rows),
            report.columns[index],
            tuple(source.lines[row.line - 1].split()[index + 2] for row in report.rows),
        ),
        EngineHydrograph(
            f"{site}_actual",
            labels[1],
            tuple(map(float, actual)),
            report.columns[index + 1],
            tuple(source.lines[row.line - 1].split()[index + 3] for row in report.rows),
        ),
    )


def run_native_cmd(loaded: LoadedProject, config: NativeConfiguration, project_path: Path) -> NativeObservation:
    """Isolated capture with a strict S0 manifest/S1 report gate; never infer internal state."""
    if loaded.run.storm.additional_observed_hydrographs and not _direct_observed(loaded.run):
        message = "The file-backed CMD adapter requires one observed gauge"
        raise NativeBoundaryError(message, status="unsupported_feature", code="native_observed_gauges")
    source = _preflight(loaded, config)
    # Only the temporary specification is deleted; S0 records persist in exclusive directories.
    with TemporaryDirectory(prefix="runoff-routing-cmd-") as temporary:
        # The source owner is the original project, not the temporary spec folder.
        spec = _make_spec(loaded, config, source, Path(temporary), project_path.absolute().parent)
        parameters = loaded.run.parameters if loaded.run.interstation_boundary is not None else None
        manifest = capture_cmd(spec, config.output_root, execute=True, parameter_set=parameters)
    if manifest is None:
        message = "Opt-in S0 capture unexpectedly returned without execution"
        raise NativeBoundaryError(message, status="native_execution_failed", code="native_not_executed")
    return _inspect(manifest, loaded, config)


def run_native_event(
    loaded: LoadedProject, config: NativeConfiguration, project_path: Path, *, event_id: str = "prepared"
) -> NativeObservation:
    """Materialise an explicit event through the verified portable exporter.

    Both emitted inputs and capture results persist under the configured output
    root. The unchanged single-project path retains its original-source guard.
    """
    from .native_export import (  # noqa: PLC0415 -- event-only integration avoids CLI import cycles
        NativeCmdExportTarget,
        NativeExportError,
        NativeExportEvent,
        export_cmd_package,
    )

    original = load_project(project_path)
    if original.original_json_bytes != loaded.original_json_bytes or original.file_hashes != loaded.file_hashes:
        message = "Native event source changed after project validation"
        raise NativeBoundaryError(message, status="invalid_input", code="native_event_source_changed")
    source_files = validate_native_event_source(original, config)
    config.output_root.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="prepared-event-", dir=config.output_root))
    try:
        receipt = export_cmd_package(
            project_path,
            directory / "package",
            target=NativeCmdExportTarget("cmd-6.44"),
            events=(NativeExportEvent(event_id, loaded.run),),
        )
    except (NativeExportError, OSError) as exc:
        raise NativeBoundaryError(str(exc), status="unsupported_feature", code="native_event_export") from exc
    event_directory = receipt.destination / "events/001"
    catchment = event_directory / f"catchment{Path(source_files.catchment.path).suffix.lower()}"

    def source(path: Path) -> SourceFile:
        return SourceFile(path.relative_to(directory).as_posix(), cast("str", fingerprint(path)["sha256"]))

    project = replace(
        loaded.project,
        model_source=LegacyRunFiles(
            source(event_directory / "model.par"), source(catchment), source(event_directory / "storm.stm")
        ),
        assets=(),
        source_bindings=(),
        effective_run=None,
    )
    materialized_path = directory / "project.json"
    write_project(materialized_path, project)
    materialized = load_project(materialized_path)
    observation = run_native_cmd(materialized, config, materialized_path)
    return replace(
        observation,
        prepared_package_manifest=str(receipt.destination / "manifest.json"),
        prepared_package_sha256=receipt.manifest_sha256,
    )
