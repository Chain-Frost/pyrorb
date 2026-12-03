"""Synthetic scenario publication and persisted reporting, not a new model runner.

Use the bundled synthetic sources only. No real climate adjustment, annual
flood-frequency estimate, native selection or GIS authoring is implied.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from shutil import copyfile
from typing import Any

from pyrorb.arr_design_batch import run_design_batch, write_design_outputs
from pyrorb.arr_result_summary import read_deterministic_results, write_summary
from pyrorb.bom_ifd import read_bom_ifd_csv
from pyrorb.engine_types import EngineSelection
from pyrorb.monte_carlo_bridge import prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import sha256_file
from pyrorb.monte_carlo_execution import execute_mc_request, iter_verified_mc_results
from pyrorb.monte_carlo_frequency_bridge import write_mc_frequency
from pyrorb.monte_carlo_plan import (
    LossCase,
    LossPair,
    SamplePlan,
    create_paired_loss_plans,
    ifd_from_bom,
    read_loss_cases,
    write_sample_plan,
)
from pyrorb.monte_carlo_representative import write_mc_representative
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json

ENGINE = EngineSelection.for_engine("python-cmd", "cmd-6.44")
ARF_REGION = "South-West Western Australia"
SCENARIOS = (
    ("base", "Ensembles", "arr-design-synthetic-ifd.csv"),
    ("near", "CCNear", "engineering-synthetic-near-ifd.csv"),
    ("far", "CCFar", "engineering-synthetic-far-ifd.csv"),
)
LOSSES = (
    LossCase("IL1_CL0p1", Decimal("1"), Decimal("0.1")),
    LossCase("IL3_CL0p2", Decimal("3"), Decimal("0.2")),
)
PATTERNS = "arr-design-synthetic-patterns.csv"


def _json_file(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, allow_nan=False)
        handle.write("\n")


def _inputs(directory: Path, sources: Path, ifd_name: str, il: str, cl: str) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    model = from_json((sources / "synthetic-run.json").read_text(encoding="utf-8"))
    if not isinstance(model, RunModel):
        msg = "Expected the bundled complete synthetic run"
        raise TypeError(msg)
    loss = replace(model.parameters.losses[0], initial_loss_mm=Decimal(il), continuing=Decimal(cl))
    model = replace(model, parameters=replace(model.parameters, losses=(loss,)))
    write_project(directory / "project.json", Project(directory.name, "explicit", EmbeddedRun(model), engine=ENGINE))
    copyfile(sources / ifd_name, directory / "ifd.csv")
    copyfile(sources / PATTERNS, directory / "patterns.csv")


def _design(stage: Path, sources: Path, scenario: tuple[str, str, str]) -> dict[str, object]:
    scenario_id, folder, ifd_name = scenario
    directory = stage / folder
    _inputs(directory, sources, ifd_name, "1", "0.1")
    config = directory / "design-config.json"
    _json_file(
        config,
        {
            "format": "python-runoff-routing-arr2019-design",
            "schema_version": 1,
            "project": "project.json",
            "bom_ifd": "ifd.csv",
            "temporal_patterns": "patterns.csv",
            "pattern_kind": "point",
            "temporal_region": "SyntheticPoint",
            "arf_region": ARF_REGION,
            "catchment_area_km2": "2",
            "durations_min": [60],
            "aep_labels": ["1%"],
            "dry_tail_min": 120,
            "engine": ENGINE.engine,
            "numerical_profile": ENGINE.numerical_profile,
            "loss": {"mode": "project_il_cl"},
        },
    )
    result = run_design_batch(config)
    write_design_outputs(directory / "design", result)
    summary = read_deterministic_results(directory / "design.effective.json", directory / "design.json")
    write_summary(directory / "summary", summary)
    if not result.succeeded or not summary.data["software_population_complete"]:
        msg = f"Design population incomplete: {scenario_id}"
        raise ValueError(msg)
    return {
        "scenario_id": scenario_id,
        "result_kind": "deterministic_design",
        "rainfall_baseline": f"synthetic_{scenario_id}",
        "climate_policy": "authored_depth_table_as_supplied_no_additional_uplift",
        "initial_loss_mm": "1",
        "continuing_loss_mm_per_hour": "0.1",
        "ifd": f"{folder}/ifd.csv",
        "summary": f"{folder}/summary.analysis.json",
    }


def _plan_spec(ifd: Path, patterns: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "policy": {"id": "monte-carlo-statistics", "version": "1", "status": "reviewed"},
        "scenario_id": "base",
        "duration_min": 60,
        "sources": {
            "ifd": sha256_file(ifd),
            "temporal_patterns": sha256_file(patterns),
        },
        "rng": {
            "algorithm": "hmac-sha256-53-v1",
            "derivation": "canonical-json-domain-separated-v1",
            "root_seed": 42,
        },
        "within_stratum": "uniform_aep_mass_v1",
        "strata": [
            {"id": "h1", "aep_lower": "0.01", "aep_upper": "0.02", "probability_mass": "0.01", "count": 6},
        ],
        "ifd": ifd_from_bom(read_bom_ifd_csv(ifd), 60),
        "tp_bins": [
            {
                "id": "rare",
                "aep_lower": "0.01",
                "aep_upper": "0.02",
                "choices": [
                    {"event_id": "0001", "source_order": 1, "probability": "0.5"},
                    {"event_id": "0002", "source_order": 2, "probability": "0.5"},
                ],
            },
        ],
        "loss": {"mode": "fixed_storm_il", "storm_il_mm": "1"},
        "fixed_parameters": [
            {"name": "kc", "value": "0.5", "unit": "RORB_coefficient"},
            {"name": "m", "value": "1", "unit": "dimensionless"},
            {"name": "continuing", "value": "0.1", "unit": "mm/h"},
        ],
        "arf_policy": "catchment-wide-once-after-sampling-by-event-owner",
        "preburst_policy": "storm-IL-before-one-time-preburst-adjustment-by-event-owner",
        "joint_policy": "conditional-tp-on-aep__independent-storm-il-v1",
    }


def _mc(stage: Path, sources: Path, case: LossCase, plan: SamplePlan) -> dict[str, object]:
    case_id = case.case_id
    il, cl = str(case.initial_loss_mm), str(case.continuing_loss_mm_h)
    folder = f"MonteCarlo/case-{case_id}"
    directory = stage / folder
    _inputs(directory, sources, SCENARIOS[0][2], il, cl)
    project, request, ledger = (directory / name for name in ("project.json", "effective.jsonl", "computed.jsonl"))
    plan_path, samples = write_sample_plan(directory / "study", plan)
    prepare_saved_sample_plan(
        project,
        plan_path,
        samples,
        request,
        ifd_path=directory / "ifd.csv",
        patterns_path=directory / "patterns.csv",
        arf_region=ARF_REGION,
        dry_tail_min=120,
    )
    execution = execute_mc_request(project, request, ledger, selection=ENGINE)
    frequency = write_mc_frequency(
        project,
        request,
        ledger,
        directory / "frequency",
        target_aeps=(0.01, 0.02),
        selection=ENGINE,
        read_rows=iter_verified_mc_results,
    )
    # Actual bracket replay is part of this new campaign, NOT read-only frequency reporting.
    representative = None
    if execution.complete:
        write_mc_representative(
            project,
            plan_path,
            samples,
            request,
            ledger,
            directory / "representatives",
            site_id="print_1",
            adopt="upper",
            selection=ENGINE,
        )
        representative = f"{folder}/representatives/export-index.json"
    return {
        "scenario_id": "base",
        "result_kind": "monte_carlo_loss_sensitivity",
        "rainfall_baseline": "synthetic_base",
        "climate_policy": "authored_depth_table_as_supplied_no_additional_uplift",
        "case_id": case_id,
        "fixed_storm_il_mm": il,
        "continuing_loss_mm_per_hour": cl,
        "common_draws_across_cases": True,
        "draw_population_id": plan.draw_population_id,
        "population_id": plan.population_id,
        "execution_complete": execution.complete,
        "recorded_events": execution.recorded,
        "expected_events": execution.expected,
        "status_counts": execution.status_counts,
        "plan_id": plan.plan_id,
        "point_results_complete": frequency.point_results_complete,
        "ifd": f"{folder}/ifd.csv",
        "summary": f"{folder}/frequency.json",
        "representatives": representative,
    }


def _frequency_table(stage: Path, cases: list[dict[str, object]]) -> None:
    """Flatten the canonical report, without evaluating or completing a quantile."""
    columns = (
        "case_id",
        "fixed_storm_il_mm",
        "continuing_loss_mm_per_hour",
        "draw_population_id",
        "plan_id",
        "site_id",
        "aep_percent",
        "aep_1_in_y",
        "peak_m3_s",
        "quantile_status",
        "finite_ledger_lower_m3_s",
        "finite_ledger_upper_m3_s",
        "valid_mass",
        "zero_mass",
        "failed_mass",
        "missing_mass",
        "unsupported_mass",
        "unallocated_stratum_mass",
        "lower_rainfall_tail_mass",
        "upper_rainfall_tail_mass",
        "other_tail_mass",
        "sampling_method",
        "sampling_confidence_level",
        "sampling_status",
        "sampling_absolute_aep_margin",
        "statistical_qualification",
        "native_equivalence",
        "frequency_report",
    )
    with (stage / "MonteCarlo" / "case-summary.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for case in cases:
            report: dict[str, Any] = json.loads((stage / str(case["summary"])).read_text(encoding="utf-8"))
            for scope in report["frequency_scopes"]:
                coverage = scope["coverage"]
                tails = coverage["tails"]
                for target in scope["targets"]:
                    diagnostic = target["scientific_sampling_diagnostic"]
                    writer.writerow(
                        (
                            case["case_id"],
                            case["fixed_storm_il_mm"],
                            case["continuing_loss_mm_per_hour"],
                            case["draw_population_id"],
                            scope["plan_id"],
                            scope["physical_site_id"],
                            target["aep"] * 100,
                            target["aep_1_in_y"],
                            target["peak_m3_s"],
                            target["status"],
                            target["lower_bound_m3_s"],
                            target["upper_bound_m3_s"],
                            coverage["valid_mass"],
                            coverage["zero_mass"],
                            coverage["failed_mass"],
                            coverage["missing_mass"],
                            coverage["unsupported_mass"],
                            coverage["unallocated_stratum_mass"],
                            tails["lower_rainfall_mass"],
                            tails["upper_rainfall_mass"],
                            tails["other_mass"],
                            diagnostic["method"],
                            diagnostic["confidence_level"],
                            diagnostic["status"],
                            diagnostic["simultaneous_absolute_aep_margin"],
                            target["statistical_qualification"],
                            target["native_equivalence"],
                            case["summary"],
                        )
                    )


def run_campaign(
    sources: Path, output: Path, loss_cases: Sequence[LossCase | LossPair] = LOSSES
) -> Path:
    """Reserve a fresh root; publish only this completed synthetic campaign."""
    sources, output = sources.absolute(), output.absolute()
    names = ("synthetic-run.json", PATTERNS, *(scenario[2] for scenario in SCENARIOS))
    original = {name: sha256_file(sources / name) for name in names}
    plans = create_paired_loss_plans(_plan_spec(sources / SCENARIOS[0][2], sources / PATTERNS), loss_cases)
    # No pre-existing root, even an empty directory or an archive, is adopted.
    output.mkdir(exist_ok=False)
    stage = output / ".staging"
    stage.mkdir()
    (stage / "gis").mkdir()
    (stage / "_archive").mkdir()
    scenarios = [_design(stage, sources, scenario) for scenario in SCENARIOS]
    cases = [_mc(stage, sources, case, plan) for case, plan in plans]
    _frequency_table(stage, cases)
    _json_file(stage / "MonteCarlo" / "case-index.json", cases)
    if not all(case["execution_complete"] for case in cases):
        msg = "MC case execution incomplete; see staged case index, ledgers and frequency reports"
        raise ValueError(msg)
    if original != {name: sha256_file(sources / name) for name in names}:
        msg = "Synthetic source bytes changed during calculation; publication refused"
        raise ValueError(msg)
    files = {
        path.relative_to(stage).as_posix(): sha256_file(path) for path in sorted(stage.rglob("*")) if path.is_file()
    }
    _json_file(
        stage / "publication-index.json",
        {
            "scope": "synthetic_software_example_only",
            "engine": ENGINE.engine,
            "numerical_profile": ENGINE.numerical_profile,
            "source_sha256": original,
            "scenarios": scenarios,
            "mc_cases": cases,
            "file_sha256": files,
        },
    )
    destination = output / "RORB"
    # Only the just-created staging directory may be moved. Never recurse into
    # or delete user directories. The reserved root must have a single writer.
    if stage.is_symlink() or stage.resolve().parent != output.resolve():
        msg = "Staging directory escaped the reserved publication root"
        raise ValueError(msg)
    if destination.exists() or destination.is_symlink():
        msg = "Publication destination already exists"
        raise FileExistsError(msg)
    return stage.rename(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True, help="directory of bundled synthetic input files")
    parser.add_argument("--output", type=Path, required=True, help="new campaign directory with an existing parent")
    parser.add_argument("--loss-cases", type=Path, help="ordered JSON list of fixed IL/CL case records")
    args = parser.parse_args()
    cases = LOSSES if args.loss_cases is None else read_loss_cases(args.loss_cases)
    run_campaign(args.sources, args.output, cases)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
