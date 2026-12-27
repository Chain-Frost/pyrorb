"""Preserve reference weighted summation and timestep scaling for packed fluxes."""

from __future__ import annotations

import math
import random
from array import array

import pytest

from pyrorb.reach_routing import (
    AdaptiveFlow,
    FluxSegment,
    RoutingDomainError,
    RoutingNumericalError,
    adaptive_interval_volumes,
)


def test_compiled_weights_match_heterogeneous_and_extreme_fluxes() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    tiny = math.ulp(0.0)
    intervals = (
        (FluxSegment(64, 0.0, 0.0),),
        (FluxSegment(32, tiny, tiny), FluxSegment(48, 2 * tiny, tiny), FluxSegment(64, 0.0, 0.0)),
        tuple(FluxSegment(end, 1e80 if end == 1 else 1e64, 0.0) for end in range(1, 65)),
        (FluxSegment(16, 1e-300, 1e150), FluxSegment(32, 1e20, 1e150), FluxSegment(64, 0.0, 1e150)),
    )
    flow = AdaptiveFlow((0.0,) * (len(intervals) + 1), intervals)
    packed = PackedFlow.pack(flow)
    before = packed.segments[:]
    for hours in (0.5, 1.0, 1e-60, 1e60, 0.5):
        assert packed.volumes(hours) == adaptive_interval_volumes(flow, hours)
    assert packed.segments == before


def test_compiled_weights_randomised_dyadic_grids() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    generator = random.Random(85342)  # noqa: S311 -- reproducible numerical test
    intervals: list[tuple[FluxSegment, ...]] = []
    for _ in range(100):
        boundaries = [0, 64]
        for _ in range(generator.randrange(65)):
            choices = [index for index in range(len(boundaries) - 1) if boundaries[index + 1] - boundaries[index] > 1]
            if not choices:
                break
            index = generator.choice(choices)
            boundaries.insert(index + 1, (boundaries[index] + boundaries[index + 1]) // 2)
        intervals.append(
            tuple(
                FluxSegment(
                    end,
                    math.ldexp(generator.random(), generator.randrange(-1073, 900)),
                    math.ldexp(generator.random(), generator.randrange(-1073, 900)),
                )
                for end in boundaries[1:]
            )
        )
    flow = AdaptiveFlow((0.0,) * 101, tuple(intervals))
    packed = PackedFlow.pack(flow)
    for hours in (1.0, 0.125, 1e-100, 1.0):
        assert packed.volumes(hours) == adaptive_interval_volumes(flow, hours)


@pytest.mark.parametrize(
    ("interval", "hours"),
    [
        ((FluxSegment(64, 1e308, 1e308),), 1.0),
        ((FluxSegment(32, 5e306, 5e306), FluxSegment(64, 5e306, 5e306)), 1.0),
        ((FluxSegment(64, 1e300, 1e300),), 1e20),
        ((FluxSegment(64, 0.0, 0.0),), 1e308),
    ],
)
def test_compiled_weights_preserve_overflow_errors(interval: tuple[FluxSegment, ...], hours: float) -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    flow = AdaptiveFlow((0.0, 0.0), (interval,))
    with pytest.raises((OverflowError, RoutingNumericalError)) as expected:
        adaptive_interval_volumes(flow, hours)
    with pytest.raises(type(expected.value)) as actual:
        PackedFlow.pack(flow).volumes(hours)
    assert str(actual.value) == str(expected.value)


@pytest.mark.parametrize("hours", [0.0, -1.0, math.nan, math.inf])
def test_compiled_weights_validate_timestep_even_after_cache(hours: float) -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    packed = PackedFlow.source((1.0, 2.0))
    packed.volumes(1.0)
    with pytest.raises(RoutingDomainError, match="finite and positive"):
        packed.volumes(hours)


def test_compiled_weights_single_sample() -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    assert PackedFlow(array("d", [1.0]), array("d"), 0).volumes(1.0) == ()


@pytest.mark.parametrize(
    ("sample_count", "segments", "message"),
    [
        (2, [64.0, 1.0], "reporting grid"),
        (2, [64.0, 1.0, 2.0] * 2, "reporting grid"),
        (2, [32.0, 1.0, 2.0], "entire reporting interval"),
        (3, [32.0, 1.0, 2.0, 64.0, 1.0, 2.0], "entire reporting interval"),
        (2, [0.5, 1.0, 2.0], "dyadic partition"),
        (2, [math.nan, 1.0, 2.0], "dyadic partition"),
        (2, [32.0, 1.0, 2.0, 32.0, 1.0, 2.0], "dyadic partition"),
        (2, [24.0, 1.0, 2.0], "dyadic partition"),
    ],
)
def test_compiled_weights_refuse_malformed_partition(sample_count: int, segments: list[float], message: str) -> None:
    pytest.importorskip("numba")
    from pyrorb._adaptive_compiled import PackedFlow  # noqa: PLC0415 -- optional runtime

    packed = PackedFlow(array("d", [0.0]) * sample_count, array("d", segments), 2)
    with pytest.raises(RoutingDomainError, match=message):
        packed.volumes(1.0)


def test_compiled_weights_jit_failure_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numba")
    from importlib import import_module  # noqa: PLC0415 -- optional runtime

    from pyrorb import _adaptive_compiled as compiled  # noqa: PLC0415 -- optional runtime
    from pyrorb.reach_routing import ReachImplementationUnavailableError  # noqa: PLC0415 -- optional runtime

    error = import_module("numba.core.errors").NumbaError("deliberate compilation fault")

    def failure(_segments: array[float], _terms: array[float], _offsets: array[int]) -> None:
        raise error

    packed = compiled.PackedFlow.source((1.0, 2.0))
    with monkeypatch.context() as patch:
        patch.setattr(compiled, "_interval_weights", failure)
        with pytest.raises(ReachImplementationUnavailableError, match="interval weight compilation") as actual:
            packed.volumes(1.0)
        assert actual.value.__cause__ is error
    assert packed.volumes(1.0) == (5400.0,)
