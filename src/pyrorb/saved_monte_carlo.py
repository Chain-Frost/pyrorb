"""In-memory Python-CMD execution of the supported original saved Monte Carlo profile."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import tee
from pathlib import Path
from typing import TYPE_CHECKING, cast

from .arr_arf import PreparedARR2019ARF, legacy_datahub_coefficients
from .arr_import import parse_arr_txt
from .arr_patterns import parse_pattern_csv
from .arr_selection import arr2019_area_bin
from .bom_ifd import parse_bom_ifd_csv
from .monte_carlo_effective import MC_ARR_DECIMAL_CONTEXT, MC_SAMPLE_DECIMAL_CONTEXT, event_id_for_sample
from .monte_carlo_native_sampling import NativeARFSelection, NativeMCPreburstRatios
from .monte_carlo_plan import create_native_areal_sample_plan, iter_plan_samples, native_division_depth_bounds
from .project_batch import ProjectEvent, prepare_project_events
from .project_json import EmbeddedRun, LoadedProject, Project, project_to_json, read_bounded_source_bytes
from .rorb_codec import SourceDocument, parse_catg
from .rorb_model import LossValue, ParameterSet, PatternBasis, RoutingValue, RunModel, StormModel
from .rorb_readers.parameter_reader import parse_saved_monte_carlo_settings, saved_routing_and_loss_values
from .saved_ensemble import filter_saved_rorbwin_burst, normalise_saved_region_label, read_saved_dependency

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .arr_arf import ARFCoefficients
    from .arr_patterns import PatternSet
    from .bom_ifd import BoMIFD
    from .engine_types import EngineOutcome
    from .monte_carlo_plan import SamplePlan, SampleRecord
    from .rorb_readers.parameter_reader import SavedMonteCarloSettings

_DURATIONS = (720, 1440, 2160, 2880, 4320)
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
    burst_arf = PreparedARR2019ARF(area, duration, coefficients, MC_ARR_DECIMAL_CONTEXT)
    short_depths: dict[int, tuple[tuple[Decimal, Decimal], ...]] = {}
    for minutes in ifd.durations_min:
        if filtering and minutes < duration and minutes % step == 0:
            depths = native_division_depth_bounds(ifd, minutes, bounds)
            arf = PreparedARR2019ARF(area, minutes, coefficients, MC_ARR_DECIMAL_CONTEXT)
            short_depths[minutes // step] = tuple(
                (frequent * factor, rare * factor)
                for (frequent, rare), (upper, _) in zip(depths, bounds, strict=True)
                for factor in (
                    arf.calculate(upper * 100, allow_rare_aep_extension=True, division_boundary=True).factor,
                )
            )
    return {
        str(row["id"]): _Division(
            Decimal(str(row["z_frequent"])),
            Decimal(str(row["z_rare"])),
            burst_arf.calculate(upper * 100, allow_rare_aep_extension=True, division_boundary=True).factor,
            tuple((bins, *depths[index]) for bins, depths in short_depths.items()),
        )
        for index, (row, (upper, _)) in enumerate(zip(strata, bounds, strict=True))
    }


def _event_for_draw(
    sample: SampleRecord,
    patterns: PatternSet,
    settings: SavedMonteCarloSettings,
    division: _Division,
    preburst: NativeMCPreburstRatios,
    continuing_loss: Decimal,
) -> tuple[ProjectEvent, Decimal, Decimal, Decimal]:
    score = sample.rainfall_normal_z
    if score is None:
        message = "Saved Monte Carlo routing requires the native normal-coordinate draw"
        raise ValueError(message)
    pattern = patterns.patterns[sample.tp_source_order - 1]
    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        depth = sample.gross_ifd_depth_mm * division.burst_factor
        prefix_depth = depth * preburst.ratio_at(score)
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
        losses={"initial_loss_mm": str(effective_il), "continuing": str(continuing_loss)},
    )
    return event, depth, prefix_depth, effective_il


def iter_saved_monte_carlo(
    parameters: Path,
    *,
    seed: int,
    samples_per_division: int,
    division_count: int = 100,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> Iterator[SavedMonteCarloResult]:
    """Run fresh draws for a supported one-area areal PAR with the reference Python-CMD backend."""
    path = parameters.absolute()
    raw = read_bounded_source_bytes(path)
    lines = SourceDocument.from_bytes(raw).lines
    settings = parse_saved_monte_carlo_settings(lines)
    if lines[9].strip() != "T" or any(tuple(map(Decimal, lines[i].split())) != (Decimal(1),) * 20 for i in (515, 516)):
        message = "Saved Monte Carlo routing requires one saved routing area and constant loss factors"
        raise NotImplementedError(message)
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    cat_raw = read_saved_dependency(path, settings.catchment_reference, catchment, "catchment")
    ifd_raw = read_saved_dependency(path, settings.ifd_reference, ifd, "ifd")
    hub_raw = read_saved_dependency(path, settings.data_hub_reference, data_hub, "data-hub")
    pattern_raw = read_saved_dependency(path, settings.pattern_reference, patterns, "patterns")
    cat = parse_catg(cat_raw)
    source_ids = tuple(item.identifier for item in cat.model.subareas)
    if len(source_ids) != len(settings.spatial_factors_percent) or any(
        item.impervious_fraction for item in cat.model.subareas
    ):
        message = "Saved Monte Carlo routing requires matching pervious CATG subareas in computational order"
        raise NotImplementedError(message)
    area = settings.storm_area_km2 or sum((item.area_km2 for item in cat.model.subareas), Decimal(0))
    area_bin = arr2019_area_bin(area)
    if area_bin is None or area > 1000 or settings.standard_area_selector not in (1, *_AREA_SELECTORS):
        message = "Saved Monte Carlo routing requires a supported areal pattern selector and ARF area"
        raise NotImplementedError(message)
    pool_area = Decimal(_AREA_SELECTORS.get(settings.standard_area_selector, area_bin))
    ifd_data = parse_bom_ifd_csv(ifd_raw, allow_exact_terminal_repeat=True)
    durations = ifd_data.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    if durations != _DURATIONS:
        message = "Saved Monte Carlo routing requires the witnessed 12- to 72-hour IFD duration slice"
        raise NotImplementedError(message)
    hub = parse_arr_txt(hub_raw, legacy_profile="arr2016")
    coefficients = legacy_datahub_coefficients(hub)
    pattern_data = parse_pattern_csv(pattern_raw, kind="areal")
    regions = {normalise_saved_region_label(item.region) for item in pattern_data.patterns}
    declared = {normalise_saved_region_label(item.label) for item in hub.legacy_tp_regions if item.kind == "areal"}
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
    controls = ParameterSet(
        settings.catchment_reference,
        "generated-monte-carlo.stm",
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, kc, m),),
        (LossValue(1, 1, il, cl),),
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
    engine = prepare_project_events(path, _loaded_project=loaded, _detailed_cmd_diagnostics=False)
    prepared: list[tuple[SamplePlan, dict[str, _Division], NativeMCPreburstRatios]] = []
    for duration, step in zip(durations, (30, 60, 120, 120, 180), strict=True):
        if any(
            p.timestep_min != step
            for p in pattern_data.patterns
            if p.duration_min == duration and p.area_bin == str(pool_area)
        ):
            message = f"Saved {duration}-minute Monte Carlo pattern pool has an unsupported timestep"
            raise NotImplementedError(message)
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
            initial_loss_mm=il,
            continuing_loss_mm_h=cl,
            stochastic_initial_loss=True,
            saved_par_sha256=digests["parameters"],
            data_hub_sha256=digests["data_hub"],
        )
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            division = _prepare_divisions(
                plan, ifd_data, area, coefficients, duration, step, filtering=settings.embedded_burst_filter
            )
        prepared.append((plan, division, NativeMCPreburstRatios.from_table(median, duration)))

    for plan, division, preburst in prepared:
        records, events = tee(
            (sample, *_event_for_draw(sample, pattern_data, settings, division[sample.stratum_id], preburst, cl))
            for sample in iter_plan_samples(plan)
        )
        outcomes = engine.iter_events(event for _, event, _, _, _ in events)
        for (sample, _, depth, prefix, loss), outcome in zip(records, outcomes, strict=True):
            yield SavedMonteCarloResult(seed, sample, depth, prefix, loss, outcome)


def main(argv: list[str] | None = None) -> int:
    """Stream the new seeded draw records and Python-CMD outcomes to standard output."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.saved_monte_carlo")
    parser.add_argument("parameters", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--samples-per-division", type=int, required=True)
    parser.add_argument("--divisions", type=int, default=100)
    for name in ("catchment", "ifd", "data-hub", "patterns"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args(argv)
    failed = False
    try:
        for result in iter_saved_monte_carlo(
            args.parameters,
            seed=args.seed,
            samples_per_division=args.samples_per_division,
            division_count=args.divisions,
            catchment=args.catchment,
            ifd=args.ifd,
            data_hub=args.data_hub,
            patterns=args.patterns,
        ):
            print(json.dumps(result.to_dict(), separators=(",", ":")))
            failed |= result.outcome.status != "computed_unvalidated"
    except (OSError, ValueError, NotImplementedError) as exc:
        parser.exit(1, f"Saved Monte Carlo failed: {exc}\n")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
