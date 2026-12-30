"""Manufactured recession solutions at material engineering discharge scales."""

import math
from itertools import pairwise

import pytest

from pyrorb.reach_routing import (
    ADAPTIVE_SHAPE_TOLERANCE,
    MAX_ADAPTIVE_SUBSTEPS,
    AdaptiveFlow,
    FluxSegment,
    adaptive_interval_volumes,
    adaptive_source_flow,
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


def _recession_grid(m: float, ratio: float, blocks: int | None) -> tuple[list[float], int, int]:
    """Compare refinement schedules at sixteen fixed hourly reporting times."""
    k = 1.0 / (ratio * m)
    samples = [1.0]
    accepted = refined = 0
    for _ in range(16):
        q = samples[-1]
        # For unforced S = k Q**m, Q'' = (2 - m) Q / (dS/dQ)**2.
        # Estimate the chord error on one 64th of an hour, scaled by event peak.
        tau = k * m * q ** (m - 1.0)
        error = (2.0 - m) * q / (8.0 * (MAX_ADAPTIVE_SUBSTEPS * tau) ** 2)
        count = blocks if blocks is not None else (4 if error > ADAPTIVE_SHAPE_TOLERANCE * samples[0] else 1)
        refined += int(count == 4)
        dt = 1.0 / count
        partition = (FluxSegment(MAX_ADAPTIVE_SUBSTEPS, 0.0, 0.0),)
        inflow = AdaptiveFlow((q, *((0.0,) * count)), (partition,) * count)
        out, work = route_adaptive_reach(inflow, coefficient_k=k, exponent_m=m, time_step_hours=dt, flux_shape=True)
        assert work.implicit == work.precision_steps == 0
        assert all(a >= b > 0.0 for a, b in pairwise(out.samples_m3_s))
        accepted += work.accepted
        samples.append(out.samples_m3_s[-1])
        release = math.fsum(adaptive_interval_volumes(out, dt))
        assert release == pytest.approx(3600.0 * k * (q**m - samples[-1] ** m), rel=1e-8, abs=1e-18)
    return samples, accepted, refined


@pytest.mark.parametrize("m", [0.6, 0.8, 0.9])
@pytest.mark.parametrize("ratio", [1.0, 10.0, 20.0])
def test_selective_nonlinear_recession(m: float, ratio: float) -> None:
    """Compare the whole recession to its analytical solution on the original clock."""
    exact = [(1.0 + (1.0 - m) * ratio * t) ** (1.0 / (m - 1.0)) for t in range(17)]

    def errors(samples: list[float]) -> tuple[float, float]:
        differences = [abs(a - b) for a, b in zip(samples, exact, strict=True)]
        return max(differences), math.sqrt(math.fsum(x * x for x in differences) / len(differences))

    base, base_work, _ = _recession_grid(m, ratio, 1)
    selected, work, refined = _recession_grid(m, ratio, None)
    fine, fine_work, _ = _recession_grid(m, ratio, 4)
    if ratio == 1.0:
        assert refined == 0
        assert selected == base
        assert work == base_work
        return
    assert refined == 1
    maximum, rms = errors(selected)
    fine_maximum, fine_rms = errors(fine)
    assert maximum < 0.2 * errors(base)[0]
    assert maximum == pytest.approx(fine_maximum, rel=1e-8, abs=0.0)
    assert rms <= 1.01 * fine_rms
    assert base_work < work <= fine_work
    if m >= 0.8:
        assert work < fine_work


def test_dry_ramp_needs_a_forcing_check() -> None:
    """A recession indicator vanishes at a dry start even for a stiff inflow ramp."""
    k, m = 0.005, 0.8
    # I(t) = t for one hour. Compare the tick with twice the shortest
    # response time over the forcing range, where trapezoidal decay flips sign.
    fastest = k * m
    blocks = 4 if 2.0 * fastest < 1.0 / MAX_ADAPTIVE_SUBSTEPS else 1
    assert blocks == 4

    def lag(count: int) -> float:
        dt = 1.0 / count
        forcing = adaptive_source_flow(tuple(i * dt for i in range(count + 1)))
        out, _ = route_adaptive_reach(forcing, coefficient_k=k, exponent_m=m, time_step_hours=dt, flux_shape=True)
        assert all(0.0 <= q <= t for q, t in zip(out.samples_m3_s, forcing.samples_m3_s, strict=True))
        q_end = out.samples_m3_s[-1]
        release = math.fsum(adaptive_interval_volumes(out, dt))
        assert release + 3600.0 * k * q_end**m == pytest.approx(1800.0, rel=1e-9)
        return 1.0 - q_end

    # On the final tenth of an hour Q >= 0.8 by monotonicity and storage
    # balance over the preceding 0.1 h. Bound L' = 1 - L / tau for L = t - Q.
    slowest = fastest * 0.8 ** (m - 1.0)
    lower = fastest * (1.0 - math.exp(-0.1 / fastest))
    upper = slowest + (0.9 - slowest) * math.exp(-0.1 / slowest)
    coarse = lag(1)
    selected = lag(blocks)
    assert lower <= selected <= upper
    # Keep the adverse v2 control visible until that profile is requalified.
    assert coarse - upper > upper - lower
