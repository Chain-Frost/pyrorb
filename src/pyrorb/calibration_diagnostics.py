"""Inspect a calibrated trial without retaining every candidate hydrograph."""

from __future__ import annotations

import csv
import io
import json
import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from ._hydrograph import first_peak_index
from .calibration import SearchReport, TrialResult, physical_volume_m3, score
from .engine_types import EngineOutcome, EngineSelection, EngineWarning
from .multi_event import CandidateResult, MultiReport


def _check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Sample:
    """Exact model clock token and flows on the unshifted physical grid."""

    index: int
    physical_time_hours: str
    observed_m3_s: float | None
    modelled_m3_s: float
    residual_m3_s: float | None


@dataclass(frozen=True, slots=True)
class Diagnostics:
    """One event and physical gauge, with supplied observations kept separate from modelled values."""

    phase: Literal["calibration", "validation"]
    candidate_id: str
    project_id: str
    project_sha256: str
    base_model_sha256: str
    source_file_hashes: tuple[tuple[str, str], ...]
    selection: EngineSelection
    event_id: str
    print_id: str
    result: TrialResult
    observed_peak_m3_s: float | None
    observed_volume_m3: float | None
    modelled_peak_m3_s: float
    modelled_volume_m3: float
    observed_first_peak_index: int | None
    modelled_first_peak_index: int | None
    samples: tuple[Sample, ...]
    warnings: tuple[EngineWarning, ...] = ()

    def to_json(self) -> str:
        """Include model and trial provenance, signed scores, indices and all replay samples."""
        data = asdict(self)
        if not self.warnings:
            data.pop("warnings")
        return json.dumps(data, sort_keys=True, allow_nan=False, indent=2)

    def to_csv(self) -> str:
        """Write clock-aligned discharge rows. Undefined values are empty fields."""
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        warning_columns = ("warning_codes", "warning_control_indices_one_based") if self.warnings else ()
        warning_cells = (
            (
                ";".join(item.code for item in self.warnings),
                ";".join(",".join(map(str, item.control_indices_one_based)) for item in self.warnings),
            )
            if self.warnings
            else ()
        )
        writer.writerow(
            ("phase", "candidate_id", "event_id", "print_id", "trial_id", *Sample.__annotations__, *warning_columns)
        )
        for row in self.samples:
            writer.writerow(
                (
                    self.phase,
                    self.candidate_id,
                    self.event_id,
                    self.print_id,
                    self.result.trial_id,
                    *asdict(row).values(),
                    *warning_cells,
                )
            )
        return stream.getvalue()


def near_best(report: MultiReport, *, margin: float) -> tuple[CandidateResult, ...]:
    """Keep ties and candidates within an explicit absolute margin of the best weighted calibration score."""
    _check(type(margin) in (float, int) and math.isfinite(margin) and margin >= 0, "Invalid objective margin")
    ranked = report.ranked()
    if not ranked:
        return ()
    best = ranked[0].objective_value
    if best is None:
        return ()
    return tuple(row for row in ranked if row.objective_value is not None and row.objective_value - best <= margin)


def replay(report: MultiReport, candidate_id: str, projects: Mapping[str, Path]) -> tuple[Diagnostics, ...]:
    """Replay one explicit candidate on the original events in their original order."""
    choice = report.selected(candidate_id)
    ids = tuple(r.target.event_id for r in report.reports)
    _check(set(ids) == set(projects), "Require one project per event ID")
    results: list[Diagnostics] = []
    for event, row in zip(report.reports, choice.per_event, strict=True):
        name = event.target.event_id
        outcome = report.replay(candidate_id, name, projects[name])
        results.append(_diagnostics(outcome, event, row, candidate_id, report.role))
    return tuple(results)


def _first_peak(q: tuple[float, ...]) -> int | None:
    peak = max(q, default=0)
    return first_peak_index(q, peak)


def _diagnostics(
    result: EngineOutcome,
    report: SearchReport,
    selected: TrialResult,
    candidate_id: str,
    phase: Literal["calibration", "validation"],
) -> Diagnostics:
    _check(
        result.event_id == selected.trial_id and result.effective_selection == report.selection,
        "Trial or engine identity changed",
    )
    target = report.target
    (graph,) = (g for g in result.hydrographs if g.print_id == target.print_id)
    observed = target.discharge_m3_s
    modelled = graph.discharge_m3_s
    times = result.physical_time_hours
    hours = tuple(map(float, times))
    _check(score(target, hours, modelled) == selected.scores, "Trial scores changed")
    samples = tuple(
        Sample(index, time, observed[index] if observed else None, q, q - observed[index] if observed else None)
        for index, (time, q) in enumerate(zip(times, modelled, strict=True))
    )
    return Diagnostics(
        phase,
        candidate_id,
        report.project_id,
        report.project_sha256,
        report.base_model_sha256,
        report.source_file_hashes,
        report.selection,
        target.event_id,
        target.print_id,
        selected,
        max(observed) if observed else target.peak_m3_s,
        physical_volume_m3(hours, observed) if observed else target.volume_m3,
        max(modelled),
        physical_volume_m3(hours, modelled),
        _first_peak(observed),
        _first_peak(modelled),
        samples,
        result.warnings,
    )
