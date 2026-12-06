"""Settings for the bounded RORBwin areal Monte Carlo preparation profile."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Context, Decimal, InvalidOperation, localcontext
from itertools import pairwise
from math import erfc, sqrt
from statistics import NormalDist
from typing import TYPE_CHECKING, cast

from pyrorb.arr_arf import ARFCoefficients, ARFResult, PreparedARR2019ARF, published_coefficients

if TYPE_CHECKING:
    from pyrorb.arr_data import LegacyPreburst

NATIVE_SAMPLING_POLICY = "monte-carlo-rorbwin-areal-sampling/1"
NO_PREBURST_POLICY = "storm-IL-before-one-time-preburst-adjustment-by-event-owner"
SAVED_RORBWIN_SAMPLING_POLICY = "monte-carlo-rorbwin-saved-par-sampling/1"
SAVED_RORBWIN_PERCENT_SAMPLING_POLICY = "monte-carlo-rorbwin-saved-par-sampling/2"
SAVED_RORBWIN_REPEATED_RARE_SAMPLING_POLICY = "monte-carlo-rorbwin-saved-par-sampling/3"
SAVED_RORBWIN_PREBURST_POLICY = "rorbwin-saved-par-sampled-preburst-subtraction/1"


@dataclass(frozen=True, slots=True)
class NativeMCPreburstRatios:
    """One median preburst row indexed by the native rainfall normal coordinate."""

    anchors: tuple[tuple[Decimal, Decimal], ...]

    def __post_init__(self) -> None:
        if not self.anchors or any(
            not score.is_finite() or not ratio.is_finite() or ratio < 0 for score, ratio in self.anchors
        ):
            msg = "Native Monte Carlo preburst requires finite source coordinates and nonnegative ratios"
            raise ValueError(msg)
        if any(left[0] >= right[0] for left, right in pairwise(self.anchors)):
            msg = "Native Monte Carlo preburst source scores must be strictly increasing"
            raise ValueError(msg)

    @classmethod
    def from_table(cls, table: LegacyPreburst, duration_min: int) -> NativeMCPreburstRatios:
        """Bind a source row, retaining the ratio values rather than exported depth estimates."""
        if table.percentile != 50 or duration_min not in table.durations_min:
            msg = "Native Monte Carlo preburst requires the selected duration in the median source table"
            raise ValueError(msg)
        ratios = table.ratios[table.durations_min.index(duration_min)]
        probabilities = tuple(float(value) / 100 for value in table.aep_percent)
        if any(not 0 < probability < 1 for probability in probabilities):
            msg = "Native Monte Carlo preburst requires interior source AEP coordinates"
            raise ValueError(msg)
        normal = NormalDist()
        anchors = tuple(
            sorted(
                (Decimal(str(-normal.inv_cdf(probability))), ratio)
                for probability, ratio in zip(probabilities, ratios, strict=True)
            )
        )
        return cls(anchors)

    def ratio_at(self, normal_score: Decimal) -> Decimal:
        """Interpolate a sampled ratio and hold the source end ratios outside the table."""
        if not normal_score.is_finite():
            msg = "Native Monte Carlo preburst requires a finite sampled normal coordinate"
            raise ValueError(msg)
        if normal_score <= self.anchors[0][0]:
            return self.anchors[0][1]
        for (left, low), (right, high) in pairwise(self.anchors):
            if normal_score <= right:
                with localcontext(Context(prec=28)):
                    return low + (high - low) * (normal_score - left) / (right - left)
        return self.anchors[-1][1]


@dataclass(frozen=True, slots=True)
class NativeARFSelection:
    """Effective coefficient tokens and their explicitly declared source identity."""

    region: str
    source_kind: str
    source_id: str
    values: tuple[str, ...]
    coefficients: ARFCoefficients | None

    @classmethod
    def from_dict(cls, raw: object) -> NativeARFSelection:
        """Validate an explicit enabled coefficient vector or an explicit unity control."""
        if not isinstance(raw, dict):
            msg = "Native sampling requires explicit effective ARF settings"
            raise TypeError(msg)
        data = cast("dict[str, object]", raw)
        if data.keys() != {"region", "source_kind", "source_id", "values"}:
            msg = "Native ARF requires region, source_kind, source_id and values"
            raise ValueError(msg)
        region = _text(data["region"])
        kind = _text(data["source_kind"])
        identity = _text(data["source_id"])
        tokens = data["values"]
        if not isinstance(tokens, list):
            msg = "Native ARF values must be a list of coefficient tokens"
            raise TypeError(msg)
        values = tuple(_text(value) for value in cast("list[object]", tokens))
        return cls(region, kind, identity, values, _coefficients(region, kind, identity, values))

    def to_dict(self) -> dict[str, object]:
        """Retain the source tokens even when numerically equivalent decimals differ in spelling."""
        return {
            "region": self.region,
            "source_kind": self.source_kind,
            "source_id": self.source_id,
            "values": list(self.values),
        }

    def calculate(self, prepared: PreparedARR2019ARF, frequent_aep_percent: Decimal) -> ARFResult:
        """Evaluate the selected long-duration factor, or the explicit unity control."""
        if self.source_kind == "unity":
            return ARFResult(
                prepared.area_km2,
                prepared.duration_min,
                frequent_aep_percent,
                Decimal(1),
                None,
                None,
                None,
                ("EXPLICIT_UNITY_ARF",),
            )
        return prepared.calculate(frequent_aep_percent, allow_rare_aep_extension=True, division_boundary=True)


def native_aep(z: Decimal) -> Decimal:
    """Convert a finite normal nonexceedance coordinate to an AEP fraction."""
    return Decimal(str(erfc(float(z) / sqrt(2)) / 2))


def for_native_division(calculation: ARFResult, sampled_aep_percent: Decimal) -> ARFResult:
    """Bind the shared factor to the sampled AEP for once-only application."""
    return replace(
        calculation,
        aep_percent=sampled_aep_percent,
        method_steps=(*calculation.method_steps, "MC_DIVISION_BOUNDARY_ARF"),
    )


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 256:
        msg = "Native ARF fields require bounded nonempty text"
        raise ValueError(msg)
    return value


def _coefficients(region: str, kind: str, identity: str, tokens: tuple[str, ...]) -> ARFCoefficients | None:
    if kind == "unity" and not tokens and identity == "explicit-unity":
        published_coefficients(region)
        return None
    if kind not in {"published", "datahub", "authenticated-saved-vector"} or len(tokens) != 9:
        msg = "Native ARF requires one supported source kind and nine explicit effective coefficients"
        raise ValueError(msg)
    try:
        values = tuple(Decimal(token) for token in tokens)
    except InvalidOperation as exc:
        msg = "Native ARF coefficients must be decimal tokens"
        raise ValueError(msg) from exc
    if any(not value.is_finite() for value in values):
        msg = "Native ARF coefficients must be finite"
        raise ValueError(msg)
    vector = (values[0], values[1], values[2], values[3], values[4], values[5], values[6], values[7], values[8])
    if kind == "published":
        published = published_coefficients(region)
        if identity != published.origin or vector != published.values:
            msg = "Explicit published native ARF values must match the selected published vector"
            raise ValueError(msg)
        return published
    if len(identity) != 64 or any(char not in "0123456789abcdef" for char in identity):
        msg = "Explicit Data Hub and authenticated saved vectors require the original source SHA-256"
        raise ValueError(msg)
    origin = "legacy_datahub" if kind == "datahub" else "authenticated_saved_vector"
    return ARFCoefficients(region, vector, origin, identity)


@dataclass(frozen=True, slots=True)
class NativeSamplingContext:
    """Native preparation inputs carried into a saved effective-event request."""

    arf: NativeARFSelection
    area_km2: Decimal
    tp_pool_area_km2: Decimal
    tp_source_sha256: str
    ifd_source_sha256: str
    ifd_anchors: tuple[tuple[str, ...], ...]
    configured_il_mm: Decimal
    continuing_loss_mm_h: Decimal
    stochastic_il: bool

    def to_dict(self) -> dict[str, object]:
        """Encode the exact selected settings and original IFD labels and depths."""
        return {
            "arf": self.arf.to_dict(),
            "area_km2": str(self.area_km2),
            "tp_pool_area_km2": str(self.tp_pool_area_km2),
            "tp_source_sha256": self.tp_source_sha256,
            "ifd_source_sha256": self.ifd_source_sha256,
            "ifd_anchors": [list(anchor) for anchor in self.ifd_anchors],
            "configured_il_mm": str(self.configured_il_mm),
            "continuing_loss_mm_h": str(self.continuing_loss_mm_h),
            "stochastic_il": self.stochastic_il,
        }

    @classmethod
    def from_dict(cls, raw: object) -> NativeSamplingContext:
        """Read the explicitly versioned preparation metadata."""
        if not isinstance(raw, dict):
            msg = "Native sampling context must be a JSON object"
            raise TypeError(msg)
        data = cast("dict[str, object]", raw)
        if data.keys() != {
            "arf",
            "area_km2",
            "tp_pool_area_km2",
            "tp_source_sha256",
            "ifd_source_sha256",
            "ifd_anchors",
            "configured_il_mm",
            "continuing_loss_mm_h",
            "stochastic_il",
        }:
            msg = "Native sampling context fields differ from the versioned format"
            raise ValueError(msg)
        area = _positive_area(data["area_km2"])
        pool = _positive_area(data["tp_pool_area_km2"])
        tp_sha = _source_digest(data["tp_source_sha256"])
        ifd_sha = _source_digest(data["ifd_source_sha256"])
        stochastic = data["stochastic_il"]
        if type(stochastic) is not bool:
            msg = "Native preparation requires an explicit initial-loss mode"
            raise ValueError(msg)
        return cls(
            NativeARFSelection.from_dict(data["arf"]),
            area,
            pool,
            tp_sha,
            ifd_sha,
            _anchor_tokens(data["ifd_anchors"]),
            _nonnegative(data["configured_il_mm"]),
            _nonnegative(data["continuing_loss_mm_h"]),
            stochastic,
        )


def _anchor_tokens(raw: object) -> tuple[tuple[str, ...], ...]:
    if not isinstance(raw, list) or not 2 <= len(cast("list[object]", raw)) <= 128:
        msg = "Native context requires the original ordered IFD anchor list"
        raise ValueError(msg)
    anchors: list[tuple[str, ...]] = []
    for item in cast("list[object]", raw):
        if not isinstance(item, list) or len(cast("list[object]", item)) != 5:
            msg = "Native IFD anchors require label, probability kind, value, AEP and gross depth"
            raise ValueError(msg)
        anchors.append(tuple(_text(token) for token in cast("list[object]", item)))
    return tuple(anchors)


def _positive_area(raw: object) -> Decimal:
    try:
        area = Decimal(_text(raw))
    except InvalidOperation as exc:
        msg = "Native preparation area must be a decimal string"
        raise ValueError(msg) from exc
    if not area.is_finite() or not 0 < area <= 40000:
        msg = "Native catchment and temporal-pattern pool areas must be finite and positive"
        raise ValueError(msg)
    return area


def _nonnegative(raw: object) -> Decimal:
    try:
        value = Decimal(_text(raw))
    except InvalidOperation as exc:
        msg = "Native loss settings must be decimal tokens"
        raise ValueError(msg) from exc
    if not value.is_finite() or value < 0:
        msg = "Native loss settings must be finite and nonnegative"
        raise ValueError(msg)
    return value


def _source_digest(raw: object) -> str:
    digest = _text(raw)
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        msg = "Native rainfall and temporal-pattern sources require original SHA-256 identities"
        raise ValueError(msg)
    return digest
