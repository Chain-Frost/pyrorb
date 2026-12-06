"""Bridge #146's canonical persisted draws into #149 explicit, replayable events.

No stochastic law, IFD interpolation, numerical engine, or alternate sample
schema is implemented here. The #146 package module is loaded only when the
staged sampling implementation is installed.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Never, Protocol, cast

from .arr_arf import CMD_DIVISION_ARF_POLICY, EXTENDED_MC_ARF_POLICY
from .arr_design_batch import PreburstProfile, read_arr_loss_config
from .arr_import import read_arr_file
from .arr_losses import PreburstLossSelection, select_legacy_preburst_loss
from .arr_patterns import PatternKind, PatternSet, read_pattern_file
from .bom_ifd import BoMIFD, read_bom_ifd_csv
from .engine_types import EngineSelection
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MC_ARR_DECIMAL_CONTEXT,
    MC_SAMPLE_DECIMAL_CONTEXT,
    EffectiveMCEvent,
    LossPolicy,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    NativeSampleDraw,
    PreparedARRMaterialiser,
    build_mc_float64_context,
    is_contained_mc_source,
    preparation_model_sha256,
    require_mc_preparation,
    sha256_file,
    write_effective_request,
)
from .monte_carlo_native_sampling import NATIVE_SAMPLING_POLICY, NO_PREBURST_POLICY, NativeSamplingContext
from .monte_carlo_plan import (
    NATIVE_RAINFALL_PROFILE,
    native_areal_tp_bin,
    native_ifd_anchor_tokens,
    native_ifd_from_bom,
)
from .preparation_profile import DECIMAL_PREPARATION, FLOAT64_PREPARATION, PreparationProfile
from .project_json import LoadedProject, SourceFile, load_project
from .rorb_model import RunModel
from .rorbwin_preburst import GSAMZone

MAX_SPEC_BYTES = 2 * 1024 * 1024
_ADOPTED_ARF = "catchment-wide-once-after-sampling-by-event-owner"
_ADOPTED_PREBURST = NO_PREBURST_POLICY


@dataclass(frozen=True, slots=True)
class _PreparedPreburst:
    policy: LossPolicy = "none"
    selection: PreburstLossSelection | None = None
    ratio_basis: bool = False
    profile: PreburstProfile | None = None
    sources: tuple[SourceFile, ...] = ()
    rorbwin_default_zone: GSAMZone | None = None


class SamplePlanView(Protocol):
    plan_id: str
    population_id: str
    parent_plan_id: str | None

    def spec(self) -> dict[str, object]: ...

    def to_dict(self) -> dict[str, object]: ...


class SavedSampleView(Protocol):
    plan_id: str
    sample_id: str
    scenario_id: str
    duration_min: int
    stratum_id: str
    aep_fraction: Decimal
    event_probability_weight: Decimal
    gross_ifd_depth_mm: Decimal
    tp_bin_id: str
    tp_event_id: str
    tp_source_order: int
    storm_initial_loss_mm: Decimal
    rainfall_normal_z: Decimal | None
    tp_pool_rank: int | None
    storm_il_ratio_to_median: Decimal | None


class _PlanFactory(Protocol):
    def create(self, spec: dict[str, object]) -> SamplePlanView: ...


class _SampleApi(Protocol):
    SamplePlan: _PlanFactory

    def iter_plan_samples(self, plan: SamplePlanView) -> Iterator[SavedSampleView]: ...

    def write_sample_plan(self, prefix: Path, plan: SamplePlanView) -> tuple[Path, Path]: ...

    def read_sample_plan(self, path: Path) -> SamplePlanView: ...

    def iter_saved_sample_records(
        self, path: Path, plan: SamplePlanView, *, require_complete: bool = True
    ) -> Iterator[SavedSampleView]: ...

    BOM2016_EXTENDED_IFD_PROFILE: str

    def ifd_from_bom(
        self, source: BoMIFD, duration_min: int, *, extended_probabilities: bool = False
    ) -> dict[str, object]: ...


def _fail(message: str) -> Never:
    raise MCInputError(message)


def _sample_api() -> _SampleApi:
    try:
        module = importlib.import_module("pyrorb.monte_carlo_plan")
    except ModuleNotFoundError as exc:
        message = "The #146 sample-plan package must be staged/installed before plan creation or preparation"
        raise MCInputError(message) from exc
    return cast("_SampleApi", module)


def _obj(raw: object, label: str) -> dict[str, object]:
    if not isinstance(raw, dict):
        _fail(f"{label} must be an object from the accepted #146 plan")
    return cast("dict[str, object]", raw)


def _list(raw: object, label: str) -> list[object]:
    if not isinstance(raw, list):
        _fail(f"{label} must be an ordered list from the accepted #146 plan")
    return cast("list[object]", raw)


def _text(raw: object, label: str) -> str:
    if not isinstance(raw, str) or not raw or raw != raw.strip() or any(ord(c) < 32 for c in raw):
        _fail(f"Invalid plan field {label}")
    return raw


def _decimal(raw: object, label: str) -> Decimal:
    if not isinstance(raw, str):
        _fail(f"Plan {label} must preserve an exact decimal string")
    try:
        value = Decimal(raw)
    except ArithmeticError as exc:
        message = f"Invalid plan decimal for {label}"
        raise MCInputError(message) from exc
    if not value.is_finite():
        _fail(f"Nonfinite plan decimal {label}")
    return value


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"Duplicate sample-plan config key: {key}")
        result[key] = value
    return result


def _bad_constant(value: str) -> Never:
    _fail(f"Nonstandard sample-plan JSON constant: {value}")


def read_plan_spec(spec_path: Path) -> SamplePlanView:
    """Read and validate a plan specification using the canonical sampler."""
    if spec_path.stat().st_size > MAX_SPEC_BYTES:
        _fail("Sample-plan config exceeds 2 MiB")
    content = spec_path.read_bytes()
    if not content or len(content) > MAX_SPEC_BYTES:
        _fail("Empty or oversized sample-plan config")
    try:
        raw: object = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_pairs, parse_constant=_bad_constant)
    except (UnicodeError, TypeError, ValueError) as exc:
        message = "Malformed sample-plan JSON"
        raise MCInputError(message) from exc
    return _sample_api().SamplePlan.create(_obj(raw, "sample-plan spec"))


def create_saved_sample_plan(spec_path: Path, prefix: Path) -> tuple[Path, Path]:
    """Persist an explicit sample population for replay."""
    plan = read_plan_spec(spec_path)
    return _sample_api().write_sample_plan(prefix, plan)


def _source_files(spec: dict[str, object], source_root: Path, paths: Mapping[str, Path]) -> tuple[SourceFile, ...]:
    hashed = _obj(spec["sources"], "sources")
    if set(paths) != set(hashed):
        _fail("All and only original plan source roles must have explicit file paths")
    parent = source_root.absolute()
    result: list[SourceFile] = []
    for role, stored in hashed.items():
        path = paths[role].absolute()
        if not is_contained_mc_source(path, parent):
            _fail(f"Original #146 source {role} is a symlink, absent or outside effective-request directory")
        if sha256_file(path) != stored:
            _fail(f"Original #146 source hash does not match supplied {role} bytes")
        try:
            relative = path.relative_to(parent).as_posix()
        except ValueError:
            _fail("Original source files must be within the effective-request directory")
        result.append(SourceFile(relative, _text(stored, f"sources.{role}")))
    return tuple(result)


def _read_bound_patterns(path: Path, kind: PatternKind, expected_sha256: str) -> PatternSet:
    patterns = read_pattern_file(path, kind=kind)
    if patterns.source_sha256 != expected_sha256:
        _fail("Temporal-pattern source changed after the saved sample-plan source check")
    return patterns


def _prepared_member_sources(patterns: PatternSet, reference_path: Path, source_root: Path) -> tuple[SourceFile, ...]:
    """Bind prepared resource payloads to every effective request, including Decimal replay."""
    if patterns.prepared is None:
        return ()
    parent = source_root.absolute()
    result: list[SourceFile] = []
    for member in patterns.members:
        path = reference_path.absolute().parent / member.locator
        if not is_contained_mc_source(path, parent) or sha256_file(path) != member.sha256:
            _fail("Prepared temporal-pattern resource changed or is outside the effective-request directory")
        result.append(SourceFile(path.relative_to(parent).as_posix(), member.sha256))
    return tuple(result)


def _check_fixed(spec: dict[str, object], model: RunModel) -> None:
    parameters = model.parameters
    if (
        not parameters.lumped_kc
        or len(parameters.routing) != 1
        or parameters.num_isa != 1
        or parameters.loss_model != 1
        or len(parameters.losses) != 1
    ):
        _fail("First MC subset requires one fixed lumped kc/m and pervious IL/CL")
    routing = parameters.routing[0]
    fixed = {
        "kc": routing.kc,
        "m": routing.m,
        "continuing": parameters.losses[0].continuing,
    }
    for item in _list(spec["fixed_parameters"], "fixed_parameters"):
        entry = _obj(item, "fixed parameter")
        name = _text(entry["name"], "fixed parameter name")
        if name not in fixed or _decimal(entry["value"], name) != fixed[name]:
            _fail("Plan-fixed routing/loss parameter differs from the selected project")


def _allocations(spec: dict[str, object]) -> tuple[MCAllocation, ...]:
    scenario = _text(spec["scenario_id"], "scenario_id")
    duration = cast("int", spec["duration_min"])
    result: list[MCAllocation] = []
    for item in _list(spec["strata"], "strata"):
        entry = _obj(item, "stratum")
        result.append(
            MCAllocation(
                scenario,
                duration,
                _text(entry["id"], "stratum ID"),
                _decimal(entry["probability_mass"], "stratum probability mass"),
                cast("int", entry["count"]),
            )
        )
    return tuple(result)


def _policy_id(spec: dict[str, object]) -> str:
    policy = _obj(spec["policy"], "policy")
    name = _text(policy["id"], "policy ID")
    version = _text(policy["version"], "policy version")
    return name if name.endswith(f"/{version}") else f"{name}/{version}"


def _check_depth_source(api: _SampleApi, spec: dict[str, object], ifd_path: Path) -> BoMIFD:
    duration = cast("int", spec["duration_min"])
    bom = read_bom_ifd_csv(ifd_path)
    if bom.sha256 != _obj(spec["sources"], "sources")["ifd"]:
        _fail("BoM IFD bytes differ from the saved sample-plan source")
    ifd = _obj(spec["ifd"], "IFD")
    profile = ifd.get("interpolation")
    if profile == "z_linear_depth_v1":
        candidate = api.ifd_from_bom(bom, duration)
    elif profile == api.BOM2016_EXTENDED_IFD_PROFILE:
        candidate = api.ifd_from_bom(bom, duration, extended_probabilities=True)
    elif profile == NATIVE_RAINFALL_PROFILE:
        candidate = native_ifd_from_bom(bom, duration)
    else:
        _fail("Unsupported saved-plan BoM source probability profile")
    if (
        candidate["interpolation"] != profile
        or candidate["points"] != ifd.get("points")
        or (profile == NATIVE_RAINFALL_PROFILE and candidate["source_id"] != ifd.get("source_id"))
    ):
        _fail("Plan IFD anchors are not the source-backed #146 z-linear BoM depth table")

    return bom


def _preburst_config(path: Path, source_root: Path, duration: int, bom: BoMIFD) -> _PreparedPreburst:
    parent = source_root.absolute()
    path = path.absolute()
    if not is_contained_mc_source(path, parent) or path.stat().st_size > MAX_SPEC_BYTES:
        _fail("Preburst configuration must be a contained file no larger than 2 MiB")
    data = path.read_bytes()
    if not data or len(data) > MAX_SPEC_BYTES:
        _fail("Empty or oversized preburst configuration")
    raw = _obj(json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs, parse_constant=_bad_constant), "preburst")
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        loss = read_arr_loss_config(path, raw.get("loss"))
    config_source = SourceFile(path.relative_to(parent).as_posix(), hashlib.sha256(data).hexdigest())
    if loss.mode == "project_il_cl":
        if set(raw) != {"loss"}:
            _fail("No-preburst project_il_cl requires only loss.mode")
        return _PreparedPreburst(sources=(config_source,))
    if set(raw) != {"table_aep_percent", "loss"} or loss.source is None or loss.percentile is None:
        _fail("ARR preburst requires a fixed table_aep_percent and a loss configuration")
    if loss.storm_loss_source == "arr":
        _fail("MC preburst uses sampled full storm IL and plan-fixed project CL")
    if not is_contained_mc_source(loss.source, parent):
        _fail("Preburst ARR source must be within the effective-request directory")
    document = read_arr_file(loss.source, legacy_profile="arr2016")
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        selected = select_legacy_preburst_loss(
            document,
            duration_min=duration,
            aep_percent=_decimal(raw["table_aep_percent"], "table_aep_percent"),
            percentile=loss.percentile,
            method="explicit_preburst",
        )
    if (bom.latitude, bom.longitude) != (selected.requested_latitude, selected.requested_longitude):
        _fail("BoM and ARR preburst requested points differ")
    policy: LossPolicy = "complete_storm"
    if loss.mode != "legacy_complete_storm":
        policy = "subtract_clamp" if loss.excess_policy == "clamp_burst_il_to_zero" else "subtract_reject"
    return _PreparedPreburst(
        policy,
        selected,
        loss.depth_basis == "ratio_x_areal_reduced_design_depth" or loss.mode == "legacy_ratio_areal_burst_only",
        loss.profile,
        (config_source, SourceFile(loss.source.relative_to(parent).as_posix(), selected.source_sha256)),
        loss.rorbwin_default_zone,
    )


def _materialised(
    records: Iterable[SavedSampleView],
    *,
    model: RunModel,
    patterns: PatternSet,
    strata: tuple[MCAllocation, ...],
    bom_sha256: str,
    arf_region: str,
    dry_tail_min: int,
    preburst: _PreparedPreburst,
    preparation_profile: PreparationProfile = DECIMAL_PREPARATION,
    allow_research: bool = False,
    production_engineering: bool = False,
    extended_arf: bool = False,
    division_edges: dict[str, Decimal] | None = None,
    native_sampling: NativeSamplingContext | None = None,
) -> Iterator[EffectiveMCEvent]:
    materialiser: PreparedARRMaterialiser | None = None
    allocation = {item.stratum_id: item for item in strata}
    for record in records:
        planned = allocation.get(record.stratum_id)
        if planned is None or record.plan_id == "" or record.event_probability_weight <= 0:
            _fail("Sample belongs to an unknown or unallocated plan stratum")
        if (
            record.scenario_id != planned.scenario_id
            or record.duration_min != planned.duration_min
            or planned.planned_samples <= 0
        ):
            _fail("Sample scenario/duration/stratum allocation differs from its plan")
        with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
            aep_percent = record.aep_fraction * 100
        if materialiser is None:
            materialiser = PreparedARRMaterialiser(
                model=model,
                pattern_set=patterns,
                bom_source_sha256=bom_sha256,
                arf_region=arf_region,
                dry_tail_min=dry_tail_min,
                preburst_depth_mm=Decimal(0),
                preburst_policy=preburst.policy,
                preburst_selection=preburst.selection,
                preburst_ratio_basis=preburst.ratio_basis,
                preburst_profile=preburst.profile,
                rorbwin_default_zone=preburst.rorbwin_default_zone,
                preparation_profile=preparation_profile,
                allow_research=allow_research,
                production_engineering=production_engineering,
                extended_arf=extended_arf,
                native_sampling=native_sampling,
            )
        event = materialiser.materialise(
            pattern_source_order=record.tp_source_order,
            expected_original_tp_id=record.tp_event_id,
            tp_bin_id=record.tp_bin_id,
            sample_id=record.sample_id,
            scenario_id=record.scenario_id,
            stratum_id=record.stratum_id,
            stratum_mass=planned.probability_mass,
            stratum_size=planned.planned_samples,
            division_aep_percent=None if division_edges is None else division_edges[record.stratum_id],
            rainfall_aep_percent=aep_percent,
            gross_depth_mm=record.gross_ifd_depth_mm,
            storm_initial_loss_mm=record.storm_initial_loss_mm,
            native_draw=_native_draw(record) if native_sampling is not None else None,
        )
        if event.probability_weight != record.event_probability_weight:
            _fail("The submitted B sample has a stale weight from a different plan revision")
        yield event


def _native_draw(record: SavedSampleView) -> NativeSampleDraw:
    if record.rainfall_normal_z is None or record.tp_pool_rank is None or record.storm_il_ratio_to_median is None:
        _fail("Native saved sample lacks its explicit normal coordinate, pool rank or IL factor")
    return NativeSampleDraw(record.rainfall_normal_z, record.tp_pool_rank, record.storm_il_ratio_to_median)


def _native_context(
    spec: dict[str, object], source: PatternSet, area_km2: Decimal, arf_region: str, dry_tail_min: int
) -> NativeSamplingContext:
    duration = cast("int", spec["duration_min"])
    pool_area = _decimal(spec["tp_pool_area_km2"], "explicit TP pool area")
    bins = _list(spec["tp_bins"], "TP bins")
    pool = _obj(bins[0], "native areal pool")
    if pool != native_areal_tp_bin(
        source,
        duration,
        pool_area,
        _decimal(pool["aep_lower"], "pool lower AEP"),
        _decimal(pool["aep_upper"], "pool upper AEP"),
    ):
        _fail("Native areal pool must match the complete ordered source group")
    for member in _list(pool["choices"], "pool choices"):
        order = cast("int", _obj(member, "pool choice")["source_order"])
        if dry_tail_min % source.patterns[order - 1].timestep_min:
            _fail("Dry tail must divide exactly by every selected temporal-pattern timestep")
    anchors = native_ifd_anchor_tokens(_obj(spec["ifd"], "IFD"))
    loss = _obj(spec["loss"], "native loss")
    stochastic = loss["mode"] == "empirical_scaled_storm_il"
    fixed = {
        row["name"]: row["value"]
        for row in (_obj(item, "fixed parameter") for item in _list(spec["fixed_parameters"], "fixed parameters"))
        if isinstance(row["name"], str)
    }
    result = NativeSamplingContext.from_dict(
        {
            "arf": spec["native_arf"],
            "configured_il_mm": loss["median_storm_il_mm" if stochastic else "storm_il_mm"],
            "continuing_loss_mm_h": fixed["continuing"],
            "stochastic_il": stochastic,
            "area_km2": str(area_km2),
            "tp_pool_area_km2": format(pool_area, ".0f"),
            "tp_source_sha256": source.source_sha256,
            "ifd_source_sha256": _obj(spec["sources"], "sources")["ifd"],
            "ifd_anchors": [list(anchor) for anchor in anchors],
        }
    )
    if result.arf.region != arf_region:
        _fail("Requested ARF region differs from the plan's explicitly selected native coefficient region")
    return result


def _division_edges(
    spec: dict[str, object], selection: EngineSelection, profile: PreparationProfile
) -> dict[str, Decimal] | None:
    if spec["arf_policy"] != CMD_DIVISION_ARF_POLICY:
        return None
    if selection.engine not in {"python-cmd", "rorb-cmd"} or profile != DECIMAL_PREPARATION:
        _fail("Division ARF preparation requires a CMD engine and Decimal preparation")
    edges: dict[str, Decimal] = {}
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        for item in _list(spec["strata"], "strata"):
            row = _obj(item, "stratum")
            edges[_text(row["id"], "stratum ID")] = _decimal(row["aep_upper"], "frequent division edge") * 100
    return edges


def prepare_saved_sample_plan(
    project_path: Path,
    plan_path: Path,
    samples_path: Path,
    request_path: Path,
    *,
    ifd_path: Path,
    patterns_path: Path,
    arf_region: str,
    dry_tail_min: int,
    loss_source_path: Path | None = None,
    preburst_config_path: Path | None = None,
    preparation_profile: PreparationProfile | None = None,
    allow_research: bool = False,
    selection: EngineSelection | None = None,
) -> MCRequestHeader:
    """Persist storms from previously saved draws for restart and replay."""
    if preparation_profile is not None:
        require_mc_preparation(
            preparation_profile,
            allow_research=allow_research,
            production_engineering=selection is not None and selection.engine == "python" and not allow_research,
        )
    api = _sample_api()
    plan = api.read_sample_plan(plan_path)
    header, events = prepare_mc_stream(
        load_project(project_path),
        plan,
        request_path.parent,
        ifd_path=ifd_path,
        patterns_path=patterns_path,
        arf_region=arf_region,
        dry_tail_min=dry_tail_min,
        loss_source_path=loss_source_path,
        preburst_config_path=preburst_config_path,
        preparation_profile=preparation_profile,
        allow_research=allow_research,
        selection=selection,
        records=api.iter_saved_sample_records(samples_path, plan),
    )
    write_effective_request(request_path, header, events, allow_research=allow_research)
    return header


def prepare_mc_stream(
    loaded: LoadedProject,
    plan: SamplePlanView,
    source_root: Path,
    *,
    ifd_path: Path,
    patterns_path: Path,
    arf_region: str,
    dry_tail_min: int,
    loss_source_path: Path | None = None,
    preburst_config_path: Path | None = None,
    preparation_profile: PreparationProfile | None = None,
    allow_research: bool = False,
    selection: EngineSelection | None = None,
    records: Iterator[SavedSampleView] | None = None,
) -> tuple[MCRequestHeader, Iterator[EffectiveMCEvent]]:
    """Prepare typed events lazily from generated or saved draws."""
    api = _sample_api()
    spec = plan.spec()
    if (
        spec["arf_policy"] not in (_ADOPTED_ARF, EXTENDED_MC_ARF_POLICY, CMD_DIVISION_ARF_POLICY)
        or spec["preburst_policy"] != _ADOPTED_PREBURST
    ):
        _fail("Unrecognised plan ARF or storm/burst loss preparation policy")
    extended_arf = spec["arf_policy"] in (EXTENDED_MC_ARF_POLICY, CMD_DIVISION_ARF_POLICY)
    native = _policy_id(spec) == NATIVE_SAMPLING_POLICY
    if extended_arf and not native and spec["arf_policy"] != _policy_id(spec):
        _fail("Extended MC ARF requires the matching distinct policy ID")
    if extended_arf and preburst_config_path is not None:
        _fail("Extended MC ARF currently requires the explicit no-preburst case")
    # Use one source-model snapshot to check plan-fixed kc/m, derive ARF
    # and bind the prepared request to the routed computational model.
    model = loaded.run
    selected = loaded.project.engine if selection is None else selection
    production_engineering = selected.engine == "python" and not allow_research
    expected_profile = FLOAT64_PREPARATION if production_engineering else DECIMAL_PREPARATION
    profile = expected_profile if preparation_profile is None else preparation_profile
    if not allow_research and profile != expected_profile:
        _fail("Saved-plan preparation profile is incompatible with the selected production MC engine")
    require_mc_preparation(profile, allow_research=allow_research, production_engineering=production_engineering)
    division_edges = _division_edges(spec, selected, profile)
    _check_fixed(spec, model)
    bom = _check_depth_source(api, spec, ifd_path)
    original_paths: dict[str, Path] = {"ifd": ifd_path, "temporal_patterns": patterns_path}
    if loss_source_path is not None:
        original_paths["initial_loss"] = loss_source_path
    sources = _source_files(spec, source_root, original_paths)
    allocations = _allocations(spec)
    manifest = _obj(plan.to_dict()["domain"], "sampling domain")
    modelled = _decimal(manifest["modelled_mass"], "modelled mass")
    lower = _decimal(manifest["lower_unmodelled_mass"], "rare unmodelled mass")
    upper = _decimal(manifest["upper_unmodelled_mass"], "frequent unmodelled mass")
    if (
        not extended_arf
        and _obj(spec["ifd"], "IFD").get("interpolation") != "z_linear_depth_v1"
        and (lower < Decimal("0.01") or upper < Decimal("0.5"))
    ):
        _fail("Wider rainfall routing requires the explicit extended ARF preparation policy")
    scenario = _text(spec["scenario_id"], "scenario")
    duration = cast("int", spec["duration_min"])
    preburst = (
        _preburst_config(preburst_config_path, source_root, duration, bom)
        if preburst_config_path is not None
        else _PreparedPreburst()
    )
    if preburst.rorbwin_default_zone is not None and profile != DECIMAL_PREPARATION:
        _fail("RORBwin default preburst requires Decimal written complete storm")
    event_count = sum(item.planned_samples for item in allocations)
    if not event_count:
        _fail("This execution boundary needs at least one planned sample; zero-allocation mass remains explicit")
    original_hashes = _obj(spec["sources"], "sources")
    pattern_hash = cast("str", original_hashes["temporal_patterns"])
    bom_hash = cast("str", original_hashes["ifd"])
    context = (
        build_mc_float64_context(
            model,
            pattern_source_sha256=pattern_hash,
            bom_source_sha256=bom_hash,
            arf_region=arf_region,
            dry_tail_min=dry_tail_min,
            preburst_policy=preburst.policy,
            preburst_selection=preburst.selection,
            preburst_ratio_basis=preburst.ratio_basis,
            preburst_profile=preburst.profile,
            production_engineering=production_engineering,
            extended_arf=extended_arf,
        )
        if profile == FLOAT64_PREPARATION
        else None
    )
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        area_km2 = sum((s.area_km2 for s in model.catchment.subareas), Decimal(0))
    kind: PatternKind = "point" if not native and area_km2 < 75 else "areal"
    patterns = _read_bound_patterns(patterns_path, kind, pattern_hash)
    sources += _prepared_member_sources(patterns, patterns_path, source_root)
    native_sampling = _native_context(spec, patterns, area_km2, arf_region, dry_tail_min) if native else None
    header = MCRequestHeader(
        plan_sha256=plan.plan_id,
        policy_id=_policy_id(spec) if preburst.selection is None else CONDITIONAL_PREBURST_POLICY,
        source_files=tuple(dict.fromkeys((*sources, *preburst.sources))),
        populations=(MCPopulation(scenario, duration, modelled, lower, upper),),
        event_count=event_count,
        preparation_model_sha256=preparation_model_sha256(model),
        strata=allocations,
        sample_population_id=plan.population_id,
        parent_plan_sha256=plan.parent_plan_id,
        preparation_profile=profile,
        float64_context=context,
        native_sampling=native_sampling,
    )
    if records is None:
        records = api.iter_plan_samples(plan)
    events = _materialised(
        records,
        model=model,
        patterns=patterns,
        strata=allocations,
        bom_sha256=bom_hash,
        arf_region=arf_region,
        dry_tail_min=dry_tail_min,
        preburst=preburst,
        preparation_profile=profile,
        allow_research=allow_research,
        production_engineering=production_engineering,
        extended_arf=extended_arf,
        division_edges=division_edges,
        native_sampling=native_sampling,
    )
    return header, events
