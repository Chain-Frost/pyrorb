"""Bounded ARR2019/BoM deterministic design ensembles through the #119 event contract.

Source selection and numerical execution are separate. No generated-input
native acceptance, representative event, critical-duration inference or GUI.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Literal, Never, cast

from .arr_arf import (
    AreaAdjustedHyetograph,
    apply_arr2019_arf_to_bom_storm,
    calculate_arr2019_arf,
    published_coefficients,
)
from .arr_data import ARRDocument, ARRFormatError
from .arr_import import read_arr_file
from .arr_losses import (
    MAX_EXPLICIT_PREBURST_STEPS,
    PreburstDepthBasis,
    PreburstLossSelection,
    derive_preburst_from_areal_rainfall,
    prepend_explicit_preburst,
    select_legacy_preburst_loss,
    verify_legacy_bom_source_point,
)
from .arr_patterns import Pattern, PatternSet, read_pattern_file
from .arr_selection import TemporalPatternSelection, select_arr2019_ensemble, temporal_pattern_label
from .arr_storm import storm_from_bom
from .bom_ifd import BoMIFD, read_bom_ifd_csv
from .engine_types import EngineSelection
from .native_cmd import NativeConfiguration
from .project_batch import REQUEST_FORMAT, REQUEST_VERSION, ProjectBatchReport, ProjectEvent, run_project_events
from .project_json import LoadedProject, load_project
from .tuflow_rainfall import PreparedRainfallBoundary, build_prepared_tuflow_rainfall

DESIGN_FORMAT = "python-runoff-routing-arr2019-design"
EFFECTIVE_FORMAT = "python-runoff-routing-arr2019-effective-events"
DESIGN_VERSION = 1
METHOD_PROFILE = "arr2019-bom-published-arf-burst-only-v1"
WRITTEN_METHOD_PROFILE = "arr2019-bom-published-arf-stm-2dp-burst-only-v1"
COMPLETE_METHOD_PROFILE = "arr2019-bom-published-arf-complete-storm-v1"
RainfallPreparation = Literal["published_decimal", "published_arf_stm_2dp"]
LossProfile = Literal[
    "project_il_cl", "legacy_source_depth_burst_only", "legacy_ratio_areal_burst_only", "legacy_complete_storm"
]
PreburstPercentile = Literal[10, 25, 50, 75, 90]
StormLossSource = Literal["project", "arr"]
PatternKind = Literal["point", "areal"]
MAX_CONFIG_BYTES = 128 * 1024
MAX_DURATION_AXIS = 8
MAX_AEP_AXIS = 6


class DesignConfigError(ValueError):
    """Whole-request error; selected-cell failures are recorded separately."""


@dataclass(frozen=True, slots=True)
class PreburstProfile:
    """Deliberately supplied timing; no inferred native GSAM/Jordan pattern."""

    identifier: str
    timestep_min: int
    percentages: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class _LossConfig:
    mode: LossProfile
    source: Path | None = None
    percentile: PreburstPercentile | None = None
    excess_policy: Literal["reject", "clamp_burst_il_to_zero"] | None = None
    percentile_defaulted: bool = False
    mode_defaulted: bool = False
    depth_basis: PreburstDepthBasis | None = None
    profile: PreburstProfile | None = None
    storm_loss_source: StormLossSource | None = None


@dataclass(frozen=True, slots=True)
class DesignConfig:
    path: Path
    source_sha256: str
    project: Path
    bom_ifd: Path
    temporal_patterns: Path
    pattern_kind: PatternKind
    temporal_region: str
    arf_region: str
    catchment_area_km2: Decimal
    durations_min: tuple[int, ...]
    aep_labels: tuple[str, ...]
    dry_tail_min: int
    engine: EngineSelection
    loss_profile: LossProfile
    legacy_arr_txt: Path | None
    preburst_percentile: Literal[10, 25, 50, 75, 90] | None
    excess_policy: Literal["reject", "clamp_burst_il_to_zero"] | None
    rainfall_preparation: RainfallPreparation = "published_decimal"
    preburst_percentile_defaulted: bool = False
    loss_mode_defaulted: bool = False
    preburst_depth_basis: PreburstDepthBasis | None = None
    preburst_profile: PreburstProfile | None = None
    storm_loss_source: StormLossSource | None = None
    calculation_horizon_min: int | None = None

    @property
    def method_profile(self) -> str:
        if self.loss_profile == "legacy_complete_storm":
            return COMPLETE_METHOD_PROFILE
        return METHOD_PROFILE if self.rainfall_preparation == "published_decimal" else WRITTEN_METHOD_PROFILE


@dataclass(frozen=True, slots=True)
class DesignBatchResult:
    """Input audit and unchanged common batch report, with separate qualification."""

    effective: dict[str, object]
    event_request: dict[str, object]
    routed: ProjectBatchReport
    succeeded: bool


def _fail(message: str) -> Never:
    raise DesignConfigError(message)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"Duplicate config key: {key}")
        result[key] = value
    return result


def _nonfinite(value: str) -> Never:
    _fail(f"Nonstandard JSON constant: {value}")


def _object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        _fail(f"{label} must be a JSON object")
    return cast("dict[str, object]", value)


def _string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip() or any(ord(c) < 32 for c in value):
        _fail(f"{label} must be nonempty text without surrounding whitespace or control characters")
    return value


def _decimal(value: object, label: str) -> Decimal:
    if not isinstance(value, str):
        _fail(f"{label} must be a decimal string (not a JSON floating-point number)")
    try:
        number = Decimal(value)
    except InvalidOperation:
        _fail(f"Invalid decimal string for {label}")
    if not number.is_finite() or not 0 < number <= 30000:
        _fail(f"{label} must be finite and in (0, 30000] km2")
    return number


def _positive_int(value: object, label: str, maximum: int) -> int:
    if type(value) is not int or not 0 < value <= maximum:
        _fail(f"{label} must be a whole number in 1..{maximum}")
    return value


def _file(config_path: Path, value: object, label: str) -> Path:
    name = _string(value, label)
    path = Path(name)
    return path.absolute() if path.is_absolute() else config_path.absolute().parent / path


def _axis(value: object, label: str, limit: int) -> list[object]:
    if not isinstance(value, list):
        _fail(f"{label} must be a JSON array")
    items = cast("list[object]", value)
    if not 1 <= len(items) <= limit:
        _fail(f"{label} must contain between one and {limit} values")
    return items


def _preburst_percentage(value: object) -> Decimal:
    if not isinstance(value, str):
        _fail("Preburst percentages must be decimal strings")
    try:
        number = Decimal(value)
    except InvalidOperation:
        _fail("Invalid preburst percentage decimal string")
    if not number.is_finite() or not 0 <= number <= 100:
        _fail("Preburst percentages must be finite and in [0, 100]")
    return number


def _read_preburst_profile(raw: object) -> PreburstProfile:
    profile = _object(raw, "loss.preburst_profile (explicit temporal profile required)")
    if set(profile) != {"id", "timestep_min", "percentages"}:
        _fail("preburst_profile requires exactly id, timestep_min and percentages")
    percentages = tuple(
        _preburst_percentage(value)
        for value in _axis(profile["percentages"], "preburst_profile.percentages", MAX_EXPLICIT_PREBURST_STEPS)
    )
    if sum(percentages, Decimal(0)) != 100:
        _fail("Preburst percentages must total exactly 100; no rescaling")
    return PreburstProfile(
        _string(profile["id"], "preburst_profile.id"),
        _positive_int(profile["timestep_min"], "preburst_profile.timestep_min", 10080),
        percentages,
    )


def _read_complete_loss(loss: dict[str, object], selected: _LossConfig) -> _LossConfig:
    required = {"arr_txt", "depth_basis", "preburst_profile"}
    if not required <= set(loss) or set(loss) - required - {"mode", "percentile", "storm_loss_source"}:
        _fail("Complete storm requires arr_txt, depth_basis and preburst_profile; excess_policy is burst-only")
    basis = loss["depth_basis"]
    if basis not in ("as_exported_depth", "ratio_x_areal_reduced_design_depth"):
        _fail("Complete storm requires an explicit supported preburst depth_basis")
    source = loss.get("storm_loss_source", "project")
    if source not in ("project", "arr"):
        _fail("storm_loss_source must be project or arr (full storm IL/CL)")
    return replace(
        selected,
        depth_basis=basis,
        profile=_read_preburst_profile(loss["preburst_profile"]),
        storm_loss_source=source,
    )


def _read_loss_config(config_path: Path, raw: object) -> _LossConfig:
    """Validate the method-specific source/preburst options separately from the axes."""
    loss = _object(raw, "loss")
    mode = _string(loss.get("mode", "legacy_complete_storm"), "loss.mode")
    if mode not in {
        "project_il_cl",
        "legacy_source_depth_burst_only",
        "legacy_ratio_areal_burst_only",
        "legacy_complete_storm",
    }:
        _fail("Unrecognised loss method; use complete storm or an explicit burst-only option")
    if mode == "project_il_cl":
        if set(loss) != {"mode"}:
            _fail("project_il_cl may not include a preburst/legacy ARR source")
        return _LossConfig(mode)
    raw_percentile = loss.get("percentile", 50)
    if type(raw_percentile) is not int or raw_percentile not in (10, 25, 50, 75, 90):
        _fail("Preburst percentile must be a supported 10/25/50/75/90 (default 50)")
    selected = _LossConfig(
        cast("LossProfile", mode),
        source=_file(config_path, loss.get("arr_txt"), "loss.arr_txt (required preburst source)"),
        percentile=raw_percentile,
        percentile_defaulted="percentile" not in loss,
        mode_defaulted="mode" not in loss,
    )
    if mode == "legacy_complete_storm":
        return _read_complete_loss(loss, selected)
    if set(loss) - {"percentile"} != {"mode", "arr_txt", "excess_policy"}:
        _fail("Legacy burst-only requires arr_txt and excess_policy; percentile defaults to 50")
    raw_policy = loss["excess_policy"]
    if raw_policy not in ("reject", "clamp_burst_il_to_zero"):
        _fail("Unsupported excess-preburst policy")
    return replace(selected, excess_policy=raw_policy)


def _read_preparation(raw: object, loss: LossProfile, engine: EngineSelection) -> RainfallPreparation:
    if raw not in ("published_decimal", "published_arf_stm_2dp"):
        _fail("Unknown rainfall_preparation profile")
    if raw == "published_arf_stm_2dp" and loss != "project_il_cl":
        _fail("Written-storm preparation currently requires project_il_cl without preburst adjustment")
    if engine.engine == "rorb-cmd" and raw != "published_arf_stm_2dp":
        _fail("The native rorb-cmd design path requires explicit published_arf_stm_2dp preparation")
    return raw


def read_design_config(path: Path) -> DesignConfig:
    """Read a strict bounded text configuration; paths belong to its directory."""
    if path.stat().st_size > MAX_CONFIG_BYTES:
        _fail("Design configuration exceeds 128 KiB")
    raw = path.read_bytes()
    if not raw or len(raw) > MAX_CONFIG_BYTES:
        _fail("Design configuration is empty, changed or oversized")
    try:
        data: object = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs, parse_constant=_nonfinite)
    except (UnicodeError, ValueError, TypeError) as exc:
        raise DesignConfigError(str(exc)) from exc
    source = _object(data, "Design configuration")
    expected = {
        "format",
        "schema_version",
        "project",
        "bom_ifd",
        "temporal_patterns",
        "pattern_kind",
        "temporal_region",
        "arf_region",
        "catchment_area_km2",
        "durations_min",
        "aep_labels",
        "dry_tail_min",
        "engine",
        "numerical_profile",
        "loss",
    }
    if (
        set(source) - {"rainfall_preparation"} != expected
        or source["format"] != DESIGN_FORMAT
        or type(source["schema_version"]) is not int
    ):
        _fail("Unknown design configuration format, version or fields")
    if source["schema_version"] != DESIGN_VERSION:
        _fail("Unsupported design configuration version")
    durations = tuple(
        _positive_int(item, "Duration", 10080)
        for item in _axis(source["durations_min"], "durations_min", MAX_DURATION_AXIS)
    )
    labels = tuple(_string(item, "AEP label") for item in _axis(source["aep_labels"], "aep_labels", MAX_AEP_AXIS))
    if len(set(durations)) != len(durations) or len(set(labels)) != len(labels):
        _fail("Duplicate duration or AEP label on selected axes")
    dry_tail = source["dry_tail_min"]
    if type(dry_tail) is not int or not 0 <= dry_tail <= 10080:
        _fail("dry_tail_min must be 0..10080 whole minutes")
    kind = _string(source["pattern_kind"], "pattern_kind")
    if kind not in ("point", "areal"):
        _fail("pattern_kind must explicitly be point or areal")
    loss = _read_loss_config(path, source["loss"])
    selected = EngineSelection.for_engine(
        _string(source["engine"], "engine"), _string(source["numerical_profile"], "numerical_profile")
    )
    preparation = _read_preparation(source.get("rainfall_preparation", "published_decimal"), loss.mode, selected)
    return DesignConfig(
        path=path.absolute(),
        source_sha256=hashlib.sha256(raw).hexdigest(),
        project=_file(path, source["project"], "project"),
        bom_ifd=_file(path, source["bom_ifd"], "bom_ifd"),
        temporal_patterns=_file(path, source["temporal_patterns"], "temporal_patterns"),
        pattern_kind=kind,
        temporal_region=_string(source["temporal_region"], "temporal_region"),
        arf_region=_string(source["arf_region"], "arf_region"),
        catchment_area_km2=_decimal(source["catchment_area_km2"], "catchment_area_km2"),
        durations_min=durations,
        aep_labels=labels,
        dry_tail_min=dry_tail,
        engine=selected,
        loss_profile=loss.mode,
        legacy_arr_txt=loss.source,
        preburst_percentile=loss.percentile,
        excess_policy=loss.excess_policy,
        rainfall_preparation=preparation,
        preburst_percentile_defaulted=loss.percentile_defaulted,
        loss_mode_defaulted=loss.mode_defaulted,
        preburst_depth_basis=loss.depth_basis,
        preburst_profile=loss.profile,
        storm_loss_source=loss.storm_loss_source,
    )


def _validate_project(config: DesignConfig, loaded: LoadedProject) -> None:
    run = loaded.run
    area = sum((item.area_km2 for item in run.catchment.subareas), Decimal(0))
    if area != config.catchment_area_km2:
        _fail("Configured catchment area must equal the sum of project subareas; no inferred ARF area")
    if run.parameters.loss_model != 1 or run.parameters.num_isa != 1 or len(run.parameters.losses) != 1:
        _fail("Design batch currently requires one ISA and loss model 1 (IL/CL)")
    if any(item.impervious_fraction != 0 for item in run.catchment.subareas):
        _fail("Design batch currently requires entirely pervious subareas")
    if run.storm.pattern_basis != "percent_of_depth" or run.storm.preburst_bins:
        _fail("Design batch cannot silently mix relative-weight or combined preburst storm bases")
    if any(asset.role != "reference" for asset in loaded.project.assets):
        _fail("Unprepared project rainfall/TP/curve assets cannot be silently reused")
    if loaded.project.rainfall_profile not in ("explicit", "legacy-rorb"):
        _fail("Generated legacy ARR2019 storms need an explicit/legacy-rorb project, not ARR2026 mode")


def _loss_for_event(
    config: DesignConfig,
    bom: BoMIFD,
    legacy: ARRDocument | None,
    duration: int,
    aep: Decimal,
    adjusted: AreaAdjustedHyetograph,
    loaded: LoadedProject,
) -> tuple[dict[str, object] | None, dict[str, object], PreburstLossSelection | None]:
    baseline = loaded.run.parameters.losses[0]
    if config.loss_profile == "project_il_cl":
        return (
            None,
            {
                "method": "project_il_cl",
                "storm_initial_loss_mm": str(baseline.initial_loss_mm),
                "burst_initial_loss_mm": str(baseline.initial_loss_mm),
                "continuing_loss_mm_per_hour": str(baseline.continuing),
                "preburst_applied_depth_mm": "0",
                "preburst_source_depth_mm": None,
                "preburst_ratio": None,
                "preburst_depth_basis": "none",
                "source_sha256": None,
                "storm_loss_source": "project",
                "loss_basis": "adopted_burst",
                "preburst_percentile": None,
                "preburst_percentile_defaulted": False,
                "preburst_excess_handling": "no_preburst",
                "operations": ["PROJECT_IL_CL_APPLIED_BY_ENGINE_ONCE"],
            },
            None,
        )
    if legacy is None or config.preburst_percentile is None:
        _fail("Legacy loss selection requires an explicit parsed ARR source and preburst policy")
    if config.loss_profile == "legacy_complete_storm":
        return _complete_loss_for_event(config, bom, legacy, duration, aep, adjusted, loaded)
    if config.excess_policy is None:
        _fail("Burst-only preburst requires an explicit excess policy")
    use_ratio = config.loss_profile == "legacy_ratio_areal_burst_only"
    # The source depth is retained as evidence for the ratio method, but is
    # NOT its applied depth. Defer the configured rejection until the ratio
    # times once-ARF-reduced rainfall has been materialised.
    source_policy = "clamp_burst_il_to_zero" if use_ratio else config.excess_policy
    selected: PreburstLossSelection = select_legacy_preburst_loss(
        legacy,
        duration_min=duration,
        aep_percent=aep,
        percentile=config.preburst_percentile,
        method="burst_only_reduced_il",
        excess_policy=source_policy,
    )
    # Bind the same source point and original BoM bytes before applying losses.
    verify_legacy_bom_source_point(bom, selected, adjusted)
    if use_ratio:
        source_only_steps = {
            "BURST_IL_STORM_IL_MINUS_PREBURST_DEPTH",
            "PREBURST_EXCEEDS_IL_CLAMPED_EXPLICITLY_NO_EXCESS_STORM_RAINFALL",
        }
        selected = replace(
            selected,
            excess_policy=config.excess_policy,
            operations=tuple(step for step in selected.operations if step not in source_only_steps),
        )
        # This existing P3 method performs the actual ratio-depth rejection
        # and computes the final burst IL under the configured excess policy.
        selected = derive_preburst_from_areal_rainfall(selected, adjusted)
        selected = replace(
            selected,
            operations=(*selected.operations, "BURST_IL_FROM_SELECTED_RATIO_DEPTH_ONCE"),
        )
    if selected.burst_initial_loss_mm is None:
        _fail("A burst-only design cannot use unmaterialised explicit preburst rainfall")
    return (
        {
            "initial_loss_mm": str(selected.burst_initial_loss_mm),
            "continuing": str(selected.continuing_loss_mm_per_hour),
        },
        {
            "method": config.loss_profile,
            "storm_initial_loss_mm": str(selected.storm_initial_loss_mm),
            "burst_initial_loss_mm": str(selected.burst_initial_loss_mm),
            "continuing_loss_mm_per_hour": str(selected.continuing_loss_mm_per_hour),
            "preburst_applied_depth_mm": str(selected.preburst_depth_mm),
            "preburst_source_depth_mm": str(selected.source_preburst_depth_mm),
            "preburst_ratio": str(selected.preburst_ratio),
            "preburst_depth_basis": selected.depth_basis,
            "rainfall_basis_total_mm": (
                str(selected.rainfall_basis_total_mm) if selected.rainfall_basis_total_mm is not None else None
            ),
            "source_sha256": selected.source_sha256,
            "source_profile": selected.source_profile,
            "source_preburst_tag": selected.source_preburst_tag,
            "source_preburst_metadata": dict(selected.source_preburst_metadata),
            "source_loss_metadata": dict(selected.source_loss_metadata),
            "source_preburst_version": dict(selected.source_preburst_metadata).get("Version"),
            "source_loss_version": dict(selected.source_loss_metadata).get("Version"),
            "policy_version": selected.policy_version,
            "storm_loss_source": "arr",
            "loss_basis": "reduced_burst",
            "preburst_percentile": config.preburst_percentile,
            "preburst_percentile_defaulted": config.preburst_percentile_defaulted,
            "excess_policy": config.excess_policy,
            "preburst_excess_handling": config.excess_policy,
            "omitted_preburst_above_storm_il_mm": str(selected.preburst_above_storm_il_mm),
            "operations": [*selected.operations, "BURST_IL_CL_APPLIED_BY_ENGINE_ONCE"],
        },
        None,
    )


def _profile_audit(profile: PreburstProfile | None) -> dict[str, object] | None:
    if profile is None:
        return None
    return {
        "id": profile.identifier,
        "timestep_min": profile.timestep_min,
        "percentages": [str(value) for value in profile.percentages],
    }


def _complete_loss_for_event(
    config: DesignConfig,
    bom: BoMIFD,
    legacy: ARRDocument,
    duration: int,
    aep: Decimal,
    adjusted: AreaAdjustedHyetograph,
    loaded: LoadedProject,
) -> tuple[dict[str, object], dict[str, object], PreburstLossSelection]:
    if config.preburst_percentile is None:
        _fail("Complete storm requires a resolved preburst percentile")
    selected = select_legacy_preburst_loss(
        legacy,
        duration_min=duration,
        aep_percent=aep,
        percentile=config.preburst_percentile,
        method="explicit_preburst",
    )
    verify_legacy_bom_source_point(bom, selected, adjusted)
    if config.preburst_depth_basis == "ratio_x_areal_reduced_design_depth":
        selected = derive_preburst_from_areal_rainfall(selected, adjusted)
    source_il = selected.storm_initial_loss_mm
    source_cl = selected.continuing_loss_mm_per_hour
    if config.storm_loss_source == "project":
        supplied = loaded.run.parameters.losses[0]
        selected = replace(
            selected,
            storm_initial_loss_mm=supplied.initial_loss_mm,
            continuing_loss_mm_per_hour=supplied.continuing,
            preburst_above_storm_il_mm=max(Decimal(0), selected.preburst_depth_mm - supplied.initial_loss_mm),
            operations=(
                *(step for step in selected.operations if step != "STORM_LOSSES_FROM_SAME_LEGACY_DATAHUB_SOURCE"),
                "FULL_STORM_LOSSES_FROM_PROJECT",
            ),
        )
    audit: dict[str, object] = {
        "method": config.loss_profile,
        "loss_basis": "storm",
        "storm_loss_source": config.storm_loss_source,
        "storm_initial_loss_mm": str(selected.storm_initial_loss_mm),
        "burst_initial_loss_mm": None,
        "continuing_loss_mm_per_hour": str(selected.continuing_loss_mm_per_hour),
        "source_storm_initial_loss_mm": str(source_il),
        "source_continuing_loss_mm_per_hour": str(source_cl),
        "preburst_applied_depth_mm": str(selected.preburst_depth_mm),
        "preburst_source_depth_mm": str(selected.source_preburst_depth_mm),
        "preburst_ratio": str(selected.preburst_ratio),
        "preburst_depth_basis": selected.depth_basis,
        "rainfall_basis_total_mm": (
            str(selected.rainfall_basis_total_mm) if selected.rainfall_basis_total_mm is not None else None
        ),
        "preburst_percentile": config.preburst_percentile,
        "preburst_percentile_defaulted": config.preburst_percentile_defaulted,
        "preburst_profile": _profile_audit(config.preburst_profile),
        "preburst_above_storm_il_mm": str(selected.preburst_above_storm_il_mm),
        "excess_policy": "retained_in_complete_storm",
        "preburst_excess_handling": "retained_in_complete_storm",
        "source_sha256": selected.source_sha256,
        "source_profile": selected.source_profile,
        "source_preburst_tag": selected.source_preburst_tag,
        "source_preburst_metadata": dict(selected.source_preburst_metadata),
        "source_loss_metadata": dict(selected.source_loss_metadata),
        "source_preburst_version": dict(selected.source_preburst_metadata).get("Version"),
        "source_loss_version": dict(selected.source_loss_metadata).get("Version"),
        "policy_version": selected.policy_version,
        "operations": [*selected.operations, "COMPLETE_GROSS_RAINFALL_STORM_IL_CL_APPLIED_BY_ENGINE_ONCE"],
    }
    return (
        {
            "initial_loss_mm": str(selected.storm_initial_loss_mm),
            "continuing": str(selected.continuing_loss_mm_per_hour),
        },
        audit,
        selected,
    )


def _prepared_areal_rainfall(
    areal: AreaAdjustedHyetograph, pattern: Pattern, profile: RainfallPreparation
) -> AreaAdjustedHyetograph:
    """Apply an explicit text-depth policy, independently of engine arithmetic.

    The published ARF remains the calculation source. This does not emulate
    native ARF helper arithmetic or claim universal RORBwin formatting parity.
    """
    if profile == "published_decimal":
        return areal
    quantum = Decimal("0.01")
    if any(value != value.quantize(quantum) for value in pattern.increments_percent):
        message = "Written-storm preparation requires source temporal percentages at 0.01% resolution"
        raise ARRFormatError(message)
    total = areal.total_mm.quantize(quantum, rounding=ROUND_HALF_EVEN)
    increments = tuple(total * value / 100 for value in pattern.increments_percent)
    return replace(
        areal,
        total_mm=total,
        increments_mm=increments,
        operations=(*areal.operations, "PUBLISHED_ARF_DEPTH_SERIALIZED_0P01MM_HALF_EVEN"),
    )


def _prepared_event_storm(
    config: DesignConfig,
    areal: AreaAdjustedHyetograph,
    pattern: Pattern,
    selected: PreburstLossSelection | None,
    *,
    subarea_count: int,
    title: str,
) -> tuple[dict[str, object], dict[str, object]]:
    """Represent gross rainfall once; the routed engine alone applies losses.

    Combined STM weights are percentages of the burst, with a complete-storm
    depth. Decimal representation may differ minutely from the intended series;
    retain both rather than treating exported decimals as engine binary storage.
    """
    weights = pattern.increments_percent
    intended = areal.increments_mm
    total = areal.total_mm
    preburst_bins = 0
    if selected is not None:
        profile = config.preburst_profile
        if profile is None or profile.timestep_min != pattern.timestep_min:
            message = "Explicit preburst profile timestep must equal the selected burst timestep; no resampling"
            raise ARRFormatError(message)
        complete = prepend_explicit_preburst(
            areal, selected, percentages=profile.percentages, declared_profile_id=profile.identifier
        )
        # Zero is a valid selected depth, not a positive combined-storm prefix.
        if selected.preburst_depth_mm > 0:
            if areal.total_mm <= 0:
                message = "A combined preburst storm requires a positive design-burst depth"
                raise ARRFormatError(message)
            preburst_bins = len(profile.percentages)
            weights = (
                *(value * 100 / areal.total_mm for value in complete.preburst_increments_mm),
                *pattern.increments_percent,
            )
            intended = complete.combined_gross_increments_mm
            total = complete.combined_gross_total_mm
    denominator = sum(weights, Decimal(0))
    represented = tuple(total * value / denominator for value in weights)
    # Match the prepared TUFLOW writer's exact decimal summation. A default
    # precision sum could hide the representation residual retained below.
    with localcontext(Context(prec=100)):
        represented_total = sum(represented, Decimal(0))
        total_difference = represented_total - total
    step_seconds = pattern.timestep_min * 60
    dry_tail_min = config.dry_tail_min
    if config.calculation_horizon_min is not None:
        dry_tail_min = config.calculation_horizon_min - len(weights) * pattern.timestep_min
        if not config.dry_tail_min <= dry_tail_min <= 10080 or dry_tail_min % pattern.timestep_min:
            message = "Common calculation horizon cannot retain the minimum dry tail on the selected timestep"
            raise ARRFormatError(message)
    calculation_increments = len(weights) + dry_tail_min // pattern.timestep_min
    override: dict[str, object] = {
        "title": title,
        "timestep_hours": str(Decimal(pattern.timestep_min) / Decimal(60)),
        "start_increment": 0,
        "calculation_increments": calculation_increments,
        "percentages": [str(value) for value in weights],
        "depths_mm": [str(total)] * subarea_count,
    }
    if preburst_bins:
        override.update(pattern_basis="combined_preburst_percent", preburst_bins=preburst_bins)
    audit: dict[str, object] = {
        "intended_gross_increments_mm": [str(value) for value in intended],
        "prepared_gross_increments_mm": [str(value) for value in represented],
        "prepared_gross_total_mm": str(represented_total),
        "prepared_total_minus_declared_depth_mm": str(total_difference),
        "prepared_minus_intended_increments_mm": [
            str(prepared - source) for prepared, source in zip(represented, intended, strict=True)
        ],
        "prepared_gross_basis": "decimal_total_times_weight_over_sum_weights_before_engine_storage",
        "time_edges_seconds": list(range(0, (len(weights) + 1) * step_seconds, step_seconds)),
        "preburst_bins": preburst_bins,
        "burst_start_seconds": preburst_bins * step_seconds,
        "rainfall_end_seconds": len(weights) * step_seconds,
        "calculation_end_seconds": calculation_increments * step_seconds,
    }
    return override, audit


def _event(
    config: DesignConfig,
    bom: BoMIFD,
    patterns: PatternSet,
    loaded: LoadedProject,
    legacy: ARRDocument | None,
    *,
    selection: TemporalPatternSelection,
    pattern: Pattern,
    ordinal: int,
    aep_label: str,
    aep_index: int,
    source_ordinal: int,
) -> tuple[ProjectEvent, dict[str, object]]:
    probability = bom.probability(aep_label)
    gross = storm_from_bom(bom, probability, patterns, pattern, convert_intensity=False)
    factor = calculate_arr2019_arf(
        catchment_area_km2=config.catchment_area_km2,
        duration_min=selection.duration_min,
        aep_percent=selection.aep_percent,
        coefficients=published_coefficients(config.arf_region),
    )
    published = apply_arr2019_arf_to_bom_storm(gross, factor)
    areal = _prepared_areal_rainfall(published, pattern, config.rainfall_preparation)
    if config.dry_tail_min % pattern.timestep_min:
        message = "Requested dry tail is not an integer number of selected temporal-pattern timesteps"
        raise ARRFormatError(message)
    losses, loss_audit, preburst = _loss_for_event(
        config, bom, legacy, selection.duration_min, selection.aep_percent, areal, loaded
    )
    event_id = f"arr-d{selection.duration_min}-a{aep_index:02d}-tp{ordinal:02d}"
    override, rainfall_audit = _prepared_event_storm(
        config,
        areal,
        pattern,
        preburst,
        subarea_count=len(loaded.run.storm.subarea_ids),
        title=f"ARR2019 {selection.duration_min} min {aep_label} source TP {pattern.event_id}",
    )
    record: dict[str, object] = {
        "event_id": event_id,
        "status": "ready",
        "duration_min": selection.duration_min,
        "aep_label": aep_label,
        "aep_percent": str(selection.aep_percent),
        "original_tp_id": pattern.event_id,
        "source_order": source_ordinal,
        "ensemble_order": ordinal,
        "tp_label": temporal_pattern_label(ordinal),
        "tp_source_sha256": patterns.source_sha256,
        "pattern_kind": selection.source_kind,
        "tp_region": pattern.region,
        "tp_aep_band": pattern.aep_band,
        "tp_area_bin": pattern.area_bin,
        "timestep_min": pattern.timestep_min,
        "raw_pattern_percent": [str(value) for value in pattern.increments_percent],
        "raw_gross_total_mm": str(gross.total_mm),
        "raw_gross_increments_mm": [str(value) for value in gross.increments_mm],
        "areal_total_mm": str(areal.total_mm),
        "areal_increments_mm": [str(value) for value in areal.increments_mm],
        "published_areal_total_mm": str(published.total_mm),
        "published_areal_increments_mm": [str(value) for value in published.increments_mm],
        "rainfall_preparation": config.rainfall_preparation,
        "prepared_depth_minus_published_mm": str(areal.total_mm - published.total_mm),
        "native_arf_arithmetic_parity": "not_assessed",
        "arf_factor": str(factor.factor),
        "arf_policy_version": factor.policy_version,
        "arf_coefficient_region": factor.region,
        "arf_coefficient_source": factor.coefficient_origin,
        "source_ifd_depth_mm": str(gross.source_rainfall_depth_mm),
        "source_units": bom.rainfall_unit,
        "effective_rainfall_units": "mm",
        **rainfall_audit,
        "loss": loss_audit,
        "engine_loss_application": "once_by_selected_engine",
        "effective_storm": override,
        "effective_losses": losses,
        "operations": list(areal.operations),
        "generated_input_reference_status": "not_assessed",
        "routed_native_reference_status": "not_assessed",
    }
    return ProjectEvent(event_id, storm=override, losses=losses), record


def _cell_failure(
    duration: int, label: str, stage: str, error: Exception, patterns: tuple[Pattern, ...]
) -> tuple[dict[str, object], list[dict[str, object]]]:
    reason = str(error)
    cell: dict[str, object] = {
        "duration_min": duration,
        "aep_label": label,
        "status": "input_error",
        "error_stage": stage,
        "error": reason,
        "expected_count": 10,
        "ready_count": 0,
        "original_tp_ids": [p.event_id for p in patterns],
    }
    records: list[dict[str, object]] = [
        {
            "event_id": None,
            "status": "input_error",
            "duration_min": duration,
            "aep_label": label,
            "original_tp_id": p.event_id,
            "error_stage": stage,
            "error": reason,
        }
        for p in patterns
    ]
    if not records:
        records.append(
            {
                "event_id": None,
                "status": "input_error",
                "duration_min": duration,
                "aep_label": label,
                "original_tp_id": None,
                "error_stage": stage,
                "error": reason,
            }
        )
    return cell, records


def _prepare_cell(
    config: DesignConfig,
    bom: BoMIFD,
    patterns: PatternSet,
    loaded: LoadedProject,
    legacy: ARRDocument | None,
    *,
    duration: int,
    aep_label: str,
    aep_index: int,
    source_orders: dict[Pattern, int],
) -> tuple[dict[str, object], list[ProjectEvent], list[dict[str, object]]]:
    ensemble: TemporalPatternSelection | None = None
    try:
        probability = bom.probability(aep_label)
        if probability.kind != "AEP_PERCENT":
            _fail("Only original BoM percentage AEP labels are supported; EY/ARI are not converted")
        ensemble = select_arr2019_ensemble(
            patterns,
            catchment_area_km2=config.catchment_area_km2,
            duration_min=duration,
            aep_percent=probability.value,
            region=config.temporal_region,
        )
        local: list[ProjectEvent] = []
        records: list[dict[str, object]] = []
        for i, pattern in enumerate(ensemble.patterns, start=1):
            event, audit = _event(
                config,
                bom,
                patterns,
                loaded,
                legacy,
                selection=ensemble,
                pattern=pattern,
                ordinal=i,
                aep_label=aep_label,
                aep_index=aep_index,
                source_ordinal=source_orders[pattern],
            )
            local.append(event)
            records.append(audit)
    except (ARRFormatError, ValueError, ArithmeticError) as exc:
        stage = "ensemble_selection" if ensemble is None else "effective_event_preparation"
        cell, rejected = _cell_failure(duration, aep_label, stage, exc, ensemble.patterns if ensemble else ())
        if ensemble is None:
            # These are *unqualified candidates*, not an accepted ten-member
            # area/frequency selection; their real source IDs are never lost.
            candidates = tuple(
                pattern
                for pattern in patterns.patterns
                if pattern.duration_min == duration and pattern.region == config.temporal_region
            )
            cell["unqualified_source_candidate_ids"] = [pattern.event_id for pattern in candidates]
            cell["unqualified_source_candidate_orders"] = [source_orders[pattern] for pattern in candidates]
            cell["unqualified_source_candidate_count"] = len(candidates)
            rejected[0]["unqualified_source_candidate_ids"] = cell["unqualified_source_candidate_ids"]
        else:
            for ordinal, (record, pattern) in enumerate(zip(rejected, ensemble.patterns, strict=True), start=1):
                record.update(
                    source_order=source_orders[pattern],
                    ensemble_order=ordinal,
                    tp_label=temporal_pattern_label(ordinal),
                    tp_source_sha256=patterns.source_sha256,
                    pattern_kind=ensemble.source_kind,
                    tp_region=pattern.region,
                    tp_aep_band=pattern.aep_band,
                    tp_area_bin=pattern.area_bin,
                )
        return cell, [], rejected
    cell: dict[str, object] = {
        "duration_min": duration,
        "aep_label": aep_label,
        "aep_percent": str(ensemble.aep_percent),
        "status": "ready",
        "expected_count": 10,
        "ready_count": len(local),
        "source_kind": ensemble.source_kind,
        "area_bin": ensemble.area_bin,
        "frequency_band": ensemble.aep_band,
        "original_tp_ids": list(ensemble.event_ids),
        "selection_policy": ensemble.policy_version,
    }
    return cell, local, records


def run_design_batch(
    path: Path, *, native_config: NativeConfiguration | None = None, calculation_horizon_min: int | None = None
) -> DesignBatchResult:
    """Dispatch the existing design batch, optionally declaring a common elapsed calculation horizon.

    The configured dry tail is then a minimum; no rainfall or routing input is silently truncated.
    """
    config = read_design_config(path)
    if calculation_horizon_min is not None:
        horizon = _positive_int(calculation_horizon_min, "Calculation horizon", 20160)
        config = replace(config, calculation_horizon_min=horizon)
    return _run_design_config(config, native_config=native_config)


def _run_design_config(config: DesignConfig, *, native_config: NativeConfiguration | None) -> DesignBatchResult:
    if config.engine.engine == "rorb-cmd" and native_config is None:
        _fail("rorb-cmd requires an explicit native configuration; no Python engine substitution")
    if config.engine.engine != "rorb-cmd" and native_config is not None:
        _fail("Native configuration is only used with rorb-cmd")
    loaded = load_project(config.project)
    _validate_project(config, loaded)
    bom = read_bom_ifd_csv(config.bom_ifd)
    patterns = read_pattern_file(config.temporal_patterns, kind=config.pattern_kind)
    legacy = (
        read_arr_file(config.legacy_arr_txt, legacy_profile="arr2016") if config.legacy_arr_txt is not None else None
    )
    source_orders = {pattern: i for i, pattern in enumerate(patterns.patterns, start=1)}
    if len(source_orders) != len(patterns.patterns):
        _fail("Original temporal pattern identity/order is ambiguous")
    cells: list[dict[str, object]] = []
    events: list[ProjectEvent] = []
    records: list[dict[str, object]] = []
    for duration in config.durations_min:
        for index, label in enumerate(config.aep_labels, start=1):
            cell, selected, member_records = _prepare_cell(
                config,
                bom,
                patterns,
                loaded,
                legacy,
                duration=duration,
                aep_label=label,
                aep_index=index,
                source_orders=source_orders,
            )
            cells.append(cell)
            events.extend(selected)
            records.extend(member_records)
    routed = (
        run_project_events(config.project, events, selection=config.engine, native_config=native_config)
        if events
        else ProjectBatchReport(())
    )
    if len(routed.outcomes) != len(events):
        _fail("Common #119 execution did not return exactly one outcome per materialised event")
    outcomes = {item.event_id: item for item in routed.outcomes}
    if len(outcomes) != len(events):
        _fail("Common #119 execution lost or duplicated an event identity")
    for record in records:
        identifier = record["event_id"]
        if isinstance(identifier, str):
            outcome = outcomes[identifier]
            record["execution_status"] = outcome.status
            record["execution_error_code"] = outcome.diagnostics[0].code if outcome.diagnostics else None
            record["effective_model_sha256"] = outcome.model_sha256
    expected_count = len(config.durations_min) * len(config.aep_labels) * 10
    input_complete = len(events) == expected_count and all(cell["status"] == "ready" for cell in cells)
    succeeded = input_complete and routed.succeeded
    effective: dict[str, object] = {
        "format": EFFECTIVE_FORMAT,
        "schema_version": DESIGN_VERSION,
        "method_profile": config.method_profile,
        "status": "computed_unvalidated" if succeeded else "incomplete",
        "generated_input_reference_status": "not_assessed",
        "routed_native_reference_status": "not_assessed",
        "representative_event_rule": "not_selected_unverified",
        "critical_duration_rule": "not_selected_unverified",
        "source_files": {
            "design_config": {"path": str(config.path), "sha256": config.source_sha256},
            "project": {
                "path": str(config.project),
                "sha256": hashlib.sha256(loaded.original_json_bytes).hexdigest(),
                "original_files": list(loaded.file_hashes),
            },
            "bom_ifd": {
                "path": str(config.bom_ifd),
                "sha256": bom.sha256,
                "units": bom.rainfall_unit,
                "source_system": bom.source_system,
                "issued": bom.issued,
            },
            "temporal_patterns": {
                "path": str(config.temporal_patterns),
                "sha256": patterns.source_sha256,
                "kind": patterns.kind,
                "members": [
                    {"locator": member.locator, "sha256": member.sha256, "byte_length": member.byte_length}
                    for member in patterns.members
                ],
            },
            "legacy_arr": {
                "path": str(config.legacy_arr_txt),
                "sha256": legacy.source.sha256,
                "profile": legacy.source.compatibility_profile,
            }
            if legacy is not None
            else None,
        },
        "selection": {
            "duration_axis_min": list(config.durations_min),
            "aep_label_axis": list(config.aep_labels),
            "catchment_area_km2": str(config.catchment_area_km2),
            "tp_region": config.temporal_region,
            "arf_region": config.arf_region,
            "pattern_kind": config.pattern_kind,
            "dry_tail_min": config.dry_tail_min,
            "calculation_horizon_min": config.calculation_horizon_min,
            "engine": config.engine.engine,
            "numerical_profile": config.engine.numerical_profile,
            "loss_profile": config.loss_profile,
            "rainfall_preparation": config.rainfall_preparation,
            "preburst_percentile": config.preburst_percentile,
            "preburst_percentile_defaulted": config.preburst_percentile_defaulted,
            "loss_mode_defaulted": config.loss_mode_defaulted,
            "preburst_depth_basis": config.preburst_depth_basis,
            "preburst_profile": _profile_audit(config.preburst_profile),
            "storm_loss_source": config.storm_loss_source,
            "excess_policy": (
                "retained_in_complete_storm" if config.loss_profile == "legacy_complete_storm" else config.excess_policy
            ),
        },
        "expected_population": expected_count,
        "prepared_population": len(events),
        "input_population_complete": input_complete,
        "routed_population_complete": routed.succeeded,
        "routing_status_counts": dict(sorted(Counter(outcome.status for outcome in routed.outcomes).items())),
        "cells": cells,
        "members": records,
    }
    event_request: dict[str, object] = {
        "format": REQUEST_FORMAT,
        "schema_version": REQUEST_VERSION,
        "events": [
            {
                "event_id": event.event_id,
                "storm": dict(event.storm) if event.storm is not None else {},
                **({"losses": dict(event.losses)} if event.losses is not None else {}),
            }
            for event in events
        ],
    }
    return DesignBatchResult(effective, event_request, routed, succeeded)


def build_design_tuflow_rainfall(
    result: DesignBatchResult, event_id: str, *, use_tp_label: bool = False
) -> PreparedRainfallBoundary:
    """Export one already-prepared gross event without regenerating rain or applying losses.

    The member audit binds storm losses, percentile, profile and burst offset.
    TUFLOW receives decimal represented rainfall; engine binary storage and
    TUFLOW's loss arithmetic are separate, not claimed numerically equivalent.
    """
    records = cast("list[dict[str, object]]", result.effective["members"])
    matches = [record for record in records if record.get("event_id") == event_id and record.get("status") == "ready"]
    if len(matches) != 1:
        _fail("TUFLOW export requires exactly one prepared event_id")
    record = matches[0]
    edges = record["time_edges_seconds"]
    increments = record["prepared_gross_increments_mm"]
    if not isinstance(edges, list) or any(type(value) is not int for value in cast("list[object]", edges)):
        _fail("Prepared event has invalid integer-second time edges")
    if not isinstance(increments, list) or any(
        not isinstance(value, str) for value in cast("list[object]", increments)
    ):
        _fail("Prepared event has invalid decimal gross rainfall")
    return build_prepared_tuflow_rainfall(
        kind="gross",
        columns=(str(record["tp_label"]) if use_tp_label else event_id,),
        time_edges_seconds=cast("list[int]", edges),
        depths_mm=(tuple(Decimal(value) for value in cast("list[str]", increments)),),
    )


def _json_text(data: dict[str, object]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def _loss_summary(record: dict[str, object]) -> str:
    loss = cast("dict[str, object]", record["loss"])
    selected = loss.get("preburst_percentile")
    default = " (default)" if loss.get("preburst_percentile_defaulted") else ""
    return (
        f"{record['tp_label']} (ARR event {record['original_tp_id']}; {record['event_id']}): "
        f"{loss['method']}; preburst percentile={selected}{default}; "
        f"PB={loss['preburst_applied_depth_mm']} mm ({loss['preburst_depth_basis']}); "
        f"source PB={loss['preburst_source_depth_mm']} mm; ratio={loss['preburst_ratio']}; "
        f"loss source={loss['storm_loss_source']}; basis={loss['loss_basis']}; "
        f"storm IL={loss['storm_initial_loss_mm']} mm; burst IL={loss['burst_initial_loss_mm']}; "
        f"CL={loss['continuing_loss_mm_per_hour']} mm/h; excess={loss['preburst_excess_handling']}; "
        f"burst start={record['burst_start_seconds']} s; "
        f"source={loss.get('source_profile')}/{loss.get('policy_version')}/{loss['source_sha256']}; "
        f"source versions PB/loss={loss.get('source_preburst_version')}/{loss.get('source_loss_version')}; "
        f"profile={json.dumps(loss.get('preburst_profile'), ensure_ascii=False, sort_keys=True)}"
    )


def design_summary(result: DesignBatchResult) -> str:
    """Short overall status; full generated-input and routed evidence live in separate files."""
    effective = result.effective
    lines = [
        "ARR2019 deterministic design rainfall (BoM / published ARF)",
        f"Method: {effective['method_profile']}",
        f"Input: {effective['prepared_population']}/{effective['expected_population']} events prepared",
        f"Input population complete: {effective['input_population_complete']}",
        f"Routed events: {len(result.routed.outcomes)}",
        f"Routed statuses: {effective['routing_status_counts']}",
        f"Overall: {'computed_unvalidated' if result.succeeded else 'incomplete'}",
        "Generated-input reference acceptance: not assessed",
        "Routed original-native parity: not assessed",
        "Critical duration/representative event: not selected (rule unverified)",
    ]
    lines.extend(
        f"FAILED {cell['duration_min']} min / {cell['aep_label']}: {cell['error']}"
        for cell in cast("list[dict[str, object]]", effective["cells"])
        if cell["status"] != "ready"
    )
    lines.extend(
        _loss_summary(record)
        for record in cast("list[dict[str, object]]", effective["members"])
        if record["status"] == "ready"
    )
    return "\n".join(lines) + "\n"


def _design_csv(result: DesignBatchResult) -> str:
    """Append producer loss provenance without changing the common routed CSV contract."""
    records = cast("list[dict[str, object]]", result.effective["members"])
    members = {str(record["event_id"]): record for record in records if record["status"] == "ready"}
    tp_fields = (
        "tp_label",
        "original_tp_id",
        "source_order",
        "ensemble_order",
        "duration_min",
        "aep_label",
        "pattern_kind",
        "tp_region",
        "tp_aep_band",
        "tp_area_bin",
        "tp_source_sha256",
    )
    source = csv.DictReader(io.StringIO(result.routed.to_csv()))
    fields = (
        "method",
        "preburst_percentile",
        "preburst_percentile_defaulted",
        "preburst_applied_depth_mm",
        "preburst_source_depth_mm",
        "preburst_ratio",
        "preburst_depth_basis",
        "storm_loss_source",
        "loss_basis",
        "storm_initial_loss_mm",
        "burst_initial_loss_mm",
        "continuing_loss_mm_per_hour",
        "preburst_excess_handling",
        "source_sha256",
        "source_profile",
        "policy_version",
        "source_preburst_version",
        "source_loss_version",
    )
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=(
            *(source.fieldnames or ()),
            *tp_fields,
            *(f"design_{field}" for field in fields),
            "design_preburst_profile_id",
        ),
        lineterminator="\n",
    )
    writer.writeheader()
    for row in source:
        member = members.get(row["event_id"], {})
        loss = cast("dict[str, object]", member.get("loss", {}))
        profile = cast("dict[str, object]", loss.get("preburst_profile") or {})
        writer.writerow(
            {
                **row,
                **{field: member.get(field) for field in tp_fields},
                **{f"design_{field}": loss.get(field) for field in fields},
                "design_preburst_profile_id": profile.get("id"),
            }
        )
    return output.getvalue()


def write_design_outputs(prefix: Path, result: DesignBatchResult) -> tuple[Path, ...]:
    """Write six text artifacts with exclusive create; roll back only our own files."""
    contents = (
        (".effective.json", _json_text(result.effective)),
        (".events.json", _json_text(result.event_request)),
        (".json", result.routed.to_json()),
        (".csv", _design_csv(result)),
        (".txt", result.routed.to_text() + "\n" + design_summary(result)),
        (".summary.txt", design_summary(result)),
    )
    paths = tuple(Path(f"{prefix}{suffix}") for suffix, _ in contents)
    if any(path.exists() or path.is_symlink() for path in paths):
        _fail("One or more output destinations already exist; no files overwritten")
    created: list[Path] = []
    try:
        for (_, text), path in zip(contents, paths, strict=True):
            with path.open("xb") as stream:
                created.append(path)
                stream.write(text.encode("utf-8"))
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return paths


def main(argv: list[str] | None = None) -> int:
    """Run a deterministic source-configured ensemble without a native executable."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.arr_design_batch")
    parser.add_argument("config", type=Path, help="bounded design-rainfall JSON configuration")
    parser.add_argument("output_prefix", type=Path, help="new exclusive output prefix")
    parser.add_argument("--native-config", type=Path, help="explicit local executable profile for rorb-cmd")
    parser.add_argument(
        "--calculation-horizon-min", type=int, help="common elapsed horizon; configured tail is minimum"
    )
    try:
        options = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        config = read_design_config(options.config)
        defaulted = " (default)" if config.preburst_percentile_defaulted else ""
        print(
            f"Resolved loss method: {config.loss_profile}; "
            f"preburst percentile: {config.preburst_percentile}{defaulted}; "
            f"depth basis: {config.preburst_depth_basis}; storm loss source: {config.storm_loss_source}",
            flush=True,
        )
        if options.calculation_horizon_min is not None:
            horizon = _positive_int(options.calculation_horizon_min, "Calculation horizon", 20160)
            config = replace(config, calculation_horizon_min=horizon)
        native = NativeConfiguration.from_file(options.native_config) if options.native_config is not None else None
        result = _run_design_config(config, native_config=native)
        write_design_outputs(options.output_prefix, result)
    except (DesignConfigError, ARRFormatError, OSError, ValueError, TypeError) as exc:
        print(f"Design rainfall batch failed: {exc}", file=sys.stderr)
        return 2
    print(design_summary(result), end="")
    return 0 if result.succeeded else 2


if __name__ == "__main__":
    raise SystemExit(main())
