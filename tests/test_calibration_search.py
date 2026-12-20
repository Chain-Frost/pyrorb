"""Independent controls and one public DESIGN search."""

import math
from pathlib import Path

import pytest

from pyrorb import calibration_search as cs
from pyrorb.calibration import Target, Trial, search
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json


def test_optional_import(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> None:
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(cs, "import_module", missing)
    with pytest.raises(ImportError, match="research"):
        cs.latin_hypercube({"a": (0, 1)}, count=4, seed=6)


def test_invalid_limits() -> None:
    for bounds in ({"k": (0, 0)}, {"m": (0, math.inf)}, {"": (0, 2)}):
        with pytest.raises(ValueError, match=r"bounds|names|finite"):
            cs.latin_hypercube(bounds, count=4, seed=6)
    with pytest.raises(ValueError, match="budget"):
        cs.latin_hypercube({"k": (0, 1)}, count=100001, seed=6)


@pytest.fixture
def research() -> None:
    pytest.importorskip("scipy", minversion="1.15")


@pytest.mark.usefixtures("research")
def test_design_and_optimization() -> None:
    space = {"y": (-3, 2), "x": (0, 1)}
    points = cs.latin_hypercube(space, count=12, seed=10)
    assert points == cs.latin_hypercube(space, count=12, seed=10)
    assert points != cs.latin_hypercube(space, count=12, seed=2)
    for i, (lo, hi) in enumerate(space.values()):
        assert sorted(int(12 * (p[i] - lo) / (hi - lo)) for p in points) == list(range(12))

    def residuals(point: cs.Point) -> cs.Point:
        return (point[0] + 1, point[1] - 0.75)

    def objective(point: cs.Point) -> float:
        return sum(x * x for x in residuals(point))

    result = cs.differential_evolution(space, objective, seed=3, budget=121)
    assert result == cs.differential_evolution(space, objective, seed=3, budget=121)
    assert result.parameters == ("y", "x")
    assert len(result.evaluations) == 121
    assert not result.converged
    assert result.best.loss < 0.03
    fitted = cs.least_squares(space, residuals, start=(0, 0.6), budget=60)
    assert fitted.converged
    assert fitted.best.point == pytest.approx((-1, 0.75), abs=1e-6)
    stopped = cs.least_squares(space, residuals, start=(0, 0.6), budget=2)
    assert len(stopped.evaluations) == 2
    assert not stopped.converged


@pytest.mark.usefixtures("research")
def test_refusals() -> None:
    space = {"kc": (1, 4)}
    with pytest.raises(ValueError, match="finite"):
        cs.differential_evolution(space, lambda _: math.nan, budget=10, seed=8)
    with pytest.raises(ValueError, match="starting"):
        cs.least_squares(space, lambda x: x, start=(0,), budget=8)
    with pytest.raises(ValueError, match="seed"):
        cs.differential_evolution(space, lambda x: x[0], budget=6, seed=-1)
    with pytest.raises(ValueError, match="population"):
        cs.differential_evolution(space, lambda x: x[0], budget=4, seed=4)
    with pytest.raises(ValueError, match="residual"):
        cs.least_squares(space, lambda _: (), start=(2,), budget=8)


@pytest.mark.usefixtures("research")
def test_diagnostics() -> None:
    rows = tuple(cs.Evaluation((i, 5 - i, 3), i) for i in range(4))
    names = ("a", "b", "c")
    report = cs.diagnose(names, (*rows, rows[0]), absolute_gap=1)
    assert report.near_optimal == rows[:2]
    assert report.sensitivity == {"a": 1, "b": -1, "c": None}
    assert report.correlations["a", "b"] == pytest.approx(-1)
    with pytest.raises(ValueError, match="Inconsistent"):
        cs.diagnose(names, (*rows, cs.Evaluation(rows[0].point, 15)), absolute_gap=1)
    series = (((0.0, 1.0), (0.0, 4.0)), ((0.0, 1.0), (4.0, 2.0)))
    assert cs.empirical_envelope(series, probabilities=(0, 0.25, 1)) == ((0, 2), (1, 2.5), (4, 4))
    with pytest.raises(ValueError, match="clock"):
        cs.empirical_envelope((series[0], ((0, 2), (1, 2))), probabilities=(0.5,))


@pytest.mark.usefixtures("research")
def test_explicit_calibration(tmp_path: Path) -> None:
    model = from_json((Path(__file__).parents[1] / "examples/synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    project = tmp_path / "base.json"
    write_project(project, Project("synthetic", "explicit", EmbeddedRun(model)))
    before = project.read_bytes()
    target = Target("storm", "print_1", peak_m3_s=8.35)
    points = cs.latin_hypercube({"kc": (0.3, 1.0), "il": (0, 2)}, count=8, seed=42)
    trials = tuple(Trial(k, i, 0.1, 1) for k, i in points)
    report = search(project, target, trials, budget=8)
    rows: list[cs.Evaluation] = []
    for point, row in zip(points, report.results, strict=True):
        assert row.scores is not None
        assert row.scores.peak_error_m3_s is not None
        rows.append(cs.Evaluation(point, abs(row.scores.peak_error_m3_s)))
    near = cs.diagnose(("kc", "il"), rows, absolute_gap=0).near_optimal
    assert near[0].point == points[trials.index(report.ranked("peak_error_m3_s")[0].trial)]
    assert project.read_bytes() == before


@pytest.mark.usefixtures("research")
def test_unrepresentable_strata(monkeypatch: pytest.MonkeyPatch) -> None:
    qmc = pytest.importorskip("scipy.stats.qmc")

    def rounded(*_: object) -> list[list[float]]:
        return [[1.0], [1.0000000000000004], [1.0000000000000007]]

    monkeypatch.setattr(qmc, "scale", rounded)
    with pytest.raises(ValueError, match="strata"):
        cs.latin_hypercube({"kc": (1.0, 1.000000000000001)}, count=3, seed=0)
