"""Regression controls for scalar reference recursion and fully refined dispatch."""

from dataclasses import FrozenInstanceError

import pytest

from pyrorb.reach_routing import (
    AdaptiveFlow,
    AdaptiveSteps,
    FluxSegment,
    adaptive_interval_volumes,
    route_adaptive_reach,
)


def test_reference_split_dispatch_preserves_complete_linear_result() -> None:
    # Exact baseline from ace6cfb5; the linear law avoids platform-specific
    # power evaluation. Both reusable and invalidated half-step trials occur.
    source = AdaptiveFlow((0.0, 1.0, 0.0), ((FluxSegment(64, 0.0, 1.0),), (FluxSegment(64, 1.0, 0.0),)))
    result, steps = route_adaptive_reach(source, coefficient_k=1.0, exponent_m=1.0, time_step_hours=1.0)
    expected = AdaptiveFlow(
        (0.0, 0.36667424958992345, 0.39991674184459725),
        (
            (
                FluxSegment(8, 0.0, 0.007352941176470588),
                FluxSegment(16, 0.007352941176470588, 0.02854671280276817),
                FluxSegment(24, 0.02854671280276817, 0.061952981884795436),
                FluxSegment(32, 0.061952981884795436, 0.10613498401599597),
                FluxSegment(48, 0.10613498401599597, 0.2214383209013302),
                FluxSegment(64, 0.2214383209013302, 0.36667424958992345),
            ),
            (
                FluxSegment(8, 0.36667424958992345, 0.43383022022640305),
                FluxSegment(16, 0.43383022022640305, 0.4783796060821204),
                FluxSegment(24, 0.4783796060821204, 0.5029820053665768),
                FluxSegment(32, 0.5029820053665768, 0.5099841223822736),
                FluxSegment(40, 0.5099841223822736, 0.5014565785725944),
                FluxSegment(48, 0.5014565785725944, 0.4792263928581716),
                FluxSegment(56, 0.4792263928581716, 0.44490564075721023),
                FluxSegment(64, 0.44490564075721023, 0.39991674184459725),
            ),
        ),
    )
    assert result == expected
    assert steps == AdaptiveSteps(14, 12, 0, 8, 0)
    assert adaptive_interval_volumes(result, 1.0) == adaptive_interval_volumes(expected, 1.0)
    with pytest.raises(FrozenInstanceError):
        setattr(result, "samples_m3_s", ())  # noqa: B010 -- deliberately exercise runtime immutability


def test_reference_dense_dispatch_preserves_implicit_diagnostics() -> None:
    source = AdaptiveFlow((1.0, 0.0), (tuple(FluxSegment(i, 0.0, 0.0) for i in range(1, 65)),))
    result, steps = route_adaptive_reach(source, coefficient_k=0.00390625, exponent_m=1.0, time_step_hours=1.0)
    # Each implicit step divides Q by 5 exactly in the specified order.
    previous = 1.0
    for i, segment in enumerate(result.intervals[0], 1):
        previous = 0.00390625 * previous / (0.00390625 + 1.0 / 64)
        assert segment == FluxSegment(i, previous, previous)
    assert steps == AdaptiveSteps(64, 0, 64, 64, 0)
    assert result.samples_m3_s == (1.0, previous)
