"""Manufactured adaptive transfer-volume and physical branch controls."""

import math
from decimal import ROUND_DOWN, Context, Decimal, FloatOperation, Inexact, localcontext
from fractions import Fraction
from typing import Literal

import pytest

from pyrorb._transfer_flux import FormulaFlux, TableFlux, fixed_exchange, partition_exchange
from pyrorb.integration import _require_conservative_system_balance  # pyright: ignore[reportPrivateUsage]
from pyrorb.reach_routing import (
    AdaptiveFlow,
    FluxSegment,
    RoutingDomainError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    linear_source_flow,
)
from pyrorb.rorb_model import Storage
from pyrorb.single_storm import (
    AdaptiveStormResult,
    Catchment,
    Control,
    Losses,
    Storm,
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    calculate_prepared_storm,
    prepare_catchment,
)


def test_affine_off_grid_crossing_has_exact_volume_and_reporting_samples() -> None:
    actual, remain = partition_exchange(
        adaptive_source_flow((0, 3)),
        adaptive_source_flow((1, 1)),
        inflow=False,
        transfer_samples=(0, 1),
        downstream_samples=(0, 2),
    )
    assert adaptive_interval_volumes(actual, 1) == pytest.approx((3000,))
    assert adaptive_interval_volumes(remain, 1) == pytest.approx((2400,))
    assert actual.samples_m3_s == (0, 1)
    assert remain.samples_m3_s == (0, 2)
    assert len(actual.intervals[0]) < 64


def test_common_refinement_preserves_one_sided_availability() -> None:
    available = AdaptiveFlow((0, 8), ((FluxSegment(32, 2, 2), FluxSegment(64, 4, 4)),))
    request = AdaptiveFlow((0, 8), ((FluxSegment(16, 5, 5), FluxSegment(32, 0, 0), FluxSegment(64, 3, 3)),))
    actual, remain = partition_exchange(
        available, request, inflow=False, transfer_samples=(0, 8), downstream_samples=(0, 0)
    )
    assert adaptive_interval_volumes(actual, 1) == (7200,)
    assert adaptive_interval_volumes(remain, 1) == (3600,)


def test_table_kink_is_integrated_and_cannot_extrapolate_hidden_flux() -> None:
    table = TableFlux((0, 1, 3), (0, 1, 1))
    actual, remain = partition_exchange(
        adaptive_source_flow((0, 3)), table, inflow=True, transfer_samples=(0, 1), downstream_samples=(0, 4)
    )
    assert adaptive_interval_volumes(actual, 1) == pytest.approx((3000,))
    assert adaptive_interval_volumes(remain, 1) == pytest.approx((8400,))
    hidden = AdaptiveFlow((0, 3), ((FluxSegment(32, 1, 1), FluxSegment(64, 4, 4)),))
    with pytest.raises(RoutingDomainError, match="outside the channel I/O table range"):
        partition_exchange(hidden, table, inflow=True, transfer_samples=(0, 1), downstream_samples=(0, 4))


@pytest.mark.parametrize(
    ("law", "samples", "transfer", "expected_mean"),
    [
        (FormulaFlux(0, 0, 1, 2), (0, 2), (0, 2), 11 / 12),
        (FormulaFlux(0, 1, 1, 0.5), (0, 2), (0, 1), 1 / 3),
        (FormulaFlux(0.1, 0, 1, 2), (0, 1), (0, 1), 0.5 - (0.6**1.5) / 6),
    ],
)
def test_nonlinear_clipping_agrees_with_analytical_integral(
    law: FormulaFlux, samples: tuple[float, ...], transfer: tuple[float, ...], expected_mean: float
) -> None:
    actual, remain = partition_exchange(
        adaptive_source_flow(samples),
        law,
        inflow=False,
        transfer_samples=transfer,
        downstream_samples=tuple(q - x for q, x in zip(samples, transfer, strict=True)),
    )
    assert adaptive_interval_volumes(actual, 1) == pytest.approx((3600 * expected_mean,))
    assert adaptive_interval_volumes(remain, 1) == pytest.approx((3600 * (sum(samples) / 2 - expected_mean),))


def test_almost_complete_quadratic_withdrawal_preserves_the_small_branch() -> None:
    low = math.nextafter(1.0, 0.0)
    exact = Fraction(low)
    expected = float((exact + 1) / 2 - (exact * exact + exact + 1) / 3)
    law = FormulaFlux(0, 0, 1, 2)
    with localcontext(Context(prec=2, rounding=ROUND_DOWN, traps=[FloatOperation, Inexact])):
        _actual, remain = partition_exchange(
            adaptive_source_flow((low, 1.0)),
            law,
            inflow=False,
            transfer_samples=(low * low, 1.0),
            downstream_samples=(low - low * low, 0.0),
        )
        _fixed_actual, fixed_remain = fixed_exchange(
            linear_source_flow((low, 1.0), substeps=1, retain_flux=True), law, inflow=False
        )
    assert adaptive_interval_volumes(remain, 1)[0] / 3600 == pytest.approx(expected, rel=1e-14, abs=0)
    assert fixed_remain.interval_means_m3_s[0] == pytest.approx(expected, rel=1e-14, abs=0)


@pytest.mark.parametrize("direction", [-1, 0])
@pytest.mark.parametrize("recover", [False, True])
def test_diversion_storage_recovery_and_packed_equivalence(direction: Literal[-1, 0], *, recover: bool) -> None:
    pytest.importorskip("numba")
    commands = [
        Control(9, channel_io_type=1),
        Control(19, channel_io_type=direction, channel_io_id=4, channel_io_formula=(1, 0, 0, 1)),
        Control(5, 1),
    ]
    if recover:
        commands.append(Control(19, channel_io_type=1, channel_io_id=4, reuse_channel_io=True))
    commands.append(Control(7))
    prepared = prepare_catchment(Catchment(tuple(commands), ()), kc=0, m=1)
    storm = Storm(1, 2, (), ())
    transfers = ((0, 0, (0.0, 3.0, 0.0)),)

    def calculate(mode: Literal["reference", "numba"]) -> AdaptiveStormResult:
        return calculate_prepared_adaptive_storm(
            prepared, storm, losses=Losses(0, 0), reach_implementation=mode, prescribed_transfers=transfers
        )

    result = calculate("reference")
    assert result == calculate("numba") == calculate("reference")
    fixed = calculate_prepared_conservative_storm(
        prepared, storm, losses=Losses(0, 0), routing_substeps=3, prescribed_transfers=transfers
    )
    _require_conservative_system_balance(result)
    _require_conservative_system_balance(fixed)
    assert fixed.outlets_m3_s == result.outlets_m3_s
    assert fixed.outlet_interval_volumes_m3[0] == pytest.approx(result.outlet_interval_volumes_m3[0])
    expected_store = 2400 if direction == -1 else 3000
    expected_out = 5400 if recover else 5400 - expected_store
    assert result.channel_transfer_balances[1].transfer_volume_m3 == pytest.approx((3000, 3000))
    assert result.channel_transfer_balances[1].external_sign == 0
    assert result.channel_transfer_balances[1].diverted_storage_change_m3 == pytest.approx(
        (expected_store, expected_store)
    )
    assert result.outlet_interval_volumes_m3[0] == pytest.approx((expected_out, expected_out))
    if recover:
        assert result.channel_transfer_balances[2].external_sign == 0
        assert result.channel_transfer_balances[2].diverted_storage_change_m3 == pytest.approx(
            (-expected_store, -expected_store)
        )


def test_distributed_recovery_returns_volume_exactly_once() -> None:
    prepared = prepare_catchment(
        Catchment(
            (
                Control(9, channel_io_type=1),
                Control(19, channel_io_type=0, channel_io_id=4, channel_io_formula=(1, 0, 0, 1)),
                Control(19, channel_io_type=1, channel_io_id=4, reuse_channel_io=True, channel_io_reaches=-1),
                Control(5, 1),
                Control(5, 3),
                Control(7),
            ),
            (),
        ),
        kc=0,
        m=1,
    )
    result = calculate_prepared_adaptive_storm(
        prepared, Storm(1, 2, (), ()), losses=Losses(0, 0), prescribed_transfers=((0, 0, (0.0, 3.0, 0.0)),)
    )
    _require_conservative_system_balance(result)
    assert result.outlet_interval_volumes_m3[0] == pytest.approx((5400, 5400))
    recovered = result.channel_transfer_balances[2:]
    assert tuple(item.external_sign for item in recovered) == (0,) * 4
    assert tuple(item.transfer_volume_m3[0] for item in recovered) == pytest.approx((375, 375, 1125, 1125))


@pytest.mark.parametrize("substeps", [1, 3, 64])
def test_fixed_withdrawal_uses_clipped_integral_even_with_implicit_inflow(substeps: int) -> None:
    prepared = prepare_catchment(
        Catchment((Control(9, channel_io_type=1), Control(5, 1), Control(19, channel_io_type=0), Control(7)), ()),
        kc=0.01,
        m=1,
    )
    result = calculate_prepared_conservative_storm(
        prepared,
        Storm(1, 3, (), ()),
        losses=Losses(0, 0),
        routing_substeps=substeps,
        prescribed_transfers=((0, 0, (0.0, 3.0, 0.0, 0.0)), (2, 0, (1.0, 1.0, 1.0, 1.0))),
    )
    _require_conservative_system_balance(result)
    if substeps == 1:
        reach = result.reach_balances[0]
        assert reach.implicit_steps == 3
        assert result.channel_transfer_balances[1].transfer_volume_m3 == pytest.approx(
            (3600, 3600, 3600 * 1.5 * 1.02 * 0.01 / 1.01**3)
        )
    assert result.channel_transfer_balances[1].external_sign == -1


def _mixed_controls(delay: int) -> Catchment:
    storage = Storage("basin", "parametric", "Basin", ks=Decimal(2), ms=Decimal(1))
    return Catchment(
        (
            Control(9, channel_io_type=1),
            Control(5, 1),
            Control(16, storage=storage),
            Control(18, translation_increments=delay),
            Control(7),
        ),
        (),
    )


def test_compiled_storage_and_translation_match_reference_and_conserve_transit() -> None:
    pytest.importorskip("numba")
    prepared = prepare_catchment(_mixed_controls(2), kc=0, m=1)
    storm, losses = Storm(1, 4, (), ()), Losses(0, 0)
    forcing = ((0, 0, (0.0, 3.0, 0.0)),)
    reference = calculate_prepared_adaptive_storm(prepared, storm, losses=losses, prescribed_transfers=forcing)
    compiled = calculate_prepared_adaptive_storm(
        prepared, storm, losses=losses, prescribed_transfers=forcing, reach_implementation="numba"
    )
    assert reference == compiled
    for result in (
        reference,
        calculate_prepared_conservative_storm(
            prepared,
            storm,
            losses=losses,
            prescribed_transfers=forcing,
            routing_substeps=3,
        ),
    ):
        _require_conservative_system_balance(result)
        (storage,) = result.fixed_storage_balances
        (delay,) = result.translation_balances
        assert storage.continuity.outflow_volume_m3 == delay.inflow_volume_m3
        assert delay.outflow_volume_m3 == (0, 0, *delay.inflow_volume_m3[:2])
        assert delay.storage_m3[-1] == pytest.approx(sum(delay.inflow_volume_m3[-2:]))
        assert result.outlets_m3_s[0] == (0, 0, *storage.outflow_m3_s[:3])


def test_ordinary_compiled_transfer_and_translation_match_reference() -> None:
    pytest.importorskip("numba")
    catchment = Catchment(
        (Control(9, channel_io_type=1), Control(5, 1), Control(18, translation_increments=1), Control(7)), ()
    )
    prepared = prepare_catchment(catchment, kc=1, m=1)
    storm, losses = Storm(1, 5, (), ()), Losses(0, 0)
    forcing = ((0, 0, (0.0, 3.0, 0.0)),)
    reference = calculate_prepared_storm(prepared, storm, losses=losses, prescribed_transfers=forcing)
    assert reference == calculate_prepared_storm(
        prepared, storm, losses=losses, prescribed_transfers=forcing, reach_implementation="numba"
    )


@pytest.mark.parametrize("delay", [-1, 5])
def test_unsupported_conservative_advances_or_delays_are_explicit(delay: int) -> None:
    prepared = prepare_catchment(_mixed_controls(delay), kc=0, m=1)
    with pytest.raises(RoutingDomainError, match="positive delay within half the reporting horizon"):
        calculate_prepared_adaptive_storm(
            prepared, Storm(1, 4, (), ()), losses=Losses(0, 0), prescribed_transfers=((0, 0, (0.0, 3.0, 0.0)),)
        )
