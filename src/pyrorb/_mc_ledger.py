"""Monte Carlo checkpoint identities, scalar records, integrity checks and recovery."""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO, cast

from ._engine_warnings import formula_transfer_warnings
from .cmd_engine import CmdImplementation, cmd_implementation_identity
from .engine_provenance import identify_implementation, verify_installed_wheel
from .engine_types import EngineOutcome, EngineSelection
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MAX_LINE_BYTES,
    EffectiveMCEvent,
    MCRequestHeader,
    encode_jsonl_line,
    iter_effective_events,
    parse_jsonl_line,
    preparation_model_sha256,
    read_header,
    sha256_file,
    summarise_preburst_clamp,
)
from .native_cmd import NativeConfiguration
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_json import LoadedProject
from .reach_routing import (
    ReachImplementation,
    ReachImplementationUnavailableError,
    reach_implementation_identity,
    validate_reach_implementation,
)

LEDGER_FORMAT = "python-runoff-routing-mc-event-ledger"
LEDGER_VERSION = 3
ENGINEERING_LEDGER_VERSION = 4
NATIVE_LEDGER_VERSION = 5
STATUS_OK = "computed_unvalidated"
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
    model_warnings: tuple[dict[str, object], ...] = ()

    @property
    def complete(self) -> bool:
        return self.recorded == self.expected and self.status_counts == {STATUS_OK: self.expected}

    def to_text(self) -> str:
        return (
            f"MC events: {self.recorded}/{self.expected} checkpointed\n"
            f"Statuses: {json.dumps(self.status_counts, sort_keys=True)}\n"
            f"All-site zero-peak successful events: {self.zero_peak_events}\n"
            f"Ledger SHA-256 (pin externally for authenticity): {self.ledger_sha256}\n"
            f"Software execution complete: {str(self.complete).lower()}\n"
            "Flood-frequency estimate: requires #147 full-plan adapter. Native/statistical parity: not assessed.\n"
            + (
                f"Formula-control model: {self.status_counts.get(STATUS_OK, 0)} completed events.\n"
                if self.model_warnings
                else ""
            )
            + "".join(
                f"Model-level warning [{item['code']}] ({item['engine']}/{item['numerical_profile']}, "
                f"controls {item['control_indices_one_based']}): {item['message']} {item['action']}\n"
                for item in self.model_warnings
            )
        )


def validate_project_subset(loaded: LoadedProject) -> None:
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


def validate_fixed_parameters(record: EffectiveMCEvent, loaded: LoadedProject) -> None:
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


def mc_reach_runtime_identity(implementation: ReachImplementation) -> dict[str, str]:
    """Bind opt-in engineering reach arithmetic, dependency versions and platform."""
    if implementation not in ("reference", "numba"):
        message = "Unknown engineering reach implementation"
        raise MCRunError(message)
    runtime = reach_implementation_identity(implementation)
    if runtime:
        if "unavailable" in runtime.values():
            message = "Compiled engineering MC requires installed numba, numpy and llvmlite"
            raise MCRunError(message)
        try:
            validate_reach_implementation(implementation)
        except ReachImplementationUnavailableError as exc:
            message = "Compiled engineering MC runtime is unavailable"
            raise MCRunError(message) from exc
        runtime.update(python=platform.python_version(), platform=sys.platform, machine=platform.machine())
    return runtime


def validate_mc_reach_selection(
    selection: EngineSelection, cmd_implementation: CmdImplementation, reach_implementation: ReachImplementation
) -> None:
    """Admit compiled ordinary engineering only; never substitute profiles or kernels."""
    if reach_implementation != "reference" and (
        selection.engine != "python"
        or selection.numerical_profile != "engineering-v1"
        or cmd_implementation != "reference"
    ):
        message = "Compiled engineering MC requires python/engineering-v1 and no compiled CMD selection"
        raise MCRunError(message)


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


def build_ledger_header(
    project: LoadedProject,
    input_sha256: str,
    *,
    selection: EngineSelection,
    wheel_artifact: Path | None,
    request_path: Path,
    request_header: MCRequestHeader | None = None,
    native_config: NativeConfiguration | None = None,
    cmd_implementation: CmdImplementation = "reference",
    reach_implementation: ReachImplementation = "reference",
) -> dict[str, object]:
    header = read_header(request_path) if request_header is None else request_header
    validate_mc_reach_selection(selection, cmd_implementation, reach_implementation)
    native_identity = _native_identity(selection, native_config, cmd_implementation)
    if header.production_engineering:
        if selection.engine != "python" or cmd_implementation != "reference":
            message = "Direct float64 MC requires python with an explicit engineering profile and no CMD implementation"
            raise MCRunError(message)
    elif selection.engine not in ("python-cmd", "rorb-cmd") or selection.numerical_profile != "cmd-6.44":
        message = "Current MC routing supports only CMD engines using cmd-6.44 for Decimal requests"
        raise MCRunError(message)
    runtime = mc_cmd_runtime_identity(cmd_implementation)
    reach_runtime = mc_reach_runtime_identity(reach_implementation)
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
    model_warnings = formula_transfer_warnings(project.run.catchment, selection.engine, selection.numerical_profile)
    return {
        **({"model_warnings": [item.to_dict() for item in model_warnings]} if model_warnings else {}),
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
        **({"reach_runtime": reach_runtime} if reach_runtime else {}),
    }


def event_row(event: EffectiveMCEvent, result: EngineOutcome) -> dict[str, object]:
    sites: list[dict[str, object]] = []
    status = result.status
    diagnostics = [{"code": item.code, "message": item.message} for item in result.diagnostics]
    if status == STATUS_OK:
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
        if status != STATUS_OK:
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


def read_ledger(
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


def checked_rows(
    path: Path,
    expected: dict[str, object],
    request_path: Path,
    *,
    allow_partial_tail: bool = False,
    effective_events: Iterator[EffectiveMCEvent] | None = None,
    update_digest: Callable[[bytes], None] | None = None,
) -> Iterator[tuple[dict[str, object], str, EffectiveMCEvent]]:
    """Only an unchanged complete-prefix checkpoint may be resumed.

    A new extended plan revision changes the request SHA and weights. It must
    use a new ledger and reaggregate under all of the new weights.
    """
    recorded = read_ledger(path, allow_partial_tail=allow_partial_tail, update_digest=update_digest)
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
        yield row, previous, candidate


def existing_prefix(
    path: Path, expected: dict[str, object], request_path: Path, *, allow_partial_tail: bool = False
) -> tuple[int, str]:
    count = 0
    previous = hashlib.sha256(encode_jsonl_line(expected)).hexdigest()
    for ordinal, (_, checksum, _) in enumerate(
        checked_rows(path, expected, request_path, allow_partial_tail=allow_partial_tail), start=1
    ):
        count = ordinal
        previous = checksum
    return count, previous


def truncate_partial_tail(path: Path) -> None:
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


def new_ledger(path: Path, header: dict[str, object]) -> str:
    if path.exists() or path.is_symlink():
        message = "MC ledger already exists; specify --resume for an unchanged plan"
        raise MCRunError(message)
    with path.open("xb") as stream:
        stream.write(encode_jsonl_line(header))
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(encode_jsonl_line(header)).hexdigest()


def append_ledger_batch(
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


def count_ledger_record(record: dict[str, object], counts: Counter[str]) -> int:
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
        status == STATUS_OK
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
    zeros = sum(count_ledger_record(record, counts) for record, _, _ in checked_rows(path, expected, request_path))
    if sha256_file(path) != ledger_digest:
        message = "MC ledger changed during verified summary"
        raise MCRunError(message)
    return MCRunSummary(
        int(cast("int", expected["expected_event_count"])),
        sum(counts.values()),
        dict(sorted(counts.items())),
        zeros,
        ledger_digest,
        tuple(cast("list[dict[str, object]]", expected.get("model_warnings", []))),
    )
