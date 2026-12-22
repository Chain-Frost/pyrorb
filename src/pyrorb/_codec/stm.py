"""DESIGN and observed storm parsing, catchment binding and serialisation."""

from __future__ import annotations

import re
from decimal import Decimal
from fractions import Fraction

from ..rorb_model import (
    CatchmentModel,
    DirectDepthStorm,
    ObservedHydrograph,
    PatternBasis,
    PrescribedHydrograph,
    StormModel,
    matches_filtered_dry_burst,
)
from .source import (
    Dialect,
    FormatProblem,
    ParsedDocument,
    SourceDocument,
    SourceSpan,
    csv_fields,
    is_comment,
    parse_integer,
    parse_number,
    problem,
    raw_records,
    terminated,
)
from .writers import canonical_ids, safe_label


def _preburst_reference_depth(
    lines: tuple[str, ...], depths: tuple[Decimal, ...], first_depth_line: int
) -> tuple[Decimal, tuple[SourceSpan, ...]]:
    if len(set(depths)) == 1:
        return depths[0], ()
    # The spatial annotations corroborate the split at catchment scale. The ordered
    # sub-area totals remain the sole depth operands for routing.
    layout = re.compile(r"C\s+Spatial pattern\s*:\s*(.*)", re.IGNORECASE)
    layouts = [match[1] for raw in lines if (match := layout.fullmatch(raw.strip()))]
    if len(layouts) != 1 or layouts[0].casefold() != "non-uniform":
        message = "Combined pre-burst spatial depths require a unique Non-uniform spatial pattern annotation"
        raise problem(message, first_depth_line, unsupported=True)
    average = re.compile(
        r"C\s+Sub-area rainfall depths\s*\(areally weighted average depth\s*=\s*(\S+)\s+mm\)",
        re.IGNORECASE,
    )
    matches = [(n, match[1]) for n, raw in enumerate(lines, 1) if (match := average.fullmatch(raw.strip()))]
    if len(matches) != 1 or matches[0][0] != first_depth_line - 1:
        message = "Combined pre-burst spatial depths require a unique areally weighted average above the depth record"
        raise problem(message, first_depth_line, unsupported=True)
    line_number, token = matches[0]
    depth = parse_number(token, line_number)
    if not min(depths) <= depth <= max(depths):
        message = "Combined pre-burst areally weighted average is outside the supplied sub-area depth range"
        raise problem(message, line_number, unsupported=True)
    return depth, (SourceSpan("preburst_areally_weighted_depth_mm", line_number, token),)


def _original_combined_preburst(
    lines: tuple[str, ...],
    dt: Decimal,
    percentages: tuple[Decimal, ...],
    depths: tuple[Decimal, ...],
    depth_line: int,
) -> tuple[int, tuple[SourceSpan, ...]]:
    """Admit only generator-evidenced pre-burst + 100% burst, not arbitrary >100%."""
    annotations: list[SourceSpan] = []
    values: list[Decimal] = []
    labels = ("Storm duration", "ARF*BurDepth(mm)", "Pre-burst depth(mm)")
    for label in labels:
        matches = [
            (line_number, raw.split(":", 1)[1].strip())
            for line_number, raw in enumerate(lines, 1)
            if re.fullmatch(r"C\s+" + re.escape(label) + r"\s*:.*", raw.strip(), re.IGNORECASE)
        ]
        if len(matches) != 1:
            message = f"Nonunit percent pattern lacks unique {label} source evidence"
            raise problem(message, unsupported=True)
        line_number, lexeme = matches[0]
        if label == "Storm duration":
            duration = re.fullmatch(r"([^ ]+)\s+hour(?:s)?", lexeme, re.IGNORECASE)
            if duration is None:
                message = "Only original hour-based design-burst duration is characterised"
                raise problem(message, line_number, unsupported=True)
            lexeme = duration.group(1)
        values.append(parse_number(lexeme, line_number))
        annotations.append(SourceSpan("preburst_" + label.lower().replace(" ", "_"), line_number, lexeme))
    duration_h, burst_depth, preburst_depth = values
    duration_line = annotations[0].line
    if dt <= 0 or duration_h <= 0:
        message = "Original design-burst duration is not an exact positive count of storm increments"
        raise problem(message, duration_line, unsupported=True)
    if duration_h >= dt * len(percentages):
        message = "Original design-burst duration leaves no pre-burst increments"
        raise problem(message, duration_line, unsupported=True)
    burst_bins, off_grid = divmod(duration_h, dt)
    if off_grid:
        message = "Original design-burst duration is not an exact positive count of storm increments"
        raise problem(message, duration_line, unsupported=True)
    split = len(percentages) - int(burst_bins)
    depth, depth_spans = _preburst_reference_depth(lines, depths, depth_line)
    _check_supplied_preburst(
        lines, dt, percentages, split, (depth, preburst_depth, burst_depth), spatial=bool(depth_spans)
    )
    return split, (*annotations, *depth_spans)


def _check_supplied_preburst(
    lines: tuple[str, ...],
    dt: Decimal,
    weights: tuple[Decimal, ...],
    split: int,
    depths: tuple[Decimal, Decimal, Decimal],
    *,
    spatial: bool,
) -> None:
    depth, preburst, burst = depths
    prefix, suffix = weights[:split], weights[split:]
    if not any(prefix):
        # Observed filtered 12-hour storm with a dry 24-hour prefix. CMD uses
        # the 24 equal weights over the supplied total spatial depths.
        if (
            spatial
            and matches_filtered_dry_burst(dt, split, suffix)
            and preburst == 0
            and burst > 0
            and abs(depth - burst) <= Decimal("0.01")
            and sum(" ".join(line.casefold().split()) == "c embedded burst filtering applied" for line in lines) == 1
        ):
            return
        message = "Dry pre-burst requires the characterised filtered pattern and matching burst depth"
        raise problem(message, unsupported=True)
    if abs(sum(suffix, Decimal(0)) - Decimal(100)) > Decimal("0.05"):
        message = "Combined storm must have a positive pre-burst and an independent 100% design burst"
        raise problem(message, unsupported=True)
    if not _preburst_depths_reconcile(depth, preburst, burst, prefix, suffix, spatial=spatial):
        message = "Original pre-burst/burst depths do not reconcile with the recorded nonunit pattern"
        raise problem(message, unsupported=True)


def _preburst_depths_reconcile(
    depth: Decimal,
    preburst: Decimal,
    burst: Decimal,
    prefix: tuple[Decimal, ...],
    suffix: tuple[Decimal, ...],
    *,
    spatial: bool,
) -> bool:
    if preburst <= 0 or burst <= 0:
        return False
    prefix_total, suffix_total = sum(prefix, Decimal(0)), sum(suffix, Decimal(0))
    total = prefix_total + suffix_total
    if (
        abs(depth - (preburst + burst)) <= Decimal("0.01")
        and abs(depth * prefix_total / total - preburst) <= Decimal("0.01")
        and abs(depth * suffix_total / total - burst) <= Decimal("0.01")
    ):
        return True
    if not spatial or any(number.as_tuple().exponent != -2 for number in (depth, preburst, burst, *prefix, *suffix)):
        return False
    return _spatial_preburst_rounding_consistent(depth, preburst, burst, prefix, suffix)


def _spatial_preburst_rounding_consistent(
    depth: Decimal, preburst: Decimal, burst: Decimal, prefix: tuple[Decimal, ...], suffix: tuple[Decimal, ...]
) -> bool:
    # Each supplied token represents a two-decimal display. The burst sums to
    # 100% before printing, and prefix weights are percentages of burst depth.
    # These bounds corroborate the split without altering any routing input.
    half = Fraction(1, 200)
    if not (
        sum(max(Fraction(0), Fraction(weight) - half) for weight in suffix)
        <= 100
        <= sum(Fraction(weight) + half for weight in suffix)
    ):
        return False
    ratio_low = sum(max(Fraction(0), Fraction(weight) - half) for weight in prefix) / Fraction(100)
    ratio_high = sum(Fraction(weight) + half for weight in prefix) / Fraction(100)
    depth_low, depth_high = Fraction(depth) - half, Fraction(depth) + half
    pre_low, pre_high = Fraction(preburst) - half, Fraction(preburst) + half
    burst_low, burst_high = Fraction(burst) - half, Fraction(burst) + half
    # Intersect the allowed burst depths B for which the printed prefix depth,
    # the implied prefix depth (B * ratio), and the total (B + prefix) can agree.
    low = max(burst_low, depth_low - pre_high, pre_low / ratio_high, depth_low / (1 + ratio_high))
    high = min(burst_high, depth_high - pre_low, depth_high / (1 + ratio_low))
    return low <= high and low * ratio_low <= pre_high


def _parse_prescribed_hydrographs(
    lines: tuple[str, ...], records: list[tuple[int, str]], start: int
) -> tuple[tuple[PrescribedHydrograph, ...], tuple[SourceSpan, ...]]:
    if start == len(records):
        return (), ()
    clocks, cursor, spans = terminated(records, start, "prescribed_hydrograph_increment")
    if len(clocks) % 2 or any(value != value.to_integral_value() or value > 1_000_000 for value in clocks):
        message = "Prescribed hydrograph clocks require integer start/finish pairs"
        raise problem(message, records[start][0])
    hydrographs: list[PrescribedHydrograph] = []
    source_spans = list(spans)
    for first, last in zip(clocks[::2], clocks[1::2], strict=True):
        if cursor == len(records):
            message = "Missing named prescribed hydrograph"
            raise problem(message)
        line = records[cursor - 1][0] + 1
        label = lines[line - 1].strip()
        value_index = cursor + int(records[cursor][0] == line)
        discharge, cursor, q_spans = terminated(records, value_index, "prescribed_discharge_m3_s")
        if len(discharge) != last - first + 1:
            message = "Prescribed hydrograph ordinate count differs from inclusive start/finish clock"
            raise problem(message, line)
        try:
            hydrographs.append(PrescribedHydrograph(label, int(first), discharge))
        except ValueError as exc:
            raise problem(str(exc), line) from exc
        source_spans.extend((SourceSpan("prescribed_hydrograph_label", line, label), *q_spans))
    if cursor != len(records):
        message = "Trailing records after prescribed hydrographs"
        raise problem(message, records[cursor][0])
    return tuple(hydrographs), tuple(source_spans)


def _parse_observed_hydrographs(
    records: list[tuple[int, str]], start: int, *, allow_tabs: bool = False
) -> tuple[tuple[ObservedHydrograph, ...], tuple[SourceSpan, ...]]:
    timing, cursor, times = terminated(records, start, "observed_time_increment")
    line = records[start][0]
    if (
        not timing
        or len(timing) % 2
        or any(not 0 <= value <= 1_000_000 or value != value.to_integral_value() for value in timing)
    ):
        message = "Observed hydrographs require paired integer endpoint increments"
        raise problem(message, line)
    observations: list[ObservedHydrograph] = []
    source_spans = list(times)
    for start_time, end_time in zip(timing[::2], timing[1::2], strict=True):
        if cursor + 1 >= len(records):
            message = "Missing observed station name or discharge record"
            raise problem(message, line)
        name_line, name = records[cursor]
        if len(name) > 28:
            message = "Observed station name must fit its native 28-character field"
            raise problem(message, name_line)
        values, cursor, spans = terminated(records, cursor + 1, "observed_discharge_m3_s", allow_tabs=allow_tabs)
        try:
            observations.append(ObservedHydrograph(name, int(start_time), int(end_time), values))
        except ValueError as exc:
            raise problem(str(exc), name_line) from exc
        source_spans.extend((SourceSpan("observed_station_name", name_line, name), *spans))
    if cursor != len(records):
        message = "Trailing records after observed hydrographs"
        raise problem(message, records[cursor][0])
    return tuple(observations), tuple(source_spans)


def parse_design_stm(data: bytes, *, observed: bool = False) -> ParsedDocument[StormModel]:
    """Read supplied storms and terminal-gauge observations on their original grid."""
    return _parse_design_stm(SourceDocument.from_bytes(data), observed=observed)


def _parse_design_stm(source: SourceDocument, *, observed: bool) -> ParsedDocument[StormModel]:  # noqa: C901 -- distinct DESIGN input contracts
    lines = source.lines
    if len(lines) < 4:
        message = "Missing explicit storm records"
        raise problem(message, unsupported=True)
    mode = lines[1].strip()
    if mode not in ("DESIGN", "FIT", "TEST") or (not observed and mode != "DESIGN"):
        message = "Requires an explicit DESIGN storm or a FIT/TEST storm with a terminal observed gauge"
        raise problem(message, unsupported=True)
    records = raw_records(lines, 2)
    if len(records) < 4:
        message = "Missing explicit DESIGN storm records"
        raise problem(message)
    header_line, header = records[0]
    header_fields = csv_fields(header, header_line)
    if len(header_fields) == 3 and parse_number(header_fields[2], header_line) == -99:
        if observed:
            message = "Observed DESIGN requires rainfall records"
            raise problem(message, header_line)
        hydrographs, spans = _parse_prescribed_hydrographs(lines, records, 1)
        try:
            model = StormModel(
                lines[0].strip(),
                parse_number(header_fields[0], header_line),
                parse_integer(header_fields[1], header_line, minimum=1),
                0,
                (),
                (),
                (),
                pluviograph_count=0,
                prescribed_hydrographs=hydrographs,
            )
        except ValueError as exc:
            raise problem(str(exc), header_line) from exc
        return ParsedDocument(
            "design_explicit",
            source,
            model,
            (
                SourceSpan("timestep_hours", header_line, header_fields[0]),
                SourceSpan("calculation_increments", header_line, header_fields[1]),
                *spans,
            ),
        )
    if len(header_fields) != 6:
        message = "Expected six DESIGN metadata values"
        raise problem(message, header_line)
    dt = parse_number(header_fields[0], header_line)
    horizon = parse_integer(header_fields[1], header_line, minimum=1)
    flags = tuple(parse_integer(token, header_line, minimum=-99) for token in header_fields[2:])
    if flags != (1, 1, 1, -99):
        message = "Multiple pluviographs, ISAs or bursts not characterised"
        raise problem(message, header_line, unsupported=True)
    timing_line, timing = records[1]
    timing_fields = csv_fields(timing, timing_line)
    if len(timing_fields) != 2:
        message = "Expected start increment and rainfall-bin count"
        raise problem(message, timing_line)
    start = parse_integer(timing_fields[0], timing_line)
    count = parse_integer(timing_fields[1], timing_line, minimum=1)
    if start != 0:
        message = "Nonzero burst start requires a different storm convention"
        raise problem(message, timing_line, unsupported=True)
    marker_line, marker = records[2]
    if marker.casefold() not in ("temporal pattern (% of depth)", "temporal weights"):
        message = "Missing supported temporal pattern marker"
        raise problem(message, marker_line)
    relative_weights = marker.casefold() == "temporal weights"
    # Preserve original weights and the distinct denominator convention.
    percentages, next_index, percent_spans = terminated(
        records, 3, "temporal_weight" if relative_weights else "temporal_percent"
    )
    if len(percentages) != count:
        message = "Temporal pattern length does not match the declared rainfall-bin count"
        raise problem(message, timing_line)
    depths, final_index, depth_spans = terminated(records, next_index, "rainfall_depth_mm")
    observations: tuple[ObservedHydrograph, ...] = ()
    hydrographs: tuple[PrescribedHydrograph, ...] = ()
    if observed:
        if final_index == len(records):
            message = "Code 7.1 requires an observed hydrograph record"
            raise problem(message)
        observations, hydrograph_spans = _parse_observed_hydrographs(records, final_index)
    else:
        hydrographs, hydrograph_spans = _parse_prescribed_hydrographs(lines, records, final_index)
    basis = PatternBasis.RELATIVE_WEIGHTS if relative_weights else PatternBasis.PERCENT_OF_DEPTH
    preburst_bins = 0
    preburst_spans: tuple[SourceSpan, ...] = ()
    if not relative_weights and abs(sum(percentages, Decimal(0)) - Decimal(100)) > Decimal("0.05"):
        # Source annotations must independently prove the split. A nonunit
        # pattern without its original pre-burst+burst identity is rejected.
        preburst_bins, preburst_spans = _original_combined_preburst(lines, dt, percentages, depths, depth_spans[0].line)
        basis = PatternBasis.COMBINED_PREBURST_PERCENT
    try:
        model = StormModel(
            lines[0].strip(),
            dt,
            horizon,
            start,
            percentages,
            depths,
            tuple(f"area_{index + 1}" for index in range(len(depths))),
            pattern_basis=basis,
            preburst_bins=preburst_bins,
            prescribed_hydrographs=hydrographs,
            observed_hydrograph=observations[0] if observations else None,
            mode=mode,
            additional_observed_hydrographs=observations[1:],
        )
    except ValueError as exc:
        raise problem(str(exc)) from exc
    spans = (
        SourceSpan("timestep_hours", header_line, header_fields[0]),
        SourceSpan("calculation_increments", header_line, header_fields[1]),
        SourceSpan("start_increment", timing_line, timing_fields[0]),
        *preburst_spans,
        *percent_spans,
        *depth_spans,
        *hydrograph_spans,
    )
    dialect: Dialect = (
        "design_relative_weights"
        if relative_weights
        else "design_preburst_combined"
        if preburst_bins
        else "design_explicit"
    )
    return ParsedDocument(dialect, source, model, spans)


def _direct_design_header(records: list[tuple[int, str]]) -> tuple[Decimal, int, int, int, tuple[SourceSpan, ...]]:
    header_line, header = records[0]
    fields = csv_fields(header, header_line)
    if len(fields) != 6:
        message = "Expected six DESIGN metadata values"
        raise problem(message, header_line)
    dt = parse_number(fields[0], header_line)
    horizon = parse_integer(fields[1], header_line, minimum=1, maximum=2000)
    flags = tuple(parse_integer(token, header_line, minimum=-99) for token in fields[2:])
    if flags != (1, 1, 0, -99):
        message = "Direct DESIGN requires one burst, one pluviograph and uniform flag zero"
        raise problem(message, header_line, unsupported=True)
    timing_line, timing = records[1]
    timing_fields = csv_fields(timing, timing_line)
    if len(timing_fields) != 2:
        message = "Expected start and finish increment"
        raise problem(message, timing_line)
    start = parse_integer(timing_fields[0], timing_line)
    finish = parse_integer(timing_fields[1], timing_line, minimum=1, maximum=2000)
    if start != 0:
        message = "Direct DESIGN supports only start increment zero"
        raise problem(message, timing_line, unsupported=True)
    spans = (
        SourceSpan("timestep_hours", header_line, fields[0]),
        SourceSpan("calculation_increments", header_line, fields[1]),
        SourceSpan("burst_count", header_line, fields[2]),
        SourceSpan("pluviograph_count", header_line, fields[3]),
        SourceSpan("uniform_rainfall_flag", header_line, fields[4]),
        SourceSpan("start_increment", timing_line, timing_fields[0]),
        SourceSpan("finish_increment", timing_line, timing_fields[1]),
    )
    return dt, horizon, start, finish, spans


def parse_direct_design_stm(data: bytes) -> ParsedDocument[DirectDepthStorm]:
    """Read direct-depth DESIGN without normalising rainfall."""
    source = SourceDocument.from_bytes(data)
    if len(source.lines) < 2 or source.lines[1].strip() != "DESIGN":
        message = "Only title followed by a DESIGN storm is supported"
        raise problem(message, unsupported=True)
    return _parse_direct_depth_stm(source)


def _parse_direct_depth_stm(source: SourceDocument) -> ParsedDocument[DirectDepthStorm]:
    lines = source.lines
    fit = lines[1].strip() == "FIT"
    records = raw_records(lines, 2)
    if len(records) < 4:
        message = "Missing direct DESIGN storm records"
        raise problem(message)
    dt, horizon, start, finish, header_spans = _direct_design_header(records)
    marker_line, marker = records[2]
    if (fit and (len(marker) > 28 or any(ord(char) < 32 for char in marker))) or (
        not fit and marker != "Pluviograph 1"
    ):
        message = "Only the Pluviograph 1 direct DESIGN layout is characterised"
        raise problem(message, marker_line, unsupported=True)
    depths, final_index, depth_spans = terminated(records, 3, "interval_depth_mm", allow_tabs=fit)
    if len(depths) != finish - start:
        message = "Direct DESIGN rainfall length differs from the declared burst interval count"
        raise problem(message, records[1][0])
    observations, observation_spans = _direct_depth_observations(records, final_index, fit=fit)
    try:
        model = DirectDepthStorm(
            lines[0],
            dt,
            horizon,
            depths,
            start_increment=start,
            observations=observations,
            mode="FIT" if fit else "DESIGN",
        )
    except ValueError as exc:
        raise problem(str(exc)) from exc
    spans = (*header_spans, SourceSpan("pluviograph_name", marker_line, marker), *depth_spans, *observation_spans)
    return ParsedDocument("fit_direct_depth" if fit else "design_direct_depth", source, model, spans)


def _direct_depth_observations(
    records: list[tuple[int, str]], start: int, *, fit: bool
) -> tuple[tuple[ObservedHydrograph, ...], tuple[SourceSpan, ...]]:
    if start == len(records):
        return (), ()
    line, timing = records[start]
    fields = csv_fields(timing, line)
    pair_fields = 3 if fit else 7
    if (
        len(fields) != pair_fields
        or parse_number(fields[-1], line) != -99
        or not any("\t" in raw for _, raw in records[start + 1 :])
    ):
        message = "Trailing records after the direct DESIGN rainfall depths"
        raise problem(message, line)
    return _parse_observed_hydrographs(records, start, allow_tabs=True)


def _has_direct_design_signature(lines: tuple[str, ...]) -> bool:
    if len(lines) < 3 or lines[1].strip() not in ("DESIGN", "FIT"):
        return False
    for line_number, line in enumerate(lines[2:], start=3):
        if not line.strip() or is_comment(line):
            continue
        try:
            fields = csv_fields(line, line_number)
            return len(fields) == 6 and tuple(parse_number(token, line_number) for token in fields[2:]) == (
                1,
                1,
                0,
                -99,
            )
        except FormatProblem:
            return False
    return False


def parse_stm(data: bytes, *, observed: bool = False) -> ParsedDocument[StormModel] | ParsedDocument[DirectDepthStorm]:
    """Dispatch a supplied STM by its DESIGN header; preserve the selected parser's diagnostics."""
    source = SourceDocument.from_bytes(data)
    if _has_direct_design_signature(source.lines):
        return _parse_direct_depth_stm(source)
    return _parse_design_stm(source, observed=observed)


def bind_stm(data: bytes, catchment: CatchmentModel) -> ParsedDocument[StormModel]:
    """Bind uniform direct depths to every source subarea in catchment order."""
    parsed = parse_stm(data, observed=any(step.code == "7.1" for step in catchment.controls))
    direct = parsed.model
    if not isinstance(direct, DirectDepthStorm):
        return ParsedDocument(parsed.dialect, parsed.source, direct, parsed.source_map)
    if not catchment.subareas:
        message = "Uniform direct DESIGN requires a catchment with rainfall subareas"
        raise problem(message, unsupported=True)
    storm = StormModel(
        direct.title,
        direct.timestep_hours,
        direct.calculation_increments,
        direct.start_increment,
        (),
        (),
        tuple(item.identifier for item in catchment.subareas),
        pattern_basis=PatternBasis.DIRECT_INTERVAL_DEPTH,
        observed_hydrograph=direct.observations[0] if direct.observations else None,
        additional_observed_hydrographs=direct.observations[1:],
        mode=direct.mode,
        interval_depths_mm=direct.interval_depths_mm,
    )
    return ParsedDocument(parsed.dialect, parsed.source, storm, parsed.source_map)


def serialize_direct_design_stm(model: DirectDepthStorm) -> bytes:
    """Write direct mm depths, one per interval; no padding, scaling or clipping."""
    model.__post_init__()
    if model.mode == "FIT":
        message = "Edited direct FIT STM export is unsupported; retain the unchanged original bytes"
        raise ValueError(message)
    lines = [
        model.title,
        "DESIGN",
        "C time increment (hours), run increments, bursts, pluviographs, uniform flag",
        f"{model.timestep_hours},{model.calculation_increments},1,1,0,-99",
        "C start and finish increment of the single rainfall burst",
        f"{model.start_increment},{model.finish_increment}",
        "Pluviograph 1",
        *(str(value) for value in model.interval_depths_mm),
        "-99",
    ]
    if model.observations:
        clocks = [
            str(increment) for item in model.observations for increment in (item.start_increment, item.finish_increment)
        ]
        lines.append(",".join([*clocks, "-99"]))
        for item in model.observations:
            lines.extend((safe_label(item.label), "\t".join([*map(str, item.discharge_m3_s), "-99"])))
    lines.append("")
    result = "\n".join(lines).encode("utf-8")
    if parse_direct_design_stm(result).model != model:
        message = "Direct DESIGN export would alter the typed storm model"
        raise ValueError(message)
    return result


def serialize_design_stm(model: StormModel, *, subarea_areas_km2: tuple[Decimal, ...] = ()) -> bytes:
    """Export storm records with ordered subarea areas for spatial combined pre-burst."""
    if (direct := model.direct_depth_storm()) is not None:
        return serialize_direct_design_stm(direct)
    return _serialize_pattern_stm(model, subarea_areas_km2)


def _spatial_stm_reference_depth(model: StormModel, subarea_areas_km2: tuple[Decimal, ...]) -> Decimal:
    if (
        len(subarea_areas_km2) != len(model.depths_mm)
        or any(not area.is_finite() or area < 0 for area in subarea_areas_km2)
        or not sum(subarea_areas_km2)
    ):
        message = "Spatial combined pre-burst DESIGN export requires ordered nonnegative subarea areas"
        raise ValueError(message)
    return sum(
        (depth * area for depth, area in zip(model.depths_mm, subarea_areas_km2, strict=True)), Decimal(0)
    ) / sum(subarea_areas_km2)


def _stm_rainfall_annotations(model: StormModel, subarea_areas_km2: tuple[Decimal, ...]) -> tuple[list[str], str]:
    depth_marker = "C Sub-area rainfall depths"
    if model.pattern_basis != "combined_preburst_percent":
        return [], depth_marker
    total = sum(model.percentages, Decimal(0))
    prefix = sum(model.percentages[: model.preburst_bins], Decimal(0))
    suffix = sum(model.percentages[model.preburst_bins :], Decimal(0))
    duration = model.timestep_hours * (len(model.percentages) - model.preburst_bins)
    spatial = len(set(model.depths_mm)) != 1
    depth = _spatial_stm_reference_depth(model, subarea_areas_km2) if spatial else model.depths_mm[0]
    preburst_depth, burst_depth = depth * prefix / total, depth * suffix / total
    filtered_dry = (
        prefix == 0
        and spatial
        and matches_filtered_dry_burst(
            model.timestep_hours, model.preburst_bins, model.percentages[model.preburst_bins :]
        )
    )
    if duration <= 0 or (preburst_depth <= 0 and not filtered_dry) or burst_depth <= 0:
        message = "Combined pre-burst annotation quantities must be positive"
        raise ValueError(message)
    annotations = [
        "C Export annotation: derived from typed combined storm; not original generator metadata",
        f"C Storm duration: {duration} hours",
        f"C ARF*BurDepth(mm): {burst_depth}",
        f"C Pre-burst depth(mm): {preburst_depth}",
    ]
    if spatial:
        depth_marker += f" (areally weighted average depth = {depth} mm)"
        annotations.append("C Spatial pattern: Non-uniform")
    if filtered_dry:
        annotations.append("C Embedded burst filtering applied")
    return annotations, depth_marker


def _serialize_pattern_stm(model: StormModel, subarea_areas_km2: tuple[Decimal, ...]) -> bytes:
    model.__post_init__()
    canonical_ids(model)
    annotations, depth_marker = _stm_rainfall_annotations(model, subarea_areas_km2)
    lines = [
        safe_label(model.title),
        model.mode,
        *annotations,
        f"{model.timestep_hours},{model.calculation_increments},1,1,1,-99",
        f"{model.start_increment},{len(model.percentages)}",
        "Temporal weights" if model.pattern_basis == "relative_weights" else "Temporal pattern (% of depth)",
        ", ".join([*(str(item) for item in model.percentages), "-99"]),
        depth_marker,
        ", ".join([*(str(item) for item in model.depths_mm), "-99"]),
        "",
    ]
    if not model.depths_mm:
        lines = [safe_label(model.title), "DESIGN", f"{model.timestep_hours},{model.calculation_increments},-99", ""]
    if model.prescribed_hydrographs:
        clocks = [
            str(increment)
            for item in model.prescribed_hydrographs
            for increment in (item.start_increment, item.finish_increment)
        ]
        lines[-1:] = [", ".join([*clocks, "-99"])]
        for item in model.prescribed_hydrographs:
            lines.extend((safe_label(item.label), ", ".join([*map(str, item.discharge_m3_s), "-99"])))
        lines.append("")
    if model.observations:
        clocks = [
            str(increment) for item in model.observations for increment in (item.start_increment, item.finish_increment)
        ]
        lines[-1:] = [", ".join([*clocks, "-99"])]
        for item in model.observations:
            lines.extend((safe_label(item.label), ", ".join([*map(str, item.discharge_m3_s), "-99"])))
        lines.append("")
    result = "\n".join(lines).encode("utf-8")
    if parse_design_stm(result, observed=model.observed_hydrograph is not None).model != model:
        message = "DESIGN export would alter the typed storm model"
        raise ValueError(message)
    return result
