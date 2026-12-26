"""Public fixed-loss calibration controls for #435."""

import csv
import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from pyrorb.calibration import Scores, Target, Trial, axis, grid, main, score, search
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_batch import run_project_events
from pyrorb.project_json import EmbeddedRun, Project, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLE = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
TRUE = Trial(0.5, 1, 0.1, 1)
PEAK = Target("storm", "print_1", peak_m3_s=10)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    model = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    path = tmp_path / "project.json"
    write_project(path, Project("synthetic", "explicit", EmbeddedRun(model)))
    return path


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_independent_linear_recovery_and_replay(project: Path, engine: str) -> None:
    stored = EngineSelection.for_engine(engine)
    if engine == "python":
        updated = project.with_name("engineering.json")
        write_project(updated, replace(load_project(project).project, engine=stored))
        project = updated
    before = project.read_bytes()
    # 12 and 8 mm in half-hour bins, IL=1 and CL=0.1. Convert to m³/s on 2 km².
    inflow = [0.0, 10.95 * 2000 / 1800, 7.95 * 2000 / 1800, 0.0, 0.0, 0.0]
    # Linear reservoir K=0.5 h, dt=0.5 h, trapezoidal continuity.
    q = [0.0]
    for i in range(1, len(inflow)):
        q.append((q[-1] + inflow[i - 1] + inflow[i]) / 3)
    obs = Target("synthetic", "print_1", axis(0, 2.5, step=0.5), tuple(q))
    trials = grid(kc=axis(0.5, 1, count=2), il_mm=(0, 1, 2), cl_mm_h=(0.2, 0.1), m=(1,), budget=12)
    report = search(project, obs, trials, budget=12)
    assert report.selection == stored
    assert json.loads(report.to_json())["selection"]["engine"] == engine
    assert "cmd_implementation" not in json.loads(report.to_json())
    ranked = report.ranked("rmse_m3_s")
    assert len(ranked) == 12
    best = ranked[0]
    assert best.trial == TRUE
    assert best.scores is not None
    assert best.scores.rmse_m3_s is not None
    assert best.scores.rmse_m3_s < 1e-6
    assert ranked[1].scores is not None
    assert ranked[1].scores.rmse_m3_s is not None
    assert ranked[1].scores.rmse_m3_s > 0.001
    assert report.ranked("nse")[0] == report.ranked("kge")[0] == best
    (outcome,) = run_project_events(project, (best.event(),)).outcomes
    assert outcome.model_sha256 == best.model_sha256
    assert outcome.effective_selection == outcome.stored_selection == stored
    assert outcome.hydrographs[0].discharge_m3_s == pytest.approx(q, abs=1e-6)
    saved = project.with_name("adopted.json")
    selected = ranked[1]
    report.save_selected(project, saved, selected.trial_id)
    replay = run_engine_project(saved)
    assert replay.model_sha256 == selected.model_sha256
    assert replay.effective_selection == replay.stored_selection == stored
    for row, actual in zip(
        report.results, run_project_events(project, tuple(t.event() for t in trials)).outcomes, strict=True
    ):
        assert actual.model_sha256 == row.model_sha256
        assert actual.effective_selection == stored
        assert row.scores == score(
            obs, tuple(map(float, actual.physical_time_hours)), actual.hydrographs[0].discharge_m3_s
        )
    with pytest.raises(FileExistsError):
        report.save_selected(project, saved, selected.trial_id)
    with pytest.raises(ValueError, match="changed"):
        report.save_selected(saved, project.with_name("drift.json"), selected.trial_id)
    with pytest.raises(ValueError, match="changed"):
        replace(report, selection=EngineSelection.for_engine("rorb-cmd")).save_selected(
            project, project.with_name("wrong-engine.json"), selected.trial_id
        )
    assert project.read_bytes() == before
    assert len(json.loads(report.to_json())["results"]) == 12
    assert len(list(csv.DictReader(report.to_csv().splitlines()))) == 12


def test_scores_signed_errors_first_tie_and_units() -> None:
    hours = (0.0, 0.5, 1.5)
    model = (0.0, 3.0, 3.0)
    observed = Target("event", "site", hours, (0.0, 0.0, 2.0))
    scores = score(observed, hours, model)
    assert scores.rmse_m3_s == pytest.approx(math.sqrt(10 / 3))
    assert scores.peak_error_m3_s == 1
    assert scores.peak_error_pct == 50
    assert scores.first_peak_error_h == -1
    assert scores.volume_error_m3 == 9900
    assert scores.nse == pytest.approx(-2.75)
    assert scores.kge == pytest.approx(1 - math.sqrt(0.25 + 0.25 + 4))
    assert score(PEAK, hours, model) == Scores(None, -7, -70, None, None, None, None)
    volume = Target("storm", "print_1", volume_m3=14000)
    assert score(volume, hours, model) == Scores(None, None, None, None, -500, None, None)
    zero = replace(observed, discharge_m3_s=(0.0, 0.0, 0.0))
    dry = score(zero, hours, model)
    assert dry.nse is dry.kge is dry.peak_error_pct is dry.first_peak_error_h is None
    assert score(observed, hours, (0.0, 0.0, 0.0)).first_peak_error_h is None
    assert score(observed, hours, (1.0, 1.0, 1.0)).kge is None
    with pytest.raises(ValueError, match="clock"):
        score(observed, (0.0, 0.4, 1.5), model)


def test_ties_refusals_and_conflicting_objectives(project: Path) -> None:
    dry = (Trial(1, 21, 0, 1), Trial(1, 22, 0, 1))
    rejected = Trial(0.5, 1, 1e55, 1)
    report = search(project, PEAK, (*dry, rejected, TRUE), budget=4)
    assert report.ranked("peak_error_m3_s") == tuple(report.results[i] for i in (3, 0, 1))
    assert report.ranked("rmse_m3_s") == ()
    assert report.results[2].status == "unsupported_feature"
    with pytest.raises(ValueError, match="unsuccessful"):
        report.results[2].event()
    target = Target("event", "print_1", axis(0, 2.5, count=6), (8.35, 0.0, 0.0, 0.0, 0.0, 0.0))
    tradeoff = search(project, target, (dry[0], TRUE), budget=2)
    assert tradeoff.ranked("peak_error_m3_s")[0].trial == TRUE
    assert tradeoff.ranked("rmse_m3_s")[0].trial == dry[0]
    assert tradeoff.ranked("first_peak_error_h") == (tradeoff.results[1],)
    failed = search(project, replace(target, hours=axis(0, 5, count=6)), (TRUE,), budget=1)
    assert failed.results[0].status == "scoring_failed"
    assert failed.ranked("rmse_m3_s") == ()


def test_seeded_sample_and_sweep(project: Path) -> None:
    def sample(seed: int) -> tuple[Trial, ...]:
        return grid(kc=(0.5, 1), il_mm=(1, 2), cl_mm_h=(0.1, 0.2), m=(1,), budget=4, sample=4, seed=seed)

    assert sample(93) == sample(93) != sample(94)
    assert len(set(sample(93))) == 4
    trials = grid(kc=(0.5, 1), il_mm=(1, 2), cl_mm_h=(0.1, 0.2), m=(1,), budget=4, one_at_a_time=True)
    assert trials == (TRUE, replace(TRUE, kc=1), replace(TRUE, il_mm=2), replace(TRUE, cl_mm_h=0.2))
    assert search(project, PEAK, trials, budget=4).to_json() == search(project, PEAK, trials, budget=4).to_json()
    assert axis(0.3, 0.3, count=1) == (0.3,)
    assert axis(0, 0.3, step=0.1) == pytest.approx((0.0, 0.1, 0.2, 0.3))


def test_validation(project: Path) -> None:
    with pytest.raises(ValueError, match="reach"):
        axis(0, 1, step=0.3)
    with pytest.raises(ValueError, match="Duplicate"):
        search(project, PEAK, (TRUE, TRUE), budget=2)
    with pytest.raises(ValueError, match="trial count"):
        grid(kc=(1, 2), il_mm=(1, 2), cl_mm_h=(1, 2), m=(1,), budget=7)
    with pytest.raises(ValueError, match="level"):
        grid(kc=(1, 1), il_mm=(1,), cl_mm_h=(1,), m=(1,), budget=2)
    with pytest.raises(ValueError, match="target type"):
        replace(PEAK, volume_m3=1)
    with pytest.raises(ValueError, match="physical print"):
        search(project, replace(PEAK, print_id="missing"), (TRUE,), budget=1)
    with pytest.raises(ValueError, match="finite"):
        replace(TRUE, cl_mm_h=math.nan)
    with pytest.raises(ValueError, match="Invalid"):
        replace(TRUE, kc=0)
    with pytest.raises(ValueError, match="Invalid"):
        replace(TRUE, il_mm=-1)
    other = project.with_name("other.json")
    write_project(other, replace(load_project(project).project, engine=EngineSelection.for_engine("rorb-cmd")))
    with pytest.raises(ValueError, match="saved python-cmd"):
        search(other, PEAK, (TRUE,), budget=1)


def test_cli_joint_trials(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = [str(project), "--event", "storm", "--site", "print_1", "--peak", "10", "--budget", "2"]
    assert main([*args, "--trial", ".5", "1", ".1", "1", "--trial", "1", "2", ".2", "1"]) == 0
    rows = json.loads(capsys.readouterr().out)["results"]
    assert len(rows) == 2
    assert rows[0]["trial_id"] == TRUE.event().event_id


def test_cli_external_hydrograph_and_grid(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    csv_path = project.with_suffix(".csv")
    lines = "physical_time_hours,discharge_m3_s\n0,0\n0.5,4\n1,8\n1.5,6\n2,2\n2.5,1\n"
    csv_path.write_text(lines, encoding="utf-8")
    args = [
        str(project),
        "--event",
        "storm",
        "--site",
        "print_1",
        "--budget",
        "2",
        "--kc",
        ".5",
        "1",
        "--il",
        "1",
        "--cl",
        ".1",
        "--m",
        "1",
    ]
    assert main([*args, "--hydrograph", str(csv_path)]) == 0
    rows = json.loads(capsys.readouterr().out)["results"]
    assert len(rows) == 2
    assert rows[0]["scores"]["rmse_m3_s"] < 1
    assert main([*args, "--volume", "20000", "--sample", "1", "--seed", "93"]) == 0
    sampled = json.loads(capsys.readouterr().out)["results"]
    assert len(sampled) == 1
    assert sampled[0]["scores"]["volume_error_m3"] is not None
    csv_path.write_text(lines.replace("0.5,4", "0.5,"), encoding="utf-8")
    with pytest.raises(SystemExit) as bad:
        main([*args, "--hydrograph", str(csv_path)])
    assert bad.value.code == 2
    with pytest.raises(SystemExit) as mixed:
        main([*args, "--peak", "1", "--trial", "1", "0", "0", "1"])
    assert mixed.value.code == 2


def test_stale_trial_cannot_be_adopted(project: Path) -> None:
    assert Trial(1, -0.0, 0.0, 1).event() == Trial(1, 0.0, -0.0, 1).event()
    report = search(project, PEAK, (TRUE,), budget=1)
    (row,) = report.results
    destination = project.with_name("stale.json")
    for stale in (
        replace(row, trial=replace(TRUE, kc=15)),
        replace(row, model_sha256="0" * 64),
        replace(row, status="scoring_failed"),
    ):
        with pytest.raises(ValueError, match=r"changed|unsuccessful"):
            replace(report, results=(stale,)).save_selected(project, destination, row.trial_id)
        assert not destination.exists()


def test_parallel_order_and_failures(project: Path) -> None:
    trials = (*(Trial(1, i / 10, 0.1, 1) for i in range(256)), Trial(1, 1, 1e55, 1), TRUE)
    baseline = search(project, PEAK, trials, budget=len(trials))
    parallel = search(project, PEAK, trials, budget=len(trials), workers=2)
    assert baseline.to_json() == parallel.to_json()
    assert baseline.to_csv() == parallel.to_csv()
    assert parallel.results[256].status == "unsupported_feature"
    assert parallel.results[-1].scores is not None
    assert parallel.ranked("peak_error_m3_s") == baseline.ranked("peak_error_m3_s")
    for bad in (0, True, 62):
        with pytest.raises(ValueError, match="workers"):
            search(project, PEAK, (TRUE,), budget=1, workers=bad)


def test_engineering_parallel_order_and_provenance(project: Path) -> None:
    stored = EngineSelection.for_engine("python")
    engineering = project.with_name("engineering.json")
    write_project(engineering, replace(load_project(project).project, engine=stored))
    # 257 distinct wet trials force two independently scheduled chunks.
    trials = tuple(Trial(0.5 + i / 1000, 1, 0.1, 1) for i in range(257))
    serial = search(engineering, PEAK, trials, budget=len(trials), workers=1)
    parallel = search(engineering, PEAK, trials, budget=len(trials), workers=2)
    assert parallel.selection == serial.selection == stored
    assert serial.to_json() == parallel.to_json()
    assert serial.to_csv() == parallel.to_csv()
    assert parallel.ranked("peak_error_m3_s") == serial.ranked("peak_error_m3_s")
    assert tuple(row.trial for row in parallel.results) == trials
    assert tuple(row.trial_id for row in parallel.results) == tuple(trial.event().event_id for trial in trials)
    assert all(row.status == "computed_unvalidated" and row.scores is not None for row in parallel.results)
    assert all(row.model_sha256 is not None for row in parallel.results)
    assert len({row.model_sha256 for row in parallel.results}) == 257
    data = json.loads(parallel.to_json())
    assert data["selection"] == {"engine": "python", "numerical_profile": "engineering-v1"}
    assert not any(key.startswith("cmd_") for key in data)


def test_engineering_cli_provenance(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    stored = EngineSelection.for_engine("python")
    engineering = project.with_name("engineering.json")
    write_project(engineering, replace(load_project(project).project, engine=stored))
    args = [
        str(engineering),
        "--event",
        "storm",
        "--site",
        "print_1",
        "--peak",
        "10",
        "--budget",
        "1",
        "--trial",
        ".5",
        "1",
        ".1",
        "1",
    ]
    assert main(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data == json.loads(search(engineering, PEAK, (TRUE,), budget=1).to_json())
    assert data["selection"] == {"engine": "python", "numerical_profile": "engineering-v1"}
    assert not any(key.startswith("cmd_") for key in data)
    with pytest.raises(SystemExit) as rejected:
        main([*args, "--cmd-implementation", "numba"])
    assert rejected.value.code == 2


def test_compiled_search(project: Path) -> None:
    pytest.importorskip("numba")
    trials = (TRUE, Trial(1, 21, 0, 1), Trial(0.6, 0.1, 0.3, 0.8))
    target = Target("storm", "print_1", axis(0, 2.5, count=6), (0, 3, 4, 3, 2, 1))
    baseline = search(project, target, trials, budget=3)
    compiled = search(project, target, trials, budget=3, cmd_implementation="numba")
    assert all(row.scores is not None for row in compiled.results)
    assert compiled.results == baseline.results
    assert json.loads(compiled.to_json())["cmd_implementation"] == "numba"
    assert "cmd_implementation" not in json.loads(baseline.to_json())


def test_engineering_refusals(project: Path) -> None:
    loaded = load_project(project)
    stored = EngineSelection.for_engine("python")
    engineering = project.with_name("engineering.json")
    write_project(engineering, replace(loaded.project, engine=stored))
    with pytest.raises(ValueError, match="Compiled CMD"):
        search(engineering, PEAK, (TRUE,), budget=1, cmd_implementation="numba")
    unsupported = project.with_name("nonzero-start.json")
    run = replace(loaded.run, storm=replace(loaded.run.storm, start_increment=1))
    write_project(unsupported, replace(loaded.project, engine=stored, model_source=EmbeddedRun(run)))
    report = search(unsupported, PEAK, (TRUE,), budget=1)
    (row,) = report.results
    assert report.selection == stored
    assert row.status == "unsupported_feature"
    assert row.scores is None
    assert "start" in row.reason.lower()
    with pytest.raises(ValueError, match="unsuccessful"):
        report.save_selected(unsupported, project.with_name("rejected.json"), row.trial_id)
    assert not (project.parent / "rejected.json").exists()
