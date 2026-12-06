"""ARR2019 Book 2 regional ARF equations with explicit policy and coefficient provenance.

Independent of the RORB engine and ARR2026 climate/loss methods. Source parameters
are always identified; all inputs and results retain Decimal representation.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import InitVar, dataclass, field
from decimal import Context, Decimal, InvalidOperation, localcontext
from typing import Literal

from pyrorb.arr_data import ARRDocument, ARRFormatError, IFDDataset
from pyrorb.arr_patterns import Pattern, PatternSet
from pyrorb.arr_storm import RawHyetograph, storm_from_arr_2026

ARF_POLICY_VERSION = "ARR2019_BOOK2_V4_1_2_4_1_TO_2_4_4"
CMD_DIVISION_ARF_POLICY = "monte-carlo-rorbwin-division-arf/1"
EXTENDED_MC_ARF_POLICY = "monte-carlo-extended-arr-boundary-arf/1"
CoefficientOrigin = Literal["arr2019_book2_table_2_4_2", "legacy_datahub", "authenticated_saved_vector"]
NegativePolicy = Literal["reject", "floor_zero"]
ARFBranch = Literal["unity", "short", "long", "interpolate"]

# One authoritative Eq. 2.4.1 tuple in equation order (a,b,c,d,e,f,g,h,j,i).
# The exponent d is stored positive and negated exactly, independently of context.
SHORT_ARF_COEFFICIENTS = (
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


def _valid_integer_duration(value: object) -> bool:
    """Guard runtime minute inputs without treating bool/float as an integer."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 10080


# Published ARR2019 Book 2 v4.1 table 2.4.2, retaining its displayed precision.
# ARR2019 Book 2, Tony Ladson's 2020 R reference and ryan-tools all use Inland Arid g=+0.129.
# For South-West WA, Book 2 prints e=3.85E-06; the scripts use e=3.845E-06.
_PUBLISHED_PARAMETERS: dict[str, tuple[str, ...]] = {
    "East Coast North": ("0.327", "0.241", "0.448", "0.36", "0.00096", "0.48", "-0.21", "0.012", "-0.0013"),
    "Semi-arid Inland Queensland": ("0.159", "0.283", "0.25", "0.308", "7.3E-07", "1", "0.039", "0", "0"),
    "Tasmania": ("0.0605", "0.347", "0.2", "0.283", "0.00076", "0.347", "0.0877", "0.012", "-0.00033"),
    "South-West Western Australia": (
        "0.183",
        "0.259",
        "0.271",
        "0.33",
        "3.85E-06",
        "0.41",
        "0.55",
        "0.00817",
        "-0.00045",
    ),
    "Central New South Wales": ("0.265", "0.241", "0.505", "0.321", "0.00056", "0.414", "-0.021", "0.015", "-0.00033"),
    "South-East Coast": ("0.06", "0.361", "0", "0.317", "8.11E-05", "0.651", "0", "0", "0"),
    "Southern Semi-arid": ("0.254", "0.247", "0.403", "0.351", "0.0013", "0.302", "0.058", "0", "0"),
    "Southern Temperate": ("0.158", "0.276", "0.372", "0.315", "0.000141", "0.41", "0.15", "0.01", "-0.0027"),
    "Northern Coastal": ("0.326", "0.223", "0.442", "0.323", "0.0013", "0.58", "-0.374", "0.013", "-0.0015"),
    "Inland Arid": ("0.297", "0.234", "0.449", "0.344", "0.00142", "0.216", "0.129", "0", "0"),
}


@dataclass(frozen=True, slots=True)
class ARFCoefficients:
    """Nine ARR long-duration coefficients from one explicitly identified source."""

    region: str
    values: tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]
    origin: CoefficientOrigin
    source_sha256: str | None = None

    def __post_init__(self) -> None:
        if not self.region.strip() or len(self.values) != 9 or any(not v.is_finite() for v in self.values):
            msg = "ARR ARF coefficients require a region and nine finite values"
            raise ARRFormatError(msg)
        if self.origin == "legacy_datahub" and not self.source_sha256:
            msg = "Data Hub coefficients require their original ARR export SHA-256"
            raise ARRFormatError(msg)


def published_coefficients(region: str) -> ARFCoefficients:
    """Retrieve *exact* published regional coefficients, not inferred from TP region."""
    raw = _PUBLISHED_PARAMETERS.get(region)
    if raw is None:
        msg = f"Unknown ARR2019 ARF region {region!r}; use a published full region name"
        raise ARRFormatError(msg)
    values = (
        Decimal(raw[0]),
        Decimal(raw[1]),
        Decimal(raw[2]),
        Decimal(raw[3]),
        Decimal(raw[4]),
        Decimal(raw[5]),
        Decimal(raw[6]),
        Decimal(raw[7]),
        Decimal(raw[8]),
    )
    return ARFCoefficients(region, values, "arr2019_book2_table_2_4_2")


def legacy_datahub_coefficients(document: ARRDocument) -> ARFCoefficients:
    """Preserve original source parameters independently of the published default."""
    arf = document.legacy_arf
    if arf is None:
        msg = "ARR Data Hub document has no parsed legacy ARF coefficients"
        raise ARRFormatError(msg)
    values = tuple(value for _, value in arf.coefficients)
    return ARFCoefficients(
        arf.zone,
        (values[0], values[1], values[2], values[3], values[4], values[5], values[6], values[7], values[8]),
        "legacy_datahub",
        document.source.sha256,
    )


@dataclass(frozen=True, slots=True)
class ARFResult:
    """One applicable factor and a traceable description of its method."""

    area_km2: Decimal
    duration_min: int
    aep_percent: Decimal
    factor: Decimal
    region: str | None
    coefficient_origin: CoefficientOrigin | None
    coefficient_source_sha256: str | None
    method_steps: tuple[str, ...]
    policy_version: str = ARF_POLICY_VERSION

    def __post_init__(self) -> None:
        if not self.factor.is_finite() or not 0 <= self.factor <= 1:
            msg = "ARF calculation result must be a finite dimensionless factor between zero and one"
            raise ARRFormatError(msg)
        if self.policy_version != ARF_POLICY_VERSION:
            msg = "Unrecognised ARR ARF calculation policy version"
            raise ARRFormatError(msg)


@dataclass(frozen=True, slots=True)
class AreaAdjustedHyetograph:
    """Separate adjusted result: gross source cannot be confused with areal rainfall."""

    gross: RawHyetograph
    arf: ARFResult
    increments_mm: tuple[Decimal, ...]
    total_mm: Decimal
    operations: tuple[str, ...]
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"


def _clamp(value: Decimal, policy: NegativePolicy, steps: list[str]) -> Decimal:
    if not value.is_finite():
        msg = "Nonfinite ARR ARF calculation"
        raise ARRFormatError(msg)
    if value < 0:
        if policy == "reject":
            msg = "Negative ARF outside physical bounds; explicitly select floor_zero if reviewed"
            raise ARRFormatError(msg)
        steps.append("NEGATIVE_ARF_EXPLICIT_FLOOR_ZERO")
        return Decimal(0)
    return min(Decimal(1), value)


@dataclass(slots=True)
class _ARFTermCache:
    """Only fixed terms for one area, duration, coefficient set and Decimal context."""

    by_duration: dict[Decimal, tuple[Decimal, ...]] = field(default_factory=dict[Decimal, tuple[Decimal, ...]])
    small_area_term: Decimal | None = None


def _short_terms(area: Decimal, duration: Decimal) -> Iterator[Decimal]:
    a, b, c, d, e, f, g, h, j, i = SHORT_ARF_COEFFICIENTS
    yield Decimal(1) - a * (area**b - c * duration.log10()) * duration ** d.copy_negate()
    yield e * area**f * duration**g
    yield h * area**j * Decimal(10) ** (i * (duration - 180) ** 2 / 1440)


def _long_terms(area: Decimal, duration: Decimal, coeffs: ARFCoefficients) -> Iterator[Decimal]:
    a, b, c, d, e, f, g, h, i = coeffs.values
    yield Decimal(1) - a * (area**b - c * duration.log10()) * duration**-d
    yield e * area**f * duration**g
    yield h * Decimal(10) ** (i * area * duration / 1440)


def _cached_terms(duration: Decimal, terms: Iterator[Decimal], cache: _ARFTermCache | None) -> Iterator[Decimal]:
    if cache is None:
        return terms
    stored = cache.by_duration.get(duration)
    if stored is None:
        stored = tuple(terms)
        cache.by_duration[duration] = stored
    return iter(stored)


def _short(area: Decimal, duration: Decimal, aep_frac: Decimal, cache: _ARFTermCache | None = None) -> Decimal:
    probability_term = Decimal("0.3") + aep_frac.log10()
    terms = _cached_terms(duration, _short_terms(area, duration), cache)
    # Preserve the two separately rounded products and left-associated additions.
    return min(Decimal(1), next(terms) + next(terms) * probability_term + next(terms) * probability_term)


def _long(
    area: Decimal,
    duration: Decimal,
    aep_frac: Decimal,
    coeffs: ARFCoefficients,
    cache: _ARFTermCache | None = None,
) -> Decimal:
    probability_term = Decimal("0.3") + aep_frac.log10()
    terms = _cached_terms(duration, _long_terms(area, duration, coeffs), cache)
    return min(Decimal(1), next(terms) + next(terms) * probability_term + next(terms) * probability_term)


def _interpolate_area(area: Decimal, at_ten: Decimal, cache: _ARFTermCache | None = None) -> Decimal:
    # Form the first product before the area term, as in the scalar equation.
    first = Decimal("0.6614") * (1 - at_ten)
    term = None if cache is None else cache.small_area_term
    if term is None:
        term = area ** Decimal("0.4") - 1
        if cache is not None:
            cache.small_area_term = term
    return Decimal(1) - first * term


def validate_arr2019_arf_inputs(
    area: Decimal,
    duration_min: int,
    aep_percent: Decimal,
    coefficients: ARFCoefficients | None,
    *,
    allow_short_extrapolation: bool,
    allow_rare_aep_extension: bool,
    negative_policy: NegativePolicy,
    division_boundary: bool = False,
) -> None:
    """Validate the original Decimal domain and scientific policy before conversion."""
    if not area.is_finite() or not 0 < area <= 30000:
        msg = "ARR ARF catchment area must be in (0, 30000] km2"
        raise ARRFormatError(msg)
    if not _valid_integer_duration(duration_min):
        msg = "ARR ARF duration must be 1..10080 whole minutes"
        raise ARRFormatError(msg)
    if division_boundary and (not aep_percent.is_finite() or not 0 < aep_percent < 100):
        msg = "Division boundary must be an interior AEP percentage"
        raise ARRFormatError(msg)
    if not division_boundary and (not aep_percent.is_finite() or not 0 < aep_percent <= 50):
        msg = "ARR ARF requires an AEP percentage, not EY/ARI; maximum is 50%"
        raise ARRFormatError(msg)
    if aep_percent < (Decimal("0.05") if allow_rare_aep_extension else Decimal(1)):
        msg = "ARR ARF AEP extrapolation below 1% requires an explicit reviewed opt-in (minimum 0.05%)"
        raise ARRFormatError(msg)
    if duration_min < 30 and not allow_short_extrapolation:
        msg = "ARR ARF durations below 30 minutes require explicit extrapolation opt-in"
        raise ARRFormatError(msg)
    if area > 1000 and duration_min <= 720:
        msg = "ARR short-duration ARF equation is inapplicable for catchment area > 1000 km2"
        raise ARRFormatError(msg)
    if negative_policy not in {"reject", "floor_zero"}:
        msg = "Unknown ARR ARF negative-value policy"
        raise ARRFormatError(msg)
    if area > 1 and duration_min > 720 and coefficients is None:
        msg = "Long/interpolated ARR ARF requires explicitly selected regional coefficients"
        raise ARRFormatError(msg)


def extended_mc_arf_evaluation_aep(aep_percent: Decimal) -> Decimal:
    """Explicit provisional MC choice: ARR rare extension and fixed frequent boundary factor.

    The actual rainfall probability stays unchanged; only the ARF evaluation
    coordinate is limited to the source equation domain. Holding the 50% factor
    for more frequent rainfall is an engineering sensitivity assumption, not
    an ARR-validated frequent-rainfall ARF law.
    """
    if not aep_percent.is_finite() or not Decimal("0.05") <= aep_percent < 100:
        msg = "Extended MC ARF requires rainfall AEP in [0.05%, 100%)"
        raise ARRFormatError(msg)
    return min(aep_percent, Decimal(50))


def arr2019_arf_branch(area: Decimal, duration_min: int) -> ARFBranch:
    """Equation choice on original, already admitted Decimal inputs."""
    if area <= 1:
        return "unity"
    if duration_min <= 720:
        return "short"
    if duration_min >= 1440:
        return "long"
    return "interpolate"


def _evaluate_arf(
    area: Decimal,
    duration_min: int,
    aep_percent: Decimal,
    coefficients: ARFCoefficients | None,
    negative_policy: NegativePolicy,
    steps: list[str],
    cache: _ARFTermCache | None = None,
) -> Decimal:
    branch = arr2019_arf_branch(area, duration_min)
    if branch == "unity":
        steps.append("SMALL_AREA_UNITY")
        return Decimal(1)
    duration = Decimal(duration_min)
    aep_fraction = aep_percent / 100
    evaluation_area = max(area, Decimal(10))
    if branch == "short":
        result = _clamp(_short(evaluation_area, duration, aep_fraction, cache), negative_policy, steps)
        steps.append("SHORT_DURATION_EQ_2_4_1")
    elif branch == "long":
        if coefficients is None:
            msg = "Required ARR regional coefficients missing"
            raise ARRFormatError(msg)
        result = _clamp(_long(evaluation_area, duration, aep_fraction, coefficients, cache), negative_policy, steps)
        steps.append("LONG_DURATION_EQ_2_4_2")
    else:
        if coefficients is None:
            msg = "Required ARR regional coefficients missing"
            raise ARRFormatError(msg)
        short = _clamp(_short(evaluation_area, Decimal(720), aep_fraction, cache), negative_policy, steps)
        long = _clamp(_long(evaluation_area, Decimal(1440), aep_fraction, coefficients, cache), negative_policy, steps)
        result = short + (long - short) * (duration - 720) / 720
        steps.append("DURATION_LINEAR_INTERPOLATION_EQ_2_4_3")
        if area > 1000:
            steps.append("SHORT_ENDPOINT_EXTRAPOLATION_GT_1000_KM2_AS_ARR2019_RECOMMENDS")
    if area < 10:
        result = _interpolate_area(area, result, cache)
        steps.append("SMALL_AREA_INTERPOLATION_EQ_2_4_4")
    return _clamp(result, negative_policy, steps)


def calculate_saved_rorbwin_short_filter_arf(
    catchment_area_km2: Decimal, duration_min: int, aep_percent: Decimal, *, division_boundary: bool = False
) -> Decimal:
    """Evaluate the witnessed RORBwin short limits for large saved spatial filters."""
    valid_probability = aep_percent.is_finite() and (
        0 < aep_percent < 100 if division_boundary else 1 <= aep_percent <= 50
    )
    if (
        not catchment_area_km2.is_finite()
        or not 1000 < catchment_area_km2 <= 30000
        or duration_min not in {360, 540, 720}
        or not valid_probability
    ):
        message = "Unsupported RORBwin large-area embedded-burst limit"
        raise ARRFormatError(message)
    return _evaluate_arf(catchment_area_km2, duration_min, aep_percent, None, "floor_zero", [])


def calculate_arr2019_arf(
    *,
    catchment_area_km2: Decimal,
    duration_min: int,
    aep_percent: Decimal,
    coefficients: ARFCoefficients | None = None,
    allow_short_extrapolation: bool = False,
    allow_rare_aep_extension: bool = False,
    negative_policy: NegativePolicy = "reject",
) -> ARFResult:
    """ARR2019 equations 2.4.1-2.4.4, with explicit applicable method boundaries.

    Durations below 30 minutes and AEP below 1% are outside the derived
    range and require explicit method flags (ARR recommends up to 0.05%).
    """
    return _calculate_arr2019_arf(
        catchment_area_km2,
        duration_min,
        aep_percent,
        coefficients,
        allow_short_extrapolation=allow_short_extrapolation,
        allow_rare_aep_extension=allow_rare_aep_extension,
        negative_policy=negative_policy,
    )


def _calculate_arr2019_arf(
    area: Decimal,
    duration_min: int,
    aep_percent: Decimal,
    coefficients: ARFCoefficients | None,
    *,
    allow_short_extrapolation: bool,
    allow_rare_aep_extension: bool,
    negative_policy: NegativePolicy,
    cache: _ARFTermCache | None = None,
    division_boundary: bool = False,
) -> ARFResult:
    validate_arr2019_arf_inputs(
        area,
        duration_min,
        aep_percent,
        coefficients,
        allow_short_extrapolation=allow_short_extrapolation,
        allow_rare_aep_extension=allow_rare_aep_extension,
        negative_policy=negative_policy,
        division_boundary=division_boundary,
    )
    steps: list[str] = []
    if duration_min < 30:
        steps.append("DURATION_LT_30_MIN_EXTRAPOLATION_OPT_IN")
    if aep_percent < 1:
        steps.append("AEP_LT_1_PERCENT_EXTENSION_OPT_IN")
    try:
        factor = _evaluate_arf(area, duration_min, aep_percent, coefficients, negative_policy, steps, cache)
    except (InvalidOperation, OverflowError, ValueError) as exc:
        msg = "Unrepresentable ARR ARF equation result"
        raise ARRFormatError(msg) from exc
    return ARFResult(
        area_km2=area,
        duration_min=duration_min,
        aep_percent=aep_percent,
        factor=factor,
        region=None if coefficients is None else coefficients.region,
        coefficient_origin=None if coefficients is None else coefficients.origin,
        coefficient_source_sha256=None if coefficients is None else coefficients.source_sha256,
        method_steps=tuple(steps),
    )


@dataclass(frozen=True, slots=True, eq=False)
class PreparedARR2019ARF:
    """Internal strict-policy evaluator with request-local fixed-term reuse.

    Every AEP is independently validated and evaluated. The cache never stores
    a factor, and is confined to this exact area, duration, coefficients and
    copied Decimal context. Context flags are local to each calculation.
    """

    area_km2: Decimal
    duration_min: int
    coefficients: ARFCoefficients
    context: InitVar[Context]
    _context: Context = field(init=False, repr=False, compare=False)
    _cache: _ARFTermCache = field(default_factory=_ARFTermCache, init=False, repr=False, compare=False)

    def __post_init__(self, context: Context) -> None:
        object.__setattr__(self, "_context", context.copy())

    def calculate(
        self, aep_percent: Decimal, *, allow_rare_aep_extension: bool = False, division_boundary: bool = False
    ) -> ARFResult:
        """Evaluate ARR without caller context; the published rare extension is explicit."""
        with localcontext(self._context):
            return _calculate_arr2019_arf(
                self.area_km2,
                self.duration_min,
                aep_percent,
                self.coefficients,
                allow_short_extrapolation=False,
                allow_rare_aep_extension=allow_rare_aep_extension,
                negative_policy="reject",
                cache=self._cache,
                division_boundary=division_boundary,
            )


def apply_arr2019_arf_to_bom_storm(gross: RawHyetograph, calculation: ARFResult) -> AreaAdjustedHyetograph:
    """Apply one factor to a selected *BoM gross* storm; reject other source types.

    The return type differs from RawHyetograph to prevent accidental second use.
    """
    if gross.source_label != "BoM 2016 IFD (raw gross rainfall)":
        msg = "ARF application requires an unadjusted gross BoM source, not a Data Hub-adjusted IFD"
        raise ARRFormatError(msg)
    if gross.duration_min != calculation.duration_min:
        msg = "ARF and source storm duration differ"
        raise ARRFormatError(msg)
    label = gross.probability_label.strip()
    if not label.endswith("%"):
        msg = "ARF application requires a BoM percentage AEP; EY/ARI and one-in-N not accepted"
        raise ARRFormatError(msg)
    try:
        supplied_aep = Decimal(label[:-1])
    except InvalidOperation as exc:
        msg = "Unparseable BoM AEP percentage for ARF application"
        raise ARRFormatError(msg) from exc
    if supplied_aep != calculation.aep_percent:
        msg = "ARF and BoM storm AEP percentages differ"
        raise ARRFormatError(msg)
    return _apply_gross_factor(gross, calculation, "ARF_APPLIED_ONCE_TO_GROSS_BOM_RAINFALL")


def _apply_gross_factor(gross: RawHyetograph, calculation: ARFResult, operation: str) -> AreaAdjustedHyetograph:
    depths = tuple(x * calculation.factor for x in gross.increments_mm)
    return AreaAdjustedHyetograph(
        gross=gross,
        arf=calculation,
        increments_mm=depths,
        total_mm=sum(depths, Decimal(0)),
        operations=(*gross.operations, *calculation.method_steps, operation),
    )


def prepare_explicit_recifd_point_storm(
    document: ARRDocument,
    dataset: IFDDataset,
    patterns: PatternSet,
    pattern: Pattern,
    calculation: ARFResult,
    *,
    applicability_reference: str,
) -> AreaAdjustedHyetograph:
    """Apply published Book 2 ARF once to explicitly admitted RecIFD point depth.

    The caller must establish that the exact as-exported baseline represents
    unreduced point rainfall and that the published equation/region applies.
    A nonempty evidence reference records that decision, not verification of
    it by this function. Never interpret a source layer as an areal factor,
    a climate uplift, or a new automatic ARR2026 policy.
    """
    if not applicability_reference.strip():
        msg = "Explicit RecIFD point-depth and ARF applicability reference is required"
        raise ARRFormatError(msg)
    if (
        document.source.datahub_version != "2026v1"
        or dataset.source_layer != "RecIFD"
        or dataset.depth_unit != "mm"
        or dataset.duration_unit != "min"
        or dataset.probability_unit != "AEP_PERCENT"
        or dataset.climate_policy != "AS_EXPORTED_NO_FURTHER_UPLIFT"
    ):
        msg = "Explicit RecIFD preparation requires versioned as-exported default baseline depth in mm"
        raise ARRFormatError(msg)
    if pattern.duration_min != calculation.duration_min:
        msg = "ARF and RecIFD storm duration differ"
        raise ARRFormatError(msg)
    gross = storm_from_arr_2026(document, dataset, calculation.aep_percent, patterns, pattern)
    return _apply_gross_factor(gross, calculation, "ARF_APPLIED_ONCE_TO_EXPLICIT_RECIFD_POINT_DEPTH")
