"""Source-domain dispatch and representation for prospective binary64 preparation.

The existing Decimal ARR method is the default. These functions do not admit
an MC ledger, apply losses, choose routing or claim scientific qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .arr_arf import (
    SHORT_ARF_COEFFICIENTS,
    ARFBranch,
    ARFCoefficients,
    arr2019_arf_branch,
    validate_arr2019_arf_inputs,
)
from .arr_data import ARRFormatError
from .arr_float64 import (
    Float64ARFTerms,
    Float64Pattern,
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
from .preparation_profile import PreparedFloat64Rainfall
from .single_storm import PreparedRainfallStorm


@dataclass(frozen=True, slots=True)
class PreparedFloat64ARF:
    """Strict published ARR2019 domain, with request-local binary64 fixed terms.

    Validate original Decimal operands before conversion. Do not use legacy
    coefficient sources, short-duration extrapolation or implicit fallback.
    The published rare-AEP extension requires an explicit opt-in.
    """

    area_km2: Decimal
    duration_min: int
    coefficients: ARFCoefficients
    _branch: ARFBranch = field(init=False, repr=False)
    _short: Float64ARFTerms | None = field(init=False, repr=False)
    _long: Float64ARFTerms | None = field(init=False, repr=False)
    _area_term: float | None = field(init=False, repr=False)

    def _validate(self, aep_percent: Decimal, *, allow_rare_aep_extension: bool = False) -> None:
        validate_arr2019_arf_inputs(
            self.area_km2,
            self.duration_min,
            aep_percent,
            self.coefficients,
            allow_short_extrapolation=False,
            allow_rare_aep_extension=allow_rare_aep_extension,
            negative_policy="reject",
        )

    def __post_init__(self) -> None:
        self._validate(Decimal(1))
        require_published_float64_coefficients(self.coefficients)
        branch = arr2019_arf_branch(self.area_km2, self.duration_min)
        area = max(self.area_km2, Decimal(10))
        object.__setattr__(self, "_branch", branch)
        object.__setattr__(
            self,
            "_short",
            short_arf_terms(area, min(self.duration_min, 720), SHORT_ARF_COEFFICIENTS)
            if branch in {"short", "interpolate"}
            else None,
        )
        object.__setattr__(
            self,
            "_long",
            long_arf_terms(area, max(self.duration_min, 1440), self.coefficients)
            if branch in {"long", "interpolate"}
            else None,
        )
        object.__setattr__(
            self,
            "_area_term",
            small_area_arf_term(self.area_km2) if 1 < self.area_km2 < 10 else None,
        )

    def calculate(self, aep_percent: Decimal, *, allow_rare_aep_extension: bool = False) -> float:
        """Evaluate the admitted AEP, retaining endpoint bound decisions."""
        self._validate(aep_percent, allow_rare_aep_extension=allow_rare_aep_extension)
        if self._branch == "unity":
            return 1.0
        probability = arf_probability_term(aep_percent)
        short, long = self._short, self._long
        if short is None:
            if long is None:
                msg = "Missing canonical float64 ARF equation terms"
                raise ARRFormatError(msg)
            factor, _ = bounded_arf(long.evaluate(probability), "reject")
        elif long is None:
            factor, _ = bounded_arf(short.evaluate(probability), "reject")
        else:
            lower, _ = bounded_arf(short.evaluate(probability), "reject")
            upper, _ = bounded_arf(long.evaluate(probability), "reject")
            if lower == upper == 1.0:
                factor = 1.0
            else:
                factor, _ = bounded_arf(interpolate_arf_duration(lower, upper, self.duration_min), "reject")
        if self._area_term is not None and factor != 1.0:
            factor, _ = bounded_arf(interpolate_arf_area(factor, self._area_term), "reject")
        return factor


def prepare_float64_result(
    pattern: Float64Pattern,
    depth_mm: Decimal,
    arf_factor: float,
    *,
    preburst_pattern: Float64Pattern | None = None,
    preburst_depth_mm: Decimal = Decimal(0),
    preburst_ratio: Decimal | None = None,
) -> PreparedFloat64Rainfall:
    """Adapt NP-B's verified leaf to the typed preparation result, not a route."""
    result = prepare_float64_rainfall(
        pattern,
        depth_mm,
        arf_factor,
        preburst_pattern=preburst_pattern,
        preburst_depth_mm=preburst_depth_mm,
        preburst_ratio=preburst_ratio,
    )
    return PreparedFloat64Rainfall(
        arf_factor=result.arf_factor,
        gross_burst_increments_mm=result.gross_burst_mm,
        areal_burst_increments_mm=result.areal_burst_mm,
        preburst_depth_mm=result.preburst_depth_mm,
        preburst_increments_mm=result.preburst_mm,
        preburst_prefix_percentages=result.combined_prefix_percent(),
        total_mm=result.combined_total_mm,
    )


def computed_decimal(value: float) -> Decimal:
    """Round-trip only a computational binary64 value, never a source token."""
    return Decimal(repr(value))


def engineering_storm_from_float64(
    rainfall: PreparedFloat64Rainfall,
    *,
    timestep_min: int,
    calculation_increments: int,
    subarea_count: int,
) -> PreparedRainfallStorm:
    """Pass computed complete-storm bins to engineering routing without STM encoding.

    This in-memory bridge does not admit a persisted production request.
    Upstream must bind the original source grid, profile and full losses.
    """
    if type(timestep_min) is not int or timestep_min <= 0:
        msg = "Float64 engineering storm requires a positive integer-minute timestep"
        raise ARRFormatError(msg)
    return PreparedRainfallStorm(
        timestep_min / 60,
        calculation_increments,
        (*rainfall.preburst_increments_mm, *rainfall.areal_burst_increments_mm),
        subarea_count,
    )
