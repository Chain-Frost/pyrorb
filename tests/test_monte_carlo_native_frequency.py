"""Independent analytical controls for the admitted #190 result policy."""

from __future__ import annotations

import math
from dataclasses import replace
from statistics import NormalDist

import pytest

from pyrorb.monte_carlo_effective import MCInputError
from pyrorb.monte_carlo_native_frequency import (
    NativeFrequencyAnchor,
    NativeFrequencyDivision,
    NativeFrequencyKnot,
    NativeFrequencyMetadata,
    _interpolate_flow,  # pyright: ignore[reportPrivateUsage]
    _reliability_bounds,  # pyright: ignore[reportPrivateUsage]
    native_frequency,
)


def _metadata() -> NativeFrequencyMetadata:
    return NativeFrequencyMetadata(
        "a" * 64,
        "b" * 64,
        "authored",
        60,
        "outlet",
        "c" * 64,
        4,
        tuple(
            NativeFrequencyAnchor(label, p)
            for label, p in (
                ("79%", 0.79),
                ("20%", 0.20),
                ("10%", 0.10),
                ("2%", 0.02),
                ("1.1%", 0.011),
            )
        ),
        (
            NativeFrequencyDivision("frequent", 0.80, 0.40),
            NativeFrequencyDivision("middle", 0.40, 0.10),
            NativeFrequencyDivision("rare", 0.10, 0.01),
        ),
    )


def test_native_frequency_hand_control() -> None:
    metadata = _metadata()
    third_knot = 10**1.5
    peaks = {
        "frequent": (0.0, 1.0, 10.0, 20.0),
        "middle": (0.0, 5.0, 20.0, 40.0),
        "rare": (0.0, 2.0, third_knot, 100.0),
    }
    result = native_frequency(metadata, peaks)
    assert result.nominal_division_masses == pytest.approx((0.60, 0.30, 0.10))
    flows = (math.sqrt(0.1), math.sqrt(10), third_knot)
    assert [knot.threshold_m3_s for knot in result.knots] == pytest.approx(flows)
    # Direct counts at the three thresholds: (3,3,3), (2,3,2), (0,1,2).
    # The rare peak exactly at the third threshold contributes.
    contributions = (
        (0.03 * math.sqrt(3), 0.225, 0.05 * math.sqrt(3)),
        (0.03 * math.sqrt(2), 0.225, 0.05 * math.sqrt(2)),
        (0.0, 0.075, 0.05 * math.sqrt(2)),
    )
    scores: list[float] = []
    for knot, row in zip(result.knots, contributions, strict=True):
        assert knot.division_contributions == pytest.approx(row)
        assert knot.total_exceedance == pytest.approx(sum(row))
        scores.append(NormalDist().inv_cdf(1 - sum(row)))
    z = NormalDist().inv_cdf(0.80)
    # .20 falls between the second and third knots; .02 extrapolates from the last pair.
    expected = flows[1] + (flows[2] - flows[1]) * (z - scores[1]) / (scores[2] - scores[1])
    assert result.targets[0].peak_m3_s == pytest.approx(expected)
    assert [target.source_label for target in result.targets] == ["20%", "10%", "2%"]
    assert [target.native_interval_warning for target in result.targets] == [False, True, True]
    assert result.reliability_bounds_m3_s == pytest.approx((flows[0], flows[-1]))
    assert native_frequency(replace(metadata, anchors=metadata.anchors[::-1]), peaks).targets == result.targets[::-1]
    repeated = native_frequency(metadata, peaks, include_repeated_rare_anchor=True)
    assert [row.aep for row in repeated.targets] == [0.20, 0.10, 0.02, 0.011]
    assert repeated.targets[:-1] == result.targets
    reversed_repeated = native_frequency(
        replace(metadata, anchors=metadata.anchors[::-1]), peaks, include_repeated_rare_anchor=True
    )
    assert reversed_repeated.targets == repeated.targets[::-1]


def test_native_frequency_uses_flow_coordinates_and_adjacent_repeated_scores() -> None:
    scores = (0.0, 1.0, 1.0, 3.0, 3.0)
    knots = tuple(
        NativeFrequencyKnot(flow, (), 0.5, score)
        for flow, score in zip((2.0, 4.0, 8.0, 16.0, 32.0), scores, strict=True)
    )
    assert _interpolate_flow(-2.0, scores, knots) == 0.0
    assert _interpolate_flow(1.0, scores, knots) == 8.0
    assert _interpolate_flow(2.0, scores, knots) == 12.0
    assert _interpolate_flow(3.0, scores, knots) == 32.0
    assert _interpolate_flow(4.0, scores, knots) == 32.0
    assert _interpolate_flow(-1.0, (1.0, 1.0, 3.0), knots[:3]) == 4.0


def test_native_reliability_scans_strictly_below_twenty_percent() -> None:
    knots = (
        NativeFrequencyKnot(1.0, (0.10, 0.10, 0.30), 0.50, 0.0),
        NativeFrequencyKnot(2.0, (0.05, 0.35, 0.10), 0.50, 0.0),
        NativeFrequencyKnot(3.0, (0.01, 0.40, 0.09), 0.50, 0.0),
        NativeFrequencyKnot(4.0, (0.0, 0.40, 0.10), 0.50, 0.0),
    )
    assert _reliability_bounds(knots) == (2.0, 3.0)
    assert _reliability_bounds(knots[:1]) == (1.0, 1.0)


@pytest.mark.parametrize(
    ("frequent", "rare", "message"),
    [
        ((0.0, 1.0, 10.0, 100.0), (0.0,), "configured count"),
        ((0.0, 1.0, 10.0, 100.0), (0.0, 1.0, 2.0, float("inf")), "finite nonnegative"),
        ((0.0, 1.0, 10.0, 100.0), (0.0, 1.0, 2.0, -1.0), "finite nonnegative"),
        ((0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), "dry or degenerate"),
        ((2.0, 2.0, 2.0, 2.0), (2.0, 2.0, 2.0, 2.0), "dry or degenerate"),
        ((0.01, 0.02, 0.03, 0.04), (0.01, 0.02, 0.03, 0.04), "exceedance strictly between"),
    ],
)
def test_native_frequency_rejects_unsupported_populations(
    frequent: tuple[float, ...], rare: tuple[float, ...], message: str
) -> None:
    with pytest.raises(MCInputError, match=message):
        native_frequency(_metadata(), {"frequent": frequent, "middle": frequent, "rare": rare})
