"""Runnable synthetic engineering design recipe using the installed PyRORB APIs.

Not a calibrated catchment or a native RORBwin selection rule. No plotting or
GIS dependency is required. Use a new output directory for each run.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from shutil import copyfile
from typing import Any, cast

from pyrorb.arr_design_batch import (
    DesignBatchResult,
    build_design_tuflow_rainfall,
    run_design_batch,
    write_design_outputs,
)
from pyrorb.arr_result_summary import (
    CriticalRanking,
    EngineeringCriticalRanking,
    EngineeringRepresentative,
    EngineeringStatistic,
    PeakStatistic,
    RepresentativePolicy,
    read_deterministic_results,
    write_summary,
)
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).resolve().parent


def _write_json(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def _prepare(directory: Path, initial_loss: Decimal, continuing_loss: Decimal, mode: str) -> Path:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    if not isinstance(model, RunModel):
        msg = "Expected the existing complete synthetic run model"
        raise TypeError(msg)
    loss = replace(model.parameters.losses[0], initial_loss_mm=initial_loss, continuing=continuing_loss)
    model = replace(model, parameters=replace(model.parameters, losses=(loss,)))
    write_project(directory / "project.json", Project("synthetic_design", "explicit", EmbeddedRun(model)))
    config: dict[str, Any] = json.loads((EXAMPLES / "arr-complete-storm-config.json").read_text(encoding="utf-8"))
    for key in ("bom_ifd", "temporal_patterns"):
        source = EXAMPLES / config[key]
        copyfile(source, directory / source.name)
        config[key] = source.name
    config.update(project="project.json", durations_min=[60, 120])
    if mode == "project_il_cl":
        config["loss"] = {"mode": mode}
    else:
        source = (EXAMPLES / config["loss"]["arr_txt"]).resolve()
        copyfile(source, directory / source.name)
        config["loss"].update(
            mode="legacy_complete_storm", percentile=50, storm_loss_source="project", arr_txt=source.name
        )
    path = directory / "design-config.json"
    _write_json(path, config)
    return path


def _write_member(
    directory: Path,
    result: DesignBatchResult,
    outcome: dict[str, Any],
    site: str,
    stem: str,
) -> tuple[str, str]:
    """Write the already-routed hydrograph and the already-prepared gross rainfall."""
    graph = next(item for item in outcome["hydrographs"] if item["print_id"] == site)
    hydrograph = f"{stem}-hydrograph.csv"
    with (directory / hydrograph).open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("Time_hours", "Discharge_m3_s"))
        writer.writerows(zip(outcome["physical_time_hours"], graph["discharge_m3_s"], strict=True))
    rainfall = f"{stem}-gross-rainfall.csv"
    build_design_tuflow_rainfall(result, outcome["event_id"], use_tp_label=True).write_csv(directory / rainfall)
    return hydrograph, rainfall


def _export(directory: Path, result: DesignBatchResult, selection: list[dict[str, Any]]) -> list[dict[str, Any]]:
    routed: dict[str, Any] = json.loads(result.routed.to_json())
    outcomes = {row["event_id"]: row for row in routed["outcomes"]}
    members = {row["event_id"]: row for row in cast("list[dict[str, Any]]", result.effective["members"])}
    index: list[dict[str, Any]] = []
    roles = ("lower_middle", "upper_middle", "representative_candidates")
    for site_index, record in enumerate(selection, start=1):
        for cell in record["duration_populations"]:
            if cell["duration_min"] not in record["critical_durations_min"]:
                continue
            candidates = {row["event_id"]: row for role in roles for row in cell[role]}
            for event_id, row in candidates.items():
                stem = f"site{site_index:02d}-d{cell['duration_min']}-aep1pct-{row['tp_label']}"
                hydrograph, rainfall = _write_member(directory, result, outcomes[event_id], record["site_id"], stem)
                index.append(
                    {
                        **row,
                        "site_id": record["site_id"],
                        "duration_min": cell["duration_min"],
                        "aep_label": record["aep_label"],
                        "roles": [
                            role for role in roles if event_id in {candidate["event_id"] for candidate in cell[role]}
                        ],
                        "adopted": event_id == record["adopted_event_id"],
                        "median_peak_m3_s": cell["median_peak_m3_s"],
                        "statistic": record["statistic"],
                        "statistic_peak_m3_s": cell["statistic_peak_m3_s"],
                        "representative_policy": record["representative_policy"],
                        "critical_ranking": record["critical_ranking"],
                        "critical_ranking_peak_m3_s": cell["critical_ranking_peak_m3_s"],
                        "hydrograph_csv": hydrograph,
                        "gross_rainfall_csv": rainfall,
                        "plot_legend": row["tp_label"],
                        "tp_source_sha256": members[event_id]["tp_source_sha256"],
                        "tp_region": members[event_id]["tp_region"],
                        "tp_aep_band": members[event_id]["tp_aep_band"],
                        "tp_area_bin": members[event_id]["tp_area_bin"],
                    }
                )
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--initial-loss-mm", required=True, type=Decimal)
    parser.add_argument("--continuing-loss-mm-per-hour", required=True, type=Decimal)
    parser.add_argument(
        "--statistic",
        choices=tuple(PeakStatistic),
        default=PeakStatistic.MEDIAN,
        help="Calculate a peak for each duration. Median averages the middle pair, while median_lower and median_upper use the fifth and sixth peaks of ten.",
    )
    parser.add_argument(
        "--representative",
        required=True,
        choices=tuple(RepresentativePolicy),
        help="Choose a run relative to the calculated peak or by ascending rank. Use none to leave the event unselected.",
    )
    parser.add_argument(
        "--critical-ranking",
        choices=tuple(CriticalRanking),
        default=CriticalRanking.STATISTIC,
        help="Choose the duration with the highest calculated peak or highest selected run peak. The latter requires a representative.",
    )
    parser.add_argument(
        "--loss-mode", choices=("legacy_complete_storm", "project_il_cl"), default="legacy_complete_storm"
    )
    args = parser.parse_args()
    if args.critical_ranking == "representative" and args.representative == "none":
        parser.error("--critical-ranking representative requires a representative policy other than none")
    args.output.mkdir(parents=True, exist_ok=False)
    config = _prepare(args.output, args.initial_loss_mm, args.continuing_loss_mm_per_hour, args.loss_mode)
    result = run_design_batch(config, calculation_horizon_min=300)
    prefix = args.output / "design"
    write_design_outputs(prefix, result)
    report = read_deterministic_results(
        args.output / "design.effective.json",
        args.output / "design.json",
        statistic=cast("EngineeringStatistic", args.statistic),
        representative=cast("EngineeringRepresentative", args.representative),
        critical_ranking=cast("EngineeringCriticalRanking", args.critical_ranking),
    )
    write_summary(args.output / "summary", report)
    selections = report.data["engineering_selection"]
    _write_json(args.output / "export-index.json", _export(args.output, result, selections))
    print(report.to_text(), end="")
    eligible = {"selected_engineering_only", "selected_duration_only"}
    return 0 if result.succeeded and all(row["status"] in eligible for row in selections) else 2


if __name__ == "__main__":
    raise SystemExit(main())
