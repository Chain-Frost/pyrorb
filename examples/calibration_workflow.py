"""Run a synthetic fixed-loss search, validation, design ensemble and external FFA diagnostic."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path

from pyrorb.arr_design_batch import run_design_batch, write_design_outputs
from pyrorb.calibration import Target, Trial, axis
from pyrorb.calibration_diagnostics import near_best, replay
from pyrorb.ffa_comparison import compare_design
from pyrorb.multi_event import Candidate, Event, EventLoss, MultiReport, search, validate
from pyrorb.project_batch import resolve_effective_model
from pyrorb.project_json import EmbeddedRun, Project, load_project, save_project_as, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).absolute().parent


def _event(root: Path, name: str, depth: int, il: float, cl: float) -> Event:
    run = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    if not isinstance(run, RunModel):
        message = "Expected a run model"
        raise TypeError(message)
    storm = replace(run.storm, title=name, depths_mm=(Decimal(depth),))
    project = root / f"{name}.json"
    write_project(project, Project(name, "explicit", EmbeddedRun(replace(run, storm=storm))))
    # Independent synthetic series for a linear reservoir K=dt=0.5 h on 2 km².
    # Both half-hour rainfall bins exceed their losses for the three specified storms.
    inflows = [0.0, (depth * 0.6 - il - cl * 0.5) * 2000 / 1800, (depth * 0.4 - cl * 0.5) * 2000 / 1800, 0.0, 0.0, 0.0]
    q = [0.0]
    for i in range(1, len(inflows)):
        q.append((q[-1] + inflows[i - 1] + inflows[i]) / 3)
    return Event(project, Target(name, "print_1", axis(0, 2.5, step=0.5), tuple(q)), 1.0)


def _record(root: Path, report: MultiReport, chosen: str, events: tuple[Event, ...]) -> None:
    paths = {event.target.event_id: event.project for event in events}
    (root / f"{report.role}.json").write_text(report.to_json(), encoding="utf-8")
    for event in replay(report, chosen, paths):
        (root / f"{event.event_id}-diagnostics.json").write_text(event.to_json(), encoding="utf-8")
        (root / f"{event.event_id}-samples.csv").write_text(event.to_csv(), encoding="utf-8", newline="")


def _design(root: Path, source: Path, selected: Candidate) -> None:
    # Explicit design losses, chosen separately from storm calibration and validation.
    trial = Trial(selected.kc, 4, 0.8, selected.m)
    model = resolve_effective_model(load_project(source).run, trial.event()).run
    adopted = root / "design-project.json"
    save_project_as(source, adopted, effective_run=model)
    config = json.loads((EXAMPLES / "arr-design-config.json").read_text(encoding="utf-8"))
    config["project"] = str(adopted)
    for field in ("bom_ifd", "temporal_patterns"):
        config[field] = str(EXAMPLES / config[field])
    path = root / "design-config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    result = run_design_batch(path)
    effective, _, routed, *_ = write_design_outputs(root / "design", result)
    if not result.succeeded:
        message = "Design ensemble failed, inspect the retained outcomes"
        raise ValueError(message)
    comparisons = compare_design(EXAMPLES / "ffa-synthetic.csv", {selected.candidate_id: (effective, routed)})
    (root / "ffa.json").write_text(
        json.dumps([asdict(r) for r in comparisons], indent=2, allow_nan=False), encoding="utf-8"
    )


def run(destination: Path, chosen: str) -> None:
    """Create only a fresh output directory. The caller must name the routing candidate."""
    root = destination.absolute()
    root.mkdir()
    events = (_event(root, "storm_a", 20, 1, 0.1), _event(root, "storm_b", 30, 2, 0.2))
    candidates = tuple(
        Candidate(
            f"kc{k:.1f}_shift{shift}",
            k,
            1,
            (EventLoss("storm_a", 1 + shift, 0.1), EventLoss("storm_b", 2 + shift, 0.2)),
        )
        for k in axis(0.5, 1, count=2)
        for shift in (0, 1)
    )
    fit = search(events, candidates, objective="rmse_m3_s", budget=8)
    print(
        "Candidates within 0.1 m³/s of best weighted RMSE",
        [row.candidate.candidate_id for row in near_best(fit, margin=0.1)],
    )
    _record(root, fit, chosen, events)
    holdouts = (_event(root, "holdout", 40, 3, 0.3),)
    validation = validate(fit, chosen, holdouts, (EventLoss("holdout", 3, 0.3),))
    _record(root, validation, chosen, holdouts)
    _design(root, events[0].project, fit.selected(chosen).candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--candidate", required=True)
    options = parser.parse_args()
    run(options.destination, options.candidate)
