"""Static plotting uses canonical results, without native software."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.monte_carlo_frequency import (
    CurvePopulation,
    FrequencyCurve,
    FrequencyScope,
    PeakRecord,
    StratumWeight,
    build_frequency_curve,
)
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.result_plots import ResultPlot, Series, continuity, convergence, frequency, hydrographs, peak_map, storage
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.single_storm import ConservativeReachBalance


@pytest.fixture
def event(tmp_path: Path) -> EngineOutcome:
    model = from_json((Path(__file__).parents[1] / "examples" / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    project = tmp_path / "project.json"
    write_project(project, Project("plot", "explicit", EmbeddedRun(model)))
    return run_engine_project(project)


def test_physical_clock_and_overlays(event: EngineOutcome) -> None:
    graph = event.hydrographs[0]
    compare = replace(
        event,
        effective_selection=EngineSelection.for_engine("python"),
        physical_time_hours=tuple(str(i) for i in range(len(graph.discharge_m3_s))),
    )
    plot = hydrographs([event, compare], graph.print_id)
    assert plot.series[0].x == tuple(map(float, event.physical_time_hours))
    assert plot.series[1].x == tuple(range(len(graph.discharge_m3_s)))
    assert json.loads(plot.to_json())["series"][0]["y"] == list(graph.discharge_m3_s)
    assert len(list(csv.DictReader(io.StringIO(plot.to_csv())))) == 2 * len(graph.discharge_m3_s)
    with pytest.raises(ValueError, match="duplicate"):
        hydrographs([event, event], graph.print_id)
    with pytest.raises(ValueError, match="incomplete_output"):
        hydrographs([replace(event, status="incomplete_output")], graph.print_id)
    with pytest.raises(ValueError, match="physical clock"):
        hydrographs([replace(event, physical_time_hours=("0", "0"))], graph.print_id)
    with pytest.raises(ValueError, match="paired"):
        hydrographs([event], graph.print_id, rainfall_mm=[])


def test_storage_and_residuals(event: EngineOutcome) -> None:
    state = {
        "storage_id": "S",
        "inflow_m3_s": (2, 1),
        "outflow_m3_s": (0, 1),
        "volume_m3": (1, 3),
        "elevation_m": (None, 4),
    }
    stored = replace(event, physical_time_hours=("0", "1"), python_diagnostics={"fixed_storages": (state,)})
    assert storage(stored, "S").series[1].y == (0, 1)
    assert storage(stored, "S", "volume").series[0].y == (1, 3)
    engineering = replace(
        stored,
        effective_selection=EngineSelection.for_engine("python"),
        python_diagnostics={"fixed_storages": ({"storage_id": "S", "storage_m3": (2, 4)},)},
    )
    assert storage(engineering, "S", "volume").series == (Series("storage_m3", (0, 1), (2, 4)),)
    with pytest.raises(ValueError, match="incomplete"):
        storage(stored, "S", "level")
    with pytest.raises(ValueError, match="Missing"):
        storage(stored, "other")
    balance = ConservativeReachBalance((3,), (1,), (1, 3), 64)
    assert continuity(balance, (0, 1), "R").series[0] == Series("R", (1,), (0,))


def _curve(count: int, offset: int = 0) -> FrequencyCurve:
    scope = FrequencyScope("plan", "policy", "v1", "case", 60, "J")
    population = CurvePopulation(scope, (StratumWeight("s", 1.0, count),))
    return build_frequency_curve(
        population,
        (PeakRecord(scope, "s", str(i), 1 / count, "valid", i + offset, f"e{i}", f"i{i}") for i in range(count)),
    )


def test_frequency_views_use_canonical_estimates() -> None:
    curve = _curve(4)
    line = frequency(curve, (0.5, 0.25)).series[0]
    assert line.x == (25, 50)
    assert line.y == tuple(curve.estimate(p).peak_m3_s for p in (0.25, 0.5))
    assert convergence([_curve(2), curve], 0.5).series[0].y == (0, 1)
    with pytest.raises(ValueError, match="nested"):
        convergence([_curve(2, 1), curve], 0.5)


def test_headless_figures(event: EngineOutcome) -> None:
    pytest.importorskip("matplotlib.figure")
    site = event.hydrographs[0].print_id
    rain = (2.5,) * (len(event.physical_time_hours) - 1)
    figures = (
        hydrographs([event], site, rainfall_mm=rain).figure(),
        frequency(_curve(4), (0.5, 0.25)).figure(),
        ResultPlot("Box", "Duration", "Peak", (Series("60", (60, 60), (1, 2)),), "box").figure(),
        peak_map(event, {site: (3, 4)}),
    )
    for figure in figures:
        stream = io.BytesIO()
        figure.savefig(stream, format="svg")
        assert b"<svg" in stream.getvalue()
