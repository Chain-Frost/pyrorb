"""Bounded original CMD comparison from a synthetic, source-bound gauge."""

import json
import math
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import (
    CONSERVATIVE_ADAPTIVE_PROFILE,
    CONSERVATIVE_ADAPTIVE_V2_PROFILE,
    CONSERVATIVE_THETA_PROFILE,
    EngineHydrograph,
    EngineSelection,
)
from pyrorb.integration import RunInputError, parse_run_bytes, prepare_run_model, run_conservative_model, run_model
from pyrorb.monte_carlo_execution import MCRunError, execute_mc_request
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_batch import BatchConfigError, ProjectEvent, run_project_events
from pyrorb.project_json import EmbeddedRun, LegacyRunFiles, Project, import_rorb_project, load_project, write_project
from pyrorb.reach_routing import route_reach
from pyrorb.regression_metrics import token_interval
from pyrorb.rorb_codec import RorbFormatError, parse_design_stm, serialize_design_stm
from pyrorb.rorb_documents import RorbSource
from pyrorb.rorb_model import RunModel, from_json, to_json
from pyrorb.rorb_out import checked_canonical_report, inspect_output
from pyrorb.rorb_readers.output_reader import bind_output_site_columns
from pyrorb.single_storm import ConservativeStormResult

OBSERVED = Path(__file__).parent / "fixtures/rorb/cmd644-gauging/observed-design"


def test_observed_design_source_and_native_comparison(tmp_path: Path) -> None:
    run = parse_run_bytes(*((OBSERVED / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    assert tuple(step.code for step in run.catchment.controls) == (1, 2, "7.1")
    assert parse_design_stm(serialize_design_stm(run.storm), observed=True).model == run.storm
    observed = run.storm.observed_hydrograph
    assert observed is not None
    assert (observed.label, observed.start_increment, observed.finish_increment) == ("Observed Outlet", 2, 22)
    assert observed.discharge_m3_s[-2:] == (Decimal(1), Decimal(0))

    project = tmp_path / "project.json"
    write_project(project, Project("gauge", "explicit", EmbeddedRun(run)))
    outcome = run_engine_project(project)
    assert outcome.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in outcome.hydrographs) == ("print_1", "print_1_actual")
    assert outcome.hydrographs[1].discharge_m3_s[:5] == (0, 0, 0, 1, 3)

    source = RorbSource.read(OBSERVED / "native.out")
    document = checked_canonical_report(source)
    columns = bind_output_site_columns(document)
    assert tuple(site.description for site in columns) == (
        "Gauging station at: Observed Outlet - Calculated",
        "Gauging station at: Observed Outlet - Actual",
    )
    report = inspect_output(source).hydrographs
    assert report is not None
    assert report.columns == ("Hyd001", "Hyd002")
    assert len(report.rows) == len(outcome.physical_time_hours) == 21
    for row, hour in zip(report.rows, outcome.physical_time_hours, strict=True):
        assert row.time_hours - Decimal(hour) == Decimal("0.5")
    scalars = document.section("reported_scalars")
    assert scalars.valid
    for index, graph in enumerate(outcome.hydrographs):
        values = tuple(float(row.values[index]) for row in report.rows)
        for value, row in zip(graph.discharge_m3_s, report.rows, strict=True):
            lower, upper = token_interval(str(row.values[index]))
            assert lower <= Fraction(value) <= upper
        deviation = assess_cmd_deviation(graph.discharge_m3_s, values, timestep_hours=0.5)
        assert deviation.peak_index_offset == 0
        calculated = (
            ("Peak discharge", Fraction(max(graph.discharge_m3_s))),
            ("Time to peak", Fraction(deviation.python_peak_index, 2)),
            ("Volume", 1800 * sum(map(Fraction, graph.discharge_m3_s))),
        )
        for family, value in calculated:
            matches = [row for row in scalars.rows if row["family"] == family and row["ordinal"] == index + 1]
            assert len(matches) == 1
            lower, upper = token_interval(str(matches[0]["token"]))
            assert lower <= value <= upper


@pytest.mark.parametrize("mode", [b"FIT", b"TEST"])
def test_fit_and_test_require_an_observed_binding(mode: bytes) -> None:
    storm = (OBSERVED / "event.stm").read_bytes()
    with pytest.raises(RorbFormatError, match="explicit DESIGN") as failure:
        parse_design_stm(storm.replace(b"DESIGN", mode))
    assert failure.value.status == "unsupported"


def test_observed_design_rejects_truncated_ordinates() -> None:
    storm = (OBSERVED / "event.stm").read_bytes()
    with pytest.raises(RorbFormatError, match="inclusive start/finish"):
        parse_design_stm(storm.replace(b"2,22,-99", b"2,23,-99"), observed=True)


DUMMY = OBSERVED.with_name("dummy-design")


def test_dummy_design_routes_saved_24_hour_combined_preburst(tmp_path: Path) -> None:
    run = parse_run_bytes(*((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    storm = replace(
        run.storm,
        timestep_hours=Decimal(1),
        calculation_increments=200,
        percentages=(Decimal("0.20"),) * 21 + (Decimal(4),) * 20 + (Decimal(5),) * 4,
        pattern_basis="combined_preburst_percent",
        preburst_bins=21,
    )
    combined = replace(run, storm=storm)
    project = tmp_path / "combined.json"
    write_project(project, Project("dummy-with-preburst", "explicit", EmbeddedRun(combined)))
    result = run_engine_project(project)
    assert result.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in result.hydrographs) == ("print_1", "print_2")
    assert len(result.physical_time_hours) == 201
    with pytest.raises(ValueError, match=r"Code 7\.2 requires"):
        replace(run, storm=replace(storm, timestep_hours=Decimal("0.5")))


def test_dummy_design_partitions_losses_and_routes_across_boundary(tmp_path: Path) -> None:
    run = parse_run_bytes(*((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    assert run.interstation_boundary == 2
    assert tuple(step.code for step in run.catchment.controls) == (1, 2, "7.2", 2, 5, 7)
    assert tuple(point.label for point in run.catchment.print_locations) == ("Dummy Gauge", "Outlet")
    project = tmp_path / "dummy.json"
    write_project(project, Project("dummy", "explicit", EmbeddedRun(run)))
    result = run_engine_project(project)
    assert result.status == "computed_unvalidated"
    assert result.python_diagnostics is not None
    diagnostics = result.python_diagnostics
    assert diagnostics["source_distances_km_stored"] == (15.0, 13.0, 10.0)
    assert diagnostics["mean_distance_km_stored"] == 12.0
    assert diagnostics["source_rainfall_excess_mm_stored"] == (
        (1.5, 11.5, 15.5, 7.5),
        (2.5, 14.5, 19.5, 9.5),
        (0.0, 12.0, 24.0, 11.0),
    )
    first, second = cast("tuple[dict[str, object], dict[str, object]]", diagnostics["interstation_areas"])
    assert first["source_ids"] == ("area_1", "area_2")
    assert second["source_ids"] == ("area_3",)
    assert first["reach_ids"] == ("reach_1", "reach_2")
    assert second["reach_ids"] == ("reach_3", "reach_4")
    assert first["local_source_distances_km"] == (5, 3)
    assert second["local_source_distances_km"] == (10,)
    assert first["local_mean_distance_km"] == 3.75
    assert second["local_mean_distance_km"] == 10
    assert first["routing_coefficients_hours"] == pytest.approx((2 * 2 / 3.75, 2 * 3 / 3.75))
    assert second["routing_coefficients_hours"] == pytest.approx((8 * 6 / 10, 8 * 4 / 10))
    assert result.hydrographs[0].discharge_m3_s != result.hydrographs[1].discharge_m3_s

    source = RorbSource.read(DUMMY / "native.out")
    document = checked_canonical_report(source)
    table = document.section("interstation_losses")
    assert table.valid
    assert table.source_tokens == [
        {"area": "Dummy Gauge", "kc": "2.00", "m": "1.00", "IL": "2.00", "CL": "1.00"},
        {"area": "Catchment outlet", "kc": "8.00", "m": "1.00", "IL": "12.00", "CL": "4.00"},
    ]
    columns = bind_output_site_columns(document)
    assert tuple(item.description for item in columns) == (
        "Calc. hyd. for ungauged interstation site at: Dummy Gauge",
        "Calculated hydrograph,  Outlet",
    )
    report = inspect_output(source).hydrographs
    assert report is not None
    assert report.columns == ("Hyd001", "Hyd002")
    assert len(report.rows) == len(result.physical_time_hours) == 21
    for row, hour in zip(report.rows, result.physical_time_hours, strict=True):
        assert row.time_hours - Decimal(hour) == Decimal("0.5")
    for index, graph in enumerate(result.hydrographs):
        for value, row in zip(graph.discharge_m3_s, report.rows, strict=True):
            lower, upper = token_interval(str(row.values[index]))
            assert lower <= Fraction(value) <= upper
        peak = max(graph.discharge_m3_s)
        computed = (
            ("Peak discharge", Fraction(peak)),
            ("Time to peak", Fraction(graph.discharge_m3_s.index(peak), 2)),
            ("Volume", 1800 * sum(map(Fraction, graph.discharge_m3_s))),
        )
        scalars = document.section("reported_scalars")
        for family, value in computed:
            matches = [row for row in scalars.rows if row["family"] == family]
            assert len(matches) == 2
            lower, upper = token_interval(str(matches[index]["token"]))
            assert lower <= value <= upper


def test_dummy_design_rejects_numeric_next_record_and_missing_area() -> None:
    par, catg, storm = ((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    with pytest.raises(RunInputError, match="dummy station name"):
        parse_run_bytes(par, catg.replace(b"Dummy Gauge\r\n", b""), storm)
    no_downstream_source = catg.replace(b"2,6,-99", b"5,6,-99").replace(b"3,5,7,-99", b"3,5,-99")
    with pytest.raises(RunInputError, match="needs a rainfall source"):
        parse_run_bytes(par, no_downstream_source, storm.replace(b"40,50,65,-99", b"40,50,-99"))


def test_dummy_design_refuses_lumped_routing() -> None:
    par, catg, storm = ((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    lumped = b"\n".join(line for line in par.splitlines() if line != b"ISA 2    :8,1")
    with pytest.raises(RunInputError, match="requires distributed kc"):
        parse_run_bytes(lumped.replace(b"Lumped kc:F", b"Lumped kc:T"), catg, storm)


def test_observed_design_refuses_unqualified_event_workflows(tmp_path: Path) -> None:
    run = parse_run_bytes(*((OBSERVED / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    project = tmp_path / "observed.json"
    write_project(project, Project("gauge", "explicit", EmbeddedRun(run)))
    outcome = run_engine_project(project)
    assert outcome.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in outcome.hydrographs) == ("print_1", "print_1_actual")
    with pytest.raises(BatchConfigError, match=r"Code-7\.1 observed DESIGN comparisons"):
        run_project_events(project, (ProjectEvent("generated"),))
    request = tmp_path / "unused-request.jsonl"
    ledger = tmp_path / "mc-ledger.jsonl"
    with pytest.raises(MCRunError, match=r"Code-7\.1 observed DESIGN comparisons"):
        execute_mc_request(project, request, ledger)
    assert not request.exists()
    assert not ledger.exists()


def test_observed_record_is_not_a_prescribed_inlet() -> None:
    par, catg, storm = ((OBSERVED / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    with pytest.raises(RorbFormatError, match="beyond the calculation horizon"):
        parse_design_stm(storm)
    with pytest.raises(RunInputError, match="observed hydrograph record"):
        parse_run_bytes(par, catg, storm.split(b"2,22,-99", 1)[0])


def test_file_backed_observed_design_import_and_reopen(tmp_path: Path) -> None:
    expected = parse_run_bytes(
        *((OBSERVED / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    ).model
    target = tmp_path / "observed.json"
    project = import_rorb_project(
        target,
        identifier="observed",
        rainfall_profile="legacy-rorb",
        parameters=OBSERVED / "model.par",
    )
    write_project(target, project)
    reopened = load_project(target)
    assert isinstance(reopened.project.model_source, LegacyRunFiles)
    assert reopened.run == expected
    result = run_engine_project(target)
    assert result.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in result.hydrographs) == ("print_1", "print_1_actual")
    assert result.hydrographs[1].discharge_m3_s[:5] == (0, 0, 0, 1, 3)


@pytest.mark.parametrize(
    "case",
    [
        "observe-fit",
        "observe-test",
        "observe-fit-holdout",
        "observe-test-holdout",
        "observe-roc-fit",
        "observe-roc-test",
    ],
)
def test_observed_fit_and_test_balance_full_observed_volume(tmp_path: Path, case: str) -> None:
    fixture = OBSERVED.with_name(case)
    parsed = parse_run_bytes(*((fixture / name).read_bytes() for name in ("model.par", "model.catg", "event.stm")))
    run = parsed.model
    assert run.storm.mode == ("FIT" if "fit" in case else "TEST")
    assert from_json(to_json(run)) == run
    assert parse_design_stm(serialize_design_stm(run.storm), observed=True).model == run.storm
    target = tmp_path / "observed.json"
    write_project(target, Project(case, "explicit", EmbeddedRun(run)))
    result = run_engine_project(target)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    assert tuple(series.print_id for series in result.hydrographs) == ("print_1", "print_1_actual")
    observed = run.storm.observed_hydrograph
    assert observed is not None
    loss = cast("dict[str, float]", result.python_diagnostics["observed_loss_fit"])
    field = "runoff_coefficient_stored" if run.parameters.loss_model == 2 else "continuing_loss_mm_h_stored"
    assert loss[field] != float(run.parameters.losses[0].continuing)
    if run.parameters.loss_model == 2:
        assert Decimal("0.265") <= Decimal(loss[field]) <= Decimal("0.275")
    assert loss["full_observed_volume_m3"] == 1800 * sum(observed.discharge_m3_s)
    source = RorbSource.read(fixture / "native.out")
    report = inspect_output(source).hydrographs
    assert report is not None
    assert len(report.rows) == 21
    stats = cast("dict[str, object]", result.python_diagnostics["observed_fit_statistics"])
    document = checked_canonical_report(source)
    for i, graph in enumerate(result.hydrographs):
        comparison = assess_printed_parity(
            graph.discharge_m3_s, [str(row.values[i]) for row in report.rows], dt_hours=0.5
        )
        assert comparison.within_print_budget
        assert comparison.predicted_peak_index == comparison.native_peak_index
        assert abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= (
            comparison.integral_rounding_bound_m3
        )
        fields = cast("dict[str, float]", stats["actual" if i else "calculated"])
        for family, name in (
            ("Peak discharge", "peak_m3_s"),
            ("Time to peak", "time_to_peak_hours"),
            ("Volume", "native_inclusive_volume_m3"),
            ("Time to centroid", "time_to_centroid_hours"),
        ):
            rows = [row for row in document.section("reported_scalars").rows if row["family"] == family]
            low, high = token_interval(str(rows[i]["token"]))
            assert low <= Fraction(fields[name]) <= high


@pytest.mark.parametrize(
    ("case", "local_distances", "site_members"),
    [
        ("isa-three", (5, 3, 10, 9), (("area_1", "area_2"), ("area_3",), ("area_4",))),
        ("isa-branch", (5, 3, 10, 6, 9), (("area_1", "area_2"), ("area_3", "area_4"), ("area_5",))),
    ],
)
def test_distributed_nonlinear_interstation_areas(
    tmp_path: Path,
    case: str,
    local_distances: tuple[int, ...],
    site_members: tuple[tuple[str, ...], ...],
) -> None:
    fixture = DUMMY.with_name(case)
    source = RorbSource.read(fixture / "native.out")
    document = checked_canonical_report(source)
    assert tuple(row["area"] for row in document.section("interstation_losses").rows) == (
        "Dummy Gauge",
        "Second Gauge",
        "Catchment outlet",
    )
    report = inspect_output(source).hydrographs
    assert report is not None
    assert len(report.rows) == 21
    run = parse_run_bytes(*((fixture / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    project = tmp_path / "distributed.json"
    write_project(project, Project(case, "explicit", EmbeddedRun(run)))
    result = run_engine_project(project)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    areas = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
    assert tuple(area["source_ids"] for area in areas) == site_members
    assert (
        tuple(distance for area in areas for distance in cast("tuple[float, ...]", area["local_source_distances_km"]))
        == local_distances
    )
    assert tuple(area["m"] for area in areas) == ("0.8", "0.9", "1")
    assert tuple(area["downstream_site_id"] for area in areas) == ("print_1", "print_2", "print_3")
    for i, graph in enumerate(result.hydrographs):
        for value, row in zip(graph.discharge_m3_s, report.rows, strict=True):
            lower, upper = token_interval(str(row.values[i]))
            assert lower <= Fraction(value) <= upper
        series = graph.discharge_m3_s
        metrics = {
            "Peak discharge": Fraction(max(series)),
            "Time to peak": Fraction(series.index(max(series)), 2),
            "Volume": 1800 * sum(map(Fraction, series)),
        }
        for metric, value in metrics.items():
            reported = [item for item in document.section("reported_scalars").rows if item["family"] == metric]
            assert len(reported) == 3
            lower, upper = token_interval(str(reported[i]["token"]))
            assert lower <= value <= upper


@pytest.mark.parametrize("mode", ["fit", "test"])
def test_multiple_observed_stations_fit_local_volume(tmp_path: Path, mode: str) -> None:
    fixture = OBSERVED.with_name(f"observe-two-stations-{mode}")
    parsed = parse_run_bytes(*((fixture / name).read_bytes() for name in ("model.par", "model.catg", "event.stm")))
    run = parsed.model
    assert run.storm.mode == mode.upper()
    assert tuple(site.label for site in run.storm.observations) == ("Upper observation", "Lower observation")
    assert from_json(to_json(run)) == run
    assert parse_design_stm(serialize_design_stm(run.storm), observed=True).model == run.storm
    assert run.interstation_boundaries == (2,)
    path = tmp_path / "observed_isa.json"
    project = import_rorb_project(
        path, identifier=f"observed-isa-{mode}", rainfall_profile="legacy-rorb", parameters=fixture / "model.par"
    )
    write_project(path, project)
    output = run_engine_project(path)
    assert output.status == "computed_unvalidated", output.diagnostics
    assert output.control_order == (1, 2, "7.1", 2, 5, "7.1")
    assert tuple(series.print_id for series in output.hydrographs) == (
        "print_1",
        "print_1_actual",
        "print_2",
        "print_2_actual",
    )
    assert output.python_diagnostics is not None
    areas = cast("tuple[dict[str, object], ...]", output.python_diagnostics["interstation_areas"])
    assert tuple(area["source_ids"] for area in areas) == (("area_1", "area_2"), ("area_3",))
    assert tuple(area["continuing_loss_mm_h_stored"] for area in areas) == pytest.approx(
        (25.446153846153845, 27.142857142857142)
    )
    raw = RorbSource.read(fixture / "native.out")
    report = inspect_output(raw).hydrographs
    assert report is not None
    assert len(report.rows) == 21
    scalars = checked_canonical_report(raw).section("reported_scalars").rows
    for i, series in enumerate(output.hydrographs):
        values = series.discharge_m3_s
        comparison = assess_printed_parity(values, [str(row.values[i]) for row in report.rows], dt_hours=0.5)
        assert comparison.within_print_budget
        assert comparison.predicted_peak_index == comparison.native_peak_index
        assert abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= (
            comparison.integral_rounding_bound_m3
        )
        for metric, value in (
            ("Peak discharge", max(values)),
            ("Time to peak", values.index(max(values)) / 2),
            ("Volume", sum(values) * 1800),
        ):
            native = [row for row in scalars if row["family"] == metric and row["ordinal"] in (1, 2)]
            lower, upper = token_interval(str(native[i]["token"]))
            assert lower <= Fraction(value) <= upper


def test_explicit_fit_routing_trial_batch_matches_native(tmp_path: Path) -> None:
    fixture = OBSERVED.with_name("observe-fit")
    path = tmp_path / "observed-fit.json"
    write_project(
        path,
        import_rorb_project(
            path, identifier="fit-trials", rainfall_profile="legacy-rorb", parameters=fixture / "model.par"
        ),
    )
    report = run_project_events(
        path,
        (
            ProjectEvent("trial-kc3"),
            ProjectEvent("change-rainfall", storm={"title": "changed"}),
            ProjectEvent("change-loss", losses={"initial_loss_mm": "3"}),
            ProjectEvent("trial-kc4", routing={"kc": "4"}),
        ),
    )
    base, rainfall, loss, trial = report.outcomes
    assert [event.event_id for event in report.outcomes] == ["trial-kc3", "change-rainfall", "change-loss", "trial-kc4"]
    assert rainfall.status == loss.status == "unsupported_feature"
    assert rainfall.diagnostics[0].code == loss.diagnostics[0].code == "observed_fit_trial_fields"
    assert base.status == trial.status == "computed_unvalidated"
    assert base.model_sha256 != trial.model_sha256
    assert base.project_sha256 == trial.project_sha256
    assert base.physical_time_hours == trial.physical_time_hours
    assert trial.hydrographs[1] == base.hydrographs[1]
    assert trial.hydrographs[0].print_id == "print_1"
    assert trial.hydrographs[1].print_id == "print_1_actual"
    assert trial.python_diagnostics is not None
    assert "observed_fit_statistics" in trial.python_diagnostics
    assert load_project(path).run.parameters.routing[0].kc == 3

    native = inspect_output(RorbSource.read(fixture / "native.out")).hydrographs
    assert native is not None
    base_q = [str(row.values[0]) for row in native.rows]
    trial_q = [
        "0.0000",
        "0.0000",
        "1.6479",
        "6.4145",
        "9.0356",
        "8.0506",
        "7.1172",
        "6.2689",
        "5.5067",
        "4.8274",
        "4.2256",
        "3.6945",
        "3.2275",
        "2.8178",
        "2.4588",
        "2.1449",
        "1.8705",
        "1.6309",
        "1.4217",
        "1.2393",
        "1.0801",
    ]
    for outcome, tokens in ((base, base_q), (trial, trial_q)):
        measured = assess_printed_parity(outcome.hydrographs[0].discharge_m3_s, tokens, dt_hours=0.5)
        assert measured.within_print_budget
        assert measured.predicted_peak_index == measured.native_peak_index
        assert abs(measured.predicted_integral_m3 - measured.native_integral_m3) <= measured.integral_rounding_bound_m3
    observed = assess_printed_parity(
        trial.hydrographs[1].discharge_m3_s, [str(row.values[1]) for row in native.rows], dt_hours=0.5
    )
    assert observed.within_print_budget


class NativeInterstationControls(TypedDict):
    catchment: str
    storm: str
    report_sha256: str
    series: dict[str, str]
    parameters: NotRequired[str]
    scalars: NotRequired[dict[str, tuple[str, str, str]]]
    native_clock: NotRequired[list[str]]


_ISA_CONTROLS = cast(
    "dict[str, NativeInterstationControls]",
    json.loads((Path(__file__).parent / "fixtures/cmd-interstation-controls.json").read_text(encoding="utf-8")),
)


def _interstation_control_model(native: NativeInterstationControls) -> RunModel:
    params = native.get("parameters")
    par = (DUMMY.with_name("isa-three") / "model.par").read_bytes() if params is None else params.encode()
    return parse_run_bytes(par, native["catchment"].encode(), native["storm"].encode()).model


def test_free_weir_interstation_intermediate_print_preserves_terminal_geometry(tmp_path: Path) -> None:
    par, catg, stm = ((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    source = catg.replace(b"\r\n", b"\n").replace(
        b"5,4,-99\n7\nOutlet\n",
        b"16\nStorage test\n3,98.5,1\n100,6,1.7,-99\n1,3\n99,1000\n100,6000\n110,56000,-99\n"
        b"7\nIntermediate\n5,4,-99\n7\nOutlet\n",
    )
    printed_run = parse_run_bytes(par, source, stm).model
    catchment = printed_run.catchment
    unprinted = replace(
        catchment,
        controls=catchment.controls[:-1],
        print_locations=catchment.print_locations[:-1],
        unprinted_outlet_node=12,
    )
    printed_path = tmp_path / "printed.json"
    unprinted_path = tmp_path / "unprinted.json"
    write_project(printed_path, Project("printed", "legacy-rorb", EmbeddedRun(printed_run)))
    write_project(
        unprinted_path, Project("unprinted", "legacy-rorb", EmbeddedRun(replace(printed_run, catchment=unprinted)))
    )

    printed = run_engine_project(printed_path)
    result = run_engine_project(unprinted_path)
    assert result.status == printed.status == "computed_unvalidated"
    assert result.hydrographs == printed.hydrographs[:-1]
    assert max(result.hydrographs[-1].discharge_m3_s) > 0
    assert result.python_diagnostics is not None
    assert printed.python_diagnostics is not None
    assert result.python_diagnostics["unprinted_outlet_m3_s"] == printed.hydrographs[-1].discharge_m3_s
    areas = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
    printed_areas = cast("tuple[dict[str, object], ...]", printed.python_diagnostics["interstation_areas"])
    assert [area["local_mean_distance_km"] for area in areas] == [3.75, 10.0]
    assert [area["downstream_site_id"] for area in areas] == ["print_1", None]
    assert [area["downstream_site_id"] for area in printed_areas] == ["print_1", "print_3"]
    assert areas[-1]["reach_ids"] == ("reach_3", "reach_4")


def test_ordered_event_losses_retain_existing_interstation_identities(tmp_path: Path) -> None:
    model = parse_run_bytes(*((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    path = tmp_path / "by-isa.json"
    write_project(path, Project("isa-losses", "legacy-rorb", EmbeddedRun(model)))
    losses = [{"isa": 1, "initial_loss_mm": "0"}, {"isa": 2, "initial_loss_mm": "100"}]
    result = run_project_events(
        path,
        (
            ProjectEvent("base"),
            ProjectEvent("ordered", losses={"by_isa": losses}),
            ProjectEvent("reordered", losses={"by_isa": losses[::-1]}),
        ),
    )
    base, ordered, reordered = result.outcomes
    assert ordered.status == base.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in ordered.hydrographs) == tuple(graph.print_id for graph in base.hydrographs)
    assert ordered.hydrographs != base.hydrographs
    assert reordered.status == "invalid_input"
    assert reordered.diagnostics[0].code == "loss_isa"
    assert losses == [{"isa": 1, "initial_loss_mm": "0"}, {"isa": 2, "initial_loss_mm": "100"}]


def test_distributed_design_routes_relative_weights_without_changing_the_pattern(tmp_path: Path) -> None:
    model = parse_run_bytes(*((DUMMY / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    path = tmp_path / "relative-isa.json"
    write_project(path, Project("relative-isa", "legacy-rorb", EmbeddedRun(model)))
    doubled = [str(2 * weight) for weight in model.storm.percentages]
    report = run_project_events(
        path,
        (
            ProjectEvent("original"),
            ProjectEvent("relative", storm={"percentages": doubled, "pattern_basis": "relative_weights"}),
            ProjectEvent("invalid-percent", storm={"percentages": doubled}),
        ),
    )
    original, relative, invalid_percent = report.outcomes
    assert relative.status == original.status == "computed_unvalidated"
    assert relative.hydrographs == original.hydrographs
    assert relative.physical_time_hours == original.physical_time_hours
    assert relative.control_order == original.control_order
    assert invalid_percent.status == "invalid_input"
    assert "percentages must total 100" in invalid_percent.diagnostics[0].message


@pytest.mark.parametrize("case", tuple(_ISA_CONTROLS))
def test_interstation_control_combinations(tmp_path: Path, case: str) -> None:
    native = _ISA_CONTROLS[case]
    model = _interstation_control_model(native)
    path = tmp_path / "isa-controls.json"
    write_project(path, Project(case, "explicit", EmbeddedRun(model)))
    result = run_engine_project(path)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert tuple(map(Decimal, result.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(21))
    if (clock := native.get("native_clock")) is not None:
        assert tuple(map(Decimal, result.physical_time_hours)) == tuple(Decimal(raw) - Decimal("0.5") for raw in clock)
    actual = {flow.print_id: flow.discharge_m3_s for flow in result.hydrographs}
    actual.update((flow.series_id, flow.flow_m3_s) for flow in result.diagnostic_flows)
    assert actual.keys() == native["series"].keys()
    for name, expected in native["series"].items():
        comparison = assess_printed_parity(actual[name], expected.split(), dt_hours=0.5)
        assert comparison.within_print_budget, (case, name, comparison)
        assert comparison.predicted_peak_index == comparison.native_peak_index
        assert abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= (
            comparison.integral_rounding_bound_m3
        )
        if (scalars := native.get("scalars", {}).get(name)) is not None:
            peak, elapsed, volume = scalars
            bounds = token_interval(peak), token_interval(volume)
            values = max(actual[name]), 1800 * sum(actual[name])
            assert Decimal(comparison.predicted_peak_index) / 2 == Decimal(elapsed)
            for value, (lower, upper) in zip(values, bounds, strict=True):
                assert lower <= Fraction(value) <= upper


@pytest.mark.parametrize(
    "case",
    [
        "isa-mixed-reaches",
        "isa-mixed-reaches-linear-holdout",
        "isa-terminal-storage",
        "isa-branch",
        "isa-cross-boundary-inflow",
        "translated-branch-dummy",
    ],
)
def test_compiled_interstation_control_combinations(tmp_path: Path, case: str) -> None:
    pytest.importorskip("numba")
    if case in ("isa-branch", "translated-branch-dummy"):
        fixture = DUMMY.with_name(case)
        par, catchment, storm = ((fixture / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
        run = parse_run_bytes(par, catchment, storm).model
    else:
        run = _interstation_control_model(_ISA_CONTROLS[case])
    path = tmp_path / f"{case}.json"
    write_project(path, Project(case, "explicit", EmbeddedRun(run)))
    reference = run_engine_project(path, detailed_cmd_diagnostics=False)
    compiled = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert reference.status == compiled.status == "computed_unvalidated", compiled.diagnostics
    assert compiled.effective_inputs["cmd_implementation"] == "numba"
    assert compiled.hydrographs == reference.hydrographs
    assert compiled.physical_time_hours == reference.physical_time_hours
    assert compiled.diagnostic_flows == reference.diagnostic_flows
    if case == "translated-branch-dummy":
        _assert_translated_branch_hydrographs(DUMMY.with_name(case), compiled.hydrographs, compiled.physical_time_hours)


@pytest.mark.parametrize(
    ("variant", "source_members", "reach_members", "local_means", "continuing_losses", "gauge_sites"),
    [
        (
            "dummy",
            ((2, 3), (1, 4)),
            ((3, 4), (1, 2, 5)),
            (43 / 12, 111 / 14),
            (1, 4),
            (2, 3),
        ),
        (
            "observed",
            ((1,), (2, 3), (4,)),
            ((1,), (3, 4), (2, 5)),
            (2, 43 / 12, 6),
            (11.2, 24.876923, 50.909091),
            (1, 2, 3),
        ),
    ],
)
def test_translated_branch_gauging_matches_cmd(
    tmp_path: Path,
    variant: str,
    source_members: tuple[tuple[int, ...], ...],
    reach_members: tuple[tuple[int, ...], ...],
    local_means: tuple[float, ...],
    continuing_losses: tuple[float, ...],
    gauge_sites: tuple[int, ...],
) -> None:
    fixture = OBSERVED.with_name(f"translated-branch-{variant}")
    path = tmp_path / "translated.json"
    project = import_rorb_project(
        path, identifier=variant, rainfall_profile="legacy-rorb", parameters=fixture / "model.par"
    )
    write_project(path, project)
    result = run_engine_project(path, cmd_implementation="reference")
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.effective_selection.engine == "python-cmd"
    assert result.python_diagnostics is not None
    areas = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
    assert tuple(area["downstream_site_id"] for area in areas) == tuple(f"print_{site}" for site in gauge_sites)
    assert tuple(area["source_ids"] for area in areas) == tuple(
        tuple(f"area_{source}" for source in members) for members in source_members
    )
    assert tuple(area["reach_ids"] for area in areas) == tuple(
        tuple(f"reach_{reach}" for reach in members) for members in reach_members
    )
    assert tuple(area["local_mean_distance_km"] for area in areas) == pytest.approx(local_means)
    assert tuple(area["continuing_loss_mm_h_stored"] for area in areas) == pytest.approx(continuing_losses)
    _assert_translated_branch_hydrographs(fixture, result.hydrographs, result.physical_time_hours)


def _assert_translated_branch_hydrographs(
    fixture: Path, graphs: tuple[EngineHydrograph, ...], elapsed_hours: tuple[str, ...]
) -> None:
    source = RorbSource.read(fixture / "native.out")
    document = checked_canonical_report(source)
    table = document.section("hydrographs_1")
    sites = bind_output_site_columns(document)
    summaries = document.section("reported_scalars").rows
    assert tuple(Decimal(time) for time in elapsed_hours) == tuple(Decimal(i) / 2 for i in range(21))
    assert tuple((row["Inc"], table.source_decimal(i, "Time")) for i, row in enumerate(table.rows)) == tuple(
        (i + 1, Decimal(i + 1) / 2) for i in range(21)
    )
    for i, (graph, site) in enumerate(zip(graphs, sites, strict=True)):
        assert site.physical_name in (graph.label, f"Gauging station at: {graph.label}")
        values = graph.discharge_m3_s
        comparison = assess_printed_parity(values, [row[site.column] for row in table.source_tokens], dt_hours=0.5)
        assert comparison.within_print_budget
        assert comparison.matching_samples == len(table.rows)
        assert comparison.predicted_peak_index == comparison.native_peak_index
        assert abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= (
            comparison.integral_rounding_bound_m3
        )
        for family, value in (
            ("Peak discharge", max(values)),
            ("Time to peak", values.index(max(values)) / 2),
            ("Volume", sum(values) * 1800),
        ):
            native = [row for row in summaries if row["family"] == family and row["ordinal"] in (1, 2)]
            low, high = token_interval(str(native[i]["token"]))
            assert low <= Fraction(value) <= high


def test_lumped_direct_observed_design_matches_cmd(tmp_path: Path) -> None:
    fixture = OBSERVED.with_name("translated-branch-direct-observed")
    target = tmp_path / "direct-observed.json"
    project = import_rorb_project(
        target, identifier="direct-observed", rainfall_profile="legacy-rorb", parameters=fixture / "model.par"
    )
    write_project(target, project)
    result = run_engine_project(target)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    areas = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
    assert tuple(area["source_ids"] for area in areas) == (("area_1",), ("area_2", "area_3"), ("area_4",))
    assert tuple(area["initial_loss_mm"] for area in areas) == ("2", "0", "0")
    assert tuple(area["continuing_loss_mm_h_stored"] for area in areas) == (1.0, 0.0, 0.0)
    _assert_translated_branch_hydrographs(fixture, result.hydrographs, result.physical_time_hours)

    native = run_engine_project(target, selection=EngineSelection.for_engine("rorb-cmd"))
    assert native.status == "unavailable_engine"
    assert native.diagnostics[0].code == "native_config_required"


def test_distributed_direct_design_preserves_local_parameters_and_observed_sites(tmp_path: Path) -> None:
    fixture = OBSERVED.with_name("translated-branch-direct-observed")
    model = parse_run_bytes(
        (fixture / "model.par").read_bytes(),
        (OBSERVED.with_name("translated-branch-observed") / "model.catg").read_bytes(),
        (fixture / "event.stm").read_bytes(),
    ).model
    template = model.parameters
    parameters = replace(
        template,
        lumped_kc=False,
        num_isa=3,
        routing=tuple(replace(template.routing[0], isa=isa, kc=Decimal(isa + 1)) for isa in (1, 2, 3)),
        losses=tuple(replace(template.losses[0], isa=isa, initial_loss_mm=Decimal(isa)) for isa in (1, 2, 3)),
    )
    model = replace(model, parameters=parameters)
    assert tuple(model.catchment.controls[i].code for i in model.interstation_boundaries) == ("7.1", "7.1")
    target = tmp_path / "distributed.json"
    write_project(target, Project("distributed-direct", "legacy-rorb", EmbeddedRun(model)))
    result = run_engine_project(target)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    areas = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
    assert tuple(area["kc"] for area in areas) == ("2", "3", "4")
    assert tuple(area["initial_loss_mm"] for area in areas) == ("1", "2", "3")
    assert tuple(graph.print_id for graph in result.hydrographs) == (
        "print_1",
        "print_1_actual",
        "print_2",
        "print_2_actual",
        "print_3",
        "print_3_actual",
    )


def test_direct_fit_retains_fixed_losses_and_observed_input_past_run_grid(tmp_path: Path) -> None:
    supplied = (
        b"Authored direct FIT\nFIT\n1,8,1,1,0,-99\n0,2\nRainfall station\n"
        b"10\t35\n-99\n1,10,-99\nObserved Outlet\n0\t0\t0\t0\t0\t0\t0\t0\t2\t3\t-99\n"
    )
    run = parse_run_bytes((OBSERVED / "model.par").read_bytes(), (OBSERVED / "model.catg").read_bytes(), supplied).model
    assert run.storm.mode == "FIT"
    assert run.storm.interval_depths_mm == (Decimal(10), Decimal(35))
    assert run.storm.observations[0].finish_increment == 10
    target = tmp_path / "fixed-fit.json"
    write_project(target, Project("fixed-direct-fit", "legacy-rorb", EmbeddedRun(run)))
    result = run_engine_project(target)
    assert result.status == "computed_unvalidated", result.diagnostics
    calculated, actual = result.hydrographs
    assert len(calculated.discharge_m3_s) == len(actual.discharge_m3_s) == 9
    assert max(calculated.discharge_m3_s) > 0
    assert actual.discharge_m3_s == (0.0,) * 9

    dry = replace(
        run.storm,
        interval_depths_mm=(Decimal(0), Decimal(0)),
        observed_hydrograph=replace(
            run.storm.observations[0], discharge_m3_s=(Decimal(1), *run.storm.observations[0].discharge_m3_s[1:])
        ),
    )
    dry_target = tmp_path / "dry-direct-fit.json"
    write_project(dry_target, Project("dry-fixed-fit", "legacy-rorb", EmbeddedRun(replace(run, storm=dry))))
    dry_result = run_engine_project(dry_target)
    assert dry_result.status == "computed_unvalidated", dry_result.diagnostics
    assert dry_result.python_diagnostics is not None
    stats = cast("dict[str, dict[str, object]]", dry_result.python_diagnostics["observed_fit_statistics"])
    assert stats["actual"]["centroid_lag_hours"] is None


@pytest.mark.parametrize("variant", ["dummy", "observed"])
def test_translated_branch_gauging_refuses_unqualified_shift(variant: str) -> None:
    fixture = OBSERVED.with_name(f"translated-branch-{variant}")
    par, catg, storm = ((fixture / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))
    assert b"8,2,-99" in catg
    with pytest.raises(RunInputError, match=r"Code 7\.2 requires"):
        parse_run_bytes(par, catg.replace(b"8,2,-99", b"8,3,-99"), storm)


@pytest.mark.parametrize("control", ["19,0,1,1,0,-99", "19,0,3,1,0,-99", "19,0,2,0,0,-99", "9,0,2,1,0,-99"])
def test_interstation_refuses_other_distributed_transfers(control: str) -> None:
    native = _ISA_CONTROLS["isa-cross-boundary-inflow"]
    catchment = native["catchment"].replace("19,0,2,1,0,-99", control)
    parameters = native.get("parameters")
    assert parameters is not None
    with pytest.raises(RunInputError, match="concentrated channel flows"):
        parse_run_bytes(parameters.encode(), catchment.encode(), native["storm"].encode())


@pytest.mark.parametrize("variant", ["dummy", "observed"])
def test_engineering_translated_gauges_follow_the_cmd_grid(tmp_path: Path, variant: str) -> None:
    fixture = OBSERVED.with_name(f"translated-branch-{variant}")
    path = tmp_path / "engineering.json"
    write_project(
        path,
        import_rorb_project(path, identifier=variant, rainfall_profile="legacy-rorb", parameters=fixture / "model.par"),
    )
    engineering = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    cmd = run_engine_project(path, selection=EngineSelection.for_engine("python-cmd"))
    assert engineering.status == cmd.status == "computed_unvalidated"
    assert engineering.effective_selection.engine == "python"
    assert engineering.physical_time_hours == cmd.physical_time_hours
    for candidate, reference in zip(engineering.hydrographs, cmd.hydrographs, strict=True):
        assert (candidate.print_id, candidate.label) == (reference.print_id, reference.label)
        metrics = assess_cmd_deviation(candidate.discharge_m3_s, reference.discharge_m3_s, timestep_hours=0.5)
        assert metrics.peak_index_offset == 0
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak is not None
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak < 1.0


def test_independent_cross_boundary_inflow_once_per_reach(tmp_path: Path) -> None:
    model = _interstation_control_model(_ISA_CONTROLS["isa-cross-boundary-inflow"])
    prepared = prepare_run_model(model)
    assert tuple(area.source_ids for area in prepared.catchment.interstation) == ((1, 2), (3,))
    assert tuple(area.reach_ids for area in prepared.catchment.interstation) == ((1, 2), (3, 4))
    coefficients = (2 * 2 / 3.75, 2 * (3 / (3 * 0.15**0.25)) / 3.75, 8 * 6 / 10, 8 * 4 / (9 * math.sqrt(0.2)) / 10)
    exponents = (0.8, 0.8, 0.9, 0.9)
    assert prepared.reach_coefficients == pytest.approx(coefficients)
    assert prepared.reach_exponents == exponents
    result = run_model(model, prepared=prepared)
    assert result == run_model(model)
    sources = result.numerical.source_hydrographs_m3_s
    # Distinct interstation losses are applied only to each original local rainfall source.
    expected_source_bins = ((1.5, 11.5, 15.5, 7.5), (2.5, 14.5, 19.5, 9.5), (0.0, 12.0, 24.0, 11.0))
    for flow, bins, area_km2 in zip(sources, expected_source_bins, (3, 5, 7), strict=True):
        expected = (0.0, *(depth * area_km2 / 1.8 for depth in bins), *((0.0,) * 16))
        assert flow == pytest.approx(expected)
    # A 3 km and a 6 km reach share the prescribed flow by physical length,
    # with half of each share before routing and half afterwards. The first
    # reach is unlined, but its share uses length, not hydraulic delay.
    external = (0.0, 0.0, 0.0, 2.0, 1.0, *((0.0,) * 16))
    first_half = tuple(q / 6 for q in external)
    second_half = tuple(q / 3 for q in external)

    def route(flow: tuple[float, ...], reach: int) -> tuple[float, ...]:
        return route_reach(
            flow,
            coefficient_k=coefficients[reach],
            exponent_m=exponents[reach],
            time_step_hours=0.5,
            recession_floor=True,
        )

    first = route(sources[0], 0)
    second_in = tuple(q + local + transfer for q, local, transfer in zip(first, sources[1], first_half, strict=True))
    gauge = tuple(q + transfer for q, transfer in zip(route(second_in, 1), first_half, strict=True))
    third_in = tuple(q + local + transfer for q, local, transfer in zip(gauge, sources[2], second_half, strict=True))
    third = tuple(q + transfer for q, transfer in zip(route(third_in, 2), second_half, strict=True))
    assert result.numerical.outlets_m3_s[0] == pytest.approx(gauge)
    assert result.numerical.outlets_m3_s[1] == pytest.approx(route(third, 3))
    path = tmp_path / "cross-boundary-transfer.json"
    write_project(path, Project("cross-boundary", "explicit", EmbeddedRun(model)))
    actual = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    reference = run_engine_project(path)
    assert actual.status == reference.status == "computed_unvalidated", actual.diagnostics
    assert actual.physical_time_hours == reference.physical_time_hours
    assert tuple(flow.series_id for flow in actual.diagnostic_flows) == tuple(
        flow.series_id for flow in reference.diagnostic_flows
    )
    downstream_a, transfer_a, downstream_b, transfer_b = (flow.flow_m3_s for flow in actual.diagnostic_flows)
    assert downstream_a == pytest.approx(gauge)
    assert downstream_b == pytest.approx(third)
    assert transfer_a == pytest.approx(tuple(q / 3 for q in external))
    assert transfer_b == pytest.approx(tuple(q * 2 / 3 for q in external))
    assert tuple(a + b for a, b in zip(transfer_a, transfer_b, strict=True)) == pytest.approx(external)


@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_conservative_cross_isa_inflows_actual_volumes_and_sites(profile: str, tmp_path: Path) -> None:
    model = _interstation_control_model(_ISA_CONTROLS["isa-cross-boundary-inflow"])
    path = tmp_path / "cross-boundary-conservative-transfer.json"
    write_project(path, Project("cross-boundary", "explicit", EmbeddedRun(model)))
    selection = EngineSelection.for_engine("python", profile)
    output = run_engine_project(path, selection=selection)
    reference = run_engine_project(path)
    assert output.status == reference.status == "computed_unvalidated"
    assert output.physical_time_hours == reference.physical_time_hours
    assert output.control_order == reference.control_order
    assert tuple((g.print_id, g.label) for g in output.hydrographs) == tuple(
        (g.print_id, g.label) for g in reference.hydrographs
    )
    assert tuple((g.series_id, g.reach_id) for g in output.diagnostic_flows) == tuple(
        (g.series_id, g.reach_id) for g in reference.diagnostic_flows
    )
    actual = run_conservative_model(
        model, routing_substeps=selection.conservative_substeps, adaptive=selection.adaptive_routing
    )
    numerical = actual.numerical
    assert isinstance(numerical, ConservativeStormResult)
    balances = numerical.channel_transfer_balances
    assert tuple(math.fsum(b.transfer_volume_m3) for b in balances) == pytest.approx((900, 900, 1800, 1800))
    assert math.fsum(v for b in balances for v in b.transfer_volume_m3) == pytest.approx(5400)
    if selection.adaptive_routing:
        pytest.importorskip("numba")
        compiled = run_engine_project(path, selection=selection, reach_implementation="numba")
        assert compiled.status == output.status
        assert compiled.hydrographs == output.hydrographs
        assert compiled.physical_time_hours == output.physical_time_hours
        assert compiled.diagnostic_flows == output.diagnostic_flows
        assert compiled.python_diagnostics == output.python_diagnostics
