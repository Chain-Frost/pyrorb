"""Routing diagnostic identity and full-series routing invariance."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_batch import main
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg
from pyrorb.rorb_model import RunModel, from_json, to_json
from pyrorb.rorb_readers.output_reader import bind_cmd_diagnostic_columns, bind_output_site_columns
from pyrorb.rorb_readers.readers import read_rorb_bytes

_CATG = b"""PYR4-G three distinct sources
C RORB_GE 002
C #NODES
C 0
C #REACHES
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,2,-99,Reach A Sub-area Alpha
12,3,-99,Reach B Sub-area Beta
3
1,4,-99,Reach C Sub-area Gamma
14
15,1,-99,Reach D
7
Outlet
0
C Sub Area Data
5,13,29,-99
C Impervious Fraction Data
0,-99
"""


def _model(catg: bytes) -> RunModel:
    template = from_json((Path(__file__).parents[1] / "examples" / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(template, RunModel)
    parsed = parse_catg(catg)
    assert original_bytes(parsed) == catg
    storm = replace(
        template.storm,
        timestep_hours=Decimal("0.5"),
        calculation_increments=60,
        percentages=tuple(map(Decimal, (8, 21, 44, 16, 11))),
        depths_mm=tuple(map(Decimal, (19, 37, 64))),
        subarea_ids=("area_1", "area_2", "area_3"),
    )
    parameters = replace(
        template.parameters,
        routing=(replace(template.parameters.routing[0], kc=Decimal(10), m=Decimal("0.8")),),
        losses=(replace(template.parameters.losses[0], initial_loss_mm=Decimal(2), continuing=Decimal(1)),),
    )
    return replace(template, catchment=parsed.model, storm=storm, parameters=parameters)


def _project(tmp_path: Path, model: RunModel, name: str) -> Path:
    path = tmp_path / f"{name}.json"
    write_project(path, Project(name, "explicit", EmbeddedRun(model)))
    return path


def test_diagnostic_taps_observe_ordinary_routing_state(tmp_path: Path) -> None:
    model = _model(_CATG)
    assert from_json(to_json(model)) == model
    ordinary_model = _model(_CATG.replace(b"12,", b"2,").replace(b"\n14\n", b"\n4\n").replace(b"15,", b"5,"))
    path = _project(tmp_path, model, "diagnostics")
    ordinary = run_engine_project(_project(tmp_path, ordinary_model, "ordinary"))
    observed = run_engine_project(path)
    assert observed.status == ordinary.status == "computed_unvalidated"
    assert observed.hydrographs == ordinary.hydrographs
    assert observed.physical_time_hours == ordinary.physical_time_hours
    assert observed.control_order == (1, 12, 3, 1, 14, 15, 7)
    assert not observed.native_raw_time_tokens
    assert not ordinary.diagnostic_flows
    basics = ordinary.python_diagnostics
    assert basics is not None
    a, b, c, d = cast("list[dict[str, object]]", basics["reaches"])
    _, beta, _ = cast("tuple[tuple[float, ...], ...]", basics["source_inflow_m3_s_stored"])
    flows = observed.diagnostic_flows
    assert tuple(flow.flow_m3_s for flow in flows) == (
        a["Q_m3_s_stored"],
        beta,
        b["Q_m3_s_stored"],
        b["inflows_m3_s_stored"],
        c["Q_m3_s_stored"],
        b["Q_m3_s_stored"],
        d["Q_m3_s_stored"],
        d["inflows_m3_s_stored"],
    )
    assert len({flow.flow_m3_s for flow in flows}) == 7
    assert [(f.control_index_one_based, f.subarea_id, f.reach_id) for f in flows] == [
        (2, "area_2", None),
        (2, "area_2", None),
        (2, None, "reach_2"),
        (2, None, "reach_2"),
        (5, None, None),
        (5, None, None),
        (6, None, "reach_4"),
        (6, None, "reach_4"),
    ]
    assert flows[4].branch_subarea_ids == ("area_3",)
    assert flows[5].branch_subarea_ids == ("area_1", "area_2")
    assert all(flow.units == "m3/s" and len(flow.flow_m3_s) == 61 for flow in flows)


def test_diagnostic_cli_compact_mode_and_engine_boundary(tmp_path: Path) -> None:
    path = _project(tmp_path, _model(_CATG), "diagnostics")
    compact = run_engine_project(path, detailed_cmd_diagnostics=False)
    assert compact.status == "computed_unvalidated"
    assert not compact.diagnostic_flows
    assert compact.hydrographs == run_engine_project(path).hydrographs
    assert run_engine_project(path, selection=EngineSelection.for_engine("python")).status == "unsupported_feature"
    compiled = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert compiled.diagnostics[0].code == "cmd_compiled_routing_diagnostics"
    prefix = tmp_path / "results"
    assert main([str(path), str(prefix)]) == 0
    for suffix in (".csv", ".txt", ".json"):
        assert "code14:5:confluence_running_flow" in prefix.with_suffix(suffix).read_text(encoding="utf-8")


def test_diagnostic_source_requires_active_branch() -> None:
    with pytest.raises(RorbFormatError, match="running hydrograph"):
        parse_catg(_CATG.replace(b"1,2,-99", b"12,2,-99"))


def test_cmd_confluence_report_columns_do_not_become_ordinary_prints() -> None:
    source = """RORBWin Output File
Program version 6.44
Time increment (hours)= 0.50
Duration of calculations: 2
Peak discharge,m³/s 9 4
Peak discharge,m³/s 7
Hydrograph summary
Site Description
01 Confluence at d/s end of reach  0   3 - This Branch
02 Confluence at d/s end of reach  0   3 - Prev. Branch
03 Calculated hydrograph, Outlet

Inc Time Hyd002 Hyd003 Hyd001
1 0.50 0 0 0
2 1.00 4 7 9
3 1.50 1 2 1
"""
    document = read_rorb_bytes(source.encode())
    assert [item.quantity_kind for item in bind_cmd_diagnostic_columns(document)] == [
        "confluence_stored_flow",
        "calculated_flow",
        "confluence_running_flow",
    ]
    with pytest.raises(ValueError, match="diagnostic columns"):
        bind_output_site_columns(document, allow_unnamed=True)
    malformed = read_rorb_bytes(source.replace("3 - Prev.", "4 - Prev.").encode())
    with pytest.raises(ValueError, match="Unsupported CMD diagnostic legend"):
        bind_cmd_diagnostic_columns(malformed)
