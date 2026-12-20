"""Run bounded original RORBwin saved ensembles through existing project batches."""

from __future__ import annotations

import argparse
import hashlib
import re
from dataclasses import replace
from decimal import Decimal, getcontext
from math import log10
from pathlib import Path
from typing import Literal

from ._cmd644.precision import store
from .arr_arf import (
    ARFCoefficients,
    PreparedARR2019ARF,
    calculate_arr2019_arf,
    calculate_saved_rorbwin_short_filter_arf,
    legacy_datahub_coefficients,
)
from .arr_data import LegacyPreburst
from .arr_import import parse_arr_txt
from .arr_patterns import Pattern, PatternSet, parse_pattern_csv
from .arr_selection import arr2019_area_bin, select_arr2019_ensemble
from .bom_ifd import BoMIFD, BoMProbability, parse_bom_ifd_csv
from .project_batch import (
    ProjectBatchReport,
    ProjectEvent,
    iter_project_events,
    run_project_events,
    write_batch_results,
)
from .project_json import (
    EmbeddedRun,
    LoadedProject,
    Project,
    SavedGeneration,
    project_to_json,
    read_bounded_source_bytes,
)
from .rorb_codec import SourceDocument, bind_stm, parse_catg, serialize_design_stm
from .rorb_documents import decimal_number
from .rorb_model import (
    CatchmentModel,
    LossValue,
    ParameterSet,
    PatternBasis,
    RoutingValue,
    RunModel,
    StormModel,
    matches_filtered_dry_burst,
)
from .rorb_readers.parameter_reader import SavedEnsembleSettings, parse_saved_ensemble_settings
from .rorbwin_preburst import select_rorbwin_preburst_pattern
from .saved_project import apply_generated_edits, read_saved_dependency, reopen_generation, stage_generation


def normalise_saved_region_label(region: str) -> str:
    """Normalise punctuation and spacing in saved ARR region labels."""
    return " ".join(region.casefold().replace("(", "").replace(")", "").split())


def _prepare_storms(
    settings: SavedEnsembleSettings,
    *,
    catchment: CatchmentModel,
    ifd_data: bytes,
    data_hub_data: bytes,
    pattern_data: bytes,
    captured_storms: Path | None = None,
) -> tuple[tuple[tuple[str, StormModel], ...], str | None]:
    ifd = parse_bom_ifd_csv(
        ifd_data,
        allow_exact_terminal_repeat=bool(settings.spatial_factors_by_duration)
        and settings.last_probability_column == 9,
    )
    data_hub = parse_arr_txt(data_hub_data, legacy_profile="arr2016")
    factors = legacy_datahub_coefficients(data_hub)
    if factors.values != settings.arf_coefficients:
        message = "Saved ARF coefficients differ from the supplied Data Hub coefficients"
        raise ValueError(message)
    patterns = parse_pattern_csv(pattern_data, kind=settings.pattern_kind)
    regions = {pattern.region for pattern in patterns.patterns}
    declared = {
        normalise_saved_region_label(region.label)
        for region in data_hub.legacy_tp_regions
        if region.kind == settings.pattern_kind
    }
    if len(regions) != 1 or {normalise_saved_region_label(region) for region in regions} != declared:
        message = "Data Hub and temporal-pattern regions must agree"
        raise ValueError(message)
    if len(ifd.probabilities) < settings.last_probability_column or len(ifd.durations_min) < settings.last_duration_row:
        message = "Saved IFD selectors exceed the supplied table axes"
        raise ValueError(message)
    region = next(iter(regions))
    losses = data_hub.legacy_losses
    if settings.regional_losses and (
        losses is None
        or (losses.initial_loss_mm, losses.continuing_loss_mm_per_hour)
        != (settings.initial_loss_mm, settings.continuing_loss_mm_h)
    ):
        message = "Saved regional loss pair differs from the supplied Data Hub storm losses"
        raise ValueError(message)
    if captured_storms is not None:
        return _captured_point_storms(captured_storms, settings, catchment, ifd, patterns, factors, region)

    source_ids = tuple(item.identifier for item in catchment.subareas)
    area = sum((item.area_km2 for item in catchment.subareas), Decimal(0))
    if settings.spatial_factors_percent:
        preburst = next((table for table in data_hub.legacy_preburst if table.percentile == 50), None)
        if preburst is None:
            message = "Saved spatial ensemble requires the Data Hub median pre-burst table"
            raise ValueError(message)
        return (
            _prepare_spatial_storms(
                settings, source_ids, ifd, patterns, factors, preburst, region, settings.storm_area_km2 or area
            ),
            None,
        )

    return _prepare_uniform_storms(settings, source_ids, ifd, patterns, factors, region, area), None


def _prepare_uniform_storms(
    settings: SavedEnsembleSettings,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    region: str,
    area: Decimal,
) -> tuple[tuple[str, StormModel], ...]:
    probabilities = ifd.probabilities[settings.first_probability_column - 1 : settings.last_probability_column]
    labels = ("50%", "0.5EY", "20%", "0.2EY", "10%", "5%", "2%", "1%", "1 in 200", "1 in 500")
    point_override = settings.pattern_kind == "point" and settings.storm_area_km2 is not None
    expected = (
        ("50%", "20%", "10%", "5%", "2%", "1%")
        if point_override
        else labels[settings.first_probability_column - 7 : settings.last_probability_column - 6]
    )
    if tuple(probability.label for probability in probabilities) != expected:
        message = "Saved probability columns do not resolve to the characterised BoM labels"
        raise NotImplementedError(message)
    durations = ifd.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    point = settings.pattern_kind == "point"
    expected_durations = (
        (10, 15, 20, 25, 30, 45, 60, 90, 120, 180, 270, 360, 540, 720, 1080, 1440)
        if point
        else (720, 1080, 1440, 1800, 2160, 2880, 4320, 5760)
    )
    if point_override:
        expected_durations = (30, 45, 60, 90, 120, 180, 270, 360, 540, 720)
        area = settings.storm_area_km2 or area
    if durations != expected_durations:
        message = "The saved duration selectors must resolve to the characterised IFD rows"
        raise NotImplementedError(message)
    available = {pattern.duration_min for pattern in patterns.patterns}
    # RORBwin passes over the 30-hour IFD row when the source has no
    # pattern at that duration. Never substitute a different time grid.
    durations = tuple(duration for duration in durations if duration != 1800 or duration in available)
    return tuple(
        event
        for probability in probabilities
        for event in _prepare_probability(
            settings,
            probability,
            durations=durations,
            area=area,
            source_ids=source_ids,
            ifd=ifd,
            patterns=patterns,
            factors=factors,
            region=region,
        )
    )


def _probability_aep(probability: BoMProbability) -> Decimal:
    if probability.kind == "EY":
        return (1 - (-probability.value).exp()) * 100
    if probability.kind == "AEP_ONE_IN":
        return 100 / probability.value
    return probability.value


def _probability_id(probability: BoMProbability) -> str:
    return probability.label.casefold().replace("%", "pct").replace(".", "p").replace(" ", "")


def _saved_design_band(aep: Decimal) -> Literal["frequent", "intermediate", "rare"]:
    return "frequent" if aep >= Decimal("14.4") else "intermediate" if aep >= 5 else "rare"


_NATIVE_POINT_STORM = re.compile(r"aep(\d+)_du(\d+(?:_\d+)?)(hour|min)tp(\d+)\.stm\Z", re.IGNORECASE)
_CAPTURED_POINT_DURATIONS = (30, 45, 60, 90, 120, 180, 270, 360, 540, 720, 1080, 1440, 1800, 2160, 2880, 4320)
_DRY_PREFIX_DURATIONS = frozenset({60, 120, 180, 360, 540, 720, 1440, 2160, 2880, 4320})


def _captured_point_paths(directory: Path) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for path in directory.glob("*.stm"):
        match = _NATIVE_POINT_STORM.search(path.name)
        key = path.stem.casefold()
        if match is not None:
            duration = Decimal(match[2].replace("_", ".")) * (60 if match[3].casefold() == "hour" else 1)
            if duration != duration.to_integral_value():
                message = f"Captured DESIGN storm duration is not a whole minute in {path.name}"
                raise ValueError(message)
            key = f"aep{match[1]}pct-{int(duration)}min-tp{int(match[4])}"
        if key in paths:
            message = f"Multiple captured DESIGN storm files for {key}"
            raise ValueError(message)
        paths[key] = path
    return paths


def _captured_point_storms(
    directory: Path,
    settings: SavedEnsembleSettings,
    catchment: CatchmentModel,
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    region: str,
) -> tuple[tuple[tuple[str, StormModel], ...], str]:
    probabilities = ifd.probabilities[settings.first_probability_column - 1 : settings.last_probability_column]
    durations = ifd.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    labels = tuple(p.label for p in probabilities)
    if labels != ("50%", "20%", "10%", "5%", "2%", "1%") or durations != _CAPTURED_POINT_DURATIONS:
        message = "Captured point ensemble requires the witnessed IFD probability and duration axes"
        raise NotImplementedError(message)
    area = settings.storm_area_km2
    if area is None:
        message = "Captured point ensemble requires a saved storm area"
        raise ValueError(message)
    paths = _captured_point_paths(directory.absolute())
    source_ids = tuple(item.identifier for item in catchment.subareas)
    uniform = replace(settings, spatial_factors_percent=(Decimal(100),) * len(source_ids))
    digest = hashlib.sha256()
    storms: list[tuple[str, StormModel]] = []
    for probability in probabilities:
        aep = _probability_aep(probability)
        band = _saved_design_band(aep)
        first = {"frequent": 1, "intermediate": 11, "rare": 21}[band]
        short_depths: dict[int, tuple[Decimal, Decimal]] | None = None
        for duration in durations:
            selected = select_arr2019_ensemble(
                patterns,
                catchment_area_km2=area,
                duration_min=duration,
                aep_percent=aep,
                region=region,
                saved_rorbwin_point=True,
                saved_rorbwin_aep_band=band,
            )
            for ordinal, pattern in enumerate(selected.patterns, first):
                key = f"aep{_probability_id(probability)}-{duration}min-tp{ordinal}"
                path = paths.get(key)
                if path is not None:
                    raw = read_bounded_source_bytes(path)
                    storm = _bind_captured_point_storm(
                        raw,
                        path,
                        uniform,
                        catchment,
                        pattern,
                        area,
                        aep=aep,
                        ordinal=ordinal,
                        point_depth=ifd.depth_mm_at(duration, probability),
                    )
                    digest.update(key.encode("ascii") + b"\0" + hashlib.sha256(raw).digest())
                elif duration > 720:
                    message = f"Missing captured DESIGN storm {key}"
                    raise ValueError(message)
                else:
                    if short_depths is None:
                        short_depths = _short_point_depths(ifd, probability, area, aep, factors)
                    storm = _generate_short_point_storm(uniform, key, source_ids, pattern, area, short_depths)
                storms.append((key, storm))
    return tuple(storms), digest.hexdigest()


def _dry_point_prefix_bins(pattern: Pattern, area: Decimal) -> int:
    duration = pattern.duration_min
    if duration not in _DRY_PREFIX_DURATIONS:
        return 0
    timing = select_rorbwin_preburst_pattern(duration, area, "inland")
    return timing.saved_dry_prefix_steps(duration, len(pattern.increments_percent))


def _bind_captured_point_storm(
    raw: bytes,
    path: Path,
    settings: SavedEnsembleSettings,
    catchment: CatchmentModel,
    pattern: Pattern,
    area: Decimal,
    *,
    aep: Decimal,
    ordinal: int,
    point_depth: Decimal,
) -> StormModel:
    parsed = bind_stm(raw, catchment)
    storm = parsed.model
    step = (Decimal(pattern.timestep_min) / 60).quantize(Decimal("0.00001"))
    prefix_bins = _dry_point_prefix_bins(pattern, area)
    if (
        storm.timestep_hours != step
        or storm.calculation_increments != settings.calculation_increments
        or storm.start_increment != 0
        or storm.mode != "DESIGN"
        or storm.observations
        or storm.prescribed_hydrographs
        or len(storm.percentages) != prefix_bins + len(pattern.increments_percent)
        or any(storm.percentages[:prefix_bins])
        or len(set(storm.depths_mm)) != 1
    ):
        message = f"Captured DESIGN storm {path.name} differs from the saved uniform point profile"
        raise ValueError(message)

    try:
        _check_native_point_capture(parsed.source.lines, pattern.duration_min, aep, ordinal, area, point_depth, storm)
    except ValueError as exc:
        message = f"Captured DESIGN storm {path.name} {exc}"
        raise ValueError(message) from exc
    return storm


def _check_native_point_capture(
    lines: tuple[str, ...],
    duration_min: int,
    aep: Decimal,
    ordinal: int,
    area: Decimal,
    point_depth: Decimal,
    storm: StormModel,
) -> None:
    fields: dict[str, list[str]] = {}
    for line in lines:
        match = re.fullmatch(r"C\s+([^:]+?)\s*:\s*(.+)", line.strip(), re.IGNORECASE)
        if match is not None:
            fields.setdefault(match[1].casefold(), []).append(" ".join(match[2].split()))
    # Canonical STM exports may omit the native generator's identification comments.
    stamped_pattern = any(
        value.casefold().startswith("arr2016 pattern,") for value in fields.get("temporal pattern", ())
    )
    if not stamped_pattern and not {"storm ari (yr)", "storm area (km\xb2)"} & fields.keys():
        return

    def source(label: str) -> str:
        values = fields.get(label, ())
        if len(values) != 1:
            message = f"requires one native {label} record"
            raise ValueError(message)
        return values[0]

    duration = re.fullmatch(r"(\d+(?:\.\d+)?)\s+(min|hour)", source("storm duration"), re.IGNORECASE)
    recurrence = source("storm ari (yr)")
    if duration is None or not recurrence.endswith("%"):
        message = "has invalid native duration or AEP records"
        raise ValueError(message)
    minutes = decimal_number(duration[1]) * (60 if duration[2].casefold() == "hour" else 1)
    reported_point_depth = decimal_number(source("burst depth (mm)"))
    declared = (
        (decimal_number(recurrence[:-1]) == aep, "AEP"),
        (minutes == duration_min, "duration"),
        (source("temporal pattern").casefold() == f"arr2016 pattern, {ordinal} (point temporal patterns)", "pattern"),
        (decimal_number(source("storm area (km\xb2)")) == area, "storm area"),
        (source("spatial pattern").casefold() == "uniform", "spatial pattern"),
        (abs(reported_point_depth - point_depth) <= Decimal("0.005"), "point rainfall depth"),
        (decimal_number(source("pre-burst depth(mm)")) == 0, "pre-burst depth"),
        (decimal_number(source("arf*burdepth(mm)")) == storm.depths_mm[0], "areal burst depth"),
    )
    for matches, label in declared:
        if not matches:
            message = f"has a native {label} that differs from its saved event"
            raise ValueError(message)


def _short_point_depths(
    ifd: BoMIFD, probability: BoMProbability, area: Decimal, aep: Decimal, factors: ARFCoefficients
) -> dict[int, tuple[Decimal, Decimal]]:
    depths: dict[int, tuple[Decimal, Decimal]] = {}
    for duration in ifd.durations_min:
        if not 5 <= duration <= 720:
            continue
        point = ifd.depth_mm_at(duration, probability)
        factor = calculate_arr2019_arf(
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            coefficients=factors,
            allow_short_extrapolation=duration < 30,
            negative_policy="floor_zero",
        ).factor
        depths[duration] = point * factor, Decimal(store(store(float(point)) * store(float(factor))))
    return depths


def _generate_short_point_storm(
    settings: SavedEnsembleSettings,
    key: str,
    source_ids: tuple[str, ...],
    pattern: Pattern,
    area: Decimal,
    depths: dict[int, tuple[Decimal, Decimal]],
) -> StormModel:
    duration = pattern.duration_min
    nominal, written = depths[duration]
    if nominal <= 0:
        message = "Saved short point filtering requires positive areal rainfall"
        raise ValueError(message)
    step = pattern.timestep_min
    limits = tuple(
        (minutes // step, 100 * depth / nominal)
        for minutes, (depth, _) in depths.items()
        if minutes < duration and minutes % step == 0
    )
    return _spatial_storm(
        settings,
        key,
        source_ids,
        pattern,
        prefix=(Decimal(0),) * _dry_point_prefix_bins(pattern, area),
        burst=filter_saved_rorbwin_burst(pattern, limits),
        depth=written,
    )


def _prepare_probability(
    settings: SavedEnsembleSettings,
    probability: BoMProbability,
    *,
    durations: tuple[int, ...],
    area: Decimal,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    region: str,
) -> tuple[tuple[str, StormModel], ...]:
    point = settings.pattern_kind == "point"
    aep = _probability_aep(probability)
    band = _saved_design_band(aep)
    offset = {"frequent": 0, "intermediate": 10, "rare": 20}[band] if point else 0
    probability_id = _probability_id(probability)
    storms: list[tuple[str, StormModel]] = []
    for duration in durations:
        ensemble = select_arr2019_ensemble(
            patterns,
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            region=region,
            allow_unbanded_areal=True,
            saved_rorbwin_point=point,
            saved_rorbwin_aep_band=band,
        )
        if not point and ensemble.area_bin != ("500" if settings.subarea_count == 11 else "100"):
            message = "Saved standard-area selector 1 resolved outside the witnessed areal pattern bins"
            raise NotImplementedError(message)
        arf = calculate_arr2019_arf(
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            coefficients=factors,
            allow_short_extrapolation=point and duration < 30,
            allow_rare_aep_extension=aep < 1,
        )
        point_depth = ifd.depth_mm_at(duration, probability)
        # RORBwin stores both factors and the resulting burst depth as
        # single precision before writing the two-decimal DESIGN value.
        depth = Decimal(store(store(float(point_depth)) * store(float(arf.factor)))).quantize(Decimal("0.01"))
        for ordinal, pattern in enumerate(ensemble.patterns, offset + 1):
            key = f"aep{probability_id}-{duration}min-tp{ordinal}"
            storms.append(
                (
                    key,
                    StormModel(
                        key,
                        (Decimal(pattern.timestep_min) / 60).quantize(Decimal("0.00001")),
                        settings.calculation_increments,
                        0,
                        pattern.increments_percent,
                        (depth,) * len(source_ids),
                        source_ids,
                    ),
                )
            )
    return tuple(storms)


def filter_saved_rorbwin_burst(pattern: Pattern, window_limits: tuple[tuple[int, Decimal], ...]) -> tuple[Decimal, ...]:
    """Blend wet increments towards their mean until embedded areal limits hold."""
    weights = pattern.increments_percent
    wet_count = sum(value > 0 for value in weights)
    mean = Decimal(100) / wet_count
    slope = Decimal(1)
    for length, limit in window_limits:
        for start in range(len(weights) - length + 1):
            window = weights[start : start + length]
            raw = sum(window, Decimal(0))
            uniform = mean * sum(value > 0 for value in window)
            if raw > uniform:
                slope = min(slope, max(Decimal(0), (limit - uniform) / (raw - uniform)))
    if slope == 1:
        return weights
    if slope == 0 and pattern.duration_min == 720 and len(weights) == 24 and wet_count == 18:
        # This native 12-hour full-filter profile also replaces the six dry bins.
        return (mean.quantize(Decimal("0.01")),) * len(weights)
    return tuple((mean + (value - mean) * slope).quantize(Decimal("0.01")) if value else value for value in weights)


def _saved_long_arf(area_km2: Decimal, duration_min: int, aep_percent: Decimal, factors: ARFCoefficients) -> float:
    """Evaluate the saved RORBwin long-duration ARF at its single-precision boundaries."""
    a, b, c, d, e, f, g, h, i = (store(float(value)) for value in factors.values)
    area = store(float(area_km2))
    duration = store(float(duration_min))
    probability = store(store(float(aep_percent)) / 100)
    frequency = store(store(0.3) + store(log10(probability)))
    area_term = store(store(area**b) - store(c * store(log10(duration))))
    base = store(1 - store(store(a * area_term) * store(duration**-d)))
    middle = store(store(store(e * store(area**f)) * store(duration**g)) * frequency or 0.0)
    tail_exponent = store(store(store(i * area) * duration) / 1440)
    tail = store(store(h * 10**tail_exponent) * frequency or 0.0)
    return min(1.0, store(store(base + middle) + tail))


def _written_spatial_depths(settings: SavedEnsembleSettings, depth: Decimal) -> tuple[Decimal, ...]:
    stored_depth = store(float(depth))
    if settings.last_duration_row == 7:
        # The saved areal profile multiplies the stored percentage by a stored reciprocal.
        percent_to_fraction = store(0.01)
        return tuple(
            Decimal(store(stored_depth * store(store(float(percent)) * percent_to_fraction))).quantize(Decimal("0.01"))
            for percent in settings.spatial_factors_percent
        )
    if settings.pattern_kind == "point":
        return tuple(
            Decimal(store(stored_depth * store(float(percent / 100)))).quantize(Decimal("0.01"))
            for percent in settings.spatial_factors_percent
        )
    return tuple(
        Decimal(store(stored_depth * store(float(percent)) / 100)).quantize(Decimal("0.01"))
        for percent in settings.spatial_factors_percent
    )


def _spatial_storm(
    settings: SavedEnsembleSettings,
    key: str,
    source_ids: tuple[str, ...],
    pattern: Pattern,
    *,
    prefix: tuple[Decimal, ...],
    burst: tuple[Decimal, ...],
    depth: Decimal,
) -> StormModel:
    weights = (*prefix, *burst)
    timestep_hours = (Decimal(pattern.timestep_min) / 60).quantize(Decimal("0.00001"))
    basis = PatternBasis.PERCENT_OF_DEPTH
    rounded_dry_burst = (
        timestep_hours == 2
        and prefix == (Decimal(0),) * 5
        and len(burst) == 24
        and burst.count(Decimal("5.26")) == 19
        and burst.count(Decimal(0)) == 5
    )
    if matches_filtered_dry_burst(timestep_hours, len(prefix), burst) or rounded_dry_burst:
        # These native fully filtered vectors use the written total as the denominator.
        basis = PatternBasis.RELATIVE_WEIGHTS
    elif abs(sum(weights, Decimal(0)) - 100) > Decimal("0.05"):
        basis = PatternBasis.COMBINED_PREBURST_PERCENT
    depths = _written_spatial_depths(settings, depth)
    return StormModel(
        key,
        timestep_hours,
        settings.calculation_increments,
        0,
        weights,
        depths,
        source_ids,
        pattern_basis=basis,
        preburst_bins=len(prefix) if basis == PatternBasis.COMBINED_PREBURST_PERCENT else 0,
    )


def _prepare_spatial_storms(
    settings: SavedEnsembleSettings,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    preburst: LegacyPreburst,
    region: str,
    area: Decimal,
) -> tuple[tuple[str, StormModel], ...]:
    probabilities = ifd.probabilities[settings.first_probability_column - 1 : settings.last_probability_column]
    labels = tuple(probability.label for probability in probabilities)
    frequent = ("50%", "20%", "10%", "5%", "2%", "1%")
    if settings.pattern_kind == "point":
        if ifd.durations_min[:6] != (60, 120, 180, 360, 540, 720) or labels != frequent:
            message = "Saved filtered point ensemble requires the witnessed IFD rows and probability columns"
            raise NotImplementedError(message)
        return tuple(
            event
            for probability in probabilities
            for event in _prepare_filtered_point_probability(
                settings, source_ids, ifd, patterns, factors, preburst, region, area, probability
            )
        )
    if settings.spatial_factors_by_duration:
        durations_min = (30, 45, 60, 120, 180, 360, 540, 720, 1440, 2160, 2880, 4320, 5760, 7200, 8640, 10080)
        admitted = {
            ("50%",),
            ("20%", "10%", "5%", "2%", "1%"),
            ("2EY", "63.20%"),
            ("1 in 200", "1 in 500", "1 in 1000", "1 in 2000"),
        }
        if ifd.durations_min != durations_min or labels not in admitted:
            message = "Saved unfiltered spatial ensemble requires the witnessed legacy IFD axes"
            raise NotImplementedError(message)
    else:
        admitted = (
            {("50%",), ("20%",), ("10%", "5%", "2%", "1%"), ("2%", "1%")}
            if settings.additional_areas
            else {frequent, ("63.20%", *frequent)}
        )
        valid_grid = ifd.durations_min[:4] == (360, 540, 720, 1440)
        if settings.first_duration_row == settings.last_duration_row == 19:
            valid_grid = ifd.durations_min[:19] == (
                1,
                2,
                3,
                4,
                5,
                10,
                15,
                20,
                25,
                30,
                45,
                60,
                90,
                120,
                180,
                270,
                360,
                540,
                720,
            )
        if labels not in admitted or not valid_grid:
            message = "Saved spatial ensemble requires the witnessed 12- and 24-hour IFD axis"
            raise NotImplementedError(message)
    durations = ifd.durations_min[settings.first_duration_row - 1 : settings.last_duration_row]
    if settings.last_duration_row == 7 and durations != (720, 1440, 2160, 2880, 4320):
        message = "Wrapped spatial ensemble requires the witnessed 12- to 72-hour IFD rows"
        raise NotImplementedError(message)
    return tuple(
        storm
        for probability in probabilities
        for duration in durations
        for storm in _prepare_spatial_probability(
            settings, source_ids, ifd, patterns, factors, preburst, region, area, probability, duration
        )
    )


def _saved_ensemble_filter_arf(area: Decimal, minutes: int, aep: Decimal, factors: ARFCoefficients) -> Decimal:
    if area > 1000 and minutes <= 720:
        return calculate_saved_rorbwin_short_filter_arf(area, minutes, aep)
    return (
        PreparedARR2019ARF(area, minutes, factors, getcontext())
        .calculate(aep, allow_rare_aep_extension=aep < 1, division_boundary=aep > 50)
        .factor
    )


def _prepare_filtered_point_probability(
    settings: SavedEnsembleSettings,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    preburst: LegacyPreburst,
    region: str,
    area: Decimal,
    probability: BoMProbability,
) -> tuple[tuple[str, StormModel], ...]:
    aep = _probability_aep(probability)
    band = _saved_design_band(aep)
    offset = {"frequent": 0, "intermediate": 10, "rare": 20}[band]
    areal_depths: dict[int, Decimal] = {}
    stored_depths: dict[int, Decimal] = {}
    for minutes in ifd.durations_min[:6]:
        point_depth = ifd.depth_mm_at(minutes, probability)
        arf = _saved_ensemble_filter_arf(area, minutes, aep, factors)
        areal_depths[minutes] = point_depth * arf
        stored_depths[minutes] = Decimal(store(store(float(point_depth)) * store(float(arf))))
    storms: list[tuple[str, StormModel]] = []
    for duration, step in ((360, 15), (540, 30), (720, 30)):
        ensemble = select_arr2019_ensemble(
            patterns,
            catchment_area_km2=area,
            duration_min=duration,
            aep_percent=aep,
            region=region,
            saved_rorbwin_point=True,
            saved_rorbwin_aep_band=band,
        )
        if any(pattern.timestep_min != step for pattern in ensemble.patterns) or stored_depths[duration] <= 0:
            message = f"Saved {duration}-minute point ensemble requires positive depth and a {step}-minute grid"
            raise NotImplementedError(message)
        ratio_duration = 360 if duration == 540 and 540 not in preburst.durations_min else duration
        if ratio_duration not in preburst.durations_min or aep not in preburst.aep_percent:
            message = "Saved filtered point ensemble requires the witnessed Data Hub pre-burst rows"
            raise ValueError(message)
        ratio = preburst.ratios[preburst.durations_min.index(ratio_duration)][preburst.aep_percent.index(aep)]
        # With no nine-hour row the saved profile carries forward the six-hour pre-burst depth.
        ratio = ratio * stored_depths[ratio_duration] / stored_depths[duration]
        prefix = select_rorbwin_preburst_pattern(duration, area, "inland").written_prefix(
            duration, duration // step, ratio
        )
        limits = tuple(
            (minutes // step, 100 * depth / areal_depths[duration])
            for minutes, depth in areal_depths.items()
            if minutes < duration and minutes % step == 0
        )
        for ordinal, pattern in enumerate(ensemble.patterns, offset + 1):
            key = f"aep{_probability_id(probability)}-{duration}min-tp{ordinal}"
            burst = filter_saved_rorbwin_burst(pattern, limits)
            storms.append(
                (
                    key,
                    _spatial_storm(
                        settings,
                        key,
                        source_ids,
                        pattern,
                        prefix=prefix,
                        burst=burst,
                        depth=stored_depths[duration] * (1 + ratio),
                    ),
                )
            )
    return tuple(storms)


def _prepare_spatial_probability(
    settings: SavedEnsembleSettings,
    source_ids: tuple[str, ...],
    ifd: BoMIFD,
    patterns: PatternSet,
    factors: ARFCoefficients,
    preburst: LegacyPreburst,
    region: str,
    area: Decimal,
    probability: BoMProbability,
    duration: int,
) -> tuple[tuple[str, StormModel], ...]:
    unfiltered = bool(settings.spatial_factors_by_duration)
    ratios: dict[Decimal, Decimal] = {}
    if duration in preburst.durations_min:
        ratios = dict(zip(preburst.aep_percent, preburst.ratios[preburst.durations_min.index(duration)], strict=True))
    elif duration <= 4320 or not unfiltered:
        message = f"Saved spatial ensemble requires a {duration}-minute Data Hub pre-burst row"
        raise ValueError(message)
    aep = _probability_aep(probability)
    if settings.standard_area_bin is not None and arr2019_area_bin(area) != settings.standard_area_bin:
        message = "The saved explicit areal bin must match the witnessed storm-area interval"
        raise NotImplementedError(message)
    ensemble = select_arr2019_ensemble(
        patterns,
        catchment_area_km2=area,
        duration_min=duration,
        aep_percent=aep,
        region=region,
        saved_rorbwin_aep_band="frequent" if aep >= 20 else "intermediate" if aep >= 5 else "rare",
    )
    timestep = {720: 30, 1440: 60, 2160: 120, 2880: 120}.get(duration, 180)
    if any(pattern.timestep_min != timestep for pattern in ensemble.patterns):
        message = f"Saved {duration}-minute spatial ensemble requires a {timestep}-minute pattern grid"
        raise NotImplementedError(message)
    areal_depths = {
        minutes: ifd.depth_mm_at(minutes, probability) * _saved_ensemble_filter_arf(area, minutes, aep, factors)
        for minutes in ifd.durations_min
        if minutes == duration or (not unfiltered and minutes < duration and minutes % timestep == 0)
    }
    nominal = areal_depths.pop(duration)
    if nominal <= 0:
        message = "Saved embedded-burst filtering requires positive areal design rainfall"
        raise ValueError(message)
    ratio = ratios.get(max(aep, Decimal(1)) if unfiltered else aep, Decimal(0))
    prefix: tuple[Decimal, ...] = ()
    if duration <= 4320:
        prefix_pattern = select_rorbwin_preburst_pattern(duration, area, "inland")
        prefix = prefix_pattern.written_prefix(duration, duration // timestep, ratio)
    if unfiltered:
        active = settings.spatial_factors_by_duration[ifd.durations_min.index(duration)]
        settings = replace(settings, spatial_factors_percent=active)
    limits = tuple((minutes // timestep, 100 * depth / nominal) for minutes, depth in areal_depths.items())
    storms: list[tuple[str, StormModel]] = []
    key_prefix = f"aep{_probability_id(probability)}-{duration}min"
    depth = nominal
    if settings.last_duration_row == 7 or settings.additional_areas or unfiltered:
        point = ifd.depth_mm_at(duration, probability)
        native_arf = (
            _saved_long_arf(area, duration, aep, factors)
            if duration >= 1440 and not unfiltered
            else float(nominal / point)
        )
        depth = Decimal(store(store(float(point)) * store(native_arf)))
    combined_depth = depth * (1 + ratio)
    for ordinal, pattern in enumerate(ensemble.patterns, 1):
        key = f"{key_prefix}-tp{ordinal}"
        burst = filter_saved_rorbwin_burst(pattern, limits)
        storm = _spatial_storm(settings, key, source_ids, pattern, prefix=prefix, burst=burst, depth=combined_depth)
        storms.append((key, storm))
    return tuple(storms)


def _load_saved_ensemble(
    parameters: Path,
    *,
    catchment: Path | None,
    ifd: Path | None,
    data_hub: Path | None,
    patterns: Path | None,
    captured_storms: Path | None = None,
) -> tuple[LoadedProject, tuple[tuple[str, StormModel], ...]]:
    par = parameters.absolute()
    raw = read_bounded_source_bytes(par)
    settings = parse_saved_ensemble_settings(SourceDocument.from_bytes(raw).lines)
    if settings.captured_storms_required != (captured_storms is not None):
        message = (
            "Saved long-duration filtered point ensemble requires --captured-storms"
            if settings.captured_storms_required
            else "Captured storms are supported only for the saved long-duration filtered point ensemble"
        )
        raise NotImplementedError(message)
    cat_data = read_saved_dependency(par, settings.catchment_reference, catchment, "catchment")
    ifd_data = read_saved_dependency(par, settings.ifd_reference, ifd, "ifd")
    data = read_saved_dependency(par, settings.data_hub_reference, data_hub, "data-hub")
    pattern_data = read_saved_dependency(par, settings.pattern_reference, patterns, "patterns")
    catg = parse_catg(cat_data)
    source_ids = tuple(item.identifier for item in catg.model.subareas)
    if len(source_ids) != settings.subarea_count:
        if settings.standard_area_bin == "500" and settings.subarea_count == 11 and len(source_ids) == 19:
            # The untouched trailing computational subareas use unity in this saved layout.
            settings = replace(
                settings, spatial_factors_percent=(*settings.spatial_factors_percent, *(Decimal(100),) * 8)
            )
        else:
            message = f"Saved ensemble requires {settings.subarea_count} CATG subareas"
            raise ValueError(message)
    prepared, capture_digest = _prepare_storms(
        settings,
        catchment=catg.model,
        ifd_data=ifd_data,
        data_hub_data=data,
        pattern_data=pattern_data,
        captured_storms=captured_storms,
    )
    area_values = (
        (settings.kc, settings.m, settings.initial_loss_mm, settings.continuing_loss_mm_h),
        *settings.additional_areas,
    )
    params = ParameterSet(
        settings.catchment_reference,
        "captured-design.stm" if capture_digest is not None else "generated-design.stm",
        not settings.additional_areas,
        3,
        1,
        len(area_values),
        1,
        tuple(RoutingValue(index, kc, m) for index, (kc, m, _, _) in enumerate(area_values, 1)),
        tuple(LossValue(index, 1, il, cl) for index, (_, _, il, cl) in enumerate(area_values, 1)),
    )
    run = RunModel(params, catg.model, prepared[0][1])
    project = Project("saved-rorbwin-ensemble", "legacy-rorb", EmbeddedRun(run))
    hashes = tuple(
        (role, hashlib.sha256(payload).hexdigest())
        for role, payload in (
            ("parameters", raw),
            ("catchment", cat_data),
            ("ifd", ifd_data),
            ("data_hub", data),
            ("patterns", pattern_data),
        )
    )
    if capture_digest is not None:
        hashes += (("captured_storms", capture_digest),)
    loaded = LoadedProject(
        project, run, project_to_json(project).encode(), hashes, catchment_source_dialect=catg.dialect
    )
    return loaded, prepared


def run_saved_ensemble(
    parameters: Path,
    *,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
    captured_storms: Path | None = None,
) -> ProjectBatchReport:
    """Run one supported saved PAR with original resources and explicit relocation overrides."""
    par = parameters.absolute()
    loaded, prepared = _load_saved_ensemble(
        par, catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns, captured_storms=captured_storms
    )
    return _route_ensemble(par, loaded, prepared, captured=captured_storms is not None)


def import_saved_ensemble(
    parameters: Path,
    directory: Path,
    *,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> Path:
    """Stage an existing generated ensemble into a fresh portable project directory."""
    with stage_generation(
        parameters, directory, "ensemble", catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns
    ) as sources:
        baseline, events = _load_saved_ensemble(sources.parameters, **sources.dependencies)
        return sources.save(baseline, SavedGeneration("ensemble", tuple(key for key, _ in events)))


def run_ensemble_project(path: Path) -> ProjectBatchReport:
    """Regenerate the saved axis before applying a validated ordered subset and model edits."""
    edited, generation, sources = reopen_generation(path, "ensemble")
    baseline, events = _load_saved_ensemble(sources.parameters, **sources.dependencies)
    loaded = apply_generated_edits(baseline, edited)
    keys = set(generation.event_ids)
    selected = tuple((key, storm) for key, storm in events if key in keys)
    if tuple(key for key, _ in selected) != generation.event_ids:
        message = "Requested ensemble event IDs must be a subset in original generated order"
        raise ValueError(message)
    return _route_ensemble(path, loaded, selected, captured=False)


def _route_ensemble(
    par: Path, loaded: LoadedProject, prepared: tuple[tuple[str, StormModel], ...], *, captured: bool
) -> ProjectBatchReport:
    requests = (
        ProjectEvent(
            key,
            storm={
                "timestep_hours": str(storm.timestep_hours),
                "calculation_increments": storm.calculation_increments,
                "percentages": [str(value) for value in storm.percentages],
                "depths_mm": [str(value) for value in storm.depths_mm],
                "pattern_basis": str(storm.pattern_basis),
                "preburst_bins": storm.preburst_bins,
            },
        )
        for key, storm in prepared
    )
    if captured:
        outcomes = iter_project_events(par, requests, _loaded_project=loaded, _detailed_cmd_diagnostics=False)
        return ProjectBatchReport(tuple(outcomes))
    return run_project_events(par, requests, _loaded_project=loaded)


def export_saved_ensemble_stms(
    parameters: Path,
    output_directory: Path,
    *,
    catchment: Path | None = None,
    ifd: Path | None = None,
    data_hub: Path | None = None,
    patterns: Path | None = None,
) -> tuple[Path, ...]:
    """Write canonical DESIGN STMs in event order to a new directory without routing."""
    loaded, prepared = _load_saved_ensemble(
        parameters, catchment=catchment, ifd=ifd, data_hub=data_hub, patterns=patterns
    )
    subarea_areas = tuple(area.area_km2 for area in loaded.run.catchment.subareas)
    payloads = tuple(
        (output_directory / f"{key}.stm", serialize_design_stm(storm, subarea_areas_km2=subarea_areas))
        for key, storm in prepared
    )

    output_directory.mkdir()
    created: list[Path] = []
    try:
        for path, payload in payloads:
            with path.open("xb") as stream:
                created.append(path)
                stream.write(payload)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        output_directory.rmdir()
        raise
    return tuple(created)


def main(argv: list[str] | None = None) -> int:
    """Run or export the storms from an original saved RORBwin ensemble."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.saved_ensemble")
    parser.add_argument("parameters", type=Path)
    parser.add_argument("output", type=Path, help="new result prefix, or new directory with --stm-only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--import-project", action="store_true", help="import into a new directory without routing")
    mode.add_argument("--project", action="store_true", help="run a saved generated JSON project")
    mode.add_argument("--stm-only", action="store_true", help="write DESIGN storm files without running an engine")
    parser.add_argument("--captured-storms", type=Path, help="directory with the complete captured DESIGN STM ensemble")
    for name in ("catchment", "ifd", "data-hub", "patterns"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args(argv)
    if (args.stm_only or args.project or args.import_project) and args.captured_storms is not None:
        parser.error("--captured-storms is for routing an original PAR only")
    if args.project and any((args.catchment, args.ifd, args.data_hub, args.patterns)):
        parser.error("Generated projects use only pinned source assets")
    try:
        if args.import_project:
            import_saved_ensemble(
                args.parameters,
                args.output,
                catchment=args.catchment,
                ifd=args.ifd,
                data_hub=args.data_hub,
                patterns=args.patterns,
            )
            return 0
        if args.stm_only:
            export_saved_ensemble_stms(
                args.parameters,
                args.output,
                catchment=args.catchment,
                ifd=args.ifd,
                data_hub=args.data_hub,
                patterns=args.patterns,
            )
            return 0
        result = (
            run_ensemble_project(args.parameters)
            if args.project
            else run_saved_ensemble(
                args.parameters,
                catchment=args.catchment,
                ifd=args.ifd,
                data_hub=args.data_hub,
                patterns=args.patterns,
                captured_storms=args.captured_storms,
            )
        )
        write_batch_results(args.output, result)
    except (OSError, ValueError, NotImplementedError) as exc:
        parser.exit(1, f"Saved ensemble failed: {exc}\n")
    return 0 if result.succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
