"""Bounded, ordered Monte Carlo routing over independent prepared worker snapshots."""

from __future__ import annotations

import multiprocessing
import sys
import time
from collections import deque
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import BrokenExecutor, Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Context, Decimal, getcontext, setcontext
from itertools import islice, pairwise
from pathlib import Path
from threading import local
from typing import Literal

from ._mc_ledger import (
    STATUS_OK,
    MCRunError,
    event_row,
    mc_cmd_runtime_identity,
    mc_reach_runtime_identity,
    validate_fixed_parameters,
)
from .cmd_engine import CmdImplementation
from .engine_types import EngineOutcome, EngineSelection
from .monte_carlo_effective import (
    EffectiveMCEvent,
)
from .native_cmd import NativeConfiguration
from .project_batch import (
    PreparedProjectEvents,
    RoutingTiming,
    prepare_project_events,
)
from .project_json import LoadedProject
from .reach_routing import ReachImplementation

MCWorkerMode = Literal["process", "thread"]


@dataclass(slots=True)
class ChunkResult:
    rows: list[dict[str, object]]
    preparation_seconds: float
    routing_seconds: float
    compaction_seconds: float


def _prepare_mc_worker(
    project_path: Path,
    loaded: LoadedProject,
    selected: EngineSelection,
    wheel_artifact: Path | None,
    header: dict[str, object],
    cmd_implementation: CmdImplementation,
    native_config: NativeConfiguration | None = None,
    reach_implementation: ReachImplementation = "reference",
) -> PreparedProjectEvents:
    prepared = prepare_project_events(
        project_path,
        selection=selected,
        wheel_artifact=wheel_artifact,
        _loaded_project=loaded,
        _detailed_cmd_diagnostics=False,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        allow_generated_transfer_batch=selected.engine == "python",
        reach_implementation=reach_implementation,
    )
    attributed = prepared.attributed
    if (
        attributed.diagnostics
        or attributed.implementation_revision != header["implementation_revision"]
        or attributed.package_version != header["package_version"]
        or attributed.verified_wheel_sha256 != header["wheel_sha256"]
        or mc_cmd_runtime_identity(cmd_implementation) != header.get("cmd_runtime", {})
        or mc_reach_runtime_identity(reach_implementation) != header.get("reach_runtime", {})
    ):
        message = "MC worker implementation/wheel identity differs from the ledger header"
        raise MCRunError(message)
    return prepared


# A spawned process owns exactly one independent prepared snapshot.
_worker_batch: PreparedProjectEvents | None = None


def _init_mc_worker(
    project_path: Path,
    loaded: LoadedProject,
    selected: EngineSelection,
    wheel_artifact: Path | None,
    header: dict[str, object],
    decimal_context: Context,
    cmd_implementation: CmdImplementation,
    native_config: NativeConfiguration | None = None,
    reach_implementation: ReachImplementation = "reference",
) -> None:
    global _worker_batch  # noqa: PLW0603 - process-local initializer, not shared state
    setcontext(decimal_context)
    _worker_batch = _prepare_mc_worker(
        project_path, loaded, selected, wheel_artifact, header, cmd_implementation, native_config, reach_implementation
    )


def _check_required_print_window(
    outcome: EngineOutcome, print_ids: tuple[str, ...], expected: tuple[Decimal, ...]
) -> None:
    """Check successful producer outputs before discarding their full ordinates and clock."""
    if outcome.status != STATUS_OK:
        return
    if (
        outcome.requested_print_ids != print_ids
        or tuple(graph.print_id for graph in outcome.hydrographs) != print_ids
        or tuple(Decimal(value) for value in outcome.physical_time_hours) != expected
        or any(len(graph.discharge_m3_s) != len(expected) for graph in outcome.hydrographs)
    ):
        message = f"MC producer print/window mismatch for event {outcome.event_id}"
        raise MCRunError(message)


def _route_chunk(
    prepared: PreparedProjectEvents,
    chunk: tuple[EffectiveMCEvent, ...],
    required_print_window: tuple[Decimal, ...] | None = None,
) -> ChunkResult:
    started = time.perf_counter()
    routing = RoutingTiming()
    compact = 0.0
    rows: list[dict[str, object]] = []
    for record in chunk:
        validate_fixed_parameters(record, prepared.loaded)
    outcomes = prepared.iter_events((record.project_event() for record in chunk), routing_timing=routing)
    print_ids = tuple(item.identifier for item in prepared.loaded.run.catchment.print_locations)
    for record, outcome in zip(chunk, outcomes, strict=True):
        if outcome.event_id != record.event.event_id:
            message = "Existing runner returned an outcome with a different event ID"
            raise MCRunError(message)
        before = time.perf_counter()
        if required_print_window is not None:
            _check_required_print_window(outcome, print_ids, required_print_window)
        rows.append(event_row(record, outcome))
        compact += time.perf_counter() - before
    preparation = max(0.0, time.perf_counter() - started - routing.seconds - compact)
    return ChunkResult(rows, preparation, routing.seconds, compact)


def _worker_chunk(
    chunk: tuple[EffectiveMCEvent, ...], required_print_window: tuple[Decimal, ...] | None = None
) -> ChunkResult:
    if _worker_batch is None:
        message = "MC worker was not initialized"
        raise MCRunError(message)
    return _route_chunk(_worker_batch, chunk, required_print_window)


def _event_chunks(
    events: Iterator[EffectiveMCEvent],
    size: int,
    retain_chunk: Callable[[tuple[EffectiveMCEvent, ...]], None] | None = None,
) -> Iterator[tuple[EffectiveMCEvent, ...]]:
    while chunk := tuple(islice(events, size)):
        if retain_chunk is not None:
            retain_chunk(chunk)
        yield chunk


def _ordered_chunks(
    pool: Executor,
    worker: Callable[[tuple[EffectiveMCEvent, ...], tuple[Decimal, ...] | None], ChunkResult],
    chunks: Iterator[tuple[EffectiveMCEvent, ...]],
    workers: int,
    required_print_window: tuple[Decimal, ...] | None,
) -> Generator[ChunkResult, None, None]:
    """Bound submission and ready results together; emit only the ordered prefix."""
    pending: deque[Future[ChunkResult]] = deque()
    try:
        for chunk in islice(chunks, 2 * workers):
            pending.append(pool.submit(worker, chunk, required_print_window))
        while pending:
            result = pending.popleft().result()
            if (chunk := next(chunks, None)) is not None:
                pending.append(pool.submit(worker, chunk, required_print_window))
            yield result
    except BrokenExecutor as exc:
        message = "MC worker terminated; resume the verified ledger prefix"
        raise MCRunError(message) from exc
    finally:
        for future in pending:
            future.cancel()


class _ThreadWorkerState(local):
    prepared: PreparedProjectEvents


def _parallel_chunks(
    chunks: Iterator[tuple[EffectiveMCEvent, ...]],
    *,
    workers: int,
    project_path: Path,
    loaded: LoadedProject,
    selected: EngineSelection,
    wheel_artifact: Path | None,
    header: dict[str, object],
    cmd_implementation: CmdImplementation,
    native_config: NativeConfiguration | None = None,
    required_print_window: tuple[Decimal, ...] | None,
    worker_mode: MCWorkerMode = "process",
    reach_implementation: ReachImplementation = "reference",
) -> Generator[ChunkResult, None, None]:
    """Use one worker pool and one ordered result consumer for either mode."""
    decimal_context = getcontext().copy()
    if worker_mode == "thread":
        state = _ThreadWorkerState()

        def init_thread() -> None:
            # Context and prepared caches are independent for each thread.
            # Only the already validated immutable project snapshot is shared.
            setcontext(decimal_context.copy())
            state.prepared = _prepare_mc_worker(
                project_path,
                loaded,
                selected,
                wheel_artifact,
                header,
                cmd_implementation,
                native_config,
                reach_implementation,
            )

        def route_thread(chunk: tuple[EffectiveMCEvent, ...], expected: tuple[Decimal, ...] | None) -> ChunkResult:
            return _route_chunk(state.prepared, chunk, expected)

        with ThreadPoolExecutor(max_workers=workers, initializer=init_thread) as pool:
            yield from _ordered_chunks(pool, route_thread, chunks, workers, required_print_window)
        return
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_init_mc_worker,
        initargs=(
            project_path,
            loaded,
            selected,
            wheel_artifact,
            header,
            decimal_context,
            cmd_implementation,
            native_config,
            reach_implementation,
        ),
    ) as pool:
        yield from _ordered_chunks(pool, _worker_chunk, chunks, workers, required_print_window)


def validate_execution_options(
    workers: int,
    chunk_size: int,
    checkpoint_batch_size: int,
    worker_mode: MCWorkerMode,
    cmd_implementation: CmdImplementation,
    reach_implementation: ReachImplementation = "reference",
) -> None:
    if any(type(value) is not int or value < 1 for value in (workers, chunk_size, checkpoint_batch_size)):
        message = "MC worker count, chunk size and checkpoint batch size must be positive integers"
        raise MCRunError(message)
    if worker_mode not in ("process", "thread"):
        message = "Unknown MC worker mode"
        raise MCRunError(message)
    if worker_mode == "thread" and reach_implementation != "reference":
        message = "Compiled engineering MC requires process workers; thread mode is not supported"
        raise MCRunError(message)
    if worker_mode == "thread" and cmd_implementation != "numba":
        message = "MC thread workers require explicit compiled CMD implementation (numba)"
        raise MCRunError(message)
    if worker_mode == "process" and sys.platform == "win32" and workers > 61:
        message = "Windows multiprocessing supports at most 61 MC workers"
        raise MCRunError(message)


def validate_required_print_window(expected: tuple[Decimal, ...] | None) -> None:
    if expected is None:
        return
    if (
        not expected
        or any(not value.is_finite() or value < 0 for value in expected)
        or any(left >= right for left, right in pairwise(expected))
    ):
        message = "MC required print window must contain finite nonnegative strictly increasing Decimal hours"
        raise MCRunError(message)


def route_mc_chunks(
    events: Iterator[EffectiveMCEvent],
    project_path: Path,
    loaded: LoadedProject,
    selected: EngineSelection,
    wheel_artifact: Path | None,
    header: dict[str, object],
    cmd_implementation: CmdImplementation,
    workers: int,
    chunk_size: int,
    worker_mode: MCWorkerMode,
    required_print_window: tuple[Decimal, ...] | None = None,
    native_config: NativeConfiguration | None = None,
    retain_chunk: Callable[[tuple[EffectiveMCEvent, ...]], None] | None = None,
    reach_implementation: ReachImplementation = "reference",
) -> Generator[ChunkResult, None, None]:
    chunks = _event_chunks(events, chunk_size, retain_chunk)
    if workers == 1:
        prepared = _prepare_mc_worker(
            project_path,
            loaded,
            selected,
            wheel_artifact,
            header,
            cmd_implementation,
            native_config,
            reach_implementation,
        )
        for chunk in chunks:
            yield _route_chunk(prepared, chunk, required_print_window)
    else:
        yield from _parallel_chunks(
            chunks,
            workers=workers,
            project_path=project_path,
            loaded=loaded,
            selected=selected,
            wheel_artifact=wheel_artifact,
            header=header,
            cmd_implementation=cmd_implementation,
            reach_implementation=reach_implementation,
            native_config=native_config,
            required_print_window=required_print_window,
            worker_mode=worker_mode,
        )
