"""Regional starting value, explicit selection and held-out rainfall replay."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb.calibration import Target, Trial, search
from pyrorb.engine_execution import run_engine_project
from pyrorb.project_batch import run_project_events
from pyrorb.project_json import EmbeddedRun, Project, load_project, save_project_as, write_project
from pyrorb.regional_kc import KcMethod, adopt_regional_kc, estimate_regional_kc
from pyrorb.rorb_model import RunModel, from_json


def test_selected_routing_transfers_to_a_second_storm_without_reusing_losses(tmp_path: Path) -> None:
    model = from_json((Path(__file__).parents[1] / "examples/synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    row = replace(model.parameters.routing[0], m=Decimal("0.8"))
    run = replace(model, parameters=replace(model.parameters, routing=(row,)))
    original = tmp_path / "original.json"
    write_project(original, Project("base", "explicit", EmbeddedRun(run)))
    base = load_project(original)
    estimate = estimate_regional_kc(base, method=KcMethod.RORB_GENERAL)
    start = tmp_path / "start.json"
    save_project_as(original, start, effective_run=adopt_regional_kc(base, estimate))
    kc = estimate.estimates[0].candidate_kc
    trials = (Trial(kc, 2, 0.5, 0.8), Trial(0.9 * kc, 3, 0.2, 0.8))
    report = search(start, Target("first", "print_1", peak_m3_s=3.0), trials, budget=2)
    candidates = report.ranked("peak_error_m3_s")
    assert len(candidates) == 2
    # Deliberately adopt the second-ranked routing. Losses belong to the new storm.
    chosen = candidates[1]
    saved = tmp_path / "selected.json"
    report.save_selected(start, saved, chosen.trial_id)
    selected = load_project(saved).run
    assert run_engine_project(saved).model_sha256 == chosen.model_sha256
    storm = replace(run.storm, depths_mm=(Decimal(32),))
    held_out = replace(run, storm=storm)
    validation = tmp_path / "held-out.json"
    write_project(validation, Project("validation", "explicit", EmbeddedRun(held_out)))
    updated = replace(held_out, parameters=replace(held_out.parameters, routing=selected.parameters.routing))
    replay = tmp_path / "replay.json"
    save_project_as(validation, replay, effective_run=updated)
    assert load_project(replay).run == updated
    expected_trial = replace(chosen.trial, il_mm=1, cl_mm_h=0.1)
    (expected,) = run_project_events(validation, (expected_trial.event(),)).outcomes
    actual = run_engine_project(replay)
    assert actual.status == expected.status == "computed_unvalidated"
    assert actual.physical_time_hours == expected.physical_time_hours
    assert actual.hydrographs == expected.hydrographs
    assert max(actual.hydrographs[0].discharge_m3_s) > 0
    assert load_project(original) == base
    assert load_project(validation).run == held_out
    with pytest.raises(ValueError, match="changed"):
        report.save_selected(validation, tmp_path / "wrong.json", chosen.trial_id)
