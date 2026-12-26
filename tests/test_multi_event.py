"""Fixed routing, independent losses and held-out storm tests."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb.calibration import Target
from pyrorb.engine_types import EngineSelection
from pyrorb.multi_event import (
    Candidate,
    Event,
    EventLoss,
    forcing_identity,
    normalise_weights,
    search,
    storm_identity,
    validate,
)
from pyrorb.project_json import EmbeddedRun, Project, load_project, write_project
from pyrorb.rorb_model import PatternBasis, PrescribedHydrograph, RunModel, from_json

EXAMPLE = Path(__file__).parents[1] / "examples" / "synthetic-run.json"


def _event(root: Path, name: str, depth: int | float, il: int, weight: int = 1) -> Event:
    run = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    storm = replace(run.storm, title=name, depths_mm=(Decimal(str(depth)),))
    path = root / f"{name}.json"
    write_project(path, Project(name, "explicit", EmbeddedRun(replace(run, storm=storm))))
    # Half-hour linear reservoir with Kc = dt, IL removed once, CL = 1 mm/h.
    rain = (0.0, (depth * 0.6 - il - 0.5) * 2000 / 1800, (depth * 0.4 - 0.5) * 2000 / 1800, 0.0, 0.0, 0.0)
    flows = [0.0]
    for i in range(1, len(rain)):
        flows.append((flows[-1] + rain[i - 1] + rain[i]) / 3)
    return Event(path, Target(name, "print_1", (0.0, 0.5, 1.0, 1.5, 2.0, 2.5), tuple(flows)), weight)


A = EventLoss("a", 1, 1)
B = EventLoss("b", 3, 1)
TRUE = Candidate("known", 0.5, 1, (B, A))
OTHER = Candidate("other", 0.75, 1, (A, B))
SHARED = Candidate("same_a", 0.5, 1, (A, replace(B, il_mm=1)))


def test_order_weighting_deduplication_and_replay(tmp_path: Path) -> None:
    events = (_event(tmp_path, "a", 20, 1), _event(tmp_path, "b", 32, 3, 3))
    candidates = (SHARED, OTHER, TRUE)
    report = search(events, candidates, objective="rmse_m3_s", budget=6)
    parallel = search(events, candidates, objective="rmse_m3_s", budget=6, workers=2)
    assert report.to_json() == parallel.to_json()
    best = report.ranked()[0]
    assert best.candidate == TRUE
    assert best.objective_value is not None
    assert best.objective_value < 2e-6
    assert [len(r.results) for r in report.reports] == [2, 3]
    a, b = report.results[0].per_event
    assert a.scores is not None
    assert b.scores is not None
    assert a.scores.rmse_m3_s is not None
    assert b.scores.rmse_m3_s is not None
    assert report.results[0].objective_value == pytest.approx((a.scores.rmse_m3_s + 3 * b.scores.rmse_m3_s) / 4)
    assert report.replay("known", "a", events[0].project).model_sha256 == best.per_event[0].model_sha256
    with pytest.raises(ValueError, match="changed"):
        report.replay("known", "a", events[1].project)


def test_holdout_freezes_routing_and_refuses_leakage(tmp_path: Path) -> None:
    events = (_event(tmp_path, "a", 20, 1), _event(tmp_path, "b", 32, 3))
    report = search(events, (TRUE, OTHER), objective="nse", budget=4)
    fresh = _event(tmp_path, "c", 48, 4)
    losses = (EventLoss("c", 4, 1),)
    held = validate(report, "known", (fresh,), losses)
    assert held.role == "validation"
    assert held.calibration_sha256
    assert held.results[0].candidate == replace(TRUE, losses=losses)
    assert held.results[0].objective_value == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="cannot rank"):
        held.ranked()
    with pytest.raises(ValueError, match="Repeated event"):
        validate(report, "known", events, (A, B))
    repeated = _event(tmp_path, "alias", 20.0, 2)
    with pytest.raises(ValueError, match="Repeated storm"):
        validate(report, "known", (repeated,), (EventLoss("alias", 2, 1),))
    with pytest.raises(ValueError, match="Repeated observation"):
        validate(report, "known", (replace(fresh, target=replace(events[0].target, event_id="c")),), losses)
    with pytest.raises(ValueError, match="loss pair"):
        validate(report, "known", (fresh,), (A,))
    tampered = replace(report, results=(replace(report.results[0], candidate=replace(TRUE, kc=0.3)),))
    with pytest.raises(ValueError, match="changed"):
        validate(tampered, "known", (fresh,), losses)


def test_incomplete_scores_are_never_reweighted(tmp_path: Path) -> None:
    events = (_event(tmp_path, "a", 20, 1), _event(tmp_path, "b", 32, 3))
    bad = Candidate("refused", 0.5, 1, (A, replace(B, cl_mm_h=1e55)))
    report = search(events, (TRUE, bad), objective="peak_error_pct", budget=4)
    assert report.ranked() == (report.results[0],)
    assert report.results[1].per_event[0].scores is not None
    assert report.results[1].per_event[1].scores is None
    with pytest.raises(ValueError, match="unscored"):
        report.selected("refused")
    dry = replace(events[0], target=Target("a", "print_1", peak_m3_s=0))
    undefined = search((dry, events[1]), (TRUE,), objective="peak_error_pct", budget=2)
    assert undefined.ranked() == ()


def test_constraints(tmp_path: Path) -> None:
    events = (_event(tmp_path, "a", 20, 1), _event(tmp_path, "b", 32, 3))
    with pytest.raises(ValueError, match="weight"):
        replace(events[0], weight=0)
    with pytest.raises(ValueError, match="budget"):
        search(events, (TRUE, OTHER), objective="nse", budget=3)
    with pytest.raises(ValueError, match="Duplicate candidate parameters"):
        search(events, (TRUE, replace(TRUE, candidate_id="alias", losses=(A, B))), objective="nse", budget=4)
    with pytest.raises(ValueError, match="print ID"):
        search(
            (events[0], replace(events[1], target=replace(events[1].target, print_id="elsewhere"))),
            (TRUE,),
            objective="nse",
            budget=2,
        )


def test_stale_scores_status_and_objective(tmp_path: Path) -> None:
    events = (_event(tmp_path, "a", 20, 1), _event(tmp_path, "b", 32, 3))
    report = search(events, (TRUE,), objective="nse", budget=2)
    (original,) = report.results
    first, second = original.per_event
    for altered in (replace(first, scores=None), replace(first, status="failed"), replace(first, trial_id="other")):
        changed = replace(report, results=(replace(original, per_event=(altered, second)),))
        with pytest.raises(ValueError, match="changed"):
            changed.selected("known")
    with pytest.raises(ValueError, match="objective changed"):
        replace(report, results=(replace(original, objective_value=10),)).selected("known")


@pytest.mark.parametrize("direct", [True, False])
def test_scalar_holdout_rejects_padded_forcing(tmp_path: Path, *, direct: bool) -> None:
    run = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    storm = run.storm
    if direct:
        storm = replace(
            storm,
            percentages=(),
            depths_mm=(),
            pattern_basis=PatternBasis.DIRECT_INTERVAL_DEPTH,
            interval_depths_mm=(Decimal(12), Decimal(8)),
        )
        padded = replace(storm, interval_depths_mm=(*storm.interval_depths_mm, Decimal(0)))
        assert storm_identity(storm) != storm_identity(
            replace(storm, interval_depths_mm=(Decimal(0), *storm.interval_depths_mm))
        )
    else:
        padded = replace(storm, percentages=(*storm.percentages, Decimal(0)))
        assert storm_identity(storm) != storm_identity(replace(padded, start_increment=1))
    paths = (tmp_path / "base.json", tmp_path / "padded.json")
    for path, item in zip(paths, (storm, padded), strict=True):
        write_project(path, Project(path.stem, "explicit", EmbeddedRun(replace(run, storm=item))))
    base = Event(paths[0], Target("a", "print_1", peak_m3_s=10), 1)
    holdout = Event(paths[1], Target("b", "print_1", peak_m3_s=11), 1)
    report = search((base,), (replace(TRUE, losses=(A,)),), objective="peak_error_m3_s", budget=1)
    with pytest.raises(ValueError, match="Repeated storm"):
        validate(report, "known", (holdout,), (B,))


@pytest.mark.parametrize(
    "weights", [(), (True, 1), (0, 1), (-1, 2), (float("inf"), 1), (float("nan"), 1), (1e-300, 1e300)]
)
def test_weight_domain(weights: tuple[float, ...]) -> None:
    with pytest.raises(ValueError, match=r"[Ww]eight"):
        normalise_weights(weights)
    assert normalise_weights((1e308, 1e308)) == (0.5, 0.5)


def test_reencoded_forcing_cannot_be_used_for_calibration_or_validation(tmp_path: Path) -> None:
    run = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    storm = run.storm
    relative = replace(storm, pattern_basis=PatternBasis.RELATIVE_WEIGHTS, percentages=(Decimal(6), Decimal(4)))
    direct = replace(
        storm,
        percentages=(),
        depths_mm=(),
        pattern_basis=PatternBasis.DIRECT_INTERVAL_DEPTH,
        interval_depths_mm=(Decimal(12), Decimal(8), Decimal(0)),
    )
    base = _event(tmp_path, "a", 20, 1)
    report = search((base,), (replace(TRUE, losses=(A,)),), objective="peak_error_m3_s", budget=1)
    assert report.storm_sha256 == (storm_identity(storm),)
    assert report.forcing_sha256 == (forcing_identity(storm),)
    for i, alternate in enumerate((relative, direct)):
        assert storm_identity(alternate) != storm_identity(storm)
        path = tmp_path / f"alternate{i}.json"
        write_project(path, Project("b", "explicit", EmbeddedRun(replace(run, storm=alternate))))
        duplicate = Event(path, Target("b", "print_1", peak_m3_s=11), 1)
        with pytest.raises(ValueError, match="Repeated storm"):
            validate(report, "known", (duplicate,), (B,))
        with pytest.raises(ValueError, match="Repeated storm"):
            search((base, duplicate), (TRUE,), objective="peak_error_m3_s", budget=2)


def test_effective_forcing_respects_the_clock_and_spatial_depths() -> None:
    run = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    storm = run.storm
    delayed = replace(storm, start_increment=1)
    padded = replace(storm, percentages=(Decimal(0), *storm.percentages))
    assert forcing_identity(delayed) == forcing_identity(padded) != forcing_identity(storm)
    assert forcing_identity(storm) != forcing_identity(replace(storm, timestep_hours=Decimal(1)))
    spatial = replace(storm, subarea_ids=("a", "b"), depths_mm=(Decimal(20), Decimal(21)))
    assert forcing_identity(spatial) != forcing_identity(replace(spatial, depths_mm=spatial.depths_mm[::-1]))

    inflow = PrescribedHydrograph("Inlet", 0, (Decimal(0), Decimal(1)))
    assert forcing_identity(replace(storm, prescribed_hydrographs=(inflow,))) != forcing_identity(storm)


@pytest.mark.parametrize(("depth", "status"), [("2e-38", "numerical_error"), ("1e-40", "unsupported_feature")])
def test_unrepresentable_rainfall_keeps_failed_trial(tmp_path: Path, depth: str, status: str) -> None:
    first = _event(tmp_path, "a", 20, 1)
    report = search((first,), (replace(TRUE, losses=(A,)),), objective="peak_error_m3_s", budget=1)
    run = from_json(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    storm = replace(run.storm, depths_mm=(Decimal(depth),))
    path = tmp_path / "b.json"
    write_project(path, Project("b", "explicit", EmbeddedRun(replace(run, storm=storm))))
    event = Event(path, Target("b", "print_1", peak_m3_s=10), 1)
    failed = validate(report, "known", (event,), (B,))
    assert failed.forcing_sha256 == (None,)
    assert failed.results[0].per_event[0].status == status
    assert failed.results[0].objective_value is None
    with pytest.raises(ValueError, match="Missing calibration forcing"):
        validate(replace(report, forcing_sha256=(None,)), "known", (event,), (B,))


def test_engineering_multi_event_requires_distinct_forcing_contract(tmp_path: Path) -> None:
    a = _event(tmp_path, "a", 20, 1)
    b = _event(tmp_path, "b", 32, 3)
    other = tmp_path / "engineering.json"
    write_project(other, replace(load_project(a.project).project, engine=EngineSelection.for_engine("python")))
    with pytest.raises(ValueError, match="forcing identity"):
        search((replace(a, project=other), b), (TRUE,), objective="rmse_m3_s", budget=2)
