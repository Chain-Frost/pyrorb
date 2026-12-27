"""Residual and refusal controls for the adaptive nonlinear root."""

import math

import pytest

from pyrorb.reach_routing import (
    RoutingNumericalError,
    _adaptive_nonlinear_root,  # pyright: ignore[reportPrivateUsage] -- direct residual and precision checks
    adaptive_source_flow,
    route_adaptive_reach,
)


@pytest.mark.parametrize(
    ("exponent", "expected", "upper_factor"),
    [
        (0.5, 1e-30, 1.01),
        (0.8, 8.0, 4.0),
        (1.2, 1e30, 10.0),
        (1.5, 1e30, 100.0),
        (2.0, 1e30, 100.0),
        (0.8, 1e-240, 10.0),
    ],
)
def test_adaptive_root_preserves_residual_budget(exponent: float, expected: float, upper_factor: float) -> None:
    k, half_step = 0.9, 0.15
    target = k * expected**exponent + half_step * expected
    discharge = _adaptive_nonlinear_root(k, exponent, half_step, target, upper_factor * expected, 0.0, 0.0)
    residual = k * discharge**exponent + half_step * discharge - target

    assert abs(residual) <= max(1e-12 * target, 8.0 * math.ulp(target))
    assert discharge == pytest.approx(expected, rel=3e-12, abs=0.0)


def test_adaptive_root_retains_lower_state_at_adjacent_subnormal_bracket() -> None:
    upper = math.ulp(0.0)
    target = 0.25 * math.sqrt(upper)
    assert _adaptive_nonlinear_root(1.0, 0.5, 0.1, target, upper, 0.0, 0.0) == 0.0


@pytest.mark.parametrize(
    ("exponent", "upper", "message"),
    [(0.8, 0.0, "Unable to bracket"), (2.0, 1e200, "storage-discharge relation overflowed")],
)
def test_adaptive_root_refuses_invalid_brackets(exponent: float, upper: float, message: str) -> None:
    with pytest.raises(RoutingNumericalError, match=message):
        _adaptive_nonlinear_root(1.0, exponent, 0.1, 1.0, upper, 0.0, 0.0)


def test_near_equilibrium_preserves_baseline_partition() -> None:
    # The unguarded Newton shortcut reaches exact equality earlier than
    # Illinois, leading to different downstream grids even on a wet plateau.
    source = adaptive_source_flow((0.0, 1.0, 1.0))
    result, work = route_adaptive_reach(source, coefficient_k=0.01, exponent_m=0.8, time_step_hours=1.0)
    assert tuple(map(len, result.intervals)) == (64, 64)
    assert work.accepted == 128
