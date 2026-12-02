"""Independent analytic and wet network controls for the explicit conservative method."""

import math
from itertools import pairwise
from pathlib import Path

import pytest

from pyrorb.integration import run_conservative_model
from pyrorb.reach_routing import (
    ConservativeFlow,
    RoutingDomainError,
    RoutingNumericalError,
    linear_source_flow,
    route_conservative_reach,
    route_reach,
    storage_volume,
)
from pyrorb.rorb_model import RunModel, from_json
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
