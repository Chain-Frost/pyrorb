"""Exact prescribed-inlet native CMD 6.44 comparisons for advanced fixed storage."""

import json
import math
from dataclasses import asdict, dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import groupby, pairwise
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

from pyrorb._cmd644 import routing
from pyrorb._cmd644.models import StorageRating
from pyrorb._cmd644.routing import (
    CandidateRecord,
    State,
    _midpoint_requires_halving,  # pyright: ignore[reportPrivateUsage] -- observe rejected subdivisions
    _one_step,  # pyright: ignore[reportPrivateUsage] -- observe candidate and accepted-step operands
)
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.cmd_engine import CmdImplementation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.integration import parse_run_bytes, prepare_run_model, run_model
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_batch import main as project_batch_main
from pyrorb.project_json import EmbeddedRun, Project, import_rorb_project, write_project
from pyrorb.reach_routing import RoutingNumericalError, route_reach, storage_volume
from pyrorb.regression_metrics import token_interval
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
    native_summary: NotRequired[dict[str, list[str]]]
    peak_storage_elevation: NotRequired[tuple[str, str]]


CASES = cast(
    "dict[str, NativeStorageCase]",
    json.loads((Path(__file__).parent / "fixtures/cmd-prescribed-storage.json").read_text(encoding="utf-8")),
)


@pytest.mark.parametrize("name", tuple(CASES))
@pytest.mark.parametrize("implementation", ["reference", "numba"])
def test_prescribed_fixed_storage_matches_native(
    name: str,
    implementation: CmdImplementation,
    tmp_path: Path,
) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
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
    result = run_engine_project(
        project_file, cmd_implementation=implementation, detailed_cmd_diagnostics=implementation == "reference"
    )
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.control_order == (9, 7, 16, 7)
    assert tuple(map(Decimal, result.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(49))
    outflow, inflow = result.diagnostic_flows
    expected_inlet = tuple(map(float, parsed.model.storm.prescribed_hydrographs[0].discharge_m3_s))
    expected_inlet += (0.0,) * (49 - len(expected_inlet))
    assert inflow.quantity_kind == "storage_inflow"
    assert inflow.flow_m3_s == result.hydrographs[0].discharge_m3_s == expected_inlet
    assert outflow.quantity_kind == "storage_outflow"
    assert outflow.flow_m3_s == result.hydrographs[1].discharge_m3_s
    _assert_native_outflow(case, outflow.flow_m3_s)
    _assert_engineering_wet_linear(name, implementation, expected_inlet, outflow.flow_m3_s)
    if name in ("nonlinear", "wet-nonlinear") and implementation == "reference":
        _assert_engineering_nonlinear(expected_inlet, outflow.flow_m3_s, 4.0 if name == "nonlinear" else 2.0)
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
    if "native_summary" in case:
        _assert_native_summary(case["native_summary"], outflow.flow_m3_s, inflow.flow_m3_s)
    _assert_storage_initial_and_peak_state(name, case, result)
    _assert_advanced_storage_diagnostics(name, result, parsed.model.catchment.storages[0])
    if implementation == "numba":
        _assert_compiled_storage_matches_reference(result, project_file)
        if name == "five-combined":
            assert (
                project_batch_main([str(project_file), str(tmp_path / "report"), "--cmd-implementation", "numba"]) == 0
            )
            assert (tmp_path / "report.csv").is_file()
            assert (
                project_batch_main(
                    [
                        str(project_file),
                        str(tmp_path / "wrong-engine"),
                        "--engine",
                        "python",
                        "--cmd-implementation",
                        "numba",
                    ]
                )
                == 2
            )
            assert not (tmp_path / "wrong-engine.csv").exists()


def _assert_engineering_wet_linear(
    name: str, implementation: CmdImplementation, expected_inlet: tuple[float, ...], proxy: tuple[float, ...]
) -> None:
    if name == "wet-first" and implementation == "reference":
        # This fixture has no subareas; exercise the same independent linear
        # numerical kernel on the matched, fully qualified prescribed inlet.
        engineering = route_reach(expected_inlet, coefficient_k=2.0, exponent_m=1.0, time_step_hours=0.5)
        _assert_native_outflow(CASES[name], engineering)
        assert engineering == pytest.approx(proxy, abs=3e-7, rel=0)
        volume = tuple(storage_volume(q, coefficient_k=2.0, exponent_m=1.0) for q in engineering)
        assert volume[0] == 21600.0
        # For a quiescent inlet the exact trapezoid recurrence is geometric.
        tail_start = max(index for index, value in enumerate(expected_inlet) if value) + 1
        assert engineering[tail_start:] == pytest.approx(
            tuple(engineering[tail_start] * (7 / 9) ** index for index in range(len(engineering) - tail_start))
        )
        for (i0, i1), (o0, o1), (s0, s1) in zip(
            pairwise(expected_inlet), pairwise(engineering), pairwise(volume), strict=True
        ):
            assert s1 - s0 == pytest.approx(900 * (i0 + i1 - o0 - o1), abs=1e-10, rel=0)


def _assert_engineering_nonlinear(incoming: tuple[float, ...], proxy: tuple[float, ...], ks: float) -> None:
    # Both retained no-deficit parametric cases are already checked against
    # native printed tokens above. Compare the secondary proxy without
    # requiring a native print match or changing any native tolerance.
    actual = route_reach(incoming, coefficient_k=ks, exponent_m=0.8, time_step_hours=0.5)
    metrics = assess_cmd_deviation(actual, proxy, timestep_hours=0.5)
    assert metrics.sample_count == 49
    assert metrics.peak_index_offset == 0
    assert metrics.peak_difference_pct is not None
    assert abs(metrics.peak_difference_pct) < 0.27
    assert metrics.max_absolute_ordinate_difference_pct_cmd_peak is not None
    assert metrics.max_absolute_ordinate_difference_pct_cmd_peak < 0.91
    assert metrics.rms_ordinate_difference_pct_cmd_peak is not None
    assert metrics.rms_ordinate_difference_pct_cmd_peak < 0.24
    assert metrics.volume_difference_pct is not None
    assert abs(metrics.volume_difference_pct) < 0.033
    volumes = tuple(storage_volume(q, coefficient_k=ks, exponent_m=0.8) for q in actual)
    assert actual[0] == incoming[0]
    assert all(q >= 0 for q in actual)
    for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(incoming), pairwise(actual), pairwise(volumes), strict=True):
        assert s1 - s0 == pytest.approx(900 * (i0 + i1 - o0 - o1), abs=1e-7, rel=0)


def test_nonlinear_storage_extreme_recession_without_floor_refused() -> None:
    # The parameter gate alone cannot ensure a nonnegative trapezoid target:
    # a finite very large equilibrium inlet followed by abrupt shutoff can
    # produce a negative target even at ks=2, ms=.8, dt=.5.
    with pytest.raises(RoutingNumericalError, match="negative/non-finite routing target"):
        route_reach((1e9, 0.0, 0.0), coefficient_k=2.0, exponent_m=0.8, time_step_hours=0.5)


def _assert_native_outflow(case: NativeStorageCase, outflow: tuple[float, ...]) -> None:
    comparison = assess_printed_parity(outflow, case["outflow"].split(), dt_hours=0.5)
    assert comparison.within_print_budget, comparison
    if case["peak_increment"] is None:
        assert max(outflow) == 0
    else:
        assert comparison.predicted_peak_index + 1 == case["peak_increment"]
        assert comparison.predicted_peak_index == comparison.native_peak_index
    assert (
        abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= comparison.integral_rounding_bound_m3
    )


def _assert_storage_elevation(tokens: tuple[str, str], result: EngineOutcome) -> None:
    assert result.python_diagnostics is not None
    state = cast("dict[str, float]", result.python_diagnostics["fixed_storage"])
    for field, token in zip(("peak_volume_m3", "peak_elevation_m"), tokens, strict=True):
        low, high = token_interval(token)
        assert low <= Fraction(state[field]) <= high


def _assert_native_summary(native: dict[str, list[str]], outflow: tuple[float, ...], inflow: tuple[float, ...]) -> None:
    for i, series in enumerate((outflow, inflow)):
        peak = max(series)
        assert Decimal(series.index(peak)) / 2 == Decimal(native["time"][i])
        for value, field in ((peak, "peak"), (1800 * sum(series), "volume")):
            token = Decimal(native[field][i])
            half_digit = Decimal(1).scaleb(int(token.as_tuple().exponent)) / 2
            assert abs(Decimal(value) - token) <= half_digit


def _assert_compiled_storage_matches_reference(result: EngineOutcome, project_file: Path) -> None:
    reference = run_engine_project(project_file, detailed_cmd_diagnostics=False)
    assert result.hydrographs == reference.hydrographs
    assert result.diagnostic_flows == reference.diagnostic_flows
    assert result.python_diagnostics is not None
    assert reference.python_diagnostics is not None
    assert result.python_diagnostics["fixed_storage"] == reference.python_diagnostics["fixed_storage"]


def _assert_storage_initial_and_peak_state(name: str, case: NativeStorageCase, result: EngineOutcome) -> None:
    if "peak_storage_elevation" in case:
        _assert_storage_elevation(case["peak_storage_elevation"], result)
    if name == "formula-volume-drawdown":
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float | None, ...]]", result.python_diagnostics["fixed_storage"])
        assert state["elevation_m"][:2] == (None, None)
        assert state["volume_m3"][:2] == (-4100, -2300)
    if name == "wet-first":
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        assert state["volume_m3"][0] == 21600
        assert state["inflow_m3_s"][0] == state["outflow_m3_s"][0] == 3
    if name.startswith("wet-start-"):
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        if name == "wet-start-drawdown":
            assert state["volume_m3"][:2] == (-4600, -2800)
            assert state["outflow_m3_s"][:2] == (0, 0)
        else:
            assert state["outflow_m3_s"][0] == state["inflow_m3_s"][0] == 3
            assert state["volume_m3"][0] > 0


def _assert_advanced_storage_diagnostics(name: str, result: EngineOutcome, storage: Storage) -> None:
    if name.startswith("six-"):
        assert len(storage.additional_weirs) == 5
        assert len(storage.additional_pipes) == (5 if name == "six-combined" else 0)
    if name.startswith("max-doc-"):
        assert len(storage.additional_weirs) == 99
        assert len(storage.additional_pipes) == (99 if name == "max-doc-combined" else 0)
    if name.startswith("five-"):
        assert len(storage.additional_weirs) == 4
        assert len(storage.additional_pipes) == (4 if name == "five-combined" else 0)
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        assert max(state["elevation_m"]) > max(float(weir.crest_m) for weir in storage.additional_weirs)
    if name.startswith("multiple-"):
        assert len(storage.additional_weirs) == 1
        if name.startswith("multiple-combined"):
            assert len(storage.additional_pipes) == 1
        if name != "multiple-weirs":
            assert result.python_diagnostics is not None
            state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
            assert max(state["elevation_m"]) > float(storage.additional_weirs[0].crest_m)
    if name.startswith(("nonlinear-drawdown-", "combined-drawdown-", "weir-drawdown-", "tabulated-drawdown-")):
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        cease_to_flow = 5000 if name.startswith(("combined-", "weir-")) else 0
        assert state["volume_m3"][0] == cease_to_flow - 10000
        assert state["volume_m3"][2] < cease_to_flow < state["volume_m3"][3]
        if name.endswith("-elevation"):
            assert state["elevation_m"][0] == (98 if name.startswith(("combined-", "weir-")) else 50)


@pytest.mark.parametrize("implementation", ["reference", "numba"])
def test_prescribed_storage_drawdown_fills_exactly_on_sample(implementation: CmdImplementation, tmp_path: Path) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
    case = CASES["drawdown-volume"]
    (tmp_path / "catchment.catg").write_text(case["catchment"].replace("-10000", "-1800"), encoding="ascii")
    (tmp_path / "storm.stm").write_text(case["storm"], encoding="ascii")
    par_file = tmp_path / "reference.par"
    par_file.write_text(PAR, encoding="ascii")
    project_file = tmp_path / "project.json"
    project = import_rorb_project(
        project_file, identifier="exact-fill", rainfall_profile="legacy-rorb", parameters=par_file
    )
    write_project(project_file, project)
    result = run_engine_project(project_file, cmd_implementation=implementation, detailed_cmd_diagnostics=False)
    assert result.status == "computed_unvalidated"
    assert result.python_diagnostics is not None
    state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
    assert state["volume_m3"][:2] == (-1800.0, 0.0)
    assert state["outflow_m3_s"][:2] == (0.0, 0.0)
    assert state["volume_m3"][2] > 0.0
    assert state["outflow_m3_s"][2] > 0.0


@pytest.mark.parametrize(("name", "initial_elevation"), [("tabulated-kink", 51.0), ("drawdown-volume", 50.0)])
def test_reporting_elevation_table_projects_full_storage_state(
    name: str, initial_elevation: float, tmp_path: Path
) -> None:
    case = CASES[name]
    par_file = tmp_path / "reference.par"
    par_file.write_text(PAR, encoding="ascii")
    (tmp_path / "storm.stm").write_text(case["storm"], encoding="ascii")
    catchment_path = tmp_path / "catchment.catg"
    for last_volume in (3000000, 1):
        catg = case["catchment"].replace("\n0,-99\n7\n", f"\n1,3\n50,-10000,51,0,60,{last_volume},-99\n7\n")
        assert catg != case["catchment"]
        catchment_path.write_text(catg, encoding="ascii")
        destination = tmp_path / f"project-{last_volume}.json"
        project = import_rorb_project(destination, identifier=name, rainfall_profile="legacy-rorb", parameters=par_file)
        write_project(destination, project)
        result = run_engine_project(destination, detailed_cmd_diagnostics=False)
        if last_volume == 1:
            assert result.status == "numerical_error"
            assert result.diagnostics[0].code == "cmd_storage_elevation"
            assert not result.hydrographs
            continue
        assert result.status == "computed_unvalidated"
        assert result.python_diagnostics is not None
        state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
        assert state["elevation_m"][0] == initial_elevation
        assert state["elevation_m"] == pytest.approx(
            tuple(51 + s / (10000 if s < 0 else 3000000 / 9) for s in state["volume_m3"])
        )
        assert assess_printed_parity(state["outflow_m3_s"], case["outflow"].split(), dt_hours=0.5).within_print_budget


def test_combined_outlet_rejects_incorrect_pipe_group_count() -> None:
    catchment = CASES["combined"]["catchment"].replace("0.5,0.2,1", "0.5,0.2,6")
    with pytest.raises(RorbFormatError, match="Pipe group data must match the declared group count"):
        parse_catg(catchment.encode("ascii"))


def test_prescribed_fixed_storage_refuses_first_inflow_above_rating(tmp_path: Path) -> None:
    case = CASES["wet-start-table"]
    storm = case["storm"].replace("3,1,3,8,", "100,1,3,8,")
    (tmp_path / "catchment.catg").write_text(case["catchment"], encoding="ascii")
    (tmp_path / "storm.stm").write_text(storm, encoding="ascii")
    par_file = tmp_path / "reference.par"
    par_file.write_text(PAR, encoding="ascii")
    project_file = tmp_path / "project.json"
    project = import_rorb_project(
        project_file, identifier="above-rating", rainfall_profile="legacy-rorb", parameters=par_file
    )
    write_project(project_file, project)
    result = run_engine_project(project_file)
    assert result.status == "numerical_error"
    assert "outside its rated range" in result.diagnostics[0].message
    assert not result.hydrographs


def test_formula_initial_elevation_below_datum_is_rejected() -> None:
    case = CASES["storage-power-elevation"]
    source = case["catchment"].replace("0,0,4,0.8,-99", "0,64.5,4,0.8,-99")
    with pytest.raises(RorbFormatError, match="below the elevation-storage formula datum"):
        parse_catg(source.encode("ascii"))


@dataclass(frozen=True, slots=True)
class _FluxStep:
    """An attempted substep retained only when the subdivision accepts it."""

    sample: int
    seconds: float
    before: float
    after: float
    previous: State
    candidate: State
    target: float
    limit_fallback: bool

    @property
    def inlet(self) -> float:
        return self.seconds * (self.before + self.after) / 2

    @property
    def outlet(self) -> float:
        return self.seconds * (self.previous.q + self.candidate.q) / 2

    @property
    def residual(self) -> float:
        return self.outlet + (self.candidate.s - self.previous.s) - self.inlet

    @property
    def floor_volume(self) -> float:
        raw = self.previous.s / self.seconds + (self.before + self.after - self.previous.q) / 2
        return (self.target - raw) * self.seconds


def _audit_flux_grid(
    steps: list[_FluxStep], outflow: tuple[float, ...], volume: tuple[float, ...]
) -> tuple[float, ...]:
    effective_inlet = [0.0] * len(outflow)
    for sample, group in groupby(steps, key=lambda row: row.sample):
        rows = tuple(group)
        assert math.fsum(row.seconds for row in rows) == 1800
        assert rows[0].previous.q == outflow[sample - 1]
        assert rows[-1].candidate.q == outflow[sample]
        assert rows[-1].candidate.s == volume[sample]
        effective_inlet[sample - 1] = rows[0].before
        effective_inlet[sample] = rows[-1].after
    for left, right in pairwise(steps):
        assert left.candidate.q == right.previous.q
        assert left.candidate.s == right.previous.s
        assert left.after == pytest.approx(right.before, abs=1e-12)
    for row in steps:
        # Accounting uses endpoint flux and storage, not the solver residual.
        # This comparison subsequently attributes the independently measured imbalance.
        assert row.residual == pytest.approx(row.floor_volume + row.candidate.r * row.seconds, abs=2e-8, rel=0)
    inlet_volume = 1800 * math.fsum((a + b) / 2 for a, b in pairwise(effective_inlet))
    assert math.fsum(row.inlet for row in steps) == pytest.approx(inlet_volume, abs=1e-7, rel=0)
    assert steps[-1].candidate.s == volume[-1]
    return tuple(effective_inlet)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("wet-nonlinear", (102, 54, 56.25, 16.071, 49.896, 0, 0, 0, 74.361)),
        ("wet-start-table", (103, 55, 56.25, 0.920, -2.030, 0, 0, 0, 0.000)),
        ("formula-combined", (97, 49, 56.25, 77.904, 479.313, 0, 0, 0, 447.552)),
        ("formula-volume-drawdown", (87, 40, 112.5, 16.391, 106.106, 0, 0, 0, 118.470)),
        ("formula-elevation-drawdown", (118, 75, 28.125, 8.515, -47.128, 0, 0, 0, -18.638)),
        ("formula-deep-grid", (40, 27, 56.25, 202.273, 208.686, 2, 347.616, 4.213, 348.523)),
        ("deep-explicit-table-discriminator", (40, 27, 56.25, 202.273, 208.686, 2, 347.616, 4.213, 348.523)),
        ("deep-zero-offset-table-discriminator", (40, 28, 56.25, 120.160, -29.636, 0, 0, 120.160, 110.177)),
    ],
)
def test_fixed_storage_continuity_receipt(
    name: str,
    expected: tuple[int, int, float, float, float, int, float, float, float],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # This is an adverse-evidence reproduction, not a conservation acceptance tolerance.
    # Instrument the existing reference path; do not implement a second CMD solver.
    steps: list[_FluxStep] = []
    operands: list[tuple[float, float, StorageRating | None]] = []
    rejected = 0

    def capture_step(
        previous: State,
        before: float,
        current: float,
        a: float,
        dt: float,
        budget: float,
        m: float,
        limit: int,
        sample: int,
        *,
        rating: StorageRating | None = None,
        discharge_first: bool = True,
        storage_interval_seconds: float | None = None,
    ) -> tuple[State, float, tuple[CandidateRecord, ...]]:
        candidate, target, updates = _one_step(
            previous,
            before,
            current,
            a,
            dt,
            budget,
            m,
            limit,
            sample,
            rating=rating,
            discharge_first=discharge_first,
            storage_interval_seconds=storage_interval_seconds,
        )
        assert storage_interval_seconds == 1800
        if not operands:
            operands.append((a, m, rating))
        steps.append(_FluxStep(sample, dt, before, current, previous, candidate, target, not updates[-1].accepted))
        return candidate, target, updates

    def capture_midpoint(
        discharge: float,
        previous: State,
        before: float,
        after: float,
        step: float,
        budget: float,
        coefficient: float,
        exponent: float,
        rating: StorageRating | None,
    ) -> bool:
        nonlocal rejected
        halve = _midpoint_requires_halving(
            discharge, previous, before, after, step, budget, coefficient, exponent, rating
        )
        if halve:
            steps.pop()
            rejected += 1
        return halve

    monkeypatch.setattr(routing, "_one_step", capture_step)
    monkeypatch.setattr(routing, "_midpoint_requires_halving", capture_midpoint)
    case = CASES[name]
    parsed = parse_run_bytes(PAR.encode("ascii"), case["catchment"].encode("ascii"), case["storm"].encode("ascii"))
    project_file = tmp_path / "project.json"
    write_project(project_file, Project(name, "legacy-rorb", EmbeddedRun(parsed.model)))
    result = run_engine_project(project_file, cmd_implementation="reference", detailed_cmd_diagnostics=False)
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.python_diagnostics is not None
    state = cast("dict[str, tuple[float, ...]]", result.python_diagnostics["fixed_storage"])
    _assert_native_outflow(case, state["outflow_m3_s"])
    effective_inlet = _audit_flux_grid(steps, state["outflow_m3_s"], state["volume_m3"])
    fallbacks = [row for row in steps if row.limit_fallback]
    summary = (
        len(steps),
        rejected,
        min(row.seconds for row in steps),
        max(abs(row.residual) for row in steps),
        math.fsum(row.residual for row in steps),
        len(fallbacks),
        math.fsum(row.residual for row in fallbacks),
        math.fsum(row.floor_volume for row in steps),
        math.fsum(row.residual for row in steps if row.before == row.after == 0),
    )
    # 0.0005 m3 is solely the rounding envelope of the retained receipt.
    assert summary == pytest.approx(expected, abs=0.0005, rel=0)
    coefficient, exponent, rating = operands[0]
    receipt = {
        "case": name,
        "native_report_sha256": case["report_sha256"],
        "native_outflow": case["outflow"].split(),
        "coefficient": coefficient,
        "exponent": exponent,
        "rating": None if rating is None else asdict(rating),
        "original_inlet": state["inflow_m3_s"],
        "effective_inlet": effective_inlet,
        "output_discharge": state["outflow_m3_s"],
        "output_storage": state["volume_m3"],
        "summary": summary,
        "accepted_steps": [asdict(row) for row in steps],
    }
    (tmp_path / "continuity-audit.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


@pytest.mark.parametrize(("name", "ks", "ms"), [("wet-first", 2.0, 1.0), ("nonlinear", 4.0, 0.8)])
def test_independent_prescribed_parametric_storage(name: str, ks: float, ms: float, tmp_path: Path) -> None:
    case = CASES[name]
    model = parse_run_bytes(PAR.encode(), case["catchment"].encode(), case["storm"].encode()).model
    prepared = prepare_run_model(model)
    assert prepared.average_distance_km == 0.0
    assert prepared.route_factors == ()
    result = run_model(model, prepared=prepared)
    assert result == run_model(model)
    assert result.numerical.rainfall_excess_mm == result.numerical.source_hydrographs_m3_s == ()
    (storage,) = result.storages
    inlet, outlet = result.numerical.outlets_m3_s
    assert storage.control_index_one_based == 3
    assert storage.inflow == inlet
    assert storage.outflow == outlet
    assert inlet[0] == outlet[0] == (3.0 if name == "wet-first" else 0.0)
    expected_storage = tuple(storage_volume(q, coefficient_k=ks, exponent_m=ms) for q in outlet)
    assert storage.volume == expected_storage
    for (i0, i1), (o0, o1), (s0, s1) in zip(pairwise(inlet), pairwise(outlet), pairwise(storage.volume), strict=True):
        assert s1 - s0 == pytest.approx(900 * (i0 + i1 - o0 - o1), abs=1e-7, rel=0)
    path = tmp_path / "independent-storage.json"
    write_project(path, Project(name, "explicit", EmbeddedRun(model)))
    output = run_engine_project(path, selection=EngineSelection.for_engine("python"))
    assert output.status == "computed_unvalidated", output.diagnostics
    assert tuple(map(Decimal, output.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(49))
    assert tuple(item.discharge_m3_s for item in output.hydrographs) == (inlet, outlet)
    assert tuple(flow.quantity_kind for flow in output.diagnostic_flows) == ("storage_outflow", "storage_inflow")
    assert tuple(flow.flow_m3_s for flow in output.diagnostic_flows) == (outlet, inlet)
