"""In-memory Python-CMD execution of the supported original saved Monte Carlo profile."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from itertools import chain, groupby, tee
from pathlib import Path
from typing import TYPE_CHECKING, cast

from ryan_hydrology.bom_ifd import parse_bom_ifd_csv

from .arr_arf import PreparedARR2019ARF, calculate_saved_rorbwin_short_filter_arf, legacy_datahub_coefficients
from .arr_import import parse_arr_txt
from .arr_patterns import parse_pattern_csv
from .arr_selection import arr2019_area_bin
from .cmd_engine import cmd_implementation_identity
from .monte_carlo_effective import MC_ARR_DECIMAL_CONTEXT, MC_SAMPLE_DECIMAL_CONTEXT, MCInputError, event_id_for_sample
from .monte_carlo_native_frequency import (
    NATIVE_FREQUENCY_POLICY,
    NativeFrequencyAnchor,
    NativeFrequencyDivision,
    NativeFrequencyMetadata,
    native_frequency,
)
from .monte_carlo_native_sampling import NativeARFSelection, NativeMCPreburstRatios
from .monte_carlo_plan import create_native_areal_sample_plan, iter_plan_samples, native_division_depth_bounds
from .project_batch import ProjectEvent, prepare_project_events
from .project_json import (
    EmbeddedRun,
    LoadedProject,
    Project,
    SavedGeneration,
    project_to_json,
    read_bounded_source_bytes,
)
from .rorb_codec import SourceDocument, parse_catg
from .rorb_model import LossValue, ParameterSet, PatternBasis, RoutingValue, RunModel, StormModel
from .rorb_readers.parameter_reader import parse_saved_monte_carlo_settings, saved_routing_and_loss_values
from .saved_ensemble import filter_saved_rorbwin_burst, normalise_saved_region_label
from .saved_project import apply_generated_edits, read_saved_dependency, reopen_generation, stage_generation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ryan_hydrology.bom_ifd import BoMIFD

    from .arr_arf import ARFCoefficients
    from .arr_patterns import PatternSet
    from .cmd_engine import CmdImplementation
    from .engine_types import EngineOutcome, EngineWarning
    from .monte_carlo_native_frequency import NativeFrequencyTarget
    from .monte_carlo_plan import SamplePlan, SampleRecord
    from .rorb_model import CatchmentModel
    from .rorb_readers.parameter_reader import SavedMonteCarloSettings

_DURATIONS = (720, 1440, 2160, 2880, 4320)
_EXTENDED_DURATIONS = (5760, 7200, 8640, 10080)
_POINT_DURATIONS = ((60, 120, 180, 360, 540, 720, 1440), (180, 360, 540, 720, 1440, 2160, 2880))
_AREA_SELECTORS = {2: "100", 4: "500", 5: "1000", 7: "5000"}


@dataclass(frozen=True, slots=True)
class SavedMonteCarloResult:
    """A new seeded draw, its effective rainfall and loss, and the selected-engine result."""

    seed: int
    sample: SampleRecord
    areal_burst_mm: Decimal
    preburst_mm: Decimal
    effective_initial_loss_mm: Decimal
    outcome: EngineOutcome

    def to_dict(self) -> dict[str, object]:
        """Preserve complete draw and routing provenance in an optional JSONL record."""
        return {
            "seed": self.seed,
            "sample": self.sample.to_dict(),
            "areal_burst_mm": str(self.areal_burst_mm),
            "preburst_mm": str(self.preburst_mm),
            "effective_initial_loss_mm": str(self.effective_initial_loss_mm),
            "outcome": self.outcome.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class _Division:
    frequent_z: Decimal
    rare_z: Decimal
    burst_factor: Decimal
    limits: tuple[tuple[int, Decimal, Decimal], ...]

    def filter_limits(self, score: Decimal, depth: Decimal) -> tuple[tuple[int, Decimal], ...]:
        offset = (score - self.frequent_z) / (self.rare_z - self.frequent_z)
        return tuple(
            (bins, 100 * (frequent + offset * (rare - frequent)) / depth) for bins, frequent, rare in self.limits
        )


def _boundary_factors(
    area: Decimal,
    minutes: int,
    coefficients: ARFCoefficients,
    bounds: tuple[tuple[Decimal, Decimal], ...],
    *,
    rare_edge: bool = False,
) -> tuple[Decimal, ...]:
    # An embedded limit can reach beyond the ARF domain at the last division edge.
    aep_percent = (
        (max(lower * 100, Decimal("0.05")) for _, lower in bounds)
        if rare_edge
        else (upper * 100 for upper, _ in bounds)
    )
    if area > 1000 and minutes <= 720:
        return tuple(
            calculate_saved_rorbwin_short_filter_arf(area, minutes, probability, division_boundary=True)
            for probability in aep_percent
        )
    arf = PreparedARR2019ARF(area, minutes, coefficients, MC_ARR_DECIMAL_CONTEXT)
    return tuple(
        arf.calculate(probability, allow_rare_aep_extension=True, division_boundary=True).factor
        for probability in aep_percent
    )


def _prepare_divisions(
    plan: SamplePlan,
    ifd: BoMIFD,
    area: Decimal,
    coefficients: ARFCoefficients,
    duration: int,
    step: int,
    *,
    filtering: bool,
) -> dict[str, _Division]:
    strata = cast("list[dict[str, object]]", plan.spec()["strata"])
    bounds = tuple((Decimal(str(row["aep_upper"])), Decimal(str(row["aep_lower"]))) for row in strata)
    factors = _boundary_factors(area, duration, coefficients, bounds)
    clamp_rare_edge = plan.prepared_ifd is not None and plan.prepared_ifd.clamp_rare_edge
    short_depths: dict[int, tuple[tuple[Decimal, Decimal], ...]] = {}
    for minutes in ifd.durations_min:
        if filtering and minutes < duration and minutes % step == 0:
            depths = native_division_depth_bounds(ifd, minutes, bounds, clamp_rare_edge=clamp_rare_edge)
            frequent_factors = _boundary_factors(area, minutes, coefficients, bounds)
            rare_factors = _boundary_factors(area, minutes, coefficients, bounds, rare_edge=True)
            short_depths[minutes // step] = tuple(
                (frequent * frequent_factor, rare * rare_factor)
                for (frequent, rare), frequent_factor, rare_factor in zip(
                    depths, frequent_factors, rare_factors, strict=True
                )
            )
    return {
        str(row["id"]): _Division(
            Decimal(str(row["z_frequent"])),
            Decimal(str(row["z_rare"])),
            factor,
            tuple((bins, *depths[index]) for bins, depths in short_depths.items()),
        )
        for index, (row, factor) in enumerate(zip(strata, factors, strict=True))
    }


def _event_for_draw(
    sample: SampleRecord,
    patterns: PatternSet,
    settings: SavedMonteCarloSettings,
    division: _Division,
    preburst: NativeMCPreburstRatios | None,
    controls: ParameterSet,
) -> tuple[ProjectEvent, Decimal, Decimal, Decimal]:
    score = sample.rainfall_normal_z
    if score is None:
        message = "Saved Monte Carlo routing requires the native normal-coordinate draw"
        raise ValueError(message)
    pattern = patterns.patterns[sample.tp_source_order - 1]
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        depth = sample.gross_ifd_depth_mm * division.burst_factor
        prefix_depth = depth * preburst.ratio_at(score) if preburst is not None else Decimal(0)
        weights = (
            filter_saved_rorbwin_burst(pattern, division.filter_limits(score, depth))
            if depth > 0
            else pattern.increments_percent
        )
        basis = (
            PatternBasis.PERCENT_OF_DEPTH
            if abs(sum(weights) - 100) <= Decimal("0.05")
            else PatternBasis.RELATIVE_WEIGHTS
        )
        spatial_depths = [str(depth * factor / 100) for factor in settings.spatial_factors_percent]
        timestep_hours = str(Decimal(pattern.timestep_min) / 60)
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        effective_il = max(Decimal(0), sample.storm_initial_loss_mm - prefix_depth)
    event = ProjectEvent(
        event_id_for_sample(sample.sample_id),
        storm={
            "timestep_hours": timestep_hours,
            "calculation_increments": settings.calculation_increments,
            "percentages": [str(value) for value in weights],
            "depths_mm": spatial_depths,
            "pattern_basis": str(basis),
        },
        losses={
            "by_isa": [
                {"isa": row.isa, "initial_loss_mm": str(effective_il), "continuing": str(row.continuing)}
                for row in controls.losses
            ]
        },
    )
    return event, depth, prefix_depth, effective_il


def _saved_controls(lines: tuple[str, ...], settings: SavedMonteCarloSettings, cat: CatchmentModel) -> ParameterSet:
    lumped = lines[9].strip() == "T"
    boundaries = sum(control.code == "7.2" for control in cat.controls)
    if boundaries != (0 if lumped else 1) or any(
        tuple(map(Decimal, lines[i].split())) != (Decimal(1),) * 20 for i in (515, 516)
    ):
        message = "Saved Monte Carlo requires a recognised routing-area layout and constant loss factors"
        raise NotImplementedError(message)
    pairs = tuple(
        saved_routing_and_loss_values(lines, routing_line=line, loss_line=line + 1)
        for line in range(21, 26 + 5 * boundaries, 5)
    )
    if len({values[2:] for values in pairs}) != 1:
        message = "Saved interstation Monte Carlo requires shared initial and continuing loss settings"
        raise NotImplementedError(message)
    return ParameterSet(
        settings.catchment_reference,
        "generated-monte-carlo.stm",
        lumped,
        3,
        1,
        len(pairs),
        1,
        tuple(RoutingValue(i, kc, m) for i, (kc, m, _, _) in enumerate(pairs, 1)),
        tuple(LossValue(i, 1, il, cl) for i, (_, _, il, cl) in enumerate(pairs, 1)),
    )


def iter_saved_monte_carlo(
    parameters: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int = 100,
    cmd_implementation: CmdImplementation = "reference",
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> Iterator[SavedMonteCarloResult]:
    """Run fresh draws for a supported original PAR with the selected Python-CMD implementation."""
    for _, _, _, result in _iter_saved_monte_carlo(
        parameters,
        seed=seed,
        samples_per_division=samples_per_division,
        division_count=division_count,
        cmd_implementation=cmd_implementation,
        catchment=catchment,
        ifd=ifd,
        data_hub=data_hub,
        patterns=patterns,
    ):
        yield result


def _iter_saved_monte_carlo(
    parameters: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int = 100,
    cmd_implementation: CmdImplementation = "reference",
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> Iterator[tuple[SamplePlan, str | None, tuple[str, ...], SavedMonteCarloResult]]:
    inputs = _prepare_saved_mc(
        parameters,
        seed=seed,
        samples_per_division=samples_per_division,
        division_count=division_count,
        catchment=catchment,
        ifd=ifd,
        data_hub=data_hub,
        patterns=patterns,
    )
    yield from _route_saved_mc(parameters, inputs, cmd_implementation)


@dataclass(frozen=True, slots=True)
class _SavedMCInputs:
    loaded: LoadedProject
    seed: int
    samples_per_division: int
    division_count: int
    settings: SavedMonteCarloSettings
    patterns: PatternSet
    repeated_label: str | None
    divisions: list[tuple[SamplePlan, dict[str, _Division], NativeMCPreburstRatios | None]]


def import_saved_monte_carlo(
    parameters: Path,
    directory: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> Path:
    """Validate all duration plans and persist the recipe, never a draw or ledger."""
    generation = SavedGeneration(
        "monte_carlo", seed=seed, samples_per_division=samples_per_division, division_count=division_count
    )
    with stage_generation(
        parameters, directory, "monte_carlo", catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns
    ) as sources:
        inputs = _prepare_saved_mc(
            sources.parameters,
            seed=seed,
            samples_per_division=samples_per_division,
            division_count=division_count,
            **sources.dependencies,
        )
        return sources.save(inputs.loaded, generation)


def _open_mc_project(path: Path) -> _SavedMCInputs:
    edited, generation, sources = reopen_generation(path, "monte_carlo")
    if generation.seed is None or generation.division_count is None or generation.samples_per_division is None:
        message = "Missing project Monte Carlo draw settings"
        raise ValueError(message)
    return _prepare_saved_mc(
        sources.parameters,
        seed=generation.seed,
        samples_per_division=generation.samples_per_division,
        division_count=generation.division_count,
        edited=edited,
        **sources.dependencies,
    )


def iter_monte_carlo_project(
    path: Path, *, cmd_implementation: CmdImplementation = "reference"
) -> Iterator[SavedMonteCarloResult]:
    """Run the persisted fresh-draw settings and source-bound model edits."""
    for _, _, _, result in _route_saved_mc(path, _open_mc_project(path), cmd_implementation):
        yield result


def _prepare_saved_mc(
    parameters: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
    edited: LoadedProject | None = None,
) -> _SavedMCInputs:
    path = parameters.absolute()
    raw = read_bounded_source_bytes(path)
    lines = SourceDocument.from_bytes(raw).lines
    settings = parse_saved_monte_carlo_settings(lines)
    cat_raw = read_saved_dependency(path, settings.catchment_reference, catchment, "catchment")
    ifd_raw = read_saved_dependency(path, settings.ifd_reference, ifd, "ifd")
    hub_raw = read_saved_dependency(path, settings.data_hub_reference, data_hub, "data-hub")
    pattern_raw = read_saved_dependency(path, settings.pattern_reference, patterns, "patterns")
    cat = parse_catg(cat_raw)
    controls = _saved_controls(lines, settings, cat.model)
    source_ids = tuple(item.identifier for item in cat.model.subareas)
    if len(source_ids) != len(settings.spatial_factors_percent) or any(
        item.impervious_fraction for item in cat.model.subareas
    ):
        message = "Saved Monte Carlo routing requires matching pervious CATG subareas in computational order"
        raise NotImplementedError(message)
    area = settings.storm_area_km2 or sum((item.area_km2 for item in cat.model.subareas), Decimal(0))
    area_bin = arr2019_area_bin(area)
    pattern_data = parse_pattern_csv(pattern_raw, kind=None)
    if pattern_data.kind == "point" and settings.standard_area_selector == 1:
        pool_area = Decimal(0)
        expected_durations = _POINT_DURATIONS
    elif (
        pattern_data.kind == "areal"
        and area_bin is not None
        and settings.standard_area_selector in (1, *_AREA_SELECTORS)
    ):
        pool_area = Decimal(_AREA_SELECTORS.get(settings.standard_area_selector, area_bin))
        expected_durations = (_DURATIONS, _DURATIONS + _EXTENDED_DURATIONS)
    else:
        message = "Saved Monte Carlo routing requires a supported pattern pool selector"
        raise NotImplementedError(message)
    ifd_data = parse_bom_ifd_csv(ifd_raw, allow_exact_terminal_repeat=True)
    durations = ifd_data.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    if durations not in expected_durations:
        message = "Saved Monte Carlo routing requires a witnessed IFD duration slice for its pattern pool"
        raise NotImplementedError(message)
    hub = parse_arr_txt(hub_raw, legacy_profile="arr2016")
    coefficients = legacy_datahub_coefficients(hub)
    regions = {normalise_saved_region_label(item.region) for item in pattern_data.patterns}
    declared = {
        normalise_saved_region_label(item.label) for item in hub.legacy_tp_regions if item.kind == pattern_data.kind
    }
    median = next((row for row in hub.legacy_preburst if row.percentile == 50), None)
    if coefficients.values != settings.arf_coefficients or regions != declared or len(regions) != 1 or median is None:
        message = "Saved Monte Carlo requires matching Data Hub ARF coefficients, pattern region and median preburst"
        raise ValueError(message)

    hashes = tuple(
        (role, hashlib.sha256(content).hexdigest())
        for role, content in (
            ("parameters", raw),
            ("catchment", cat_raw),
            ("ifd", ifd_raw),
            ("data_hub", hub_raw),
            ("patterns", pattern_raw),
        )
    )
    digests = dict(hashes)
    arf = NativeARFSelection.from_dict(
        {
            "source_kind": "datahub",
            "region": coefficients.region,
            "source_id": digests["data_hub"],
            "values": [str(value) for value in coefficients.values],
        }
    )
    storm = StormModel(
        "Saved Monte Carlo seed model",
        Decimal(1),
        settings.calculation_increments,
        0,
        (Decimal(100),),
        (Decimal(0),) * len(source_ids),
        source_ids,
    )
    run = RunModel(controls, cat.model, storm)
    project = Project("saved-rorbwin-monte-carlo", "legacy-rorb", EmbeddedRun(run))
    loaded = LoadedProject(
        project, run, project_to_json(project).encode(), hashes, catchment_source_dialect=cat.dialect
    )
    if edited is not None:
        loaded = apply_generated_edits(loaded, edited)
        controls = loaded.run.parameters
    prepared: list[tuple[SamplePlan, dict[str, _Division], NativeMCPreburstRatios | None]] = []
    for duration in durations:
        pool_bin = str(pool_area) if pool_area else None
        steps = {p.timestep_min for p in pattern_data.patterns if p.duration_min == duration and p.area_bin == pool_bin}
        if len(steps) != 1:
            message = f"Saved {duration}-minute Monte Carlo pattern pool has an unsupported timestep"
            raise NotImplementedError(message)
        step = next(iter(steps))
        plan = create_native_areal_sample_plan(
            scenario_id=f"saved-{duration}min",
            duration_min=duration,
            ifd_source=ifd_data,
            pattern_source=pattern_data,
            pool_area_km2=pool_area,
            division_count=division_count,
            samples_per_division=samples_per_division,
            seed=seed,
            arf=arf,
            initial_loss_mm=controls.losses[0].initial_loss_mm,
            continuing_loss_mm_h=controls.losses[0].continuing,
            stochastic_initial_loss=True,
            saved_par_sha256=digests["parameters"],
            data_hub_sha256=digests["data_hub"],
        )
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            division = _prepare_divisions(
                plan, ifd_data, area, coefficients, duration, step, filtering=settings.embedded_burst_filter
            )
        ratio_duration = 360 if duration == 540 and 540 not in median.durations_min else duration
        ratios = (
            None
            if duration in _EXTENDED_DURATIONS and duration not in median.durations_min
            else NativeMCPreburstRatios.from_table(median, ratio_duration)
        )
        prepared.append((plan, division, ratios))

    repeated_label = ifd_data.probabilities[-1].label if ifd_data.terminal_probability_repeated else None
    return _SavedMCInputs(
        loaded, seed, samples_per_division, division_count, settings, pattern_data, repeated_label, prepared
    )


def _route_saved_mc(
    path: Path, inputs: _SavedMCInputs, cmd_implementation: CmdImplementation
) -> Iterator[tuple[SamplePlan, str | None, tuple[str, ...], SavedMonteCarloResult]]:
    loaded = inputs.loaded
    engine = prepare_project_events(
        path,
        _loaded_project=loaded,
        _detailed_cmd_diagnostics=False,
        cmd_implementation=cmd_implementation,
    )
    controls = loaded.run.parameters
    site_ids = _frequency_site_ids(loaded.run.catchment)
    for plan, division, preburst in inputs.divisions:
        records, events = tee(
            (
                sample,
                *_event_for_draw(
                    sample, inputs.patterns, inputs.settings, division[sample.stratum_id], preburst, controls
                ),
            )
            for sample in iter_plan_samples(plan)
        )
        outcomes = engine.iter_events(event for _, event, _, _, _ in events)
        for (sample, _, depth, prefix, loss), outcome in zip(records, outcomes, strict=True):
            yield (
                plan,
                inputs.repeated_label,
                site_ids,
                SavedMonteCarloResult(inputs.seed, sample, depth, prefix, loss, outcome),
            )


def _frequency_site_ids(catchment: CatchmentModel) -> tuple[str, ...]:
    """Order ordinary prints and requested storage discharges by source control."""
    sites: list[str] = []
    for control in catchment.controls:
        if control.print_id is not None:
            sites.append(control.print_id)
        if control.code == 16 and control.storage_id is not None:
            sites.extend((f"{control.storage_id}_outflow", f"{control.storage_id}_inflow"))
    return tuple(sites)


@dataclass(frozen=True, slots=True)
class _FrequencySite:
    print_id: str
    status: str
    zero_peak_count: int
    targets: tuple[NativeFrequencyTarget, ...] = ()
    reliability_bounds_m3_s: tuple[float, float] | None = None
    detail: str | None = None


def _site_frequency(
    metadata: NativeFrequencyMetadata,
    peaks: dict[str, list[float]],
    repeated_label: str | None,
) -> _FrequencySite:
    site = metadata.physical_site_id
    zero_peaks = sum(peak == 0 for values in peaks.values() for peak in values)
    if any(len(values) != metadata.samples_per_division for values in peaks.values()):
        return _FrequencySite(
            site, "incomplete", zero_peaks, detail="Missing successful peaks in one or more divisions"
        )
    if repeated_label is not None and repeated_label != metadata.anchors[0].source_label:
        return _FrequencySite(site, "unsupported", zero_peaks, detail="Repeated column is not the rare IFD anchor")
    if len(metadata.anchors) == 2 and repeated_label is None:
        return _FrequencySite(site, "unsupported", zero_peaks, detail="No interior IFD report targets")
    try:
        result = native_frequency(
            metadata,
            {division: tuple(values) for division, values in peaks.items()},
            include_repeated_rare_anchor=repeated_label is not None,
        )
    except MCInputError as exc:
        return _FrequencySite(site, "unsupported", zero_peaks, detail=str(exc))
    return _FrequencySite(site, "computed_unvalidated", zero_peaks, result.targets, result.reliability_bounds_m3_s)


def _duration_frequency(
    plan: SamplePlan, group: Iterator[tuple[SamplePlan, str | None, tuple[str, ...], SavedMonteCarloResult]]
) -> tuple[SavedMonteCarloResult, str | None, Counter[str], tuple[_FrequencySite, ...], tuple[EngineWarning, ...]]:
    _, repeated_label, site_ids, first = next(group)
    draws = (draw for _, _, _, draw in group)
    spec = plan.spec()
    strata = cast("list[dict[str, object]]", spec["strata"])
    divisions = tuple(
        NativeFrequencyDivision(str(row["id"]), float(str(row["aep_upper"])), float(str(row["aep_lower"])))
        for row in reversed(strata)
    )
    ifd = cast("dict[str, object]", spec["ifd"])
    anchors = tuple(
        NativeFrequencyAnchor(str(point["label"]), float(str(point["aep"])))
        for point in cast("list[dict[str, object]]", ifd["points"])
    )
    peaks: dict[str, dict[str, list[float]]] = {
        site: {division.stratum_id: [] for division in divisions} for site in site_ids
    }
    statuses: Counter[str] = Counter()
    warnings: dict[EngineWarning, None] = {}
    for draw in chain((first,), draws):
        statuses[str(draw.outcome.status)] += 1
        if draw.outcome.status == "computed_unvalidated":
            for warning in draw.outcome.warnings:
                warnings[warning] = None
            for graph in draw.outcome.hydrographs:
                if graph.print_id in peaks and graph.discharge_m3_s:
                    peaks[graph.print_id][draw.sample.stratum_id].append(max(graph.discharge_m3_s))
            for flow in draw.outcome.diagnostic_flows:
                if (
                    flow.quantity_kind in ("storage_outflow", "storage_inflow")
                    and flow.series_id in peaks
                    and flow.flow_m3_s
                ):
                    peaks[flow.series_id][draw.sample.stratum_id].append(max(flow.flow_m3_s))
    sites = tuple(
        _site_frequency(
            NativeFrequencyMetadata(
                plan.plan_id,
                plan.population_id,
                first.sample.scenario_id,
                first.sample.duration_min,
                site,
                dict(first.outcome.source_file_hashes)["ifd"],
                int(str(strata[0]["count"])),
                anchors,
                divisions,
            ),
            site_peaks,
            repeated_label,
        )
        for site, site_peaks in peaks.items()
    )
    return first, repeated_label, statuses, sites, tuple(warnings)


def _critical_durations(
    by_duration: dict[int, tuple[_FrequencySite, ...]],
) -> list[dict[str, object]]:
    peaks: dict[tuple[str, float], list[tuple[int, NativeFrequencyTarget]]] = {}
    for duration, sites in by_duration.items():
        for site in sites:
            for target in site.targets:
                peaks.setdefault((site.print_id, target.aep), []).append((duration, target))
    rows: list[dict[str, object]] = []
    for (site_id, aep), series in peaks.items():
        # A failed or unsupported duration can still contain the critical peak.
        if len(series) != len(by_duration):
            continue
        maximum = max(target.peak_m3_s for _, target in series)
        winners = [(duration, target) for duration, target in series if target.peak_m3_s == maximum]
        rows.append(
            {
                "print_id": site_id,
                "aep": aep,
                "source_label": series[0][1].source_label,
                "peak_m3_s": maximum,
                "critical_durations_min": [duration for duration, _ in winners],
                "native_interval_warning": any(target.native_interval_warning for _, target in winners),
            }
        )
    return rows


def summarize_saved_monte_carlo(
    parameters: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int = 100,
    cmd_implementation: CmdImplementation = "reference",
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> dict[str, object]:
    """Route seeded draws once and report the saved project's source-bound frequency targets."""
    draws = _iter_saved_monte_carlo(
        parameters,
        seed=seed,
        samples_per_division=samples_per_division,
        division_count=division_count,
        cmd_implementation=cmd_implementation,
        catchment=catchment,
        ifd=ifd,
        data_hub=data_hub,
        patterns=patterns,
    )
    return _summarize_draws(draws, seed, samples_per_division, division_count, cmd_implementation)


def _summarize_draws(
    draws: Iterator[tuple[SamplePlan, str | None, tuple[str, ...], SavedMonteCarloResult]],
    seed: int,
    samples_per_division: int,
    division_count: int,
    cmd_implementation: CmdImplementation,
) -> dict[str, object]:
    durations: list[dict[str, object]] = []
    by_duration: dict[int, tuple[_FrequencySite, ...]] = {}
    source_hashes: tuple[tuple[str, str], ...] = ()
    revision = None
    model_warnings: dict[EngineWarning, None] = {}
    for plan, group in groupby(draws, key=lambda item: item[0]):
        first, repeated_label, counts, sites, warnings = _duration_frequency(plan, group)
        for warning in warnings:
            model_warnings[warning] = None
        duration = first.sample.duration_min
        source_hashes = first.outcome.source_file_hashes
        revision = first.outcome.implementation_revision
        by_duration[duration] = sites
        status = "no_print_sites"
        if sites:
            status = (
                "computed_unvalidated" if all(site.status == "computed_unvalidated" for site in sites) else "incomplete"
            )
        durations.append(
            {
                "duration_min": duration,
                "frequency_status": status,
                "sampling_policy": plan.spec()["policy"],
                "plan_sha256": plan.plan_id,
                "sample_population_id": plan.population_id,
                "repeated_terminal_ifd_label": repeated_label,
                "draw_status_counts": dict(counts),
                "sites": [asdict(site) for site in sites],
            }
        )
    complete = bool(durations) and all(item["frequency_status"] == "computed_unvalidated" for item in durations)
    return {
        "format": "pyrorb-saved-mc-frequency-summary",
        "schema_version": 1,
        "engine": "python-cmd",
        "cmd_implementation": cmd_implementation,
        "compiler_runtime": cmd_implementation_identity(cmd_implementation),
        "result_policy_id": NATIVE_FREQUENCY_POLICY,
        "status": "computed_unvalidated" if complete else "incomplete",
        "native_parity_status": "not_assessed",
        "seed": seed,
        "division_count": division_count,
        "samples_per_division": samples_per_division,
        "source_file_hashes": dict(source_hashes),
        "implementation_revision": revision,
        "durations": durations,
        "critical_durations": _critical_durations(by_duration),
        **({"model_warnings": [item.to_dict() for item in model_warnings]} if model_warnings else {}),
    }


def _project_cli(path: Path, implementation: CmdImplementation, *, summary: bool) -> int:
    inputs = _open_mc_project(path)
    draws = _route_saved_mc(path, inputs, implementation)
    if summary:
        report = _summarize_draws(
            draws, inputs.seed, inputs.samples_per_division, inputs.division_count, implementation
        )
        # A routing edit preserves the draw plan and all five external assets.
        report["project_id"] = inputs.loaded.project.identifier
        report["project_sha256"] = hashlib.sha256(inputs.loaded.original_json_bytes).hexdigest()
        print(json.dumps(report, separators=(",", ":"), allow_nan=False))
        return int(report["status"] != "computed_unvalidated")
    return _write_draws(result for _, _, _, result in draws)


def _write_draws(draws: Iterator[SavedMonteCarloResult]) -> int:
    failed = False
    for result in draws:
        print(json.dumps(result.to_dict(), separators=(",", ":")))
        failed |= result.outcome.status != "computed_unvalidated"
    return int(failed)


def main(argv: list[str] | None = None) -> int:
    """Stream the new seeded draw records and Python-CMD outcomes to standard output."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.saved_monte_carlo")
    parser.add_argument("parameters", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--import-project", type=Path, help="new project directory for import without routing")
    mode.add_argument("--project", action="store_true", help="use a generated project with persisted draw controls")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--samples-per-division", type=int)
    parser.add_argument("--divisions", type=int)
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    parser.add_argument(
        "--frequency-summary", action="store_true", help="write a peak-frequency and critical-duration JSON report"
    )
    for name in ("catchment", "ifd", "data-hub", "patterns"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args(argv)
    if args.project and any(
        value is not None
        for value in (
            args.seed,
            args.divisions,
            args.samples_per_division,
            args.catchment,
            args.ifd,
            args.data_hub,
            args.patterns,
        )
    ):
        parser.error("Generated projects use pinned sources and persisted draw controls")
    if not args.project and (args.seed is None or args.samples_per_division is None):
        parser.error("Original PAR requires --seed and --samples-per-division")
    if args.import_project and (
        args.divisions is None or args.frequency_summary or args.cmd_implementation != "reference"
    ):
        parser.error("Import requires explicit --divisions and cannot request execution options")
    if args.divisions is None:
        args.divisions = 100
    dependencies = {
        "catchment": args.catchment,
        "ifd": args.ifd,
        "data_hub": args.data_hub,
        "patterns": args.patterns,
    }
    try:
        if args.project:
            return _project_cli(args.parameters, args.cmd_implementation, summary=args.frequency_summary)
        if args.import_project:
            import_saved_monte_carlo(
                args.parameters,
                args.import_project,
                seed=args.seed,
                samples_per_division=args.samples_per_division,
                division_count=args.divisions,
                **dependencies,
            )
            return 0
        if args.frequency_summary:
            summary = summarize_saved_monte_carlo(
                args.parameters,
                seed=args.seed,
                samples_per_division=args.samples_per_division,
                division_count=args.divisions,
                cmd_implementation=args.cmd_implementation,
                **dependencies,
            )
            print(json.dumps(summary, separators=(",", ":"), allow_nan=False))
            return int(summary["status"] != "computed_unvalidated")
        return _write_draws(
            iter_saved_monte_carlo(
                args.parameters,
                seed=args.seed,
                samples_per_division=args.samples_per_division,
                division_count=args.divisions,
                cmd_implementation=args.cmd_implementation,
                **dependencies,
            )
        )
    except (OSError, ValueError, NotImplementedError) as exc:
        parser.exit(1, f"Saved Monte Carlo failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
