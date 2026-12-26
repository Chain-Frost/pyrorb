"""Resumable Monte Carlo execution through the existing prepared #119 event iterator.

Sampling, probability-to-depth conversion and frequency interpolation are owned by
#146 and #147. This implementation stores no full batch of Q arrays in memory.
The JSONL execution request is an immutable boundary, not a second sample plan.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from functools import partial
from pathlib import Path

from ._mc_extension import extend_mc_execution
from ._mc_ledger import (
    ENGINEERING_LEDGER_VERSION,
    LEDGER_FORMAT,
    LEDGER_VERSION,
    NATIVE_LEDGER_VERSION,
    MCRunError,
    MCRunSummary,
    build_ledger_header,
    mc_cmd_runtime_identity,
    mc_reach_runtime_identity,
    summarise_ledger,
    validate_project_subset,
)
from ._mc_run import MCRunTimings, execute_mc_request, iter_verified_mc_results, replay_mc_event, simulate_mc
from ._mc_workers import MCWorkerMode
from .engine_types import EngineSelection
from .monte_carlo_bridge import create_saved_sample_plan, prepare_saved_sample_plan, read_plan_spec
from .monte_carlo_effective import (
    validate_effective_request,
    write_effective_request,
)
from .monte_carlo_frequency_bridge import frequency_from_rows, write_mc_frequency
from .monte_carlo_native_frequency import read_native_frequency_metadata
from .monte_carlo_plan import read_loss_cases, write_paired_loss_plans
from .native_cmd import NativeConfiguration
from .project_json import load_project

__all__ = [
    "ENGINEERING_LEDGER_VERSION",
    "LEDGER_FORMAT",
    "LEDGER_VERSION",
    "NATIVE_LEDGER_VERSION",
    "MCRunError",
    "MCRunSummary",
    "MCRunTimings",
    "MCWorkerMode",
    "create_saved_sample_plan",
    "execute_mc_request",
    "extend_mc_execution",
    "frequency_from_rows",
    "iter_verified_mc_results",
    "main",
    "mc_cmd_runtime_identity",
    "mc_reach_runtime_identity",
    "replay_mc_event",
    "simulate_mc",
    "summarise_ledger",
    "write_effective_request",
]


def _plan_cli_action(options: argparse.Namespace) -> int:
    if options.loss_cases is None:
        paths = create_saved_sample_plan(options.spec, options.output_prefix)
        print(f"Created immutable B sample-plan files: {paths[0]}, {paths[1]}")
    else:
        index = write_paired_loss_plans(
            options.output_prefix, read_plan_spec(options.spec).spec(), read_loss_cases(options.loss_cases)
        )
        print(f"Created immutable paired fixed-loss sample plans: {index}")
    return 0


def _preparation_cli_action(options: argparse.Namespace) -> int | None:
    """Text-mode B plan and E materialisation use exactly one sampler and source profile."""
    if getattr(options, "native_config", None) is not None:
        options.native_config = NativeConfiguration.from_file(options.native_config)
    if options.command == "simulate":
        report = simulate_mc(
            options.project,
            options.spec,
            ifd_path=options.ifd,
            patterns_path=options.patterns,
            arf_region=options.arf_region,
            target_aeps=tuple(options.aep or ()),
            native_metadata=read_native_frequency_metadata(options.native_frequency_metadata)
            if options.native_frequency_metadata is not None
            else None,
            dry_tail_min=options.dry_tail_min,
            loss_source_path=options.loss_source,
            preburst_config_path=options.preburst_config,
            selection=EngineSelection.for_engine(options.engine) if options.engine else None,
            workers=options.workers,
            chunk_size=options.chunk_size,
            cmd_implementation=options.cmd_implementation,
            reach_implementation=options.reach_implementation,
            worker_mode=options.worker_mode,
            retain_request=options.retain_request,
        )
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
        return 0 if report["point_results_complete"] else 2
    if options.command == "plan":
        return _plan_cli_action(options)
    if options.command == "prepare":
        header = prepare_saved_sample_plan(
            options.project,
            options.plan,
            options.samples,
            options.request,
            ifd_path=options.ifd,
            patterns_path=options.patterns,
            arf_region=options.arf_region,
            dry_tail_min=options.dry_tail_min,
            loss_source_path=options.loss_source,
            preburst_config_path=options.preburst_config,
        )
        print(f"Prepared {header.event_count} exact B samples without new randomness: {options.request}")
        return 0
    if options.command == "extend":
        if options.numerical_profile is not None and options.engine is None:
            message = "--numerical-profile requires --engine"
            raise MCRunError(message)
        selected = (
            EngineSelection.for_engine(options.engine, options.numerical_profile)
            if options.engine is not None
            else None
        )
        result = extend_mc_execution(
            options.project,
            options.old_request,
            options.old_ledger,
            options.new_request,
            options.new_ledger,
            checkpoint_batch_size=options.checkpoint_batch_size,
            selection=selected,
            wheel_artifact=options.wheel_artifact,
            native_config=options.native_config,
            cmd_implementation=options.cmd_implementation,
            reach_implementation=options.reach_implementation,
        )
        print(result.to_text(), end="")
        return 0 if result.complete else 2
    if options.command == "validate":
        header, digest = validate_effective_request(options.request)
        print(f"Valid effective request: {header.event_count} samples; SHA-256 {digest}")
        return 0
    return None


def _run_cli(args: argparse.Namespace, selected: EngineSelection | None) -> int:
    timings = MCRunTimings() if args.timings else None
    report = execute_mc_request(
        args.project,
        args.request,
        args.ledger,
        resume=args.resume,
        selection=selected,
        wheel_artifact=args.wheel_artifact,
        workers=args.workers,
        chunk_size=args.chunk_size,
        checkpoint_batch_size=args.checkpoint_batch_size,
        recover_partial_tail=args.recover_partial_tail,
        timings=timings,
        native_config=args.native_config,
        cmd_implementation=args.cmd_implementation,
        reach_implementation=args.reach_implementation,
        worker_mode=args.worker_mode,
    )
    print(report.to_text(), end="")
    if timings is not None:
        print(json.dumps(asdict(timings), sort_keys=True), file=sys.stderr)
    return 0 if report.complete else 2


def _frequency_cli_options(parser: argparse.ArgumentParser) -> None:
    policy = parser.add_mutually_exclusive_group(required=True)
    policy.add_argument("--aep", type=float, action="append", help="target flood AEP fraction for the weighted report")
    policy.add_argument("--native-frequency-metadata", type=Path, help="source-bound native result policy JSON")


def main(argv: list[str] | None = None) -> int:
    """Explicit-event MC CLI: validate, stream, resume, inspect and deterministic replay."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.monte_carlo_execution")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("plan", help="create B's immutable sample plan from a JSON spec")
    create.add_argument("spec", type=Path)
    create.add_argument("output_prefix", type=Path)
    create.add_argument("--loss-cases", type=Path, help="ordered fixed IL/CL JSON records; output is a new directory")
    prepare = commands.add_parser("prepare", help="materialise stored #146 draws into ready #119 events")
    prepare.add_argument("project", type=Path)
    prepare.add_argument("plan", type=Path)
    prepare.add_argument("samples", type=Path)
    prepare.add_argument("request", type=Path)
    prepare.add_argument("--ifd", type=Path, required=True)
    prepare.add_argument("--patterns", type=Path, required=True)
    prepare.add_argument("--arf-region", required=True)
    prepare.add_argument("--dry-tail-min", type=int, default=0)
    prepare.add_argument("--loss-source", type=Path)
    prepare.add_argument("--preburst-config", type=Path, help="fixed ARR preburst table cell and preparation policy")
    simulate = commands.add_parser("simulate", help="generate, route and report in memory")
    simulate.add_argument("project", type=Path)
    simulate.add_argument("spec", type=Path)
    simulate.add_argument("--engine", choices=("python-cmd", "python"))
    simulate.add_argument("--ifd", type=Path, required=True)
    simulate.add_argument("--patterns", type=Path, required=True)
    simulate.add_argument("--arf-region", required=True)
    simulate.add_argument("--dry-tail-min", type=int, default=0)
    simulate.add_argument("--loss-source", type=Path)
    simulate.add_argument("--preburst-config", type=Path)
    _frequency_cli_options(simulate)
    simulate.add_argument("--retain-request", type=Path)
    simulate.add_argument("--workers", type=int, default=1)
    simulate.add_argument("--chunk-size", type=int, default=64)
    simulate.add_argument("--worker-mode", choices=("process", "thread"), default="process")
    simulate.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    simulate.add_argument("--reach-implementation", choices=("reference", "numba"), default="reference")
    validate = commands.add_parser("validate", help="verify all effective events and original source hashes")
    validate.add_argument("request", type=Path)
    run = commands.add_parser("run", help="run or resume an exact effective request")
    run.add_argument("project", type=Path)
    run.add_argument("request", type=Path)
    run.add_argument("ledger", type=Path)
    run.add_argument("--resume", action="store_true")
    run.add_argument("--workers", type=int, default=1)
    run.add_argument("--worker-mode", choices=("process", "thread"), default="process")
    run.add_argument("--chunk-size", type=int, default=64)
    run.add_argument("--checkpoint-batch-size", type=int, default=256)
    run.add_argument("--recover-partial-tail", action="store_true")
    run.add_argument("--timings", action="store_true")
    replay = commands.add_parser("replay", help="re-execute one checkpointed representative event")
    replay.add_argument("project", type=Path)
    replay.add_argument("request", type=Path)
    replay.add_argument("ledger", type=Path)
    replay.add_argument("sample_id")
    replay.add_argument("output_prefix", type=Path)
    extension = commands.add_parser("extend", help="reuse unchanged event computations under a new B plan revision")
    extension.add_argument("project", type=Path)
    extension.add_argument("old_request", type=Path)
    extension.add_argument("old_ledger", type=Path)
    extension.add_argument("new_request", type=Path)
    extension.add_argument("new_ledger", type=Path)
    extension.add_argument(
        "--checkpoint-batch-size", type=int, default=1, help="Synchronise every N extension records (default 1)"
    )
    frequency = commands.add_parser("frequency", help="report weighted or source-bound native frequency")
    frequency.add_argument("project", type=Path)
    frequency.add_argument("request", type=Path)
    frequency.add_argument("ledger", type=Path)
    frequency.add_argument("output_prefix", type=Path)
    _frequency_cli_options(frequency)
    frequency.add_argument("--confidence-level", type=float, default=0.95)
    frequency.add_argument("--relative-aep-screen", type=float, default=0.2)
    inspect = commands.add_parser("inspect", help="report checkpoint completeness without a frequency estimate")
    inspect.add_argument("project", type=Path)
    inspect.add_argument("request", type=Path)
    inspect.add_argument("ledger", type=Path)
    inspect.add_argument("--expected-ledger-sha256", help="independently stored ledger file SHA-256")
    for sub in (run, replay, inspect, frequency, extension):
        sub.add_argument("--engine", choices=("python", "python-cmd", "rorb-cmd"))
        sub.add_argument("--native-config", type=Path)
        sub.add_argument("--numerical-profile")
        sub.add_argument("--wheel-artifact", type=Path)
        sub.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
        sub.add_argument("--reach-implementation", choices=("reference", "numba"), default="reference")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        early = _preparation_cli_action(args)
        if early is not None:
            return early
        if args.numerical_profile is not None and args.engine is None:
            message = "--numerical-profile requires --engine"
            raise MCRunError(message)
        selected = EngineSelection.for_engine(args.engine, args.numerical_profile) if args.engine is not None else None
        if args.command == "run":
            return _run_cli(args, selected)
        if args.command == "frequency":
            result = write_mc_frequency(
                args.project,
                args.request,
                args.ledger,
                args.output_prefix,
                target_aeps=tuple(args.aep or ()),
                native_metadata=read_native_frequency_metadata(args.native_frequency_metadata)
                if args.native_frequency_metadata is not None
                else None,
                selection=selected,
                wheel_artifact=args.wheel_artifact,
                read_rows=partial(
                    iter_verified_mc_results,
                    cmd_implementation=args.cmd_implementation,
                    reach_implementation=args.reach_implementation,
                    native_config=args.native_config,
                ),
                confidence_level=args.confidence_level,
                relative_aep_screen=args.relative_aep_screen,
            )
            print(f"Weighted frequency: {result.scopes} physical populations; complete={result.point_results_complete}")
            return 0 if result.point_results_complete else 2
        if args.command == "replay":
            report = replay_mc_event(
                args.project,
                args.request,
                args.ledger,
                args.sample_id,
                args.output_prefix,
                selection=selected,
                wheel_artifact=args.wheel_artifact,
                native_config=args.native_config,
                cmd_implementation=args.cmd_implementation,
                reach_implementation=args.reach_implementation,
            )
            print(report.to_text(), end="")
            return 0 if report.succeeded else 2
        _, digest = validate_effective_request(args.request)
        loaded = load_project(args.project)
        validate_project_subset(loaded)
        selected = loaded.project.engine if selected is None else selected
        expected = build_ledger_header(
            loaded,
            digest,
            selection=selected,
            wheel_artifact=args.wheel_artifact,
            request_path=args.request,
            native_config=args.native_config,
            cmd_implementation=args.cmd_implementation,
            reach_implementation=args.reach_implementation,
        )
        result = summarise_ledger(
            args.ledger, args.request, expected, expected_ledger_sha256=args.expected_ledger_sha256
        )
        print(result.to_text(), end="")
    except (OSError, ValueError, TypeError, ArithmeticError) as exc:
        print(f"MC execution failed: {exc}", file=sys.stderr)
        return 2
    else:
        return 0 if result.complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
