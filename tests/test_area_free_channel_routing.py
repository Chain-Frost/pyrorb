"""Synthetic area-free source and linear routing tests; not new native observations."""

import json
import math
import os
from collections.abc import Callable
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Protocol, TypedDict, cast

import pytest

from pyrorb.cmd_engine import CmdImplementation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import (
    CONSERVATIVE_ADAPTIVE_PROFILE,
    CONSERVATIVE_ADAPTIVE_V2_PROFILE,
    CONSERVATIVE_THETA_PROFILE,
    EngineSelection,
)
from pyrorb.integration import (
    RunInputError,
    RunResult,
    parse_run_bytes,
    prepare_run_model,
    run_conservative_model,
    run_model,
)
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_json import import_rorb_project, write_project
from pyrorb.reach_routing import ReachImplementation, storage_volume
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg, parse_design_stm, serialize_design_stm
from pyrorb.rorb_model import from_json, to_json
from pyrorb.single_storm import ConservativeStormResult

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


def test_independent_area_free_linear_engine(tmp_path: Path) -> None:
    target = _project(tmp_path)
    result = run_engine_project(target, selection=EngineSelection.for_engine("python"))
    assert result.status == "computed_unvalidated", result.diagnostics
    assert tuple(map(Decimal, result.physical_time_hours)) == tuple(map(Decimal, range(49)))
    inlet, outlet = (item.discharge_m3_s for item in result.hydrographs)
    assert inlet == (0.0, 8.0, 16.0, 8.0, 0.0) + (0.0,) * 44
    expected = [0.0]
    for previous, current in pairwise(inlet):
        expected.append(0.6 * expected[-1] + 0.2 * (previous + current))
    assert outlet == pytest.approx(expected, rel=0, abs=1e-12)
    diagnostics = result.python_diagnostics
    assert diagnostics is not None
    assert diagnostics["source_hydrographs_m3_s"] == diagnostics["rainfall_excess_mm"] == ()
    # Zero is the existing float interface's sentinel for absent area-weighted distance.
    assert diagnostics["average_distance_km"] == 0.0
    assert diagnostics["route_factors"] == (4.0,)
    assert _physical_volume(inlet) - _physical_volume(outlet) == pytest.approx(7200 * outlet[-1], abs=1e-8)


def test_missing_prescribed_ordinate_refused() -> None:
    with pytest.raises(RorbFormatError):
        parse_design_stm(STM.replace(b"0,8,16,8,0,-99", b"0,8,16,8,-99"))


def test_area_free_unbalanced_branch_refused() -> None:
    with pytest.raises(RorbFormatError):
        parse_catg(CATG.replace(b"5,4,-99", b"3\n5,4,-99"))


def test_area_free_channel_wet_start_refused(tmp_path: Path) -> None:
    target = _project(tmp_path, stm=STM.replace(b"0,8,16,8,0,-99", b"1,8,16,8,0,-99"))
    for engine in ("python-cmd", "python"):
        result = run_engine_project(target, selection=EngineSelection.for_engine(engine))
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


@pytest.mark.parametrize("name", tuple(_NATIVE_NETWORKS))
def test_engineering_area_free_networks(tmp_path: Path, name: str) -> None:
    case = _NATIVE_NETWORKS[name]
    par = PAR.replace(b"0.5,1", f"0.5,{case['m']}".encode())
    catg, stm = case["catchment"].encode(), case["storm"].encode()
    model = parse_run_bytes(par, catg, stm).model
    prepared = prepare_run_model(model)
    assert prepared.average_distance_km == 0.0
    fresh = run_model(model)
    assert run_model(model, prepared=prepared) == fresh
    assert fresh.numerical.source_hydrographs_m3_s == fresh.numerical.rainfall_excess_mm == ()
    path = _project(tmp_path, par, stm, catg)
    output = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    assert output.status == "computed_unvalidated", output.diagnostics
    assert output.control_order == tuple(case["order"])
    assert tuple(map(Decimal, output.physical_time_hours)) == tuple(
        Decimal(raw) - Decimal("0.5") for raw in case["native_clock"]
    )
    assert tuple(item.discharge_m3_s for item in output.hydrographs) == fresh.numerical.outlets_m3_s
    if name == "area-free-nonlinear":
        _assert_independent_area_free_nonlinear(fresh)
    elif name == "area-free-branches":
        _assert_independent_area_free_branches(fresh)
    elif name == "two-storages":
        first, second = fresh.storages
        incoming, intermediate, terminal = fresh.numerical.outlets_m3_s
        assert first.inflow == incoming
        assert second.inflow == intermediate
        assert second.outflow == terminal
        assert (first.control_index_one_based, second.control_index_one_based) == (3, 6)
    else:
        factors = (4.0, 5 / (3 * 0.15**0.25), 3 / (9 * math.sqrt(0.1)), 0.0)
        assert prepared.route_factors == pytest.approx(factors)
        if name.endswith("translation"):
            (translation,) = fresh.numerical.translations
            assert translation.after == (0.0, *translation.before[:-1])
            assert translation.after == fresh.numerical.outlets_m3_s[-1]
        else:
            assert fresh.numerical.outlets_m3_s[-1] == fresh.numerical.outlets_m3_s[-2]


def _assert_independent_area_free_nonlinear(result: RunResult) -> None:
    inlet, first, terminal = result.numerical.outlets_m3_s
    assert inlet == (0.0, 1.0, 3.0, 8.0, 10.0, 8.0, 4.0, 1.0, 0.0, 0.0, 3.0, 0.0) + (0.0,) * 37
    assert result.numerical.route_factors == (4.0, 7.0)
    for incoming, outgoing, coefficient in ((inlet, first, 2.0), (first, terminal, 3.5)):
        storage = tuple(storage_volume(q, coefficient_k=coefficient, exponent_m=0.8) for q in outgoing)
        for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(incoming), pairwise(outgoing), pairwise(storage), strict=True):
            assert s1 - s0 == pytest.approx(900 * (i0 + i1 - o0 - o1), abs=1e-7, rel=0)


def _assert_independent_area_free_branches(result: RunResult) -> None:
    inlet_a, routed_a, inlet_b, routed_b, joined, terminal = result.numerical.outlets_m3_s
    assert inlet_b == (0.0, 0.0, 2.0, 5.0, 12.0, 6.0, 2.0, 0.0) + (0.0,) * 41
    (storage,) = result.storages
    assert storage.control_index_one_based == 8
    assert storage.inflow == inlet_b
    assert storage.outflow == routed_b
    assert joined == tuple(a + b for a, b in zip(routed_a, routed_b, strict=True))

    def physical_volume(flow: tuple[float, ...]) -> float:
        return 900 * math.fsum(a + b for a, b in pairwise(flow))

    residual = physical_volume(inlet_a) + physical_volume(inlet_b) - physical_volume(terminal)
    # Both independent linear reaches and storage start at zero and retain their final volume.
    assert residual == pytest.approx(5400 * routed_a[-1] + storage.volume[-1] + 7200 * terminal[-1], abs=1e-7)


@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_conservative_area_free_nonlinear_actual_volume_and_sites(profile: str, tmp_path: Path) -> None:
    name = "area-free-nonlinear"
    case = _NATIVE_NETWORKS[name]
    par = PAR.replace(b"0.5,1", f"0.5,{case['m']}".encode())
    catg, stm = case["catchment"].encode(), case["storm"].encode()
    model = parse_run_bytes(par, catg, stm).model
    path = _project(tmp_path, par, stm, catg)
    selection = EngineSelection.for_engine("python", profile)
    output = run_engine_project(path, selection=selection)
    reference = run_engine_project(path)
    assert output.status == reference.status == "computed_unvalidated"
    assert output.physical_time_hours == reference.physical_time_hours
    assert output.control_order == reference.control_order
    assert tuple((g.print_id, g.label) for g in output.hydrographs) == tuple(
        (g.print_id, g.label) for g in reference.hydrographs
    )
    actual = run_conservative_model(
        model, routing_substeps=selection.conservative_substeps, adaptive=selection.adaptive_routing
    )
    numerical = actual.numerical
    assert isinstance(numerical, ConservativeStormResult)
    assert numerical.source_hydrographs_m3_s == ()
    assert math.fsum(v for b in numerical.channel_transfer_balances for v in b.transfer_volume_m3) == 68400
    if selection.adaptive_routing:
        pytest.importorskip("numba")
        compiled = run_engine_project(path, selection=selection, reach_implementation="numba")
        assert compiled.status == output.status
        assert compiled.hydrographs == output.hydrographs
        assert compiled.physical_time_hours == output.physical_time_hours
        assert compiled.diagnostic_flows == output.diagnostic_flows
        assert compiled.python_diagnostics == output.python_diagnostics


def test_adaptive_flux_shape_area_free_against_storage_ode() -> None:
    case = _NATIVE_NETWORKS["area-free-nonlinear"]
    par = PAR.replace(b"0.5,1", f"0.5,{case['m']}".encode())
    model = parse_run_bytes(par, case["catchment"].encode(), case["storm"].encode()).model
    result = run_conservative_model(model, routing_substeps=None, adaptive="flux-shape").numerical
    assert isinstance(result, ConservativeStormResult)
    assert result.routing_method == "conservative-adaptive/2"
    assert result.dt_hours == 0.5
    inlet, first, outlet = result.outlets_m3_s
    assert inlet == (0.0, 1.0, 3.0, 8.0, 10.0, 8.0, 4.0, 1.0, 0.0, 0.0, 3.0, 0.0) + (0.0,) * 37

    # Independent DOP853 reference (rtol=1e-12, atol=1e-14, max step 0.5/64 h).
    # Start both reaches dry and integrate each 0.5 h interval with the inlet above
    # interpolated linearly. With time in hours and storage divided by 3600, the
    # derivatives are Q_inlet - Q1 and Q1 - Q2, where Qi = (Si / ki)**1.25
    # and (k1, k2) = (2, 3.5).
    first_reference = (
        0.0,
        0.070541196,
        0.485602541,
        1.897607099,
        4.213895957,
        5.868838219,
        5.862667531,
        4.639546337,
        3.237056984,
        2.212786388,
        2.023260482,
        1.839670379,
        1.307965026,
        0.950422642,
        0.703987415,
        0.530391789,
        0.405714577,
        0.314604858,
        0.246977728,
        0.196066657,
        0.157244240,
        0.127290687,
        0.103929960,
        0.085529698,
        0.070903495,
        0.059178409,
        0.049704798,
        0.041994071,
        0.035675134,
        0.030463538,
        0.026139372,
        0.022531248,
        0.019504581,
        0.016952935,
        0.014791568,
        0.012952582,
        0.011381249,
        0.010033205,
        0.008872296,
        0.007868905,
        0.006998651,
        0.006241375,
        0.005580329,
        0.005001544,
        0.004493324,
        0.004045830,
        0.003650766,
        0.003301101,
        0.002990865,
    )
    outlet_reference = (
        0.0,
        0.000674823,
        0.015538753,
        0.117730422,
        0.500262402,
        1.244312552,
        2.099872277,
        2.711369163,
        2.944130048,
        2.889194827,
        2.717717511,
        2.580003926,
        2.380793567,
        2.140270530,
        1.894352278,
        1.661190715,
        1.448924594,
        1.260213531,
        1.094841853,
        0.951191783,
        0.827061755,
        0.720108292,
        0.628073271,
        0.548890285,
        0.480724256,
        0.421975409,
        0.371265366,
        0.327415347,
        0.289421940,
        0.256433335,
        0.227727405,
        0.202692198,
        0.180808972,
        0.161637628,
        0.144804338,
        0.129991093,
        0.116926912,
        0.105380461,
        0.095153866,
        0.086077539,
        0.078005829,
        0.070813384,
        0.064392097,
        0.058648538,
        0.053501792,
        0.048881641,
        0.044727021,
        0.040984725,
        0.037608300,
    )
    for site, actual, reference, peak_hours in (
        ("first reach", first, first_reference, 2.5),
        ("outlet", outlet, outlet_reference, 4.0),
    ):
        max_error_ratio = max(abs(q - expected) for q, expected in zip(actual, reference, strict=True)) / max(reference)
        assert max_error_ratio < 0.0005, (site, max_error_ratio)
        assert actual.index(max(actual)) * result.dt_hours == peak_hours, site


@pytest.mark.parametrize(
    ("profile", "implementation"),
    [
        (CONSERVATIVE_THETA_PROFILE, "reference"),
        (CONSERVATIVE_ADAPTIVE_PROFILE, "reference"),
        (CONSERVATIVE_ADAPTIVE_PROFILE, "numba"),
        (CONSERVATIVE_ADAPTIVE_V2_PROFILE, "reference"),
        (CONSERVATIVE_ADAPTIVE_V2_PROFILE, "numba"),
        ("engineering-v1", "numba"),
    ],
)
def test_area_free_transfer_storage_public_diagnostics(
    tmp_path: Path,
    profile: str,
    implementation: ReachImplementation,
) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
    case = _NATIVE_NETWORKS["area-free-branches"]
    par = PAR.replace(b"0.5,1", f"0.5,{case['m']}".encode())
    path = _project(tmp_path, par, case["storm"].encode(), case["catchment"].encode())
    result = run_engine_project(
        path, selection=EngineSelection.for_engine("python", profile), reach_implementation=implementation
    )
    assert result.status == "computed_unvalidated", result.diagnostics
    assert [(flow.series_id, flow.control_index_one_based) for flow in result.diagnostic_flows] == [
        ("storage_1_outflow", 8),
        ("storage_1_inflow", 8),
    ]
    assert result.diagnostic_flows[0].flow_m3_s == result.hydrographs[3].discharge_m3_s
    assert result.diagnostic_flows[1].flow_m3_s == result.hydrographs[2].discharge_m3_s
    if profile != "engineering-v1":
        assert result.python_diagnostics is not None
        assert "fixed_storage_balances" in result.python_diagnostics


@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_area_free_transfer_storage_and_delay_public_dispatch(tmp_path: Path, profile: str) -> None:
    catchment = CATG.replace(b"7\nOutlet", b"16\nBasin\n0,0,2,1,-99\n0,-99\n18,1,-99\n7\nOutlet")
    path = _project(tmp_path, PAR, STM, catchment)
    selected = EngineSelection.for_engine("python", profile)
    result = run_engine_project(path, selection=selected)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    assert "fixed_storage_balances" in result.python_diagnostics
    assert "translation_balances" in result.python_diagnostics
    ordinary = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    assert ordinary.status == "unsupported_feature"
    assert ordinary.diagnostics[0].code == "unsupported_s2_profile"
    if selected.adaptive_routing:
        pytest.importorskip("numba")
        packed = run_engine_project(path, selection=selected, reach_implementation="numba")
        assert packed.status == result.status
        assert packed.hydrographs == result.hydrographs
        assert packed.diagnostic_flows == result.diagnostic_flows
        assert packed.python_diagnostics == result.python_diagnostics


_MIXED_CATG = CATG.replace(b"7\nOutlet", b"16\nBasin\n0,0,2,1,-99\n0,-99\n18,1,-99\n7\nOutlet")
_MIXED_STM = STM.replace(b"1,48,-99", b"1,8,-99")
_MIXED_INLET = (0.0, 8.0, 16.0, 8.0, 0.0, 0.0, 0.0, 0.0, 0.0)


def _assert_mixed_storage_delay(
    numerical: ConservativeStormResult,
    inlet_q: tuple[float, ...],
    reach_q: tuple[float, ...],
    basin_q: tuple[float, ...],
    basin_cumulative_volume: tuple[float, ...],
) -> None:
    shift = round(1 / numerical.dt_hours)
    inlet, terminal = numerical.outlets_m3_s
    assert inlet == inlet_q
    (reach,) = numerical.reach_balances
    (basin,) = numerical.fixed_storage_balances
    (delay,) = numerical.translation_balances
    assert reach.outflow_volume_m3 == basin.continuity.inflow_volume_m3
    assert basin.continuity.outflow_volume_m3 == delay.inflow_volume_m3
    assert delay.outflow_volume_m3 == (0.0,) * shift + delay.inflow_volume_m3[:-shift]
    assert delay.storage_m3 == tuple(
        math.fsum(delay.inflow_volume_m3[max(0, i - shift) : i]) for i in range(len(inlet))
    )
    assert numerical.outlet_interval_volumes_m3[-1] == delay.outflow_volume_m3

    for actual, exact in (
        (basin.inflow_m3_s, reach_q),
        (basin.outflow_m3_s, basin_q),
        (terminal, (0.0,) * shift + basin_q[:-shift]),
    ):
        assert actual.index(max(actual)) == exact.index(max(exact))
        assert actual == pytest.approx(exact, rel=0, abs=5e-4 * max(exact))

    reference_volume = (0.0,) * shift + tuple(b - a for a, b in pairwise(basin_cumulative_volume[:-shift]))
    physical_volume = math.fsum(delay.outflow_volume_m3)
    assert delay.outflow_volume_m3 == pytest.approx(reference_volume, rel=0, abs=5e-4 * max(reference_volume))
    assert physical_volume == pytest.approx(basin_cumulative_volume[-shift - 1], rel=5e-4)
    stored = reach.storage_m3[-1] + basin.continuity.storage_m3[-1] + delay.storage_m3[-1]
    assert stored > 0.0
    assert physical_volume + stored == pytest.approx(115200.0, rel=1e-9)


def test_adaptive_v2_mixed_storage_and_delay_against_linear_solution() -> None:
    model = parse_run_bytes(PAR, _MIXED_CATG, _MIXED_STM).model
    result = run_conservative_model(model, routing_substeps=None, adaptive="flux-shape").numerical
    assert isinstance(result, ConservativeStormResult)
    assert result.dt_hours == 1.0

    def ramp_response(t: int) -> tuple[float, float, float]:
        # Unit-ramp responses of the reach and two-reservoir cascade, and the
        # integral of the cascade response. Both reservoir time constants are 2 h.
        if t <= 0:
            return 0.0, 0.0, 0.0
        decay = math.exp(-t / 2)
        return t - 2 + 2 * decay, t - 4 + (t + 4) * decay, t * t / 2 - 4 * t + 12 - 2 * (t + 6) * decay

    reach_q: list[float] = []
    basin_q: list[float] = []
    cumulative: list[float] = []
    for t in range(len(_MIXED_INLET)):
        a, b, c = (
            8 * x - 16 * y + 8 * z
            for x, y, z in zip(ramp_response(t), ramp_response(t - 2), ramp_response(t - 4), strict=True)
        )
        reach_q.append(a)
        basin_q.append(b)
        cumulative.append(3600 * c)
    _assert_mixed_storage_delay(result, _MIXED_INLET, tuple(reach_q), tuple(basin_q), tuple(cumulative))


def test_conservative_mixed_nonlinear_storage_reporting_limit() -> None:
    catg = _MIXED_CATG.replace(b"0,0,2,1,-99", b"0,0,2,0.8,-99")
    model = parse_run_bytes(PAR, catg, _MIXED_STM).model
    with pytest.raises(RunInputError, match=r"ms=0\.8 with ks >= 2 and timestep <= 0\.5 h"):
        run_conservative_model(model, routing_substeps=None, adaptive="flux-shape")


class _Dop853Result(Protocol):
    success: bool
    y: list[list[float]]


def test_adaptive_v2_mixed_nonlinear_storage_and_delay_against_dop853() -> None:
    scipy_integrate = pytest.importorskip("scipy.integrate")
    solve_ivp = cast("Callable[..., _Dop853Result]", scipy_integrate.solve_ivp)
    par = PAR.replace(b"0.5,1", b"0.5,0.8")
    catg = _MIXED_CATG.replace(b"0,0,2,1,-99", b"0,0,2,0.8,-99").replace(b"18,1,-99", b"18,2,-99")
    stm = b"Test hydrograph\nDESIGN\n0.5,16,-99\n0,8,-99\nInlet pulse\n0,4,8,12,16,12,8,4,0,-99\n"
    model = parse_run_bytes(par, catg, stm).model
    result = run_conservative_model(model, routing_substeps=None, adaptive="flux-shape").numerical
    assert isinstance(result, ConservativeStormResult)
    dt = 0.5
    assert result.dt_hours == dt
    inlet = (0.0, 4.0, 8.0, 12.0, 16.0, 12.0, 8.0, 4.0, 0.0) + (0.0,) * 8

    def reference(rtol: float, atol: float, max_step: float) -> tuple[tuple[float, ...], ...]:
        # Work in discharge-hours. Integrate each linear forcing interval
        # separately. The third state integrates the basin outflow.
        state = (0.0, 0.0, 0.0)
        states = [state]

        def rhs(t: float, y: tuple[float, ...], left: float, right: float) -> tuple[float, float, float]:
            q1 = (max(y[0], 0.0) / 2) ** 1.25
            q2 = (max(y[1], 0.0) / 2) ** 1.25
            return left + (right - left) * t / dt - q1, q1 - q2, q2

        for left, right in pairwise(inlet):
            finished = solve_ivp(
                rhs, (0, dt), state, args=(left, right), method="DOP853", rtol=rtol, atol=atol, max_step=max_step
            )
            assert finished.success
            state = finished.y[0][-1], finished.y[1][-1], finished.y[2][-1]
            states.append(state)
        return (
            tuple((max(s1, 0.0) / 2) ** 1.25 for s1, _, _ in states),
            tuple((max(s2, 0.0) / 2) ** 1.25 for _, s2, _ in states),
            tuple(3600 * volume for _, _, volume in states),
        )

    coarse = reference(1e-10, 1e-12, 1 / 32)
    fine = reference(1e-12, 1e-14, 1 / 64)
    for series, refined in zip(coarse, fine, strict=True):
        assert series == pytest.approx(refined, rel=1e-9, abs=1e-9)
    reach_q, basin_q, cumulative = fine
    _assert_mixed_storage_delay(result, inlet, reach_q, basin_q, cumulative)
