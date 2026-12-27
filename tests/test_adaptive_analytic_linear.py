"""Analytical controls for the experimental affine linear-storage step."""

import math
from decimal import Decimal, localcontext
from itertools import pairwise

import pytest

from pyrorb.reach_analysis import affine_linear_step, linear_continuous_reference
from pyrorb.reach_routing import RoutingDomainError, RoutingNumericalError


@pytest.mark.parametrize("ratio", [1e-20, 1e-9, 0.125, 0.1250001, 0.5, 2.0, 1000.0, 1e20])
@pytest.mark.parametrize("inputs", [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)])
def test_affine_segment_against_decimal_ode_and_continuity(ratio: float, inputs: tuple[float, float, float]) -> None:
    previous, left, right = inputs
    with localcontext() as context:
        context.prec = 100
        x = Decimal(ratio)
        q0, i0, i1 = map(Decimal, inputs)
        slope = (i1 - i0) / x
        exact_endpoint = i1 - slope + (q0 - i0 + slope) * (-x).exp()
        exact_mean = (i0 + i1) / 2 - (exact_endpoint - q0) / x
    endpoint, mean = affine_linear_step(previous, left, right, coefficient_k=1.0, step_hours=ratio)
    assert endpoint == pytest.approx(float(exact_endpoint), rel=3e-13, abs=0.0)
    assert mean == pytest.approx(float(exact_mean), rel=3e-13, abs=0.0)


def test_endpoints_and_total_volume_match_continuous_reference() -> None:
    samples = (7.0, 7.0, 15.0, 4.0, 2.0, 0.0, 0.0)
    k, hours = 0.7, 0.3
    expected = linear_continuous_reference(samples, coefficient_k=k, time_step_hours=hours)
    actual = [samples[0]]
    mean_outflows: list[float] = []
    intervals = tuple(pairwise(samples))
    for left, right in intervals:
        end, mean = affine_linear_step(actual[-1], left, right, coefficient_k=k, step_hours=hours)
        actual.append(end)
        mean_outflows.append(mean)
    assert actual == pytest.approx(expected, rel=1e-14)
    net_flux_m3 = (
        3600
        * hours
        * math.fsum((left + right) / 2 - mean for (left, right), mean in zip(intervals, mean_outflows, strict=True))
    )
    assert net_flux_m3 == pytest.approx(3600 * k * (actual[-1] - actual[0]), rel=1e-14)


def test_affine_output_cannot_preserve_endpoint_and_mean_during_ramp() -> None:
    end, mean = affine_linear_step(0.0, 0.0, 1.0, coefficient_k=1.0, step_hours=0.1)
    assert 0.0 < mean < end / 2


def test_bypass_steady_and_unrepresentable_inputs() -> None:
    assert affine_linear_step(7.0, 2.0, 8.0, coefficient_k=0.0, step_hours=1.0) == (8.0, 5.0)
    assert affine_linear_step(9.0, 9.0, 9.0, coefficient_k=1.0, step_hours=1.0) == (9.0, 9.0)
    assert affine_linear_step(7.0, 2.0, 8.0, coefficient_k=1e-310, step_hours=1.0) == (8.0, 5.0)
    with pytest.raises(RoutingDomainError, match="finite and nonnegative"):
        affine_linear_step(1.0, -1.0, 1.0, coefficient_k=1.0, step_hours=1.0)
    with pytest.raises(RoutingDomainError, match="duration"):
        affine_linear_step(1.0, 0.0, 1.0, coefficient_k=1.0, step_hours=math.inf)
    with pytest.raises(RoutingNumericalError, match="underflowed"):
        affine_linear_step(1.0, 0.0, 1.0, coefficient_k=1e300, step_hours=1e-300)
