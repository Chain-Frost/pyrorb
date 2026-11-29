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
from pathlib import Path
from time import perf_counter

from runoff_routing.arr_patterns import read_pattern_file
from runoff_routing.engine_types import EngineSelection
from runoff_routing.monte_carlo_effective import (
    EffectiveMCEvent,
    MCPopulation,
    MCRequestHeader,
    materialise_arr_sample,
    preparation_model_sha256,
    sha256_file,
    write_effective_request,
)
from runoff_routing.monte_carlo_execution import MCRunTimings, execute_mc_request, iter_verified_mc_results
from runoff_routing.monte_carlo_frequency_bridge import write_mc_frequency
from runoff_routing.project_json import EmbeddedRun, Project, SourceFile, write_project
from runoff_routing.rorb_model import (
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
)

CMD = EngineSelection.for_engine("python-cmd")
DURATION_MIN = 1440
WET_STEPS = 24
DRY_STEPS = 176
PATTERN_COUNT = 10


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


def _prepare(directory: Path, count: int) -> tuple[Path, Path]:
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
    )
    synthetic_source = hashlib.sha256(b"authored synthetic depth, not BoM evidence").hexdigest()

    def records() -> Iterator[EffectiveMCEvent]:
        for index in range(count):
            yield materialise_arr_sample(
                model=model,
                pattern_set=pattern_set,
                pattern_source_order=1 + index % PATTERN_COUNT,
                sample_id=f"authored-{index:08d}",
                scenario_id="benchmark",
                stratum_id="h1",
                stratum_mass=Decimal(1),
                stratum_size=count,
                rainfall_aep_percent=Decimal(2),
                gross_depth_mm=Decimal(0 if index % 25 == 0 else 30 + index % 171),
                bom_source_sha256=synthetic_source,
                arf_region="South-West Western Australia",
                storm_initial_loss_mm=Decimal(5 + index % 10),
                preburst_depth_mm=Decimal(0),
                preburst_policy="none",
                dry_tail_min=DRY_STEPS * 60,
            )

    write_effective_request(request, header, records())
    return project, request


def _measure(
    project: Path, request: Path, *, workers: int, chunk_size: int, checkpoint_size: int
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
        timings=timings,
    )
    execution_seconds = perf_counter() - started
    if not summary.complete or summary.zero_peak_events == 0:
        message = f"Authored benchmark has missing/failed events or no zero-flow control: {summary.to_text()}"
        raise ValueError(message)
    started = perf_counter()
    result = write_mc_frequency(
        project,
        request,
        ledger,
        project.parent / f"{stem}-frequency",
        target_aeps=(0.1, 0.02),
        read_rows=iter_verified_mc_results,
    )
    frequency_seconds = perf_counter() - started
    return {
        "workers": workers,
        "chunk_size": chunk_size,
        "checkpoint_batch_size": checkpoint_size,
        "events": summary.recorded,
        "zero_peak_events": summary.zero_peak_events,
        "ledger_sha256": summary.ledger_sha256,
        "ledger_bytes": ledger.stat().st_size,
        "stages": asdict(timings),
        "execute_wall_seconds": execution_seconds,
        "frequency_wall_seconds": frequency_seconds,
        "frequency_scopes": result.scopes,
        "frequency_point_results_complete": result.point_results_complete,
        "execute_events_per_second": summary.recorded / execution_seconds,
        "execute_plus_frequency_events_per_second": summary.recorded / (execution_seconds + frequency_seconds),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory, never an existing study")
    parser.add_argument("--events", type=int, default=40)
    parser.add_argument("--workers", nargs="+", type=int, default=[1, 2, 4])
    parser.add_argument("--chunk-size", type=int, default=4)
    parser.add_argument("--checkpoint-batch-size", type=int, default=256)
    args = parser.parse_args()
    worker_counts: list[int] = args.workers
    checkpoint_size: int = args.checkpoint_batch_size
    if min(args.events, args.chunk_size, checkpoint_size, *worker_counts) < 1:
        parser.error("Event count, workers, chunk size and checkpoint size must be positive")
    output: Path = args.output.absolute()
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    project, request = _prepare(output, args.events)
    preparation_seconds = perf_counter() - started
    configs = dict.fromkeys([(1, 1), *((workers, checkpoint_size) for workers in worker_counts)])
    receipts = [
        _measure(project, request, workers=workers, chunk_size=args.chunk_size, checkpoint_size=checkpoint)
        for workers, checkpoint in configs
    ]
    if len({receipt["ledger_sha256"] for receipt in receipts}) != 1:
        message = "Serial and parallel benchmark ledgers are not byte-identical"
        raise ValueError(message)
    report = {
        "purpose": "authored_synthetic_orchestration_benchmark_not_scientific_acceptance",
        "engine": CMD.engine,
        "profile": CMD.numerical_profile,
        "python": sys.version,
        "platform": platform.platform(),
        "logical_cpus": os.cpu_count(),
        "sources": 11,
        "reaches": 17,
        "sites": 2,
        "inclusive_ordinates": WET_STEPS + DRY_STEPS + 1,
        "request_sha256": sha256_file(request),
        "request_bytes": request.stat().st_size,
        "effective_request_preparation_seconds": preparation_seconds,
        "runs": receipts,
    }
    encoded = json.dumps(report, indent=2, sort_keys=True)
    (output / "benchmark.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
