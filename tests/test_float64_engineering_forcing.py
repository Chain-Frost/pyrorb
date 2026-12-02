"""Direct binary64 rainfall forcing through the existing engineering solver."""

from __future__ import annotations

import math
from decimal import Decimal

import pytest

from pyrorb.arr_float64 import Float64Pattern
from pyrorb.arr_preparation import engineering_storm_from_float64, prepare_float64_result
from pyrorb.engineering_batch import ExplicitEvent, run_explicit_batch
from pyrorb.single_storm import Catchment, Control, Losses, PreparedRainfallStorm, Storm, prepare_catchment


def test_prepared_complete_storm_preserves_bins_and_continuity() -> None:
    rainfall = prepare_float64_result(
        Float64Pattern.from_admitted((Decimal(25), Decimal(75))),
        Decimal(8),
        0.5,
        preburst_pattern=Float64Pattern.from_admitted((Decimal(100), Decimal(0))),
        preburst_depth_mm=Decimal(2),
    )
    storm = engineering_storm_from_float64(rainfall, timestep_min=30, calculation_increments=32, subarea_count=1)
    assert storm.rainfall_mm == (2.0, 0.0, 1.0, 3.0)
    catchment = prepare_catchment(Catchment((Control(1, 2.0), Control(7)), (1.0,)), kc=0.5, m=1.0)
    losses = Losses(2.5, 0.2)
    event = ExplicitEvent("direct", storm, losses)
    result = run_explicit_batch(catchment, (event,))[0]
    assert result.status == "computed_unvalidated"
    assert result.result is not None
    numerical = result.result
    assert numerical.rainfall_excess_mm[0] == pytest.approx((0.0, 0.0, 0.4, 2.9))
    discharge = numerical.outlets_m3_s[0]
    assert len(discharge) == 33
    assert discharge[0] == 0
    volume = math.fsum((left + right) * 900 for left, right in zip(discharge[:-1], discharge[1:], strict=True))
    terminal_storage = 3600 * catchment.reach_coefficients[0] * discharge[-1]
    assert volume + terminal_storage == pytest.approx(3300, rel=1e-9, abs=1e-7)
    assert run_explicit_batch(catchment, (event,))[0] == result


def test_direct_forcing_matches_existing_explicit_event() -> None:
    catchment = prepare_catchment(Catchment((Control(1, 2.0), Control(7)), (2.0,)), kc=0.5, m=1.0)
    losses = Losses(0.5, 0.2)
    direct = ExplicitEvent("direct", PreparedRainfallStorm(0.5, 20, (1.0, 3.0), 1), losses)
    represented = ExplicitEvent("represented", Storm(0.5, 20, (25.0, 75.0), (4.0,)), losses)
    first, second = run_explicit_batch(catchment, (direct, represented))
    assert first.status == second.status == "computed_unvalidated"
    assert first.result == second.result


@pytest.mark.parametrize(
    "storm",
    [
        PreparedRainfallStorm(0.5, 2, (), 1),
        PreparedRainfallStorm(0.5, 2, (1.0,), 2),
        PreparedRainfallStorm(0.5, 1, (1.0, 3.0), 1),
        PreparedRainfallStorm(0.5, 2, (-1.0,), 1),
        PreparedRainfallStorm(0.5, 2, (math.inf,), 1),
    ],
)
def test_direct_invalid_forcing_is_not_routed(storm: PreparedRainfallStorm) -> None:
    catchment = prepare_catchment(Catchment((Control(1, 2.0), Control(7)), (1.0,)), kc=0.5, m=1.0)
    result = run_explicit_batch(catchment, (ExplicitEvent("invalid", storm, Losses(0.5, 0.2)),))[0]
    assert result.status == "invalid_input"
    assert result.result is None


@pytest.mark.parametrize(
    ("depth", "first_percent", "initial", "continuing", "expected_first"),
    [
        ("0.003", 7, "0.00021", 0.0, 0.0),
        ("0.003", 7, "0", 0.00042, 0.0),
        ("0.005", 10, "0.005", 0.0, 0.0),
    ],
)
def test_prior_represented_loss_boundary_controls(
    depth: str, first_percent: int, initial: str, continuing: float, expected_first: float
) -> None:
    """Reuse the #303 counterexamples; do not silently zero small flow."""
    rainfall = prepare_float64_result(
        Float64Pattern.from_admitted((Decimal(first_percent), Decimal(100 - first_percent))),
        Decimal(depth),
        1.0,
    )
    storm = engineering_storm_from_float64(rainfall, timestep_min=30, calculation_increments=5, subarea_count=1)
    catchment = prepare_catchment(Catchment((Control(1, 2.0), Control(7)), (1.0,)), kc=0.5, m=1.0)
    event = ExplicitEvent("prior-boundary", storm, Losses(float(initial), continuing))
    result = run_explicit_batch(catchment, (event,))[0]
    assert result.status == "computed_unvalidated"
    assert result.result is not None
    excess = result.result.rainfall_excess_mm[0]
    assert excess[0] == expected_first
    if initial == depth:
        assert excess[1] == 0.0
    else:
        assert excess[1] > 0.0
