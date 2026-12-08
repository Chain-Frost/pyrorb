"""Bounded ordinary RORBwin 6.52 imported-IFD result convention (#190)."""

from __future__ import annotations

import json
import math
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from statistics import NormalDist
from typing import TYPE_CHECKING, Never, TypedDict, cast

from .monte_carlo_effective import MCInputError

if TYPE_CHECKING:
    from collections.abc import Mapping


NATIVE_FREQUENCY_POLICY = "rorbwin-6.52-imported-ifd-frequency/1"
_NORMAL = NormalDist()


def _fail(message: str) -> Never:
    raise MCInputError(message)


def _probability(value: float) -> bool:
    return type(value) in (float, int) and 0 < value < 1


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value) and value.isprintable() and value == value.strip()


@dataclass(frozen=True, slots=True)
class NativeFrequencyAnchor:
    """Original IFD label and its independently bound AEP fraction."""

    source_label: str
    aep: float


@dataclass(frozen=True, slots=True)
class NativeFrequencyDivision:
    """Finite sampling edges, in AEP fractions, frequent side first."""

    stratum_id: str
    frequent_aep: float
    rare_aep: float


@dataclass(frozen=True, slots=True)
class NativeFrequencyMetadata:
    """Source-bound ordinary one-outlet population and native division order."""

    plan_sha256: str
    sample_population_id: str | None
    scenario_id: str
    duration_min: int
    physical_site_id: str
    ifd_sha256: str
    samples_per_division: int
    anchors: tuple[NativeFrequencyAnchor, ...]
    divisions: tuple[NativeFrequencyDivision, ...]

    def __post_init__(self) -> None:
        _validate_metadata(self)


def _validate_metadata(metadata: NativeFrequencyMetadata) -> None:
    digests = (metadata.plan_sha256, metadata.ifd_sha256)
    if metadata.sample_population_id is not None:
        digests = (*digests, metadata.sample_population_id)
    if any(type(digest) is not str or re.fullmatch("[0-9a-f]{64}", digest) is None for digest in digests):
        _fail("Native frequency source, plan and declared population IDs must be lowercase SHA-256")
    if not _text(metadata.scenario_id) or not _text(metadata.physical_site_id):
        _fail("Native frequency requires a scenario and physical site")
    if (
        type(metadata.duration_min) is not int
        or metadata.duration_min <= 0
        or type(metadata.samples_per_division) is not int
        or metadata.samples_per_division <= 0
    ):
        _fail("Native frequency requires positive integer duration and samples per division")
    anchors = metadata.anchors
    divisions = metadata.divisions
    if len(anchors) < 2 or any(not _text(anchor.source_label) or not _probability(anchor.aep) for anchor in anchors):
        _fail("Native frequency requires at least two original IFD labels and finite AEP fractions")
    anchor_aeps = tuple(anchor.aep for anchor in anchors)
    if anchor_aeps not in (tuple(sorted(set(anchor_aeps))), tuple(sorted(set(anchor_aeps), reverse=True))):
        _fail("Original IFD anchors must be strictly ordered by AEP")
    if len(divisions) < 2 or any(
        not _text(division.stratum_id)
        or not _probability(division.frequent_aep)
        or not _probability(division.rare_aep)
        or division.frequent_aep <= division.rare_aep
        for division in divisions
    ):
        _fail("Native frequency requires at least two valid finite sampling divisions")
    if len({division.stratum_id for division in divisions}) != len(divisions) or any(
        left.rare_aep != right.frequent_aep for left, right in pairwise(divisions)
    ):
        _fail("Native divisions must be unique and contiguous in frequent-to-rare order")
    if not divisions[-1].rare_aep < min(anchor_aeps) <= max(anchor_aeps) < divisions[0].frequent_aep:
        _fail("The finite division support must contain the original IFD anchors")


class _MetadataFields(TypedDict):
    plan_sha256: str
    sample_population_id: str | None
    scenario_id: str
    duration_min: int
    physical_site_id: str
    ifd_sha256: str
    samples_per_division: int


class _AnchorFields(TypedDict):
    source_label: str
    aep: float


class _DivisionFields(TypedDict):
    stratum_id: str
    frequent_aep: float
    rare_aep: float


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        _fail("Duplicate native frequency metadata field")
    return fields


def read_native_frequency_metadata(path: Path) -> NativeFrequencyMetadata:
    """Read an explicitly versioned sidecar without rewriting any request."""
    try:
        parsed: object = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        if not isinstance(parsed, dict):
            _fail("Native frequency metadata must be a JSON object")
        document = cast("dict[str, object]", parsed)
        if document.pop("result_policy_id", None) != NATIVE_FREQUENCY_POLICY:
            _fail(f"Native frequency metadata requires result_policy_id {NATIVE_FREQUENCY_POLICY!r}")
        anchors, divisions = document.pop("anchors"), document.pop("divisions")
        if not isinstance(anchors, list) or not isinstance(divisions, list):
            _fail("Native frequency anchors and divisions must be JSON arrays")
        return NativeFrequencyMetadata(
            **cast("_MetadataFields", document),
            anchors=tuple(NativeFrequencyAnchor(**anchor) for anchor in cast("list[_AnchorFields]", anchors)),
            divisions=tuple(
                NativeFrequencyDivision(**division) for division in cast("list[_DivisionFields]", divisions)
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        message = f"Invalid native frequency metadata: {exc}"
        raise MCInputError(message) from exc


@dataclass(frozen=True, slots=True)
class NativeFrequencyKnot:
    """Flow threshold, division contributions and its transformed total."""

    threshold_m3_s: float
    division_contributions: tuple[float, ...]
    total_exceedance: float
    normal_score: float


@dataclass(frozen=True, slots=True)
class NativeFrequencyTarget:
    """An interpolated reporting ordinate and its native reliability marker."""

    aep: float
    source_label: str
    peak_m3_s: float
    native_interval_warning: bool


@dataclass(frozen=True, slots=True)
class NativeFrequencyResult:
    """Complete numerical result for the admitted reporting convention."""

    nominal_division_masses: tuple[float, ...]
    knots: tuple[NativeFrequencyKnot, ...]
    reliability_bounds_m3_s: tuple[float, float]
    targets: tuple[NativeFrequencyTarget, ...]


def _score(probability: float) -> float:
    if not _probability(probability):
        _fail("Native frequency requires a finite threshold exceedance strictly between zero and one")
    return -_NORMAL.inv_cdf(probability)


def _contributions(fractions: tuple[float, ...], masses: tuple[float, ...]) -> tuple[float, ...]:
    interior = tuple(mass * fraction for mass, fraction in zip(masses[1:-1], fractions[1:-1], strict=True))
    return (
        masses[0] * math.sqrt(0.01 * fractions[0]),
        *interior,
        masses[-1] * math.sqrt(fractions[-1]),
    )


def _knots(peaks: tuple[tuple[float, ...], ...], masses: tuple[float, ...]) -> tuple[NativeFrequencyKnot, ...]:
    low, high = min(division[0] for division in peaks), max(division[-1] for division in peaks)
    log_low, log_high = math.log10(max(low, 0.10)), math.log10(max(high, 0.15))
    if high == 0 or log_low >= log_high:
        _fail("Native frequency cannot build a threshold grid for a dry or degenerate population")
    count = len(peaks)
    step = (log_high - log_low) / count
    samples = len(peaks[0])
    knots: list[NativeFrequencyKnot] = []
    for index in range(count):
        threshold = 10 ** (log_low + (index + 0.5) * step)
        fractions = tuple((samples - bisect_left(division, threshold)) / samples for division in peaks)
        contributions = _contributions(fractions, masses)
        total = math.fsum(contributions)
        score = _score(total)
        if knots and (threshold <= knots[-1].threshold_m3_s or score < knots[-1].normal_score):
            _fail("Native frequency requires increasing thresholds and nondecreasing normal scores")
        knots.append(NativeFrequencyKnot(threshold, contributions, total, score))
    return tuple(knots)


def _interpolate_flow(score: float, scores: tuple[float, ...], knots: tuple[NativeFrequencyKnot, ...]) -> float:
    right = min(max(bisect_right(scores, score), 1), len(scores) - 1)
    left = right - 1
    low, high = knots[left].threshold_m3_s, knots[right].threshold_m3_s
    delta = scores[right] - scores[left]
    if delta == 0 or score == scores[right]:
        return high
    flow = low + (score - scores[left]) / delta * (high - low)
    if not math.isfinite(flow):
        _fail("Native frequency interpolation produced a nonfinite flow")
    return max(0.0, flow)


def _reliability_bounds(knots: tuple[NativeFrequencyKnot, ...]) -> tuple[float, float]:
    frequent = next(
        (knot.threshold_m3_s for knot in knots if knot.division_contributions[0] / knot.total_exceedance < 0.20),
        knots[0].threshold_m3_s,
    )
    rare = next(
        (
            knot.threshold_m3_s
            for knot in reversed(knots)
            if knot.division_contributions[-1] / knot.total_exceedance < 0.20
        ),
        knots[-1].threshold_m3_s,
    )
    return frequent, rare


def native_frequency(
    metadata: NativeFrequencyMetadata,
    peaks_by_division: Mapping[str, tuple[float, ...]],
    *,
    include_repeated_rare_anchor: bool = False,
) -> NativeFrequencyResult:
    """Evaluate verified finite nonnegative peaks with the admitted native result policy."""
    divisions = metadata.divisions
    if set(peaks_by_division) != {item.stratum_id for item in divisions}:
        _fail("Native frequency requires exactly the declared divisions")
    series = tuple(peaks_by_division[item.stratum_id] for item in divisions)
    if any(len(values) != metadata.samples_per_division for values in series):
        _fail("Native frequency requires the complete configured count in every division")
    if any(
        type(peak) not in (float, int) or not math.isfinite(peak) or peak < 0 for values in series for peak in values
    ):
        _fail("Native frequency requires successful finite nonnegative peaks")
    masses = (
        1 - divisions[0].rare_aep,
        *(item.frequent_aep - item.rare_aep for item in divisions[1:-1]),
        divisions[-1].frequent_aep,
    )
    knots = _knots(tuple(tuple(sorted(values)) for values in series), masses)
    scores = tuple(knot.normal_score for knot in knots)
    lower, upper = _reliability_bounds(knots)
    targets: list[NativeFrequencyTarget] = []
    anchors = metadata.anchors[1:-1]
    if include_repeated_rare_anchor:
        # One copy of the repeated rare source column is an interior report target.
        anchors = metadata.anchors[:-1] if metadata.anchors[0].aep < metadata.anchors[-1].aep else metadata.anchors[1:]
    for anchor in anchors:
        flow = _interpolate_flow(_score(anchor.aep), scores, knots)
        targets.append(NativeFrequencyTarget(anchor.aep, anchor.source_label, flow, not lower <= flow <= upper))
    return NativeFrequencyResult(masses, knots, (lower, upper), tuple(targets))
