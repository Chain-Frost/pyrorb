"""Stable product-engine choices and engine-independent result/provenance contracts.

A declared engine is never replaced by a different implementation to make a run succeed.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .rorb_model import ObservedHydrograph


class EngineKind(StrEnum):
    PYTHON = "python"
    PYTHON_CMD = "python-cmd"
    RORB_CMD = "rorb-cmd"


class ResultStatus(StrEnum):
    COMPUTED_UNVALIDATED = "computed_unvalidated"
    UNAVAILABLE_ENGINE = "unavailable_engine"
    UNSUPPORTED_FEATURE = "unsupported_feature"
    INVALID_INPUT = "invalid_input"
    NUMERICAL_ERROR = "numerical_error"
    INCOMPLETE_OUTPUT = "incomplete_output"
    NATIVE_EXECUTION_FAILED = "native_execution_failed"


EngineId = Literal["python", "python-cmd", "rorb-cmd"]
EngineStatus = Literal[
    "computed_unvalidated",
    "unavailable_engine",
    "unsupported_feature",
    "invalid_input",
    "numerical_error",
    "incomplete_output",
    "native_execution_failed",
]
CONSERVATIVE_THETA_PROFILE = "conservative-theta-64-v1"
CONSERVATIVE_ADAPTIVE_PROFILE = "conservative-adaptive-v1"
CONSERVATIVE_ADAPTIVE_V2_PROFILE = "conservative-adaptive-v2"

_DEFAULT_PROFILES: dict[EngineKind, str] = {
    EngineKind.PYTHON: "engineering-v1",
    EngineKind.PYTHON_CMD: "cmd-6.44",
    EngineKind.RORB_CMD: "cmd-6.44",
}


@dataclass(frozen=True, slots=True)
class EngineSelection:
    """Engine identity and versioned arithmetic profile; independent of rainfall preparation."""

    engine: EngineKind | EngineId = EngineKind.PYTHON_CMD
    numerical_profile: str = "cmd-6.44"

    def __post_init__(self) -> None:
        try:
            selected = EngineKind(self.engine)
        except (TypeError, ValueError) as exc:
            message = f"Unknown computation engine: {self.engine}"
            raise ValueError(message) from exc
        object.__setattr__(self, "engine", selected)
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", self.numerical_profile) is None:
            message = "Numerical profile must be a nonempty, versioned ASCII identifier"
            raise ValueError(message)
        if self.engine == "python" and self.numerical_profile not in (
            _DEFAULT_PROFILES[EngineKind.PYTHON],
            CONSERVATIVE_THETA_PROFILE,
            CONSERVATIVE_ADAPTIVE_PROFILE,
            CONSERVATIVE_ADAPTIVE_V2_PROFILE,
        ):
            message = (
                f"The current python backend implements engineering-v1, {CONSERVATIVE_THETA_PROFILE}, "
                f"{CONSERVATIVE_ADAPTIVE_PROFILE} or {CONSERVATIVE_ADAPTIVE_V2_PROFILE}"
            )
            raise ValueError(message)
        if self.engine != "python" and not self.numerical_profile.startswith("cmd-"):
            message = "CMD engine requires a named cmd-<version> numerical profile"
            raise ValueError(message)

    @property
    def conservative_substeps(self) -> int | None:
        """Return the fixed candidate resolution, never a legacy-engine fallback."""
        return 64 if self.numerical_profile == CONSERVATIVE_THETA_PROFILE else None

    @property
    def adaptive_routing(self) -> bool | Literal["flux-shape"]:
        """Return the adaptive argument for direct integration, preserving v1 Boolean selections."""
        if self.numerical_profile == CONSERVATIVE_ADAPTIVE_V2_PROFILE:
            return "flux-shape"
        return self.numerical_profile == CONSERVATIVE_ADAPTIVE_PROFILE

    @property
    def conservative_routing(self) -> bool:
        return bool(self.adaptive_routing) or self.conservative_substeps is not None

    @classmethod
    def for_engine(cls, engine: str, numerical_profile: str | None = None) -> EngineSelection:
        """Resolve a deliberate override without borrowing another engine's profile."""
        try:
            selected = EngineKind(engine)
        except (TypeError, ValueError) as exc:
            message = f"Unknown computation engine: {engine}"
            raise ValueError(message) from exc
        return cls(selected, numerical_profile if numerical_profile is not None else _DEFAULT_PROFILES[selected])


@dataclass(frozen=True, slots=True)
class EngineCapability:
    """Declared product boundary, not a certificate of scientific acceptance."""

    engine: EngineId
    runtime_available: str
    input_scope: str
    result_scope: str
    numerical_acceptance: Literal["unassessed"] = "unassessed"


CAPABILITIES: tuple[EngineCapability, ...] = (
    EngineCapability(
        "python",
        "installed",
        "Bounded supplied DESIGN/interstation TEST, ordinary reach types, IL/CL or IL/RoC, impervious fractions, "
        "gauges, reference translation, bounded storage, supplied concentrated/distributed prescribed/formula/table exchange, diversion/recovery and area-free networks; "
        "opt-in ordinary supplied transfer batches (no storage/translation/ISA boundaries); "
        "fixed/adaptive conservative supplied transfers, bounded parametric storage and positive transport delays; "
        "bounded direct ARR rainfall and calibration; "
        "explicit compiled ordinary natural-reach supplied/direct/batch/MC routing and bounded supplied transfer reaches with storage and translation",
        "Typed physical-clock hydrographs and available internal diagnostics; broader numerical acceptance unassessed",
    ),
    EngineCapability(
        "python-cmd",
        "installed bounded cmd-6.44 event backend (reference; explicit optional compiled runtime)",
        "Bounded supplied DESIGN/FIT/TEST and generated events, ordinary reach types, IL/CL or IL/RoC, "
        "impervious fractions, gauges, storage, translations and channel controls",
        "50 retained original CMD printed-Q cases qualified; available CMD states and diagnostics; broader parity unassessed",
    ),
    EngineCapability(
        "rorb-cmd",
        "requires explicit local executable and verified cmd-6.44 configuration",
        "Bounded source-backed models and explicitly admitted native event inputs; executable and profile gates apply",
        "Complete inspected HydNNN reports; native internal states unavailable",
    ),
)


@dataclass(frozen=True, slots=True)
class EngineDiagnostic:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class EngineWarning:
    """Nonfatal, evidence-backed advisory for named computational controls."""

    code: str
    message: str
    control_indices_one_based: tuple[int, ...]
    evidence_id: str
    engine: EngineKind
    numerical_profile: str
    action: str

    def to_dict(self) -> dict[str, object]:
        """JSON-ready, including ordered control identities."""
        return {
            "code": self.code,
            "message": self.message,
            "control_indices_one_based": list(self.control_indices_one_based),
            "evidence_id": self.evidence_id,
            "engine": str(self.engine),
            "numerical_profile": self.numerical_profile,
            "action": self.action,
        }


@dataclass(frozen=True, slots=True)
class EngineHydrograph:
    """Stable S1 print identity, with separate native column identity when present."""

    print_id: str
    label: str
    discharge_m3_s: tuple[float, ...]
    native_column_id: str | None = None
    native_discharge_tokens: tuple[str, ...] | None = None
    units: Literal["m3/s"] = "m3/s"


def bind_observed_output(
    observed: ObservedHydrograph, calculated: EngineHydrograph, values: tuple[float, ...]
) -> tuple[tuple[EngineHydrograph, EngineHydrograph], dict[str, object]]:
    """Bind an observation to its physical print and the calculated elapsed grid."""
    horizon = len(calculated.discharge_m3_s) - 1
    actual_id = f"{calculated.print_id}_actual"
    aligned = tuple(
        values[index - observed.start_increment]
        if observed.start_increment <= index <= observed.finish_increment
        else 0.0
        for index in range(horizon + 1)
    )
    graphs = (
        EngineHydrograph(calculated.print_id, f"{observed.label} - Calculated", calculated.discharge_m3_s),
        EngineHydrograph(actual_id, f"{observed.label} - Actual", aligned),
    )
    return graphs, {
        "site_id": calculated.print_id,
        "actual_series_id": actual_id,
        "label": observed.label,
        "units": "m3/s",
        "start_increment": observed.start_increment,
        "finish_increment": observed.finish_increment,
        "comparison_finish_increment": min(observed.finish_increment, horizon),
        "calculation_finish_increment": horizon,
        "source_discharge_m3_s": tuple(str(value) for value in observed.discharge_m3_s),
        "outside_observation_on_calculation_grid": "zero_padded_cmd",
    }


DiagnosticFlowKind = Literal[
    "subarea_upstream_flow",
    "rainfall_excess_flow",
    "reach_downstream_flow",
    "reach_upstream_flow",
    "translation_after_flow",
    "translation_before_flow",
    "channel_io_downstream_flow",
    "channel_io_transfer_flow",
    "storage_outflow",
    "storage_inflow",
    "confluence_running_flow",
    "confluence_stored_flow",
]


@dataclass(frozen=True, slots=True)
class EngineDiagnosticFlow:
    """Computed diagnostic tap, not an ordinary print site or a native column claim."""

    series_id: str
    quantity_kind: DiagnosticFlowKind
    control_index_one_based: int
    subarea_id: str | None
    reach_id: str | None
    flow_m3_s: tuple[float, ...]
    units: Literal["m3/s"] = "m3/s"
    branch_subarea_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EngineRawRainfallExcess:
    """Selected, unrouted subarea flux on the physical event grid."""

    subarea_id: str
    subarea_label: str
    computational_order: int
    flow_m3_s: tuple[float, ...]
    units: Literal["m3/s"] = "m3/s"


@dataclass(frozen=True, slots=True)
class EngineOutcome:
    """Common output for success or explicit failure, with all engine choices visible."""

    project_id: str
    project_sha256: str
    model_sha256: str
    source_file_hashes: tuple[tuple[str, str], ...]
    stored_selection: EngineSelection
    effective_selection: EngineSelection
    selection_source: Literal["project", "api_override", "cli_override"]
    status: EngineStatus | ResultStatus
    event_id: str
    rainfall_profile: str
    requested_print_ids: tuple[str, ...]
    control_order: tuple[int | str, ...]
    effective_inputs: dict[str, str | int]
    diagnostics: tuple[EngineDiagnostic, ...] = ()
    hydrographs: tuple[EngineHydrograph, ...] = ()
    physical_time_hours: tuple[str, ...] = ()
    native_raw_increment_tokens: tuple[str, ...] = ()
    native_raw_time_tokens: tuple[str, ...] = ()
    native_clock_convention: str | None = None
    native_executable_sha256: str | None = None
    native_observed_version: str | None = None
    native_output_sha256: str | None = None
    capture_manifest_path: str | None = None
    internal_quantities: Literal["python_available", "native_unavailable", "not_computed"] = "not_computed"
    python_diagnostics: dict[str, object] | None = None
    implementation_revision: str | None = None
    package_version: str | None = None
    verified_wheel_sha256: str | None = None
    numerical_acceptance: Literal["unassessed"] = "unassessed"
    native_parity_status: Literal["not_assessed"] = "not_assessed"
    diagnostic_flows: tuple[EngineDiagnosticFlow, ...] = ()
    raw_rainfall_excess: tuple[EngineRawRainfallExcess, ...] = ()
    warnings: tuple[EngineWarning, ...] = ()

    def __post_init__(self) -> None:
        try:
            selected = ResultStatus(self.status)
        except (TypeError, ValueError) as exc:
            message = f"Unknown project result status: {self.status}"
            raise ValueError(message) from exc
        object.__setattr__(self, "status", selected)

    @property
    def calculation_status(self) -> ResultStatus:
        """Typed project status; JSON still writes the established native string."""
        return ResultStatus(self.status)

    def to_dict(self) -> dict[str, object]:
        """Preserve the existing result fields for events without extended diagnostics."""
        payload = asdict(self)
        if self.warnings:
            payload["warnings"] = [item.to_dict() for item in self.warnings]
        else:
            del payload["warnings"]
        if not self.raw_rainfall_excess:
            del payload["raw_rainfall_excess"]
        payload["diagnostic_flows"] = tuple(
            {key: value for key, value in asdict(flow).items() if key != "branch_subarea_ids" or value}
            for flow in self.diagnostic_flows
        )
        return payload

    def to_json(self) -> str:
        """Full result with original native clock tokens and explicit nulls for missing internals."""
        return (
            json.dumps(
                {**self.to_dict(), "calculation_status": self.calculation_status},
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            + "\n"
        )
