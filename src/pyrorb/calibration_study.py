"""Combine completed multi-site trials across storms without re-routing."""

import math
from dataclasses import dataclass

from .calibration import Objective
from .multi_event import normalise_weights
from .multi_site import Report, Result


@dataclass(frozen=True, slots=True)
class StudyScore:
    """Losses in input event order. Missing scores invalidate the whole candidate."""

    candidate_id: str
    event_losses: tuple[tuple[str, float | None], ...]
    loss: float | None


def _routing(row: Result) -> tuple[tuple[int, str, float, float], ...]:
    return tuple((r.isa, r.group, r.trial.kc, r.trial.m) for r in row.candidate.rows)


def score_study(
    reports: tuple[Report, ...],
    *,
    objective: Objective,
    event_weights: dict[str, float],
    site_weights: dict[str, float],
) -> tuple[StudyScore, ...]:
    """Evaluate the same routing choices at the same sites across distinct DESIGN events.

    Match candidates by ID and verify ISA groups, Kc and m. Each storm may
    supply different IL/CL. Return every choice in first-report order,
    including failed rows. Keep validation events out of the supplied reports.
    """
    ids = _event_ids(reports, event_weights)
    fractions = normalise_weights(tuple(event_weights[key] for key in ids))
    routing = {row.candidate.candidate_id: _routing(row) for row in reports[0].results}
    by_id: dict[str, list[tuple[str, float | None]]] = {key: [] for key in routing}
    for event, report in zip(ids, reports, strict=True):
        if {t.event_id for t in report.targets} != {event} or report.selection != reports[0].selection:
            message = "Mixed event identities or engines"
            raise ValueError(message)
        rows = {row.candidate.candidate_id: row for row in report.results}
        if len(rows) != len(report.results) or rows.keys() != routing.keys():
            message = "Mismatched or duplicate candidate IDs"
            raise ValueError(message)
        for row, loss in report.weighted_losses(objective, weights=site_weights):
            key = row.candidate.candidate_id
            if _routing(row) != routing[key]:
                message = "Routing parameters or groups changed between events"
                raise ValueError(message)
            by_id[key].append((event, loss))
    scores: list[StudyScore] = []
    for key, values in by_id.items():
        terms = [f * v for f, (_, v) in zip(fractions, values, strict=True) if v is not None]
        loss = math.fsum(terms) if len(terms) == len(ids) else None
        scores.append(StudyScore(key, tuple(values), loss))
    return tuple(scores)


def _event_ids(reports: tuple[Report, ...], event_weights: dict[str, float]) -> tuple[str, ...]:
    if not reports or not all(r.targets and r.results for r in reports):
        message = "Each study needs nonempty event reports"
        raise ValueError(message)
    ids = tuple(r.targets[0].event_id for r in reports)
    if len(set(ids)) != len(ids) or set(ids) != set(event_weights):
        message = "Require unique events and explicit weights for all events"
        raise ValueError(message)
    for report in reports:
        if not report.forcing_sha256 and any(row.status == "computed_unvalidated" for row in report.results):
            message = "Missing storm forcing identity"
            raise ValueError(message)
    identities = [r.forcing_sha256 for r in reports if r.forcing_sha256]
    if (
        len({r.catchment_sha256 for r in reports}) != 1
        or len({r.storm_sha256 for r in reports}) != len(ids)
        or len(set(identities)) != len(identities)
    ):
        message = "Require one catchment and distinct storm inputs"
        raise ValueError(message)
    observations = [(t.print_id, t.hours, t.discharge_m3_s) for report in reports for t in report.targets if t.hours]
    if len(set(observations)) != len(observations):
        message = "Repeated observation series at the same print"
        raise ValueError(message)
    return ids
