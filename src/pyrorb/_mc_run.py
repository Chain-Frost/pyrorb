"""Orchestrate streaming Monte Carlo runs, durable checkpoints and verified event replay."""

from __future__ import annotations

import hashlib
import time
from collections import Counter
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import partial
from itertools import islice
from pathlib import Path
from queue import Full, Queue
from typing import TYPE_CHECKING, TypeVar, cast

from ._engine_warnings import formula_transfer_warnings
from ._mc_ledger import (
    STATUS_OK,
    MCRunError,
    MCRunSummary,
    append_ledger_batch,
    build_ledger_header,
    checked_rows,
    count_ledger_record,
    event_row,
    existing_prefix,
    mc_cmd_runtime_identity,
    mc_reach_runtime_identity,
    new_ledger,
    read_ledger,
    summarise_ledger,
    truncate_partial_tail,
    validate_fixed_parameters,
    validate_mc_reach_selection,
    validate_project_subset,
)
from ._mc_workers import (
    ChunkResult,
    MCWorkerMode,
    route_mc_chunks,
    validate_execution_options,
    validate_required_print_window,
)
from .cmd_engine import CmdImplementation
from .engine_provenance import identify_implementation
from .engine_types import EngineSelection
from .monte_carlo_bridge import prepare_mc_stream, read_plan_spec
from .monte_carlo_effective import (
    EffectiveMCEvent,
    MCRequestHeader,
    encode_jsonl_line,
    iter_effective_events,
    iter_validated_effective_events,
    read_header,
    sha256_file,
    validate_effective_request,
    validate_mc_stream,
    write_effective_request,
)
from .monte_carlo_frequency_bridge import frequency_from_rows, native_frequency_source_binding
from .native_cmd import NativeConfiguration, validate_native_event_source
from .project_batch import (
    ProjectBatchReport,
    run_project_events,
    write_batch_results,
)
from .project_json import load_project
from .reach_routing import ReachImplementation

if TYPE_CHECKING:
    from .monte_carlo_native_frequency import NativeFrequencyMetadata


@dataclass(slots=True)
class MCRunTimings:
    """Wall-clock stages and summed worker elapsed time, in seconds."""

    validation_seconds: float = 0.0
    execution_seconds: float = 0.0
    worker_preparation_seconds: float = 0.0
    worker_routing_seconds: float = 0.0
    worker_compaction_seconds: float = 0.0
    checkpoint_seconds: float = 0.0
    aggregation_seconds: float = 0.0


_Batch = TypeVar("_Batch")
_Result = TypeVar("_Result")


@contextmanager
def _background_writer(
    write: Callable[[Iterator[_Batch]], _Result],
) -> Generator[tuple[Callable[[_Batch], None], Future[_Result]], None, None]:
    """A single ordered writer with bounded buffering and producer-visible failures."""
    pending: Queue[tuple[_Batch] | tuple[()]] = Queue(maxsize=2)

    def batches() -> Iterator[_Batch]:
        while batch := pending.get():
            yield batch[0]

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="mc-writer") as pool:
        finished = pool.submit(write, batches())

        def enqueue(message: tuple[_Batch] | tuple[()]) -> None:
            while not finished.done():
                try:
                    pending.put(message, timeout=0.1)
                except Full:
                    continue
                return
            finished.result()

        try:
            yield lambda batch: enqueue((batch,)), finished
        finally:
            enqueue(())
            finished.result()


def _checkpoint_chunks(
    path: Path,
    chunks: Iterator[ChunkResult],
    previous: str,
    batch_size: int,
    timings: MCRunTimings,
    *,
    update_digest: Callable[[bytearray], None] | None = None,
) -> tuple[Counter[str], int]:
    write = partial(
        _write_checkpoint_chunks,
        path,
        previous=previous,
        batch_size=batch_size,
        timings=timings,
        update_digest=update_digest,
    )
    with _background_writer(write) as (submit, result):
        for chunk in chunks:
            submit(chunk)
    return result.result()


def _write_checkpoint_chunks(
    path: Path,
    chunks: Iterator[ChunkResult],
    previous: str,
    batch_size: int,
    timings: MCRunTimings,
    *,
    update_digest: Callable[[bytearray], None] | None = None,
) -> tuple[Counter[str], int]:
    """The parent writes ordered batches and accounts for the newly written records."""
    buffered: list[dict[str, object]] = []
    counts: Counter[str] = Counter()
    zeros = 0
    timings.worker_preparation_seconds = 0.0
    timings.worker_routing_seconds = 0.0
    timings.worker_compaction_seconds = 0.0
    timings.checkpoint_seconds = 0.0
    with path.open("ab") as stream:
        for chunk in chunks:
            timings.worker_preparation_seconds += chunk.preparation_seconds
            timings.worker_routing_seconds += chunk.routing_seconds
            timings.worker_compaction_seconds += chunk.compaction_seconds
            for row in chunk.rows:
                zeros += count_ledger_record(row, counts)
                buffered.append(row)
                if len(buffered) == batch_size:
                    started = time.perf_counter()
                    previous = append_ledger_batch(stream, buffered, previous, update_digest=update_digest)
                    timings.checkpoint_seconds += time.perf_counter() - started
                    buffered.clear()
        if buffered:
            started = time.perf_counter()
            append_ledger_batch(stream, buffered, previous, update_digest=update_digest)
            timings.checkpoint_seconds += time.perf_counter() - started
    return counts, zeros


def _summarise_fresh_ledger(
    path: Path, expected: int, counts: Counter[str], zeros: int, expected_digest: str
) -> MCRunSummary:
    """Verify the persisted bytes against the writer's digest, without decoding them again."""
    digest = sha256_file(path)
    if digest != expected_digest or sum(counts.values()) != expected:
        message = "MC persisted ledger differs from the complete ordered checkpoint writes"
        raise MCRunError(message)
    return MCRunSummary(expected, expected, dict(sorted(counts.items())), zeros, digest)


def _write_event_chunks(path: Path, header: MCRequestHeader, chunks: Iterator[tuple[EffectiveMCEvent, ...]]) -> None:
    write_effective_request(path, header, (event for chunk in chunks for event in chunk))


def simulate_mc(
    project_path: Path,
    spec_path: Path,
    *,
    ifd_path: Path,
    patterns_path: Path,
    arf_region: str,
    target_aeps: tuple[float, ...] = (),
    native_metadata: NativeFrequencyMetadata | None = None,
    dry_tail_min: int = 0,
    loss_source_path: Path | None = None,
    preburst_config_path: Path | None = None,
    selection: EngineSelection | None = None,
    workers: int = 1,
    chunk_size: int = 64,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    worker_mode: MCWorkerMode = "process",
    retain_request: Path | None = None,
) -> dict[str, object]:
    """Generate, route and aggregate a plan without intermediate files. Optionally retain the storms."""
    loaded = load_project(project_path)
    validate_project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    if selected.engine == "rorb-cmd" or (selected.engine == "python" and cmd_implementation != "reference"):
        message = "In-memory simulation requires a compatible Python engine and implementation"
        raise MCRunError(message)
    validate_mc_reach_selection(selected, cmd_implementation, reach_implementation)
    validate_execution_options(workers, chunk_size, 1, worker_mode, cmd_implementation, reach_implementation)
    reach_runtime = mc_reach_runtime_identity(reach_implementation)
    plan = read_plan_spec(spec_path)
    header, events = prepare_mc_stream(
        loaded,
        plan,
        (retain_request or spec_path).parent,
        ifd_path=ifd_path,
        patterns_path=patterns_path,
        arf_region=arf_region,
        dry_tail_min=dry_tail_min,
        selection=selected,
        preburst_config_path=preburst_config_path,
        loss_source_path=loss_source_path,
    )
    identity = identify_implementation()
    runtime = mc_cmd_runtime_identity(cmd_implementation)
    worker_identity: dict[str, object] = {
        "implementation_revision": identity.revision,
        "package_version": identity.package_version,
        "wheel_sha256": None,
        "cmd_runtime": runtime,
        **({"reach_runtime": reach_runtime} if reach_runtime else {}),
    }
    sites = tuple(item.identifier for item in loaded.run.catchment.print_locations)
    counts: Counter[str] = Counter()

    def rows() -> Generator[dict[str, object], None, None]:
        with ExitStack() as stack:
            retain_chunk = None
            if retain_request is not None:
                retain_chunk, _ = stack.enter_context(
                    _background_writer(partial(_write_event_chunks, retain_request, header))
                )
            validated = stack.enter_context(closing(validate_mc_stream(header, events)))
            results = stack.enter_context(
                closing(
                    route_mc_chunks(
                        validated,
                        project_path,
                        loaded,
                        selected,
                        None,
                        worker_identity,
                        cmd_implementation,
                        workers,
                        chunk_size,
                        worker_mode,
                        retain_chunk=retain_chunk,
                        reach_implementation=reach_implementation,
                    )
                )
            )
            for chunk in results:
                for row in chunk.rows:
                    counts[str(row["status"])] += 1
                    yield row

    anchor_binding = (
        native_frequency_source_binding(header, native_metadata, ifd_path) if native_metadata is not None else None
    )
    with closing(rows()) as computed:
        report, _, _ = frequency_from_rows(
            header, sites, computed, target_aeps, native_metadata=native_metadata, selection=selected
        )
    if anchor_binding is not None:
        report["ifd_anchor_binding"] = anchor_binding
    report.update(
        engine=selected.engine,
        numerical_profile=selected.numerical_profile,
        status_counts=dict(counts),
        project_sha256=hashlib.sha256(loaded.original_json_bytes).hexdigest(),
        implementation_revision=identity.revision,
        cmd_runtime=runtime,
        preparation=header.to_dict(),
    )
    if reach_runtime:
        report["reach_runtime"] = reach_runtime
    model_warnings = formula_transfer_warnings(loaded.run.catchment, selected.engine, selected.numerical_profile)
    if model_warnings:
        report["model_warnings"] = [item.to_dict() for item in model_warnings]
    return report


def execute_mc_request(
    project_path: Path,
    request_path: Path,
    ledger_path: Path,
    *,
    resume: bool = False,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    workers: int = 1,
    chunk_size: int = 64,
    checkpoint_batch_size: int = 256,
    recover_partial_tail: bool = False,
    timings: MCRunTimings | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    required_print_window: tuple[Decimal, ...] | None = None,
    worker_mode: MCWorkerMode = "process",
) -> MCRunSummary:
    """Route ordered effective events and synchronise compact checksum-chained batches.

    Workers share no writable file or random state. Each prepares invariant
    geometry once, consumes disjoint cohorts and returns scalar records. The
    parent preserves exact request order. Complete valid rows survive restart;
    an explicit recovery option permits discarding an unterminated final row.
    Use replay_mc_event for unchanged full ordinary batch output.
    An optional exact physical clock is checked at every successful producer in
    serial or parallel workers, before peak compaction. It does not change the
    ledger schema; a study must pin this guard and its invocation externally,
    including any authorised resume. Failed outcomes retain their original status.
    Spawn processes remain the default. Explicit compiled CMD may use thread
    workers with independent Decimal contexts and prepared caches. Worker mode
    is scheduling only, not a new numerical implementation or ledger identity.
    """
    validate_execution_options(
        workers, chunk_size, checkpoint_batch_size, worker_mode, cmd_implementation, reach_implementation
    )
    validate_required_print_window(required_print_window)
    if recover_partial_tail and not resume:
        message = "Partial-tail recovery requires resume"
        raise MCRunError(message)
    metrics = MCRunTimings() if timings is None else timings
    started = time.perf_counter()
    loaded = load_project(project_path)
    validate_project_subset(loaded)
    request_header, request_hash = validate_effective_request(
        request_path, validate_record=lambda record: validate_fixed_parameters(record, loaded)
    )
    selected = loaded.project.engine if selection is None else selection
    header = build_ledger_header(
        loaded,
        request_hash,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        request_header=request_header,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    if native_config is not None:
        validate_native_event_source(loaded, native_config)
    if ledger_path.is_symlink():
        message = "MC ledger symlinks are not accepted"
        raise MCRunError(message)
    if resume:
        completed, previous = existing_prefix(
            ledger_path, header, request_path, allow_partial_tail=recover_partial_tail
        )
        if recover_partial_tail:
            truncate_partial_tail(ledger_path)
    else:
        previous = new_ledger(ledger_path, header)
        completed = 0
    metrics.validation_seconds = time.perf_counter() - started
    started = time.perf_counter()
    consumed = hashlib.sha256()
    expected_ledger = hashlib.sha256(encode_jsonl_line(header))
    remaining = islice(
        iter_effective_events(request_path, update_digest=consumed.update, expected_header=request_header),
        completed,
        None,
    )
    with closing(
        route_mc_chunks(
            remaining,
            project_path,
            loaded,
            selected,
            wheel_artifact,
            header,
            cmd_implementation,
            workers,
            chunk_size,
            worker_mode,
            required_print_window,
            native_config,
            reach_implementation=reach_implementation,
        )
    ) as results:
        counts, zeros = _checkpoint_chunks(
            ledger_path,
            results,
            previous,
            checkpoint_batch_size,
            metrics,
            update_digest=expected_ledger.update,
        )
    metrics.execution_seconds = time.perf_counter() - started
    started = time.perf_counter()
    if consumed.hexdigest() != request_hash or sha256_file(request_path) != request_hash:
        message = "MC request changed during execution; checkpoint is not reusable"
        raise MCRunError(message)
    summary = (
        summarise_ledger(ledger_path, request_path, header)
        if resume
        else _summarise_fresh_ledger(
            ledger_path, request_header.event_count, counts, zeros, expected_ledger.hexdigest()
        )
    )
    if not resume and "model_warnings" in header:
        summary = replace(summary, model_warnings=tuple(cast("list[dict[str, object]]", header["model_warnings"])))
    metrics.aggregation_seconds = time.perf_counter() - started
    return summary


def iter_verified_mc_results(
    project_path: Path,
    request_path: Path,
    ledger_path: Path,
    *,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
    validate_record: Callable[[EffectiveMCEvent], None] | None = None,
) -> Iterator[dict[str, object]]:
    """Yield verified rows; exhaust before reporting, including optional effective-record checks."""
    request_header = read_header(request_path)
    request_sha = sha256_file(request_path)
    loaded = load_project(project_path)
    validate_project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    header = build_ledger_header(
        loaded,
        request_sha,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        request_header=request_header,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    before = sha256_file(ledger_path)
    request_digest = hashlib.sha256()
    ledger_digest = hashlib.sha256()
    with closing(
        iter_validated_effective_events(
            request_path,
            request_header,
            update_digest=request_digest.update,
            validate_record=validate_record,
        )
    ) as effective:
        for row, _, _ in checked_rows(
            ledger_path, header, request_path, effective_events=effective, update_digest=ledger_digest.update
        ):
            yield row
        # An interrupted ledger can be shorter than the plan. Validate the
        # entire remaining request, including its original stratum allocation.
        for _ in effective:
            pass
    if (
        request_digest.hexdigest() != request_sha
        or ledger_digest.hexdigest() != before
        or sha256_file(request_path) != request_sha
        or sha256_file(ledger_path) != before
    ):
        message = "MC request or ledger changed during verified frequency processing"
        raise MCRunError(message)


def replay_mc_event(
    project_path: Path,
    request_path: Path,
    ledger_path: Path,
    sample_id: str,
    output_prefix: Path | None,
    *,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
) -> ProjectBatchReport:
    """Replay an actual retained event; None returns the checked report without writing."""
    _, request_hash = validate_effective_request(request_path)
    loaded = load_project(project_path)
    validate_project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    expected = build_ledger_header(
        loaded,
        request_hash,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    existing_prefix(ledger_path, expected, request_path)
    match: EffectiveMCEvent | None = None
    for item in iter_effective_events(request_path):
        if item.sample_id == sample_id:
            match = item
            break
    if match is None:
        message = f"Sample {sample_id!r} absent from explicit request"
        raise MCRunError(message)
    rows = read_ledger(ledger_path)
    next(rows)
    recorded = next((row for row in rows if row["sample_id"] == sample_id), None)
    if recorded is None or recorded["status"] != STATUS_OK:
        message = "Representative-event replay requires a successfully checkpointed actual sample"
        raise MCRunError(message)
    validate_fixed_parameters(match, loaded)
    report = run_project_events(
        project_path,
        (match.project_event(),),
        selection=selected,
        wheel_artifact=wheel_artifact,
        _loaded_project=loaded,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        allow_generated_transfer_batch=selected.engine == "python",
        reach_implementation=reach_implementation,
    )
    outcome = report.outcomes[0]
    replayed = event_row(match, outcome)
    for key in ("effective_event_sha256", "effective_model_sha256", "status", "sites"):
        if replayed[key] != recorded[key]:
            message = f"MC representative replay diverged from checkpoint: {key}"
            raise MCRunError(message)
    if output_prefix is not None:
        write_batch_results(output_prefix, report)
    return report
