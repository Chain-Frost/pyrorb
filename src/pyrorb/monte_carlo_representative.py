"""Conditional Monte Carlo actual-event reports from an immutable saved plan.

No sampling, native selection rule, annual quantile estimator or routing kernel
lives here. Replay only the attained bracket members through the existing
verified checkpoint path, with source-order TP presentation aliases.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Literal, Never, cast

from ._output import write_new_directory
from .cmd_engine import CmdImplementation
from .engine_types import EngineSelection
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MC_SAMPLE_DECIMAL_CONTEXT,
    EffectiveMCEvent,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    build_mc_tuflow_rainfall,
    iter_effective_events,
    read_header,
    sha256_file,
)
from .monte_carlo_execution import iter_verified_mc_results, replay_mc_event
from .monte_carlo_frequency import ConditionalMedianBracket, conditional_median_bracket
from .monte_carlo_frequency_bridge import read_mc_representative_curve
from .monte_carlo_plan import SamplePlan, SampleRecord, iter_saved_sample_records, read_sample_plan, sample_tp_label
from .native_cmd import NativeConfiguration
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_batch import ProjectBatchReport
from .reach_routing import ReachImplementation

Adoption = Literal["lower", "upper"]
ESTIMAND = "conditional-represented-domain-weighted-step-median-v1"


@dataclass(frozen=True, slots=True)
class MCRepresentativeReport:
    """Receipt for exclusive-created actual-event artifacts, not scientific acceptance."""

    bracket: ConditionalMedianBracket
    adopted_sample_id: str
    paths: tuple[Path, ...]


def _fail(message: str) -> Never:
    raise MCInputError(message)


def _check_plan(plan: SamplePlan, header: MCRequestHeader) -> str:
    spec = plan.spec()
    domain = cast("dict[str, str]", plan.to_dict()["domain"])
    scenario = cast("str", spec["scenario_id"])
    duration = cast("int", spec["duration_min"])
    policy = cast("dict[str, str]", spec["policy"])
    sources = cast("dict[str, str]", spec["sources"])
    version_suffix = f"/{policy['version']}"
    policy_id = policy["id"] if policy["id"].endswith(version_suffix) else policy["id"] + version_suffix
    allocations = tuple(
        MCAllocation(
            scenario,
            duration,
            cast("str", row["id"]),
            Decimal(cast("str", row["probability_mass"])),
            cast("int", row["count"]),
        )
        for row in cast("list[dict[str, object]]", spec["strata"])
    )
    population = MCPopulation(
        scenario,
        duration,
        Decimal(domain["modelled_mass"]),
        Decimal(domain["lower_unmodelled_mass"]),
        Decimal(domain["upper_unmodelled_mass"]),
    )
    if (
        (header.plan_sha256, header.sample_population_id, header.parent_plan_sha256)
        != (plan.plan_id, plan.population_id, plan.parent_plan_id)
        or header.strata != allocations
        or header.populations != (population,)
        or header.policy_id not in (policy_id, CONDITIONAL_PREBURST_POLICY)
        or not set(sources.values()).issubset({item.sha256 for item in header.source_files})
    ):
        _fail("Representative request differs from the original saved sample plan/population")
    return sources["temporal_patterns"]


def _check_sample(event: EffectiveMCEvent, sample: SampleRecord | None) -> None:
    if sample is None:
        _fail("Effective request has no corresponding original saved sample")
    with localcontext(MC_SAMPLE_DECIMAL_CONTEXT):
        aep_percent = sample.aep_fraction * 100
    if (
        event.sample_id,
        event.scenario_id,
        event.duration_min,
        event.stratum_id,
        event.probability_weight,
        event.original_tp_id,
        event.original_tp_order,
        event.tp_bin_id,
        event.rainfall_aep_percent,
        event.gross_depth_mm,
        event.storm_initial_loss_mm,
    ) != (
        sample.sample_id,
        sample.scenario_id,
        sample.duration_min,
        sample.stratum_id,
        sample.event_probability_weight,
        sample.tp_event_id,
        sample.tp_source_order,
        sample.tp_bin_id,
        aep_percent,
        sample.gross_ifd_depth_mm,
        sample.storm_initial_loss_mm,
    ):
        _fail("Effective request and original saved sample identity/inputs differ or are reordered")


def _select_bracket(
    project: Path,
    request: Path,
    ledger: Path,
    samples_path: Path,
    plan: SamplePlan,
    header: MCRequestHeader,
    *,
    site_id: str,
    selection: EngineSelection | None,
    wheel_artifact: Path | None,
    native_config: NativeConfiguration | None,
    cmd_implementation: CmdImplementation,
    reach_implementation: ReachImplementation,
) -> ConditionalMedianBracket:
    samples = iter_saved_sample_records(samples_path, plan)

    def check(event: EffectiveMCEvent) -> None:
        _check_sample(event, next(samples, None))

    curve = read_mc_representative_curve(
        project,
        request,
        ledger,
        site_id=site_id,
        selection=selection,
        wheel_artifact=wheel_artifact,
        read_rows=partial(
            iter_verified_mc_results,
            native_config=native_config,
            cmd_implementation=cmd_implementation,
            reach_implementation=reach_implementation,
            validate_record=check,
        ),
    )
    # Exhaust both validated streams even if the routing checkpoint was a prefix.
    if next(samples, None) is not None:
        _fail("Original saved samples extend beyond the verified effective request")
    masses = {row.stratum_id: Fraction(row.probability_mass) for row in header.strata}
    return conditional_median_bracket(curve, stratum_masses=masses)


def _selected_inputs(
    request: Path, samples_path: Path, plan: SamplePlan, selected: set[str]
) -> dict[str, tuple[SampleRecord, EffectiveMCEvent]]:
    result: dict[str, tuple[SampleRecord, EffectiveMCEvent]] = {}
    for sample, event in zip(
        iter_saved_sample_records(samples_path, plan), iter_effective_events(request), strict=True
    ):
        if sample.sample_id in selected:
            _check_sample(event, sample)
            result[sample.sample_id] = (sample, event)
            if result.keys() == selected:
                break
    if result.keys() != selected:
        _fail("An attained representative sample is absent from the original effective request")
    return result


def _json(value: object) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def _annotated_csv(report: ProjectBatchReport, metadata: dict[str, object]) -> str:
    """Extend the canonical batch CSV with independent representative metadata."""
    reader = csv.reader(io.StringIO(report.to_csv(), newline=""))
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    header = next(reader)
    if set(header).intersection(metadata):
        _fail("Representative metadata collides with canonical batch CSV fields")
    writer.writerow((*metadata, *header))
    writer.writerows((*metadata.values(), *row) for row in reader)
    return output.getvalue()


def _actual_out(report: ProjectBatchReport, metadata: dict[str, object]) -> str:
    """PyRORB text output with full physical hydrographs; not a native OUT grammar."""
    lines = ["PyRORB conditional representative actual-event report (not native RORB OUT)"]
    lines.extend(f"{key}: {value}" for key, value in metadata.items())
    lines.append(report.to_text().rstrip())
    for graph in report.outcomes[0].hydrographs:
        lines.extend(("", f"Physical site: {graph.print_id}", "Time_hours Discharge_m3_s"))
        lines.extend(
            f"{time} {flow}"
            for time, flow in zip(report.outcomes[0].physical_time_hours, graph.discharge_m3_s, strict=True)
        )
    return "\n".join(lines) + "\n"


def _site_csv(report: ProjectBatchReport, site_id: str) -> str:
    outcome = report.outcomes[0]
    graph = next(item for item in outcome.hydrographs if item.print_id == site_id)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("Time_hours", "Discharge_m3_s"))
    writer.writerows(zip(outcome.physical_time_hours, graph.discharge_m3_s, strict=True))
    return output.getvalue()


def _member_metadata(
    plan: SamplePlan,
    sample: SampleRecord,
    event: EffectiveMCEvent,
    bracket: ConditionalMedianBracket,
    *,
    adopted: str,
    source_sha: str,
) -> dict[str, object]:
    tp = sample_tp_label(plan, sample)
    roles = tuple(
        role
        for role, member in (("lower", bracket.lower), ("upper", bracket.upper))
        if member.sample_id == sample.sample_id
    )
    member = bracket.lower if "lower" in roles else bracket.upper
    if event.digest() != member.effective_input_id or event.event.event_id != member.event_id:
        _fail("Selected peak and replay effective event identity differ")
    return {
        "mc_plan_id": plan.plan_id,
        "mc_population_id": plan.population_id,
        **(
            {"preparation_profile": FLOAT64_PREPARATION, "representation_policy": DIRECT_RAINFALL_REPRESENTATION}
            if event.float64_context is not None and event.float64_context.production_engineering
            else {}
        ),
        "sample_id": sample.sample_id,
        "arr_event_id": sample.tp_event_id,
        "tp_label": tp,
        "tp_source_order": sample.tp_source_order,
        "tp_source_sha256": source_sha,
        "tp_bin_id": sample.tp_bin_id,
        "tp_source_kind": event.tp_source_kind,
        "tp_aep_band": event.tp_aep_band,
        "tp_area_bin": event.tp_area_bin,
        "tp_region": event.tp_region,
        "scenario_id": sample.scenario_id,
        "duration_min": sample.duration_min,
        "stratum_id": sample.stratum_id,
        "sample_probability_weight": str(sample.event_probability_weight),
        "rainfall_aep_fraction": str(sample.aep_fraction),
        "storm_initial_loss_mm": str(sample.storm_initial_loss_mm),
        "effective_event_sha256": member.effective_input_id,
        "selection_statistic": ESTIMAND,
        "conditional_median_peak_m3_s": bracket.median_peak_m3_s,
        "actual_site_peak_m3_s": member.realised_peak_m3_s,
        "selected_site_id": bracket.scope.output_site_id,
        "bracket_roles": ";".join(roles),
        "adopted": sample.sample_id == adopted,
        "plot_legend": f"{sample.scenario_id} {sample.duration_min} min {tp} ({sample.sample_id})",
    }


def _member_artifacts(
    report: ProjectBatchReport, event: EffectiveMCEvent, metadata: dict[str, object]
) -> tuple[dict[str, str], dict[str, object]]:
    stem = f"d{event.duration_min}-{metadata['tp_label']}-{event.event.event_id}"
    paths = {
        "batch_json": f"{stem}.json",
        "batch_csv": f"{stem}.csv",
        "actual_out": f"{stem}.out",
        "hydrograph_csv": f"{stem}-hydrograph.csv",
        "gross_rainfall_csv": f"{stem}-gross-rainfall.csv",
    }
    return (
        {
            paths["batch_json"]: report.to_json(),
            paths["batch_csv"]: _annotated_csv(report, metadata),
            paths["actual_out"]: _actual_out(report, metadata),
            paths["hydrograph_csv"]: _site_csv(report, cast("str", metadata["selected_site_id"])),
            paths["gross_rainfall_csv"]: build_mc_tuflow_rainfall(event, column=stem).to_csv(),
        },
        {**metadata, "event_id": event.event.event_id, **paths},
    )


def _write_new(directory: Path, payloads: dict[str, str]) -> tuple[Path, ...]:
    encoded = {name: content.encode("utf-8") for name, content in payloads.items()}
    return write_new_directory(directory, ((directory / name, content) for name, content in encoded.items()))


def write_mc_representative(
    project: Path,
    plan_path: Path,
    samples_path: Path,
    request: Path,
    ledger: Path,
    output_directory: Path,
    *,
    site_id: str,
    adopt: Adoption,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
) -> MCRepresentativeReport:
    """Publish both attained bracket events with a separately explicit adoption.

    The same runtime and original saved sample traversal as preparation are
    required. No output is published until the full ledger and input population
    are checked and every selected event replays against its checkpoint.
    """
    if adopt not in ("lower", "upper"):
        _fail("Explicit lower or upper bracket adoption is required")
    if output_directory.exists() or output_directory.is_symlink():
        _fail("Representative output directory already exists; no overwrite allowed")
    sources = (project, plan_path, samples_path, request, ledger)
    identities = tuple(sha256_file(path) for path in sources)
    plan = read_sample_plan(plan_path)
    header = read_header(request)
    tp_sha = _check_plan(plan, header)
    bracket = _select_bracket(
        project,
        request,
        ledger,
        samples_path,
        plan,
        header,
        site_id=site_id,
        selection=selection,
        wheel_artifact=wheel_artifact,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    adopted = (bracket.lower if adopt == "lower" else bracket.upper).sample_id
    selected = dict.fromkeys((bracket.lower.sample_id, bracket.upper.sample_id))
    inputs = _selected_inputs(request, samples_path, plan, set(selected))
    artifacts: dict[str, str] = {}
    members: list[dict[str, object]] = []
    for sample_id in selected:
        sample, event = inputs[sample_id]
        report = replay_mc_event(
            project,
            request,
            ledger,
            sample_id,
            None,
            selection=selection,
            wheel_artifact=wheel_artifact,
            native_config=native_config,
            cmd_implementation=cmd_implementation,
            reach_implementation=reach_implementation,
        )
        metadata = _member_metadata(plan, sample, event, bracket, adopted=adopted, source_sha=tp_sha)
        payloads, member = _member_artifacts(report, event, metadata)
        artifacts.update(payloads)
        members.append(member)
    if identities != tuple(sha256_file(path) for path in sources):
        _fail("Representative source plan, samples, project, request or ledger changed during reporting")
    artifacts["export-index.json"] = _json(
        {
            "estimand": ESTIMAND,
            "annual_flood_quantile": False,
            "native_selection": "not_assessed",
            "scientific_acceptance": "not_assessed",
            "population": header.populations[0].to_dict(),
            "policy_id": header.policy_id,
            **(
                {"preparation_profile": FLOAT64_PREPARATION, "representation_policy": DIRECT_RAINFALL_REPRESENTATION}
                if header.production_engineering
                else {}
            ),
            "source_files": [asdict(item) for item in header.source_files],
            "source_identities": dict(
                zip(("project", "plan", "samples", "request", "ledger"), identities, strict=True)
            ),
            "bracket": asdict(bracket),
            "median_peak_m3_s": bracket.median_peak_m3_s,
            "adoption": adopt,
            "adopted_sample_id": adopted,
            "members": members,
        }
    )
    return MCRepresentativeReport(bracket, adopted, _write_new(output_directory, artifacts))


def main(argv: list[str] | None = None) -> int:
    """Installed text-mode representative reporting; no annual/native claim."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "plan", "samples", "request", "ledger", "output_directory"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--site-id", required=True)
    parser.add_argument("--adopt", required=True, choices=("lower", "upper"))
    parser.add_argument("--native-config", type=Path)
    parser.add_argument("--engine", choices=("python", "python-cmd", "rorb-cmd"))
    parser.add_argument("--numerical-profile")
    parser.add_argument("--wheel-artifact", type=Path)
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    parser.add_argument("--reach-implementation", choices=("reference", "numba"), default="reference")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        if args.numerical_profile is not None and args.engine is None:
            _fail("--numerical-profile requires --engine")
        selection = EngineSelection.for_engine(args.engine, args.numerical_profile) if args.engine is not None else None
        receipt = write_mc_representative(
            args.project,
            args.plan,
            args.samples,
            args.request,
            args.ledger,
            args.output_directory,
            site_id=args.site_id,
            adopt=args.adopt,
            selection=selection,
            wheel_artifact=args.wheel_artifact,
            native_config=NativeConfiguration.from_file(args.native_config) if args.native_config is not None else None,
            cmd_implementation=args.cmd_implementation,
            reach_implementation=args.reach_implementation,
        )
    except (OSError, ValueError, TypeError, ArithmeticError) as exc:
        print(f"MC representative reporting failed: {exc}", file=sys.stderr)
        return 2
    print(f"Conditional weighted median: {receipt.bracket.median_peak_m3_s} m3/s; adopted {receipt.adopted_sample_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
