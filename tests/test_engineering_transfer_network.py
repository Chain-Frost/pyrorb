"""Manufactured independent-engine transfer balances (not native observations)."""

import math
from importlib.util import find_spec
from itertools import pairwise
from typing import Literal

import pytest

from pyrorb.reach_routing import ReachImplementationUnavailableError, RoutingDomainError
from pyrorb.single_storm import (
    Catchment,
    Control,
    LateralChannelTransferDiagnostic,
    Losses,
    Storm,
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    calculate_prepared_storm,
    prepare_catchment,
)


def _volume(flow: tuple[float, ...]) -> float:
    """One-hour sampled physical trapezoidal volume."""
    return 1800 * math.fsum(a + b for a, b in pairwise(flow))


def _linear_route(incoming: tuple[float, ...], coefficient: float) -> tuple[float, ...]:
    """Independent solution of a one-hour Crank-Nicolson linear reservoir."""
    memory = (coefficient - 0.5) / (coefficient + 0.5)
    impulse = 1 / (2 * coefficient + 1)
    outgoing = [incoming[0]]
    for left, right in pairwise(incoming):
        outgoing.append(memory * outgoing[-1] + impulse * (left + right))
    return tuple(outgoing)


@pytest.mark.parametrize("reach_count", [2, 99, -1])
def test_lateral_length_allocation_and_whole_system_balance(reach_count: int) -> None:
    catchment = Catchment(
        (
            Control(1, 1),
            Control(19, channel_io_type=1, channel_io_reaches=reach_count),
            Control(5, 1),
            Control(7),
            Control(5, 3),
            Control(7),
        ),
        (1.0,),
    )
    prepared = prepare_catchment(catchment, kc=5, m=1)
    storm = Storm(1, 17, (100,), (3.6,))
    supplied = (0.0, 4.0, 8.0, 2.0, 0.0)
    external = supplied + (0.0,) * 13
    original = (0.0, 1.0) + (0.0,) * 16
    # kc/dav = 1, so the linear storage coefficients are the actual lengths.
    first_reach = _linear_route(original, 1)
    second_in = tuple(q + x / 8 for q, x in zip(first_reach, external, strict=True))
    second_out = _linear_route(second_in, 1)
    gauge = tuple(q + x / 8 for q, x in zip(second_out, external, strict=True))
    third_in = tuple(q + 3 * x / 8 for q, x in zip(gauge, external, strict=True))
    third_out = _linear_route(third_in, 3)
    expected = tuple(q + 3 * x / 8 for q, x in zip(third_out, external, strict=True))
    actual = calculate_prepared_storm(prepared, storm, losses=Losses(0, 0), prescribed_transfers=((1, 0, supplied),))
    assert actual.outlets_m3_s[0] == pytest.approx(gauge, abs=1e-14)
    assert actual.outlets_m3_s[1] == pytest.approx(expected, abs=1e-14)
    records = actual.channel_transfers
    assert all(isinstance(item, LateralChannelTransferDiagnostic) for item in records)
    lateral = tuple(item for item in records if isinstance(item, LateralChannelTransferDiagnostic))
    assert [(item.control_index_one_based, item.reach_index_one_based, item.at_reach_outlet) for item in lateral] == [
        (2, 2, False),
        (2, 2, True),
        (2, 3, False),
        (2, 3, True),
    ]
    for item in lateral:
        assert item.downstream == pytest.approx(tuple(a + b for a, b in zip(item.upstream, item.transfer, strict=True)))
    assert math.fsum(_volume(item.transfer) for item in records) == pytest.approx(_volume(external))
    stored = sum(3600 * k * q[-1] for k, q in ((1, first_reach), (1, second_out), (3, third_out)))
    assert _volume(original) + _volume(external) - _volume(actual.outlets_m3_s[-1]) - stored == pytest.approx(
        0, abs=1e-10
    )
    # Reuse prepared geometry without retaining any event-local operation data.
    assert (
        calculate_prepared_storm(prepared, storm, losses=Losses(0, 0), prescribed_transfers=((1, 0, (0.0, 0.0)),))
        .channel_transfers[0]
        .transfer
        == (0.0,) * 18
    )


def test_distributed_formula_evaluated_independently_at_both_reach_ends() -> None:
    catchment = Catchment(
        (
            Control(1, 1),
            Control(19, channel_io_type=0, channel_io_formula=(0, 0, 0.5, 1), channel_io_reaches=1),
            Control(5, 1),
            Control(7),
        ),
        (1.0,),
    )
    prepared = prepare_catchment(catchment, kc=2, m=1)
    result = calculate_prepared_storm(prepared, Storm(1, 17, (100,), (3.6,)), losses=Losses(0, 0))
    before, after = result.channel_transfers
    assert before.requested == pytest.approx(tuple(0.25 * q for q in before.upstream))
    assert after.requested == pytest.approx(tuple(0.25 * q for q in after.upstream))
    assert before.upstream != after.upstream
    assert before.requested != after.requested
    assert result.outlets_m3_s[0] == after.downstream


@pytest.mark.parametrize("direction", [0, -1])
def test_diversion_recovers_physical_complement_and_rejoins(direction: Literal[0, -1]) -> None:
    split = Control(19, channel_io_type=direction, channel_io_id=4)
    recover = Control(19, channel_io_type=1, channel_io_id=4, reuse_channel_io=True)
    catchment = Catchment(
        (Control(1, 1), split, Control(7), Control(3), recover, Control(7), Control(4), Control(7)), (1.0,)
    )
    prepared = prepare_catchment(catchment, kc=0, m=1)
    storm = Storm(1, 4, (50, 50), (7.2,))
    supplied = (0.0, 0.3, 2.0, 0.4, 0.0)
    result = calculate_prepared_storm(prepared, storm, losses=Losses(0, 0), prescribed_transfers=((1, 0, supplied),))
    first, second, terminal = result.outlets_m3_s
    split_record, recovered = result.channel_transfers
    source = (0.0, 1.0, 1.0, 0.0, 0.0)
    actual_withdrawal = (0.0, 0.3, 1.0, 0.0, 0.0)
    main = (0.0, 0.7, 0.0, 0.0, 0.0)
    assert split_record.transfer == pytest.approx(actual_withdrawal)
    assert split_record.downstream == pytest.approx(main)
    expected_first = main if direction == 0 else actual_withdrawal
    expected_recovery = actual_withdrawal if direction == 0 else main
    assert first == pytest.approx(expected_first)
    assert second == pytest.approx(expected_recovery)
    assert recovered.transfer == second
    assert terminal == pytest.approx(source)
    assert _volume(first) + _volume(second) == pytest.approx(_volume(terminal))
    assert prepared.average_distance_km == 1


def test_nested_diversions_keep_distinct_saved_hydrographs() -> None:
    catchment = Catchment(
        (
            Control(1, 1),
            Control(19, channel_io_type=0, channel_io_id=1),
            Control(19, channel_io_type=0, channel_io_id=2),
            Control(3),
            Control(19, channel_io_type=1, channel_io_id=2, reuse_channel_io=True),
            Control(4),
            Control(3),
            Control(19, channel_io_type=1, channel_io_id=1, reuse_channel_io=True),
            Control(4),
            Control(7),
        ),
        (1.0,),
    )
    result = calculate_prepared_storm(
        prepare_catchment(catchment, kc=0, m=1),
        Storm(1, 4, (100,), (3.6,)),
        losses=Losses(0, 0),
        prescribed_transfers=((1, 0, (0.0, 0.3, 0.0)), (2, 0, (0.0, 0.4, 0.0))),
    )
    split1, split2, recover2, recover1 = result.channel_transfers
    assert split1.transfer == recover1.transfer
    assert split2.transfer == recover2.transfer
    assert result.outlets_m3_s[0] == pytest.approx((0.0, 1.0, 0.0, 0.0, 0.0))


@pytest.mark.parametrize("no_remaining", [False, True])
def test_lateral_invalid_populations_refused(no_remaining: bool) -> None:
    declaration = Control(19, channel_io_type=1, channel_io_reaches=1)
    controls = (
        (Control(1, 1), declaration, Control(7))
        if no_remaining
        else (Control(1, 1), declaration, declaration, Control(5, 1), Control(7))
    )
    with pytest.raises(RoutingDomainError, match="remaining reach population" if no_remaining else "overlap"):
        prepare_catchment(Catchment(controls, (1.0,)), kc=1, m=1)


def test_unresolved_recovery_refuses_instead_of_starting_zero_flow() -> None:
    catchment = Catchment(
        (Control(1, 1), Control(19, channel_io_type=1, channel_io_id=5, reuse_channel_io=True), Control(7)),
        (1.0,),
    )
    with pytest.raises(RoutingDomainError, match="Unresolved channel I/O"):
        calculate_prepared_storm(
            prepare_catchment(catchment, kc=0, m=1), Storm(1, 4, (100,), (3.6,)), losses=Losses(0, 0)
        )


@pytest.mark.parametrize("second_direction", [0, 1])
def test_physical_diverted_flow_cannot_be_reused_twice(second_direction: Literal[0, 1]) -> None:
    catchment = Catchment(
        (
            Control(1, 1),
            Control(19, channel_io_type=0, channel_io_id=9),
            Control(19, channel_io_type=1, channel_io_id=9, reuse_channel_io=True),
            Control(19, channel_io_type=second_direction, channel_io_id=9, reuse_channel_io=True),
            Control(7),
        ),
        (1.0,),
    )
    with pytest.raises(RoutingDomainError, match="physical diverted hydrograph"):
        prepare_catchment(catchment, kc=0, m=1)


@pytest.mark.parametrize(("losses", "inlet"), [(Losses(1, 0), (0.0, 1.0)), (Losses(0, 0), (1.0, 0.0))])
def test_area_free_low_level_channel_refuses_invalid_initial_forcing(losses: Losses, inlet: tuple[float, ...]) -> None:
    catchment = Catchment((Control(9, channel_io_type=1), Control(5, 1), Control(7)), ())
    with pytest.raises(RoutingDomainError, match="zero first-sample inflow"):
        calculate_prepared_storm(
            prepare_catchment(catchment, kc=1, m=1),
            Storm(1, 4, (), ()),
            losses=losses,
            prescribed_transfers=((0, 0, inlet),),
        )


@pytest.mark.parametrize("lateral_reaches", [0, 1])
def test_area_free_channel_refuses_formula_generated_wet_start(lateral_reaches: int) -> None:
    catchment = Catchment(
        (
            Control(9, channel_io_type=1),
            Control(9, channel_io_type=1, channel_io_formula=(1.0, 0.0, 0.0, 1.0), channel_io_reaches=lateral_reaches),
            Control(5, 1),
            Control(7),
        ),
        (),
    )
    with pytest.raises(RoutingDomainError, match="zero effective first-sample reach inflow"):
        calculate_prepared_storm(
            prepare_catchment(catchment, kc=1, m=1),
            Storm(1, 4, (), ()),
            losses=Losses(0, 0),
            prescribed_transfers=((0, 0, (0.0, 1.0)),),
        )


@pytest.mark.parametrize("lateral_reaches", [0, 1])
@pytest.mark.parametrize("implementation", ["reference", "numba", "fixed"])
def test_conservative_transfer_refusal_preserves_explicit_routing_mode(
    lateral_reaches: int, implementation: Literal["reference", "numba", "fixed"]
) -> None:
    catchment = Catchment(
        (Control(1, 1), Control(19, channel_io_type=0, channel_io_reaches=lateral_reaches), Control(5, 1), Control(7)),
        (1.0,),
    )
    prepared = prepare_catchment(catchment, kc=1, m=1)
    storm = Storm(1, 4, (100,), (3.6,))
    if implementation == "fixed":
        with pytest.raises(RoutingDomainError, match="Prescribed transfer definitions must match"):
            calculate_prepared_conservative_storm(prepared, storm, losses=Losses(0, 0), routing_substeps=2)
    elif implementation == "numba" and find_spec("numba") is None:
        with pytest.raises(ReachImplementationUnavailableError, match="Numba engineering reach"):
            calculate_prepared_adaptive_storm(prepared, storm, losses=Losses(0, 0), reach_implementation=implementation)
    else:
        with pytest.raises(RoutingDomainError, match="Prescribed transfer definitions must match"):
            calculate_prepared_adaptive_storm(prepared, storm, losses=Losses(0, 0), reach_implementation=implementation)


def test_triangular_inflow_through_two_linear_reaches() -> None:
    """Compare the outlet to the continuous cascade and close each interval."""
    prepared = prepare_catchment(
        Catchment((Control(19, channel_io_type=1), Control(5, 1), Control(7), Control(5, 1), Control(7)), ()),
        kc=1,
        m=1,
    )

    # For two unit-hour reservoirs in series the unit ramp response at
    # the terminal is t - 2 + (t + 2) exp(-t). Three ramps give a triangle.
    def ramp(t: float) -> float:
        return t - 2 + (t + 2) * math.exp(-t) if t > 0 else 0.0

    errors: list[float] = []
    for steps in (4, 8, 16, 32):
        dt = 1 / steps
        times = tuple(i * dt for i in range(6 * steps + 1))
        source = tuple(max(0.0, 1 - abs(t - 1)) for t in times)
        result = calculate_prepared_storm(
            prepared, Storm(dt, 6 * steps, (), ()), losses=Losses(0, 0), prescribed_transfers=((0, 0, source),)
        )
        gauge, terminal = result.outlets_m3_s
        exact = tuple(ramp(t) - 2 * ramp(t - 1) + ramp(t - 2) for t in times)
        errors.append(max(abs(q - ref) for q, ref in zip(terminal, exact, strict=True)))
        # The intermediate gauge is internal. Include both reach storages and only the terminal discharge.
        storage = tuple(3600 * (a + b) for a, b in zip(gauge, terminal, strict=True))
        residuals = [
            1800 * dt * (i0 + i1 - q0 - q1) - (s1 - s0)
            for (i0, i1), (q0, q1), (s0, s1) in zip(
                pairwise(source), pairwise(terminal), pairwise(storage), strict=True
            )
        ]
        assert max(map(abs, residuals)) < 1e-9
        assert dt * _volume(terminal) + storage[-1] == pytest.approx(3600, rel=0, abs=1e-9)
        assert terminal.index(max(terminal)) == exact.index(max(exact))
    assert errors[-1] < 4e-5
    assert all(0.23 < fine / coarse < 0.27 for coarse, fine in pairwise(errors))
