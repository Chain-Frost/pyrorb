"""Independent adaptive routing stability, local accuracy and flux identities."""

import math
from itertools import pairwise
from pathlib import Path

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import CONSERVATIVE_ADAPTIVE_PROFILE, EngineSelection
from pyrorb.integration import run_conservative_model
from pyrorb.project_batch import ProjectEvent, run_project_events
from pyrorb.project_execution import run_project
from pyrorb.project_json import EmbeddedRun, Project, ProjectError, write_project
from pyrorb.reach_routing import (
    ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
    MAX_ADAPTIVE_SUBSTEPS,
    AdaptiveFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
    route_adaptive_reach,
    route_reach,
    storage_volume,
)
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.single_storm import (
    AdaptiveReachBalance,
    Catchment,
    Control,
    Losses,
    PreparedRainfallStorm,
    Storm,
    calculate_prepared_adaptive_storm,
    prepare_catchment,
)


def test_adaptive_rapid_recession_is_nonnegative_and_conservative() -> None:
    source = adaptive_source_flow((0.0, 100.0, 0.0, 0.0))
    k, m, dt = 0.022088353, 0.8, 1.0
    q, steps = route_adaptive_reach(source, coefficient_k=k, exponent_m=m, time_step_hours=dt)
    assert steps.splits > 0
    assert steps.max_segments <= MAX_ADAPTIVE_SUBSTEPS
    assert steps.accepted == sum(map(len, q.intervals))
    assert min(q.samples_m3_s) >= 0
    stored = tuple(storage_volume(x, coefficient_k=k, exponent_m=m) for x in q.samples_m3_s)
    for (old, new), vi, vo in zip(
        pairwise(stored), adaptive_interval_volumes(source, dt), adaptive_interval_volumes(q, dt), strict=True
    ):
        assert new - old == pytest.approx(vi - vo, rel=1e-9, abs=1e-7)
    assert adaptive_interval_volumes(q, dt) != tuple(3600 * dt * (a + b) / 2 for a, b in pairwise(q.samples_m3_s))


def test_dry_and_constant_intervals_need_no_refinement() -> None:
    for source in (adaptive_source_flow((0.0, 0.0, 0.0)), adaptive_source_flow((1.0, 1.0, 1.0))):
        q, steps = route_adaptive_reach(source, coefficient_k=0.5, exponent_m=0.8, time_step_hours=1)
        assert q == source
        assert steps.splits == steps.implicit == 0
        assert steps.accepted == 2
        zero, _ = route_adaptive_reach(source, coefficient_k=0.0, exponent_m=0.8, time_step_hours=1)
        assert zero is source


def test_join_preserves_actual_flux_under_different_partitions() -> None:
    a = AdaptiveFlow((0.0, 4.0), ((FluxSegment(32, 0, 2), FluxSegment(64, 2, 4)),))
    b = AdaptiveFlow(
        (6.0, 0.0),
        ((FluxSegment(16, 6, 4), FluxSegment(32, 4, 2), FluxSegment(64, 2, 0)),),
    )
    total = combine_adaptive_flows(a, b, "overflow")
    assert tuple(s.end for s in total.intervals[0]) == (16, 32, 64)
    assert total.samples_m3_s == (6, 4)
    assert adaptive_interval_volumes(total, 0.25)[0] == pytest.approx(
        adaptive_interval_volumes(a, 0.25)[0] + adaptive_interval_volumes(b, 0.25)[0]
    )


@pytest.mark.parametrize("end", [0, 17, 63, 65])
def test_invalid_dyadic_partition_refuses(end: int) -> None:
    with pytest.raises(RoutingDomainError, match=r"dyadic|cover"):
        AdaptiveFlow((0.0, 1.0), ((FluxSegment(end, 0.0, 1.0),),))


def test_manufactured_linear_decay_accuracy() -> None:
    # Analytical Q=exp(-t/k) under zero forcing and prescribed wet start.
    hours, k = 1.0, 0.3
    flow = AdaptiveFlow((1.0, 0.0), ((FluxSegment(MAX_ADAPTIVE_SUBSTEPS, 0.0, 0.0),),))
    q, work = route_adaptive_reach(flow, coefficient_k=k, exponent_m=1, time_step_hours=hours)
    assert q.samples_m3_s[-1] == pytest.approx(math.exp(-hours / k), rel=0.02)
    assert work.splits > 0
    assert work.implicit == 0


@pytest.mark.parametrize("unprinted", [False, True])
def test_branched_actual_flux_and_prepared_forcing(unprinted: bool) -> None:
    controls = (Control(1, 0.1), Control(7), Control(3), Control(1, 0.2), Control(4), Control(5, 3.0))
    catchment = Catchment(
        controls if unprinted else (*controls, Control(7)), (1.0, 3.0), unprinted_outlet_node=7 if unprinted else None
    )
    prepared = prepare_catchment(catchment, kc=0.5, m=0.8)
    storm = Storm(1.0, 60, (50.0, 50.0), (20.0, 20.0))
    losses = Losses(0, 0)
    result = calculate_prepared_adaptive_storm(prepared, storm, losses=losses)
    assert result.routing_substeps is None
    assert result.max_routing_substeps == MAX_ADAPTIVE_SUBSTEPS
    assert result.routing_method == "conservative-adaptive/1"
    assert all(isinstance(b, AdaptiveReachBalance) for b in result.reach_balances)
    volumes = result.unprinted_outlet_interval_volumes_m3 if unprinted else result.outlet_interval_volumes_m3[-1]
    assert volumes is not None
    assert math.fsum(volumes) + math.fsum(b.storage_m3[-1] for b in result.reach_balances) == pytest.approx(
        80000.0, rel=1e-9
    )
    assert (
        calculate_prepared_adaptive_storm(prepared, PreparedRainfallStorm(1.0, 60, (10.0, 10.0), 2), losses=losses)
        == result
    )


def test_adaptive_profile_dispatch_and_unchanged_explicit_legacy(tmp_path: Path) -> None:
    model = from_json((Path(__file__).parents[1] / "examples/synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    selected = EngineSelection.for_engine("python", CONSERVATIVE_ADAPTIVE_PROFILE)
    path = tmp_path / "adaptive.json"
    write_project(path, Project("adaptive", "explicit", EmbeddedRun(model), engine=selected))
    outcome = run_engine_project(path)
    assert outcome.status == "computed_unvalidated"
    assert outcome.stored_selection == outcome.effective_selection == selected
    compatible = run_engine_project(path, selection=EngineSelection.for_engine("python-cmd"))
    assert compatible.status == "computed_unvalidated"
    assert outcome.physical_time_hours == compatible.physical_time_hours
    assert tuple(h.print_id for h in outcome.hydrographs) == tuple(h.print_id for h in compatible.hydrographs)
    assert all(len(h.discharge_m3_s) == len(outcome.physical_time_hours) for h in outcome.hydrographs)
    assert outcome.effective_inputs["routing_method"] == "conservative-adaptive/1"
    assert outcome.effective_inputs["max_routing_substeps"] == MAX_ADAPTIVE_SUBSTEPS
    assert outcome.effective_inputs["routing_negligible_flow_ratio"] == str(ADAPTIVE_NEGLIGIBLE_FLOW_RATIO)
    expected = run_conservative_model(model, routing_substeps=None, adaptive=True)
    assert outcome.python_diagnostics == expected.numerical.to_diagnostics()
    batch = run_project_events(path, (ProjectEvent("first"),), selection=selected)
    assert batch.succeeded
    assert batch.outcomes[0].hydrographs == outcome.hydrographs
    assert run_engine_project(path, reach_implementation="numba").status == "invalid_input"
    with pytest.raises(ProjectError, match="requires engineering-v1"):
        run_project(path)
    assert EngineSelection.for_engine("python").numerical_profile == "engineering-v1"
    assert EngineSelection().engine == "python-cmd"


def test_adaptive_safe_coarse_step_matches_original() -> None:
    flow = adaptive_source_flow((0.0, 0.0001))
    result, steps = route_adaptive_reach(flow, coefficient_k=10, exponent_m=1, time_step_hours=0.1)
    assert steps.splits == 0
    assert result.samples_m3_s == route_reach(flow.samples_m3_s, coefficient_k=10, exponent_m=1, time_step_hours=0.1)


@pytest.mark.parametrize(
    ("k", "forcing"), [(0.017852892168531302, 1.4831032552612413e-283), (0.0044632230421328255, 3.809349442385165e-259)]
)
def test_vanishing_dry_tail_propagates_actual_flux(k: float, forcing: float) -> None:
    """Observed adverse benchmark inputs, one unrepresentable positive root."""
    source = AdaptiveFlow((0.0, forcing), ((FluxSegment(MAX_ADAPTIVE_SUBSTEPS, forcing, forcing),),))
    step = 0.0078125
    q, work = route_adaptive_reach(source, coefficient_k=k, exponent_m=0.8, time_step_hours=step)
    assert work.precision_steps > 0
    volume = adaptive_interval_volumes(q, step)[0]
    storage = storage_volume(q.samples_m3_s[-1], coefficient_k=k, exponent_m=0.8)
    assert (volume + storage) / adaptive_interval_volumes(source, step)[0] == pytest.approx(1.0, rel=1e-12)


@pytest.mark.parametrize("scale", [1.0, 1e-6, 1e6])
def test_negligible_linear_recession_coarsens_without_losing_volume(scale: float) -> None:
    # The entire input interval is dry, but the initial reach storage is wet.
    # Refinement remains necessary until the actual state is negligible.
    source = AdaptiveFlow((scale, *(0.0 for _ in range(16))), ((FluxSegment(64, 0.0, 0.0),),) * 16)
    q, work = route_adaptive_reach(source, coefficient_k=0.3, exponent_m=1.0, time_step_hours=1.0)
    assert len(q.intervals[0]) > 1
    assert len(q.intervals[-1]) == 1
    assert 0.0 < q.samples_m3_s[-1] < scale * ADAPTIVE_NEGLIGIBLE_FLOW_RATIO
    assert work.implicit > 0
    assert math.fsum(adaptive_interval_volumes(q, 1.0)) + storage_volume(
        q.samples_m3_s[-1], coefficient_k=0.3, exponent_m=1.0
    ) == pytest.approx(storage_volume(scale, coefficient_k=0.3, exponent_m=1.0), rel=1e-12)


def test_aligned_full_grid_and_confluence_overflow() -> None:
    left = AdaptiveFlow((0.0, 64.0), (tuple(FluxSegment(i, float(i - 1), float(i)) for i in range(1, 65)),))
    right = AdaptiveFlow((64.0, 0.0), (tuple(FluxSegment(i, 65.0 - i, 64.0 - i) for i in range(1, 65)),))
    combined = combine_adaptive_flows(left, right, "overflow")
    assert combined.samples_m3_s == (64.0, 64.0)
    assert all(s.left == s.right == 64.0 for s in combined.intervals[0])
    result, work = route_adaptive_reach(combined, coefficient_k=1.0, exponent_m=1.0, time_step_hours=0.5)
    assert result == combined
    assert work.accepted == 64
    assert work.splits == 0
    large = AdaptiveFlow((0.0, 0.0), ((FluxSegment(64, 1e308, 1e308),),))
    with pytest.raises(RoutingNumericalError, match="confluence flux overflowed"):
        combine_adaptive_flows(large, large, "overflow")
