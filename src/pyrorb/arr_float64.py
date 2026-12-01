"""Prospective ARR2019 binary64 arithmetic leaves, not an admitted preparation API.

The caller must first apply the canonical ARR source/domain and policy gates on
Decimal values, and retain source identities, original patterns and clocks. No
sampling, losses, engine selection, serialization, or source selection occurs here.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from decimal import Decimal

from pyrorb.arr_arf import ARFCoefficients, NegativePolicy, published_coefficients
from pyrorb.arr_data import ARRFormatError

# Eq. 2.4.1 constants supplied by the canonical equation owner, in equation order.
ShortARFCoefficients = tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]


def _finite_float(value: Decimal) -> float:
    if not value.is_finite():
        msg = "ARR float64 operand must be finite"
        raise ARRFormatError(msg)
    result = float(value)
    if not math.isfinite(result) or (value != 0 and abs(result) < sys.float_info.min):
        msg = "ARR float64 operand outside normal finite binary64 range"
        raise ARRFormatError(msg)
    return result


def _nonnegative_float(value: Decimal) -> float:
    if not value.is_finite() or value < 0:
        msg = "ARR float64 rainfall operand must be finite and nonnegative"
        raise ARRFormatError(msg)
    return _finite_float(value)


def _checked_product(left: float, right: float, divisor: float = 1.0) -> float:
    result = left * right / divisor
    if not math.isfinite(result) or (left != 0 and right != 0 and result < sys.float_info.min):
        msg = "ARR float64 rainfall product outside normal finite binary64 range"
        raise ARRFormatError(msg)
    return result


def _total(values: tuple[float, ...]) -> float:
    try:
        return math.fsum(values)
    except OverflowError as exc:
        msg = "ARR float64 rainfall total overflow"
        raise ARRFormatError(msg) from exc


@dataclass(frozen=True, slots=True)
class Float64ARFTerms:
    """Three AEP-independent terms of either canonical ARR equation."""

    base: float
    probability_coefficient: float
    duration_coefficient: float

    def evaluate(self, probability_term: float) -> float:
        """Keep the two products separate; leave bounds to the policy layer."""
        return (
            self.base + self.probability_coefficient * probability_term + self.duration_coefficient * probability_term
        )


def short_arf_terms(area_km2: Decimal, duration_min: int, coefficients: ShortARFCoefficients) -> Float64ARFTerms:
    """Eq. 2.4.1 fixed terms for a canonically admitted evaluation area/duration.

    Constants are (a, b, c, d, e, f, g, h, j, i), with d positive and i negative.
    """
    area = _finite_float(area_km2)
    duration = float(duration_min)
    a, b, c, d, e, f, g, h, j, i = map(_finite_float, coefficients)
    return Float64ARFTerms(
        1.0 - a * (area**b - c * math.log10(duration)) * duration**-d,
        e * area**f * duration**g,
        h * area**j * 10.0 ** (i * (duration - 180.0) ** 2 / 1440.0),
    )


def require_published_float64_coefficients(coefficients: ARFCoefficients) -> None:
    """Restrict the initial candidate to the actual published regional source.

    Legacy or modified coefficient sets need separate qualification, even if
    their rounded numerical values agree with the published table.
    """
    if coefficients.origin != "arr2019_book2_table_2_4_2":
        msg = "ARR float64 candidate requires published regional coefficients"
        raise ARRFormatError(msg)
    if coefficients != published_coefficients(coefficients.region):
        msg = "ARR float64 coefficients differ from their published regional identity"
        raise ARRFormatError(msg)


def long_arf_terms(area_km2: Decimal, duration_min: int, coefficients: ARFCoefficients) -> Float64ARFTerms:
    """Eq. 2.4.2 fixed terms; consume the existing authoritative coefficient object."""
    require_published_float64_coefficients(coefficients)
    area = _finite_float(area_km2)
    duration = float(duration_min)
    a, b, c, d, e, f, g, h, i = map(_finite_float, coefficients.values)
    try:
        terms = Float64ARFTerms(
            1.0 - a * (area**b - c * math.log10(duration)) * duration**-d,
            e * area**f * duration**g,
            h * 10.0 ** (i * area * duration / 1440.0),
        )
    except (OverflowError, ValueError) as exc:
        msg = "Unrepresentable ARR float64 ARF terms"
        raise ARRFormatError(msg) from exc
    if h != 0 and terms.duration_coefficient < sys.float_info.min:
        msg = "ARR float64 long-duration exponential term is subnormal or underflows"
        raise ARRFormatError(msg)
    return terms


def arf_probability_term(aep_percent: Decimal) -> float:
    """Convert only the original, already domain-checked AEP percentage."""
    return 0.3 + math.log10(_finite_float(aep_percent) / 100.0)


def bounded_arf(value: float, negative_policy: NegativePolicy) -> tuple[float, bool]:
    """Return the factor and explicit negative-floor diagnostic, never hide NaN."""
    if not math.isfinite(value):
        msg = "Nonfinite ARR float64 ARF calculation"
        raise ARRFormatError(msg)
    # NP-E prospective ARF screen. Without a reviewed sign/cap enclosure,
    # refuse ambiguous raw equation results; structural unity is dispatched
    # separately on the exact source area. This is a candidate restriction.
    if abs(value) <= 1e-11 or abs(value - 1.0) <= 1e-11:
        msg = "ARR float64 ARF near a physical bound requires authoritative precision"
        raise ARRFormatError(msg)
    if value < 0:
        if negative_policy != "floor_zero":
            msg = "Negative ARF outside physical bounds; explicitly select floor_zero if reviewed"
            raise ARRFormatError(msg)
        return 0.0, True
    return min(1.0, value), False


def interpolate_arf_duration(short: float, long: float, duration_min: int) -> float:
    """Eq. 2.4.3, after both endpoints have been individually bounded."""
    return short + (long - short) * (duration_min - 720) / 720.0


def small_area_arf_term(area_km2: Decimal) -> float:
    """Eq. 2.4.4 invariant, only for exactly admitted 1 < area < 10."""
    term = _finite_float(area_km2) ** 0.4 - 1.0
    if term <= 0:
        msg = "ARR float64 small-area interpolation term rounds to zero"
        raise ARRFormatError(msg)
    return term


def interpolate_arf_area(at_ten: float, area_term: float) -> float:
    """Eq. 2.4.4, after the 10 km2 duration factor has been bounded."""
    return 1.0 - (0.6614 * (1.0 - at_ten)) * area_term


@dataclass(frozen=True, slots=True)
class Float64Rainfall:
    """Arithmetic result only; source tokens and the physical grid stay upstream."""

    gross_burst_mm: tuple[float, ...]
    arf_factor: float
    areal_burst_mm: tuple[float, ...]
    areal_burst_total_mm: float
    preburst_depth_mm: float
    preburst_mm: tuple[float, ...]
    combined_total_mm: float

    def combined_prefix_percent(self) -> tuple[float, ...]:
        """Positive PB representation on the existing original burst basis."""
        if not self.preburst_depth_mm:
            return ()
        if not self.areal_burst_total_mm:
            msg = "Positive preburst requires positive represented burst depth"
            raise ARRFormatError(msg)
        return tuple(_checked_product(value, 100.0, self.areal_burst_total_mm) for value in self.preburst_mm)


@dataclass(frozen=True, slots=True)
class Float64Pattern:
    """Request-local computational copy of an already admitted exact TP."""

    percentages: tuple[float, ...]

    @classmethod
    def from_admitted(cls, percentages: tuple[Decimal, ...]) -> Float64Pattern:
        """The caller retains exact original 100% and source/grid checks."""
        return cls(tuple(_nonnegative_float(value) for value in percentages))

    def distribute(self, depth: float) -> tuple[float, ...]:
        """Distribute depth without normalising or dropping any original bin."""
        return tuple(_checked_product(depth, percentage, 100.0) for percentage in self.percentages)


def prepare_float64_rainfall(
    pattern: Float64Pattern,
    depth_mm: Decimal,
    arf_factor: float,
    *,
    preburst_pattern: Float64Pattern | None = None,
    preburst_depth_mm: Decimal = Decimal(0),
    preburst_ratio: Decimal | None = None,
) -> Float64Rainfall:
    """Prepare gross increments, apply ARF once and assemble declared preburst.

    The caller selects the fixed or ratio depth basis and retains the full storm
    IL and exact grid. Zero PB does not introduce bins. No implicit subtraction
    or loss application.
    """
    if not math.isfinite(arf_factor) or not 0 <= arf_factor <= 1:
        msg = "ARR float64 rainfall requires an admitted ARF factor in [0, 1]"
        raise ARRFormatError(msg)
    gross = pattern.distribute(_nonnegative_float(depth_mm))
    areal = tuple(_checked_product(value, arf_factor) for value in gross)
    burst = _total(areal)
    pb = (
        _nonnegative_float(preburst_depth_mm)
        if preburst_ratio is None
        else _checked_product(_nonnegative_float(preburst_ratio), burst)
    )
    if pb and preburst_pattern is None:
        msg = "Positive gross preburst requires a declared temporal pattern"
        raise ARRFormatError(msg)
    if pb and not burst:
        msg = "Positive preburst requires positive represented burst depth"
        raise ARRFormatError(msg)
    prefix = preburst_pattern.distribute(pb) if preburst_pattern is not None and pb else ()
    return Float64Rainfall(gross, arf_factor, areal, burst, pb, prefix, _total((*prefix, *areal)))
