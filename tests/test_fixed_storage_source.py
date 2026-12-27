"""Source-only contract for the bounded fixed S-Q profile."""

from dataclasses import replace
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Literal, cast

import pytest

from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import CatgWriterLossError, RorbFormatError, original_bytes, parse_catg, serialize_catg
from pyrorb.rorb_model import (
    ControlCode,
    InitialStorageElevation,
    RunModel,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    VolumeDrawdown,
    from_json,
    to_json,
)

_SOURCE = """Storage source check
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
1,2,-99,Sub-area A
16,Fixed storage
Detention basin
1,0,3
0 0 100 2
100,10,-99,End S-Q table
0,-99,No H-S data
7
Outlet
0
2,-99
0,-99
"""


@pytest.mark.parametrize("code", [6, 16])
def test_storage_round_trips_in_native_order(code: Literal[6, 16]) -> None:
    raw = _SOURCE.replace("16,Fixed", f"{code},Fixed").replace("\n", "\r\n").encode()
    document = parse_catg(raw)
    catchment = document.model
    assert tuple(step.code for step in catchment.controls) == (ControlCode.SOURCE, code, ControlCode.PRINT)
    (storage,) = catchment.storages
    assert storage.identifier == catchment.controls[1].storage_id == "storage_1"
    assert storage.label == "Detention basin"
    assert storage.storage_discharge == (
        (Decimal(0), Decimal(0)),
        (Decimal(100), Decimal(2)),
        (Decimal(100), Decimal(10)),
    )
    assert original_bytes(document) == raw
    assert from_json(to_json(catchment)) == catchment
    with pytest.raises(CatgWriterLossError, match="Edited storage"):
        serialize_catg(catchment)


@pytest.mark.parametrize(
    ("old", "new", "status"),
    [
        ("1,0,3", "1,0,4", "invalid"),
        ("0 0 100 2", "0 1 100 2", "invalid"),
        ("100,10,-99", "99,10,-99", "invalid"),
        ("100,10,-99", "100,2,-99", "invalid"),
        ("0,-99,No H-S", "0,1,No H-S", "invalid"),
        ("1,0,3", "4,0,3", "unsupported"),
        ("1,0,3", "0,0,3", "invalid"),
        ("1,0,3", "1,50,3", "invalid"),
        ("0,-99,No H-S", "1,-99,No H-S", "invalid"),
        ("0,-99,No H-S", "3,-99,No H-S", "unsupported"),
        ("#STORAGES\nC 0", "#STORAGES\nC 1", "unsupported"),
        ("1,2,-99,Sub-area A\n", "", "invalid"),
    ],
)
def test_uncharacterised_or_invalid_storage_is_explicit(old: str, new: str, status: str) -> None:
    with pytest.raises(RorbFormatError) as error:
        parse_catg(_SOURCE.replace(old, new).encode())
    assert error.value.status == status


def _storage_project(path: Path, source: str, *, timestep: Decimal | None = None) -> None:
    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    run = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    catchment = parse_catg(source.encode()).model
    assert len(run.catchment.subareas) == len(catchment.subareas)
    if timestep is not None:
        run = replace(run, storm=replace(run.storm, timestep_hours=timestep))
    project = Project("storage", "legacy-rorb", EmbeddedRun(replace(run, catchment=catchment)))
    write_project(path, project)


def test_python_cmd_refuses_ambiguous_table_storage_before_computation(tmp_path: Path) -> None:
    path = tmp_path / "storage.json"
    _storage_project(path, _SOURCE)
    result = run_engine_project(path)
    assert result.status == "unsupported_feature"
    assert not result.hydrographs
    assert result.diagnostics[0].code == "cmd_storage_rating"


_LINEAR = _SOURCE.replace("1,0,3\n0 0 100 2\n100,10,-99,End S-Q table", "0,0,4,1,-99")


@pytest.mark.parametrize("code", [6, 16])
def test_linear_storage_routes_and_retains_complete_state(tmp_path: Path, code: int) -> None:
    path = tmp_path / "linear.json"
    source = _LINEAR.replace("16,Fixed", f"{code},Fixed")
    _storage_project(path, source)
    model = parse_catg(source.encode()).model
    assert from_json(to_json(model)) == model
    assert model.storages[0].ks == 4
    result = run_engine_project(path, detailed_cmd_diagnostics=False)
    assert result.status == "computed_unvalidated"
    assert result.python_diagnostics is not None
    state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
    incoming = state["inflow_m3_s"]
    outflow = state["outflow_m3_s"]
    volume = state["volume_m3"]
    assert len(incoming) == len(outflow) == len(volume) == len(result.physical_time_hours)
    assert incoming[0] == outflow[0] == volume[0] == 0
    assert max(incoming) > max(outflow) > 0
    assert outflow == result.hydrographs[0].discharge_m3_s
    dt = 3600 * float(result.physical_time_hours[1])
    for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(incoming), pairwise(outflow), pairwise(volume), strict=True):
        assert s1 - s0 == pytest.approx(dt * (i0 + i1 - o0 - o1) / 2, abs=0.005)
    assert tuple(series.quantity_kind for series in result.diagnostic_flows) == (
        ("storage_outflow", "storage_inflow") if code == 16 else ()
    )
    compiled = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    if compiled.status == "unavailable_engine":
        assert compiled.diagnostics[0].code == "cmd_compiled_dependency"
    else:
        assert compiled.status == "computed_unvalidated"
        assert compiled.hydrographs == result.hydrographs
        assert compiled.diagnostic_flows == result.diagnostic_flows


def test_short_storage_coefficient_returns_nonnegative_flow(tmp_path: Path) -> None:
    path = tmp_path / "formula.json"
    _storage_project(path, _LINEAR.replace("4,1", "0.00001,1"))
    result = run_engine_project(path)
    assert result.status == "computed_unvalidated"
    assert all(value >= 0 for value in result.hydrographs[-1].discharge_m3_s)


@pytest.mark.parametrize("spelling", ["-99", "-99.0"])
@pytest.mark.parametrize("tabulated", [False, True])
def test_drawdown_deficit_can_equal_terminator(spelling: str, tabulated: bool) -> None:
    source = (
        _SOURCE.replace("1,0,3", f"1,{spelling},3")
        if tabulated
        else _LINEAR.replace("0,0,4,1,-99", f"0,{spelling},4,1,-99,End S-Q formula")
    )
    raw = source.encode("ascii")
    parsed = parse_catg(raw)
    assert parsed.model.storages[0].drawdown == VolumeDrawdown(Decimal(99))
    assert original_bytes(parsed) == raw
    assert from_json(to_json(parsed.model)) == parsed.model


def test_drawdown_and_elevation_source_round_trips() -> None:
    volume_source = _LINEAR.replace("0,0,4,1", "0,-10000,4,1")
    table_source = _LINEAR.replace("0,0,4,1", "0,50,4,1").replace(
        "0,-99,No H-S data", "1,3\n50,-10000,51,0,60,3000000,-99"
    )
    formula_source = _LINEAR.replace("0,-99,No H-S data", "2,300000,1,51,-99")
    results: list[Storage] = []
    for source in (volume_source, table_source, formula_source):
        data = source.encode()
        parsed = parse_catg(data)
        assert original_bytes(parsed) == data
        assert from_json(to_json(parsed.model)) == parsed.model
        results.append(parsed.model.storages[0])
    volume, table, formula = results
    assert volume.drawdown == VolumeDrawdown(Decimal(10000))
    assert volume.elevation_storage is None
    assert table.drawdown == InitialStorageElevation(Decimal(50))
    assert isinstance(table.elevation_storage, StorageElevationTable)
    assert table.elevation_storage.volume_at(Decimal("50.5")) == Decimal(-5000)
    assert table.elevation_storage.volume_at(Decimal(60)) == Decimal(3000000)
    with pytest.raises(ValueError, match="outside"):
        table.elevation_storage.volume_at(Decimal(61))
    assert formula.drawdown is None
    assert formula.elevation_storage == StorageElevationFormula(Decimal(300000), Decimal(1), Decimal(51))


@pytest.mark.parametrize("initial", ["49", "51", "60", "1e-11"])
def test_initial_elevation_requires_an_in_range_deficit(initial: str) -> None:
    source = _LINEAR.replace("0,0,4,1", f"0,{initial},4,1").replace(
        "0,-99,No H-S data", "1,3\n50,-10000,51,0,60,3000000,-99"
    )
    with pytest.raises(RorbFormatError) as error:
        parse_catg(source.encode())
    assert error.value.status == "invalid"


def test_linear_storage_projects_elevation_from_existing_volume(tmp_path: Path) -> None:
    baseline_path = tmp_path / "linear.json"
    _storage_project(baseline_path, _LINEAR)
    baseline = run_engine_project(baseline_path, detailed_cmd_diagnostics=False)
    path = tmp_path / "elevation.json"
    _storage_project(path, _LINEAR.replace("0,-99,No H-S data", "2,300000,1,51,-99"))
    result = run_engine_project(path, detailed_cmd_diagnostics=False)
    assert result.status == "computed_unvalidated"
    assert result.hydrographs == baseline.hydrographs
    assert result.diagnostic_flows == baseline.diagnostic_flows
    assert result.physical_time_hours == baseline.physical_time_hours
    assert result.python_diagnostics is not None
    assert baseline.python_diagnostics is not None
    state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
    baseline_state = cast("dict[str, tuple[float, ...]]", baseline.python_diagnostics["fixed_storage"])
    assert state["volume_m3"] == baseline_state["volume_m3"]
    assert state["elevation_m"][0] == 51
    assert max(state["elevation_m"]) > 51
    assert state["elevation_m"] == pytest.approx(
        tuple(51 + volume / 300000 for volume in state["volume_m3"]), abs=0.000004, rel=0
    )
    compiled = run_engine_project(path, cmd_implementation="numba")
    assert compiled.status == "unsupported_feature"
    assert compiled.diagnostics[0].code == "cmd_compiled_diagnostics"
    engineering = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    assert engineering.status == "unsupported_feature"
    assert engineering.diagnostics[0].code == "unsupported_s2_profile"


def test_cmd_refuses_unqualified_initial_state(tmp_path: Path) -> None:
    replacement = "0,0,4,1,-99\n1,3\n50,-10000,51,0,60,3000000,-99"
    path = tmp_path / "state.json"
    _storage_project(path, _LINEAR.replace("0,0,4,1,-99\n0,-99", replacement))
    result = run_engine_project(path)
    assert result.status == "unsupported_feature"
    assert result.diagnostics[0].code == "cmd_storage_initial_state"


@pytest.mark.parametrize("code", [6, 16])
@pytest.mark.parametrize("ks", ["0.25", "4"])
def test_engineering_linear_storage_against_cmd_and_balance(tmp_path: Path, code: int, ks: str) -> None:
    path = tmp_path / "linear-engineering.json"
    source = _LINEAR.replace("4,1,-99", f"{ks},1,-99").replace("16,Fixed", f"7\nInlet\n{code},Fixed")
    _storage_project(path, source)
    selected = EngineSelection.for_engine("python")
    engineering = run_engine_project(path, selection=selected)
    proxy = run_engine_project(path, selection=EngineSelection.for_engine("python-cmd"))
    assert engineering.status == proxy.status == "computed_unvalidated"
    assert engineering.effective_selection == selected
    assert engineering.physical_time_hours == proxy.physical_time_hours
    assert engineering.requested_print_ids == proxy.requested_print_ids
    for predicted, reference in zip(engineering.hydrographs, proxy.hydrographs, strict=True):
        assert predicted.print_id == reference.print_id
        assert predicted.discharge_m3_s == pytest.approx(reference.discharge_m3_s, abs=1e-6, rel=0)
        assert predicted.discharge_m3_s.index(max(predicted.discharge_m3_s)) == reference.discharge_m3_s.index(
            max(reference.discharge_m3_s)
        )
    assert engineering.python_diagnostics is not None
    (state,) = cast("tuple[dict[str, tuple[float, ...]], ...]", engineering.python_diagnostics["fixed_storages"])
    incoming, outgoing, volume = (state[key] for key in ("inflow_m3_s", "outflow_m3_s", "storage_m3"))
    assert incoming == engineering.hydrographs[0].discharge_m3_s
    assert outgoing == engineering.hydrographs[1].discharge_m3_s
    assert volume == pytest.approx(tuple(3600 * float(ks) * q for q in outgoing))
    assert incoming[0] == outgoing[0] == volume[0] == 0
    dt = 1800
    for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(incoming), pairwise(outgoing), pairwise(volume), strict=True):
        assert s1 - s0 == pytest.approx(dt * (i0 + i1 - o0 - o1) / 2, abs=1e-10, rel=0)
    assert tuple(series.quantity_kind for series in engineering.diagnostic_flows) == (
        ("storage_outflow", "storage_inflow") if code == 16 else ()
    )
    for predicted, reference in zip(engineering.diagnostic_flows, proxy.diagnostic_flows, strict=True):
        assert predicted.quantity_kind == reference.quantity_kind
        assert predicted.control_index_one_based == reference.control_index_one_based
        assert predicted.flow_m3_s == pytest.approx(reference.flow_m3_s, abs=1e-6, rel=0)
    comparison = assess_cmd_deviation(outgoing, proxy.hydrographs[-1].discharge_m3_s, timestep_hours=0.5)
    assert comparison.peak_index_offset == 0
    assert abs(comparison.peak_difference_m3_s) < 1e-6
    assert abs(comparison.volume_difference_m3) < 0.005
    if ks == "0.25":
        # Delta t = 2ks: the retention weight vanishes exactly.
        assert outgoing[1:] == pytest.approx(tuple((left + right) / 2 for left, right in pairwise(incoming)))


@pytest.mark.parametrize("code", [6, 16])
@pytest.mark.parametrize("ks", ["2", "4"])
def test_engineering_nonlinear_storage_against_proxy_and_balance(tmp_path: Path, code: int, ks: str) -> None:
    path = tmp_path / "nonlinear-engineering.json"
    source = _LINEAR.replace("4,1,-99", f"{ks},0.8,-99").replace("16,Fixed", f"7\nInlet\n{code},Fixed")
    _storage_project(path, source)
    engineering = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    proxy = run_engine_project(path, selection=EngineSelection.for_engine("python-cmd"))
    assert engineering.status == proxy.status == "computed_unvalidated"
    assert engineering.physical_time_hours == proxy.physical_time_hours
    assert engineering.requested_print_ids == proxy.requested_print_ids
    assert engineering.control_order == proxy.control_order
    assert engineering.python_diagnostics is not None
    (state,) = cast("tuple[dict[str, tuple[float, ...]], ...]", engineering.python_diagnostics["fixed_storages"])
    incoming, outgoing, volume = (state[key] for key in ("inflow_m3_s", "outflow_m3_s", "storage_m3"))
    assert incoming == engineering.hydrographs[0].discharge_m3_s
    assert outgoing == engineering.hydrographs[1].discharge_m3_s
    assert volume == pytest.approx(tuple(3600 * float(ks) * q**0.8 for q in outgoing))
    assert incoming[0] == outgoing[0] == volume[0] == 0
    for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(incoming), pairwise(outgoing), pairwise(volume), strict=True):
        assert s1 - s0 == pytest.approx(900 * (i0 + i1 - o0 - o1), abs=1e-7, rel=0)
    assert tuple(series.quantity_kind for series in engineering.diagnostic_flows) == (
        ("storage_outflow", "storage_inflow") if code == 16 else ()
    )
    for actual, proxy_values in zip(
        [item.discharge_m3_s for item in engineering.hydrographs]
        + [item.flow_m3_s for item in engineering.diagnostic_flows],
        [item.discharge_m3_s for item in proxy.hydrographs] + [item.flow_m3_s for item in proxy.diagnostic_flows],
        strict=True,
    ):
        metrics = assess_cmd_deviation(actual, proxy_values, timestep_hours=0.5)
        assert metrics.sample_count == 6
        assert metrics.peak_index_offset == 0
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak is not None
        assert metrics.max_absolute_ordinate_difference_pct_cmd_peak < 2.0
        assert metrics.rms_ordinate_difference_pct_cmd_peak is not None
        assert metrics.rms_ordinate_difference_pct_cmd_peak < 1.0
        assert metrics.peak_difference_pct is not None
        assert abs(metrics.peak_difference_pct) < 2.0
        assert metrics.volume_difference_pct is not None
        assert abs(metrics.volume_difference_pct) < 2.0


@pytest.mark.parametrize(
    "replacement",
    ["0,0,0.1,1,-99", "0,0,4,0.7,-99", "0,0,1,0.8,-99", "0,-100,4,1,-99", "1,0,3\n0,0,12000,3,200000,60,-99"],
)
def test_engineering_unqualified_storage_profiles_refused(tmp_path: Path, replacement: str) -> None:
    path = tmp_path / "unsupported-engineering.json"
    _storage_project(path, _LINEAR.replace("0,0,4,1,-99", replacement))
    selection = EngineSelection.for_engine("python")
    result = run_engine_project(path, selection=selection)
    assert result.effective_selection == selection
    assert result.status == "unsupported_feature"
    assert result.diagnostics[0].code == "unsupported_s2_profile"
    assert result.hydrographs == result.diagnostic_flows == ()


def test_engineering_nonlinear_storage_coarse_step_refused(tmp_path: Path) -> None:
    path = tmp_path / "coarse-storage.json"
    _storage_project(path, _LINEAR.replace("4,1,-99", "2,0.8,-99"), timestep=Decimal(1))
    result = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    assert result.status == "unsupported_feature"
    assert result.diagnostics[0].code == "unsupported_s2_profile"
    assert not result.hydrographs


@pytest.mark.parametrize("profile", ["conservative-theta-64-v1", "conservative-adaptive-v1", "engineering-v1"])
@pytest.mark.parametrize("ms", ["1", "0.8"])
def test_engineering_storage_alternate_implementations_refused(tmp_path: Path, profile: str, ms: str) -> None:
    path = tmp_path / "alternate-engineering.json"
    _storage_project(path, _LINEAR.replace("4,1,-99", f"4,{ms},-99"))
    selection = EngineSelection.for_engine("python", profile)
    result = run_engine_project(
        path, selection=selection, reach_implementation="numba" if profile == "engineering-v1" else "reference"
    )
    assert result.effective_selection == selection
    assert result.status == "unsupported_feature"
    assert result.hydrographs == result.diagnostic_flows == ()
