"""Resumable Monte Carlo execution through the existing prepared #119 event iterator.

Sampling, probability-to-depth conversion and frequency interpolation are owned by
#146 and #147. This implementation stores no full batch of Q arrays in memory.
The JSONL execution request is an immutable boundary, not a second sample plan.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing
import os
import platform
import sqlite3
import sys
import tempfile
import time
from collections import Counter, deque
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import BrokenExecutor, Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict, dataclass
from decimal import Context, Decimal, getcontext, setcontext
from functools import partial
from itertools import islice, pairwise
from pathlib import Path
from queue import Full, Queue
from threading import local
from typing import TYPE_CHECKING, BinaryIO, Literal, TypeVar, cast

from .cmd_engine import CmdImplementation, cmd_implementation_identity
from .engine_provenance import identify_implementation, verify_installed_wheel
from .engine_types import EngineOutcome, EngineSelection
from .monte_carlo_bridge import create_saved_sample_plan, prepare_mc_stream, prepare_saved_sample_plan, read_plan_spec
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MAX_LINE_BYTES,
    EffectiveMCEvent,
    MCRequestHeader,
    encode_jsonl_line,
    iter_effective_events,
    iter_validated_effective_events,
    parse_jsonl_line,
    preparation_model_sha256,
    read_header,
    sha256_file,
    summarise_preburst_clamp,
    validate_effective_request,
    validate_mc_stream,
    write_effective_request,
)
from .monte_carlo_frequency_bridge import frequency_from_rows, native_frequency_source_binding, write_mc_frequency
from .monte_carlo_native_frequency import read_native_frequency_metadata
from .monte_carlo_plan import read_loss_cases, write_paired_loss_plans
from .native_cmd import NativeConfiguration, validate_native_event_source
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_batch import (
    PreparedProjectEvent,
    PreparedProjectEvents,
    ProjectBatchReport,
    ProjectEvent,
    RoutingTiming,
    iter_project_events,
    prepare_project_events,
    run_project_events,
    write_batch_results,
)
from .project_json import LoadedProject, load_project

if TYPE_CHECKING:
    from .monte_carlo_native_frequency import NativeFrequencyMetadata

LEDGER_FORMAT = "python-runoff-routing-mc-event-ledger"
LEDGER_VERSION = 3
ENGINEERING_LEDGER_VERSION = 4
NATIVE_LEDGER_VERSION = 5
MCWorkerMode = Literal["process", "thread"]
_STATUS_OK = "computed_unvalidated"
_LEDGER_ROW_KEYS = {
    "sample_id",
    "event_id",
    "original_tp_id",
    "original_tp_order",
    "tp_source_kind",
    "tp_aep_band",
    "tp_area_bin",
    "tp_region",
    "tp_bin_id",
    "loss_policy",
    "rainfall_aep_percent",
    "arf_factor",
    "previous_record_sha256",
    "record_sha256",
    "scenario_id",
    "duration_min",
    "stratum_id",
    "probability_weight",
    "effective_event_sha256",
    "effective_model_sha256",
    "status",
    "diagnostics",
    "requested_print_ids",
    "sites",
}


class MCRunError(ValueError):
    """A stale checkpoint, unsupported engine or invalid model/ledger."""


@dataclass(frozen=True, slots=True)
class MCRunSummary:
    expected: int
    recorded: int
    status_counts: dict[str, int]
    zero_peak_events: int
    ledger_sha256: str

    @property
    def complete(self) -> bool:
        return self.recorded == self.expected and self.status_counts == {_STATUS_OK: self.expected}

    def to_text(self) -> str:
        return (
            f"MC events: {self.recorded}/{self.expected} checkpointed\n"
            f"Statuses: {json.dumps(self.status_counts, sort_keys=True)}\n"
            f"All-site zero-peak successful events: {self.zero_peak_events}\n"
            f"Ledger SHA-256 (pin externally for authenticity): {self.ledger_sha256}\n"
            f"Software execution complete: {str(self.complete).lower()}\n"
            "Flood-frequency estimate: requires #147 full-plan adapter. Native/statistical parity: not assessed.\n"
        )


def _project_subset(loaded: LoadedProject) -> None:
    run = loaded.run
    if run.storm.observed_hydrograph is not None:
        message = "Code-7.1 observed DESIGN comparisons are not supported in Monte Carlo execution"
        raise MCRunError(message)
    if (
        run.parameters.num_isa != 1
        or run.parameters.loss_model != 1
        or len(run.parameters.losses) != 1
        or run.parameters.num_bursts != 1
        or run.storm.pattern_basis != "percent_of_depth"
        or run.storm.preburst_bins
        or any(subarea.impervious_fraction != 0 for subarea in run.catchment.subareas)
        or len(run.storm.subarea_ids) != len(run.catchment.subareas)
        or any(asset.role != "reference" for asset in loaded.project.assets)
        or loaded.project.rainfall_profile not in ("explicit", "legacy-rorb")
    ):
        message = "MC execution currently requires a fully pervious, single-ISA, IL/CL explicit-storm project"
        raise MCRunError(message)


def _fixed_parameters(record: EffectiveMCEvent, loaded: LoadedProject) -> None:
    losses = record.event.losses
    storm = record.event.storm
    if losses is None or storm is None:
        message = "Explicit storm and losses required"
        raise MCRunError(message)
    if Decimal(cast("str", losses["continuing"])) != loaded.run.parameters.losses[0].continuing or len(
        cast("list[object]", storm["depths_mm"])
    ) != len(loaded.run.storm.subarea_ids):
        message = "MC subset fixes continuing loss and pervious subarea source population"
        raise MCRunError(message)


def mc_cmd_runtime_identity(implementation: CmdImplementation) -> dict[str, str]:
    """Bind the opt-in implementation and its installed runtime."""
    if implementation not in ("reference", "numba"):
        message = "Unknown CMD implementation"
        raise MCRunError(message)
    runtime = cmd_implementation_identity(implementation)
    if "unavailable" in runtime.values():
        message = "Compiled CMD requires installed numba, numpy and llvmlite"
        raise MCRunError(message)
    if runtime:
        runtime.update(python=platform.python_version(), platform=sys.platform, machine=platform.machine())
    return runtime


def _native_identity(
    selection: EngineSelection, native_config: NativeConfiguration | None, cmd_implementation: CmdImplementation
) -> dict[str, object]:
    if selection.engine == "rorb-cmd":
        if native_config is None or cmd_implementation != "reference":
            message = "Native MC routing requires a native configuration and the native CMD implementation"
            raise MCRunError(message)
        return {
            "schema_version": NATIVE_LEDGER_VERSION,
            "native_runtime": {
                "executable_sha256": native_config.executable_sha256,
                "observed_banner": native_config.observed_banner,
                "observed_version": native_config.observed_version,
                "print_columns": dict(native_config.print_columns),
                "timeout_seconds": native_config.timeout_seconds,
            },
        }
    if native_config is not None:
        message = "Native configuration requires selection of rorb-cmd"
        raise MCRunError(message)
    return {}


def _header(
    project: LoadedProject,
    input_sha256: str,
    *,
    selection: EngineSelection,
    wheel_artifact: Path | None,
    request_path: Path,
    request_header: MCRequestHeader | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
) -> dict[str, object]:
    header = read_header(request_path) if request_header is None else request_header
    native_identity = _native_identity(selection, native_config, cmd_implementation)
    if header.production_engineering:
        if selection.engine != "python" or cmd_implementation != "reference":
            message = "Direct float64 MC requires python with an explicit engineering profile and no CMD implementation"
            raise MCRunError(message)
    elif selection.engine not in ("python-cmd", "rorb-cmd") or selection.numerical_profile != "cmd-6.44":
        message = "Current MC routing supports only CMD engines using cmd-6.44 for Decimal requests"
        raise MCRunError(message)
    runtime = mc_cmd_runtime_identity(cmd_implementation)
    identity = identify_implementation()
    wheel_sha256 = verify_installed_wheel(wheel_artifact) if wheel_artifact is not None else None
    if header.preparation_model_sha256 != preparation_model_sha256(project.run):
        message = "MC effective request was prepared for a different source model; reprepare before routing"
        raise MCRunError(message)
    if header.float64_context is not None:
        header.float64_context.validate_model(project.run)
    clamp_report = {}
    if not header.production_engineering and header.policy_id == CONDITIONAL_PREBURST_POLICY:
        with closing(iter_effective_events(request_path)) as events:
            if next(events).loss_policy == "subtract_clamp":
                clamp_report = summarise_preburst_clamp(request_path)
    return {
        **({"clamp_summary": clamp_report} if clamp_report else {}),
        "format": LEDGER_FORMAT,
        "schema_version": ENGINEERING_LEDGER_VERSION if header.production_engineering else LEDGER_VERSION,
        **(
            {"preparation_profile": FLOAT64_PREPARATION, "representation_policy": DIRECT_RAINFALL_REPRESENTATION}
            if header.production_engineering
            else {}
        ),
        **native_identity,
        "request_sha256": input_sha256,
        "plan_sha256": header.plan_sha256,
        "preparation_model_sha256": header.preparation_model_sha256,
        "sample_population_id": header.sample_population_id,
        "parent_plan_sha256": header.parent_plan_sha256,
        "policy_id": header.policy_id,
        "source_files": [{"path": f.path, "sha256": f.sha256} for f in header.source_files],
        "populations": [p.to_dict() for p in header.populations],
        "expected_event_count": header.event_count,
        "project_sha256": hashlib.sha256(project.original_json_bytes).hexdigest(),
        "project_file_hashes": [list(pair) for pair in project.file_hashes],
        "engine": selection.engine,
        "numerical_profile": selection.numerical_profile,
        "implementation_revision": identity.revision,
        "package_version": identity.package_version,
        "wheel_sha256": wheel_sha256,
        **({"cmd_runtime": runtime} if runtime else {}),
    }


def _event_row(event: EffectiveMCEvent, result: EngineOutcome) -> dict[str, object]:
    sites: list[dict[str, object]] = []
    status = result.status
    diagnostics = [{"code": item.code, "message": item.message} for item in result.diagnostics]
    if status == _STATUS_OK:
        if (
            not result.requested_print_ids
            or len(result.hydrographs) != len(result.requested_print_ids)
            or {item.print_id for item in result.hydrographs} != set(result.requested_print_ids)
        ):
            status = "incomplete_output"
            diagnostics.append({"code": "mc_missing_site", "message": "Missing or duplicate requested output site"})
        for graph in result.hydrographs:
            ordinates = graph.discharge_m3_s
            if (
                not ordinates
                or len(ordinates) != len(result.physical_time_hours)
                or not all(math.isfinite(value) and value >= 0 for value in ordinates)
            ):
                status = "incomplete_output"
                diagnostics.append({"code": "mc_nonfinite_peak", "message": "Unusable discharge series"})
                break
            peak = max(ordinates)
            index = ordinates.index(peak)
            sites.append(
                {
                    "print_id": graph.print_id,
                    "label": graph.label,
                    "peak_m3_s": peak,
                    "peak_index": index,
                    "peak_time_hours": (
                        result.physical_time_hours[index] if index < len(result.physical_time_hours) else None
                    ),
                }
            )
        if status != _STATUS_OK:
            sites = []
    return {
        **(
            {
                "native_evidence": {
                    "capture_manifest": result.capture_manifest_path,
                    "output_sha256": result.native_output_sha256,
                    "package_manifest": result.effective_inputs.get("native_prepared_package_manifest"),
                    "package_sha256": result.effective_inputs.get("native_prepared_package_sha256"),
                }
            }
            if result.effective_selection.engine == "rorb-cmd"
            else {}
        ),
        "sample_id": event.sample_id,
        "event_id": event.event.event_id,
        "original_tp_id": event.original_tp_id,
        "original_tp_order": event.original_tp_order,
        "tp_source_kind": event.tp_source_kind,
        "tp_aep_band": event.tp_aep_band,
        "tp_area_bin": event.tp_area_bin,
        "tp_region": event.tp_region,
        "tp_bin_id": event.tp_bin_id,
        "loss_policy": event.loss_policy,
        "rainfall_aep_percent": str(event.rainfall_aep_percent),
        "arf_factor": str(event.arf_factor),
        "scenario_id": event.scenario_id,
        "duration_min": event.duration_min,
        "stratum_id": event.stratum_id,
        "probability_weight": str(event.probability_weight),
        "effective_event_sha256": event.digest(),
        "effective_model_sha256": result.model_sha256,
        "status": status,
        "diagnostics": diagnostics,
        "requested_print_ids": list(result.requested_print_ids),
        "sites": sites,
    }


def _seal_record(record: dict[str, object], previous: str) -> dict[str, object]:
    """Hash all result fields and the previous row; not a digital signature."""
    payload = {**record, "previous_record_sha256": previous}
    checksum = hashlib.sha256(encode_jsonl_line(payload)).hexdigest()
    return {**payload, "record_sha256": checksum}


def _verify_record_checksum(record: dict[str, object], previous: str, ordinal: int) -> str:
    claimed = record.get("record_sha256")
    payload = {key: value for key, value in record.items() if key != "record_sha256"}
    calculated = hashlib.sha256(encode_jsonl_line(payload)).hexdigest()
    if record.get("previous_record_sha256") != previous or claimed != calculated:
        message = f"MC ledger checksum/chain mismatch at record {ordinal}"
        raise MCRunError(message)
    return calculated


def _read_ledger(
    path: Path, *, allow_partial_tail: bool = False, update_digest: Callable[[bytes], None] | None = None
) -> Iterator[dict[str, object]]:
    with path.open("rb") as stream:
        first = stream.readline(MAX_LINE_BYTES + 1)
        if not first:
            message = "Empty MC ledger"
            raise MCRunError(message)
        if update_digest is not None:
            update_digest(first)
        raw_header = parse_jsonl_line(first)
        if not isinstance(raw_header, dict):
            message = "Invalid MC ledger header"
            raise MCRunError(message)
        header = cast("dict[str, object]", raw_header)
        expected_keys = (
            _LEDGER_ROW_KEYS | {"native_evidence"} if header.get("engine") == "rorb-cmd" else _LEDGER_ROW_KEYS
        )
        yield header
        for ordinal, raw in enumerate(iter(lambda: stream.readline(MAX_LINE_BYTES + 1), b""), start=1):
            if allow_partial_tail and len(raw) <= MAX_LINE_BYTES and not raw.endswith(b"\n"):
                return
            if update_digest is not None:
                update_digest(raw)
            parsed = parse_jsonl_line(raw)
            if not isinstance(parsed, dict):
                message = f"Invalid ledger event record at row {ordinal}"
                raise MCRunError(message)
            row = cast("dict[str, object]", parsed)
            if set(row) != expected_keys:
                message = f"Invalid ledger event record at row {ordinal}"
                raise MCRunError(message)
            yield row


def _checked_rows(
    path: Path,
    expected: dict[str, object],
    request_path: Path,
    *,
    allow_partial_tail: bool = False,
    effective_events: Iterator[EffectiveMCEvent] | None = None,
    update_digest: Callable[[bytes], None] | None = None,
) -> Iterator[tuple[dict[str, object], str]]:
    """Only an unchanged complete-prefix checkpoint may be resumed.

    A new extended plan revision changes the request SHA and weights. It must
    use a new ledger and reaggregate under all of the new weights.
    """
    recorded = _read_ledger(path, allow_partial_tail=allow_partial_tail, update_digest=update_digest)
    actual_header = next(recorded)
    if actual_header != expected:
        message = "MC checkpoint belongs to a different plan/policy/source/engine/code revision"
        raise MCRunError(message)
    previous = hashlib.sha256(encode_jsonl_line(expected)).hexdigest()
    effective = iter_effective_events(request_path) if effective_events is None else effective_events
    for count, row in enumerate(recorded, start=1):
        previous = _verify_record_checksum(row, previous, count)
        candidate = next(effective, None)
        if candidate is None:
            message = "Ledger contains more events than the request"
            raise MCRunError(message)
        if (
            row["sample_id"] != candidate.sample_id
            or row["event_id"] != candidate.event.event_id
            or row["original_tp_id"] != candidate.original_tp_id
            or row["original_tp_order"] != candidate.original_tp_order
            or row["tp_source_kind"] != candidate.tp_source_kind
            or row["tp_aep_band"] != candidate.tp_aep_band
            or row["tp_area_bin"] != candidate.tp_area_bin
            or row["tp_region"] != candidate.tp_region
            or row["tp_bin_id"] != candidate.tp_bin_id
            or row["loss_policy"] != candidate.loss_policy
            or row["rainfall_aep_percent"] != str(candidate.rainfall_aep_percent)
            or row["arf_factor"] != str(candidate.arf_factor)
            or row["scenario_id"] != candidate.scenario_id
            or row["duration_min"] != candidate.duration_min
            or row["stratum_id"] != candidate.stratum_id
            or row["probability_weight"] != str(candidate.probability_weight)
            or row["effective_event_sha256"] != candidate.digest()
        ):
            message = f"Mixed or reordered checkpoint at event {count}"
            raise MCRunError(message)
        yield row, previous


def _existing_prefix(
    path: Path, expected: dict[str, object], request_path: Path, *, allow_partial_tail: bool = False
) -> tuple[int, str]:
    count = 0
    previous = hashlib.sha256(encode_jsonl_line(expected)).hexdigest()
    for ordinal, (_, checksum) in enumerate(
        _checked_rows(path, expected, request_path, allow_partial_tail=allow_partial_tail), start=1
    ):
        count = ordinal
        previous = checksum
    return count, previous


def _recover_partial_tail(path: Path) -> None:
    """Discard only an unterminated final row, after validating every complete row."""
    with path.open("r+b") as stream:
        size = stream.seek(0, os.SEEK_END)
        start = max(0, size - MAX_LINE_BYTES - 1)
        stream.seek(start)
        tail = stream.read()
        last = tail.rfind(b"\n")
        if last < 0:
            message = "MC ledger has no complete final record within the bounded tail"
            raise MCRunError(message)
        if last != len(tail) - 1:
            stream.truncate(start + last + 1)
            stream.flush()
            os.fsync(stream.fileno())


def _new_ledger(path: Path, header: dict[str, object]) -> str:
    if path.exists() or path.is_symlink():
        message = "MC ledger already exists; specify --resume for an unchanged plan"
        raise MCRunError(message)
    with path.open("xb") as stream:
        stream.write(encode_jsonl_line(header))
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(encode_jsonl_line(header)).hexdigest()


def _append_ledger_batch(
    stream: BinaryIO,
    records: list[dict[str, object]],
    previous: str,
    *,
    update_digest: Callable[[bytearray], None] | None = None,
) -> str:
    """Seal, write and synchronise the ordered bytes; hash only successfully written batches."""
    payload = bytearray()
    for record in records:
        sealed = _seal_record(record, previous)
        encoded = encode_jsonl_line(sealed)
        if len(encoded) > MAX_LINE_BYTES:
            message = "Compact MC ledger record exceeds bounded line length"
            raise MCRunError(message)
        payload.extend(encoded)
        previous = cast("str", sealed["record_sha256"])
    if stream.write(payload) != len(payload):
        message = "Incomplete MC checkpoint batch write"
        raise MCRunError(message)
    stream.flush()
    os.fsync(stream.fileno())
    if update_digest is not None:
        update_digest(payload)
    return previous


def _append_ledger(path: Path, record: dict[str, object], previous: str) -> str:
    with path.open("ab") as stream:
        return _append_ledger_batch(stream, [record], previous)


def _count_ledger_record(record: dict[str, object], counts: Counter[str]) -> int:
    """Account for one complete row, preserving zero and failure distinctions."""
    status = record["status"]
    if not isinstance(status, str):
        message = "Invalid MC ledger status"
        raise MCRunError(message)
    counts[status] += 1
    sites = record["sites"]
    if not isinstance(sites, list):
        message = "Invalid MC ledger site collection"
        raise MCRunError(message)
    sites_list = cast("list[object]", sites)
    if (
        status == _STATUS_OK
        and sites_list
        and all(isinstance(site, dict) and cast("dict[str, object]", site).get("peak_m3_s") == 0 for site in sites_list)
    ):
        return 1
    return 0


def summarise_ledger(
    path: Path,
    request_path: Path,
    expected: dict[str, object],
    *,
    expected_ledger_sha256: str | None = None,
) -> MCRunSummary:
    """Count all planned success/zero/failure states; never call partial a curve."""
    ledger_digest = sha256_file(path)
    if expected_ledger_sha256 is not None and ledger_digest != expected_ledger_sha256:
        message = "MC ledger differs from the independently pinned original SHA-256"
        raise MCRunError(message)
    counts: Counter[str] = Counter()
    zeros = sum(_count_ledger_record(record, counts) for record, _ in _checked_rows(path, expected, request_path))
    if sha256_file(path) != ledger_digest:
        message = "MC ledger changed during verified summary"
        raise MCRunError(message)
    return MCRunSummary(
        int(cast("int", expected["expected_event_count"])),
        sum(counts.values()),
        dict(sorted(counts.items())),
        zeros,
        ledger_digest,
    )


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


@dataclass(slots=True)
class _ChunkResult:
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
) -> PreparedProjectEvents:
    prepared = prepare_project_events(
        project_path,
        selection=selected,
        wheel_artifact=wheel_artifact,
        _loaded_project=loaded,
        _detailed_cmd_diagnostics=False,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    attributed = prepared.attributed
    if (
        attributed.diagnostics
        or attributed.implementation_revision != header["implementation_revision"]
        or attributed.package_version != header["package_version"]
        or attributed.verified_wheel_sha256 != header["wheel_sha256"]
        or mc_cmd_runtime_identity(cmd_implementation) != header.get("cmd_runtime", {})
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
) -> None:
    global _worker_batch  # noqa: PLW0603 - process-local initializer, not shared state
    setcontext(decimal_context)
    _worker_batch = _prepare_mc_worker(
        project_path, loaded, selected, wheel_artifact, header, cmd_implementation, native_config
    )


def _check_required_print_window(
    outcome: EngineOutcome, print_ids: tuple[str, ...], expected: tuple[Decimal, ...]
) -> None:
    """Check successful producer outputs before discarding their full ordinates and clock."""
    if outcome.status != _STATUS_OK:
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
) -> _ChunkResult:
    started = time.perf_counter()
    routing = RoutingTiming()
    compact = 0.0
    rows: list[dict[str, object]] = []
    for record in chunk:
        _fixed_parameters(record, prepared.loaded)
    outcomes = prepared.iter_events((record.project_event() for record in chunk), routing_timing=routing)
    print_ids = tuple(item.identifier for item in prepared.loaded.run.catchment.print_locations)
    for record, outcome in zip(chunk, outcomes, strict=True):
        if outcome.event_id != record.event.event_id:
            message = "Existing runner returned an outcome with a different event ID"
            raise MCRunError(message)
        before = time.perf_counter()
        if required_print_window is not None:
            _check_required_print_window(outcome, print_ids, required_print_window)
        rows.append(_event_row(record, outcome))
        compact += time.perf_counter() - before
    preparation = max(0.0, time.perf_counter() - started - routing.seconds - compact)
    return _ChunkResult(rows, preparation, routing.seconds, compact)


def _worker_chunk(
    chunk: tuple[EffectiveMCEvent, ...], required_print_window: tuple[Decimal, ...] | None = None
) -> _ChunkResult:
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
    worker: Callable[[tuple[EffectiveMCEvent, ...], tuple[Decimal, ...] | None], _ChunkResult],
    chunks: Iterator[tuple[EffectiveMCEvent, ...]],
    workers: int,
    required_print_window: tuple[Decimal, ...] | None,
) -> Generator[_ChunkResult, None, None]:
    """Bound submission and ready results together; emit only the ordered prefix."""
    pending: deque[Future[_ChunkResult]] = deque()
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
) -> Generator[_ChunkResult, None, None]:
    """Use one worker pool and one ordered result consumer for either mode."""
    decimal_context = getcontext().copy()
    if worker_mode == "thread":
        state = _ThreadWorkerState()

        def init_thread() -> None:
            # Context and prepared caches are independent for each thread.
            # Only the already validated immutable project snapshot is shared.
            setcontext(decimal_context.copy())
            state.prepared = _prepare_mc_worker(
                project_path, loaded, selected, wheel_artifact, header, cmd_implementation, native_config
            )

        def route_thread(chunk: tuple[EffectiveMCEvent, ...], expected: tuple[Decimal, ...] | None) -> _ChunkResult:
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
        ),
    ) as pool:
        yield from _ordered_chunks(pool, _worker_chunk, chunks, workers, required_print_window)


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
    chunks: Iterator[_ChunkResult],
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
    chunks: Iterator[_ChunkResult],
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
                zeros += _count_ledger_record(row, counts)
                buffered.append(row)
                if len(buffered) == batch_size:
                    started = time.perf_counter()
                    previous = _append_ledger_batch(stream, buffered, previous, update_digest=update_digest)
                    timings.checkpoint_seconds += time.perf_counter() - started
                    buffered.clear()
        if buffered:
            started = time.perf_counter()
            _append_ledger_batch(stream, buffered, previous, update_digest=update_digest)
            timings.checkpoint_seconds += time.perf_counter() - started
    return counts, zeros


def _validate_execution_options(
    workers: int,
    chunk_size: int,
    checkpoint_batch_size: int,
    worker_mode: MCWorkerMode,
    cmd_implementation: CmdImplementation,
) -> None:
    if any(type(value) is not int or value < 1 for value in (workers, chunk_size, checkpoint_batch_size)):
        message = "MC worker count, chunk size and checkpoint batch size must be positive integers"
        raise MCRunError(message)
    if worker_mode not in ("process", "thread"):
        message = "Unknown MC worker mode"
        raise MCRunError(message)
    if worker_mode == "thread" and cmd_implementation != "numba":
        message = "MC thread workers require explicit compiled CMD implementation (numba)"
        raise MCRunError(message)
    if worker_mode == "process" and sys.platform == "win32" and workers > 61:
        message = "Windows multiprocessing supports at most 61 MC workers"
        raise MCRunError(message)


def _summarise_fresh_ledger(
    path: Path, expected: int, counts: Counter[str], zeros: int, expected_digest: str
) -> MCRunSummary:
    """Verify the persisted bytes against the writer's digest, without decoding them again."""
    digest = sha256_file(path)
    if digest != expected_digest or sum(counts.values()) != expected:
        message = "MC persisted ledger differs from the complete ordered checkpoint writes"
        raise MCRunError(message)
    return MCRunSummary(expected, expected, dict(sorted(counts.items())), zeros, digest)


def _validate_required_print_window(expected: tuple[Decimal, ...] | None) -> None:
    if expected is None:
        return
    if (
        not expected
        or any(not value.is_finite() or value < 0 for value in expected)
        or any(left >= right for left, right in pairwise(expected))
    ):
        message = "MC required print window must contain finite nonnegative strictly increasing Decimal hours"
        raise MCRunError(message)


def _route_mc_chunks(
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
) -> Generator[_ChunkResult, None, None]:
    chunks = _event_chunks(events, chunk_size, retain_chunk)
    if workers == 1:
        prepared = _prepare_mc_worker(
            project_path, loaded, selected, wheel_artifact, header, cmd_implementation, native_config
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
            native_config=native_config,
            required_print_window=required_print_window,
            worker_mode=worker_mode,
        )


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
    worker_mode: MCWorkerMode = "process",
    retain_request: Path | None = None,
) -> dict[str, object]:
    """Generate, route and aggregate a plan without intermediate files. Optionally retain the storms."""
    loaded = load_project(project_path)
    _project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    if selected.engine == "rorb-cmd" or (selected.engine == "python" and cmd_implementation != "reference"):
        message = "In-memory simulation requires a compatible Python engine and implementation"
        raise MCRunError(message)
    _validate_execution_options(workers, chunk_size, 1, worker_mode, cmd_implementation)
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
                    _route_mc_chunks(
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
    _validate_execution_options(workers, chunk_size, checkpoint_batch_size, worker_mode, cmd_implementation)
    _validate_required_print_window(required_print_window)
    if recover_partial_tail and not resume:
        message = "Partial-tail recovery requires resume"
        raise MCRunError(message)
    metrics = MCRunTimings() if timings is None else timings
    started = time.perf_counter()
    loaded = load_project(project_path)
    _project_subset(loaded)
    request_header, request_hash = validate_effective_request(
        request_path, validate_record=lambda record: _fixed_parameters(record, loaded)
    )
    selected = loaded.project.engine if selection is None else selection
    header = _header(
        loaded,
        request_hash,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        request_header=request_header,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    if native_config is not None:
        validate_native_event_source(loaded, native_config)
    if ledger_path.is_symlink():
        message = "MC ledger symlinks are not accepted"
        raise MCRunError(message)
    if resume:
        completed, previous = _existing_prefix(
            ledger_path, header, request_path, allow_partial_tail=recover_partial_tail
        )
        if recover_partial_tail:
            _recover_partial_tail(ledger_path)
    else:
        previous = _new_ledger(ledger_path, header)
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
        _route_mc_chunks(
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
    validate_record: Callable[[EffectiveMCEvent], None] | None = None,
) -> Iterator[dict[str, object]]:
    """Yield verified rows; exhaust before reporting, including optional effective-record checks."""
    request_header = read_header(request_path)
    request_sha = sha256_file(request_path)
    loaded = load_project(project_path)
    _project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    header = _header(
        loaded,
        request_sha,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        request_header=request_header,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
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
        for row, _ in _checked_rows(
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
) -> ProjectBatchReport:
    """Replay an actual retained event; None returns the checked report without writing."""
    _, request_hash = validate_effective_request(request_path)
    loaded = load_project(project_path)
    _project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    expected = _header(
        loaded,
        request_hash,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    _existing_prefix(ledger_path, expected, request_path)
    match: EffectiveMCEvent | None = None
    for item in iter_effective_events(request_path):
        if item.sample_id == sample_id:
            match = item
            break
    if match is None:
        message = f"Sample {sample_id!r} absent from explicit request"
        raise MCRunError(message)
    rows = _read_ledger(ledger_path)
    next(rows)
    recorded = next((row for row in rows if row["sample_id"] == sample_id), None)
    if recorded is None or recorded["status"] != _STATUS_OK:
        message = "Representative-event replay requires a successfully checkpointed actual sample"
        raise MCRunError(message)
    _fixed_parameters(match, loaded)
    report = run_project_events(
        project_path,
        (match.project_event(),),
        selection=selected,
        wheel_artifact=wheel_artifact,
        _loaded_project=loaded,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    outcome = report.outcomes[0]
    replayed = _event_row(match, outcome)
    for key in ("effective_event_sha256", "effective_model_sha256", "status", "sites"):
        if replayed[key] != recorded[key]:
            message = f"MC representative replay diverged from checkpoint: {key}"
            raise MCRunError(message)
    if output_prefix is not None:
        write_batch_results(output_prefix, report)
    return report


def _check_extended_plan(old: MCRequestHeader, new: MCRequestHeader) -> None:
    """Only an explicitly linked immutable B extension can reuse old computations."""
    if (
        old.sample_population_id is None
        or old.sample_population_id != new.sample_population_id
        or new.parent_plan_sha256 != old.plan_sha256
        or old.plan_sha256 == new.plan_sha256
        or old.policy_id != new.policy_id
        or old.preparation_profile != new.preparation_profile
        or old.float64_context != new.float64_context
        or old.preparation_model_sha256 != new.preparation_model_sha256
        or old.source_files != new.source_files
        or old.populations != new.populations
        or not old.strata
        or not new.strata
    ):
        message = "Plan extension requires an identical source/policy/population and explicit parent revision"
        raise MCRunError(message)
    prior = {(s.scenario_id, s.duration_min, s.stratum_id): s for s in old.strata}
    current = {(s.scenario_id, s.duration_min, s.stratum_id): s for s in new.strata}
    if prior.keys() != current.keys():
        message = "Extended plan changed its original rainfall strata"
        raise MCRunError(message)
    if any(
        current[key].probability_mass != row.probability_mass or current[key].planned_samples < row.planned_samples
        for key, row in prior.items()
    ) or not any(current[key].planned_samples > row.planned_samples for key, row in prior.items()):
        message = "Plan extension must increase allocations while preserving each stratum probability mass"
        raise MCRunError(message)


def _index_prior_results(db: sqlite3.Connection, request: Path, ledger: Path) -> None:
    """Index only small scalar records on temporary disk, not in-process hydrographs."""
    db.execute(
        "CREATE TABLE cached (sample_id TEXT PRIMARY KEY, input_id TEXT NOT NULL,"
        " outcome_json TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0)"
    )
    samples = iter_effective_events(request)
    records = _read_ledger(ledger)
    next(records)
    for result in records:
        sample = next(samples, None)
        if sample is None or result["sample_id"] != sample.sample_id:
            message = "Prior result/sample identity changed after validating the original ledger"
            raise MCRunError(message)
        db.execute(
            "INSERT INTO cached (sample_id, input_id, outcome_json) VALUES (?, ?, ?)",
            (
                sample.sample_id,
                sample.computation_digest(),
                json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False),
            ),
        )
    db.commit()


def _verify_reusable_samples(db: sqlite3.Connection, request: Path) -> None:
    """Reject any changed earlier effective rainfall, loss, TP or source inputs."""
    for sample in iter_effective_events(request):
        old = db.execute("SELECT input_id FROM cached WHERE sample_id = ?", (sample.sample_id,)).fetchone()
        if old is None:
            continue
        if old[0] != sample.computation_digest():
            message = "Previously computed sample differs in the extended plan's effective inputs"
            raise MCRunError(message)
        db.execute("UPDATE cached SET seen = 1 WHERE sample_id = ?", (sample.sample_id,))
    result = db.execute("SELECT COUNT(*) FROM cached WHERE seen = 0").fetchone()
    if result is None or result[0] != 0:
        message = "New plan omits a previously computed logical sample"
        raise MCRunError(message)


def _uncached_events(db: sqlite3.Connection, request: Path) -> Iterator[ProjectEvent | PreparedProjectEvent]:
    for sample in iter_effective_events(request):
        if db.execute("SELECT 1 FROM cached WHERE sample_id = ?", (sample.sample_id,)).fetchone() is None:
            yield sample.project_event()


def _reweight_cached_record(raw_json: str, new: EffectiveMCEvent) -> dict[str, object]:
    """Carry identical computations forward but discard all prior-plan weight and checksum fields."""
    parsed: object = json.loads(raw_json)
    if not isinstance(parsed, dict):
        message = "Stored prior scalar record is not a JSON object"
        raise MCRunError(message)
    result = cast("dict[str, object]", parsed)
    result.pop("previous_record_sha256", None)
    result.pop("record_sha256", None)
    result["probability_weight"] = str(new.probability_weight)
    result["effective_event_sha256"] = new.digest()
    return result


def extend_mc_execution(
    project_path: Path,
    old_request_path: Path,
    old_ledger_path: Path,
    new_request_path: Path,
    new_ledger_path: Path,
    *,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
) -> MCRunSummary:
    """Reuse an exact unchanged B sample under an explicit extended plan revision.

    Prior scalar peaks are disk-indexed; all event weights are recalculated
    under the new allocation. Never modify or reinterpret the old ledger.
    """
    old_plan, old_digest = validate_effective_request(old_request_path)
    new_plan, new_digest = validate_effective_request(new_request_path)
    _check_extended_plan(old_plan, new_plan)
    if new_ledger_path.exists() or new_ledger_path.is_symlink():
        message = "The extended checkpoint destination already exists"
        raise MCRunError(message)
    loaded = load_project(project_path)
    _project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    old_header = _header(
        loaded,
        old_digest,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=old_request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    new_header = _header(
        loaded,
        new_digest,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=new_request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
    )
    if native_config is not None:
        validate_native_event_source(loaded, native_config)
    _existing_prefix(old_ledger_path, old_header, old_request_path)
    old_ledger_hash = sha256_file(old_ledger_path)
    with (
        tempfile.TemporaryDirectory(prefix="mc149-extend-") as folder,
        closing(sqlite3.connect(Path(folder) / "reused-results.sqlite3")) as db,
    ):
        _index_prior_results(db, old_request_path, old_ledger_path)
        _verify_reusable_samples(db, new_request_path)
        for event in iter_effective_events(new_request_path):
            _fixed_parameters(event, loaded)
        previous = _new_ledger(new_ledger_path, new_header)
        outcomes = iter_project_events(
            project_path,
            _uncached_events(db, new_request_path),
            selection=selected,
            wheel_artifact=wheel_artifact,
            _loaded_project=loaded,
            _detailed_cmd_diagnostics=False,
            native_config=native_config,
            cmd_implementation=cmd_implementation,
        )
        for event in iter_effective_events(new_request_path):
            matched = db.execute("SELECT outcome_json FROM cached WHERE sample_id = ?", (event.sample_id,)).fetchone()
            if matched is None:
                routed = next(outcomes)
                if routed.event_id != event.event.event_id:
                    message = "New event runner output is not the selected effective sample"
                    raise MCRunError(message)
                row = _event_row(event, routed)
            else:
                row = _reweight_cached_record(cast("str", matched[0]), event)
            previous = _append_ledger(new_ledger_path, row, previous)
    if (
        sha256_file(old_ledger_path) != old_ledger_hash
        or sha256_file(old_request_path) != old_digest
        or sha256_file(new_request_path) != new_digest
    ):
        message = "Original/extended source or ledger changed during plan extension"
        raise MCRunError(message)
    return summarise_ledger(new_ledger_path, new_request_path, new_header)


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
            selection=selected,
            wheel_artifact=options.wheel_artifact,
            native_config=options.native_config,
            cmd_implementation=options.cmd_implementation,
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
            )
            print(report.to_text(), end="")
            return 0 if report.succeeded else 2
        _, digest = validate_effective_request(args.request)
        loaded = load_project(args.project)
        _project_subset(loaded)
        selected = loaded.project.engine if selected is None else selected
        expected = _header(
            loaded,
            digest,
            selection=selected,
            wheel_artifact=args.wheel_artifact,
            request_path=args.request,
            native_config=args.native_config,
            cmd_implementation=args.cmd_implementation,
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
