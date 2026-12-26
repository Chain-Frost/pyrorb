"""Paired ordinary-reach diagnostics on a synthetic matched wet input.

These controls are not native observations, acceptance tolerances or a new
regression population. They exercise the existing two routing implementations.
"""

import math
from itertools import pairwise

import pytest

from pyrorb._cmd644.geometry import ReachGeometry
from pyrorb._cmd644.precision import internal_store, store
from pyrorb._cmd644.routing import route_reach as route_cmd_reach
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.reach_routing import RoutingNumericalError, linear_source_flow, route_reach, storage_volume

# The sampled wet forcing is exactly representable in binary32. Its clock and
# routing coefficient are dyadic; only the nonlinear exponent requires rounding.
INFLOW = (0.0, 100.0, 400.0, 1000.0, 3000.0, 6000.0, 10000.0, 8000.0, 4000.0, 1500.0, 200.0, 0.0) + (0.0,) * 52
HOURS = 0.25
COEFFICIENT = 0.125
EXPONENT = 0.8


def _volume(series: tuple[float, ...], hours: float) -> float:
    return 1800.0 * hours * math.fsum(left + right for left, right in pairwise(series))


def _event_balance(inlet: tuple[float, ...], outlet: tuple[float, ...], hours: float) -> float:
    storage_change = storage_volume(outlet[-1], coefficient_k=COEFFICIENT, exponent_m=EXPONENT) - storage_volume(
        outlet[0], coefficient_k=COEFFICIENT, exponent_m=EXPONENT
    )
    return _volume(outlet, hours) - _volume(inlet, hours) + storage_change


def test_matched_wet_reach_residual_and_floor_account_for_cmd_balance() -> None:
    seconds = HOURS * 3600.0
    geometry = ReachGeometry(1, 1.0, 1.0, COEFFICIENT, 3600.0 * COEFFICIENT)
    cmd = route_cmd_reach(INFLOW, geometry, seconds, (1,), exponent=EXPONENT, hours=HOURS)
    engineering = route_reach(
        INFLOW, coefficient_k=COEFFICIENT, exponent_m=EXPONENT, time_step_hours=HOURS, recession_floor=True
    )
    stored_operands = route_reach(
        tuple(map(store, INFLOW)),
        coefficient_k=cmd.coefficient_seconds / 3600.0,
        exponent_m=cmd.exponent,
        time_step_hours=cmd.duration_seconds / 3600.0,
        recession_floor=True,
    )
    difference = assess_cmd_deviation(engineering, cmd.q, timestep_hours=HOURS)
    rounded = assess_cmd_deviation(tuple(map(internal_store, stored_operands)), engineering, timestep_hours=HOURS)
    assert difference.peak_index_offset == 0
    # Isolate external operands and emitted-Q rounding, not internal root
    # rounding. Their combined perturbation is much smaller than the paired
    # discrepancy for this deliberately matched forcing.
    assert 1000.0 * rounded.max_absolute_ordinate_difference_m3_s < difference.max_absolute_ordinate_difference_m3_s

    residuals: list[float] = []
    floors: list[float] = []
    for step in cmd.steps:
        raw = step.previous_s / seconds + (step.previous_i + step.current_i - step.previous_q) * 0.5
        floor = seconds * (step.target - raw)
        residual = seconds * cmd.states[step.index].r
        physical = (
            step.carried_s
            - step.previous_s
            + seconds * (step.previous_q + step.carried_q - step.previous_i - step.current_i) * 0.5
        )
        assert abs(physical - (floor + residual)) < 1e-7
        if step.candidates:
            assert step.candidates[-1].accepted
            assert abs(cmd.states[step.index].r) < cmd.epsilon
        floors.append(floor)
        residuals.append(residual)
    balance = _volume(cmd.q, HOURS) - _volume(INFLOW, HOURS) + cmd.s[-1] - cmd.s[0]
    assert balance == pytest.approx(math.fsum(floors) + math.fsum(residuals), abs=1e-7)
    assert math.fsum(floors) > 0.0
    assert math.fsum(residuals) < 0.0
    assert balance < 0.0

    # Engineering also uses a floor when requested. Independently recover
    # its physical balance from the unfloored trapezoidal target, not the
    # CMD internal states or inclusive native reporting statistic.
    floor_volume = math.fsum(
        max(
            0.0,
            -(
                storage_volume(previous, coefficient_k=COEFFICIENT, exponent_m=EXPONENT)
                + seconds * (left + right - previous) * 0.5
            ),
        )
        for (left, right), previous in zip(pairwise(INFLOW), engineering[:-1], strict=True)
    )
    assert floor_volume > 0.0
    assert _event_balance(INFLOW, engineering, HOURS) == pytest.approx(floor_volume, abs=1e-4)


@pytest.mark.parametrize("substeps", [1, 2, 4, 8, 16])
def test_wet_forcing_refinement_separates_floor_from_physical_balance(substeps: int) -> None:
    # Use the existing interpolation of the same piecewise-linear sampled
    # forcing: no rainfall preparation, resampling losses or horizon change.
    inlet = linear_source_flow(INFLOW, substeps=substeps).samples_m3_s
    hours = HOURS / substeps
    assert inlet[::substeps] == INFLOW
    assert _volume(inlet, hours) == _volume(INFLOW, HOURS)
    if substeps < 4:
        with pytest.raises(RoutingNumericalError, match="reduce the timestep"):
            route_reach(inlet, coefficient_k=COEFFICIENT, exponent_m=EXPONENT, time_step_hours=hours)
        floored = route_reach(
            inlet, coefficient_k=COEFFICIENT, exponent_m=EXPONENT, time_step_hours=hours, recession_floor=True
        )
        assert _event_balance(inlet, floored, hours) > 0.0
    else:
        strict = route_reach(inlet, coefficient_k=COEFFICIENT, exponent_m=EXPONENT, time_step_hours=hours)
        floored = route_reach(
            inlet, coefficient_k=COEFFICIENT, exponent_m=EXPONENT, time_step_hours=hours, recession_floor=True
        )
        assert floored == strict
        assert len(strict[::substeps]) == len(INFLOW)
        assert abs(_event_balance(inlet, strict, hours)) < 1e-9 * _volume(inlet, hours)
