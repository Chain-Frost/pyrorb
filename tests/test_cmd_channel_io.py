"""Matched wet CMD 6.44 observations for #343 and the source boundary."""

import csv
import io
import json
import math
import pickle
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import Literal, TypedDict, cast

import pytest

from pyrorb import calibration, calibration_diagnostics, multi_event, multi_site
from pyrorb._cmd644.models import DischargeTable
from pyrorb._cmd644.precision import UnsupportedNumericPath
from pyrorb._cmd644.routing import interpolate_channel_io
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.cmd_engine import run_cmd_model
from pyrorb.engine_execution import run_cli, run_engine_project
from pyrorb.engine_types import (
    CONSERVATIVE_ADAPTIVE_PROFILE,
    CONSERVATIVE_ADAPTIVE_V2_PROFILE,
    CONSERVATIVE_THETA_PROFILE,
    EngineDiagnosticFlow,
    EngineOutcome,
    EngineSelection,
)
from pyrorb.integration import RunResult, parse_run_bytes, prepare_run_model, run_conservative_model, run_model
from pyrorb.mcp_results import summarize_result_file
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_batch import (
    BatchConfigError,
    PreparedProjectEvent,
    ProjectEvent,
    prepare_project_events,
    resolve_effective_model,
    run_project_events,
)
from pyrorb.project_batch import (
    main as batch_main,
)
from pyrorb.project_json import EmbeddedRun, Project, import_rorb_project, load_project, write_project
from pyrorb.reach_routing import RoutingNumericalError
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import ChannelIOFormula, RunModel, from_json, to_json
from pyrorb.single_storm import (
    Catchment,
    ChannelTransferDiagnostic,
    ConservativeStormResult,
    Control,
    Losses,
    PreparedCatchment,
    Storm,
    calculate_prepared_storm,
    prepare_catchment,
)


class NativeCase(TypedDict):
    inputs: dict[str, str]
    sha256: dict[str, str]
    report_sha256: str
    sites: list[str]
    rows: list[str]
    scalars: dict[str, list[str]]


def _native_data(method: str) -> dict[str, NativeCase]:
    fixture = Path(__file__).parent / "fixtures" / f"cmd-channel-io-{method}.json"
    return cast("dict[str, NativeCase]", json.loads(fixture.read_text(encoding="utf-8")))


NATIVE = _native_data("prescribed") | _native_data("formula") | _native_data("table")


def _original(case: NativeCase, filename: str) -> bytes:
    data = case["inputs"][filename].encode("ascii")
    assert sha256(data).hexdigest() == case["sha256"][filename]
    return data


def _run_native_case(case_id: str, case: NativeCase, tmp_path: Path) -> EngineOutcome:
    names = ("run.par", "catchment.catg", "storm.stm")
    for name in names:
        (tmp_path / name).write_bytes(_original(case, name))
    project_file = tmp_path / "project.json"
    project = import_rorb_project(
        project_file, identifier=case_id, rainfall_profile="legacy-rorb", parameters=tmp_path / names[0]
    )
    write_project(project_file, project)
    return run_engine_project(project_file)


def _assert_native_series(output: EngineOutcome, case: NativeCase, series: list[tuple[float, ...]]) -> None:
    rows = [row.split() for row in case["rows"]]
    assert tuple(Decimal(value) for value in output.physical_time_hours) == tuple(
        Decimal(time) - Decimal("0.25") for _, time, *_ in rows
    )
    assert [int(row[0]) for row in rows] == list(range(1, 18))
    for index, values in enumerate(series):
        tokens = [row[index + 2] for row in rows]
        parity = assess_printed_parity(values, tokens, dt_hours=0.25)
        assert parity.within_print_budget
        assert parity.predicted_peak_index == parity.native_peak_index
        assert abs(parity.predicted_integral_m3 - parity.native_integral_m3) <= parity.integral_rounding_bound_m3
        peak = case["scalars"]["Peak discharge"][index]
        assert assess_printed_parity((max(values),), (peak,), dt_hours=0.25).within_print_budget
        assert Decimal(case["scalars"]["Time to peak"][index]) == Decimal(parity.native_peak_index) / 4
        inclusive_volume = math.fsum(values) * 900
        volume = case["scalars"]["Volume"][index]
        assert assess_printed_parity((inclusive_volume,), (volume,), dt_hours=0.25).within_print_budget


@pytest.mark.parametrize("case_id", tuple(NATIVE))
def test_concentrated_flow_full_native_hydrographs(case_id: str, tmp_path: Path) -> None:
    case = NATIVE[case_id]
    output = _run_native_case(case_id, case, tmp_path)
    assert output.status == "computed_unvalidated"
    assert output.hydrographs[0].label == "Outlet"
    assert output.control_order == (1, 9 if case_id == "silent-9" else 19, 5, 7)
    series = [item.flow_m3_s for item in output.diagnostic_flows] + [output.hydrographs[0].discharge_m3_s]
    if case_id != "silent-9":
        assert [item.quantity_kind for item in output.diagnostic_flows] == [
            "channel_io_downstream_flow",
            "channel_io_transfer_flow",
        ]
        assert [item.control_index_one_based for item in output.diagnostic_flows] == [2, 2]
    _assert_native_series(output, case, series)
    if case_id == "excess-out":
        downstream, actual, _ = series
        assert downstream[3] == 0
        assert actual[3] == pytest.approx(3.9703, abs=0.00005)
        assert actual[3] < 200


def test_prescribed_flow_source_round_trip() -> None:
    case = NATIVE["inflow"]
    parsed = parse_run_bytes(
        _original(case, "run.par"), _original(case, "catchment.catg"), _original(case, "storm.stm")
    )
    assert original_bytes(parsed.catchment) == _original(case, "catchment.catg")
    assert original_bytes(parsed.storm) == _original(case, "storm.stm")
    assert from_json(to_json(parsed.model)) == parsed.model
    assert parse_design_stm(serialize_design_stm(parsed.model.storm)).model == parsed.model.storm
    item = parsed.model.storm.prescribed_hydrographs[0]
    assert (item.label, item.start_increment, item.finish_increment) == ("External", 2, 5)


@pytest.mark.parametrize(("old", "new"), [(b"2,5,-99", b"2,6,-99"), (b"0,2,1,0,-99", b"0,-2,1,0,-99")])
def test_invalid_prescribed_input(old: bytes, new: bytes) -> None:
    native_input = _original(NATIVE["inflow"], "storm.stm")
    with pytest.raises(RorbFormatError):
        parse_design_stm(native_input.replace(old, new))


@pytest.mark.parametrize("case_id", tuple(_native_data("prescribed") | _native_data("formula")))
def test_engineering_concentrated_flow(case_id: str, tmp_path: Path) -> None:
    case = NATIVE[case_id]
    prescribed_case = case_id in _native_data("prescribed")
    reference = _run_native_case(case_id, case, tmp_path)
    project_file = tmp_path / "project.json"
    actual = run_engine_project(project_file, selection=EngineSelection.for_engine("python"))
    assert actual.status == reference.status == "computed_unvalidated"
    assert actual.physical_time_hours == reference.physical_time_hours
    assert actual.control_order == reference.control_order
    assert tuple(item.print_id for item in actual.hydrographs) == tuple(item.print_id for item in reference.hydrographs)
    assert tuple(item.series_id for item in actual.diagnostic_flows) == tuple(
        item.series_id for item in reference.diagnostic_flows
    )
    for actual_values, reference_values in zip(
        [item.flow_m3_s for item in actual.diagnostic_flows] + [item.discharge_m3_s for item in actual.hydrographs],
        [item.flow_m3_s for item in reference.diagnostic_flows]
        + [item.discharge_m3_s for item in reference.hydrographs],
        strict=True,
    ):
        # Regression guard on the already supported secondary proxy cases.
        # These are not scientific acceptance bounds or native-print budgets.
        metrics = assess_cmd_deviation(actual_values, reference_values, timestep_hours=0.25)
        assert metrics.sample_count == 17
        assert metrics.peak_index_offset == 0
        assert metrics.peak_difference_pct is not None
        assert abs(metrics.peak_difference_pct) < (0.3 if prescribed_case else 0.84)
        assert metrics.volume_difference_pct is not None
        assert abs(metrics.volume_difference_pct) < (0.25 if prescribed_case else 0.47)
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak is not None
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak < (0.3 if prescribed_case else 0.84)
        assert metrics.rms_ordinate_difference_pct_cmd_peak is not None
        assert metrics.rms_ordinate_difference_pct_cmd_peak < (0.08 if prescribed_case else 0.30)

    model = parse_run_bytes(
        _original(case, "run.par"), _original(case, "catchment.catg"), _original(case, "storm.stm")
    ).model
    fresh = run_model(model)
    prepared = prepare_run_model(model)
    assert run_model(model, prepared=prepared) == fresh
    if model.storm.prescribed_hydrographs:
        _assert_event_local_prescribed(model, prepared, fresh)
    (record,) = fresh.numerical.channel_transfers
    if model.storm.prescribed_hydrographs:
        prescribed = model.storm.prescribed_hydrographs[0]
        expected = (0.0,) * prescribed.start_increment + tuple(map(float, prescribed.discharge_m3_s))
        expected += (0.0,) * (17 - len(expected))
    else:
        formula = model.catchment.controls[1].channel_io_formula
        assert formula is not None
        a, b, c, d = map(float, (formula.a, formula.b, formula.c, formula.d))
        expected = tuple(a + c * max(q - b, 0.0) ** d for q in record.upstream)
    assert record.requested == expected
    _assert_channel_balance(case_id, record, model.catchment.controls[1].channel_io_type)


def _assert_event_local_prescribed(model: RunModel, prepared: PreparedCatchment, fresh: RunResult) -> None:
    zero_transfer = replace(
        model.storm.prescribed_hydrographs[0],
        discharge_m3_s=(Decimal(0),) * len(model.storm.prescribed_hydrographs[0].discharge_m3_s),
    )
    edited = replace(model, storm=replace(model.storm, prescribed_hydrographs=(zero_transfer,)))
    zero_result = run_model(edited, prepared=prepared)
    assert zero_result == run_model(edited)
    assert zero_result.numerical.channel_transfers[0].transfer == (0.0,) * 17
    assert run_model(model, prepared=prepared) == fresh


def _assert_channel_balance(case_id: str, record: ChannelTransferDiagnostic, direction: int | None) -> None:
    assert record.control_index_one_based == 2
    assert record.inflow_to_channel == (direction == 1)
    for upstream, requested, downstream, transfer in zip(
        record.upstream, record.requested, record.downstream, record.transfer, strict=True
    ):
        assert transfer == (requested if record.inflow_to_channel else min(upstream, requested))
        assert downstream == (upstream + transfer if record.inflow_to_channel else upstream - transfer)
        assert downstream >= 0

    sign = 1 if record.inflow_to_channel else -1
    assert _physical_volume(record.downstream) == pytest.approx(
        _physical_volume(record.upstream) + sign * _physical_volume(record.transfer), rel=1e-14
    )
    if case_id == "excess-out":
        assert record.downstream[3] == 0
        assert record.transfer[3] == record.upstream[3] < 200
    if case_id == "zero-clock":
        assert record.transfer[0] == 1
        # Physical horizon volume does not include a fictitious interval before t=0.
        assert _physical_volume(record.transfer) == 4050
        assert math.fsum(record.transfer) * 900 == 4500


@pytest.mark.parametrize("name", ["inflow", "formula"])
def test_channel_io_profile_and_generated_event_boundaries(tmp_path: Path, name: str) -> None:
    _run_native_case(name, NATIVE[name], tmp_path)
    project_file = tmp_path / "project.json"
    for profile in (CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE):
        output = run_engine_project(project_file, selection=EngineSelection.for_engine("python", profile))
        assert output.status == "computed_unvalidated", output.diagnostics
        assert output.python_diagnostics is not None
        assert "channel_transfer_balances" in output.python_diagnostics
    assert run_engine_project(project_file, cmd_implementation="numba").status == "unsupported_feature"
    for profile in ("engineering-v1", CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE):
        with pytest.raises(BatchConfigError, match="individual supplied storm"):
            prepare_project_events(project_file, selection=EngineSelection.for_engine("python", profile))


@pytest.mark.parametrize("case_id", tuple(_native_data("table")))
def test_engineering_tabulated_exchange(case_id: str, tmp_path: Path) -> None:
    case = NATIVE[case_id]
    reference = _run_native_case(case_id, case, tmp_path)
    actual = run_engine_project(tmp_path / "project.json", selection=EngineSelection.for_engine("python"))
    _assert_engineering_site_alignment(actual, reference)
    model = _parsed_transfer_case(case)
    fresh = run_model(model)
    assert run_model(model, prepared=prepare_run_model(model)) == fresh
    (record,) = fresh.numerical.channel_transfers
    # Exact interpolation of the immutable fixture's three pairs; low flows
    # have zero transfer, endpoints are inclusive, and no extrapolation.
    assert record.requested == pytest.approx(
        tuple(0 if q <= 2 else (q - 2) / 2 if q <= 4 else 1 + (q - 4) * 49 / 36 for q in record.upstream)
    )
    assert max(record.upstream) <= 40
    _assert_channel_balance(case_id, record, model.catchment.controls[1].channel_io_type)


def _parsed_transfer_case(case: NativeCase) -> RunModel:
    return parse_run_bytes(
        _original(case, "run.par"), _original(case, "catchment.catg"), _original(case, "storm.stm")
    ).model


def _assert_engineering_site_alignment(actual: EngineOutcome, reference: EngineOutcome) -> None:
    """Physical grids and site identities must agree before the CMD comparison."""
    assert actual.status == reference.status == "computed_unvalidated", actual.diagnostics
    assert actual.physical_time_hours == reference.physical_time_hours
    assert actual.control_order == reference.control_order
    assert tuple((g.print_id, g.label) for g in actual.hydrographs) == tuple(
        (g.print_id, g.label) for g in reference.hydrographs
    )
    assert tuple(_flow_identity(f) for f in actual.diagnostic_flows) == tuple(
        _flow_identity(f) for f in reference.diagnostic_flows
    )
    for values in [g.discharge_m3_s for g in actual.hydrographs] + [f.flow_m3_s for f in actual.diagnostic_flows]:
        assert len(values) == len(actual.physical_time_hours)
        assert all(math.isfinite(q) and q >= 0 for q in values)


def _flow_identity(flow: EngineDiagnosticFlow) -> tuple[str, str, int, str | None]:
    return (flow.series_id, flow.quantity_kind, flow.control_index_one_based, flow.reach_id)


def test_engineering_table_above_maximum_refuses(tmp_path: Path) -> None:
    case = NATIVE["table-valid-in"]
    model = parse_run_bytes(
        _original(case, "run.par"),
        _original(case, "catchment.catg").replace(b"2,0,4,1,40,50,-99", b"0,0,0.1,0.1,0.2,0.2,-99"),
        _original(case, "storm.stm"),
    ).model
    target = tmp_path / "table-overflow.json"
    write_project(target, Project("table-overflow", "explicit", EmbeddedRun(model)))
    actual = run_engine_project(target, selection=EngineSelection.for_engine("python"))
    assert actual.status != "computed_unvalidated"
    assert not actual.hydrographs


def test_engineering_multiple_concentrated_controls() -> None:
    case = NATIVE["formula"]
    model = parse_run_bytes(
        _original(case, "run.par"),
        _original(case, "catchment.catg").replace(
            b"0.5,2,2,1,-99",
            b"0.5,2,2,1,-99\n19,1,0,1,0\nSecond\n1,0,0,1,-99",
        ),
        _original(case, "storm.stm"),
    ).model
    fresh = run_model(model)
    assert run_model(model, prepared=prepare_run_model(model)) == fresh
    assert fresh.warnings[0].control_indices_one_based == (2, 3)
    first, second = fresh.numerical.channel_transfers
    assert (first.control_index_one_based, second.control_index_one_based) == (2, 3)
    assert second.upstream == first.downstream
    assert second.requested == (1.0,) * len(second.upstream)
    _assert_channel_balance("formula", first, 0)
    assert second.downstream == tuple(q + 1 for q in second.upstream)


@pytest.mark.parametrize("formula", ["-0.5,2,2,1", "0.5,2,-2,1", "0.5,2,2,-1"])
def test_engineering_refuses_signed_or_negative_exponent_formula(formula: str) -> None:
    case = NATIVE["formula"]
    catg = _original(case, "catchment.catg")
    with pytest.raises(RorbFormatError, match="Signed or singular"):
        parse_catg(catg.replace(b"0.5,2,2,1", formula.encode("ascii")))
    # The typed API also rejects the signed or singular operands.
    a, b, c, d = map(Decimal, formula.split(","))
    with pytest.raises(ValueError, match="Channel I/O formula"):
        ChannelIOFormula(a, b, c, d)


@pytest.mark.parametrize("formula", [(0.0, -2.0, 1.0, 1024.0), (0.0, -1.0, 1e308, 2.0)])
def test_engineering_formula_overflow_refuses_without_fallback(formula: tuple[float, float, float, float]) -> None:
    catchment = Catchment(
        (Control(1, 1), Control(19, channel_io_type=1, channel_io_formula=formula), Control(7)),
        (1.0,),
    )
    prepared = prepare_catchment(catchment, kc=0.0, m=0.8)
    storm = Storm(0.25, 4, (100.0,), (3.6,))
    with pytest.raises(RoutingNumericalError, match="Channel I/O formula overflowed"):
        calculate_prepared_storm(prepared, storm, losses=Losses(0, 0))


def test_engineering_code9_formula_is_silent_and_recomputed(tmp_path: Path) -> None:
    _run_native_case("formula", NATIVE["formula"], tmp_path)
    project_file = tmp_path / "project.json"
    selected = EngineSelection.for_engine("python")
    diagnostic = run_engine_project(project_file, selection=selected)
    source = NATIVE["formula"]
    model = parse_run_bytes(
        _original(source, "run.par"),
        _original(source, "catchment.catg").replace(b"19,1,0,0,0", b"9,1,0,0,0"),
        _original(source, "storm.stm"),
    ).model
    # Code 9 retains the physical operation and internal balance only.
    silent = run_model(model)
    assert silent.numerical.channel_transfers[0].downstream == diagnostic.diagnostic_flows[0].flow_m3_s
    prepared = prepare_run_model(model)
    changed = replace(model, storm=replace(model.storm, depths_mm=(Decimal(12),)))
    changed_result = run_model(changed, prepared=prepared)
    assert changed_result == run_model(changed)
    assert changed_result.numerical.channel_transfers[0].requested != silent.numerical.channel_transfers[0].requested
    assert run_model(model, prepared=prepared) == silent


def test_channel_io_table_requires_strict_input_discharge_order() -> None:
    source = _original(NATIVE["table-valid"], "catchment.catg")
    duplicate = source.replace(b"2,0,4,1,40,50,-99", b"2,0,2,1,40,50,-99")
    with pytest.raises(RorbFormatError, match="strictly increase"):
        parse_catg(duplicate)


def test_channel_io_table_interpolates_inside_and_refuses_extrapolation() -> None:
    table = DischargeTable((2.0, 4.0, 8.0), (0.0, 1.0, 4.0))
    assert interpolate_channel_io(1.0, table) == 0.0
    assert interpolate_channel_io(3.0, table) == 0.5
    assert interpolate_channel_io(8.0, table) == 4.0
    with pytest.raises(UnsupportedNumericPath, match="outside the channel I/O table range"):
        interpolate_channel_io(8.5, table)


DIVERSION = _native_data("diversion")


@pytest.mark.parametrize(
    ("case_id", "labels", "dav"),
    [
        ("diversion-0", ("Main", "Effluent", "Outlet"), 1.85),
        ("diversion--1", ("Effluent", "Main", "Outlet"), 2.55),
    ],
)
def test_flag_two_recovered_branch_matches_wet_diversion(
    case_id: str, labels: tuple[str, ...], dav: float, tmp_path: Path
) -> None:
    case = DIVERSION[case_id]
    output = _run_native_case(case_id, case, tmp_path)
    assert output.status == "computed_unvalidated"
    assert tuple(item.label for item in output.hydrographs) == labels
    assert [item.control_index_one_based for item in output.diagnostic_flows] == [2, 2, 6, 6]
    main, effluent, recovered, reused = (item.flow_m3_s for item in output.diagnostic_flows)
    first, second, terminal = (item.discharge_m3_s for item in output.hydrographs)
    _assert_native_series(output, case, [main, effluent, first, recovered, reused, second, terminal])
    assert recovered == reused == (effluent if case_id == "diversion-0" else main)
    details = output.python_diagnostics
    assert details is not None
    assert details["mean_distance_km_stored"] == pytest.approx(dav)
    reaches = cast("list[dict[str, object]]", details["reaches"])
    assert [reach["source_membership_one_based"] for reach in reaches] == [(1,), (1,), (), (1,)]
    assert tuple(a + b for a, b in zip(main, effluent, strict=True)) == pytest.approx(reaches[0]["Q_m3_s_stored"])
    assert tuple(a + b for a, b in zip(first, second, strict=True)) == pytest.approx(reaches[3]["inflows_m3_s_stored"])
    sites = cast("tuple[dict[str, object], ...]", details["channel_io_sites"])
    assert [(row["location"], row["hydrograph_id"]) for row in sites] == [("Split", 23), ("Split", 23)]
    _assert_routing_balance(output, 0)


def test_flag_two_requires_prior_source_identity() -> None:
    source = _original(DIVERSION["diversion-0"], "catchment.catg")
    with pytest.raises(RorbFormatError, match="Unresolved channel I/O hydrograph ID 24"):
        parse_catg(source.replace(b"19,2,0,1,23,-99", b"19,2,0,1,24,-99"))


LATERAL = _native_data("distributed")


@pytest.mark.parametrize("case_id", tuple(DIVERSION))
def test_engineering_diversion_and_recovery(case_id: str, tmp_path: Path) -> None:
    case = DIVERSION[case_id]
    reference = _run_native_case(case_id, case, tmp_path)
    actual = run_engine_project(tmp_path / "project.json", selection=EngineSelection.for_engine("python"))
    _assert_engineering_site_alignment(actual, reference)
    model = _parsed_transfer_case(case)
    fresh = run_model(model)
    assert run_model(model, prepared=prepare_run_model(model)) == fresh
    split, recovery = fresh.numerical.channel_transfers
    assert (split.control_index_one_based, recovery.control_index_one_based) == (2, 6)
    main, effluent, recovered, reused = (item.flow_m3_s for item in actual.diagnostic_flows)
    assert main == split.downstream
    assert effluent == pytest.approx(tuple(0.25 * q for q in split.upstream))
    assert main == pytest.approx(tuple(q - f for q, f in zip(split.upstream, effluent, strict=True)))
    assert recovered == reused == (effluent if case_id == "diversion-0" else main)
    assert recovery.transfer == reused
    assert _physical_volume(main) + _physical_volume(effluent) == pytest.approx(_physical_volume(split.upstream))


@pytest.mark.parametrize("case_id", tuple(LATERAL))
def test_engineering_distributed_transfers(case_id: str, tmp_path: Path) -> None:
    case = LATERAL[case_id]
    reference = _run_native_case(case_id, case, tmp_path)
    actual = run_engine_project(tmp_path / "project.json", selection=EngineSelection.for_engine("python"))
    _assert_engineering_site_alignment(actual, reference)
    model = _parsed_transfer_case(case)
    fresh = run_model(model)
    assert run_model(model, prepared=prepare_run_model(model)) == fresh
    # Each half operation must independently preserve local mass and bound
    # withdrawal. The diagnostics aggregate the two transfer vectors per reach.
    for record in fresh.numerical.channel_transfers:
        for upstream, requested, downstream, transfer in zip(
            record.upstream, record.requested, record.downstream, record.transfer, strict=True
        ):
            assert transfer == pytest.approx(requested if record.inflow_to_channel else min(upstream, requested))
            assert downstream == pytest.approx(upstream + (transfer if record.inflow_to_channel else -transfer))
    if case_id in ("lateral-prescribed", "lateral-count-exceeds-remaining"):
        # Both the -1 sentinel and count 4 resolve to two remaining lengths:
        # 0.7 km / 2.1 and 1.4 km / 2.1, applied in halves at reach ends.
        prescribed = model.storm.prescribed_hydrographs[0]
        whole = (0.0,) * prescribed.start_increment + tuple(map(float, prescribed.discharge_m3_s))
        whole += (0.0,) * (len(actual.physical_time_hours) - len(whole))
        records = fresh.numerical.channel_transfers
        assert len(records) == 4
        for record, share in zip(records, (1 / 6, 1 / 6, 1 / 3, 1 / 3), strict=True):
            assert record.transfer == pytest.approx(tuple(q * share for q in whole))
        a, b = actual.diagnostic_flows[1], actual.diagnostic_flows[3]
        assert a.reach_id == "reach_2"
        assert b.reach_id == "reach_3"
        assert a.flow_m3_s == pytest.approx(tuple(q / 3 for q in whole))
        assert b.flow_m3_s == pytest.approx(tuple(2 * q / 3 for q in whole))
        assert _physical_volume(a.flow_m3_s) + _physical_volume(b.flow_m3_s) == pytest.approx(_physical_volume(whole))


def _physical_volume(values: tuple[float, ...]) -> float:
    return 450 * math.fsum(left + right for left, right in pairwise(values))


def _assert_routing_balance(output: EngineOutcome, external_volume: float) -> None:
    details = output.python_diagnostics
    assert details is not None
    reaches = cast("list[dict[str, tuple[float, ...]]]", details["reaches"])
    source_ordinates = cast("tuple[tuple[float, ...], ...]", details["source_inflow_m3_s_stored"])
    source_volume = math.fsum(_physical_volume(values) for values in source_ordinates)
    outlet_volume = _physical_volume(output.hydrographs[-1].discharge_m3_s)
    deltas = tuple(reach["S_m3_stored"][-1] - reach["S_m3_stored"][0] for reach in reaches)
    reach_residual = math.fsum(
        _physical_volume(reach["inflows_m3_s_stored"]) - _physical_volume(reach["Q_m3_s_stored"]) - delta
        for reach, delta in zip(reaches, deltas, strict=True)
    )
    # The network balance may retain the legacy reach kernel's residual, but
    # all external transfers and branch joins must account for the difference.
    residual = source_volume + external_volume - outlet_volume - math.fsum(deltas)
    assert residual == pytest.approx(reach_residual, abs=0.02)


@pytest.mark.parametrize(
    ("case_id", "reach_ids", "sign"),
    [
        ("lateral-prescribed", ("reach_2", "reach_3"), 1),
        ("lateral-count-exceeds-remaining", ("reach_2", "reach_3"), 1),
        ("lateral-outflow", ("reach_2",), -1),
        ("lateral-formula", ("reach_2", "reach_3"), -1),
        ("lateral-baseflow", ("reach_2", "reach_3"), 1),
        ("lateral-table", ("reach_2", "reach_3"), -1),
        ("lateral-explicit-table", ("reach_2", "reach_3"), -1),
        ("lateral-reuse", (None, "reach_2", "reach_3"), 1),
        ("lateral-confluence", ("reach_2", "reach_3", "reach_4"), 1),
    ],
)
def test_distributed_channel_io_matches_every_native_reach(
    case_id: str, reach_ids: tuple[str | None, ...], sign: int, tmp_path: Path
) -> None:
    case = LATERAL[case_id]
    output = _run_native_case(case_id, case, tmp_path)
    assert output.status == "computed_unvalidated"
    assert tuple(item.reach_id for item in output.diagnostic_flows) == tuple(
        reach_id for reach_id in reach_ids for _ in range(2)
    )
    series = [item.flow_m3_s for item in output.diagnostic_flows] + [output.hydrographs[0].discharge_m3_s]
    _assert_native_series(output, case, series)
    _assert_routing_balance(output, sign * math.fsum(_physical_volume(q) for q in series[1:-1:2]))


def test_distributed_channel_io_rejects_overlap() -> None:
    source = _original(LATERAL["lateral-prescribed"], "catchment.catg")
    duplicate = b"19,0,-1,1,0,-99\n19,1,1,0,0\nOverlap\n0.1,2,0.7,1.3,-99"
    with pytest.raises(RorbFormatError, match="reach populations overlap"):
        parse_catg(source.replace(b"19,0,-1,1,0,-99", duplicate))


@pytest.mark.parametrize("case_id", ["lateral-formula", "lateral-table", "lateral-reuse", "lateral-explicit-table"])
def test_compiled_distributed_transfer_matches_native(case_id: str, tmp_path: Path) -> None:
    pytest.importorskip("numba")
    case = LATERAL[case_id]
    reference = _run_native_case(case_id, case, tmp_path)
    compiled = run_engine_project(tmp_path / "project.json", cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert compiled.status == reference.status == "computed_unvalidated"
    assert compiled.effective_inputs["cmd_implementation"] == "numba"
    assert compiled.hydrographs == reference.hydrographs
    assert compiled.physical_time_hours == reference.physical_time_hours
    assert compiled.diagnostic_flows == reference.diagnostic_flows
    _assert_native_series(
        compiled,
        case,
        [item.flow_m3_s for item in compiled.diagnostic_flows] + [compiled.hydrographs[0].discharge_m3_s],
    )


@pytest.mark.parametrize("case_id", tuple(NATIVE | LATERAL | DIVERSION))
def test_engineering_compiled_transfer_reach_equivalence(case_id: str, tmp_path: Path) -> None:
    pytest.importorskip("numba")
    _run_native_case(case_id, (NATIVE | LATERAL | DIVERSION)[case_id], tmp_path)
    project = tmp_path / "project.json"
    selection = EngineSelection.for_engine("python")
    reference = run_engine_project(project, selection=selection)
    compiled = run_engine_project(project, selection=selection, reach_implementation="numba")
    _assert_engineering_site_alignment(compiled, reference)
    # The selected compiled reach kernel has the same complete record
    # contract as the established reference reach; no fallback is accepted.
    assert compiled.effective_inputs["reach_implementation"] == "numba"
    assert compiled.hydrographs == reference.hydrographs
    assert compiled.diagnostic_flows == reference.diagnostic_flows
    assert compiled.python_diagnostics == reference.python_diagnostics
    assert compiled.warnings == reference.warnings


@pytest.mark.parametrize("case_id", ["inflow", "formula", "table-valid-in", "diversion-0", "lateral-prescribed"])
@pytest.mark.parametrize("implementation", ["reference", "numba"])
def test_opt_in_supplied_transfer_batch_matches_individual_effective_models(
    case_id: str, tmp_path: Path, implementation: Literal["reference", "numba"]
) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
    model = _parsed_transfer_case((NATIVE | DIVERSION | LATERAL)[case_id])
    source = tmp_path / "source.json"
    selection = EngineSelection.for_engine("python")
    write_project(source, Project("supplied-transfer", "explicit", EmbeddedRun(model)))
    original = source.read_bytes()
    base = ProjectEvent("base")
    edited = ProjectEvent("edited", storm={"depths_mm": ["20"], "calculation_increments": 24})
    invalid = ProjectEvent("bad-horizon", storm={"calculation_increments": 1})
    repeated = ProjectEvent("repeat")
    prepared = prepare_project_events(
        source, selection=selection, allow_supplied_transfer_batch=True, reach_implementation=implementation
    )
    outcomes = tuple(prepared.iter_events((base, edited, invalid, repeated)))
    assert tuple(thing.event_id for thing in outcomes) == ("base", "edited", "bad-horizon", "repeat")
    assert tuple(thing.status for thing in outcomes) == (
        "computed_unvalidated",
        "computed_unvalidated",
        "invalid_input",
        "computed_unvalidated",
    )
    assert len(prepared.python_cache) == 1
    for event, actual in zip((base, edited, repeated), (outcomes[0], outcomes[1], outcomes[3]), strict=True):
        effective = resolve_effective_model(model, event).run
        target = tmp_path / f"{event.event_id}.json"
        write_project(target, Project(event.event_id, "explicit", EmbeddedRun(effective)))
        individual = run_engine_project(target, selection=selection, reach_implementation=implementation)
        assert actual.model_sha256 == individual.model_sha256 == sha256(to_json(effective).encode()).hexdigest()
        assert actual.hydrographs == individual.hydrographs
        assert actual.diagnostic_flows == individual.diagnostic_flows
        assert actual.physical_time_hours == individual.physical_time_hours
        assert actual.python_diagnostics == individual.python_diagnostics
    assert outcomes[0].python_diagnostics == outcomes[-1].python_diagnostics
    assert source.read_bytes() == original


@pytest.mark.parametrize("case_id", ["inflow", "formula"])
def test_supplied_transfer_batch_timestep_is_explicit_and_event_local(tmp_path: Path, case_id: str) -> None:
    model = _parsed_transfer_case(NATIVE[case_id])
    source = tmp_path / "source.json"
    selection = EngineSelection.for_engine("python")
    write_project(source, Project("transfer", "explicit", EmbeddedRun(model)))
    events = (
        ProjectEvent("first"),
        ProjectEvent("changed", storm={"timestep_hours": "0.125", "calculation_increments": 32}),
        ProjectEvent("last"),
    )
    report = run_project_events(source, events, selection=selection, allow_supplied_transfer_batch=True)
    first, changed, last = report.outcomes
    assert tuple(item.event_id for item in report.outcomes) == ("first", "changed", "last")
    assert first.status == last.status == "computed_unvalidated"
    assert first.hydrographs == last.hydrographs
    assert first.diagnostic_flows == last.diagnostic_flows
    if model.storm.prescribed_hydrographs:
        assert changed.status == "invalid_input"
        assert changed.diagnostics[0].code == "prescribed_transfer_grid"
        assert not changed.hydrographs
    else:
        assert changed.status == "computed_unvalidated"
        assert len(changed.physical_time_hours) == 33
        assert Decimal(changed.physical_time_hours[1]) == Decimal("0.125")
    with pytest.raises(BatchConfigError, match="individual supplied storm"):
        run_project_events(source, events, selection=selection)


def test_supplied_transfer_batch_opt_in_does_not_admit_direct_rainfall(tmp_path: Path) -> None:
    model = _parsed_transfer_case(NATIVE["formula"])
    source = tmp_path / "source.json"
    write_project(source, Project("transfer", "explicit", EmbeddedRun(model)))
    prepared = prepare_project_events(
        source, selection=EngineSelection.for_engine("python"), allow_supplied_transfer_batch=True
    )
    direct = PreparedProjectEvent(
        "direct", sha256(to_json(model).encode()).hexdigest(), "0" * 64, 15, 16, 1, (1.0,), 0.0, 0.0
    )
    (actual,) = tuple(prepared.iter_events((direct,)))
    assert actual.status == "unsupported_feature"
    assert actual.diagnostics[0].code == "prepared_network"
    assert not prepared.python_cache  # Refuse before transfer geometry or inflow preparation.
    assert not actual.hydrographs
    with pytest.raises(BatchConfigError, match="either supplied or generated"):
        prepare_project_events(
            source,
            selection=EngineSelection.for_engine("python", CONSERVATIVE_THETA_PROFILE),
            allow_supplied_transfer_batch=True,
            allow_generated_transfer_batch=True,
        )


@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_conservative_supplied_transfer_batch_matches_individual(tmp_path: Path, profile: str) -> None:
    model = _parsed_transfer_case(NATIVE["inflow"])
    source = tmp_path / "transfer.json"
    write_project(source, Project("transfer", "explicit", EmbeddedRun(model)))
    selection = EngineSelection.for_engine("python", profile)
    expected = run_engine_project(source, selection=selection)
    events = (ProjectEvent("first"), ProjectEvent("bad", storm={"timestep_hours": "0.5"}), ProjectEvent("last"))
    first, bad, last = run_project_events(
        source,
        events,
        selection=selection,
        allow_supplied_transfer_batch=True,
    ).outcomes
    assert first.status == last.status == expected.status == "computed_unvalidated"
    assert first.hydrographs == last.hydrographs == expected.hydrographs
    assert first.physical_time_hours == last.physical_time_hours == expected.physical_time_hours
    assert first.diagnostic_flows == last.diagnostic_flows == expected.diagnostic_flows
    assert first.python_diagnostics == last.python_diagnostics == expected.python_diagnostics
    assert bad.status == "invalid_input"
    assert bad.diagnostics[0].code == "prescribed_transfer_grid"


def test_supplied_transfer_batch_cli_requires_deliberate_opt_in(tmp_path: Path) -> None:
    model = _parsed_transfer_case(NATIVE["inflow"])
    source = tmp_path / "source.json"
    write_project(source, Project("transfer", "explicit", EmbeddedRun(model)))
    prefix = tmp_path / "results"
    options = [str(source), str(prefix), "--engine", "python"]
    assert batch_main(options) == 2
    assert not prefix.with_suffix(".json").exists()
    assert batch_main([*options, "--allow-supplied-transfer-batch"]) == 0
    assert prefix.with_suffix(".json").exists()


@pytest.mark.parametrize("case_id", ["inflow", "silent-9", "lateral-prescribed", "lateral-count-exceeds-remaining"])
@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_conservative_prescribed_source_actual_volumes_and_reporting(
    case_id: str, profile: str, tmp_path: Path
) -> None:
    case = (NATIVE | LATERAL)[case_id]
    reference = _run_native_case(case_id, case, tmp_path)
    model = _parsed_transfer_case(case)
    selection = EngineSelection.for_engine("python", profile)
    path = tmp_path / "project.json"
    output = run_engine_project(path, selection=selection)
    _assert_engineering_site_alignment(output, reference)
    fresh = run_conservative_model(
        model, routing_substeps=selection.conservative_substeps, adaptive=selection.adaptive_routing
    )
    prepared = prepare_run_model(model)
    assert fresh == run_conservative_model(
        model, routing_substeps=selection.conservative_substeps, adaptive=selection.adaptive_routing, prepared=prepared
    )
    numerical = fresh.numerical
    assert isinstance(numerical, ConservativeStormResult)
    assert tuple(graph.discharge_m3_s for graph in output.hydrographs) == numerical.outlets_m3_s
    assert math.fsum(
        v for balance in numerical.channel_transfer_balances for v in balance.transfer_volume_m3
    ) == pytest.approx(2700)
    assert output.python_diagnostics is not None
    assert "channel_transfer_balances" in output.python_diagnostics
    if selection.adaptive_routing:
        pytest.importorskip("numba")
        compiled = run_engine_project(path, selection=selection, reach_implementation="numba")
        assert compiled.status == output.status
        assert compiled.hydrographs == output.hydrographs
        assert compiled.physical_time_hours == output.physical_time_hours
        assert compiled.diagnostic_flows == output.diagnostic_flows
        assert compiled.python_diagnostics == output.python_diagnostics


@pytest.mark.parametrize("case_id", ["formula", "formula-in", "inflow", "table-valid"])
@pytest.mark.parametrize(
    ("engine", "profile"),
    [
        ("python-cmd", "cmd-6.44"),
        ("python", "engineering-v1"),
        ("python", CONSERVATIVE_THETA_PROFILE),
        ("python", CONSERVATIVE_ADAPTIVE_PROFILE),
        ("python", CONSERVATIVE_ADAPTIVE_V2_PROFILE),
    ],
)
def test_formula_transfer_warning_is_nonfatal_and_scoped(
    case_id: str, engine: str, profile: str, tmp_path: Path
) -> None:
    model = _parsed_transfer_case(NATIVE[case_id])
    path = tmp_path / "project.json"
    selection = EngineSelection.for_engine(engine, profile)
    write_project(path, Project("warning", "explicit", EmbeddedRun(model), engine=selection))
    outcome = run_engine_project(path)
    assert outcome.status == "computed_unvalidated", outcome.diagnostics
    assert not outcome.diagnostics
    if case_id.startswith("formula"):
        (warning,) = outcome.warnings
        assert warning.code == "formula_transfer_timestep_sensitivity"
        assert warning.engine == engine
        assert warning.numerical_profile == profile
        assert warning.control_indices_one_based == (2,)
        assert warning.evidence_id == "2026-12-27-eng8-formula-divergence"
        assert "one retained clipped-withdrawal witness" in warning.message
        assert "not a general error bound" in warning.message
        assert json.loads(outcome.to_json())["warnings"] == [warning.to_dict()]
    else:
        assert not outcome.warnings
        assert "warnings" not in outcome.to_dict()


def test_formula_warnings_in_compact_cmd_and_silent_code9(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = NATIVE["formula"]
    model = parse_run_bytes(
        _original(source, "run.par"),
        _original(source, "catchment.catg").replace(b"19,1,0,0,0", b"9,1,0,0,0"),
        _original(source, "storm.stm"),
    ).model
    path = tmp_path / "project.json"
    write_project(path, Project("warning", "explicit", EmbeddedRun(model)))
    loaded = load_project(path)
    direct_cmd = run_cmd_model(loaded, "test")
    compact = run_cmd_model(loaded, "test", detailed_diagnostics=False)
    assert direct_cmd.warnings == compact.warnings
    assert direct_cmd.hydrographs == compact.hydrographs
    direct = run_model(model)
    assert direct.warnings[0].control_indices_one_based == (2,)
    assert json.loads(direct.to_json())["warnings"][0]["code"] == direct.warnings[0].code
    assert direct.to_csv().splitlines()[0].endswith("warning_codes,warning_control_indices_one_based")

    failed = run_engine_project(path, selection=EngineSelection.for_engine("python"), cmd_implementation="numba")
    assert failed.status == "invalid_input"
    assert failed.diagnostics[0].code == "unused_cmd_implementation"
    assert not failed.warnings
    assert "warnings" not in failed.to_dict()
    assert run_cli([str(path), str(tmp_path / "result.json")]) == 0
    assert capsys.readouterr().err.count("Warning [formula_transfer_timestep_sensitivity]") == 1
    inspected = summarize_result_file(tmp_path / "result.json")
    assert inspected["warning_count"] == 1
    assert inspected["first_warning_codes"] == [direct_cmd.warnings[0].code]

    batch = run_project_events(path, (ProjectEvent("first"), ProjectEvent("second")))
    assert batch.succeeded
    assert batch.warnings == direct_cmd.warnings
    assert batch.to_text().count("Warning [formula_transfer_timestep_sensitivity]") == 1
    assert "Affected completed events: 2" in batch.to_text()
    records = tuple(csv.DictReader(io.StringIO(batch.to_csv())))
    assert records
    assert all(row["warning_codes"] == direct_cmd.warnings[0].code for row in records)
    assert all(row["warning_control_indices_one_based"] == "2" and not row["error_code"] for row in records)
    result = tmp_path / "batch.json"
    result.write_text(batch.to_json(), encoding="utf-8")
    batch_summary = summarize_result_file(result)
    assert batch_summary["warning_event_count"] == 2
    assert batch_summary["first_warning_codes"] == [direct_cmd.warnings[0].code]


def test_formula_control_indices_follow_immutable_model_edits_and_roundtrip() -> None:
    model = _parsed_transfer_case(NATIVE["formula"])
    encoded = to_json(model)
    assert "formula_control_indices_one_based" not in encoded
    decoded = from_json(encoded)
    assert isinstance(decoded, RunModel)
    assert decoded.catchment.formula_control_indices_one_based == (2,)
    restored = cast("RunModel", pickle.loads(pickle.dumps(model)))  # noqa: S301 -- locally created immutable model
    assert restored == model
    assert restored.catchment.formula_control_indices_one_based == (2,)
    prescribed = _parsed_transfer_case(NATIVE["inflow"])
    edited = replace(model.catchment, controls=prescribed.catchment.controls)
    assert edited.formula_control_indices_one_based == ()


@pytest.mark.parametrize("case_id", ["formula", "inflow"])
def test_formula_calibration_model_warnings(case_id: str, tmp_path: Path) -> None:
    path = tmp_path / "project.json"
    write_project(path, Project("calibration", "explicit", EmbeddedRun(_parsed_transfer_case(NATIVE[case_id]))))
    outcome = run_engine_project(path)
    target = calibration.Target("event", outcome.hydrographs[0].print_id, peak_m3_s=1.0)
    trial = calibration.Trial(1.35, 0, 0, 0.8)
    report = calibration.search(path, target, (trial,), budget=1)
    (row,) = report.results
    assert row.status == "computed_unvalidated"
    assert row.scores is not None

    candidate = multi_site.Candidate("candidate", (multi_site.IsaTrial(1, "linked", trial),))
    site_report = multi_site.search(path, (target,), (candidate,), budget=1)
    (site_row,) = site_report.results
    assert site_row.status == "computed_unvalidated"
    assert site_row.scores == (row.scores,)

    expected = outcome.warnings if case_id == "formula" else ()
    assert report.model_warnings == site_report.model_warnings == expected
    for encoded in (report.to_json(), site_report.to_json()):
        data = json.loads(encoded)
        if expected:
            assert data["model_warnings"] == [warning.to_dict() for warning in expected]
        else:
            assert "model_warnings" not in data

    (csv_row,) = tuple(csv.DictReader(io.StringIO(report.to_csv())))
    if expected:
        assert csv_row["model_warning_codes"] == expected[0].code
        assert csv_row["model_warning_control_indices_one_based"] == "2"
    else:
        assert "model_warning_codes" not in csv_row

    second_path = tmp_path / "second.json"
    model = _parsed_transfer_case(NATIVE[case_id])
    storm = replace(model.storm, depths_mm=tuple(depth * 2 for depth in model.storm.depths_mm))
    write_project(second_path, Project("second", "explicit", EmbeddedRun(replace(model, storm=storm))))
    events = (
        multi_event.Event(path, target, 1),
        multi_event.Event(second_path, replace(target, event_id="second"), 1),
    )
    multi_candidate = multi_event.Candidate(
        "candidate",
        trial.kc,
        trial.m,
        tuple(multi_event.EventLoss(e.target.event_id, trial.il_mm, trial.cl_mm_h) for e in events),
    )
    event_report = multi_event.search(events, (multi_candidate,), objective="peak_error_m3_s", budget=2)
    nested = json.loads(event_report.to_json())["reports"]
    assert len(nested) == 2
    for data in nested:
        if expected:
            assert data["model_warnings"] == [warning.to_dict() for warning in expected]
        else:
            assert "model_warnings" not in data

    replayed = calibration_diagnostics.replay(event_report, "candidate", {"event": path, "second": second_path})
    assert len(replayed) == 2
    for replay in replayed:
        assert replay.warnings == expected
        replay_data = json.loads(replay.to_json())
        replay_rows = tuple(csv.DictReader(io.StringIO(replay.to_csv())))
        assert replay_rows
        if expected:
            assert replay_data["warnings"] == [warning.to_dict() for warning in expected]
            assert all(row["warning_codes"] == expected[0].code for row in replay_rows)
            assert all(row["warning_control_indices_one_based"] == "2" for row in replay_rows)
        else:
            assert "warnings" not in replay_data
            assert "warning_codes" not in replay_rows[0]


# Independent DOP853 reference (rtol=1e-12, atol=1e-14, max step 0.25/64 h).
# Integrate from dry storage over each 0.25 h interval with piecewise-linear rainfall
# runoff [0, 20/9, 40/9, 60/9, 60] followed by 12 zeros. With time in hours and
# storage divided by 3600, the derivatives are Q_source - Q1 and D(Q1) - Q2,
# where Qi = (Si / ki)**1.25 and (k1, k2) = (13/27, 14/27).
# D(q) is max(0, q - 0.5 - 2*max(q - 2, 0)) for the formula, or q plus the
# interpolated addition over table pairs (2, 0), (4, 1), (40, 50), zero below 2.
@pytest.mark.parametrize(
    ("case_id", "downstream_reference", "outlet_reference"),
    [
        pytest.param(
            "formula",
            (
                0.0,
                0.0,
                1.403424120,
                0.0,
                0.0,
                0.0,
                0.0,
                0.166400416,
                1.052390655,
                0.300128692,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
            ),
            (
                0.0,
                0.0,
                0.188584950,
                0.324708337,
                0.205087596,
                0.134645067,
                0.091334468,
                0.065419113,
                0.425641369,
                0.493912266,
                0.336083682,
                0.211629528,
                0.138587300,
                0.093805681,
                0.065314890,
                0.046602958,
                0.033969489,
            ),
            id="formula",
        ),
        pytest.param(
            "table-valid-in",
            (
                0.0,
                0.430986383,
                1.903424120,
                5.030352938,
                59.497987497,
                53.986049020,
                14.964060794,
                4.000399377,
                1.552390655,
                0.800128692,
                0.445703896,
                0.263984993,
                0.164322345,
                0.106574894,
                0.071549586,
                0.049469521,
                0.035082340,
            ),
            (
                0.0,
                0.029320993,
                0.423286350,
                1.861563472,
                18.339061011,
                54.808870554,
                34.387943320,
                16.044078779,
                7.519676427,
                3.853158258,
                2.138095133,
                1.262994887,
                0.784672835,
                0.508198447,
                0.340816501,
                0.235445987,
                0.166862367,
            ),
            id="table-valid-in",
        ),
    ],
)
def test_adaptive_flux_shape_transfers_against_storage_ode(
    case_id: str,
    downstream_reference: tuple[float, ...],
    outlet_reference: tuple[float, ...],
) -> None:
    model = _parsed_transfer_case(NATIVE[case_id])
    result = run_conservative_model(model, routing_substeps=None, adaptive="flux-shape").numerical
    assert isinstance(result, ConservativeStormResult)
    assert result.routing_method == "conservative-adaptive/2"
    assert result.dt_hours == 0.25
    (record,) = result.channel_transfers
    (outlet,) = result.outlets_m3_s
    for site, actual, reference in (
        ("transfer downstream", record.downstream, downstream_reference),
        ("outlet", outlet, outlet_reference),
    ):
        max_error_ratio = max(abs(q - expected) for q, expected in zip(actual, reference, strict=True)) / max(reference)
        assert max_error_ratio < 0.0005, (site, max_error_ratio)


@pytest.mark.parametrize("case_id", ["lateral-prescribed", "lateral-count-exceeds-remaining"])
@pytest.mark.parametrize("extra", [0, 192])
def test_ordinary_lateral_recession_against_storage_ode(case_id: str, extra: int) -> None:
    model = _parsed_transfer_case(LATERAL[case_id])
    if extra:
        model = replace(
            model, storm=replace(model.storm, calculation_increments=model.storm.calculation_increments + extra)
        )
    result = run_model(model).numerical
    assert isinstance(result, ConservativeStormResult)
    assert result.routing_method == "engineering-v1"
    assert result.routing_substeps == 16
    (q,) = result.outlets_m3_s
    (volumes,) = result.outlet_interval_volumes_m3
    assert len(q) == 17 + extra
    assert len(volumes) == 16 + extra
    # Independent DOP853 integration of the coupled storage equations, #103
    # https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8213584590
    reference = (
        0.0,
        0.005783877,
        0.247221778,
        2.323036461,
        7.636843666,
        25.588511154,
        19.349535597,
        9.858607120,
        4.910397144,
        2.561790671,
        1.414042493,
        0.822980628,
        0.501907586,
        0.318766896,
        0.209684571,
        0.142198237,
        0.099031727,
    )
    assert q.index(max(q)) == reference.index(max(reference)) == 5
    assert max(abs(a - b) for a, b in zip(q[:17], reference, strict=True)) < 0.001 * max(reference)
    assert math.fsum(volumes[:16]) == pytest.approx(68383.804758, rel=0, abs=0.25)
    # 66,000 m³ from rain plus 2,700 m³ distributed at four reach ends.
    stored = math.fsum(b.storage_m3[-1] - b.storage_m3[0] for b in result.reach_balances)
    assert math.fsum(volumes) + stored == pytest.approx(68700, rel=0, abs=1e-6)
    assert len(result.channel_transfer_balances) == 4
    assert math.fsum(v for b in result.channel_transfer_balances for v in b.transfer_volume_m3) == pytest.approx(2700)
