"""Authored spatial safeguards for #273; these are not native admission evidence."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import RunInputError
from pyrorb.project_batch import (
    REQUEST_FORMAT,
    SPATIAL_REQUEST_VERSION,
    BatchConfigError,
    PreparedProjectEvent,
    load_event_request,
    run_project_events,
)
from pyrorb.project_json import EmbeddedRun, LegacyRunFiles, Project, import_rorb_project, load_project, write_project
from pyrorb.rorb_codec import (
    FormatProblem,
    original_bytes,
    parse_catg,
    parse_design_stm,
    serialize_cmd_par,
    serialize_design_stm,
)
from pyrorb.rorb_model import LossValue, ParameterSet, RoutingValue, RunModel, StormModel
from pyrorb.tuflow_rainfall import RainfallExportError, build_prepared_tuflow_rainfall

GROSS = ((Decimal(2), Decimal(0), Decimal(4), Decimal(6)), (Decimal(4), Decimal(0), Decimal(8), Decimal(12)))

CATG = (
    b"AUTHORED TWO SOURCE\nC RORB_GE 002\n"
    b"C #NODES\nC 0\nC #REACHES\nC 0\nC #STORAGES\nC 0\n"
    b"C #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n1\n"
    b"1,3,-99,Reach A Sub-area A\n3\n1,3,-99,Reach B Sub-area B\n4\n"
    b"7,PRINT outlet\nPRINT outlet\n0\nC Sub Area Data\n1,3,-99\n"
    b"C Impervious Fraction Data\n0,-99\n"
)
SPATIAL_STM = (
    b"AUTHORED COMBINED\nDESIGN\n"
    b"C Storm duration: 1 hour\nC Spatial pattern: Non-uniform\n"
    b"C ARF*BurDepth(mm): 17.5\nC Pre-burst depth(mm): 3.5\n"
    b"C Embedded burst filtering applied\n"
    b"0.5,12,1,1,1,-99\n0,4\nTemporal pattern (% of depth)\n20,0,40,60,-99\n"
    b"C Sub-area rainfall depths (areally weighted average depth = 21.00 mm)\n12,24,-99\n"
)


def _model() -> RunModel:
    catchment = parse_catg(CATG).model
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
    with pytest.raises(ValueError, match="requires ordered nonnegative subarea areas"):
        serialize_design_stm(model.storm)
    exported = serialize_design_stm(
        model.storm, subarea_areas_km2=tuple(area.area_km2 for area in model.catchment.subareas)
    )
    assert b"areally weighted average depth = 21 mm" in exported
    assert b"C ARF*BurDepth(mm): 17.5" in exported
    assert b"C Pre-burst depth(mm): 3.5" in exported
    assert parse_design_stm(exported).model == model.storm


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


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_supplied_combined_spatial_project_recovers_and_routes_original_stm(tmp_path: Path, newline: bytes) -> None:
    raw = SPATIAL_STM.replace(b"\n", newline)
    document = parse_design_stm(raw)
    expected = _model()
    assert document.dialect == "design_preburst_combined"
    assert document.model == expected.storm
    assert original_bytes(document) == raw
    assert next(
        span.source_text for span in document.source_map if span.field == "preburst_areally_weighted_depth_mm"
    ) == ("21.00")

    (tmp_path / "authored.catg").write_bytes(CATG)
    (tmp_path / "authored.stm").write_bytes(raw)
    par = tmp_path / "authored.par"
    par.write_bytes(serialize_cmd_par(expected.parameters))
    manifest = tmp_path / "imported.json"
    project = import_rorb_project(manifest, identifier="spatial", rainfall_profile="legacy-rorb", parameters=par)
    write_project(manifest, project)
    assert load_project(manifest).run == expected
    assert isinstance(project.model_source, LegacyRunFiles)
    assert (tmp_path / project.model_source.storm.path).read_bytes() == raw
    outcome = run_engine_project(manifest)
    assert outcome.status == "computed_unvalidated", outcome.diagnostics
    assert tuple(map(Decimal, outcome.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(13))
    assert outcome.hydrographs[0].discharge_m3_s[2] > 0


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        (b"1 hour", b"0.75 hour", "exact positive count"),
        (b"1 hour", b"2 hours", "leaves no pre-burst"),
        (b"0.5,12,", b"0.5,3,", "horizon must cover"),
        (b"20,0,40,60", b"0,0,55.56,77.88", "Dry pre-burst"),
        (b"Non-uniform", b"Uniform", "Non-uniform spatial pattern"),
        (b"21.00 mm)", b"25.00 mm)", "outside the supplied sub-area"),
        (b"21.00 mm)", b"21.00 mm)\nC detached annotation", "above the depth record"),
        (b"17.5", b"17.52", "do not reconcile"),
    ],
)
def test_combined_spatial_stm_refuses_unbound_timing_or_depths(before: bytes, after: bytes, message: str) -> None:
    with pytest.raises(FormatProblem, match=message):
        parse_design_stm(SPATIAL_STM.replace(before, after))


def _rounded_spatial_stm() -> bytes:
    return (
        SPATIAL_STM.replace(b"17.5", b"20.62")
        .replace(b"3.5", b"0.38")
        .replace(b"0.5,12,", b"0.5,200,")
        .replace(b"0,4\n", b"0,50\n")
        .replace(b"20,0,40,60,-99", b"0.04," * 48 + b"40.00,60.00,-99")
    )


def test_spatial_combined_print_precision_corroborates_split_without_altering_values() -> None:
    raw = _rounded_spatial_stm()
    parsed = parse_design_stm(raw)
    assert parsed.model.preburst_bins == 48
    assert parsed.model.percentages == (Decimal("0.04"),) * 48 + (Decimal("40.00"), Decimal("60.00"))
    assert parsed.model.depths_mm == (Decimal(12), Decimal(24))
    assert original_bytes(parsed) == raw


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        (b"0.38", b"0.28", "do not reconcile"),
        (b"20.62", b"20.64", "do not reconcile"),
        (b"40.00", b"40.02", "do not reconcile"),
        (b"40.00", b"40.000", "do not reconcile"),
        (b"12,24,-99", b"21,21,-99", "do not reconcile"),
    ],
)
def test_spatial_combined_rounding_does_not_excuse_incompatible_annotations(
    before: bytes, after: bytes, message: str
) -> None:
    with pytest.raises(FormatProblem, match=message):
        parse_design_stm(_rounded_spatial_stm().replace(before, after))


def _filtered_dry_stm() -> bytes:
    return (
        SPATIAL_STM.replace(b"1 hour", b"12 hour")
        .replace(b"17.5", b"21.00")
        .replace(b"3.5", b"0.00")
        .replace(b"0.5,12,", b"0.5,400,")
        .replace(b"0,4\n", b"0,72\n")
        .replace(b"20,0,40,60,-99", b"0.00," * 48 + b"5.56," * 24 + b"-99")
    )


def test_filtered_dry_prefix_round_trips_through_stm_writer() -> None:
    storm = parse_design_stm(_filtered_dry_stm()).model
    with pytest.raises(ValueError, match="requires ordered nonnegative subarea areas"):
        serialize_design_stm(storm)
    exported = serialize_design_stm(storm, subarea_areas_km2=(Decimal(1), Decimal(3)))
    assert exported.count(b"C Embedded burst filtering applied") == 1
    assert b"C Pre-burst depth(mm): 0" in exported
    assert b"areally weighted average depth = 21 mm" in exported
    reopened = parse_design_stm(exported).model
    assert reopened == storm
    assert reopened.preburst_bins == 48
    assert reopened.percentages == (Decimal("0.00"),) * 48 + (Decimal("5.56"),) * 24


def test_filtered_dry_prefix_is_preserved_through_file_backed_project(tmp_path: Path) -> None:
    raw = _filtered_dry_stm()
    (tmp_path / "authored.catg").write_bytes(CATG)
    (tmp_path / "authored.stm").write_bytes(raw)
    par = tmp_path / "authored.par"
    parameters = replace(
        _model().parameters,
        routing=(RoutingValue(1, Decimal(3), Decimal(1)),),
        losses=(LossValue(1, 1, Decimal(1), Decimal("0.5")),),
    )
    par.write_bytes(serialize_cmd_par(parameters))
    manifest = tmp_path / "imported.json"
    project = import_rorb_project(manifest, identifier="dry-prefix", rainfall_profile="legacy-rorb", parameters=par)
    write_project(manifest, project)
    parsed = load_project(manifest).run.storm
    assert parsed.preburst_bins == 48
    assert parsed.percentages == (Decimal("0.00"),) * 48 + (Decimal("5.56"),) * 24
    assert parsed.calculation_increments == 400
    assert original_bytes(parse_design_stm(raw)) == raw
    for engine in ("python-cmd", "python"):
        outcome = run_engine_project(manifest, selection=EngineSelection.for_engine(engine))
        assert outcome.status == "computed_unvalidated", outcome.diagnostics
        q = outcome.hydrographs[0].discharge_m3_s
        assert q[:49] == (0.0,) * 49
        assert max(q[49:]) > 0.0
        assert Decimal(outcome.physical_time_hours[-1]) == 200


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"C Embedded burst filtering applied\n", b""),
        (b"0.00\nC Embedded", b"0.01\nC Embedded"),
        (b"5.56,-99", b"5.57,-99"),
        (b"12 hour", b"11.5 hour"),
    ],
)
def test_filtered_dry_prefix_refuses_other_layouts(before: bytes, after: bytes) -> None:
    raw = _filtered_dry_stm()
    assert raw != raw.replace(before, after)
    with pytest.raises(FormatProblem, match=r"Dry pre-burst|independent 100%"):
        parse_design_stm(raw.replace(before, after))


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


@pytest.mark.parametrize("combined", [False, True])
def test_prepared_spatial_project_reuses_common_grid_and_preserves_source_order(tmp_path: Path, combined: bool) -> None:
    model = _model()
    if not combined:
        model = replace(
            model,
            storm=replace(
                model.storm,
                percentages=(Decimal(40), Decimal(60)),
                pattern_basis="percent_of_depth",
                preburst_bins=0,
            ),
        )
    project = tmp_path / "spatial-direct.json"
    selection = EngineSelection.for_engine("python")
    write_project(project, Project("spatial_direct", "explicit", EmbeddedRun(model), engine=selection))
    loaded = load_project(project)
    event = PreparedProjectEvent.from_spatial_project(loaded, "spatial")
    assert event.subarea_ids == ("area_1", "area_2")
    assert event.preburst_bins == (2 if combined else 0)
    assert event.rainfall_mm == ()
    expected = GROSS if combined else ((Decimal("4.8"), Decimal("7.2")), (Decimal("9.6"), Decimal("14.4")))
    assert tuple(map(math.fsum, event.rainfall_by_subarea_mm)) == pytest.approx((12.0, 24.0))
    for series, target in zip(event.rainfall_by_subarea_mm, expected, strict=True):
        assert series == pytest.approx(tuple(map(float, target)))
    weighted_depth = sum(
        area.area_km2 * depth for area, depth in zip(model.catchment.subareas, model.storm.depths_mm, strict=True)
    )
    assert weighted_depth == 84

    path = tmp_path / "spatial.events.json"
    payload: dict[str, object] = {
        "format": REQUEST_FORMAT,
        "schema_version": SPATIAL_REQUEST_VERSION,
        "events": [event.to_dict()],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert load_event_request(path) == (event,)
    direct = run_project_events(project, load_event_request(path), selection=selection)
    assert direct.succeeded
    actual = direct.outcomes[0]
    represented = run_engine_project(project, selection=selection)
    assert represented.status == "computed_unvalidated", represented.diagnostics
    assert actual.hydrographs == represented.hydrographs
    assert actual.physical_time_hours == represented.physical_time_hours
    assert actual.python_diagnostics == represented.python_diagnostics
    assert actual.python_diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", actual.python_diagnostics["rainfall_excess_mm"])
    if combined:
        for series, target in zip(excess, ((0, 0, 3, 5), (2, 0, 7, 11)), strict=True):
            assert series == pytest.approx(target)
    discharge = actual.hydrographs[0].discharge_m3_s
    volume = math.fsum((left + right) * 900 for left, right in pairwise(discharge))
    factors = cast("tuple[float, ...]", actual.python_diagnostics["route_factors"])
    assert factors[0] == factors[1]
    storage = 3600 * 0.5 * factors[0] * discharge[-1]
    expected_volume = math.fsum(
        math.fsum(series) * float(area.area_km2) * 1000
        for series, area in zip(excess, model.catchment.subareas, strict=True)
    )
    assert volume + storage == pytest.approx(expected_volume, rel=1e-9, abs=1e-6)

    boundary = event.build_tuflow_rainfall()
    assert boundary.columns == event.subarea_ids
    assert boundary.time_edges_seconds == tuple(range(0, (event.rainfall_count + 1) * 1800, 1800))
    decimals = tuple(tuple(Decimal(repr(value)) for value in series) for series in event.rainfall_by_subarea_mm)
    expected_rows = tuple(zip(*decimals, strict=True))
    assert tuple(row.depths_mm for row in boundary.rows[1 : event.rainfall_count + 1]) == expected_rows

    # A changed source ID/order must not silently broadcast or sort its rainfall.
    wrong = replace(event, subarea_ids=("area_2", "area_1"))
    refused = run_project_events(project, (wrong,), selection=selection)
    assert refused.outcomes[0].status == "invalid_input"
    assert refused.outcomes[0].diagnostics[0].code == "prepared_source_order"
    with pytest.raises(BatchConfigError, match="common grid"):
        replace(event, rainfall_by_subarea_mm=(event.rainfall_by_subarea_mm[0], (1.0,)))
    with pytest.raises(BatchConfigError, match="common grid"):
        replace(event, rainfall_mm=(1.0,))
    payload["schema_version"] = 2
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(BatchConfigError, match="declared request schema"):
        load_event_request(path)


@pytest.mark.parametrize("last_weight", ["60.01", "60.02"])
def test_spatial_rounded_written_pattern_boundary(tmp_path: Path, last_weight: str) -> None:
    original = _model()
    weights = (Decimal(0), Decimal(40), Decimal(last_weight))
    model = replace(
        original,
        storm=replace(original.storm, percentages=weights, pattern_basis="percent_of_depth", preburst_bins=0),
    )
    project = tmp_path / "rounded-spatial.json"
    selection = EngineSelection.for_engine("python")
    write_project(project, Project("rounded-spatial", "explicit", EmbeddedRun(model), engine=selection))
    loaded = load_project(project)
    assert loaded.run.storm.percentages == weights
    if last_weight == "60.02":
        with pytest.raises(RunInputError, match=r"0\.01 numerical tolerance"):
            PreparedProjectEvent.from_spatial_project(loaded, "outside")
        return
    event = PreparedProjectEvent.from_spatial_project(loaded, "rounded")
    assert event.preburst_bins == 0
    assert event.rainfall_count == 3
    assert sum(weights) == Decimal("100.01")
    for series, depth in zip(event.rainfall_by_subarea_mm, model.storm.depths_mm, strict=True):
        assert series == pytest.approx(tuple(float(weight * depth / sum(weights)) for weight in weights))
        assert math.fsum(series) == pytest.approx(float(depth))
    actual = run_project_events(project, (event,), selection=selection)
    assert actual.succeeded
    assert actual.outcomes[0].hydrographs == run_engine_project(project, selection=selection).hydrographs
    assert event.build_tuflow_rainfall().time_edges_seconds == (0, 1800, 3600, 5400)


def test_compiled_prepared_spatial_keeps_physical_grid_and_sources(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project = tmp_path / "spatial.json"
    selection = EngineSelection.for_engine("python")
    write_project(project, Project("spatial", "explicit", EmbeddedRun(_model()), engine=selection))
    event = PreparedProjectEvent.from_spatial_project(load_project(project), "spatial")
    reference = run_project_events(project, (event,), selection=selection).outcomes[0]
    compiled = run_project_events(project, (event,), selection=selection, reach_implementation="numba").outcomes[0]
    assert compiled.status == reference.status == "computed_unvalidated"
    assert compiled.hydrographs == reference.hydrographs
    assert compiled.physical_time_hours == reference.physical_time_hours
    assert compiled.python_diagnostics == reference.python_diagnostics
    assert compiled.model_sha256 == reference.model_sha256
    assert compiled.effective_inputs["subarea_ids_json"] == reference.effective_inputs["subarea_ids_json"]
    assert compiled.effective_inputs["reach_implementation"] == "numba"
    for rejected in (
        run_project_events(
            project, (event,), selection=EngineSelection.for_engine("python-cmd"), reach_implementation="numba"
        ).outcomes[0],
        run_project_events(
            project,
            (event,),
            selection=EngineSelection.for_engine("python", "conservative-theta-64-v1"),
            reach_implementation="numba",
        ).outcomes[0],
    ):
        assert rejected.status in ("invalid_input", "unsupported_feature")
        assert not rejected.hydrographs
