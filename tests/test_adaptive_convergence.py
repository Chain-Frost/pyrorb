"""Manufactured recession solutions at material engineering discharge scales."""

import math
from itertools import pairwise

import pytest

from pyrorb.reach_routing import (
    MAX_ADAPTIVE_SUBSTEPS,
    AdaptiveFlow,
    FluxSegment,
    adaptive_interval_volumes,
    route_adaptive_reach,
)


@pytest.mark.parametrize("initial_q", [1.0, 10.0, 100.0, 1000.0])
@pytest.mark.parametrize("m", [0.5, 0.8, 1.0, 1.2, 2.0])
def test_recession_convergence_and_volume(initial_q: float, m: float) -> None:
    # Scale k so the nondimensional recession time remains the same at each Q.
    k = 2.0 * initial_q ** (1.0 - m)

    def analytical(t: float) -> float:
        if m == 1.0:
            return initial_q * math.exp(-t / k)
        # d(k*Q**m)/dt = -Q with nonnegative finite-time extinction for m > 1.
        base = initial_q ** (m - 1.0) - (m - 1.0) * t / (k * m)
        return base ** (1.0 / (m - 1.0)) if base > 0.0 else 0.0

    errors: list[float] = []
    for n in (16, 32, 64):
        dt = 4.0 / n
        inflow = AdaptiveFlow((initial_q, *((0.0,) * n)), ((FluxSegment(64, 0.0, 0.0),),) * n)
        out, _ = route_adaptive_reach(inflow, coefficient_k=k, exponent_m=m, time_step_hours=dt)
        assert all(a >= b >= 0.0 for a, b in zip(out.samples_m3_s, out.samples_m3_s[1:], strict=False))
        error = max(abs(q - analytical(i * dt)) for i, q in enumerate(out.samples_m3_s))
        errors.append(error / initial_q)
        original_storage = 3600.0 * k * initial_q**m
        final_storage = 3600.0 * k * out.samples_m3_s[-1] ** m
        assert math.fsum(adaptive_interval_volumes(out, dt)) + final_storage == pytest.approx(
            original_storage, rel=1e-9
        )
    # These are manufactured-case bounds, not a universal solver tolerance.
    assert errors[0] < 0.002
    assert errors[-1] < 0.0005
    assert errors[-1] < errors[0] / 3.0


@pytest.mark.parametrize("initial_q", [1.0, 10.0, 100.0, 1000.0])
@pytest.mark.parametrize("m", [0.5, 0.8, 1.0, 1.2])
def test_flux_shape_convergence_on_a_fixed_reporting_clock(initial_q: float, m: float) -> None:
    k = 2.0 * initial_q ** (1.0 - m)
    n, dt = 16, 0.25
    times = tuple(index * dt for index in range(n + 1))
    if m == 1.0:
        exact = tuple(initial_q * math.exp(-t / k) for t in times)
    else:
        exact = tuple(initial_q * (1.0 - (m - 1.0) * t / (2.0 * m)) ** (1.0 / (m - 1.0)) for t in times)
    errors: list[float] = []
    for divisions in (8, 16, 32, MAX_ADAPTIVE_SUBSTEPS):
        # Every subdivision describes the same zero forcing and initial state.
        # Incoming segment boundaries cap integration steps without changing
        # either the reporting times or the local acceptance criterion.
        width = MAX_ADAPTIVE_SUBSTEPS // divisions
        partition = tuple(FluxSegment(end, 0.0, 0.0) for end in range(width, MAX_ADAPTIVE_SUBSTEPS + 1, width))
        inflow = AdaptiveFlow((initial_q, *((0.0,) * n)), (partition,) * n)
        assert adaptive_interval_volumes(inflow, dt) == (0.0,) * n
        out, work = route_adaptive_reach(inflow, coefficient_k=k, exponent_m=m, time_step_hours=dt, flux_shape=True)
        assert work.accepted == n * divisions
        assert work.implicit == work.precision_steps == 0
        assert all(a >= b >= 0.0 for a, b in pairwise(out.samples_m3_s))
        errors.append(max(abs(q - ref) for q, ref in zip(out.samples_m3_s, exact, strict=True)) / initial_q)
        released = math.fsum(adaptive_interval_volumes(out, dt))
        assert released + 3600.0 * k * out.samples_m3_s[-1] ** m == pytest.approx(3600.0 * k * initial_q**m, rel=1e-9)

    # Smooth trapezoidal recession is second order in these controls.
    assert all(fine < 0.3 * coarse for coarse, fine in pairwise(errors))
    assert errors[-1] < 5e-7
