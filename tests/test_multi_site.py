"""Independent physical-print checks on the documented synthetic two-ISA chain."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from pyrorb.calibration import Target, Trial
from pyrorb.calibration_study import score_study
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.multi_event import storm_identity
from pyrorb.multi_site import Candidate, IsaTrial, search
from pyrorb.project_json import import_rorb_project, load_project, write_project
from pyrorb.rorb_model import to_json

DATA = Path(__file__).parent / "fixtures/rorb/cmd644-gauging"
A = Trial(2, 2, 1, 1)
B = Trial(8, 12, 4, 1)
BASE = Candidate("separate", (IsaTrial(1, "upper", A), IsaTrial(2, "lower", B)))
LINKED = Candidate("linked", (IsaTrial(1, "all", A), IsaTrial(2, "all", A)))


def _project(root: Path, case: str = "dummy-design", engine: str = "python-cmd") -> Path:
    target = root / f"{case}.json"
    write_project(
        target,
        replace(
            import_rorb_project(
                target, identifier=case, rainfall_profile="legacy-rorb", parameters=DATA / case / "model.par"
            ),
            engine=EngineSelection.for_engine(engine),
        ),
    )
    return target


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_two_sites_replay_and_rank(tmp_path: Path, engine: str) -> None:
    path = _project(tmp_path, engine=engine)
    stored = EngineSelection.for_engine(engine)
    original = load_project(path)
    result = run_engine_project(path)
    targets = tuple(
        Target("storm", g.print_id, tuple(map(float, result.physical_time_hours)), g.discharge_m3_s)
        for g in reversed(result.hydrographs)
    )
    report = search(path, targets, (LINKED, BASE), budget=2)
    assert report.selection == stored
    assert json.loads(report.to_json())["selection"]["engine"] == engine
    assert (report.forcing_sha256 is None) == (engine == "python")
    assert report.catchment_sha256 == sha256(to_json(original.run.catchment).encode()).hexdigest()
    assert report.storm_sha256 == storm_identity(replace(original.run.storm, title="renamed"))
    first, second = report.results
    weights = {"print_1": 1.0, "print_2": 2.0}
    assert report.weighted_loss(second, "nse", weights=weights) == 0
    assert report.weighted_loss(second, "kge", weights=weights) == pytest.approx(0)
    downstream = first.scores[0].nse
    assert downstream is not None
    assert report.weighted_loss(first, "nse", weights=weights) == pytest.approx(2 * (1 - downstream) / 3)
    failed = replace(second, status="scoring_failed")
    assert report.weighted_loss(failed, "nse", weights=weights) is None
    with pytest.raises(ValueError, match="unsuccessful"):
        replace(report, results=(failed,)).save_selected(path, tmp_path / "stale.json", "separate")
    assert second.model_sha256 == result.model_sha256
    if engine == "python":
        with pytest.raises(ValueError, match="Missing storm forcing identity"):
            score_study((report,), objective="rmse_m3_s", event_weights={"storm": 1}, site_weights=weights)
    assert first.scores[0].rmse_m3_s != 0
    assert first.scores[1].rmse_m3_s == 0
    assert all(s.rmse_m3_s == 0 for s in second.scores)
    assert report.ranked("rmse_m3_s", weights={"print_1": 1, "print_2": 2}) == (second, first)
    assert json.loads(report.to_json())["targets"][0]["print_id"] == "print_2"
    output = tmp_path / "linked.json"
    report.save_selected(path, output, "linked")
    assert load_project(path) == original
    assert load_project(output).original_run == original.original_run
    replay = run_engine_project(output)
    assert replay.model_sha256 == first.model_sha256
    assert replay.effective_selection == replay.stored_selection == stored
    assert replay.hydrographs[0] == result.hydrographs[0]
    assert replay.hydrographs[1] != result.hydrographs[1]
    with pytest.raises(ValueError, match="changed"):
        report.save_selected(output, tmp_path / "changed.json", "linked")
    with pytest.raises(ValueError, match="weights"):
        report.ranked("rmse_m3_s", weights={"print_1": 1})


def test_weighted_loss_rejects_other_reports_even_with_identical_candidates(tmp_path: Path) -> None:
    path = _project(tmp_path)
    targets = (Target("storm", "print_1", peak_m3_s=15), Target("storm", "print_2", peak_m3_s=35))
    candidates = (BASE, Candidate("slower", (IsaTrial(1, "upper", Trial(4, 2, 1, 1)), BASE.rows[1])))
    report = search(path, targets, candidates, budget=2)
    reversed_sites = search(path, targets[::-1], candidates, budget=2)
    weights = {"print_1": 10.0, "print_2": 1.0}
    assert reversed_sites.results[0].scores == report.results[0].scores[::-1]
    for source in (report, reversed_sites):
        ranked = source.ranked("peak_error_m3_s", weights=weights)
        assert tuple(row.candidate for row in ranked) == candidates[::-1]
    with pytest.raises(ValueError, match="this report"):
        report.weighted_loss(reversed_sites.results[0], "peak_error_m3_s", weights=weights)
    with pytest.raises(ValueError, match="this report"):
        report.weighted_loss(replace(report.results[0]), "peak_error_m3_s", weights=weights)


def test_undefined_scores_and_failed_clock(tmp_path: Path) -> None:
    path = _project(tmp_path)
    targets = (Target("storm", "print_1", peak_m3_s=0), Target("storm", "print_2", volume_m3=1))
    report = search(path, targets, (BASE,), budget=1)
    assert report.results[0].scores[0].peak_error_pct is None
    assert report.results[0].scores[1].volume_error_m3 is not None
    assert not report.ranked("peak_error_pct", weights={"print_1": 1, "print_2": 1})
    wrong = Target("storm", "print_2", (0, 1), (1, 2))
    failed = search(path, (targets[0], wrong), (BASE,), budget=1)
    assert failed.results[0].status == "scoring_failed"
    assert "print_2" in failed.results[0].reason
    assert not failed.results[0].scores
    with pytest.raises(ValueError, match="unsuccessful"):
        failed.save_selected(path, tmp_path / "rejected.json", "separate")


def test_refuse_ambiguous_mappings(tmp_path: Path) -> None:
    path = _project(tmp_path)
    t = Target("storm", "print_1", peak_m3_s=1)
    for other in (t, replace(t, event_id="other", print_id="print_2"), replace(t, print_id="unknown")):
        with pytest.raises(ValueError, match="physical prints"):
            search(path, (t, other), (BASE,), budget=1)
    with pytest.raises(ValueError, match="Linked"):
        Candidate("bad", (IsaTrial(1, "a", A), IsaTrial(2, "a", B)))
    with pytest.raises(ValueError, match="ordered"):
        Candidate("bad", BASE.rows[::-1])
    with pytest.raises(ValueError, match="mapped ISA"):
        search(path, (t,), (Candidate("short", BASE.rows[:1]),), budget=1)
    with pytest.raises(ValueError, match="budget"):
        search(path, (t,), (BASE, LINKED), budget=1)
    with pytest.raises(ValueError, match="Duplicate"):
        search(path, (t,), (BASE, BASE), budget=2)


def test_observed_rebalancing_excluded(tmp_path: Path) -> None:
    path = _project(tmp_path, "observe-two-stations-fit")
    with pytest.raises(ValueError, match="unobserved DESIGN"):
        BASE.apply(load_project(path).run)


def test_engine_refusal_does_not_mask_next_trial(tmp_path: Path) -> None:
    path = _project(tmp_path)
    extreme = Candidate("extreme", (IsaTrial(1, "upper", Trial(1e50, 2, 1, 1)), BASE.rows[1]))
    targets = (Target("storm", "print_1", peak_m3_s=10), Target("storm", "print_2", peak_m3_s=20))
    report = search(path, targets, (extreme, BASE), budget=2)
    rejected, valid = report.results
    assert rejected.status == "unsupported_feature"
    assert "cmd_input_representation" in rejected.reason
    assert valid.status == "computed_unvalidated"
    weights = {"print_1": 1e308, "print_2": 1e308}
    assert tuple(report.weighted_losses("peak_error_m3_s", weights=weights)) == (
        (rejected, None),
        (valid, report.weighted_loss(valid, "peak_error_m3_s", weights=weights)),
    )
    assert report.ranked("peak_error_m3_s", weights=weights) == (valid,)


def test_engineering_refusal_does_not_mask_next_trial(tmp_path: Path) -> None:
    path = _project(tmp_path, engine="python")
    extreme = Candidate("extreme", (IsaTrial(1, "upper", Trial(1e308, 2, 1, 1)), BASE.rows[1]))
    targets = (Target("storm", "print_1", peak_m3_s=10), Target("storm", "print_2", peak_m3_s=20))
    report = search(path, targets, (extreme, BASE), budget=2)
    rejected, valid = report.results
    assert report.selection == EngineSelection.for_engine("python")
    assert rejected.status == "unsupported_feature"
    assert not rejected.scores
    assert "solver_domain" in rejected.reason
    assert valid.status == "computed_unvalidated"
    assert valid.scores
    with pytest.raises(ValueError, match="unsuccessful"):
        report.save_selected(path, tmp_path / "rejected.json", "extreme")
    assert not (tmp_path / "rejected.json").exists()
    with pytest.raises(ValueError, match="changed"):
        replace(report, selection=EngineSelection.for_engine("python-cmd")).save_selected(
            path, tmp_path / "wrong-engine.json", "separate"
        )
