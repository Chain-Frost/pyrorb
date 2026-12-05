"""Synthetic area-free source and linear routing tests; not new native observations."""

import json
import math
import os
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb.cmd_engine import CmdImplementation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_json import import_rorb_project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import from_json, to_json

CATG = b"Linear channel test\nC RORB_GE 002\nC END RORB_GE\n1\n9,0,0,1,0,-99\n7\nInlet\n5,4,-99\n7\nOutlet\n0\n"
STM = b"Test hydrograph\nDESIGN\n1,48,-99\n0,4,-99\nInlet pulse\n0,8,16,8,0,-99\n"
PAR = (
    b"# BEGIN\nCat file :channel.catg\nStm file :flow.stm\nLumped kc:T\n"
    b"Verbosity:3\nLossmodel:1\nNum ISA  :1\nISA 1    :0.5,1\n"
    b"Num burst:1\nISA 1    :0,0\n# END\n"
)


def test_area_free_source_round_trip() -> None:
    parsed = parse_run_bytes(PAR, CATG, STM)
    assert original_bytes(parsed.catchment) == CATG
    assert original_bytes(parsed.storm) == STM
    assert parsed.model.catchment.subareas == ()
    storm = parsed.model.storm
    assert storm.pluviograph_count == 0
    assert storm.percentages == storm.depths_mm == storm.subarea_ids == ()
    assert storm.prescribed_hydrographs[0].label == "Inlet pulse"
    assert from_json(to_json(parsed.model)) == parsed.model
    assert parse_design_stm(serialize_design_stm(storm)).model == storm


def _project(tmp_path: Path, par: bytes = PAR, stm: bytes = STM, catg: bytes = CATG) -> Path:
    for name, data in (("run.par", par), ("channel.catg", catg), ("flow.stm", stm)):
        (tmp_path / name).write_bytes(data)
    target = tmp_path / "project.json"
    project = import_rorb_project(
        target, identifier="area-free", rainfall_profile="legacy-rorb", parameters=tmp_path / "run.par"
    )
    write_project(target, project)
    return target


def _physical_volume(values: tuple[float, ...]) -> float:
    return 1800 * math.fsum(left + right for left, right in pairwise(values))


def test_linear_channel_full_horizon(tmp_path: Path) -> None:
    output = run_engine_project(_project(tmp_path))
    assert output.status == "computed_unvalidated"
    assert output.control_order == (9, 7, 5, 7)
    assert tuple(map(Decimal, output.physical_time_hours)) == tuple(map(Decimal, range(49)))
    assert [item.label for item in output.hydrographs] == ["Inlet", "Outlet"]
    inlet, outlet = (item.discharge_m3_s for item in output.hydrographs)
    assert inlet == (0.0, 8.0, 16.0, 8.0, 0.0) + (0.0,) * 44
    expected = [0.0]
    for previous, current in pairwise(inlet):
        expected.append(0.6 * expected[-1] + 0.2 * (previous + current))
    assert outlet == pytest.approx(expected, rel=0, abs=0.000002)
    assert max(outlet) == pytest.approx(8.256, abs=0.000002)
    assert outlet.index(max(outlet)) == 3
    assert _physical_volume(inlet) == 115200
    assert _physical_volume(outlet) == pytest.approx(115200, abs=0.02)
    diagnostics = output.python_diagnostics
    assert diagnostics is not None
    assert diagnostics["source_inflow_m3_s_stored"] == ()
    assert diagnostics["mean_distance_km_stored"] is None
    assert diagnostics["relative_delay_basis"] == "reach_length"
    assert diagnostics["relative_delays"] == (4.0,)
    reaches = cast("list[dict[str, tuple[float, ...]]]", diagnostics["reaches"])
    storage = reaches[0]["S_m3_stored"]
    assert storage == pytest.approx(tuple(7200 * q for q in outlet), abs=0.01)
    assert _physical_volume(inlet) - _physical_volume(outlet) - (storage[-1] - storage[0]) == pytest.approx(0, abs=0.02)
    receipt = os.environ.get("PYRORB_AREA_FREE_CHANNEL_RECEIPT")
    if receipt is not None:
        Path(receipt).write_text(
            json.dumps(
                {"clock": output.physical_time_hours, "inlet": inlet, "outlet": outlet, "storage": storage},
                sort_keys=True,
            ),
            encoding="utf-8",
        )


def test_unsupported_independent_area_free_engine(tmp_path: Path) -> None:
    target = _project(tmp_path)
    assert run_engine_project(target, selection=EngineSelection.for_engine("python")).status == "unsupported_feature"


def test_missing_prescribed_ordinate_refused() -> None:
    with pytest.raises(RorbFormatError):
        parse_design_stm(STM.replace(b"0,8,16,8,0,-99", b"0,8,16,8,-99"))


def test_area_free_unbalanced_branch_refused() -> None:
    with pytest.raises(RorbFormatError):
        parse_catg(CATG.replace(b"5,4,-99", b"3\n5,4,-99"))


def test_area_free_channel_wet_start_refused(tmp_path: Path) -> None:
    target = _project(tmp_path, stm=STM.replace(b"0,8,16,8,0,-99", b"1,8,16,8,0,-99"))
    result = run_engine_project(target)
    assert result.status == "unsupported_feature"
    assert not result.hydrographs


class NativeNetworkCase(TypedDict):
    catchment: str
    storm: str
    report_sha256: str
    m: str
    order: list[int]
    native_clock: list[str]
    volumes: list[str]
    peak_times: list[str]
    hydrographs: dict[str, str]


_NATIVE_NETWORKS = cast(
    "dict[str, NativeNetworkCase]",
    json.loads((Path(__file__).parent / "fixtures/cmd-area-free-network.json").read_text(encoding="utf-8")),
)


@pytest.mark.parametrize(
    ("name", "implementation"),
    [(name, "reference") for name in _NATIVE_NETWORKS]
    + [(name, "numba") for name in _NATIVE_NETWORKS if not name.endswith("translation")],
)
def test_native_area_free_networks(tmp_path: Path, name: str, implementation: CmdImplementation) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
    case = _NATIVE_NETWORKS[name]
    par = PAR.replace(b"0.5,1", f"0.5,{case['m']}".encode())
    catg, stm = case["catchment"].encode(), case["storm"].encode()
    run = parse_run_bytes(par, catg, stm)
    assert original_bytes(run.catchment) == catg
    assert original_bytes(run.storm) == stm
    assert from_json(to_json(run.model)) == run.model
    assert parse_design_stm(serialize_design_stm(run.model.storm)).model == run.model.storm
    assert run.model.catchment.subareas == ()
    path = _project(tmp_path, par, stm, catg)
    output = run_engine_project(path, cmd_implementation=implementation, detailed_cmd_diagnostics=False)
    assert output.status == "computed_unvalidated", output.diagnostics
    assert output.control_order == tuple(case["order"])
    assert tuple(map(Decimal, output.physical_time_hours)) == tuple(
        Decimal(raw) - Decimal("0.5") for raw in case["native_clock"]
    )
    series = {f"p{i}": flow.discharge_m3_s for i, flow in enumerate(output.hydrographs, 1)}
    for flow in output.diagnostic_flows:
        if flow.quantity_kind.startswith("translation_"):
            key = f"t{flow.quantity_kind.removeprefix('translation_')[0]}"
        else:
            storage = flow.series_id.removeprefix("storage_").split("_")[0]
            key = f"s{storage}{flow.quantity_kind.removeprefix('storage_')[0]}"
        series[key] = flow.flow_m3_s
    assert series.keys() == case["hydrographs"].keys()
    _assert_native_network_series(case, series)
    if name == "two-storages":
        assert output.python_diagnostics is not None
        states = cast("tuple[dict[str, object], ...]", output.python_diagnostics["fixed_storages"])
        assert [(state["storage_id"], state["control_index_one_based"]) for state in states] == [
            ("storage_1", 3),
            ("storage_2", 6),
        ]
        assert states[0]["inflow_m3_s"] == series["p1"]
        assert states[1]["inflow_m3_s"] == series["p2"]
        assert states[1]["outflow_m3_s"] == series["p3"]


def _assert_native_network_series(case: NativeNetworkCase, series: dict[str, tuple[float, ...]]) -> None:
    for (name, native_q), peak_time, reported_volume in zip(
        case["hydrographs"].items(), case["peak_times"], case["volumes"], strict=True
    ):
        values = series[name]
        comparison = assess_printed_parity(values, native_q.split(), dt_hours=0.5)
        assert comparison.within_print_budget, (name, comparison)
        delta = abs(comparison.predicted_integral_m3 - comparison.native_integral_m3)
        assert delta <= comparison.integral_rounding_bound_m3
        assert comparison.predicted_peak_index == comparison.native_peak_index
        assert Decimal(values.index(max(values))) / 2 == Decimal(peak_time)
        volume = Decimal(reported_volume)
        precision = Decimal(1).scaleb(int(volume.as_tuple().exponent))
        assert abs(Decimal(1800 * math.fsum(values)) - volume) <= precision / 2
