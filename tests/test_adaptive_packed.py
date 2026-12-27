"""Packed event buffering preserves immutable public fluxes and exact ordered diagnostics."""

from array import array

import pytest

from pyrorb.reach_routing import (
    AdaptiveSteps,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
    route_adaptive_reach,
)


def test_packed_scratch_reuse_preserves_retained_prefixes() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow, PackedWorkspace  # noqa: PLC0415 -- optional path

    samples = (0.0, 100.0, 0.0) + (0.0,) * 20
    reference = adaptive_source_flow(samples)
    source = PackedFlow.source(samples)
    workspace = PackedWorkspace(len(samples))
    first, first_work = workspace.route(source, 0.01, 0.8, 1.0)
    expected, expected_work = route_adaptive_reach(reference, coefficient_k=0.01, exponent_m=0.8, time_step_hours=1.0)
    assert first_work == expected_work
    assert first.unpack() == expected
    snapshot = array("d", first.segments)
    identity, identity_work = workspace.route(first, 0.0, 0.8, 1.0)
    assert identity is first
    assert identity_work == AdaptiveSteps(0, 0, 0, first.max_segments)
    second, second_work = workspace.route(first, 1.5, 0.8, 1.0)
    expected_second, expected_second_work = route_adaptive_reach(
        expected, coefficient_k=1.5, exponent_m=0.8, time_step_hours=1.0
    )
    assert second.unpack() == expected_second
    assert second_work == expected_second_work
    joined = workspace.combine(first, second, "overflow")
    expected_joined = combine_adaptive_flows(expected, expected_second, "overflow")
    assert joined.unpack() == expected_joined
    assert joined.volumes(1.0) == adaptive_interval_volumes(expected_joined, 1.0)
    assert joined.volumes(0.5) == adaptive_interval_volumes(expected_joined, 0.5)
    assert first.segments == snapshot
    assert len(first.segments) == 3 * first_work.accepted
    assert len(second.segments) == 3 * second_work.accepted
    assert first.unpack() == expected
    assert second.unpack() == expected_second
