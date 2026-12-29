"""Opt-in authored CMD Monte Carlo orchestration benchmark, not a scientific study."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from collections.abc import Iterator
from dataclasses import asdict
from decimal import Decimal
from functools import partial
from pathlib import Path
from time import perf_counter
from typing import cast

from ryan_hydrology.bom_ifd import read_bom_ifd_csv

import pyrorb
from pyrorb.arr_patterns import read_pattern_file
from pyrorb.cmd_engine import CmdImplementation, cmd_implementation_identity
from pyrorb.engine_provenance import identify_implementation, verify_installed_wheel
from pyrorb.engine_types import EngineSelection
from pyrorb.monte_carlo_bridge import create_saved_sample_plan, prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import (
    EffectiveMCEvent,
    MCAllocation,
    MCPopulation,
    MCRequestHeader,
    PreparedARRMaterialiser,
    materialise_arr_sample,
    preparation_model_sha256,
    sha256_file,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.monte_carlo_execution import MCRunTimings, MCWorkerMode, execute_mc_request, iter_verified_mc_results
from pyrorb.monte_carlo_frequency_bridge import write_mc_frequency
from pyrorb.monte_carlo_plan import ifd_from_bom
from pyrorb.project_json import EmbeddedRun, Project, SourceFile, write_project
from pyrorb.rorb_model import (
    CatchmentModel,
    ControlStep,
    LossValue,
    ParameterSet,
    PrintLocation,
    Reach,
    RoutingValue,
    RunModel,
    StormModel,
    SubArea,
    from_json,
)

CMD = EngineSelection.for_engine("python-cmd")
DURATION_MIN = 1440
WET_STEPS = 24
DRY_STEPS = 176
PATTERN_COUNT = 10
BASELINE_MANIFEST = Path(__file__).absolute().with_name("mc265-baseline.json")


def _pattern(index: int) -> tuple[Decimal, ...]:
    return tuple(Decimal(8 if step == index else 4) for step in range(WET_STEPS))


def _authored_model() -> RunModel:
    areas = tuple(SubArea(f"area_{index}", Decimal(2)) for index in range(11))
    reaches = tuple(Reach(f"reach_{index}", Decimal(index % 4 + 1)) for index in range(17))
    sites = (PrintLocation("upstream"), PrintLocation("outlet"))
    controls = (
        *(ControlStep(1, areas[index].identifier, reaches[index].identifier) for index in range(6)),
        ControlStep(7, print_id=sites[0].identifier),
        ControlStep(3),
        *(ControlStep(1, areas[index].identifier, reaches[index].identifier) for index in range(6, 11)),
        ControlStep(4),
        *(ControlStep(5, reach_id=reach.identifier) for reach in reaches[11:]),
        ControlStep(7, print_id=sites[1].identifier),
    )
    catchment = CatchmentModel("Authored MC benchmark", areas, reaches, controls, sites)
    parameters = ParameterSet(
        "synthetic.catg",
        "synthetic.stm",
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, Decimal("0.5"), Decimal("0.8")),),
        (LossValue(1, 1, Decimal(5), Decimal("0.1")),),
    )
    storm = StormModel(
        "Authored benchmark storm",
        Decimal(1),
        WET_STEPS + DRY_STEPS,
        0,
        _pattern(0),
        (Decimal(50),) * len(areas),
        tuple(area.identifier for area in areas),
    )
    return RunModel(parameters, catchment, storm)


def _prepare(directory: Path, count: int, *, scalar_preparation: bool = False) -> tuple[Path, Path]:
    model = _authored_model()
    project = directory / "project.json"
    request = directory / "effective.jsonl"
    patterns = directory / "patterns.csv"
    write_project(project, Project("mc258_authored", "explicit", EmbeddedRun(model), engine=CMD))
    with patterns.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("EventID,Duration,TimeStep,Region,AEP,Increments\n")
        for index in range(PATTERN_COUNT):
            increments = ",".join(str(value) for value in _pattern(index))
            stream.write(f"{1001 + index},{DURATION_MIN},60,SyntheticPoint,rare,{increments}\n")
    pattern_set = read_pattern_file(patterns, kind="point")
    header = MCRequestHeader(
        plan_sha256=hashlib.sha256(f"mc258-authored-v1:{count}".encode()).hexdigest(),
        policy_id="authored_control_v1",
        source_files=(SourceFile(patterns.name, sha256_file(patterns)),),
        populations=(MCPopulation("benchmark", DURATION_MIN, Decimal(1)),),
        event_count=count,
        preparation_model_sha256=preparation_model_sha256(model),
        strata=(MCAllocation("benchmark", DURATION_MIN, "h1", Decimal(1), count),),
    )
    synthetic_source = hashlib.sha256(b"authored synthetic depth, not BoM evidence").hexdigest()

    # Bind the same immutable settings once; keep a scalar comparison route.
    materialise = (
        partial(
            materialise_arr_sample,
            model=model,
            pattern_set=pattern_set,
            bom_source_sha256=synthetic_source,
            arf_region="South-West Western Australia",
            preburst_depth_mm=Decimal(0),
            preburst_policy="none",
            dry_tail_min=DRY_STEPS * 60,
        )
        if scalar_preparation
        else PreparedARRMaterialiser(
            model=model,
            pattern_set=pattern_set,
            bom_source_sha256=synthetic_source,
            arf_region="South-West Western Australia",
            preburst_depth_mm=Decimal(0),
            preburst_policy="none",
            dry_tail_min=DRY_STEPS * 60,
        ).materialise
    )

    def records() -> Iterator[EffectiveMCEvent]:
        for index in range(count):
            yield materialise(
                pattern_source_order=1 + index % PATTERN_COUNT,
                sample_id=f"authored-{index:08d}",
                scenario_id="benchmark",
                stratum_id="h1",
                stratum_mass=Decimal(1),
                stratum_size=count,
                rainfall_aep_percent=Decimal(2),
                gross_depth_mm=Decimal(0 if index % 25 == 0 else 30 + index % 171),
                storm_initial_loss_mm=Decimal(5 + index % 10),
            )

    write_effective_request(request, header, records())
    return project, request


def _measure(
    project: Path,
    request: Path,
    *,
    workers: int,
    chunk_size: int,
    checkpoint_size: int,
    wheel_artifact: Path | None,
    preparation_seconds: float,
    cmd_implementation: CmdImplementation,
    worker_mode: MCWorkerMode = "process",
) -> dict[str, object]:
    stem = f"w{workers}-sync{checkpoint_size}"
    ledger = project.parent / f"{stem}.jsonl"
    timings = MCRunTimings()
    started = perf_counter()
    summary = execute_mc_request(
        project,
        request,
        ledger,
        workers=workers,
        chunk_size=chunk_size,
        checkpoint_batch_size=checkpoint_size,
        wheel_artifact=wheel_artifact,
        timings=timings,
        cmd_implementation=cmd_implementation,
        worker_mode=worker_mode,
    )
    execution_seconds = perf_counter() - started
    if not summary.complete or not 0 < summary.zero_peak_events < summary.recorded:
        message = f"Authored benchmark has missing/failed events or no zero-flow control: {summary.to_text()}"
        raise ValueError(message)
    started = perf_counter()
    result = write_mc_frequency(
        project,
        request,
        ledger,
        project.parent / f"{stem}-frequency",
        target_aeps=(0.1, 0.02),
        wheel_artifact=wheel_artifact,
        read_rows=partial(iter_verified_mc_results, cmd_implementation=cmd_implementation),
    )
    frequency_seconds = perf_counter() - started
    if result.scopes != 2 or not result.point_results_complete:
        message = "Authored benchmark frequency output did not complete both physical sites"
        raise ValueError(message)
    total_seconds = preparation_seconds + execution_seconds + frequency_seconds
    return {
        "workers": workers,
        "worker_mode": worker_mode,
        "chunk_size": chunk_size,
        "checkpoint_batch_size": checkpoint_size,
        "events": summary.recorded,
        "status_counts": summary.status_counts,
        "zero_peak_events": summary.zero_peak_events,
        "positive_peak_events": summary.recorded - summary.zero_peak_events,
        "ledger_sha256": summary.ledger_sha256,
        "ledger_bytes": ledger.stat().st_size,
        "stages": asdict(timings),
        "execute_wall_seconds": execution_seconds,
        "frequency_wall_seconds": frequency_seconds,
        "preparation_execute_frequency_wall_seconds": total_seconds,
        "frequency_output_bytes": sum(path.stat().st_size for path in result.paths),
        "frequency_output_sha256": {path.name: sha256_file(path) for path in result.paths},
        "end_to_end_events_per_second": summary.recorded / total_seconds,
        "frequency_scopes": result.scopes,
        "frequency_point_results_complete": result.point_results_complete,
        "execute_events_per_second": summary.recorded / execution_seconds,
        "execute_plus_frequency_events_per_second": summary.recorded / (execution_seconds + frequency_seconds),
    }


def _runtime_receipt(wheel_artifact: Path | None) -> dict[str, object]:
    identity = identify_implementation()
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "host": platform.node(),
        "logical_cpus": os.cpu_count(),
        "processor": platform.processor(),
        "thread_environment": {
            key: os.environ.get(key)
            for key in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
        },
        "package_code_identity": identity.revision,
        "package_version": identity.package_version,
        "import_path": pyrorb.__file__,
        "wheel_sha256": verify_installed_wheel(wheel_artifact) if wheel_artifact is not None else None,
        "benchmark_script_sha256": sha256_file(Path(__file__)),
        "baseline_manifest_sha256": sha256_file(BASELINE_MANIFEST),
    }


def _verify_frozen_hash(name: str, actual: str, expected: str) -> None:
    if actual != expected:
        message = f"Frozen benchmark input differs: {name}: expected {expected}, got {actual}"
        raise ValueError(message)


def _write_json(path: Path, payload: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def _write_receipt(directory: Path, report: dict[str, object], started: float) -> None:
    report["output_directory_bytes_before_receipt"] = sum(
        path.stat().st_size for path in directory.rglob("*") if path.is_file()
    )
    report["full_benchmark_wall_seconds_before_receipt"] = perf_counter() - started
    _write_json(directory / "benchmark.json", report)
    print(json.dumps(report, indent=2, sort_keys=True))


def _copy_saved_inputs(directory: Path, manifest: dict[str, object]) -> None:
    root = BASELINE_MANIFEST.parent.parent
    hashes = {
        cast("str", item["path"]): cast("str", item["sha256"])
        for item in cast("list[dict[str, object]]", manifest["files"])
    }
    sources = {
        "examples/synthetic-run.json": "synthetic-run.json",
        "examples/arr-design-synthetic-ifd.csv": "ifd.csv",
        "examples/arr-design-synthetic-patterns.csv": "patterns.csv",
        "examples/mc-preburst-config.json": "mc-preburst-config.json",
        "tests/fixtures/arr/2016-era-synthetic.txt": "2016-era-synthetic.txt",
    }
    for relative, name in sources.items():
        contents = (root / relative).read_bytes()
        if hashlib.sha256(contents).hexdigest() != hashes[relative]:
            message = f"Frozen saved-plan fixture bytes differ: {relative}"
            raise ValueError(message)
        with (directory / name).open("xb") as stream:
            stream.write(contents)


def _saved_plan(directory: Path, recipe: dict[str, object]) -> tuple[Path, Path, Path]:
    """Use the existing #146 plan factory with the frozen public source recipe."""
    model = from_json((directory / "synthetic-run.json").read_text(encoding="utf-8"))
    if not isinstance(model, RunModel):
        message = "Frozen saved-plan fixture did not produce a run model"
        raise TypeError(message)
    project = directory / "project.json"
    write_project(project, Project("integrated_mc", "explicit", EmbeddedRun(model), engine=CMD))
    ifd = directory / "ifd.csv"
    patterns = directory / "patterns.csv"
    loss = recipe["loss"]
    loss_source = directory / "authored-loss.json"
    _write_json(loss_source, loss)
    duration = cast("int", recipe["duration_min"])
    lower, upper = cast("str", recipe["aep_lower"]), cast("str", recipe["aep_upper"])
    spec: dict[str, object] = {
        "schema_version": 1,
        "policy": {"id": "monte-carlo-statistics", "version": "1", "status": "reviewed"},
        "scenario_id": "synthetic",
        "duration_min": duration,
        "sources": {
            "ifd": sha256_file(ifd),
            "temporal_patterns": sha256_file(patterns),
            "initial_loss": sha256_file(loss_source),
        },
        "rng": {
            "algorithm": "hmac-sha256-53-v1",
            "derivation": "canonical-json-domain-separated-v1",
            "root_seed": recipe["root_seed"],
        },
        "within_stratum": "uniform_aep_mass_v1",
        "strata": [
            {
                "id": "h1",
                "aep_lower": lower,
                "aep_upper": upper,
                "probability_mass": str(Decimal(upper) - Decimal(lower)),
                "count": recipe["event_count"],
            },
        ],
        "ifd": ifd_from_bom(read_bom_ifd_csv(ifd), duration),
        "tp_bins": [{"id": "rare", "aep_lower": lower, "aep_upper": upper, "choices": recipe["tp_choices"]}],
        "loss": loss,
        "fixed_parameters": [
            {"name": "kc", "value": "0.5", "unit": "RORB_coefficient"},
            {"name": "m", "value": "1", "unit": "dimensionless"},
            {"name": "continuing", "value": "0.1", "unit": "mm/h"},
        ],
        "arf_policy": "catchment-wide-once-after-sampling-by-event-owner",
        "preburst_policy": "storm-IL-before-one-time-preburst-adjustment-by-event-owner",
        "joint_policy": "conditional-tp-on-aep__independent-storm-il-v1",
    }
    spec_path = directory / "spec.json"
    _write_json(spec_path, spec)
    plan, samples = create_saved_sample_plan(spec_path, directory / "study")
    return project, plan, samples


_SavedDraw = tuple[str, int, Decimal, Decimal, Decimal, Decimal, Decimal]


def _measure_saved_variant(
    directory: Path,
    plan: Path,
    samples: Path,
    variant: str,
    config: Path | None,
    recipe: dict[str, object],
) -> tuple[dict[str, object], tuple[_SavedDraw, ...]]:
    request = directory / f"{variant}.jsonl"
    started = perf_counter()
    prepared = prepare_saved_sample_plan(
        directory / "project.json",
        plan,
        samples,
        request,
        ifd_path=directory / "ifd.csv",
        patterns_path=directory / "patterns.csv",
        arf_region=cast("str", recipe["arf_region"]),
        dry_tail_min=cast("int", recipe["dry_tail_min"]),
        loss_source_path=directory / "authored-loss.json",
        preburst_config_path=config,
    )
    preparation_seconds = perf_counter() - started
    records: list[EffectiveMCEvent] = []
    started = perf_counter()
    verified, digest = validate_effective_request(request, validate_record=records.append)
    validation_seconds = perf_counter() - started
    if verified != prepared or len(records) != recipe["event_count"]:
        message = "Saved-plan benchmark did not materialise its complete frozen population"
        raise ValueError(message)
    draws = tuple(
        (
            record.sample_id,
            record.original_tp_order,
            record.rainfall_aep_percent,
            record.gross_depth_mm,
            record.arf_factor,
            record.storm_initial_loss_mm,
            record.probability_weight,
        )
        for record in records
    )
    positive_preburst = sum(record.preburst_depth_mm > 0 for record in records)
    expected_positive = 0 if variant == "none" else len(records)
    expected_policy = "none" if variant == "none" else "complete_storm"
    if positive_preburst != expected_positive or any(record.loss_policy != expected_policy for record in records):
        message = "Saved-plan benchmark preburst variant did not exercise its declared policy"
        raise ValueError(message)
    return {
        "variant": variant,
        "policy_id": verified.policy_id,
        "events": verified.event_count,
        "distinct_rainfall_aeps": len({record.rainfall_aep_percent for record in records}),
        "distinct_tp_source_orders": len({record.original_tp_order for record in records}),
        "distinct_storm_initial_losses": len({record.storm_initial_loss_mm for record in records}),
        "positive_preburst_events": positive_preburst,
        "request_sha256": digest,
        "request_bytes": request.stat().st_size,
        "preparation_wall_seconds": preparation_seconds,
        "validation_wall_seconds": validation_seconds,
    }, draws


def _saved_plan_cohort(directory: Path, wheel_artifact: Path | None) -> None:
    """Preparation-only control; fixed-cell complete storms cannot estimate annual AEP."""
    started = perf_counter()
    manifest = cast("dict[str, object]", json.loads(BASELINE_MANIFEST.read_bytes()))
    recipe = cast("dict[str, object]", manifest["saved_plan"])
    _copy_saved_inputs(directory, manifest)
    plan_started = perf_counter()
    project, plan, samples = _saved_plan(directory, recipe)
    plan_seconds = perf_counter() - plan_started
    absolute_config = directory / "mc-preburst-config.json"
    ratio_config = directory / "ratio-preburst.json"
    ratio = cast("dict[str, object]", json.loads(absolute_config.read_bytes()))
    cast("dict[str, object]", ratio["loss"])["depth_basis"] = "ratio_x_areal_reduced_design_depth"
    _write_json(ratio_config, ratio)
    configs = {"none": None, "as_exported_depth": absolute_config, "ratio_x_areal_reduced_design_depth": ratio_config}
    receipts: list[dict[str, object]] = []
    baseline_draws: tuple[_SavedDraw, ...] | None = None
    for variant in cast("list[str]", recipe["preburst_variants"]):
        receipt, draws = _measure_saved_variant(directory, plan, samples, variant, configs[variant], recipe)
        if baseline_draws is not None and draws != baseline_draws:
            message = "Saved-plan benchmark changed sampled identities, inputs or weights between variants"
            raise ValueError(message)
        baseline_draws = draws
        receipts.append(receipt)
    if not baseline_draws:
        message = "Saved-plan benchmark has no draws"
        raise ValueError(message)
    if any(len({draw[column] for draw in baseline_draws}) < 2 for column in (1, 2, 5)):
        message = "Saved-plan benchmark must vary temporal pattern, rainfall AEP and storm initial loss"
        raise ValueError(message)
    files = {
        path.name: {"sha256": sha256_file(path), "bytes": path.stat().st_size}
        for path in sorted(directory.iterdir())
        if path.is_file()
    }
    frozen = cast("dict[str, dict[str, str]]", manifest["generated_input_hashes"])["saved_plan"]
    for name, expected in frozen.items():
        _verify_frozen_hash(name, cast("str", files[name]["sha256"]), expected)
    report: dict[str, object] = {
        **_runtime_receipt(wheel_artifact),
        "purpose": "saved_plan_preparation_cohort_not_routed_or_annual_frequency",
        "engine": CMD.engine,
        "profile": CMD.numerical_profile,
        "recipe": recipe["recipe"],
        "routed": False,
        "plan_creation_wall_seconds": plan_seconds,
        "project_sha256": sha256_file(project),
        "plan_sha256": sha256_file(plan),
        "samples_sha256": sha256_file(samples),
        "files": files,
        "variants": receipts,
    }
    _write_receipt(directory, report, started)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory, never an existing study")
    parser.add_argument("--events", type=int, help="authored event count (default 40)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare-only", action="store_true", help="freeze authored inputs without routing")
    modes.add_argument("--saved-plan-cohort", action="store_true", help="fixed 256-draw saved-plan preparation control")
    parser.add_argument("--workers", nargs="+", type=int, default=[1, 2, 4])
    parser.add_argument("--worker-mode", choices=("process", "thread"), default="process")
    parser.add_argument("--chunk-size", type=int, default=4)
    parser.add_argument("--checkpoint-batch-size", type=int, default=256)
    parser.add_argument("--compare-serial", action="store_true", help="also run the per-event sync baseline")
    parser.add_argument("--scalar-preparation", action="store_true", help="use the scalar authored materialiser")
    parser.add_argument("--wheel-artifact", type=Path)
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    args = parser.parse_args(argv)
    output: Path = args.output.absolute()
    if args.saved_plan_cohort:
        if args.events is not None or args.scalar_preparation:
            parser.error("--saved-plan-cohort uses the frozen manifest event count and saved-plan bridge")
        output.mkdir(parents=True, exist_ok=False)
        _saved_plan_cohort(output, args.wheel_artifact)
        return 0
    count: int = 40 if args.events is None else args.events
    worker_counts: list[int] = args.workers
    checkpoint_size: int = args.checkpoint_batch_size
    implementation: CmdImplementation = args.cmd_implementation
    worker_mode: MCWorkerMode = args.worker_mode
    if worker_mode == "thread" and implementation != "numba":
        parser.error("Thread workers require --cmd-implementation numba")
    if count < 2 or min(args.chunk_size, checkpoint_size, *worker_counts) < 1:
        parser.error("At least two events and positive worker, chunk and checkpoint sizes are required")
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    project, request = _prepare(output, count, scalar_preparation=args.scalar_preparation)
    preparation_seconds = perf_counter() - started
    manifest = cast("dict[str, object]", json.loads(BASELINE_MANIFEST.read_bytes()))
    frozen = cast("dict[str, dict[str, str]]", manifest["generated_input_hashes"])["authored"]
    project_sha256 = sha256_file(project)
    patterns_sha256 = sha256_file(output / "patterns.csv")
    request_sha256 = sha256_file(request)
    _verify_frozen_hash("project.json", project_sha256, frozen["project.json"])
    _verify_frozen_hash("patterns.csv", patterns_sha256, frozen["patterns.csv"])
    if (expected := frozen.get(str(count))) is not None:
        _verify_frozen_hash(f"effective.jsonl ({count} events)", request_sha256, expected)
    configs = {} if args.prepare_only else dict.fromkeys((workers, checkpoint_size) for workers in worker_counts)
    if args.compare_serial and not args.prepare_only:
        configs = {(1, 1): None, **configs}
    receipts = [
        _measure(
            project,
            request,
            workers=workers,
            chunk_size=args.chunk_size,
            checkpoint_size=checkpoint,
            wheel_artifact=args.wheel_artifact,
            preparation_seconds=preparation_seconds,
            cmd_implementation=implementation,
            worker_mode=worker_mode,
        )
        for workers, checkpoint in configs
    ]
    if receipts and len({receipt["ledger_sha256"] for receipt in receipts}) != 1:
        message = "Serial and parallel benchmark ledgers are not byte-identical"
        raise ValueError(message)
    report: dict[str, object] = {
        **_runtime_receipt(args.wheel_artifact),
        "purpose": "authored_synthetic_orchestration_benchmark_not_scientific_acceptance",
        "engine": CMD.engine,
        "profile": CMD.numerical_profile,
        "implementation": implementation,
        "compiled_dependencies": cmd_implementation_identity(implementation),
        "routed": not args.prepare_only,
        "event_count": count,
        "project_sha256": project_sha256,
        "patterns_sha256": patterns_sha256,
        "preparation_mode": "scalar" if args.scalar_preparation else "prepared",
        "sources": 11,
        "reaches": 17,
        "sites": 2,
        "inclusive_ordinates": WET_STEPS + DRY_STEPS + 1,
        "request_sha256": request_sha256,
        "request_bytes": request.stat().st_size,
        "effective_request_preparation_seconds": preparation_seconds,
        "runs": receipts,
    }
    _write_receipt(output, report, started)
    return 0


if __name__ == "__main__":
    sys.exit(main())
