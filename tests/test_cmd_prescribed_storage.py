"""Exact prescribed-inlet native CMD 6.44 comparisons for advanced fixed storage."""

import json
from decimal import Decimal
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome
from pyrorb.integration import parse_run_bytes
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_json import import_rorb_project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import Storage, from_json, to_json

PAR = """# BEGIN
Cat file :catchment.catg
Stm file :storm.stm
Lumped kc:T
Verbosity:3
Lossmodel:1
Num ISA  :1
ISA 1    :0.5,1
Num burst:1
ISA 1    :0,0
# END
"""


class NativeStorageCase(TypedDict):
    catchment: str
    storm: str
    report_sha256: str
    outflow: str
    peak_increment: int | None


CASES = cast(
    "dict[str, NativeStorageCase]",
    json.loads((Path(__file__).parent / "fixtures/cmd-prescribed-storage.json").read_text(encoding="utf-8")),
)


@pytest.mark.parametrize("name", tuple(CASES))
def test_prescribed_fixed_storage_matches_native(name: str, tmp_path: Path) -> None:
    case = CASES[name]
    catg = case["catchment"].encode("ascii")
    stm = case["storm"].encode("ascii")
    parsed = parse_run_bytes(PAR.encode("ascii"), catg, stm)
    assert original_bytes(parsed.catchment) == catg
    assert original_bytes(parsed.storm) == stm
    assert parsed.model.storm.pluviograph_count == 0
    assert parsed.model.storm.percentages == parsed.model.storm.depths_mm == parsed.model.storm.subarea_ids == ()
    assert from_json(to_json(parsed.model)) == parsed.model
    assert parse_design_stm(serialize_design_stm(parsed.model.storm)).model == parsed.model.storm

    par_file = tmp_path / "reference.par"
    par_file.write_bytes(PAR.encode("ascii"))
    (tmp_path / "catchment.catg").write_bytes(catg)
    (tmp_path / "storm.stm").write_bytes(stm)
    project_file = tmp_path / "project.json"
    project = import_rorb_project(project_file, identifier=name, rainfall_profile="legacy-rorb", parameters=par_file)
    write_project(project_file, project)
    result = run_engine_project(project_file)
    assert result.status == "computed_unvalidated"
    assert result.control_order == (9, 7, 16, 7)
    assert tuple(map(Decimal, result.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(49))
    outflow, inflow = result.diagnostic_flows
    expected_inlet = tuple(map(float, parsed.model.storm.prescribed_hydrographs[0].discharge_m3_s))
    expected_inlet += (0.0,) * (49 - len(expected_inlet))
    assert inflow.quantity_kind == "storage_inflow"
    assert inflow.flow_m3_s == result.hydrographs[0].discharge_m3_s == expected_inlet
    assert outflow.quantity_kind == "storage_outflow"
    assert outflow.flow_m3_s == result.hydrographs[1].discharge_m3_s
    comparison = assess_printed_parity(outflow.flow_m3_s, case["outflow"].split(), dt_hours=0.5)
    assert comparison.within_print_budget
    if case["peak_increment"] is None:
        assert max(outflow.flow_m3_s) == 0
    else:
        assert comparison.predicted_peak_index + 1 == case["peak_increment"]
        assert comparison.predicted_peak_index == comparison.native_peak_index
    assert (
        abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= comparison.integral_rounding_bound_m3
    )
    if name in ("combined", "combined-holdout"):
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        peak = "101.80" if name == "combined" else "101.81"
        assert f"{max(state['elevation_m']):.2f}" == peak
    if name.startswith("drawdown-"):
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        assert state["volume_m3"][0] == (-100000 if name == "drawdown-no-fill" else -10000)
        if name == "drawdown-no-fill":
            assert state["volume_m3"][-1] == -31600
        else:
            assert state["volume_m3"][:3] == (-10000, -8200, -2800)
            assert state["volume_m3"][3] > 0
        if name == "drawdown-elevation":
            assert state["elevation_m"][0] == 50
            assert state["elevation_m"][3] > 51
    _assert_advanced_storage_diagnostics(name, result, parsed.model.catchment.storages[0])


def _assert_advanced_storage_diagnostics(name: str, result: EngineOutcome, storage: Storage) -> None:
    if name.startswith("multiple-"):
        assert len(storage.additional_weirs) == 1
        if name.startswith("multiple-combined"):
            assert len(storage.additional_pipes) == 1
        if name != "multiple-weirs":
            assert result.python_diagnostics is not None
            state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
            assert max(state["elevation_m"]) > float(storage.additional_weirs[0].crest_m)
    if name.startswith(("nonlinear-drawdown-", "combined-drawdown-")):
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        cease_to_flow = 5000 if name.startswith("combined-") else 0
        assert state["volume_m3"][0] == cease_to_flow - 10000
        assert state["volume_m3"][2] < cease_to_flow < state["volume_m3"][3]
        if name.endswith("-elevation"):
            assert state["elevation_m"][0] == (98 if name.startswith("combined-") else 50)


def test_combined_outlet_rejects_third_pipe_group() -> None:
    catchment = CASES["combined"]["catchment"].replace("0.5,0.2,1", "0.5,0.2,3")
    with pytest.raises(RorbFormatError, match="Only up to two pipe groups"):
        parse_catg(catchment.encode("ascii"))


@pytest.mark.parametrize("profile", ["linear", "nonlinear", "weir"])
def test_prescribed_fixed_storage_refuses_wet_initial_inflow(profile: str, tmp_path: Path) -> None:
    case = CASES["nonlinear" if profile == "linear" else profile]
    catg = case["catchment"]
    if profile == "linear":
        catg = catg.replace("0,0,4,0.8,-99", "0,0,4,1,-99")
    stm = case["storm"].replace("0,1,3,8,", "10,1,3,8,")
    par_file = tmp_path / "reference.par"
    par_file.write_bytes(PAR.encode("ascii"))
    (tmp_path / "catchment.catg").write_bytes(catg.encode("ascii"))
    (tmp_path / "storm.stm").write_bytes(stm.encode("ascii"))
    project_file = tmp_path / "project.json"
    project = import_rorb_project(project_file, identifier=profile, rainfall_profile="legacy-rorb", parameters=par_file)
    write_project(project_file, project)
    result = run_engine_project(project_file)
    assert result.status == "numerical_error"
    assert result.diagnostics[0].code == "cmd_arithmetic"
    assert "dry first inlet sample" in result.diagnostics[0].message
    assert not result.hydrographs
