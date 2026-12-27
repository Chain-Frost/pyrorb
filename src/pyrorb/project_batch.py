"""Versioned explicit-event project batches using the established selected-engine dispatcher.

A batch request is not another project schema. One SHA-verified schema-2 project
owns catchment, controls, source ordering, rainfall method and engine selection.
Each event derives a fresh immutable S1 run in memory; no project is rewritten.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, TypeVar, cast

from ._engine_warnings import warning_line
from ._hydrograph import physical_trapezoidal_volume_m3
from ._output import write_new_files
from .cmd_engine import (
    CmdBoundaryError,
    CmdImplementation,
    PreparedCmdModel,
    cmd_implementation_identity,
    prepare_cmd_model,
)
from .engine_execution import (
    SelectionSource,
    attribute_engine_outcome,
    create_engine_outcome_base,
    execute_loaded_engine,
)
from .engine_types import EngineDiagnostic, EngineOutcome, EngineSelection, EngineStatus, EngineWarning
from .integration import (
    PreparedRoutingSource,
    RunInputError,
    prepare_model_gross_rainfall,
    prepare_routing_source,
    prepare_run_model,
)
from .native_cmd import NativeConfiguration
from .preparation_profile import (
    DIRECT_RAINFALL_REPRESENTATION,
    FLOAT64_PREPARATION,
    SPATIAL_RAINFALL_REPRESENTATION,
    direct_clock_hours,
    model_clock_hours,
)
from .project_json import (
    EmbeddedRun,
    LoadedProject,
    ProjectError,
    load_project,
)
from .reach_routing import ReachImplementation, ReachRuntimeIdentity
from .rorb_model import (
    CatchmentModel,
    LossMode,
    ParameterSet,
    RoutingValue,
    RunModel,
    StormModel,
    edit_run_model,
    from_dict,
    to_dict,
    to_json,
)
from .single_storm import Losses, PreparedCatchment, PreparedRainfallStorm
from .tuflow_rainfall import PreparedRainfallBoundary, build_prepared_tuflow_rainfall

_VALIDATED_OVERRIDE_T = TypeVar("_VALIDATED_OVERRIDE_T")

REQUEST_FORMAT = "python-runoff-routing-explicit-events"
REQUEST_VERSION = 1
DIRECT_REQUEST_VERSION = 2
SPATIAL_REQUEST_VERSION = 3
_INVALID_INPUT: EngineStatus = "invalid_input"
_UNSUPPORTED_FEATURE: EngineStatus = "unsupported_feature"
REPORT_FORMAT = "python-runoff-routing-event-results"
MAX_REQUEST_BYTES = 8 * 1024 * 1024
_EVENT_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}\Z")
_STORM_FIELDS = {
    "title",
    "timestep_hours",
    "calculation_increments",
    "start_increment",
    "percentages",
    "depths_mm",
    "pattern_basis",
    "preburst_bins",
}
_LOSS_FIELDS = {"initial_loss_mm", "continuing", "continuing_loss_mm_h", "runoff_coefficient"}
_ROUTING_FIELDS = {"kc", "m"}
_CSV_HEADER = (
    "event_index",
    "event_id",
    "status",
    "error_code",
    "error_message",
    "project_id",
    "project_sha256",
    "effective_model_sha256",
    "original_source_sha256_json",
    "stored_engine",
    "engine",
    "numerical_profile",
    "rainfall_profile",
    "source_kind",
    "timestep_hours",
    "calculation_increments",
    "print_id",
    "print_label",
    "native_column_id",
    "sample_index",
    "physical_time_hours",
    "native_increment_token",
    "native_time_token",
    "discharge_m3_s",
    "physical_trapezoidal_volume_m3",
    "native_inclusive_reported_volume_m3",
    "discharge_units",
    "volume_units",
    "clock_convention",
)

_DIAGNOSTIC_CSV_HEADER = (
    "diagnostic_series_id",
    "diagnostic_quantity_kind",
    "diagnostic_control_index",
    "diagnostic_subarea_id",
    "diagnostic_reach_id",
    "diagnostic_flow_m3_s",
    "diagnostic_units",
)


class BatchConfigError(ValueError):
    """Malformed whole-batch request or unsafe output configuration."""


class EventConfigError(ValueError):
    """A single invalid/unsupported event that must retain its own outcome."""

    def __init__(self, status: EngineStatus, code: str, message: str) -> None:
        super().__init__(message)
        self.status: EngineStatus = status
        self.code = code


@dataclass(frozen=True, slots=True)
class ProjectEvent:
    """Typed public API request; override mappings are read, not mutated."""

    event_id: str
    storm: Mapping[str, object] | None = None
    losses: Mapping[str, object] | None = None
    routing: Mapping[str, object] | None = None


def _direct_float(value: object) -> float:
    """Accept only canonical round-trippable finite binary64 operand tokens."""
    if not isinstance(value, str):
        message = "Direct rainfall operands must be binary64 text tokens"
        raise BatchConfigError(message)
    try:
        result = float(value)
    except ValueError as exc:
        message = "Invalid direct rainfall operand"
        raise BatchConfigError(message) from exc
    if repr(result) != value or not _valid_direct_operand(result):
        message = "Invalid or noncanonical direct rainfall operand"
        raise BatchConfigError(message)
    return result


def _valid_direct_operand(value: float) -> bool:
    return math.isfinite(value) and (value == 0.0 or value >= sys.float_info.min)


def _direct_bin_array(values: object) -> tuple[float, ...]:
    if not isinstance(values, list):
        message = "Prepared rainfall must contain an ordered bin array"
        raise BatchConfigError(message)
    return tuple(_direct_float(value) for value in cast("list[object]", values))


def _direct_spatial_rows(values: object) -> tuple[tuple[float, ...], ...]:
    if not isinstance(values, list):
        message = "Spatial rainfall must contain ordered per-source bin arrays"
        raise BatchConfigError(message)
    return tuple(_direct_bin_array(value) for value in cast("list[object]", values))


@dataclass(frozen=True, slots=True)
class PreparedProjectEvent:
    """Versioned prepared engineering rainfall; source identities are authoritative.

    This is an explicit prepared forcing, never a native STM or a request to
    regenerate rainfall. Its base hash binds ordered subareas, print sites,
    routing and source model. The producer separately binds its source audit.
    """

    event_id: str
    source_model_sha256: str
    source_event_sha256: str
    timestep_min: int
    calculation_increments: int
    subarea_count: int
    rainfall_mm: tuple[float, ...]
    initial_loss_mm: float
    continuing_loss_mm_h: float
    subarea_ids: tuple[str, ...] = ()
    rainfall_by_subarea_mm: tuple[tuple[float, ...], ...] = ()
    preburst_bins: int = 0

    @property
    def representation_policy(self) -> str:
        return SPATIAL_RAINFALL_REPRESENTATION if self.rainfall_by_subarea_mm else DIRECT_RAINFALL_REPRESENTATION

    @property
    def rainfall_count(self) -> int:
        return len(self.rainfall_by_subarea_mm[0]) if self.rainfall_by_subarea_mm else len(self.rainfall_mm)

    def _validate_rainfall_layout(self) -> None:
        if self.rainfall_by_subarea_mm:
            if (
                self.rainfall_mm
                or len(self.subarea_ids) != self.subarea_count
                or len(set(self.subarea_ids)) != self.subarea_count
                or any(type(identifier) is not str or not identifier for identifier in self.subarea_ids)
                or len(self.rainfall_by_subarea_mm) != self.subarea_count
                or any(len(series) != self.rainfall_count for series in self.rainfall_by_subarea_mm)
                or type(self.preburst_bins) is not int
                or not 0 <= self.preburst_bins < self.rainfall_count
            ):
                message = "Spatial direct rainfall requires ordered unique source IDs and one common grid."
                raise BatchConfigError(message)
        elif self.subarea_ids or self.preburst_bins != 0:
            message = "Uniform direct rainfall may not include spatial mapping or prefix metadata."
            raise BatchConfigError(message)

    def __post_init__(self) -> None:
        if not _EVENT_ID.fullmatch(self.event_id) or any(
            re.fullmatch(r"[0-9a-f]{64}", value) is None
            for value in (self.source_model_sha256, self.source_event_sha256)
        ):
            message = "Invalid prepared event or source identity"
            raise BatchConfigError(message)
        if (
            type(self.timestep_min) is not int
            or not 0 < self.timestep_min <= 10080
            or type(self.subarea_count) is not int
            or self.subarea_count <= 0
            or type(self.calculation_increments) is not int
            or not 0 < self.rainfall_count <= self.calculation_increments <= 1_000_000
        ):
            message = "Invalid prepared rainfall grid or source population"
            raise BatchConfigError(message)
        self._validate_rainfall_layout()
        rows = self.rainfall_by_subarea_mm or (self.rainfall_mm,)
        if not all(
            type(value) is float and _valid_direct_operand(value)
            for series in (*rows, (self.initial_loss_mm, self.continuing_loss_mm_h))
            for value in series
        ):
            message = "Prepared rainfall and losses require normal finite nonnegative float64 operands"
            raise BatchConfigError(message)

    def to_dict(self) -> dict[str, object]:
        """Persist round-trippable actual computational values, not STM weights."""
        return {
            "event_id": self.event_id,
            "preparation_profile": FLOAT64_PREPARATION,
            "representation_policy": self.representation_policy,
            "source_model_sha256": self.source_model_sha256,
            "source_event_sha256": self.source_event_sha256,
            "timestep_min": self.timestep_min,
            "calculation_increments": self.calculation_increments,
            "subarea_count": self.subarea_count,
            **(
                {
                    "subarea_ids": list(self.subarea_ids),
                    "rainfall_by_subarea_mm": [[repr(value) for value in row] for row in self.rainfall_by_subarea_mm],
                    "preburst_bins": self.preburst_bins,
                }
                if self.rainfall_by_subarea_mm
                else {"rainfall_mm": [repr(value) for value in self.rainfall_mm]}
            ),
            "initial_loss_mm": repr(self.initial_loss_mm),
            "continuing_loss_mm_h": repr(self.continuing_loss_mm_h),
        }

    @classmethod
    def from_dict(cls, raw: object) -> PreparedProjectEvent:
        if not isinstance(raw, dict):
            message = "Prepared rainfall event must be an object"
            raise BatchConfigError(message)
        data = cast("dict[str, object]", raw)
        try:
            spatial = data.get("representation_policy") == SPATIAL_RAINFALL_REPRESENTATION
            values = () if spatial else _direct_bin_array(data["rainfall_mm"])
            rows = _direct_spatial_rows(data["rainfall_by_subarea_mm"]) if spatial else ()
            ids: object = data["subarea_ids"] if spatial else []
            if not isinstance(ids, list):
                message = "Spatial rainfall must contain an ordered source ID array"
                raise BatchConfigError(message)
            event = cls(
                cast("str", data["event_id"]),
                cast("str", data["source_model_sha256"]),
                cast("str", data["source_event_sha256"]),
                cast("int", data["timestep_min"]),
                cast("int", data["calculation_increments"]),
                cast("int", data["subarea_count"]),
                values,
                _direct_float(data["initial_loss_mm"]),
                _direct_float(data["continuing_loss_mm_h"]),
                tuple(cast("list[str]", ids)),
                rows,
                cast("int", data["preburst_bins"]) if spatial else 0,
            )
        except (KeyError, TypeError) as exc:
            message = "Invalid prepared rainfall event fields"
            raise BatchConfigError(message) from exc
        if event.to_dict() != data:
            message = "Prepared rainfall event has incompatible profile, representation or fields"
            raise BatchConfigError(message)
        return event

    @classmethod
    def from_spatial_project(cls, loaded: LoadedProject, event_id: str) -> PreparedProjectEvent:
        """Materialise a supported, already supplied typed spatial storm with no ARF or loss reapplication."""
        model = loaded.run
        storm = model.storm
        if (
            loaded.project.rainfall_profile not in ("explicit", "legacy-rorb")
            or any(asset.role != "reference" for asset in loaded.project.assets)
            or model.parameters.num_isa != 1
            or model.parameters.loss_model != 1
            or model.parameters.num_bursts != 1
            or any(area.impervious_fraction != 0 for area in model.catchment.subareas)
            or storm.pattern_basis not in ("percent_of_depth", "combined_preburst_percent")
            or len(set(storm.depths_mm)) < 2
        ):
            message = "Spatial preparation requires supplied nonuniform depths, one common pattern and pervious IL/CL."
            raise BatchConfigError(message)
        minutes = Fraction(storm.timestep_hours) * 60
        if minutes.denominator != 1:
            message = "Spatial direct rainfall requires an exact integer-minute source grid."
            raise BatchConfigError(message)
        rainfalls, losses = prepare_model_gross_rainfall(model)
        model_sha = hashlib.sha256(to_json(model).encode("utf-8")).hexdigest()
        source_sha = hashlib.sha256(
            json.dumps(
                {
                    "project_sha256": hashlib.sha256(loaded.original_json_bytes).hexdigest(),
                    "source_files": list(loaded.file_hashes),
                    "source_model_sha256": model_sha,
                    "representation_policy": SPATIAL_RAINFALL_REPRESENTATION,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        return cls(
            event_id,
            model_sha,
            source_sha,
            int(minutes),
            storm.calculation_increments,
            len(storm.subarea_ids),
            (),
            losses.initial_mm,
            losses.continuing_mm_h,
            storm.subarea_ids,
            rainfalls,
            storm.preburst_bins,
        )

    def build_tuflow_rainfall(self) -> PreparedRainfallBoundary:
        """Export the actual ordered gross bins; the shared writer never reapplies ARF or losses."""
        rows = self.rainfall_by_subarea_mm or (self.rainfall_mm,)
        step = self.timestep_min * 60
        return build_prepared_tuflow_rainfall(
            kind="gross",
            columns=self.subarea_ids or (self.event_id,),
            time_edges_seconds=tuple(range(0, (self.rainfall_count + 1) * step, step)),
            depths_mm=tuple(tuple(Decimal(repr(value)) for value in series) for series in rows),
        )

    @property
    def effective_model_sha256(self) -> str:
        """Bind the actual complete forcing and source identity to every outcome."""
        return hashlib.sha256(
            json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True, slots=True)
class EffectiveModel:
    """Shared run/save/export event settings; source documents remain separate."""

    run: RunModel
    event_id: str | None
    edited_fields: tuple[str, ...]

    @property
    def override_label(self) -> str:
        return ",".join(self.edited_fields) if self.edited_fields else "none"


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate keys in the request, including nested event objects."""
    entries: dict[str, object] = {}
    for key, value in pairs:
        if key in entries:
            message = f"Duplicate JSON object key: {key}"
            raise BatchConfigError(message)
        entries[key] = value
    return entries


def _reject_nonfinite(value: str) -> None:
    message = f"Nonstandard JSON constant: {value}"
    raise BatchConfigError(message)


def load_event_request(path: Path) -> tuple[object, ...]:
    """Read a versioned text-file request, preserving malformed individual events.

    Top-level schema/duplicate-key failures invalidate the request. An invalid
    event remains a per-event result rather than vanishing during parsing.
    """
    if path.stat().st_size > MAX_REQUEST_BYTES:
        message = "Event request exceeds the 8 MiB limit"
        raise BatchConfigError(message)
    raw = path.read_bytes()
    if len(raw) > MAX_REQUEST_BYTES:
        message = "Event request changed or exceeds the 8 MiB limit"
        raise BatchConfigError(message)
    try:
        parsed: object = json.loads(
            raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs, parse_constant=_reject_nonfinite
        )
    except (UnicodeError, ValueError, TypeError) as exc:
        raise BatchConfigError(str(exc)) from exc
    if not isinstance(parsed, dict):
        message = "Event request must be a JSON object"
        raise BatchConfigError(message)
    request = cast("dict[str, object]", parsed)
    if set(request) != {"format", "schema_version", "events"}:
        message = "Event request requires exactly format, schema_version and events"
        raise BatchConfigError(message)
    if request["format"] != REQUEST_FORMAT or type(request["schema_version"]) is not int:
        message = "Unknown event-request format or schema version"
        raise BatchConfigError(message)
    if request["schema_version"] not in (REQUEST_VERSION, DIRECT_REQUEST_VERSION, SPATIAL_REQUEST_VERSION):
        message = "Unsupported event-request schema version"
        raise BatchConfigError(message)
    events = request["events"]
    if not isinstance(events, list) or not events:
        message = "Event request needs a nonempty events array"
        raise BatchConfigError(message)
    if request["schema_version"] in (DIRECT_REQUEST_VERSION, SPATIAL_REQUEST_VERSION):
        return _load_direct_events(
            cast("list[object]", events), spatial=request["schema_version"] == SPATIAL_REQUEST_VERSION
        )
    return tuple(cast("list[object]", events))


def _load_direct_events(events: list[object], *, spatial: bool) -> tuple[PreparedProjectEvent, ...]:
    prepared = tuple(PreparedProjectEvent.from_dict(item) for item in events)
    if any(bool(event.rainfall_by_subarea_mm) != spatial for event in prepared):
        message = "Prepared rainfall representation differs from the declared request schema."
        raise BatchConfigError(message)
    return prepared


def _request_fields(item: object) -> dict[str, object]:
    if isinstance(item, ProjectEvent):
        data: dict[str, object] = {"event_id": item.event_id}
        if item.storm is not None:
            data["storm"] = dict(item.storm)
        if item.losses is not None:
            data["losses"] = dict(item.losses)
        if item.routing is not None:
            data["routing"] = dict(item.routing)
        return data
    if not isinstance(item, dict):
        raise EventConfigError(_INVALID_INPUT, "event_record", "Event must be a JSON object")
    data = cast("dict[str, object]", item)
    if "storages" in data:
        raise EventConfigError(_UNSUPPORTED_FEATURE, "event_storages", "Event-level special storage is unsupported")
    if set(data) - {"event_id", "storm", "losses", "routing"}:
        raise EventConfigError(_INVALID_INPUT, "event_fields", "Unknown event fields")
    return data


def _identifier(item: object, ordinal: int) -> str:
    if isinstance(item, (ProjectEvent, PreparedProjectEvent)):
        value: object = item.event_id
    elif isinstance(item, dict):
        value = cast("dict[str, object]", item).get("event_id")
    else:
        value = None
    if isinstance(value, str) and _EVENT_ID.fullmatch(value):
        return value
    return f"<request:{ordinal}>"


def _overlay(raw: object, allowed: set[str], label: str) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise EventConfigError(_INVALID_INPUT, "event_overlay", f"{label} must be a JSON object")
    data = cast("dict[str, object]", raw)
    if set(data) - allowed:
        raise EventConfigError(_UNSUPPORTED_FEATURE, f"{label}_fields", f"Unsupported {label} override fields")
    # Alias normalization may pop() a loss field. Never mutate the caller's
    # raw event dictionary, including when replaying or exporting it twice.
    return dict(data)


def _derive_storm(original: StormModel, raw: object) -> StormModel:
    patch = _overlay(raw, _STORM_FIELDS, "storm")
    document = to_dict(original)
    body = cast("dict[str, Any]", document["model"])
    body.update(patch)
    restored = from_dict(document)
    if not isinstance(restored, StormModel):
        message = "Storm override did not produce an S1 storm"
        raise EventConfigError(_INVALID_INPUT, "storm_model", message)
    return restored


def _loss_patch(original: ParameterSet, raw: object) -> dict[str, object]:
    patch = _overlay(raw, _LOSS_FIELDS, "losses")
    named = {"continuing_loss_mm_h", "runoff_coefficient"} & patch.keys()
    if len(named) > 1 or ("continuing" in patch and named):
        raise EventConfigError(
            _INVALID_INPUT, "loss_fields", "Mutually exclusive continuing loss and runoff-coefficient fields"
        )
    if "continuing_loss_mm_h" in patch:
        if original.loss_model != LossMode.INITIAL_CONTINUING:
            raise EventConfigError(_INVALID_INPUT, "loss_mode", "continuing_loss_mm_h requires loss mode 1")
        patch["continuing"] = patch.pop("continuing_loss_mm_h")
    if "runoff_coefficient" in patch:
        if original.loss_model != LossMode.INITIAL_RUNOFF_COEFFICIENT:
            raise EventConfigError(_INVALID_INPUT, "loss_mode", "runoff_coefficient requires loss mode 2")
        patch["continuing"] = patch.pop("runoff_coefficient")
    return patch


def _ordered_loss_patches(original: ParameterSet, raw: object) -> tuple[dict[str, object], ...]:
    body = cast("dict[str, object] | None", raw if isinstance(raw, dict) else None)
    if body is not None and "by_isa" in body:
        value = body["by_isa"]
        rows = cast("list[object] | None", value if isinstance(value, list) else None)
        if len(body) != 1 or original.num_bursts != 1 or rows is None or len(rows) != len(original.losses):
            raise EventConfigError(
                _INVALID_INPUT,
                "loss_override_scope",
                "by_isa requires one ordered loss record per existing single-burst ISA",
            )
        patches: list[dict[str, object]] = []
        for row, loss in zip(rows, original.losses, strict=True):
            patch = _overlay(row, {"isa", *_LOSS_FIELDS}, "losses.by_isa")
            isa = patch.pop("isa", None)
            if type(isa) is not int or isa != loss.isa:
                raise EventConfigError(
                    _INVALID_INPUT, "loss_isa", "by_isa must retain the existing ISA identities and order"
                )
            patches.append(_loss_patch(original, patch))
        return tuple(patches)
    if len(original.losses) != 1:
        raise EventConfigError(
            _UNSUPPORTED_FEATURE, "loss_override_scope", "Multiple ISAs require ordered by_isa loss overrides"
        )
    return (_loss_patch(original, cast("object", raw)),)


def _derive_parameters(original: ParameterSet, raw: object) -> ParameterSet:
    patches = _ordered_loss_patches(original, raw)
    document = to_dict(original)
    body = cast("dict[str, Any]", document["model"])
    losses = cast("list[dict[str, Any]]", body["losses"])
    for row, patch in zip(losses, patches, strict=True):
        row.update(patch)
    restored = from_dict(document)
    if not isinstance(restored, ParameterSet):
        message = "Loss override did not produce S1 parameters"
        raise EventConfigError(_INVALID_INPUT, "loss_model", message)
    return restored


def _derive_routing(original: ParameterSet, raw: object) -> ParameterSet:
    """Change explicit lumped routing parameters without changing CATG source order."""
    if not original.lumped_kc or len(original.routing) != 1:
        raise EventConfigError(
            _UNSUPPORTED_FEATURE,
            "routing_override_scope",
            "Per-event routing parameter override requires a single lumped kc/m",
        )
    patch = _overlay(raw, _ROUTING_FIELDS, "routing")
    document = to_dict(original)
    body = cast("dict[str, Any]", document["model"])
    routing = cast("list[dict[str, Any]]", body["routing"])
    routing[0].update(patch)
    restored = from_dict(document)
    if not isinstance(restored, ParameterSet):
        message = "Routing override did not produce S1 parameters"
        raise EventConfigError(_INVALID_INPUT, "routing_model", message)
    return restored


def _validated_override(
    original: _VALIDATED_OVERRIDE_T,
    raw: object,
    converter: Callable[[_VALIDATED_OVERRIDE_T, object], _VALIDATED_OVERRIDE_T],
    code: str,
) -> _VALIDATED_OVERRIDE_T:
    """Retain typed per-event failure codes without obscuring unsupported fields."""
    try:
        return converter(original, raw)
    except EventConfigError:
        raise
    except (TypeError, ValueError, ArithmeticError) as exc:
        # Decimal Overflow/InvalidOperation from S1 validation is an event-local
        # invalid input, not a reason to discard the remaining batch.
        raise EventConfigError(_INVALID_INPUT, code, str(exc)) from exc


def _event_run(current: RunModel, fields: dict[str, object]) -> tuple[RunModel, tuple[str, ...]]:
    storm = current.storm
    parameters = current.parameters
    changed: list[str] = []
    if "storm" in fields:
        storm = _validated_override(storm, fields["storm"], _derive_storm, "storm_model")
        changed.append("storm")
    if "losses" in fields:
        parameters = _validated_override(parameters, fields["losses"], _derive_parameters, "loss_model")
        changed.append("losses")
    if "routing" in fields:
        parameters = _validated_override(parameters, fields["routing"], _derive_routing, "routing_model")
        changed.append("routing")
    try:
        return edit_run_model(current, parameters=parameters, storm=storm), tuple(changed)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise EventConfigError(_INVALID_INPUT, "event_model", str(exc)) from exc


def resolve_effective_model(
    base: RunModel,
    event: ProjectEvent | dict[str, object] | None = None,
) -> EffectiveModel:
    """Resolve one explicitly selected event using exactly the same validation for all consumers.

    The function does not read, write or mutate source files. Callers own source
    bindings, project persistence, native expressibility and engine selection.
    """
    if event is None:
        return EffectiveModel(base, None, ())
    identifier = _identifier(event, 1)
    if identifier.startswith("<request:"):
        raise EventConfigError(_INVALID_INPUT, "event_id", "Event ID must be a stable, nonempty ASCII identifier")
    fields = _request_fields(event)
    run, changed = _event_run(base, fields)
    return EffectiveModel(run, identifier, changed)


def _model_digest(model: RunModel) -> str:
    return hashlib.sha256(to_json(model).encode("utf-8")).hexdigest()


def _prepare_model_digest(base: RunModel) -> Callable[[RunModel], str]:
    """Reuse the exact canonical run JSON prefix and suffix for a fixed catchment.

    The original serializer is the authority. Event resolution and all typed
    validation remain unchanged; the digest is still SHA-256 of the entire
    canonical document, including whitespace, Decimal spellings and units.
    """

    def encode(document: dict[str, object]) -> bytes:
        return (json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
            "utf-8"
        )

    template = cast("dict[str, object]", to_dict(base))
    body = cast("dict[str, object]", template["model"])
    body["parameters"] = None
    body["storm"] = None
    marker = b'\n    "parameters": null,\n    "storm": null'
    prefix, separator, suffix = encode(template).partition(marker)
    if not separator:
        return _model_digest
    prefix_hash = hashlib.sha256(prefix)
    dynamic_prefix = b'{\n  "model": {'
    dynamic_suffix = b"\n  }\n}\n"

    def digest(model: RunModel) -> str:
        # Never use a numeric/equality key for provenance: distinct Decimal
        # representations can compare equal while their JSON bytes differ.
        if model.catchment is not base.catchment or model.parameters.loss_model != base.parameters.loss_model:
            return _model_digest(model)
        dynamic = encode(
            {
                "model": {
                    "parameters": to_dict(model.parameters)["model"],
                    "storm": to_dict(model.storm)["model"],
                }
            }
        )
        fragment = dynamic.removeprefix(dynamic_prefix).removesuffix(dynamic_suffix)
        hasher = prefix_hash.copy()
        hasher.update(fragment)
        hasher.update(suffix)
        return hasher.hexdigest()

    # If a later serializer revision changes the document layout, retain the
    # ordinary canonical serializer rather than invent a new identity.
    return digest if digest(base) == _model_digest(base) else _model_digest


def _event_failure(base: EngineOutcome, status: EngineStatus, code: str, message: str) -> EngineOutcome:
    return replace(base, status=status, diagnostics=(EngineDiagnostic(code, message),))


def _validate_inherited_transfer_grid(base: RunModel, model: RunModel, selection: EngineSelection) -> None:
    """Do not reinterpret a source-bound hydrograph's physical sample times."""
    if (
        selection.engine == "python"
        and base.storm.prescribed_hydrographs
        and model.storm.timestep_hours != base.storm.timestep_hours
    ):
        message = "Inherited prescribed channel hydrographs require the source storm timestep"
        raise EventConfigError(_INVALID_INPUT, "prescribed_transfer_grid", message)


def _event_preparation(
    loaded: LoadedProject,
    selection: EngineSelection,
    python_cache: dict[tuple[CatchmentModel, tuple[RoutingValue, ...]], PreparedCatchment],
    cmd_cache: dict[tuple[CatchmentModel, tuple[RoutingValue, ...]], PreparedCmdModel],
) -> tuple[PreparedCatchment | None, PreparedCmdModel | None]:
    """Reuse only fixed geometry/coefficients; never event state or hydrographs."""
    key = (loaded.run.catchment, loaded.run.parameters.routing)
    if selection.engine == "python":
        prepared = python_cache.get(key)
        if prepared is None:
            try:
                prepared = prepare_run_model(loaded.run)
            except RunInputError:
                return None, None  # The normal dispatcher retains its original typed rejection.
            python_cache[key] = prepared
        return prepared, None
    if selection.engine == "python-cmd":
        prepared_cmd = cmd_cache.get(key)
        if prepared_cmd is None:
            try:
                prepared_cmd = prepare_cmd_model(loaded)
            except CmdBoundaryError:
                return None, None  # An unsupported event does not poison the next input.
            cmd_cache[key] = prepared_cmd
        return None, prepared_cmd
    return None, None


@dataclass(slots=True)
class RoutingTiming:
    seconds: float = 0.0


@dataclass(slots=True)
class PreparedProjectEvents:
    """One attributed project snapshot and geometry cache per execution context."""

    project_path: Path
    loaded: LoadedProject
    effective: EngineSelection
    attributed: EngineOutcome
    source_kind: str
    native_config: NativeConfiguration | None
    detailed_cmd_diagnostics: bool
    cmd_implementation: CmdImplementation
    reach_implementation: ReachImplementation
    reach_runtime: ReachRuntimeIdentity
    python_cache: dict[tuple[CatchmentModel, tuple[RoutingValue, ...]], PreparedCatchment]
    cmd_cache: dict[tuple[CatchmentModel, tuple[RoutingValue, ...]], PreparedCmdModel]

    generated_transfers: bool = False
    transfer_source: PreparedRoutingSource | None = None

    def _direct_geometry(self) -> PreparedCatchment | None:
        if self.generated_transfers:
            if self.transfer_source is None:
                try:
                    self.transfer_source = prepare_routing_source(self.loaded.run)
                except RunInputError:
                    return None
            return self.transfer_source.geometry
        return _event_preparation(self.loaded, self.effective, self.python_cache, self.cmd_cache)[0]

    def _direct_source_supported(self, event: PreparedProjectEvent) -> bool:
        run = self.loaded.run
        return (
            run.parameters.num_isa == 1
            and run.parameters.loss_model == 1
            and len(run.parameters.losses) == 1
            and run.parameters.num_bursts == 1
            and not any(area.impervious_fraction != 0 for area in run.catchment.subareas)
            and event.subarea_count == len(run.catchment.subareas)
            and self.loaded.project.rainfall_profile in ("explicit", "legacy-rorb")
        )

    def _route_direct(self, event: PreparedProjectEvent, base: EngineOutcome) -> EngineOutcome:
        """Bind prepared forcing to the loaded project, never to a CMD engine."""
        base = replace(
            base,
            model_sha256=event.effective_model_sha256,
            effective_inputs={
                **base.effective_inputs,
                "preparation_profile": FLOAT64_PREPARATION,
                "representation_policy": event.representation_policy,
                "preparation_source_sha256": event.source_event_sha256,
                "preparation_model_sha256": event.source_model_sha256,
                "event_overrides": "prepared_rainfall,losses",
                "timestep_hours": direct_clock_hours(event.timestep_min, 2)[1],
                "calculation_increments": event.calculation_increments,
                **(
                    {
                        "subarea_ids_json": json.dumps(event.subarea_ids, separators=(",", ":")),
                        "preburst_bins": event.preburst_bins,
                    }
                    if event.rainfall_by_subarea_mm
                    else {}
                ),
            },
        )
        if self.effective.engine != "python":
            return _event_failure(
                base, "unsupported_feature", "preparation_profile", "Direct float64 rainfall requires python"
            )
        if event.source_model_sha256 != self.attributed.model_sha256:
            return _event_failure(base, "invalid_input", "prepared_source", "Prepared rainfall source model differs")
        if event.subarea_ids and event.subarea_ids != self.loaded.run.storm.subarea_ids:
            return _event_failure(
                base, "invalid_input", "prepared_source_order", "Spatial rainfall source IDs/order differ"
            )
        if not self.generated_transfers and any(step.code in (9, 19) for step in self.loaded.run.catchment.controls):
            return _event_failure(
                base, "unsupported_feature", "prepared_network", "Channel I/O requires the supplied storm workflow"
            )
        if not self._direct_source_supported(event):
            return _event_failure(
                base, "unsupported_feature", "prepared_subset", "Direct rainfall requires pervious single-ISA IL/CL"
            )
        prepared = self._direct_geometry()
        if prepared is None:
            return _event_failure(base, "unsupported_feature", "prepared_geometry", "Unsupported prepared geometry")
        storm = PreparedRainfallStorm(
            event.timestep_min / 60,
            event.calculation_increments,
            event.rainfall_mm,
            event.subarea_count,
            event.rainfall_by_subarea_mm,
        )
        return execute_loaded_engine(
            self.loaded,
            base,
            project_path=self.project_path,
            native_config=self.native_config,
            prepared_python=prepared,
            transfer_source=self.transfer_source,
            direct_rainfall=(storm, Losses(event.initial_loss_mm, event.continuing_loss_mm_h), event.timestep_min),
            cmd_implementation=self.cmd_implementation,
            reach_implementation=self.reach_implementation,
            _reach_runtime=self.reach_runtime,
        )

    def _resolve_supplied(self, item: object) -> EffectiveModel:
        if self.generated_transfers:
            message = "Generated transfers require source-bound prepared rainfall"
            raise EventConfigError(_UNSUPPORTED_FEATURE, "prepared_required", message)
        resolved = resolve_effective_model(self.loaded.run, cast("ProjectEvent | dict[str, object]", item))
        _validate_inherited_transfer_grid(self.loaded.run, resolved.run, self.effective)
        return resolved

    def iter_events(
        self, events: Iterable[object], *, routing_timing: RoutingTiming | None = None
    ) -> Iterator[EngineOutcome]:
        """Execute one ordered cohort; geometry survives across cohorts."""
        project_path = self.project_path
        loaded = self.loaded
        effective = self.effective
        attributed = self.attributed
        source_kind = self.source_kind
        native_config = self.native_config
        python_cache = self.python_cache
        cmd_cache = self.cmd_cache
        model_digest = _prepare_model_digest(loaded.run)
        seen: set[str] = set()
        for ordinal, item in enumerate(events, start=1):
            identifier = _identifier(item, ordinal)
            event_base = replace(
                attributed,
                event_id=identifier,
                effective_inputs={**attributed.effective_inputs, "source_kind": source_kind, "event_overrides": "none"},
            )
            if identifier.startswith("<request:"):
                yield _event_failure(
                    event_base, "invalid_input", "event_id", "Event ID must be a stable, nonempty ASCII identifier"
                )
                continue
            if identifier in seen:
                yield _event_failure(event_base, "invalid_input", "duplicate_event_id", "Duplicate event ID")
                continue
            seen.add(identifier)
            if isinstance(item, PreparedProjectEvent):
                started = time.perf_counter() if routing_timing is not None else 0.0
                outcome = self._route_direct(item, event_base)
                if routing_timing is not None:
                    routing_timing.seconds += time.perf_counter() - started
                yield outcome
                continue
            try:
                resolved = self._resolve_supplied(item)
                model, override = resolved.run, resolved.override_label
            except EventConfigError as exc:
                yield _event_failure(event_base, exc.status, exc.code, str(exc))
                continue
            if loaded.run.storm.observations and set(resolved.edited_fields) - {"routing"}:
                yield _event_failure(
                    event_base,
                    _UNSUPPORTED_FEATURE,
                    "observed_fit_trial_fields",
                    "Explicit observed FIT trials only accept routing overrides",
                )
                continue
            effective_settings = {
                **event_base.effective_inputs,
                "timestep_hours": str(model.storm.timestep_hours),
                "calculation_increments": model.storm.calculation_increments,
                "loss_model": model.parameters.loss_model,
                "event_overrides": override,
                "source_kind": source_kind,
            }
            event_base = replace(
                event_base,
                model_sha256=model_digest(model),
                effective_inputs=effective_settings,
            )
            if attributed.diagnostics:
                yield replace(event_base, status=attributed.status)
                continue
            event_loaded = replace(loaded, run=model)
            prepared_python, prepared_cmd = _event_preparation(event_loaded, effective, python_cache, cmd_cache)
            started = time.perf_counter() if routing_timing is not None else 0.0
            outcome = execute_loaded_engine(
                event_loaded,
                event_base,
                project_path=project_path,
                native_config=native_config,
                prepared_python=prepared_python,
                prepared_cmd=prepared_cmd,
                materialize_native_event=effective.engine == "rorb-cmd" and override != "none",
                detailed_cmd_diagnostics=self.detailed_cmd_diagnostics,
                cmd_implementation=self.cmd_implementation,
                reach_implementation=self.reach_implementation,
                _reach_runtime=self.reach_runtime,
            )
            if routing_timing is not None:
                routing_timing.seconds += time.perf_counter() - started
            yield outcome


def prepare_project_events(
    project_path: Path,
    *,
    selection: EngineSelection | None = None,
    selection_source: SelectionSource = "api_override",
    native_config: NativeConfiguration | None = None,
    wheel_artifact: Path | None = None,
    _loaded_project: LoadedProject | None = None,
    _detailed_cmd_diagnostics: bool = True,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    allow_supplied_transfer_batch: bool = False,
    allow_generated_transfer_batch: bool = False,
) -> PreparedProjectEvents:
    if allow_generated_transfer_batch and allow_supplied_transfer_batch:
        message = "Select either supplied or generated transfer binding"
        raise BatchConfigError(message)
    loaded = load_project(project_path) if _loaded_project is None else _loaded_project
    effective = loaded.project.engine if selection is None else selection
    run = loaded.run
    if effective.engine == "python" and any(step.code in (9, 19) for step in run.catchment.controls):
        if not (allow_supplied_transfer_batch or allow_generated_transfer_batch):
            message = "Engineering channel I/O requires an individual supplied storm or explicit supplied-storm batch"
            raise BatchConfigError(message)
        if (
            run.storm.mode != "DESIGN"
            or run.parameters.num_isa != 1
            or run.interstation_boundaries
            or any(step.code not in (1, 2, 3, 4, 5, 7, 9, 19) for step in run.catchment.controls)
        ):
            message = "Engineering transfer batches require single-ISA DESIGN without storage or translation"
            raise BatchConfigError(message)
    if run.storm.observations and not (
        run.storm.mode == "FIT"
        and len(run.storm.observations) == 1
        and run.parameters.lumped_kc
        and run.parameters.num_isa == 1
        and effective.engine == "python-cmd"
        and cmd_implementation == "reference"
        and _detailed_cmd_diagnostics
    ):
        message = (
            "Code-7.1 observed DESIGN comparisons and other observed profiles require a single source-bound run; "
            "ordered FIT trials require one gauge, one lumped kc/m and the reference python-cmd engine"
        )
        raise BatchConfigError(message)
    if _loaded_project is not None and effective.engine == "rorb-cmd" and loaded != load_project(project_path):
        message = "Native source files differ from the validated project snapshot"
        raise BatchConfigError(message)
    if selection_source not in ("api_override", "cli_override"):
        message = "selection_source must be api_override or cli_override"
        raise BatchConfigError(message)
    source: SelectionSource = "project" if selection is None else selection_source
    attributed = attribute_engine_outcome(create_engine_outcome_base(loaded, effective, source), wheel_artifact)
    if cmd_implementation != "reference":
        attributed = replace(
            attributed,
            effective_inputs={**attributed.effective_inputs, **cmd_implementation_identity(cmd_implementation)},
        )
    reach_runtime = ReachRuntimeIdentity(reach_implementation)
    if reach_implementation != "reference":
        attributed = replace(
            attributed,
            effective_inputs={**attributed.effective_inputs, **dict(reach_runtime.entries)},
        )
    source_kind = "embedded-run" if isinstance(loaded.project.model_source, EmbeddedRun) else "rorb-files"
    return PreparedProjectEvents(
        project_path,
        loaded,
        effective,
        attributed,
        source_kind,
        native_config,
        _detailed_cmd_diagnostics,
        cmd_implementation,
        reach_implementation,
        reach_runtime,
        {},
        {},
        generated_transfers=allow_generated_transfer_batch
        and effective.engine == "python"
        and any(step.code in (9, 19) for step in run.catchment.controls),
    )


def iter_project_events(
    project_path: Path,
    events: Iterable[object],
    *,
    selection: EngineSelection | None = None,
    selection_source: SelectionSource = "api_override",
    native_config: NativeConfiguration | None = None,
    wheel_artifact: Path | None = None,
    _loaded_project: LoadedProject | None = None,
    _detailed_cmd_diagnostics: bool = True,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    allow_supplied_transfer_batch: bool = False,
    allow_generated_transfer_batch: bool = False,
) -> Iterator[EngineOutcome]:
    """Execute requested events in order, with one result per input and no file-per-event.

    Source hashes and package/wheel attribution are verified once. The typed
    project source is unchanged; every event has an independent immutable model
    and numerical calculation. No solver or native engine is substituted.

    _loaded_project is an internal-only trusted source snapshot for E's sealed
    MC requests; it must be validated and identified before entering this
    iterator, so routing cannot independently reopen a changed model.
    _detailed_cmd_diagnostics is internal-only: compact MC consumers can omit
    report-only data without changing the calculation or physical output checks.
    Explicitly opt in with allow_supplied_transfer_batch for source-bound single-ISA
    transfer events. With allow_generated_transfer_batch, prepared events bind
    the immutable project hydrographs at model time zero on their original
    grid. The model digest includes all source ordinates and start offsets.
    Rainfall generation never rescales or re-times those hydrographs.
    """
    prepared = prepare_project_events(
        project_path,
        selection=selection,
        selection_source=selection_source,
        native_config=native_config,
        wheel_artifact=wheel_artifact,
        _loaded_project=_loaded_project,
        _detailed_cmd_diagnostics=_detailed_cmd_diagnostics,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
        allow_supplied_transfer_batch=allow_supplied_transfer_batch,
        allow_generated_transfer_batch=allow_generated_transfer_batch,
    )
    yield from prepared.iter_events(events)


def _diagnostic_csv_rows(outcome: EngineOutcome) -> Iterator[tuple[object, ...]]:
    """Diagnostic rows never occupy ordinary print or native reported volume fields."""
    for series in outcome.diagnostic_flows:
        for index, value in enumerate(series.flow_m3_s):
            yield (
                "",
                "",
                "",
                index,
                outcome.physical_time_hours[index],
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "model_elapsed_from_zero",
                series.series_id,
                series.quantity_kind,
                series.control_index_one_based,
                series.subarea_id or "",
                series.reach_id or "",
                value,
                series.units,
            )


@dataclass(frozen=True, slots=True)
class ProjectBatchReport:
    """Collected full outcomes; streaming API avoids retaining them if unnecessary."""

    outcomes: tuple[EngineOutcome, ...]

    @property
    def succeeded(self) -> bool:
        return bool(self.outcomes) and all(item.status == "computed_unvalidated" for item in self.outcomes)

    @property
    def warnings(self) -> tuple[EngineWarning, ...]:
        """Deduplicate model-level advisories across requested events."""
        return tuple(dict.fromkeys(warning for outcome in self.outcomes for warning in outcome.warnings))

    def to_json(self) -> str:
        payload = {
            "format": REPORT_FORMAT,
            "schema_version": REQUEST_VERSION,
            "requested_event_count": len(self.outcomes),
            "completed_event_count": sum(item.status == "computed_unvalidated" for item in self.outcomes),
            "status_counts": dict(sorted(Counter(item.status for item in self.outcomes).items())),
            **(
                {
                    "warnings": [warning.to_dict() for warning in self.warnings],
                    "warning_event_count": sum(bool(item.warnings) for item in self.outcomes),
                }
                if self.warnings
                else {}
            ),
            "outcomes": [item.to_dict() for item in self.outcomes],
            "volumes": [
                {
                    "event_id": item.event_id,
                    "print_id": graph.print_id,
                    "physical_trapezoidal_volume_m3": physical_trapezoidal_volume_m3(
                        item.physical_time_hours, graph.discharge_m3_s
                    ),
                    "native_inclusive_reported_volume_m3": None,
                }
                for item in self.outcomes
                for graph in item.hydrographs
            ],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"

    def to_csv(self) -> str:
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(self.csv_header)
        writer.writerows(self.iter_csv_rows())
        return buffer.getvalue()

    @property
    def csv_header(self) -> tuple[str, ...]:
        """Include diagnostic fields when any event has a diagnostic series."""
        diagnostic_columns = _DIAGNOSTIC_CSV_HEADER if any(item.diagnostic_flows for item in self.outcomes) else ()
        warning_columns = ("warning_codes", "warning_control_indices_one_based") if self.warnings else ()
        return (*_CSV_HEADER, *diagnostic_columns, *warning_columns)

    def iter_csv_rows(self) -> Iterator[tuple[object, ...]]:
        """Yield typed cells in csv_header order, without encoding intermediate CSV."""
        has_warnings = bool(self.warnings)
        blank_extra = ("",) * (
            len(_DIAGNOSTIC_CSV_HEADER) if any(item.diagnostic_flows for item in self.outcomes) else 0
        )
        for ordinal, outcome in enumerate(self.outcomes, start=1):
            error_code = outcome.diagnostics[0].code if outcome.diagnostics else ""
            error_message = outcome.diagnostics[0].message if outcome.diagnostics else ""
            warning_cells = (
                (
                    ";".join(item.code for item in outcome.warnings),
                    ";".join(",".join(map(str, item.control_indices_one_based)) for item in outcome.warnings),
                )
                if has_warnings
                else ()
            )
            common = (
                ordinal,
                outcome.event_id,
                outcome.status,
                error_code,
                error_message,
                outcome.project_id,
                outcome.project_sha256,
                outcome.model_sha256,
                json.dumps(outcome.source_file_hashes, ensure_ascii=False, separators=(",", ":")),
                outcome.stored_selection.engine,
                outcome.effective_selection.engine,
                outcome.effective_selection.numerical_profile,
                outcome.rainfall_profile,
                outcome.effective_inputs.get("source_kind", ""),
                outcome.effective_inputs["timestep_hours"],
                outcome.effective_inputs["calculation_increments"],
            )
            if not outcome.hydrographs:
                yield (*common, *(("",) * (len(_CSV_HEADER) - len(common))), *blank_extra, *warning_cells)
                continue
            for graph in outcome.hydrographs:
                volume = physical_trapezoidal_volume_m3(outcome.physical_time_hours, graph.discharge_m3_s)
                for index, discharge in enumerate(graph.discharge_m3_s):
                    hour = outcome.physical_time_hours[index] if index < len(outcome.physical_time_hours) else ""
                    inc = (
                        outcome.native_raw_increment_tokens[index]
                        if index < len(outcome.native_raw_increment_tokens)
                        else ""
                    )
                    raw_time = (
                        outcome.native_raw_time_tokens[index] if index < len(outcome.native_raw_time_tokens) else ""
                    )
                    yield (
                        *common,
                        graph.print_id,
                        graph.label,
                        graph.native_column_id or "",
                        index,
                        hour,
                        inc,
                        raw_time,
                        discharge,
                        volume if index == 0 else "",
                        "",
                        graph.units,
                        "m3",
                        outcome.native_clock_convention or "model_elapsed_from_zero",
                        *blank_extra,
                        *warning_cells,
                    )
            for row in _diagnostic_csv_rows(outcome):
                yield (*common, *row, *warning_cells)

    def to_raw_excess_csv(self, event_ordinal: int) -> str:
        """Render one event's selected source fluxes in the observed RORBwin excess CSV layout."""
        if not 1 <= event_ordinal <= len(self.outcomes):
            message = "Raw rainfall-excess export requires a valid one-based event ordinal"
            raise BatchConfigError(message)
        outcome = self.outcomes[event_ordinal - 1]
        selected = outcome.raw_rainfall_excess
        if not selected:
            message = "This event has no computed raw rainfall-excess selection"
            raise BatchConfigError(message)
        step = Decimal(str(outcome.effective_inputs["timestep_hours"]))
        # RORBwin excess labels start one timestep after the physical clock origin.
        clock = model_clock_hours(step, len(selected[0].flow_m3_s) + 1)
        buffer = io.StringIO(newline="")
        buffer.write(
            "PyRORB CSV Rainfall Excess Output File\n"
            "Refer output file for complete listing of inputs and outputs\n"
            "Subarea rainfall excess in m³/s\n"
        )
        writer = csv.writer(buffer, lineterminator="\n")
        labels = tuple(f"Subarea {series.subarea_label or series.subarea_id}" for series in selected)
        if len(selected) > 1:
            labels = tuple(
                f"{label} ({series.computational_order})" for label, series in zip(labels, selected, strict=True)
            )
        writer.writerow(("Inc", "Time (hrs)", *labels))
        for increment, values in enumerate(zip(*(series.flow_m3_s for series in selected), strict=True), start=1):
            writer.writerow((increment, clock[increment], *values))
        return buffer.getvalue()

    def to_text(self) -> str:
        counts = Counter(item.status for item in self.outcomes)
        header = ["Runoff routing: explicit event results"]
        if self.outcomes:
            first = self.outcomes[0]
            header.extend(
                (
                    f"Project: {first.project_id} ({first.project_sha256})",
                    f"Stored engine: {first.stored_selection.engine}/{first.stored_selection.numerical_profile}",
                    f"Effective engine: {first.effective_selection.engine}/{first.effective_selection.numerical_profile}",
                )
            )
        header.append(
            f"Requested: {len(self.outcomes)}  Computed: {counts['computed_unvalidated']}  "
            f"Other: {len(self.outcomes) - counts['computed_unvalidated']}"
        )
        for index, outcome in enumerate(self.outcomes, start=1):
            if len(self.outcomes) > 20 and outcome.status == "computed_unvalidated":
                continue
            reason = f" [{outcome.diagnostics[0].code}]" if outcome.diagnostics else ""
            header.append(f"{index}. {outcome.event_id}: {outcome.status}{reason}")
            header.extend(
                f"   Diagnostic flow {series.series_id} ({series.units})" for series in outcome.diagnostic_flows
            )
            header.extend(
                f"   Raw rainfall excess {series.subarea_id} ({series.units})" for series in outcome.raw_rainfall_excess
            )
        header.extend(
            f"{warning_line(warning)} "
            f"Affected completed events: {sum(warning in outcome.warnings for outcome in self.outcomes)}."
            for warning in self.warnings
        )
        header.append("Numerical/native parity: not assessed; physical trapezoidal volume is not CMD reported volume.")
        return "\n".join(header) + "\n"


def run_project_events(
    project_path: Path,
    events: Iterable[object],
    *,
    selection: EngineSelection | None = None,
    selection_source: SelectionSource = "api_override",
    native_config: NativeConfiguration | None = None,
    wheel_artifact: Path | None = None,
    _loaded_project: LoadedProject | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    allow_supplied_transfer_batch: bool = False,
    allow_generated_transfer_batch: bool = False,
) -> ProjectBatchReport:
    """Materialise the streaming results; never hide failed/unsupported events."""
    outcomes = tuple(
        iter_project_events(
            project_path,
            events,
            selection=selection,
            selection_source=selection_source,
            native_config=native_config,
            wheel_artifact=wheel_artifact,
            _loaded_project=_loaded_project,
            _detailed_cmd_diagnostics=cmd_implementation == "reference",
            cmd_implementation=cmd_implementation,
            reach_implementation=reach_implementation,
            allow_supplied_transfer_batch=allow_supplied_transfer_batch,
            allow_generated_transfer_batch=allow_generated_transfer_batch,
        )
    )
    if not outcomes:
        message = "An explicit batch must request at least one event"
        raise BatchConfigError(message)
    return ProjectBatchReport(outcomes)


def write_batch_results(prefix: Path, report: ProjectBatchReport) -> tuple[Path, Path, Path]:
    """Exclusive-create JSON, CSV and text. Roll back only files created here."""
    paths = (Path(f"{prefix}.json"), Path(f"{prefix}.csv"), Path(f"{prefix}.txt"))
    selected = tuple(index for index, outcome in enumerate(report.outcomes, start=1) if outcome.raw_rainfall_excess)
    excess_paths = tuple(
        Path(f"{prefix}_excess.csv" if len(report.outcomes) == 1 else f"{prefix}_{index}_excess.csv")
        for index in selected
    )
    all_paths = (*paths, *excess_paths)
    if len(set(all_paths)) != len(all_paths) or any(item.exists() or item.is_symlink() for item in all_paths):
        message = "One or more batch result destinations already exist"
        raise BatchConfigError(message)
    contents = (report.to_json(), report.to_csv(), report.to_text(), *(report.to_raw_excess_csv(i) for i in selected))
    write_new_files(zip(all_paths, contents, strict=True))
    return paths


def main(argv: list[str] | None = None) -> int:
    """CLI for selected-engine one-event or requested explicit-event batches."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.project_batch")
    parser.add_argument("project", type=Path, help="validated versioned project JSON")
    parser.add_argument("output_prefix", type=Path, help="exclusive new .json/.csv/.txt report prefix")
    parser.add_argument("--events", type=Path, help="versioned JSON explicit-event request; default: stored event")
    parser.add_argument(
        "--allow-supplied-transfer-batch",
        action="store_true",
        help="opt in to supplied independent Python channel-transfer events on their source grid",
    )
    parser.add_argument("--engine", choices=("python", "python-cmd", "rorb-cmd"))
    parser.add_argument("--numerical-profile")
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    parser.add_argument("--native-config", type=Path)
    parser.add_argument("--wheel-artifact", type=Path)
    try:
        options = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    if options.engine is None and options.numerical_profile is not None:
        print("--numerical-profile requires an explicit --engine", file=sys.stderr)
        return 2
    prefix: Path = options.output_prefix
    output_paths = tuple(Path(f"{prefix}{suffix}") for suffix in (".json", ".csv", ".txt"))
    if any(path.exists() or path.is_symlink() for path in output_paths):
        print("Batch result destination already exists; no files overwritten", file=sys.stderr)
        return 2
    try:
        selected = (
            EngineSelection.for_engine(options.engine, options.numerical_profile)
            if options.engine is not None
            else None
        )
        if options.cmd_implementation == "numba":
            effective = selected if selected is not None else load_project(options.project).project.engine
            if effective.engine != "python-cmd":
                print("The Numba CMD implementation requires the python-cmd engine", file=sys.stderr)
                return 2
        native = NativeConfiguration.from_file(options.native_config) if options.native_config is not None else None
        requested = (
            load_event_request(options.events)
            if options.events is not None
            else (ProjectEvent(load_project(options.project).project.identifier),)
        )
        report = run_project_events(
            options.project,
            requested,
            selection=selected,
            selection_source="cli_override",
            native_config=native,
            wheel_artifact=options.wheel_artifact,
            cmd_implementation=options.cmd_implementation,
            allow_supplied_transfer_batch=options.allow_supplied_transfer_batch,
        )
        write_batch_results(prefix, report)
    except (BatchConfigError, ProjectError, OSError, ValueError, TypeError) as exc:
        print(f"Batch execution failed: {exc}", file=sys.stderr)
        return 2
    print(report.to_text(), end="")
    return 0 if report.succeeded else 2


if __name__ == "__main__":
    raise SystemExit(main())
