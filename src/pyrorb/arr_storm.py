"""Distribute exact IFD depths over caller-selected ARR temporal patterns.

These gross rainfall transformations leave event selection, ARF, climate
change, preburst, losses, temporal filtering and RORB serialization to
separate preparation steps. Hydrological acceptance is unassessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from ryan_hydrology.bom_ifd import BoMIFD, BoMProbability

from pyrorb.arr_data import ARRDocument, ARRFormatError, IFDDataset
from pyrorb.arr_patterns import Pattern, PatternSet


@dataclass(frozen=True, slots=True)
class RawHyetograph:
    """Store an unadjusted gross rainfall hyetograph and its source provenance.

    Attributes
    ----------
    duration_min : int
        Design burst duration in minutes.
    timestep_min : int
        Width of each rainfall interval in minutes.
    increments_mm : tuple of Decimal
        Gross rainfall depth in mm per interval, in temporal-pattern order.
    end_times_min : tuple of int
        One end time per depth, in minutes from the design burst start.
        The first entry is one timestep and the last is the burst duration.
    source_rainfall_depth_mm : Decimal
        Exact source event depth in mm, after any explicit unit conversion.
    total_mm : Decimal
        Sum of the distributed interval depths in mm.
    hydrological_acceptance : {"not_assessed"}
        Hydrological assessment status.
    """

    duration_min: int
    timestep_min: int
    pattern_event_id: str
    pattern_region: str
    pattern_aep_band: str | None
    pattern_area_bin: str | None
    source_label: str
    source_sha256: str
    pattern_source_sha256: str
    probability_label: str
    source_rainfall_depth_mm: Decimal
    increments_mm: tuple[Decimal, ...]
    end_times_min: tuple[int, ...]
    total_mm: Decimal
    operations: tuple[str, ...]
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"


def _match_pattern(patterns: PatternSet, pattern: Pattern, *, duration_min: int) -> None:
    if pattern not in patterns.patterns:
        msg = "Temporal pattern does not belong to supplied source set"
        raise ARRFormatError(msg)
    if pattern.duration_min != duration_min:
        msg = "IFD event duration does not match temporal-pattern duration"
        raise ARRFormatError(msg)
    if sum(pattern.increments_percent) != Decimal(100):
        msg = "Explicit storm generation requires exactly 100% temporal increments; no silent normalisation"
        raise ARRFormatError(msg)


def _make_storm(
    *,
    pattern_set: PatternSet,
    pattern: Pattern,
    depth: Decimal,
    source_label: str,
    source_sha256: str,
    probability_label: str,
    operations: tuple[str, ...],
) -> RawHyetograph:
    _match_pattern(pattern_set, pattern, duration_min=pattern.duration_min)
    if not depth.is_finite() or depth < 0:
        msg = "Raw storm depth must be finite and nonnegative"
        raise ARRFormatError(msg)
    depths = tuple(depth * fraction / Decimal(100) for fraction in pattern.increments_percent)
    return RawHyetograph(
        duration_min=pattern.duration_min,
        timestep_min=pattern.timestep_min,
        pattern_event_id=pattern.event_id,
        pattern_region=pattern.region,
        pattern_aep_band=pattern.aep_band,
        pattern_area_bin=pattern.area_bin,
        source_label=source_label,
        source_sha256=source_sha256,
        pattern_source_sha256=pattern_set.source_sha256,
        probability_label=probability_label,
        source_rainfall_depth_mm=depth,
        increments_mm=depths,
        end_times_min=tuple(range(pattern.timestep_min, pattern.duration_min + 1, pattern.timestep_min)),
        total_mm=sum(depths, Decimal(0)),
        operations=operations,
    )


def storm_from_bom(
    source: BoMIFD,
    probability: BoMProbability,
    pattern_set: PatternSet,
    pattern: Pattern,
    *,
    convert_intensity: bool = False,
) -> RawHyetograph:
    """Distribute an exact BoM IFD cell using the supplied temporal pattern.

    Parameters
    ----------
    source : BoMIFD
        Parsed BoM design-rainfall table with depth or intensity units.
    probability : BoMProbability
        Exact source-table probability identity, including the original label.
    pattern_set : PatternSet
        Parsed source of the selected pattern and its provenance.
    pattern : Pattern
        Caller-selected pattern. Its duration in minutes specifies the IFD
        row and its interval percentages must sum to exactly 100.
    convert_intensity : bool, optional
        Permit conversion from mm/h to mm using the event duration in hours.
        A source already in mm needs no conversion.

    Returns
    -------
    RawHyetograph
        Unadjusted gross rainfall in mm, with one interval depth and end time
        per pattern increment.

    Raises
    ------
    ARRFormatError
        If the exact IFD cell is unavailable, intensity conversion was not
        permitted, the depth is invalid or the pattern fails source checks.

    Notes
    -----
    Each interval gets the source depth multiplied by its pattern percentage
    divided by 100. The first depth represents rainfall between the start of
    the burst and the first interval end. See the PyRORB guide
    `docs/ARR_BOM_TP_GROSS.md` for the admitted source and pattern workflow.
    """
    _match_pattern(pattern_set, pattern, duration_min=pattern.duration_min)
    depth = source.depth_mm_at(pattern.duration_min, probability, convert_intensity=convert_intensity)
    return _make_storm(
        pattern_set=pattern_set,
        pattern=pattern,
        depth=depth,
        source_label="BoM 2016 IFD (raw gross rainfall)",
        source_sha256=source.sha256,
        probability_label=probability.label,
        operations=(
            "EXACT_IFD_DURATION_AND_PROBABILITY",
            "CONVERT_MM_PER_H_TO_MM_EXPLICIT" if source.rainfall_unit == "mm/h" else "DEPTH_MM_AS_EXPORTED",
            "PATTERN_PERCENT_DISTRIBUTION_ONLY",
            "NO_ARF_NO_CLIMATE_ADJUSTMENT_NO_LOSSES_NO_PREBURST",
        ),
    )


def storm_from_arr_2026(
    document: ARRDocument,
    dataset: IFDDataset,
    probability_aep_percent: Decimal,
    pattern_set: PatternSet,
    pattern: Pattern,
) -> RawHyetograph:
    """Distribute an exact Data Hub 2026 baseline IFD depth.

    Parameters
    ----------
    document : ARRDocument
        Parsed source document against which dataset membership is checked.
    dataset : IFDDataset
        Caller-selected baseline dataset from the document.
    probability_aep_percent : Decimal
        Exact dataset AEP in percent, for example 1 for 1% AEP.
    pattern_set : PatternSet
        Parsed source of the selected pattern and its provenance.
    pattern : Pattern
        Caller-selected pattern whose duration in minutes specifies the IFD
        row. Its interval percentages must sum to exactly 100.

    Returns
    -------
    RawHyetograph
        Unadjusted gross rainfall in mm, with one interval depth and end time
        per pattern increment.

    Raises
    ------
    ARRFormatError
        If dataset or pattern membership fails, the dataset identifies a
        climate scenario, the exact IFD cell is absent or its depth is invalid.

    Notes
    -----
    The baseline depth is distributed in pattern order without interpolation
    or climate adjustment. See `docs/ARR_S6_ARF_2026_METHOD.md` for the distinct
    limits on using newer source products with the existing ARR methods.
    """
    if dataset not in document.ifd_datasets:
        msg = "ARR IFD dataset does not belong to the supplied source document"
        raise ARRFormatError(msg)
    if dataset.scenario_ssp is not None or dataset.scenario_year is not None:
        msg = "Climate-adjusted ARR datasets require a separately reviewed selection policy"
        raise ARRFormatError(msg)
    try:
        i = dataset.durations_min.index(pattern.duration_min)
        j = dataset.aep_percent.index(probability_aep_percent)
    except ValueError as exc:
        msg = "Exact ARR duration/AEP percentage missing; no implicit interpolation"
        raise ARRFormatError(msg) from exc
    return _make_storm(
        pattern_set=pattern_set,
        pattern=pattern,
        depth=dataset.depths_mm[i][j],
        source_label=dataset.name,
        source_sha256=document.source.sha256,
        probability_label=f"{probability_aep_percent}% AEP",
        operations=(
            "EXACT_IFD_DURATION_AND_AEP_PERCENT",
            "DATA_HUB_BASELINE_AS_EXPORTED",
            "PATTERN_PERCENT_DISTRIBUTION_ONLY",
            "NO_ARF_NO_CLIMATE_ADJUSTMENT_NO_LOSSES_NO_PREBURST",
        ),
    )
