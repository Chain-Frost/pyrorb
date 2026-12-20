"""PYR8-F/G diagnostic controls on public synthetic input."""

from __future__ import annotations

import csv
import json
import runpy
from dataclasses import replace
from pathlib import Path

import pytest

from pyrorb.calibration import Target, physical_volume_m3
from pyrorb.calibration_diagnostics import near_best, replay
from pyrorb.multi_event import Candidate, Event, EventLoss, MultiReport, search
from pyrorb.project_json import EmbeddedRun, Project, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def dry(tmp_path: Path) -> tuple[MultiReport, Path]:
    path = tmp_path / "dry.json"
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    write_project(path, Project("dry", "explicit", EmbeddedRun(model)))
    event = Event(path, Target("event", "print_1", peak_m3_s=0), 1)
    candidates = tuple(Candidate(str(il), 0.5, 1, (EventLoss("event", il, 0),)) for il in (21, 23, 1))
    return search((event,), candidates, objective="peak_error_m3_s", budget=3), path


def test_near_best_ties_and_margin(dry: tuple[MultiReport, Path]) -> None:
    report, _ = dry
    assert near_best(report, margin=0) == report.results[:2]
    assert near_best(report, margin=100) == report.results
    with pytest.raises(ValueError, match="margin"):
        near_best(report, margin=float("nan"))
    with pytest.raises(ValueError, match="Holdout"):
        near_best(replace(report, role="validation"), margin=0)


def test_scalar_does_not_invent_timestamps_or_series(dry: tuple[MultiReport, Path]) -> None:
    report, path = dry
    (result,) = replay(report, "21", {"event": path})
    assert result.observed_first_peak_index is result.modelled_first_peak_index is None
    assert result.modelled_volume_m3 == result.observed_peak_m3_s == 0
    assert result.observed_volume_m3 is None
    assert all(s.residual_m3_s is s.observed_m3_s is None for s in result.samples)
    assert all(r["observed_m3_s"] == "" for r in csv.DictReader(result.to_csv().splitlines()))
    assert json.loads(result.to_json())["result"]["scores"]["peak_error_pct"] is None


def test_drift_refused(dry: tuple[MultiReport, Path]) -> None:
    report, path = dry
    with pytest.raises(ValueError, match="project per event"):
        replay(report, "21", {})
    with pytest.raises(ValueError, match="candidate"):
        replay(report, "absent", {"event": path})
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="project changed"):
        replay(report, "21", {"event": path})


def test_physical_volume() -> None:
    assert physical_volume_m3((0.0, 0.5, 1.5), (0.0, 2.0, 4.0)) == 12600
    with pytest.raises(ValueError, match="clock"):
        physical_volume_m3((0.0, 0.0), (1.0, 2.0))


def test_example_separates_validation_design_and_frequency(tmp_path: Path) -> None:
    example = runpy.run_path(str(EXAMPLES / "calibration_workflow.py"))
    output = tmp_path / "workflow"
    run = example["run"]
    run(output, "kc0.5_shift0")
    with pytest.raises(FileExistsError):
        run(output, "kc0.5_shift0")
    calibration = json.loads((output / "calibration.json").read_text(encoding="utf-8"))
    validation = json.loads((output / "validation.json").read_text(encoding="utf-8"))
    assert len(calibration["results"]) == 4
    assert len(validation["results"]) == 1
    assert not set(calibration["storm_sha256"]).intersection(validation["storm_sha256"])
    assert validation["calibration_sha256"]
    for name in ("storm_a", "storm_b", "holdout"):
        saved = json.loads((output / f"{name}-diagnostics.json").read_text(encoding="utf-8"))
        assert saved["phase"] == ("validation" if name == "holdout" else "calibration")
        assert saved["result"]["scores"]["rmse_m3_s"] < 2e-6
        assert saved["observed_first_peak_index"] == saved["modelled_first_peak_index"] == 2
        assert saved["modelled_volume_m3"] - saved["observed_volume_m3"] == pytest.approx(
            saved["result"]["scores"]["volume_error_m3"]
        )
        samples = list(csv.DictReader((output / f"{name}-samples.csv").read_text(encoding="utf-8").splitlines()))
        assert [float(row["physical_time_hours"]) for row in samples] == [0, 0.5, 1, 1.5, 2, 2.5]
        for row in samples:
            assert float(row["modelled_m3_s"]) - float(row["observed_m3_s"]) == float(row["residual_m3_s"])
    design = load_project(output / "design-project.json").run
    assert design.parameters.losses[0].initial_loss_mm == 4
    assert design.parameters.routing[0].kc == 0.5
    comparisons = json.loads((output / "ffa.json").read_text(encoding="utf-8"))
    assert [row["status"] for row in comparisons] == ["complete", "complete", "absent"] * 2
    assert all(row["case_id"] == "kc0.5_shift0" for row in comparisons)
    assert all(row["annual_applicability"] == "not_assessed" for row in comparisons)


def test_non_optimal_choice_propagates_to_holdout_and_design(tmp_path: Path) -> None:
    example = runpy.run_path(str(EXAMPLES / "calibration_workflow.py"))
    output = tmp_path / "alternate"
    example["run"](output, "kc1.0_shift1")
    holdout = json.loads((output / "holdout-diagnostics.json").read_text(encoding="utf-8"))
    assert holdout["result"]["trial"] == {"kc": 1, "m": 1, "il_mm": 3, "cl_mm_h": 0.3}
    assert holdout["result"]["scores"]["rmse_m3_s"] > 1
    design = load_project(output / "design-project.json").run
    assert design.parameters.routing[0].kc == 1
    assert design.parameters.losses[0].initial_loss_mm == 4
