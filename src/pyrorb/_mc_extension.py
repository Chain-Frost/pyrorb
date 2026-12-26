"""Reuse verified event outcomes when extending a nested Monte Carlo sample plan."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import cast

from ._mc_ledger import (
    MCRunError,
    MCRunSummary,
    append_ledger,
    build_ledger_header,
    event_row,
    existing_prefix,
    new_ledger,
    read_ledger,
    summarise_ledger,
    validate_fixed_parameters,
    validate_project_subset,
)
from .cmd_engine import CmdImplementation
from .engine_types import EngineSelection
from .monte_carlo_effective import (
    EffectiveMCEvent,
    MCRequestHeader,
    iter_effective_events,
    sha256_file,
    validate_effective_request,
)
from .native_cmd import NativeConfiguration, validate_native_event_source
from .project_batch import (
    PreparedProjectEvent,
    ProjectEvent,
    iter_project_events,
)
from .project_json import load_project
from .reach_routing import ReachImplementation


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
    records = read_ledger(ledger)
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
    reach_implementation: ReachImplementation = "reference",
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
    validate_project_subset(loaded)
    selected = loaded.project.engine if selection is None else selection
    old_header = build_ledger_header(
        loaded,
        old_digest,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=old_request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    new_header = build_ledger_header(
        loaded,
        new_digest,
        selection=selected,
        wheel_artifact=wheel_artifact,
        request_path=new_request_path,
        native_config=native_config,
        cmd_implementation=cmd_implementation,
        reach_implementation=reach_implementation,
    )
    if native_config is not None:
        validate_native_event_source(loaded, native_config)
    existing_prefix(old_ledger_path, old_header, old_request_path)
    old_ledger_hash = sha256_file(old_ledger_path)
    with (
        tempfile.TemporaryDirectory(prefix="mc149-extend-") as folder,
        closing(sqlite3.connect(Path(folder) / "reused-results.sqlite3")) as db,
    ):
        _index_prior_results(db, old_request_path, old_ledger_path)
        _verify_reusable_samples(db, new_request_path)
        for event in iter_effective_events(new_request_path):
            validate_fixed_parameters(event, loaded)
        previous = new_ledger(new_ledger_path, new_header)
        outcomes = iter_project_events(
            project_path,
            _uncached_events(db, new_request_path),
            selection=selected,
            wheel_artifact=wheel_artifact,
            _loaded_project=loaded,
            _detailed_cmd_diagnostics=False,
            native_config=native_config,
            cmd_implementation=cmd_implementation,
            reach_implementation=reach_implementation,
        )
        for event in iter_effective_events(new_request_path):
            matched = db.execute("SELECT outcome_json FROM cached WHERE sample_id = ?", (event.sample_id,)).fetchone()
            if matched is None:
                routed = next(outcomes)
                if routed.event_id != event.event.event_id:
                    message = "New event runner output is not the selected effective sample"
                    raise MCRunError(message)
                row = event_row(event, routed)
            else:
                row = _reweight_cached_record(cast("str", matched[0]), event)
            previous = append_ledger(new_ledger_path, row, previous)
    if (
        sha256_file(old_ledger_path) != old_ledger_hash
        or sha256_file(old_request_path) != old_digest
        or sha256_file(new_request_path) != new_digest
    ):
        message = "Original/extended source or ledger changed during plan extension"
        raise MCRunError(message)
    return summarise_ledger(new_ledger_path, new_request_path, new_header)
