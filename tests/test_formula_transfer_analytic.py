"""Manufactured piecewise-affine withdrawal followed by a linear reservoir.

This is an independent analytical control, not a native CMD observation.
"""

import math
from itertools import pairwise

import pytest

from pyrorb.integration import _require_conservative_system_balance  # pyright: ignore[reportPrivateUsage]
from pyrorb.single_storm import (
    Catchment,
    ConservativeStormResult,
    Control,
    Losses,
    PreparedCatchment,
    Storm,
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    prepare_catchment,
)


def _prepared_network() -> PreparedCatchment:
    return prepare_catchment(
        Catchment(
            (
                Control(9, channel_io_type=1),
                Control(19, channel_io_type=0, channel_io_formula=(0.5, 2.0, 2.0, 1.0)),
                Control(5, 1),
                Control(7),
            ),
            (),
        ),
        kc=1,
        m=1,
    )


def _exact_outlet(peak: float) -> tuple[float, ...]:
    """Integrate k dq/dt + q = i(t), k = 1 h, analytically between inlet kinks."""
    # Downstream of the withdrawal, the inlet rises from zero with slope +1
    # in discharge space above 0.5, reverses at 2, and vanishes at 3.5.
    knots = {0.0, 1.0, 2.0, 3.0, 4.0}
    for threshold in (0.5, 2.0, 3.5):
        if threshold < peak:
            knots.update((threshold / peak, 2.0 - threshold / peak))

    def inlet(hour: float) -> float:
        q = peak * max(0.0, 1.0 - abs(hour - 1.0))
        return max(0.0, min(q - 0.5, 3.5 - q))

    previous = 0.0
    outlet = [previous]
    for left, right in pairwise(sorted(knots)):
        duration = right - left
        slope = (inlet(right) - inlet(left)) / duration
        previous = inlet(right) - slope + (previous - inlet(left) + slope) * math.exp(-duration)
        if right.is_integer():
            outlet.append(previous)
    return tuple(outlet)


def _check_balance(result: ConservativeStormResult, peak: float, downstream_volume: float) -> None:
    # The upstream triangular hydrograph supplies peak * 1800 m³ in each
    # of the first two reporting intervals. The remaining affine pieces
    # form a truncated triangular pulse (peak=3) or a complete one (peak=4).
    source = (peak * 1800,) * 2 + (0.0, 0.0)
    downstream = (downstream_volume,) * 2 + (0.0, 0.0)
    withdrawal = tuple(a - b for a, b in zip(source, downstream, strict=True))
    transfer = result.channel_transfer_balances[1]
    assert transfer.upstream_volume_m3 == pytest.approx(source, abs=1e-9, rel=0)
    assert transfer.downstream_volume_m3 == pytest.approx(downstream, abs=1e-9, rel=0)
    assert transfer.transfer_volume_m3 == pytest.approx(withdrawal, abs=1e-9, rel=0)

    # Check the diagnostic reporting samples independently of substep flux.
    diagnostic = result.channel_transfers[1]
    expected_middle = max(0.0, min(peak - 0.5, 3.5 - peak))
    assert diagnostic.upstream == (0.0, peak, 0.0, 0.0, 0.0)
    assert diagnostic.downstream == (0.0, expected_middle, 0.0, 0.0, 0.0)
    assert diagnostic.transfer == (0.0, peak - expected_middle, 0.0, 0.0, 0.0)
    assert result.dt_hours == 1
    q = result.outlets_m3_s[0]
    assert len(q) == 5
    # Reservoir storage S = 3600 * k * q, where k = 1 h.
    outlet_volume = tuple(v - 3600.0 * (b - a) for v, (a, b) in zip(downstream, pairwise(q), strict=True))
    assert result.outlet_interval_volumes_m3[0] == pytest.approx(outlet_volume, abs=1e-8, rel=0)
    _require_conservative_system_balance(result)


@pytest.mark.parametrize(("peak", "downstream_volume"), [(3.0, 2550.0), (4.0, 2025.0)])
def test_formula_withdrawal_linear_reservoir_fixed_grid_converges(peak: float, downstream_volume: float) -> None:
    prepared = _prepared_network()
    storm = Storm(1, 4, (), ())
    prescribed = ((0, 0, (0.0, peak, 0.0, 0.0, 0.0)),)
    exact = _exact_outlet(peak)
    errors: list[float] = []
    for substeps in (16, 64, 256):
        result = calculate_prepared_conservative_storm(
            prepared, storm, losses=Losses(0, 0), routing_substeps=substeps, prescribed_transfers=prescribed
        )
        _check_balance(result, peak, downstream_volume)
        errors.append(max(abs(a - b) for a, b in zip(result.outlets_m3_s[0], exact, strict=True)) / max(exact))
    # Fourfold step refinement should give approximately sixteenfold
    # error reduction for this piecewise-linear forcing, even when a kink
    # lies off-grid. Keep a margin for the kink projection.
    assert all(a > 12.0 * b for a, b in pairwise(errors))
    assert errors[1] < 3e-5
    assert errors[2] < 2e-6


@pytest.mark.parametrize(("peak", "downstream_volume"), [(3.0, 2550.0), (4.0, 2025.0)])
def test_formula_withdrawal_linear_reservoir_adaptive(peak: float, downstream_volume: float) -> None:
    prepared = _prepared_network()
    storm = Storm(1, 4, (), ())
    prescribed = ((0, 0, (0.0, peak, 0.0, 0.0, 0.0)),)
    result = calculate_prepared_adaptive_storm(prepared, storm, losses=Losses(0, 0), prescribed_transfers=prescribed)
    _check_balance(result, peak, downstream_volume)
    exact = _exact_outlet(peak)
    # This bounded manufactured-case error budget (0.2% of analytical
    # peak) is not a global guarantee of the adaptive local step test.
    assert max(abs(a - b) for a, b in zip(result.outlets_m3_s[0], exact, strict=True)) < 0.002 * max(exact)


@pytest.mark.parametrize("peak", [3.0, 4.0])
def test_formula_withdrawal_linear_reservoir_adaptive_packed(peak: float) -> None:
    pytest.importorskip("numba")
    prepared = _prepared_network()
    storm = Storm(1, 4, (), ())
    prescribed = ((0, 0, (0.0, peak, 0.0, 0.0, 0.0)),)
    reference = calculate_prepared_adaptive_storm(prepared, storm, losses=Losses(0, 0), prescribed_transfers=prescribed)
    compiled = calculate_prepared_adaptive_storm(
        prepared, storm, losses=Losses(0, 0), prescribed_transfers=prescribed, reach_implementation="numba"
    )
    assert compiled == reference
