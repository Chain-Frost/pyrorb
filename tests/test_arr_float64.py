"""Prospective binary64 leaves: same equations, separately screened arithmetic."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from decimal import Context, Decimal, localcontext

import pytest

from pyrorb.arr_arf import ARFCoefficients, NegativePolicy, calculate_arr2019_arf, published_coefficients
from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_float64 import (
    Float64Pattern,
    ShortARFCoefficients,
    arf_probability_term,
    bounded_arf,
    interpolate_arf_area,
    interpolate_arf_duration,
    long_arf_terms,
    prepare_float64_rainfall,
    require_published_float64_coefficients,
    short_arf_terms,
    small_area_arf_term,
)

# Test composition only. Production source validation, equation constants and
# branch/provenance dispatch remain with the canonical arr_arf owner.
SHORT: ShortARFCoefficients = (
    Decimal("0.287"),
    Decimal("0.265"),
    Decimal("0.439"),
    Decimal("0.36"),
    Decimal("0.00226"),
    Decimal("0.226"),
    Decimal("0.125"),
    Decimal("0.0141"),
    Decimal("0.213"),
    Decimal("-0.021"),
)
REGIONS = (
    "East Coast North",
    "Semi-arid Inland Queensland",
    "Tasmania",
    "South-West Western Australia",
    "Central New South Wales",
    "South-East Coast",
    "Southern Semi-arid",
    "Southern Temperate",
    "Northern Coastal",
    "Inland Arid",
)


def prepared_factor(
    area: Decimal, duration: int, coefficients: ARFCoefficients, negative_policy: NegativePolicy = "reject"
) -> Callable[[Decimal], float]:
    """Test-only composition after the canonical exact admission gates."""
    if area <= 1:
        return lambda _: 1.0
    evaluation_area = max(area, Decimal(10))
    short = short_arf_terms(evaluation_area, min(duration, 720), SHORT) if duration < 1440 else None
    long = long_arf_terms(evaluation_area, max(duration, 1440), coefficients) if duration > 720 else None
    area_term = small_area_arf_term(area) if area < 10 else None

    def evaluate(aep: Decimal) -> float:
        probability = arf_probability_term(aep)
        if short is None:
            assert long is not None
            factor, _ = bounded_arf(long.evaluate(probability), negative_policy)
        elif long is None:
            factor, _ = bounded_arf(short.evaluate(probability), negative_policy)
        else:
            lower, _ = bounded_arf(short.evaluate(probability), negative_policy)
            upper, _ = bounded_arf(long.evaluate(probability), negative_policy)
            factor = interpolate_arf_duration(lower, upper, duration)
        if area_term is not None and factor != 1.0:
            factor, _ = bounded_arf(interpolate_arf_area(factor, area_term), negative_policy)
        return factor

    return evaluate


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize(
    ("area", "duration"),
    [
        ("0.5", 30),
        ("1", 10080),
        ("5", 60),
        ("9.99", 721),
        ("10", 720),
        ("1000", 720),
        ("1000.01", 721),
        ("245.07", 1440),
        ("30000", 10080),
    ],
)
def test_binary64_equation_against_high_precision(region: str, area: str, duration: int) -> None:
    exact_area = Decimal(area)
    coefficients = published_coefficients(region)
    if area == "30000" and duration == 10080 and region in {"Southern Temperate", "Northern Coastal"}:
        # Previously numerically close, but an unqualified nonzero exponential
        # term was silently rounded into the subnormal range or to zero.
        with pytest.raises(ARRFormatError, match="subnormal or underflows"):
            prepared_factor(exact_area, duration, coefficients, "floor_zero")
        return
    candidate = prepared_factor(exact_area, duration, coefficients, "floor_zero")
    for aep in (Decimal(1), Decimal(2), Decimal(50)):
        with localcontext(Context(prec=80)):
            reference = calculate_arr2019_arf(
                catchment_area_km2=exact_area,
                duration_min=duration,
                aep_percent=aep,
                coefficients=coefficients,
                negative_policy="floor_zero",
            )
        assert abs(Decimal(candidate(aep)) - reference.factor) <= Decimal("1e-11")
        if exact_area <= 1:
            assert candidate(aep) == 1.0


def test_arf_raw_bounds_are_not_silently_clamped() -> None:
    assert bounded_arf(1.1, "reject") == (1.0, False)
    assert bounded_arf(-0.1, "floor_zero") == (0.0, True)
    with pytest.raises(ARRFormatError, match="Negative ARF"):
        bounded_arf(-0.1, "reject")
    for value in (0.0, -1e-12, 1e-12, 1.0, 1.0 + 1e-12):
        with pytest.raises(ARRFormatError, match="near a physical bound"):
            bounded_arf(value, "floor_zero")
    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ARRFormatError, match="Nonfinite"):
            bounded_arf(value, "reject")


@pytest.mark.parametrize("depth", ["0", "1e-250", "47.1234567890123456789", "1000"])
@pytest.mark.parametrize("factor", [0.0, 0.9234567890123456, 1.0])
def test_rainfall_increments_and_balance(depth: str, factor: float) -> None:
    weights = (Decimal(0), Decimal("15.125"), Decimal("84.875"), Decimal(0))
    pattern = Float64Pattern.from_admitted(weights)
    result = prepare_float64_rainfall(pattern, Decimal(depth), factor)
    with localcontext(Context(prec=80)):
        expected = tuple(Decimal(depth) * value / 100 * Decimal(factor) for value in weights)
        for value, oracle in zip(result.areal_burst_mm, expected, strict=True):
            assert abs(Decimal(value) - oracle) <= abs(oracle) * Decimal("4e-15")
        expected_total = sum(expected)
        assert abs(Decimal(result.combined_total_mm) - expected_total) <= abs(expected_total) * Decimal("4e-15")
    assert result.gross_burst_mm[0] == result.gross_burst_mm[-1] == 0
    assert result.areal_burst_mm[0] == result.areal_burst_mm[-1] == 0
    assert result.preburst_mm == ()


@pytest.mark.parametrize("ratio_basis", [False, True])
@pytest.mark.parametrize("depth", ["0", "5", "10", "20"])
def test_preburst_preserves_declared_bins_and_burst(ratio_basis: bool, depth: str) -> None:
    pattern = Float64Pattern.from_admitted((Decimal(25), Decimal(75)))
    prefix = Float64Pattern.from_admitted((Decimal(0), Decimal(100), Decimal(0)))
    pb = Decimal(depth)
    result = prepare_float64_rainfall(
        pattern,
        Decimal(100),
        0.5,
        preburst_pattern=prefix,
        preburst_depth_mm=Decimal(0) if ratio_basis else pb,
        preburst_ratio=pb / 50 if ratio_basis else None,
    )
    assert result.areal_burst_mm == (12.5, 37.5)
    assert result.preburst_depth_mm == float(pb)
    assert result.combined_total_mm == 50 + float(pb)
    assert result.preburst_mm == ((0.0, float(pb), 0.0) if pb else ())
    assert result.combined_prefix_percent() == ((0.0, float(pb) * 2, 0.0) if pb else ())


def test_unrepresentable_or_incomplete_rainfall_refuses() -> None:
    pattern = Float64Pattern.from_admitted((Decimal(100),))
    for depth in (Decimal("1e-400"), Decimal("1e400"), Decimal(-1), Decimal("NaN")):
        with pytest.raises(ARRFormatError):
            prepare_float64_rainfall(pattern, depth, 1.0)
    with pytest.raises(ARRFormatError, match="product outside"):
        prepare_float64_rainfall(pattern, Decimal("1e-300"), 1e-100)
    with pytest.raises(ARRFormatError, match="requires a declared"):
        prepare_float64_rainfall(pattern, Decimal(1), 1.0, preburst_depth_mm=Decimal(1))
    with pytest.raises(ARRFormatError, match="positive represented burst"):
        prepare_float64_rainfall(pattern, Decimal(0), 1.0, preburst_pattern=pattern, preburst_depth_mm=Decimal(1))


@pytest.mark.parametrize("region", REGIONS)
def test_raw_long_equation_independent_oracle(region: str) -> None:
    coefficients = published_coefficients(region)
    area, duration, aep = Decimal("843.21"), Decimal(2880), Decimal("7.123456789")
    actual = long_arf_terms(area, int(duration), coefficients).evaluate(arf_probability_term(aep))
    with localcontext(Context(prec=80)):
        a, b, c, d, e, f, g, h, i = coefficients.values
        probability = Decimal("0.3") + (aep / 100).log10()
        expected = 1 - a * (area**b - c * duration.log10()) / duration**d
        expected += (e * area**f * duration**g + h * Decimal(10) ** (i * area * duration / 1440)) * probability
        assert abs(Decimal(actual) - expected) <= Decimal("1e-11")


@pytest.mark.parametrize(
    ("area", "duration", "aep", "message"),
    [
        ("1000.00000000000000001", 720, "1", "inapplicable"),
        ("30000.00000000000000001", 1440, "1", "catchment area"),
        ("10", 720, "50.00000000000000001", "maximum is 50"),
        ("10", 720, "0.99999999999999999999", "extrapolation below 1"),
        ("10", 29, "1", "below 30"),
    ],
)
def test_exact_canonical_admission_must_precede_float_conversion(
    area: str, duration: int, aep: str, message: str
) -> None:
    """Canonical refusal, not yet a test of the unimplemented product adapter."""
    with pytest.raises(ARRFormatError, match=message):
        calculate_arr2019_arf(
            catchment_area_km2=Decimal(area),
            duration_min=duration,
            aep_percent=Decimal(aep),
            coefficients=published_coefficients(REGIONS[0]),
        )


@pytest.mark.parametrize("region", ["Southern Temperate", "Northern Coastal"])
def test_large_long_duration_nonzero_exponential_underflow_refuses(region: str) -> None:
    coefficients = published_coefficients(region)
    area, duration = Decimal(30000), Decimal(10080)
    with localcontext(Context(prec=80)):
        h, i = coefficients.values[-2:]
        exponential = h * Decimal(10) ** (i * area * duration / 1440)
        assert 0 < exponential < Decimal("2.2250738585072014e-308")
        reference = calculate_arr2019_arf(
            catchment_area_km2=area,
            duration_min=int(duration),
            aep_percent=Decimal(1),
            coefficients=coefficients,
            negative_policy="floor_zero",
        )
        assert 0 <= reference.factor <= 1
    with pytest.raises(ARRFormatError, match="subnormal or underflows"):
        long_arf_terms(area, int(duration), coefficients)


def test_canonical_zero_exponential_remains_structural_zero() -> None:
    coefficients = published_coefficients("Inland Arid")
    assert coefficients.values[-2] == 0
    assert long_arf_terms(Decimal(30000), 10080, coefficients).duration_coefficient == 0


def test_only_verified_published_coefficients_admitted() -> None:
    published = published_coefficients("East Coast North")
    require_published_float64_coefficients(published)
    legacy = replace(published, origin="legacy_datahub", source_sha256="0" * 64)
    values = published.values
    # Distinct source coefficients that round to identical binary64 values.
    changed = replace(
        published,
        values=(Decimal("0.32700000000000000001"), *values[1:]),
    )
    assert float(changed.values[0]) == float(published.values[0])
    with pytest.raises(ARRFormatError, match="requires published"):
        long_arf_terms(Decimal(10), 1440, legacy)
    with pytest.raises(ARRFormatError, match="published regional identity"):
        long_arf_terms(Decimal(10), 1440, changed)


def test_adjacent_small_area_does_not_silently_become_unity() -> None:
    area = Decimal("1.00000000000000000001")
    assert float(area) == 1.0
    coefficients = published_coefficients("East Coast North")
    with localcontext(Context(prec=80)):
        reference = calculate_arr2019_arf(
            catchment_area_km2=area,
            duration_min=30,
            aep_percent=Decimal(1),
            coefficients=coefficients,
        )
    assert "SMALL_AREA_INTERPOLATION_EQ_2_4_4" in reference.method_steps
    assert reference.factor < 1
    assert prepared_factor(Decimal(1), 30, coefficients)(Decimal(1)) == 1.0
    with pytest.raises(ARRFormatError, match="interpolation term rounds to zero"):
        small_area_arf_term(area)
