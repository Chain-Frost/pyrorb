"""Matched wet CMD 6.44 observations for #343 and the source boundary."""

import json
import math
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb._cmd644.models import DischargeTable
from pyrorb._cmd644.precision import UnsupportedNumericPath
from pyrorb._cmd644.routing import interpolate_channel_io
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_json import import_rorb_project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import from_json, to_json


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


def test_other_backends_explicitly_refuse_channel_io(tmp_path: Path) -> None:
    case = NATIVE["inflow"]
    for name in case["inputs"]:
        (tmp_path / name).write_bytes(_original(case, name))
    project_file = tmp_path / "project.json"
    project = import_rorb_project(
        project_file, identifier="inflow", rainfall_profile="legacy-rorb", parameters=tmp_path / "run.par"
    )
    write_project(project_file, project)
    output = run_engine_project(project_file, selection=EngineSelection.for_engine("python"))
    assert output.status == "unsupported_feature"
    assert run_engine_project(project_file, cmd_implementation="numba").status == "unsupported_feature"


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
