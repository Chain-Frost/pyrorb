"""Controlled branching-reach magnitude and timestep checks; not native observations."""

from dataclasses import dataclass
from itertools import pairwise
from math import fsum

import pytest

from pyrorb._cmd644.geometry import ReachGeometry
from pyrorb._cmd644.precision import internal_store, safe64
from pyrorb._cmd644.routing import ReachResult
from pyrorb._cmd644.routing import route_reach as route_cmd_reach
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.reach_routing import RoutingNumericalError, linear_source_flow, route_reach

# Two different wet pulses, exact dyadic source ordinates and 31 intervals.
SHAPE_A = (0.0, 0.125, 0.5, 1.0, 0.75, 0.25, 0.0625, 0.0) + (0.0,) * 24
SHAPE_B = (0.0, 0.0, 0.0625, 0.25, 0.5, 0.375, 0.125, 0.0625, 0.0) + (0.0,) * 23
COEFFICIENTS = (0.5, 0.75, 0.625)
EXPONENT = 0.8


def _volume(series: tuple[float, ...], hours: float) -> float:
    return 1800.0 * hours * fsum(left + right for left, right in pairwise(series))


def _source(shape: tuple[float, ...], scale: float) -> tuple[float, ...]:
    return tuple(q * scale for q in shape)


@dataclass(frozen=True, slots=True)
class _EngineeringNetwork:
    source_volume: float
    outlet: tuple[float, ...]
    outlet_volume: float
    storage: float
    floor_volume: float

    @property
    def balance(self) -> float:
        return self.outlet_volume - self.source_volume + self.storage


def _engineering_network(scale: float, base_hours: float, *, substeps: int, floor: bool) -> _EngineeringNetwork:
    hours = base_hours / substeps
    source_a = linear_source_flow(_source(SHAPE_A, scale), substeps=substeps).samples_m3_s
    source_b = linear_source_flow(_source(SHAPE_B, scale), substeps=substeps).samples_m3_s

    def route(incoming: tuple[float, ...], coefficient: float) -> tuple[float, ...]:
        return route_reach(
            incoming, coefficient_k=coefficient, exponent_m=EXPONENT, time_step_hours=hours, recession_floor=floor
        )

    a = route(source_a, COEFFICIENTS[0])
    b = route(source_b, COEFFICIENTS[1])
    junction = tuple(x + y for x, y in zip(a, b, strict=True))
    outlet = route(junction, COEFFICIENTS[2])
    storage = fsum(3600 * k * flow[-1] ** EXPONENT for k, flow in zip(COEFFICIENTS, (a, b, outlet), strict=True))
    # Independently calculate physical volume injected by flooring a negative
    # trapezoidal target. A zero floor is not evidence of hydrograph accuracy.
    floor_volume = fsum(
        max(0.0, -(3600 * k * previous**EXPONENT + 1800 * hours * (left + right - previous)))
        for k, incoming, outgoing in zip(COEFFICIENTS, (source_a, source_b, junction), (a, b, outlet), strict=True)
        for (left, right), previous in zip(pairwise(incoming), outgoing[:-1], strict=True)
    )
    return _EngineeringNetwork(
        _volume(source_a, hours) + _volume(source_b, hours), outlet, _volume(outlet, hours), storage, floor_volume
    )


def _cmd_network(scale: float, hours: float) -> tuple[tuple[ReachResult, ReachResult, ReachResult], float]:
    def route(incoming: tuple[float, ...], index: int, membership: tuple[int, ...]) -> ReachResult:
        coefficient = COEFFICIENTS[index]
        geometry = ReachGeometry(index + 1, 1.0, 1.0, coefficient, 3600.0 * coefficient)
        return route_cmd_reach(incoming, geometry, hours * 3600, membership, exponent=EXPONENT, hours=hours)

    a = route(_source(SHAPE_A, scale), 0, (1,))
    b = route(_source(SHAPE_B, scale), 1, (2,))
    # Same junction store as the CMD-compatible ordered routing implementation.
    junction = tuple(internal_store(safe64(x + y)) for x, y in zip(a.q, b.q, strict=True))
    outlet = route(junction, 2, (1, 2))
    join_volume = _volume(junction, hours) - _volume(a.q, hours) - _volume(b.q, hours)
    return (a, b, outlet), join_volume


@pytest.mark.parametrize("scale", [2.0, 15.0, 110.0, 1000.0, 10000.0])
def test_multiscale_join_and_root_residual_explain_cmd_proxy_balance(scale: float) -> None:
    hours = 0.25
    reaches, join_volume = _cmd_network(scale, hours)
    engineering = _engineering_network(scale, hours, substeps=1, floor=True)
    comparison = assess_cmd_deviation(engineering.outlet, reaches[-1].q, timestep_hours=hours)
    assert comparison.sample_count == len(SHAPE_A)
    assert comparison.peak_index_offset == 0
    # Independent event-level continuity: signed accepted-root residuals,
    # negative-target floor and stored junction addition. Not a parity gate.
    root = fsum(
        reach.duration_seconds * reach.states[step.index].r
        for reach in reaches
        for step in reach.steps
        if step.candidates
    )
    floor = fsum(
        reach.duration_seconds
        * (
            step.target
            - (step.previous_s / reach.duration_seconds + (step.previous_i + step.current_i - step.previous_q) * 0.5)
        )
        for reach in reaches
        for step in reach.steps
    )
    stored = fsum(reach.s[-1] - reach.s[0] for reach in reaches)
    cmd_balance = comparison.cmd_trapezoidal_volume_m3 - engineering.source_volume + stored
    assert cmd_balance == pytest.approx(root + floor + join_volume, rel=1e-9, abs=1e-7)
    assert floor == 0.0
    assert engineering.floor_volume == 0.0
    assert abs(root) > abs(join_volume) * 100
    assert abs(engineering.balance) <= 1e-9 * engineering.source_volume
    assert abs(cmd_balance) > abs(engineering.balance) * 100


@pytest.mark.parametrize("scale", [2.0, 15.0, 110.0, 1000.0, 10000.0])
def test_branched_refinement_preserves_forcing_and_converges_on_common_grid(scale: float) -> None:
    hours = 0.25
    substeps_values = (1, 2, 4, 8, 16)
    results = [_engineering_network(scale, hours, substeps=n, floor=False) for n in substeps_values]
    common = [result.outlet[::n] for result, n in zip(results, substeps_values, strict=True)]
    for result, series in zip(results, common, strict=True):
        assert result.source_volume == results[0].source_volume
        assert len(series) == len(SHAPE_A)
        assert result.floor_volume == 0.0
        assert abs(result.balance) <= 1e-9 * result.source_volume
    differences = [max(abs(a - b) for a, b in zip(left, right, strict=True)) for left, right in pairwise(common)]
    assert all(fine < 0.5 * coarse for coarse, fine in pairwise(differences))


def test_coarse_network_negative_target_floor_is_not_physical_conservation() -> None:
    # A separate hour-scale pulse; strict routing must refuse, not clip or
    # silently change timesteps. The explicit compatibility floor is measured.
    with pytest.raises(RoutingNumericalError, match="reduce the timestep"):
        _engineering_network(1000.0, 1.0, substeps=1, floor=False)
    coarse = _engineering_network(1000.0, 1.0, substeps=1, floor=True)
    fine = _engineering_network(1000.0, 1.0, substeps=16, floor=False)
    assert coarse.source_volume == fine.source_volume
    assert coarse.floor_volume > 0.0
    assert coarse.balance == pytest.approx(coarse.floor_volume, rel=1e-9, abs=1e-6)
    assert fine.floor_volume == 0.0
    assert abs(fine.balance) <= 1e-9 * fine.source_volume
    assert max(coarse.outlet) > max(fine.outlet)
