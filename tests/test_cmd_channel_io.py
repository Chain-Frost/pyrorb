"""Matched wet CMD 6.44 observations for #343 and the source boundary."""

import json
import math
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb._cmd644.models import DischargeTable
from pyrorb._cmd644.precision import UnsupportedNumericPath
from pyrorb._cmd644.routing import _interpolate_channel_io
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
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


@pytest.mark.parametrize("case_id", tuple(NATIVE))
def test_concentrated_flow_full_native_hydrographs(case_id: str, tmp_path: Path) -> None:
    case = NATIVE[case_id]
    names = ("run.par", "catchment.catg", "storm.stm")
    for name in names:
        (tmp_path / name).write_bytes(_original(case, name))
    project_file = tmp_path / "project.json"
    project = import_rorb_project(
        project_file, identifier=case_id, rainfall_profile="legacy-rorb", parameters=tmp_path / names[0]
    )
    write_project(project_file, project)
    output = run_engine_project(project_file)
    assert output.status == "computed_unvalidated"
    assert output.hydrographs[0].label == "Outlet"
    assert output.control_order == (1, 9 if case_id == "silent-9" else 19, 5, 7)
    rows = [row.split() for row in case["rows"]]
    assert tuple(Decimal(value) for value in output.physical_time_hours) == tuple(
        Decimal(time) - Decimal("0.25") for _, time, *_ in rows
    )
    assert [int(row[0]) for row in rows] == list(range(1, 18))
    series = [item.flow_m3_s for item in output.diagnostic_flows] + [output.hydrographs[0].discharge_m3_s]
    if case_id != "silent-9":
        assert [item.quantity_kind for item in output.diagnostic_flows] == [
            "channel_io_downstream_flow",
            "channel_io_transfer_flow",
        ]
        assert [item.control_index_one_based for item in output.diagnostic_flows] == [2, 2]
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


def test_prescribed_split_and_distributed_stay_outside_flag_zero_slice() -> None:
    original = _original(NATIVE["inflow"], "catchment.catg")
    for operand in (b"19,0,0,-1,0,-99", b"19,0,-1,1,0,-99"):
        with pytest.raises(RorbFormatError, match="Only concentrated prescribed"):
            parse_catg(original.replace(b"19,0,0,1,0,-99", operand))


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
    assert _interpolate_channel_io(1.0, table) == 0.0
    assert _interpolate_channel_io(3.0, table) == 0.5
    assert _interpolate_channel_io(8.0, table) == 4.0
    with pytest.raises(UnsupportedNumericPath, match="outside the channel I/O table range"):
        _interpolate_channel_io(8.5, table)
