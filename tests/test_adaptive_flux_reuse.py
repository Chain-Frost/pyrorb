"""Tests for immutable flux integration reuse and aligned partition shortcuts."""

import math
from typing import cast

import pytest

from pyrorb.reach_routing import (
    AdaptiveFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
)


def test_cached_integrals_preserve_weights_at_different_reporting_intervals() -> None:
    dense = tuple(FluxSegment(i, float(i - 1), float(i)) for i in range(1, 65))
    mixed = (FluxSegment(8, 2.0, 4.0), FluxSegment(16, 4.0, 5.0), FluxSegment(32, 5.0, 3.0), FluxSegment(64, 2.0, 2.0))
    a = AdaptiveFlow((0.0, 64.0, 2.0), (dense, mixed))
    b = AdaptiveFlow(a.samples_m3_s, a.intervals)
    for dt in (0.5, 2.0, 1.0):
        expected = tuple(
            3600.0
            * dt
            / 64
            * math.fsum(
                (segment.end - start) * (0.5 * segment.left + 0.5 * segment.right)
                for start, segment in zip((0, *(s.end for s in interval[:-1])), interval, strict=True)
            )
            for interval in a.intervals
        )
        assert adaptive_interval_volumes(a, dt) == expected
        assert a == b
        assert hash(a) == hash(b)
    with pytest.raises(RoutingDomainError, match="timestep"):
        adaptive_interval_volumes(a, 0.0)


def test_cached_overflow_does_not_normalise_or_mask_outcomes() -> None:
    flow = adaptive_source_flow((1e308, 1e308))
    for _ in range(2):
        with pytest.raises(RoutingNumericalError, match="overflowed"):
            adaptive_interval_volumes(flow, 1.0)


def test_dense_aligned_join_preserves_all_segments_and_actual_volume() -> None:
    a = AdaptiveFlow((0.0, 64.0), (tuple(FluxSegment(i, float(i - 1), float(i)) for i in range(1, 65)),))
    joined = combine_adaptive_flows(a, a, "overflow")
    assert joined.intervals == (tuple(FluxSegment(i, 2.0 * (i - 1), 2.0 * i) for i in range(1, 65)),)
    assert adaptive_interval_volumes(joined, 0.5)[0] == 2 * adaptive_interval_volumes(a, 0.5)[0]


def test_cache_requires_immutable_validated_flux() -> None:
    interval = (FluxSegment(64, 1.0, 1.0),)
    with pytest.raises(RoutingDomainError, match="immutable tuples"):
        AdaptiveFlow(cast(tuple[float, ...], [1.0, 1.0]), (interval,))
    with pytest.raises(RoutingDomainError, match="immutable tuples"):
        AdaptiveFlow((1.0, 1.0), (cast(tuple[FluxSegment, ...], list(interval)),))
    with pytest.raises(RoutingDomainError, match="FluxSegment"):
        AdaptiveFlow((1.0, 1.0), ((cast(FluxSegment, object()),),))


def test_direct_adaptive_flow_obeys_horizon_cap() -> None:
    with pytest.raises(RoutingDomainError, match="bounded horizon"):
        AdaptiveFlow((0.0,) * 15_627, ((FluxSegment(64, 0.0, 0.0),),) * 15_626)
