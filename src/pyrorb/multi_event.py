"""Shared routing calibration across fixed-loss DESIGN events and frozen holdouts."""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Literal

from . import calibration
from .calibration import MAX_TRIALS, Objective, Scores, SearchReport, Target, Trial, TrialResult
from .calibration_pool import ordered_map
from .cmd_engine import CmdBoundaryError, iter_cmd_rainfall
from .engine_types import EngineOutcome, EngineSelection
from .project_batch import prepare_project_events
from .rorb_model import StormModel, to_json


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Event:
    project: Path
    target: Target
    weight: float

    def __post_init__(self) -> None:
        _require(
            type(self.weight) in (float, int) and math.isfinite(self.weight) and self.weight > 0,
            "Expected a positive finite weight",
        )


@dataclass(frozen=True, slots=True)
class EventLoss:
    event_id: str
    il_mm: float
    cl_mm_h: float


@dataclass(frozen=True, slots=True)
class Candidate:
    candidate_id: str
    kc: float
    m: float
    losses: tuple[EventLoss, ...]

    def trials(self, event_ids: tuple[str, ...]) -> tuple[Trial, ...]:
        _require(bool(self.candidate_id.strip()), "Missing candidate ID")
        by_id = {loss.event_id: loss for loss in self.losses}
        _require(
            len(by_id) == len(self.losses) and set(by_id) == set(event_ids),
            "Require exactly one loss pair per event ID",
        )
        return tuple(Trial(self.kc, by_id[key].il_mm, by_id[key].cl_mm_h, self.m) for key in event_ids)


@dataclass(frozen=True, slots=True)
class CandidateResult:
    candidate: Candidate
    objective_value: float | None
    per_event: tuple[TrialResult, ...]


@dataclass(frozen=True, slots=True)
class MultiReport:
    role: Literal["calibration", "validation"]
    objective: Objective
    weights: tuple[float, ...]
    catchment_sha256: str
    storm_sha256: tuple[str, ...]
    reports: tuple[SearchReport, ...]
    results: tuple[CandidateResult, ...]
    calibration_sha256: str | None
    forcing_sha256: tuple[str | None, ...]

    def ranked(self) -> tuple[CandidateResult, ...]:
        """Only calibration scores may be ranked. Retain ties in original order."""
        _require(self.role == "calibration", "Holdouts cannot rank candidates")
        return tuple(
            row
            for _, row in sorted(
                ((r.objective_value, r) for r in self.results if r.objective_value is not None),
                key=lambda pair: pair[0],
            )
        )

    def selected(self, candidate_id: str) -> CandidateResult:
        row = next((r for r in self.results if r.candidate.candidate_id == candidate_id), None)
        if row is None or row.objective_value is None:
            message = "Unknown or unscored candidate"
            raise ValueError(message)
        trials = row.candidate.trials(tuple(r.target.event_id for r in self.reports))
        _require(trials == tuple(item.trial for item in row.per_event), "Selected candidate parameters changed")
        for report, item in zip(self.reports, row.per_event, strict=True):
            _require(item in report.results, "Selected scores or status changed")
            item.event()
        current = _aggregate(row.per_event, normalise_weights(self.weights), self.objective)
        _require(current == row.objective_value, "Selected objective changed")
        return row

    def replay(self, candidate_id: str, event_id: str, project: Path) -> EngineOutcome:
        """Replay one successful event after checking its original project and effective model."""
        candidate = self.selected(candidate_id)
        for report, trial in zip(self.reports, candidate.per_event, strict=True):
            if report.target.event_id == event_id:
                prepared = prepare_project_events(project)
                base = prepared.attributed
                _require(
                    (base.project_sha256, base.model_sha256, base.source_file_hashes)
                    == (report.project_sha256, report.base_model_sha256, report.source_file_hashes),
                    "Replay project changed",
                )
                (outcome,) = prepared.iter_events((trial.event(),))
                _require(
                    outcome.status == "computed_unvalidated" and outcome.model_sha256 == trial.model_sha256,
                    "Replay failed or effective model changed",
                )
                return outcome
        message = "Unknown replay event"
        raise ValueError(message)

    def to_json(self) -> str:
        data = asdict(self)
        for item in data["reports"]:
            if not item["model_warnings"]:
                del item["model_warnings"]
        return json.dumps(data, sort_keys=True, allow_nan=False, indent=2)


@dataclass(frozen=True, slots=True)
class _Job:
    event: Event
    trials: tuple[Trial, ...]
    base_sha256: str


def _run(job: _Job) -> SearchReport:
    report = calibration.search(job.event.project, job.event.target, job.trials, budget=len(job.trials))
    _require(report.base_model_sha256 == job.base_sha256, "Project changed after calibration planning")
    return report


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _canonical_depth(value: Decimal) -> str:
    # Decimal.normalize() may round through the ambient context. Remove
    # trailing zeroes only, without expanding large exponents.
    if not value:
        return "0"
    sign, digits, exponent = value.as_tuple()
    raw = "".join(map(str, digits))
    significant = raw.rstrip("0")
    return f"{sign}:{significant}:{int(exponent) + len(raw) - len(significant)}"


def _active_bins(values: tuple[Decimal, ...], boundary: int = 0) -> tuple[str, ...]:
    """Drop only dry padding after the active sequence, preserving leading and internal dry intervals."""
    end = len(values)
    while end > boundary and not values[end - 1]:
        end -= 1
    return tuple(map(_canonical_depth, values[:end]))


def storm_identity(storm: StormModel) -> str:
    """Detect repeated forcing even after relabelling or changing the reporting horizon."""
    key = (
        _canonical_depth(storm.timestep_hours),
        storm.start_increment,
        storm.pattern_basis,
        storm.preburst_bins,
        _active_bins(storm.percentages, storm.preburst_bins),
        tuple(map(_canonical_depth, storm.depths_mm)),
        _active_bins(storm.interval_depths_mm),
        storm.subarea_ids,
        tuple(
            (h.start_increment, tuple(map(_canonical_depth, h.discharge_m3_s))) for h in storm.prescribed_hydrographs
        ),
    )
    return _digest(json.dumps(key))


def forcing_identity(storm: StormModel) -> str | None:
    """Hash physical gross rainfall before losses. Unrepresentable CMD inputs have no hash."""
    header = (
        _canonical_depth(storm.timestep_hours),
        storm.subarea_ids,
        tuple(
            (h.start_increment, tuple(map(_canonical_depth, h.discharge_m3_s))) for h in storm.prescribed_hydrographs
        ),
    )
    digest = hashlib.sha256(json.dumps(header).encode())
    try:
        for source, index, amount in iter_cmd_rainfall(storm):
            digest.update(struct.pack(">IIf", source, index, amount))
    except (CmdBoundaryError, ArithmeticError):
        # Keep the engine's per-trial numerical/unsupported result for these inputs.
        return None
    return digest.hexdigest()


def _preflight(
    events: tuple[Event, ...], previous: MultiReport | None
) -> tuple[str, tuple[str, ...], tuple[str | None, ...], tuple[str, ...]]:
    catchments: set[str] = set()
    sites: set[str] = set()
    seen: set[str] = set()
    seen_forcing: set[str] = set()
    ids: set[str] = set()
    series: set[tuple[tuple[float, ...], tuple[float, ...]]] = set()
    if previous is not None:
        catchments.add(previous.catchment_sha256)
        seen.update(previous.storm_sha256)
        _require(len(previous.forcing_sha256) == len(previous.reports), "Missing calibration forcing identities")
        for identity in previous.forcing_sha256:
            if not identity:
                message = "Missing calibration forcing identity"
                raise ValueError(message)
            seen_forcing.add(identity)
        for report in previous.reports:
            ids.add(report.target.event_id)
            sites.add(report.target.print_id)
            series.add((report.target.hours, report.target.discharge_m3_s))
    storms: list[str] = []
    forcings: list[str | None] = []
    bases: list[str] = []
    for event in events:
        target = event.target
        _require(target.event_id not in ids, "Repeated event ID")
        ids.add(target.event_id)
        sites.add(target.print_id)
        observed = (target.hours, target.discharge_m3_s)
        _require(not target.hours or observed not in series, "Repeated observation series")
        series.add(observed)
        prepared = prepare_project_events(event.project)
        _require(
            prepared.effective == EngineSelection.for_engine("python-cmd"),
            "Multi-event calibration requires saved python-cmd/cmd-6.44 for forcing identity",
        )
        run = prepared.loaded.run
        catchments.add(_digest(to_json(run.catchment)))
        storm = storm_identity(run.storm)
        forcing = forcing_identity(run.storm)
        _require(storm not in seen and forcing not in seen_forcing, "Repeated storm forcing")
        if forcing is not None:
            seen_forcing.add(forcing)
        forcings.append(forcing)
        seen.add(storm)
        storms.append(storm)
        bases.append(prepared.attributed.model_sha256)
    _require(len(catchments) == len(sites) == 1, "Require identical catchment and print ID")
    return catchments.pop(), tuple(storms), tuple(forcings), tuple(bases)


def normalise_weights(weights: tuple[float, ...]) -> tuple[float, ...]:
    """Return unit-sum positive weights without overflowing their raw sum."""
    _require(
        bool(weights) and all(type(w) in (float, int) and w > 0 and math.isfinite(w) for w in weights),
        "Expected nonempty positive finite weights",
    )
    largest = max(weights)
    scaled = tuple(w / largest for w in weights)
    total = math.fsum(scaled)
    norm = tuple(w / total for w in scaled)
    _require(min(norm) > 0, "Weight underflow")
    return norm


def _aggregate(rows: tuple[TrialResult, ...], weights: tuple[float, ...], objective: Objective) -> float | None:
    terms: list[float] = []
    for row, weight in zip(rows, weights, strict=True):
        if row.scores is None:
            return None
        value: float | None = getattr(row.scores, objective)
        if value is None:
            return None
        loss = 1 - value if objective in ("nse", "kge") else abs(value)
        terms.append(weight * loss)
    return math.fsum(terms)


def _evaluate(
    events: tuple[Event, ...],
    candidates: tuple[Candidate, ...],
    objective: Objective,
    budget: int,
    workers: int,
    previous: MultiReport | None,
) -> MultiReport:
    _require(bool(events and candidates), "Require events and candidates")
    _require(
        type(budget) is int and len(events) * len(candidates) <= budget <= MAX_TRIALS, "Invalid event-trial budget"
    )
    _require(objective in Scores.__annotations__, "Unknown objective")
    _require(len({c.candidate_id for c in candidates}) == len(candidates), "Duplicate candidate ID")
    event_ids = tuple(e.target.event_id for e in events)
    matrix = tuple(c.trials(event_ids) for c in candidates)
    _require(len(set(matrix)) == len(matrix), "Duplicate candidate parameters")
    weights = tuple(e.weight for e in events)
    norm = normalise_weights(weights)
    catchment, storms, forcings, bases = _preflight(events, previous)
    jobs = tuple(
        _Job(event, tuple(dict.fromkeys(column)), base)
        for event, column, base in zip(events, zip(*matrix, strict=True), bases, strict=True)
    )
    reports = ordered_map(_run, jobs, workers=workers)
    for identity, report in zip(forcings, reports, strict=True):
        if identity is None:
            _require(all(row.scores is None for row in report.results), "Missing storm forcing identity")
    lookup = tuple({r.trial: r for r in report.results} for report in reports)
    results: list[CandidateResult] = []
    for candidate, trials in zip(candidates, matrix, strict=True):
        rows = tuple(index[t] for index, t in zip(lookup, trials, strict=True))
        results.append(CandidateResult(candidate, _aggregate(rows, norm, objective), rows))
    return MultiReport(
        "calibration" if previous is None else "validation",
        objective,
        weights,
        catchment,
        storms,
        reports,
        tuple(results),
        None if previous is None else _digest(previous.to_json()),
        forcings,
    )


def search(
    events: tuple[Event, ...], candidates: tuple[Candidate, ...], *, objective: Objective, budget: int, workers: int = 1
) -> MultiReport:
    """Minimise weighted mean absolute residual, RMSE or one minus efficiency. Budget counts event-candidate pairs."""
    return _evaluate(events, candidates, objective, budget, workers, None)


def validate(
    report: MultiReport,
    candidate_id: str,
    holdouts: tuple[Event, ...],
    losses: tuple[EventLoss, ...],
    *,
    workers: int = 1,
) -> MultiReport:
    """Freeze the selected Kc/m. Apply only independently specified losses on unseen events."""
    _require(report.role == "calibration", "Validation requires a calibration report")
    selected = report.selected(candidate_id).candidate
    return _evaluate(holdouts, (replace(selected, losses=losses),), report.objective, len(holdouts), workers, report)
