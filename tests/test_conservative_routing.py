"""Independent analytic and wet network controls for the explicit conservative method."""

import json
import math
from dataclasses import replace
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest

from pyrorb.arr_design_batch import run_design_batch
from pyrorb.arr_result_summary import summarize_deterministic_results
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import (
    CONSERVATIVE_ADAPTIVE_PROFILE,
    CONSERVATIVE_ADAPTIVE_V2_PROFILE,
    CONSERVATIVE_THETA_PROFILE,
    EngineSelection,
)
from pyrorb.integration import run_conservative_model
from pyrorb.project_batch import load_event_request, run_project_events
from pyrorb.project_execution import run_project
from pyrorb.project_json import EmbeddedRun, Project, ProjectError, write_project
from pyrorb.reach_routing import (
    ConservativeFlow,
    RoutingDomainError,
    RoutingNumericalError,
    linear_source_flow,
    route_conservative_reach,
    route_reach,
    storage_volume,
)
from pyrorb.rorb_model import CatchmentModel, ControlStep, PrintLocation, Reach, RunModel, SubArea, from_json
from pyrorb.single_storm import (
    Catchment,
    ConservativeReachBalance,
    ConservativeStormResult,
    Control,
    Losses,
    PreparedRainfallStorm,
    Storm,
    calculate_prepared_conservative_storm,
    calculate_prepared_storm,
    prepare_catchment,
)


def test_negative_recession_target_has_no_trapezoidal_root() -> None:
    # Finite operands from the first retained wet refusal; at zero inflow the
    # storage-time target is strictly negative. The original policy stays intact.
    q, k, m = 0.021592576290849957, 0.02208835341365462, 0.8
    assert k * q**m - 0.5 * q < 0.0
    # A sharp wet pulse produces the same failure mechanism without an invalid input.
    with pytest.raises(RoutingNumericalError, match="negative/non-finite"):
        route_reach((0.0, 1.0, 0.0, 0.0), coefficient_k=k, exponent_m=m, time_step_hours=1.0)
    flow = linear_source_flow((0.0, 1.0, 0.0, 0.0), substeps=1)
    out, switches = route_conservative_reach(flow, coefficient_k=k, exponent_m=m, time_step_hours=1.0)
    assert switches > 0
    assert all(math.isfinite(value) and value >= 0 for value in out.samples_m3_s)
    assert out.samples_m3_s[-1] < out.samples_m3_s[-2]
    for i, (incoming, outgoing) in enumerate(zip(flow.interval_means_m3_s, out.interval_means_m3_s, strict=True)):
        change = k * (out.samples_m3_s[i + 1] ** m - out.samples_m3_s[i] ** m)
        assert change == pytest.approx(incoming - outgoing, rel=1e-9, abs=1e-11)


def test_linear_recession_monotone_and_convergent() -> None:
    # Constant zero forcing after t=0 with an initial equilibrium discharge of 1.
    # The independent continuous solution is Q(t)=exp(-t/k).
    k = 0.2
    errors: list[float] = []
    for steps in (8, 16, 32):
        dt = 1.0 / steps
        forcing = ConservativeFlow((1.0,) + (0.0,) * steps, (0.0,) * steps)
        result, switches = route_conservative_reach(forcing, coefficient_k=k, exponent_m=1.0, time_step_hours=dt)
        assert switches == 0
        exact = tuple(math.exp(-i * dt / k) for i in range(steps + 1))
        errors.append(max(abs(a - b) for a, b in zip(result.samples_m3_s, exact, strict=True)))
        assert all(0 <= b <= a for a, b in pairwise(result.samples_m3_s))
        assert dt * math.fsum(result.interval_means_m3_s) == pytest.approx(k * (1 - result.samples_m3_s[-1]))
    assert errors[0] < 0.02
    assert errors[1] < 0.3 * errors[0]
    assert errors[2] < 0.3 * errors[1]
    coarse, switches = route_conservative_reach(
        ConservativeFlow((1.0, 0.0), (0.0,)), coefficient_k=k, exponent_m=1.0, time_step_hours=1.0
    )
    assert switches == 1
    assert coarse.samples_m3_s == pytest.approx((1.0, k / (k + 1.0)))
    assert coarse.interval_means_m3_s == (coarse.samples_m3_s[-1],)


def test_manufactured_nonlinear_full_hydrograph_converges() -> None:
    # Exact Q(t)=2+0.04t², I=Q+d(kQ^m)/dt. Integrate I analytically on each
    # interval instead of duplicating the candidate root or its quadrature.
    k, m = 1.0, 0.8
    errors: list[float] = []
    for dt in (0.5, 0.25, 0.125):
        times = tuple(i * dt for i in range(round(4 / dt) + 1))
        exact = tuple(2 + 0.04 * t * t for t in times)
        samples = tuple(q + k * m * q ** (m - 1) * 0.08 * t for t, q in zip(times, exact, strict=True))
        means = tuple(
            2 + 0.04 * (b**3 - a**3) / (3 * dt) + k * (q1**m - q0**m) / dt
            for (a, b), (q0, q1) in zip(pairwise(times), pairwise(exact), strict=True)
        )
        result, switches = route_conservative_reach(
            ConservativeFlow(samples, means), coefficient_k=k, exponent_m=m, time_step_hours=dt
        )
        assert switches == 0
        errors.append(max(abs(a - b) for a, b in zip(result.samples_m3_s, exact, strict=True)))
    assert errors[0] < 0.002
    assert errors[1] < 0.3 * errors[0]
    assert errors[2] < 0.3 * errors[1]


def _network(*, unprinted: bool = False) -> Catchment:
    controls = (Control(1, 0.1), Control(7), Control(3), Control(1, 0.2), Control(4), Control(5, 3.0))
    return Catchment(
        controls if unprinted else (*controls, Control(7)), (1.0, 3.0), unprinted_outlet_node=7 if unprinted else None
    )


@pytest.mark.parametrize("unprinted", [False, True])
def test_wet_branched_network_preserves_clock_and_conservative_flux(unprinted: bool) -> None:
    prepared = prepare_catchment(_network(unprinted=unprinted), kc=0.5, m=0.8)
    storm = Storm(1.0, 60, (50.0, 50.0), (20.0, 20.0))
    losses = Losses(0.0, 0.0)
    with pytest.raises(RoutingNumericalError, match="negative/non-finite"):
        calculate_prepared_storm(prepared, storm, losses=losses)
    result = calculate_prepared_conservative_storm(prepared, storm, losses=losses, routing_substeps=64)
    assert result.routing_method == "conservative-theta/1"
    assert result.routing_substeps == 64
    assert result.dt_hours == storm.timestep_hours
    assert result.rainfall_excess_mm == ((10.0, 10.0), (10.0, 10.0))
    assert len(result.outlets_m3_s) == (1 if unprinted else 2)
    assert all(len(series) == 61 for series in result.outlets_m3_s)
    terminal = result.unprinted_outlet_m3_s if unprinted else result.outlets_m3_s[-1]
    volumes = result.unprinted_outlet_interval_volumes_m3 if unprinted else result.outlet_interval_volumes_m3[-1]
    assert terminal is not None
    assert volumes is not None
    assert len(terminal) == 61
    assert len(volumes) == 60
    assert all(math.isfinite(q) and q >= 0 for q in terminal)
    assert terminal != result.outlets_m3_s[0]
    for balance in result.reach_balances:
        assert balance.storage_m3[0] == 0.0
        for (old, new), incoming, outgoing in zip(
            pairwise(balance.storage_m3), balance.inflow_volume_m3, balance.outflow_volume_m3, strict=True
        ):
            assert abs((new - old) - (incoming - outgoing)) <= 1e-9 * max(incoming, outgoing, abs(new - old), 1e-12)
    assert math.fsum(volumes) + math.fsum(b.storage_m3[-1] for b in result.reach_balances) == pytest.approx(
        80000.0, rel=1e-9
    )
    for balance, coefficient in zip(result.reach_balances, prepared.reach_coefficients, strict=True):
        assert balance.storage_m3[-1] >= 0.0
        assert coefficient > 0.0
    assert result.reach_balances[-1].storage_m3[-1] == storage_volume(
        terminal[-1], coefficient_k=prepared.reach_coefficients[-1], exponent_m=prepared.m
    )
    # Direct float64 forcing shares the exact source/loss/routing path.
    direct = PreparedRainfallStorm(1.0, 60, (10.0, 10.0), 2)
    assert calculate_prepared_conservative_storm(prepared, direct, losses=losses, routing_substeps=64) == result


def test_explicit_model_api_preserves_print_identity_and_diagnostics() -> None:
    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    model = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    result = run_conservative_model(model, routing_substeps=64)
    assert isinstance(result.numerical, ConservativeStormResult)
    assert result.numerical.routing_substeps == 64
    assert tuple(point.print_id for point in result.prints) == tuple(
        p.identifier for p in model.catchment.print_locations
    )
    assert result.parity_status == "unassessed"
    assert '"routing_method": "conservative-theta/1"' in result.to_json()


@pytest.mark.parametrize("substeps", [0, -1, 257])
def test_invalid_explicit_grid_refuses(substeps: int) -> None:
    with pytest.raises(RoutingDomainError, match="substeps"):
        linear_source_flow((0.0, 1.0), substeps=substeps)


def test_zero_storage_preserves_samples_and_interval_flux() -> None:
    flow = linear_source_flow((0.0, 10.0, 0.0), substeps=4)
    result, switches = route_conservative_reach(flow, coefficient_k=0.0, exponent_m=0.8, time_step_hours=0.25)
    assert result is flow
    assert switches == 0
    assert math.fsum(result.interval_means_m3_s) / 4 == 10.0


def test_reach_balance_refuses_unqualified_continuity() -> None:
    with pytest.raises(RoutingNumericalError, match="continuity exceeds"):
        ConservativeReachBalance((1.0,), (0.5,), (0.0, 0.4), 0)


def test_fixed_256_step_recession_closes_reporting_interval() -> None:
    # Reduced form of the nonlinear cross-ISA reach 3 recession. A storage-scaled
    # solve alone accepted substep defects of one sign across the whole interval.
    substeps = 256
    step = 0.5 / substeps
    k, m = 4.8, 0.9
    initial_outflow, inflow = 35.0, 9.0
    forcing = ConservativeFlow((initial_outflow,) + (inflow,) * substeps, (inflow,) * substeps)
    out, implicit_steps = route_conservative_reach(forcing, coefficient_k=k, exponent_m=m, time_step_hours=step)
    assert implicit_steps == 0
    assert all(inflow < current < previous for previous, current in pairwise(out.samples_m3_s))

    seconds = step * 3600
    incoming = math.fsum(forcing.interval_means_m3_s) * seconds
    outgoing = math.fsum(out.interval_means_m3_s) * seconds
    storage = tuple(storage_volume(q, coefficient_k=k, exponent_m=m) for q in out.samples_m3_s[::substeps])
    ConservativeReachBalance((incoming,), (outgoing,), storage, implicit_steps)


def test_fixed_root_retains_binary64_roundoff_budget_for_steep_storage_law() -> None:
    # This steep power makes adjacent representable discharges farther apart
    # in storage than the flux-scaled residual budget.
    flow = ConservativeFlow((1.0, 0.25), (0.25,))
    k, m, step = 0.5, 32.0, 1e-4
    out, implicit_steps = route_conservative_reach(flow, coefficient_k=k, exponent_m=m, time_step_hours=step)
    assert implicit_steps == 0
    assert 0.25 < out.samples_m3_s[-1] < 1.0
    seconds = step * 3600
    storage = tuple(storage_volume(q, coefficient_k=k, exponent_m=m) for q in out.samples_m3_s)
    ConservativeReachBalance((0.25 * seconds,), (out.interval_means_m3_s[0] * seconds,), storage, implicit_steps)


def test_explicit_workflow_profile_does_not_fallback_on_wet_refusal(tmp_path: Path) -> None:
    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    template = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(template, RunModel)
    catchment = CatchmentModel(
        "Authored wet branched network",
        (SubArea("area_1", Decimal(1)), SubArea("area_2", Decimal(3))),
        (Reach("reach_1", Decimal("0.1")), Reach("reach_2", Decimal("0.2")), Reach("reach_3", Decimal(3))),
        (
            ControlStep(1, subarea_id="area_1", reach_id="reach_1"),
            ControlStep(7, print_id="print_1"),
            ControlStep(3),
            ControlStep(1, subarea_id="area_2", reach_id="reach_2"),
            ControlStep(4),
            ControlStep(5, reach_id="reach_3"),
            ControlStep(7, print_id="print_2"),
        ),
        (PrintLocation("print_1"), PrintLocation("print_2")),
    )
    parameters = replace(
        template.parameters,
        routing=(replace(template.parameters.routing[0], kc=Decimal("0.5"), m=Decimal("0.8")),),
        losses=(replace(template.parameters.losses[0], initial_loss_mm=Decimal(0), continuing=Decimal(0)),),
    )
    storm = replace(
        template.storm,
        timestep_hours=Decimal(1),
        calculation_increments=60,
        percentages=(Decimal(50), Decimal(50)),
        depths_mm=(Decimal(20), Decimal(20)),
        subarea_ids=("area_1", "area_2"),
    )
    model = RunModel(parameters, catchment, storm)
    selected = EngineSelection.for_engine("python", CONSERVATIVE_THETA_PROFILE)
    project = tmp_path / "candidate.json"
    write_project(project, Project("candidate", "explicit", EmbeddedRun(model), engine=selected))
    legacy = run_engine_project(project, selection=EngineSelection.for_engine("python"))
    assert legacy.status == "numerical_error"
    assert legacy.diagnostics[0].code == "solver_numerical"
    assert not legacy.hydrographs
    actual = run_engine_project(project)
    assert actual.status == "computed_unvalidated", actual.diagnostics
    assert actual.stored_selection == actual.effective_selection == selected
    assert actual.effective_inputs["routing_substeps"] == 64
    assert actual.effective_inputs["routing_method"] == "conservative-theta/1"
    expected = run_conservative_model(model, routing_substeps=64)
    assert tuple(graph.discharge_m3_s for graph in actual.hydrographs) == tuple(
        graph.discharge_m3_s for graph in expected.prints
    )
    assert actual.python_diagnostics == expected.numerical.to_diagnostics()
    assert "channel_transfers" not in expected.numerical.to_diagnostics()
    assert actual.physical_time_hours == tuple(str(index) for index in range(61))
    with pytest.raises(ProjectError, match="Legacy run_project requires engineering-v1"):
        run_project(project)
    assert EngineSelection.for_engine("python").numerical_profile == "engineering-v1"
    assert EngineSelection().engine == "python-cmd"


@pytest.mark.parametrize(
    "profile", [CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE]
)
def test_conservative_design_dispatch_and_prepared_event_replay(tmp_path: Path, profile: str) -> None:
    examples = Path(__file__).parents[1] / "examples"
    model = from_json((examples / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    selected = EngineSelection.for_engine("python", profile)
    project = tmp_path / "project.json"
    write_project(project, Project("design_candidate", "explicit", EmbeddedRun(model), engine=selected))
    config = tmp_path / "design.json"
    config.write_text(
        json.dumps(
            {
                "format": "python-runoff-routing-arr2019-design",
                "schema_version": 2,
                "project": str(project),
                "bom_ifd": str(examples / "arr-design-synthetic-ifd.csv"),
                "temporal_patterns": str(examples / "arr-design-synthetic-patterns.csv"),
                "pattern_kind": "point",
                "temporal_region": "SyntheticPoint",
                "arf_region": "South-West Western Australia",
                "catchment_area_km2": "2",
                "durations_min": [60],
                "aep_labels": ["1%"],
                "dry_tail_min": 120,
                "engine": "python",
                "numerical_profile": profile,
                "loss": {"mode": "project_il_cl"},
            }
        ),
        encoding="utf-8",
    )
    result = run_design_batch(config)
    assert result.succeeded
    assert len(result.routed.outcomes) == 10
    for outcome in result.routed.outcomes:
        assert outcome.status == "computed_unvalidated"
        assert outcome.effective_selection == selected
        assert outcome.python_diagnostics is not None
        if selected.adaptive_routing:
            assert outcome.effective_inputs["max_routing_substeps"] == 64
            version = 2 if profile == CONSERVATIVE_ADAPTIVE_V2_PROFILE else 1
            assert outcome.python_diagnostics["routing_method"] == f"conservative-adaptive/{version}"
            assert outcome.effective_inputs["routing_method"] == outcome.python_diagnostics["routing_method"]
            assert outcome.effective_inputs["routing_local_relative_tolerance"] == (
                "0.00025" if version == 2 else "0.001"
            )
        else:
            assert outcome.effective_inputs["routing_substeps"] == 64
            assert outcome.python_diagnostics["routing_method"] == "conservative-theta/1"
    request = tmp_path / "events.json"
    request.write_text(json.dumps(result.event_request), encoding="utf-8")
    events = load_event_request(request)
    replay = run_project_events(project, events[:1], selection=selected)
    assert replay.succeeded
    assert replay.outcomes[0] == result.routed.outcomes[0]
    summary = summarize_deterministic_results(result.effective, json.loads(result.routed.to_json()))
    assert summary.data["engine"] == "python"
    assert summary.data["numerical_profile"] == profile


@pytest.mark.parametrize(("coefficient", "substeps"), [(0.04, 16), (0.005, 64), (0.001, 256)])
def test_ordinary_recession_restarts_from_source_on_original_clock(coefficient: float, substeps: int) -> None:
    prepared = prepare_catchment(Catchment((Control(1, 1), Control(7)), (1.0,)), kc=coefficient, m=1)
    storm = Storm(0.25, 8, (100.0,), (0.9,))
    result = calculate_prepared_storm(prepared, storm, losses=Losses(0, 0))
    assert isinstance(result, ConservativeStormResult)
    assert result.routing_method == "engineering-v1"
    assert result.routing_substeps == substeps
    assert result.dt_hours == 0.25
    assert result.source_hydrographs_m3_s == ((0.0, 1.0, *((0.0,) * 7)),)
    (flow,) = result.outlets_m3_s
    (volumes,) = result.outlet_interval_volumes_m3
    assert len(flow) == 9
    assert len(volumes) == 8
    # Unit triangular pulse. Solve kQ' + Q = I on each linear segment.
    decay = math.exp(-0.25 / coefficient)
    peak_sample = 1 - 4 * coefficient * (1 - decay)
    recession = 4 * coefficient * (1 - decay) ** 2
    expected = (0.0, peak_sample, *(recession * decay**i for i in range(7)))
    assert flow == pytest.approx(expected, rel=0, abs=1e-4)
    assert math.fsum(volumes) + 3600 * coefficient * flow[-1] == pytest.approx(900, rel=0, abs=1e-9)


def test_ordinary_recession_exhaustion_and_delay_refuse_instead_of_clipping() -> None:
    source = Control(1, 1)
    storm = Storm(0.25, 8, (100.0,), (0.9,))
    stiff = prepare_catchment(Catchment((source, Control(7)), (1.0,)), kc=0.0001, m=1)
    with pytest.raises(RoutingNumericalError, match="reduce the timestep"):
        calculate_prepared_storm(stiff, storm, losses=Losses(0, 0))
    delayed = Catchment((source, Control(8, translation_increments=1), Control(7)), (1.0,))
    with pytest.raises(RoutingNumericalError, match="storage or translation"):
        calculate_prepared_storm(prepare_catchment(delayed, kc=0.04, m=1), storm, losses=Losses(0, 0))


@pytest.mark.parametrize(
    ("k", "step", "incoming"),
    [
        (1.0, 1.0, math.ulp(0.0)),
        (0.0044632230421328255, 0.03125, 2.9949093861663356e-265),
        (0.017852892168531302, 0.015625, 5.870263264676715e-253),
    ],
)
def test_fixed_dry_front_transfers_unrepresentable_storage(k: float, step: float, incoming: float) -> None:
    """Retain both adjacent-root failures from the 90-reach nonlinear benchmark."""
    endpoints = (0.0, 2.0 * incoming)
    flow, _ = route_conservative_reach(
        ConservativeFlow(endpoints, (incoming,), (endpoints,)), coefficient_k=k, exponent_m=0.8, time_step_hours=step
    )
    q = flow.samples_m3_s[-1]
    mean = flow.interval_means_m3_s[0]
    assert 0.0 <= q < float.fromhex("0x1p-1022")
    assert k * q**0.8 + step * mean == pytest.approx(step * incoming, rel=1e-12, abs=0.0)
    if q == 0.0:
        assert mean == incoming
    if mean != 0.5 * q:
        assert flow.interval_fluxes_m3_s == ((mean, mean),)


def test_fixed_front_preserves_inflow_between_adjacent_positive_states() -> None:
    """The 256-subdivision front starts this interval one ulp above zero."""
    previous = math.ulp(0.0)
    incoming = 2.8662511600877754e-269
    endpoints = (previous, 2.0 * incoming)
    flow, count = route_conservative_reach(
        ConservativeFlow(endpoints, (incoming,), (endpoints,)),
        coefficient_k=0.0044632230421328255,
        exponent_m=0.8,
        time_step_hours=0.001953125,
    )
    assert flow.samples_m3_s == (previous, previous)
    assert flow.interval_means_m3_s == (incoming,)
    assert flow.interval_fluxes_m3_s == ((incoming, incoming),)
    assert count == 1
