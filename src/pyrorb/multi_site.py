"""Evaluate explicit fixed-loss DESIGN trials once per event across physical prints."""

import hashlib
import json
import math
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from pathlib import Path

from ._engine_warnings import formula_transfer_warnings
from .calibration import MAX_TRIALS, Objective, Scores, Target, Trial, score
from .engine_types import EngineOutcome, EngineSelection, EngineWarning
from .multi_event import forcing_identity, normalise_weights, storm_identity
from .project_batch import ProjectEvent, prepare_project_events
from .project_json import Project, save_project_as
from .rorb_model import LossValue, RoutingValue, RunModel, edit_run_model, to_json


@dataclass(frozen=True, slots=True)
class IsaTrial:
    """Bind a parameter group to one existing one-based routing and loss row."""

    isa: int
    group: str
    trial: Trial


@dataclass(frozen=True, slots=True)
class Candidate:
    candidate_id: str
    rows: tuple[IsaTrial, ...]

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,127}", self.candidate_id) or not self.rows:
            message = "Require a stable candidate ID and at least one ISA"
            raise ValueError(message)
        groups: dict[str, Trial] = {}
        for i, row in enumerate(self.rows, 1):
            if type(row.isa) is not int or row.isa != i or not row.group.strip() or row.group.strip() != row.group:
                message = "Require ordered ISA numbers and named groups"
                raise ValueError(message)
            if groups.setdefault(row.group, row.trial) != row.trial:
                message = "Linked ISA rows must use identical parameters"
                raise ValueError(message)

    def apply(self, run: RunModel) -> RunModel:
        """Return a validated immutable edit, retaining the original graph and forcing."""
        p = run.parameters
        if (
            run.storm.mode != "DESIGN"
            or run.storm.observations
            or p.loss_model != 1
            or p.num_bursts != 1
            or p.num_isa != len(run.interstation_boundaries) + 1
            or len(self.rows) != p.num_isa
            or len(p.routing) != p.num_isa
        ):
            message = "Require unobserved DESIGN with one explicit fixed IL/CL and routing row per mapped ISA"
            raise ValueError(message)
        routing = tuple(RoutingValue(r.isa, Decimal(str(r.trial.kc)), Decimal(str(r.trial.m))) for r in self.rows)
        losses = tuple(
            LossValue(r.isa, 1, Decimal(str(r.trial.il_mm)), Decimal(str(r.trial.cl_mm_h))) for r in self.rows
        )
        return edit_run_model(run, parameters=replace(p, routing=routing, losses=losses))


@dataclass(frozen=True, slots=True)
class Result:
    candidate: Candidate
    model_sha256: str
    status: str
    scores: tuple[Scores, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class Report:
    """Each successful score tuple follows target order, independent of ISA order."""

    project_sha256: str
    base_model_sha256: str
    catchment_sha256: str
    storm_sha256: str
    source_file_hashes: tuple[tuple[str, str], ...]
    selection: EngineSelection
    targets: tuple[Target, ...]
    results: tuple[Result, ...]
    forcing_sha256: str | None
    model_warnings: tuple[EngineWarning, ...] = ()

    def to_json(self) -> str:
        data = asdict(self)
        if not self.model_warnings:
            data.pop("model_warnings")
        return json.dumps(data, sort_keys=True, allow_nan=False, indent=2)

    def _fractions(self, objective: Objective, weights: dict[str, float]) -> tuple[float, ...]:
        ids = tuple(t.print_id for t in self.targets)
        if objective not in Scores.__annotations__ or set(weights) != set(ids):
            message = "Require a known objective and explicit weights for every target print"
            raise ValueError(message)
        return normalise_weights(tuple(weights[key] for key in ids))

    def weighted_loss(self, row: Result, objective: Objective, *, weights: dict[str, float]) -> float | None:
        """Score a result from this report. Use weighted_losses for a full candidate sweep."""
        fractions = self._fractions(objective, weights)
        # Scores are positional. Even identical candidate and model IDs can use a different print order.
        if row.status == "computed_unvalidated" and not any(row is item for item in self.results):
            message = "Expected a result from this report"
            raise ValueError(message)
        return self._loss(row, objective, fractions)

    def weighted_losses(
        self, objective: Objective, *, weights: dict[str, float]
    ) -> Iterator[tuple[Result, float | None]]:
        """Yield every result and its loss in input order, including undefined losses."""
        fractions = self._fractions(objective, weights)
        for row in self.results:
            yield row, self._loss(row, objective, fractions)

    @staticmethod
    def _loss(row: Result, objective: Objective, fractions: tuple[float, ...]) -> float | None:
        """Weighted mean absolute error or one minus efficiency. Lower is better."""
        if row.status != "computed_unvalidated" or len(row.scores) != len(fractions):
            return None
        terms: list[float] = []
        for fraction, values in zip(fractions, row.scores, strict=True):
            value: float | None = getattr(values, objective)
            if value is None:
                return None
            terms.append(fraction * (1 - value if objective in ("nse", "kge") else abs(value)))
        return math.fsum(terms)

    def ranked(self, objective: Objective, *, weights: dict[str, float]) -> tuple[Result, ...]:
        """Return complete trials in increasing weighted loss order, preserving ties."""
        ranked: list[tuple[float, Result]] = []
        for row, loss in self.weighted_losses(objective, weights=weights):
            if loss is not None:
                ranked.append((loss, row))
        return tuple(row for _, row in sorted(ranked, key=lambda item: item[0]))

    def save_selected(self, project: Path, destination: Path, candidate_id: str) -> Project:
        """Save only a successful selection against its unchanged source project."""
        row = next((r for r in self.results if r.candidate.candidate_id == candidate_id), None)
        if (
            row is None
            or row.status != "computed_unvalidated"
            or not row.scores
            or len(row.scores) != len(self.targets)
        ):
            message = "Unknown or unsuccessful candidate"
            raise ValueError(message)
        prepared = prepare_project_events(project)
        base = prepared.attributed
        model = row.candidate.apply(prepared.loaded.run)
        if (base.project_sha256, base.model_sha256, base.source_file_hashes, prepared.effective) != (
            self.project_sha256,
            self.base_model_sha256,
            self.source_file_hashes,
            self.selection,
        ) or hashlib.sha256(to_json(model).encode()).hexdigest() != row.model_sha256:
            message = "Project or selection changed"
            raise ValueError(message)
        return save_project_as(project, destination, effective_run=model)


def _evaluate(candidate: Candidate, targets: tuple[Target, ...], outcome: EngineOutcome) -> Result:
    if outcome.status != "computed_unvalidated":
        reason = "; ".join(f"{d.code}: {d.message}" for d in outcome.diagnostics)
        return Result(candidate, outcome.model_sha256, outcome.status, (), reason)
    hours = tuple(map(float, outcome.physical_time_hours))
    scores: list[Scores] = []
    for target in targets:
        try:
            (graph,) = (g for g in outcome.hydrographs if g.print_id == target.print_id)
            scores.append(score(target, hours, graph.discharge_m3_s))
        except (ValueError, ArithmeticError) as exc:
            return Result(candidate, outcome.model_sha256, "scoring_failed", (), f"{target.print_id}: {exc}")
    return Result(candidate, outcome.model_sha256, outcome.status, tuple(scores), "")


def search(project: Path, targets: tuple[Target, ...], candidates: tuple[Candidate, ...], *, budget: int) -> Report:
    """One event, explicit independent or linked ISA trials, separate external observations."""
    if type(budget) is not int or not 0 < len(candidates) <= budget <= MAX_TRIALS:
        message = "Invalid multi-site trial budget"
        raise ValueError(message)
    if len({c.candidate_id for c in candidates}) != len(candidates):
        message = "Duplicate candidate ID"
        raise ValueError(message)
    prepared = prepare_project_events(project)
    base = prepared.attributed
    ids = {t.print_id for t in targets}
    if (
        len({t.event_id for t in targets}) != 1
        or len(ids) != len(targets)
        or not ids.issubset(base.requested_print_ids)
    ):
        message = "Select unique physical prints for one event"
        raise ValueError(message)
    if prepared.effective not in (EngineSelection.for_engine("python-cmd"), EngineSelection.for_engine("python")):
        message = "Requires saved python-cmd/cmd-6.44 or python/engineering-v1"
        raise ValueError(message)
    results: list[Result] = []
    for candidate in candidates:
        model = candidate.apply(prepared.loaded.run)
        event = replace(prepared, loaded=replace(prepared.loaded, run=model))
        (outcome,) = event.iter_events((ProjectEvent(candidate.candidate_id),))
        results.append(_evaluate(candidate, targets, outcome))
        if len(prepared.cmd_cache) >= 256:
            prepared.cmd_cache.clear()
        if len(prepared.python_cache) >= 256:
            prepared.python_cache.clear()
    return Report(
        base.project_sha256,
        base.model_sha256,
        hashlib.sha256(to_json(prepared.loaded.run.catchment).encode()).hexdigest(),
        storm_identity(prepared.loaded.run.storm),
        base.source_file_hashes,
        prepared.effective,
        targets,
        tuple(results),
        forcing_identity(prepared.loaded.run.storm) if prepared.effective.engine == "python-cmd" else None,
        formula_transfer_warnings(
            prepared.loaded.run.catchment, prepared.effective.engine, prepared.effective.numerical_profile
        ),
    )
