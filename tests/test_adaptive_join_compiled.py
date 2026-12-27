"""Packed confluence tests use the complete reference flux, not only sample Q."""

from __future__ import annotations

from array import array

import pytest

from pyrorb.reach_routing import (
    AdaptiveFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
    combine_adaptive_flows,
)


def _pack(flow: AdaptiveFlow) -> array[float]:
    return array(
        "d",
        (v for interval in flow.intervals for segment in interval for v in (segment.end, segment.left, segment.right)),
    )


@pytest.mark.parametrize("ends", [(64,), (32, 64), (16, 32, 64), tuple(range(1, 65))])
@pytest.mark.parametrize("right_ends", [(64,), (32, 48, 64), tuple(range(1, 65))])
def test_join_preserves_every_endpoint(ends: tuple[int, ...], right_ends: tuple[int, ...]) -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_join_compiled import join  # noqa: PLC0415 -- optional JIT only after availability check

    # Deliberately discontinuous segment boundaries; endpoint shortcuts and
    # interior interpolation must select the correct side of each segment.
    left_interval = tuple(FluxSegment(end, 2.0 ** (-end), 1.23456789 + end) for end in ends)
    right_interval = tuple(FluxSegment(end, 6.789 + end, 2.0 ** (-end)) for end in right_ends)
    left = AdaptiveFlow((1.0, 2.0, 0.0), (left_interval, left_interval))
    right = AdaptiveFlow((3.0, 4.0, 0.0), (right_interval, (FluxSegment(64, 0.0, 0.0),)))
    expected = combine_adaptive_flows(left, right, "sample overflow")
    a, b = _pack(left), _pack(right)
    output = array("d", [-1.0]) * (3 * 128)
    count, maximum = join(a, b, output)
    assert output[: count * 3] == _pack(expected)
    assert maximum == max(map(len, expected.intervals))
    assert output[count * 3 :] == array("d", [-1.0]) * (len(output) - count * 3)
    assert a == _pack(left)
    assert b == _pack(right)


def test_join_alias_and_empty() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_join_compiled import join  # noqa: PLC0415 -- optional JIT only after availability check

    source = array("d", [64.0, 1.0, 2.0])
    output = array("d", [0.0]) * 3
    assert join(source, source, output) == (1, 1)
    assert output == array("d", [64.0, 2.0, 4.0])
    with pytest.raises(RoutingDomainError, match="alias"):
        join(source, output, source)
    with pytest.raises(RoutingDomainError, match="alias"):
        join(output, source, source)
    assert join(array("d"), array("d"), output) == (0, 0)


@pytest.mark.parametrize(
    ("left", "right", "capacity", "message"),
    [
        ([64.0, 1.0, 2.0], [64.0, 1.0, 2.0], 0, "capacity"),
        ([32.0, 1.0, 2.0], [64.0, 1.0, 2.0], 6, "entire"),
        ([64.0, 1.0, 2.0], [], 6, "matching"),
        ([64.0, 1.0], [], 6, "triples"),
        ([24.0, 1.0, 2.0], [64.0, 1.0, 2.0], 6, "dyadic"),
        ([float("nan"), 1.0, 2.0], [64.0, 1.0, 2.0], 6, "dyadic"),
        ([64.0, -1.0, 2.0], [64.0, 1.0, 2.0], 6, "nonnegative"),
        ([64.0, 1.0, float("inf")], [64.0, 1.0, 2.0], 6, "nonnegative"),
    ],
)
def test_join_refuses_malformed_or_undersized_buffers(
    left: list[float], right: list[float], capacity: int, message: str
) -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_join_compiled import join  # noqa: PLC0415 -- optional JIT only after availability check

    with pytest.raises(RoutingDomainError, match=message):
        join(array("d", left), array("d", right), array("d", [0.0]) * capacity)


def test_join_refuses_flux_overflow() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_join_compiled import join  # noqa: PLC0415 -- optional JIT only after availability check

    source = array("d", [64.0, 1e308, 1e308])
    with pytest.raises(RoutingNumericalError, match="Adaptive confluence flux overflowed"):
        join(source, source, array("d", [0.0]) * 3)
