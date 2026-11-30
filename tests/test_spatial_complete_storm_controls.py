"""Authored spatial safeguards for #273; these are not native admission evidence."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import FormatProblem, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import LossValue, ParameterSet, RoutingValue, RunModel, StormModel
from pyrorb.tuflow_rainfall import RainfallExportError, build_prepared_tuflow_rainfall

GROSS = ((Decimal(2), Decimal(0), Decimal(4), Decimal(6)), (Decimal(4), Decimal(0), Decimal(8), Decimal(12)))


def _model() -> RunModel:
    catchment = parse_catg(
        b"AUTHORED TWO SOURCE\nC RORB_GE 002\n"
        b"C #NODES\nC 0\nC #REACHES\nC 0\nC #STORAGES\nC 0\n"
        b"C #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n1\n"
        b"1,3,-99,Reach A Sub-area A\n3\n1,3,-99,Reach B Sub-area B\n4\n"
        b"7,PRINT outlet\nPRINT outlet\n0\nC Sub Area Data\n1,3,-99\n"
        b"C Impervious Fraction Data\n0,-99\n"
    ).model
    parameters = ParameterSet(
        "authored.catg",
        "authored.stm",
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, Decimal("0.5"), Decimal(1)),),
        (LossValue(1, 1, Decimal(1), Decimal(2)),),
    )
    storm = StormModel(
        "AUTHORED COMBINED",
        Decimal("0.5"),
        12,
        0,
        tuple(map(Decimal, (20, 0, 40, 60))),
        (Decimal(12), Decimal(24)),
        ("area_1", "area_2"),
        pattern_basis="combined_preburst_percent",
        preburst_bins=2,
    )
    return RunModel(parameters, catchment, storm)


@pytest.mark.parametrize(
    ("initial_loss", "expected"),
    [
        (0, ((1, 0, 3, 5), (3, 0, 7, 11))),
        (1, ((0, 0, 3, 5), (2, 0, 7, 11))),
        (3, ((0, 0, 2, 5), (0, 0, 7, 11))),
    ],
)
def test_authored_spatial_loss_crossing_and_continuous_routing(
    tmp_path: Path, initial_loss: int, expected: tuple[tuple[int, ...], ...]
) -> None:
    model = _model()
    model = replace(
        model,
        parameters=replace(
            model.parameters,
            losses=(replace(model.parameters.losses[0], initial_loss_mm=Decimal(initial_loss)),),
        ),
    )
    project = tmp_path / "spatial.json"
    write_project(
        project,
        Project("authored-spatial", "explicit", EmbeddedRun(model), engine=EngineSelection.for_engine("python-cmd")),
    )
    outcome = run_engine_project(project)
    assert outcome.status == "computed_unvalidated", outcome.diagnostics
    assert outcome.python_diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", outcome.python_diagnostics["source_rainfall_excess_mm_stored"])
    for actual, wanted in zip(excess, expected, strict=True):
        assert actual == tuple(map(float, wanted))
    assert tuple(map(Decimal, outcome.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(13))
    if initial_loss < 3:
        assert outcome.hydrographs[0].discharge_m3_s[2] > 0
    assert model.storm.depths_mm == (Decimal(12), Decimal(24))


def test_authored_spatial_gross_conservation_and_existing_tuflow_columns() -> None:
    model = _model()
    total = sum(model.storm.percentages)
    gross = tuple(
        tuple(depth * weight / total for weight in model.storm.percentages) for depth in model.storm.depths_mm
    )
    assert gross == GROSS
    assert tuple(map(sum, gross)) == model.storm.depths_mm
    weighted_depth = sum(
        (a.area_km2 * d for a, d in zip(model.catchment.subareas, model.storm.depths_mm, strict=True)), Decimal(0)
    )
    mean = weighted_depth / Decimal(4)
    assert mean == 21
    assert mean * sum(model.storm.percentages[:2]) / total == Decimal("3.5")
    assert mean * sum(model.storm.percentages[2:]) / total == Decimal("17.5")
    boundary = build_prepared_tuflow_rainfall(
        kind="gross",
        columns=model.storm.subarea_ids,
        time_edges_seconds=(0, 1800, 3600, 5400, 7200),
        depths_mm=gross,
    )
    assert boundary.totals_mm == (Decimal(12), Decimal(24))
    assert boundary.columns == ("area_1", "area_2")
    assert tuple(row.depths_mm for row in boundary.rows[1:5]) == tuple(zip(*GROSS, strict=True))
    assert boundary.to_csv().startswith("Time_hours,area_1,area_2\n")
    # The text storm export still refuses unsupported nonuniform annotations.
    with pytest.raises(ValueError, match="uniform source depths"):
        serialize_design_stm(model.storm)


@pytest.mark.parametrize("ids", [("area_2", "area_1"), ("area_1", "unknown")])
def test_authored_spatial_order_cannot_be_rebound(ids: tuple[str, ...]) -> None:
    model = _model()
    with pytest.raises(ValueError, match="source order/IDs"):
        replace(model, storm=replace(model.storm, subarea_ids=ids))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"depths_mm": (Decimal(12),)}, "one depth per ordered subarea"),
        ({"subarea_ids": ("area_1", "area_1")}, "Duplicate storm subarea"),
        ({"preburst_bins": 0}, "validated positive prefix"),
        ({"percentages": (Decimal(20), Decimal(0), Decimal(40), Decimal(59))}, "full 100% burst"),
        ({"pluviograph_count": 2}, "one explicit DESIGN pluviograph"),
        ({"start_increment": -1}, "horizon must cover"),
        ({"calculation_increments": 3}, "horizon must cover"),
    ],
)
def test_authored_spatial_invalid_layouts_are_refused(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(_model().storm, **changes)


@pytest.mark.parametrize(
    "annotations",
    [
        b"",
        b"C Storm duration: 1 hour\n",
        b"C Storm duration: 1 hour\nC ARF*BurDepth(mm): 17.5\nC Pre-burst depth(mm): 3.5\n",
    ],
)
def test_nonuniform_annotations_do_not_silently_admit_spatial_source(annotations: bytes) -> None:
    raw = (
        b"AUTHORED\nDESIGN\n"
        + annotations
        + (b"0.5,12,1,1,1,-99\n0,4\nTemporal pattern (% of depth)\n20,0,40,60,-99\n12,24,-99\n")
    )
    with pytest.raises(FormatProblem):
        parse_design_stm(raw)


def test_spatial_gross_export_refuses_wrong_dimensions_and_shifted_clock() -> None:
    with pytest.raises(RainfallExportError, match="dimensions"):
        build_prepared_tuflow_rainfall(
            kind="gross",
            columns=("area_1",),
            time_edges_seconds=(0, 1800, 3600, 5400, 7200),
            depths_mm=GROSS,
        )
    with pytest.raises(RainfallExportError, match="starting at zero"):
        build_prepared_tuflow_rainfall(
            kind="gross",
            columns=("area_1", "area_2"),
            time_edges_seconds=(1800, 3600, 5400, 7200, 9000),
            depths_mm=GROSS,
        )
