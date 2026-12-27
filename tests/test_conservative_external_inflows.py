"""Manufactured actual-flux conservative external inflows; not native evidence."""

import math
from itertools import pairwise
from typing import Literal

import pytest

from pyrorb.integration import _require_conservative_system_balance  # pyright: ignore[reportPrivateUsage]
from pyrorb.reach_routing import (
    AdaptiveFlow,
    ConservativeFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
    linear_source_flow,
)
from pyrorb.single_storm import (
    Catchment,
    ChannelTransferDiagnostic,
    ConservativeChannelTransferBalance,
    ConservativeReachBalance,
    ConservativeStormResult,
    Control,
    LateralChannelTransferDiagnostic,
    Losses,
    PreparedCatchment,
    PreparedRainfallStorm,
    Storm,
    _combine_conservative,  # pyright: ignore[reportPrivateUsage] -- actual flux contract
    _ConservativeInflows,  # pyright: ignore[reportPrivateUsage] -- test manufactured nontrapezoidal flux directly
    _interval_volumes,  # pyright: ignore[reportPrivateUsage] -- integrate actual means
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    prepare_catchment,
)

Mode = Literal["fixed", "reference", "numba"]
MODES: tuple[Mode, ...] = ("fixed", "reference", "numba")
ZERO_LOSSES = Losses(0, 0)


def _calculate(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    transfers: tuple[tuple[int, int, tuple[float, ...]], ...],
    mode: Mode,
    *,
    losses: Losses = ZERO_LOSSES,
) -> ConservativeStormResult:
    if mode == "fixed":
        return calculate_prepared_conservative_storm(
            prepared, storm, losses=losses, routing_substeps=2, prescribed_transfers=transfers
        )
    if mode == "numba":
        pytest.importorskip("numba")
    return calculate_prepared_adaptive_storm(
        prepared, storm, losses=losses, reach_implementation=mode, prescribed_transfers=transfers
    )


def _assert_terminal_interval_continuity(result: ConservativeStormResult) -> None:
    rainfall = tuple(
        math.fsum(1800 * result.dt_hours * (source[i] + source[i + 1]) for source in result.source_hydrographs_m3_s)
        for i in range(len(result.outlet_interval_volumes_m3[-1]))
    )
    terminal = result.outlet_interval_volumes_m3[-1]
    for i, out in enumerate(terminal):
        supplied = math.fsum(balance.transfer_volume_m3[i] for balance in result.channel_transfer_balances)
        change = math.fsum(balance.storage_m3[i + 1] - balance.storage_m3[i] for balance in result.reach_balances)
        assert rainfall[i] + supplied - out == pytest.approx(change, rel=0, abs=1e-6)


@pytest.mark.parametrize("mode", MODES)
def test_area_free_external_inflow_only_exact_identity_and_prepared_reuse(mode: Mode) -> None:
    prepared = prepare_catchment(
        Catchment((Control(19, channel_io_type=1), Control(5, 1), Control(7)), ()),
        kc=0,
        m=1,
    )
    storm = Storm(1, 2, (), ())
    first = _calculate(prepared, storm, ((0, 0, (0.0, 2.0, 0.0)),), mode)
    second = _calculate(prepared, storm, ((0, 0, (0.0, 4.0, 0.0)),), mode)
    assert first.source_hydrographs_m3_s == ()
    assert first.rainfall_excess_mm == ()
    assert first.outlets_m3_s == ((0, 2, 0),)
    assert first.outlet_interval_volumes_m3 == ((3600, 3600),)
    assert second.outlet_interval_volumes_m3 == ((7200, 7200),)
    assert first.channel_transfers[0].transfer == (0, 2, 0)
    local = first.channel_transfer_balances[0]
    assert local.upstream_volume_m3 == (0, 0)
    assert local.downstream_volume_m3 == local.transfer_volume_m3 == (3600, 3600)
    _assert_terminal_interval_continuity(first)
    _assert_terminal_interval_continuity(second)


@pytest.mark.parametrize("mode", ["reference", "numba"])
def test_exact_adaptive_common_refinement_preserves_actual_flows(mode: Literal["reference", "numba"]) -> None:
    upstream = AdaptiveFlow((0.0, 8.0), ((FluxSegment(32, 2, 2), FluxSegment(64, 4, 4)),))
    grid = {1: (0.0, 4.0)}
    if mode == "numba":
        pytest.importorskip("numba")
        from pyrorb._adaptive_compiled import PackedFlow, PackedWorkspace  # noqa: PLC0415 -- optional path

        workspace = PackedWorkspace(2)
        inflows = _ConservativeInflows(
            grid,
            hours=1,
            lift=PackedFlow.source,
            combine=workspace.combine,
            samples=lambda flow: tuple(flow.samples_m3_s),
            volumes=lambda flow: flow.volumes(1),
        )
        output = inflows.concentrated(PackedFlow.pack(upstream), Control(19, channel_io_type=1), 1).unpack()
        balance = inflows.balances[0]
    else:
        reference = _ConservativeInflows(
            grid,
            hours=1,
            lift=adaptive_source_flow,
            combine=combine_adaptive_flows,
            samples=lambda flow: flow.samples_m3_s,
            volumes=lambda flow: adaptive_interval_volumes(flow, 1),
        )
        output = reference.concentrated(upstream, Control(19, channel_io_type=1), 1)
        balance = reference.balances[0]
    assert output.samples_m3_s == (0, 12)
    assert output.intervals == ((FluxSegment(32, 2, 4), FluxSegment(64, 6, 8)),)
    assert balance.upstream_volume_m3 == (10800,)
    assert balance.transfer_volume_m3 == (7200,)
    assert balance.downstream_volume_m3 == (18000,)
    assert 1800 * sum(output.samples_m3_s) != balance.downstream_volume_m3[0]


def test_fixed_nontrapezoidal_interval_means_preserved() -> None:
    upstream = ConservativeFlow((0, 8, 0), (2, 4))
    inflows = _ConservativeInflows(
        {1: (0.0, 4.0)},
        hours=1,
        lift=lambda forcing: linear_source_flow(forcing, substeps=2),
        combine=_combine_conservative,
        samples=lambda flow: flow.samples_m3_s[::2],
        volumes=lambda flow: _interval_volumes(flow, 2, 0.5),
    )
    output = inflows.concentrated(upstream, Control(19, channel_io_type=1), 1)
    assert output.samples_m3_s == (0, 10, 4)
    assert output.interval_means_m3_s == (3, 7)
    local = inflows.balances[0]
    assert local.upstream_volume_m3 == (10800,)
    assert local.transfer_volume_m3 == (7200,)
    assert local.downstream_volume_m3 == (18000,)
    assert inflows.records[0].downstream == (0, 4)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("reach_count", [2, 99, -1])
def test_lateral_half_shares_and_continuity(mode: Mode, reach_count: int) -> None:
    controls = (
        Control(1, 1),
        Control(19, channel_io_type=1, channel_io_reaches=reach_count),
        Control(5, 1),
        Control(7),
        Control(5, 3),
        Control(7),
    )
    prepared = prepare_catchment(Catchment(controls, (1,)), kc=5, m=1)
    result = _calculate(prepared, Storm(1, 17, (100,), (3.6,)), ((1, 0, (0.0, 4.0, 8.0, 2.0, 0.0)),), mode)
    balances = result.channel_transfer_balances
    assert [(b.control_index_one_based, b.reach_index_one_based, b.at_reach_outlet) for b in balances] == [
        (2, 2, False),
        (2, 2, True),
        (2, 3, False),
        (2, 3, True),
    ]
    assert all(isinstance(item, LateralChannelTransferDiagnostic) for item in result.channel_transfers)
    expected = (7200, 21600, 18000, 3600) + (0,) * 13
    for balance, weight in zip(balances, (1 / 8, 1 / 8, 3 / 8, 3 / 8), strict=True):
        assert balance.transfer_volume_m3 == pytest.approx(tuple(v * weight for v in expected))
    assert tuple(math.fsum(b.transfer_volume_m3[i] for b in balances) for i in range(17)) == expected
    _assert_terminal_interval_continuity(result)


def test_area_free_branched_external_inflows_and_nonlinear_adaptive_compiled_equivalence() -> None:
    pytest.importorskip("numba")
    prepared = prepare_catchment(
        Catchment(
            (
                Control(9, channel_io_type=1),
                Control(5, 0.01),
                Control(3),
                Control(19, channel_io_type=1),
                Control(5, 1.5),
                Control(4),
                Control(19, channel_io_type=1),
                Control(5, 0.5),
                Control(7),
            ),
            (),
        ),
        kc=1,
        m=0.8,
    )
    storm = Storm(1, 20, (), ())
    transfers = ((0, 0, (0.0, 100.0, 0.0)), (3, 0, (0.0, 15.0, 24.0, 0.0)), (6, 0, (0.0, 10.0, 0.0)))
    reference = _calculate(prepared, storm, transfers, "reference")
    compiled = _calculate(prepared, storm, transfers, "numba")
    assert reference == compiled
    assert len(reference.channel_transfer_balances) == 3
    assert len(reference.reach_balances) == 3
    assert reference.reach_balances[0].outflow_volume_m3 != tuple(
        1800 * (a + b) for a, b in pairwise(reference.channel_transfers[0].transfer)
    )
    _assert_terminal_interval_continuity(reference)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "definition",
    [
        Control(19, channel_io_type=0),
        Control(19, channel_io_type=1, channel_io_formula=(0, 0, 1, 1)),
        Control(19, channel_io_type=1, channel_io_table=((0, 0), (2, 1))),
        Control(19, channel_io_type=1, channel_io_id=4),
    ],
)
def test_other_transfer_modes_remain_refused(mode: Mode, definition: Control) -> None:
    prepared = prepare_catchment(Catchment((Control(1, 1), definition, Control(7)), (1,)), kc=1, m=1)
    with pytest.raises(RoutingDomainError, match="only prescribed external inflows"):
        _calculate(prepared, Storm(1, 3, (100,), (3.6,)), (), mode)


@pytest.mark.parametrize("mode", MODES)
def test_external_inflow_requires_supplied_design_storm_and_valid_grid(mode: Mode) -> None:
    prepared = prepare_catchment(
        Catchment((Control(19, channel_io_type=1), Control(5, 1), Control(7)), ()),
        kc=1,
        m=1,
    )
    storm = Storm(1, 3, (), ())
    with pytest.raises(RoutingDomainError, match="definitions must match"):
        _calculate(prepared, storm, (), mode)
    with pytest.raises(RoutingDomainError, match="fit the calculation grid"):
        _calculate(prepared, storm, ((0, 3, (0.0, 1.0)),), mode)
    with pytest.raises(RoutingDomainError, match="finite and nonnegative"):
        _calculate(prepared, storm, ((0, 0, (0.0, float("inf"))),), mode)
    with pytest.raises(RoutingDomainError, match="zero first-sample"):
        _calculate(prepared, storm, ((0, 0, (1.0, 0.0)),), mode)
    with pytest.raises(RoutingDomainError, match="zero first-sample"):
        _calculate(prepared, storm, ((0, 0, (0.0, 1.0)),), mode, losses=Losses(1, 0))
    with pytest.raises(RoutingDomainError, match="supplied DESIGN"):
        _calculate(prepared, PreparedRainfallStorm(1, 3, (1,), 0), ((0, 0, (0.0, 1.0)),), mode)


def test_area_free_fixed_invalid_substeps_refuses_without_dummy_rainfall() -> None:
    prepared = prepare_catchment(
        Catchment((Control(9, channel_io_type=1), Control(5, 1), Control(7)), ()),
        kc=0,
        m=1,
    )
    with pytest.raises(RoutingDomainError, match="Routing substeps"):
        calculate_prepared_conservative_storm(
            prepared,
            Storm(1, 3, (), ()),
            losses=Losses(0, 0),
            routing_substeps=0,
            prescribed_transfers=((0, 0, (0.0, 1.0)),),
        )


@pytest.mark.parametrize("mode", MODES)
def test_no_transfer_diagnostic_shape_retains_existing_keys(mode: Mode) -> None:
    prepared = prepare_catchment(
        Catchment((Control(1, 1), Control(7)), (1,)),
        kc=1,
        m=1,
    )
    result = _calculate(prepared, Storm(1, 4, (100,), (3.6,)), (), mode)
    diagnostics = result.to_diagnostics()
    assert "channel_transfer_balances" not in diagnostics
    assert "channel_transfers" not in diagnostics


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), -1.0])
def test_conservative_transfer_interval_balance_refuses_nonfinite_or_negative_volume(bad: float) -> None:
    with pytest.raises(RoutingNumericalError, match="finite nonnegative interval volumes"):
        ConservativeChannelTransferBalance(1, None, None, (0,), (0,), (bad,))


@pytest.mark.parametrize("mode", ["reference", "fixed"])
def test_area_free_transfer_horizon_enforces_existing_internal_grid_bounds(mode: Literal["reference", "fixed"]) -> None:
    prepared = prepare_catchment(
        Catchment((Control(9, channel_io_type=1), Control(5, 1), Control(7)), ()),
        kc=0,
        m=1,
    )
    storm = Storm(1, 500_001, (), ())
    with pytest.raises(RoutingDomainError, match=r"bounded horizon|exceeds one million"):
        _calculate(prepared, storm, ((0, 0, (0.0, 1.0)),), mode)


@pytest.mark.parametrize("mode", MODES)
def test_positive_lateral_half_share_underflow_refuses(mode: Mode) -> None:
    prepared = prepare_catchment(
        Catchment(
            (Control(1, 1), Control(19, channel_io_type=1, channel_io_reaches=1), Control(5, 1), Control(7)),
            (1,),
        ),
        kc=0,
        m=1,
    )
    with pytest.raises(RoutingNumericalError, match="half-share"):
        _calculate(prepared, Storm(1, 2, (100,), (3.6,)), ((1, 0, (0.0, math.nextafter(0, 1), 0.0)),), mode)


@pytest.mark.parametrize("discontinuity", [False, True])
def test_interval_continuity_composes_local_budgets_under_internal_storage_cancellation(discontinuity: bool) -> None:
    # Tiny external throughput while two reaches exchange large stored volumes.
    # In the valid case each reach is within its existing local precision,
    # and the opposite errors cancel on the complete horizon. A high
    # disconnected-flow defect must not pass merely because it cancels.
    error = 0.1 if discontinuity else 1e-4
    first = ConservativeReachBalance((1, 1), (1_000_001, 1_000_001), (2_000_000, 1_000_000, 0), 0)
    second = ConservativeReachBalance(
        (1_000_001 + error, 1_000_001 - error) if discontinuity else (1_000_001, 1_000_001),
        (1, 1),
        (0, 1_000_000 + error, 2_000_000),
        0,
    )
    numerical = ConservativeStormResult(
        ((0, 0, 0),),
        (),
        (),
        0,
        (1, 1),
        1,
        channel_transfers=(ChannelTransferDiagnostic(1, True, (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)),),
        routing_substeps=2,
        outlet_interval_volumes_m3=((1, 1),),
        reach_balances=(first, second),
        channel_transfer_balances=(ConservativeChannelTransferBalance(1, None, None, (0, 0), (1, 1), (1, 1)),),
    )
    if discontinuity:
        with pytest.raises(RoutingNumericalError, match="source-interval"):
            _require_conservative_system_balance(numerical)
    else:
        _require_conservative_system_balance(numerical)


@pytest.mark.parametrize("mode", MODES)
def test_positive_concentrated_forcing_underflow_refuses(mode: Mode) -> None:
    prepared = prepare_catchment(
        Catchment((Control(9, channel_io_type=1), Control(5, 1), Control(7)), ()),
        kc=0,
        m=1,
    )
    with pytest.raises(RoutingNumericalError, match="does not reconcile"):
        _calculate(prepared, Storm(1, 2, (), ()), ((0, 0, (0.0, math.nextafter(0, 1), 0.0)),), mode)
