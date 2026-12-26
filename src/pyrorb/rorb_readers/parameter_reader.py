"""Conservative RORB parameter inspection: documented CMD subset and observed saved settings.

The installed RORB_CMD-documentation_V2 describes column-11 data and a specific
command-line layout. Recognition never certifies executable feature support.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

from .reader_types import RorbDocument, Section, exact_number, integer, number


def read_cmd_parameters(doc: RorbDocument) -> None:  # noqa: C901 - preserve ordered format state and diagnostic scope
    """Parse the V2 single-burst layout; retain other variants without guessing."""
    doc.metadata["format_contract"] = "RORB_CMD-documentation_V2, single-burst subset"
    doc.metadata["engine_compatibility"] = "not_checked"
    doc.metadata["engine_execution"] = "not_performed"
    doc.issue(
        "engine_capabilities_unverified",
        "Parsing does not verify that any RORB_CMD executable supports these settings.",
    )
    section = Section("configuration", ["line", "field", "value"])
    routing = Section("routing", ["line", "isa", "kc", "m"])
    losses = Section("losses", ["line", "isa", "burst", "IL", "CL", "ROC"])
    doc.sections.extend([section, routing, losses])
    if (
        doc.lines[0] != "# BEGIN"
        or doc.lines[-1] != "# END"
        or doc.lines.count("# BEGIN") != 1
        or doc.lines.count("# END") != 1
    ):
        doc.issue(
            "cmd_boundaries", "Expected exactly one column-1 BEGIN/END pair without trailing records.", error=True
        )
        section.valid = False
        return
    position = 1
    record_line = 1

    def take(*, strip: bool = True) -> tuple[int, str]:
        nonlocal position, record_line
        record_line = position + 1
        if position >= len(doc.lines) - 1 or len(doc.lines[position]) < 11:
            msg = "Missing column-11 data record."
            raise ValueError(msg)
        value = doc.lines[position][10:].strip() if strip else doc.lines[position][10:].rstrip()
        position += 1
        return record_line, value

    def pair() -> tuple[int, float, float]:
        line_no, value = take()
        parts = value.split(",")
        if len(parts) != 2:
            msg = "Expected exactly two comma-separated parameter values."
            raise ValueError(msg)
        return line_no, number(parts[0].strip()), number(parts[1].strip())

    try:
        for field in ("catchment_reference", "storm_reference"):
            line_no, value = take(strip=False)
            if not value:
                msg = "Empty input reference."
                raise ValueError(msg)  # noqa: TRY301 -- caught at the parameter parser boundary to preserve diagnostics
            section.rows.append({"line": line_no, "field": field, "value": value})
        line_no, value = take()
        if value.upper() not in {"T", "F"}:
            msg = "Expected T/F lumped-kc flag."
            raise ValueError(msg)  # noqa: TRY301 -- caught at the parameter parser boundary to preserve diagnostics
        lumped = value.upper() == "T"
        section.rows.append({"line": line_no, "field": "lumped_kc", "value": lumped})
        line_no, value = take()
        verbosity = integer(value, 1)
        if verbosity not in {1, 2, 3}:
            msg = "Output-detail flag is outside the documented V2 values."
            raise ValueError(msg)  # noqa: TRY301 -- caught at the parameter parser boundary to preserve diagnostics
        section.rows.append({"line": line_no, "field": "verbosity", "value": verbosity})
        line_no, value = take()
        loss_model = integer(value, 1)
        if loss_model not in {1, 2}:
            doc.issue(
                "cmd_variant",
                "Loss-model flag outside the documented subset; remaining records uninterpreted.",
                line_no,
            )
            return
        section.rows.append({"line": line_no, "field": "loss_model", "value": "IL/CL" if loss_model == 1 else "IL/ROC"})
        line_no, value = take()
        count = integer(value, 1)
        if count > 10000:
            msg = "Interstation count exceeds reader limit."
            raise ValueError(msg)  # noqa: TRY301 -- caught at the parameter parser boundary to preserve diagnostics
        section.rows.append({"line": line_no, "field": "interstation_count", "value": count})
        for isa in range(1, (1 if lumped else count) + 1):
            line_no, kc, m = pair()
            routing.rows.append({"line": line_no, "isa": isa, "kc": kc, "m": m})
        line_no, value = take()
        bursts = integer(value, 1)
        section.rows.append({"line": line_no, "field": "burst_count", "value": bursts})
        if bursts != 1:
            doc.issue(
                "cmd_variant",
                "Multiple-burst record ordering is not validated; remaining records uninterpreted.",
                line_no,
            )
            return
        for isa in range(1, count + 1):
            line_no, il, continuing = pair()
            losses.rows.append(
                {"line": line_no, "isa": isa, "burst": 1, "IL": il, "CL" if loss_model == 1 else "ROC": continuing}
            )
        if position != len(doc.lines) - 1:
            doc.issue(
                "cmd_variant",
                "Additional records outside the documented subset; interpretation is partial.",
                position + 1,
            )
            return
        doc.fully_interpreted = True
        for table in doc.sections:
            table.completeness = "documented_record_count"
    except ValueError as exc:
        for table in doc.sections:
            table.valid = False
        doc.issue("cmd_record", str(exc), record_line, error=True)


def recognises_rorbwin_saved_par(lines: tuple[str, ...]) -> bool:  # noqa: C901 -- independent saved-layout signatures
    """Narrow 6.52-family saved-PAR signature from four retained native GUI captures.

    Original saved files have a directory, run-mode integer, blank separator,
    CATG/STM paths, four control lines, ARR mode header and long numeric tables.
    This is deliberately *not* a broad RORBwin grammar or guessed version.
    """
    if len(lines) < 700 or len(lines) < 20 or lines[2].strip():
        return False
    if not re.fullmatch(r"[123]", lines[1].strip()):
        return False
    if not lines[3].strip().lower().endswith((".catg", ".cat")):
        return False
    if not lines[4].strip().lower().endswith(".stm"):
        return False
    if any(lines[index].strip() for index in (5, 6, 7)):
        return False
    if lines[8].strip() not in {"1", "2", "3"} or lines[9].strip() not in {"T", "F"}:
        return False
    if not all(re.fullmatch(r"[0-9]+", lines[index].strip()) for index in (10, 11, 12)):
        return False
    if len(lines[13].split()) < 8:
        return False
    if not lines[14].strip().startswith(("ARR ", "ARR2016 ")):
        return False
    if lines[15].split() != ["T", "F"]:
        return False
    return sum("-999.00" in line for line in lines[-60:]) >= 5


# Exact observed record-count/anchor pairs, not executable dialect versions.
_ARR2016_ANCHORS = {754: 530, 755: 530, 758: 533, 784: 531, 785: 531, 818: 535}


def _arr2016_anchor(lines: tuple[str, ...]) -> int | None:
    """Locate the observed ARR2016 reference block; refuse ambiguous layouts."""
    if not recognises_rorbwin_saved_par(lines):
        return None
    anchor = _ARR2016_ANCHORS.get(len(lines))
    if anchor is None:
        return None
    mode = lines[14].split()
    if mode not in (["ARR2016", "EnsARR16"], ["ARR2016", "MCARR16"]):
        return None
    if len(lines) == 758 and mode[1] != "MCARR16":
        return None
    if lines[anchor - 1].strip() != "ARR2016" or lines[anchor + 5].split()[:1] != ["STANDARDAREA"]:
        return None
    if sum(line.strip() == "ARR2016" for line in lines) != 1:
        return None
    return anchor


def resembles_saved_settings(lines: tuple[str, ...]) -> bool:
    """Recognise an observed ARR2016 layout without assuming field activity."""
    return _arr2016_anchor(lines) is not None


def _read_saved_header(doc: RorbDocument) -> None:
    """Retain selector and control tokens without guessing when a slot is active."""
    controls = Section("saved_controls", ["line", "field", "value"])
    for line, field in (
        (2, "input_mode"),
        (9, "output_detail"),
        (10, "lumped_kc"),
        (11, "control_record_11"),
        (12, "control_record_12"),
        (13, "control_record_13"),
        (15, "stored_mode_marker"),
        (16, "control_record_16"),
        (20, "control_record_20"),
    ):
        value = doc.lines[line - 1].strip()
        controls.rows.append({"line": line, "field": field, "value": value})
        controls.source_tokens.append({"value": value})
    selectors = Section("saved_selectors", ["line", "slot", "token", "active"])
    for slot, value in enumerate(doc.lines[13].split(), 1):
        selectors.rows.append({"line": 14, "slot": slot, "token": value, "active": None})
        selectors.source_tokens.append({"token": value})
    doc.sections.extend((controls, selectors))


def _read_saved_parameter_table(doc: RorbDocument) -> Section:
    """Parse the observed 99 five-pair slots with two ten-character fields per pair."""
    table = Section("saved_parameter_table", ["line", "slot", "pair", "first", "second", "active"])
    doc.sections.append(table)
    for number_in_table, record in enumerate(doc.lines[20:515]):
        line = number_in_table + 21
        slot, pair = divmod(number_in_table, 5)
        fields = (record[:10].strip(), record[10:].strip()) if len(record) == 20 else tuple(record.split())
        if len(fields) != 2:
            table.valid = False
            doc.issue("saved_parameter_width", "Expected two ten-character saved parameter fields.", line, error=True)
            continue
        first, second = fields
        try:
            first_value = _saved_parameter_value(first)
            second_value = _saved_parameter_value(second)
        except (InvalidOperation, ValueError):
            table.valid = False
            doc.issue("saved_parameter_value", "Expected finite saved decimals or literal NaN.", line, error=True)
            continue
        table.rows.append(
            {
                "line": line,
                "slot": slot + 1,
                "pair": pair + 1,
                "first": first_value,
                "second": second_value,
                "active": None,
            }
        )
        table.source_tokens.append({"first": first, "second": second})
    if table.valid:
        table.completeness = "stored_fields_only"
    return table


def _saved_parameter_value(field: str) -> float | None:
    if field == "NaN":
        return None
    exact_number(field)
    return number(field)


def read_saved_settings(doc: RorbDocument) -> None:
    """Expose effective settings only for a characterised supplied-storm profile."""
    if _read_effective_ensemble_settings(doc):
        return
    anchor = _arr2016_anchor(doc.lines)
    if anchor is None:
        doc.issue("saved_layout_unsupported", "Uncharacterised ARR2016 saved-settings layout.")
        return
    doc.metadata["format_contract"] = "observed ARR2016 saved-settings layouts (6.45/6.52 examples)"
    doc.metadata["engine_compatibility"] = "not_checked"
    doc.metadata["saved_record_count"] = len(doc.lines)
    doc.metadata["input_mode_token"] = doc.lines[1].strip()
    doc.metadata["stored_mode_marker"] = " ".join(doc.lines[14].split())
    doc.metadata["arr2016_reference_record"] = anchor
    _read_saved_header(doc)
    table = _read_saved_parameter_table(doc)
    references = Section("reference_candidates", ["line", "role", "reference", "active"])
    doc.sections.append(references)
    for line, role in [
        (1, "working_directory"),
        (4, "catchment"),
        (5, "storm"),
        (17, "ifd_map"),
        (19, "output_directory"),
        (anchor + 1, "design_depths"),
        (anchor + 2, "data_hub"),
        (anchor + 5, "temporal_patterns"),
    ]:
        references.rows.append({"line": line, "role": role, "reference": doc.lines[line - 1].rstrip(), "active": None})
    records = Section("parameter_candidates", ["line", "record", "first", "second", "active"])
    doc.sections.append(records)
    labels = {21: "routing_pair", 22: "loss_pair"}
    for row, tokens in zip(table.rows[:2], table.source_tokens[:2], strict=True):
        line = row["line"]
        if isinstance(line, int) and line in labels:
            records.rows.append(
                {"line": line, "record": labels[line], "first": row["first"], "second": row["second"], "active": None}
            )
            records.source_tokens.append(tokens.copy())
    records.valid = len(records.rows) == len(labels)
    if doc.lines[1].strip() == "3" and doc.lines[14].split() == ["ARR2016", "MCARR16"]:
        _read_saved_monte_carlo_controls(doc, anchor, references)
    doc.issue(
        "saved_settings_partial",
        "Conditional flags, activity, loss-model interpretation and other positional records are unverified; raw records retained. Do not use candidate pairs as active model parameters.",
    )


@dataclass(frozen=True, slots=True)
class SuppliedDesignSettings:
    """Exact effective settings for the characterised existing-storm DESIGN profile."""

    catchment_reference: str
    storm_reference: str
    kc: Decimal
    m: Decimal
    initial_loss_mm: Decimal
    continuing_loss_mm_h: Decimal
    spatial_subarea_count: int | None = None
    additional_areas: tuple[tuple[Decimal, Decimal, Decimal, Decimal], ...] = ()


@dataclass(frozen=True, slots=True)
class SavedEnsembleSettings:
    """Saved ARR2016 ensemble controls, before binding the input files."""

    catchment_reference: str
    ifd_reference: str
    data_hub_reference: str
    pattern_reference: str
    pattern_kind: Literal["areal", "point"]
    subarea_count: int
    first_probability_column: int
    last_probability_column: int
    first_duration_row: int
    last_duration_row: int
    calculation_increments: int
    kc: Decimal
    m: Decimal
    initial_loss_mm: Decimal
    continuing_loss_mm_h: Decimal
    arf_coefficients: tuple[Decimal, ...]
    spatial_factors_percent: tuple[Decimal, ...] = ()
    storm_area_km2: Decimal | None = None
    regional_losses: bool = False
    standard_area_bin: str | None = None
    additional_areas: tuple[tuple[Decimal, Decimal, Decimal, Decimal], ...] = ()
    spatial_factors_by_duration: tuple[tuple[Decimal, ...], ...] = ()
    captured_storms_required: bool = False


@dataclass(frozen=True, slots=True)
class SavedMonteCarloSettings:
    """Source-bound ARR2016 Monte Carlo inputs and witnessed saved selectors."""

    catchment_reference: str
    ifd_reference: str
    data_hub_reference: str
    pattern_reference: str
    first_duration_row: int
    last_duration_row: int
    calculation_increments: int
    storm_area_km2: Decimal | None
    spatial_factors_percent: tuple[Decimal, ...]
    standard_area_selector: int
    embedded_burst_filter: bool
    arf_coefficients: tuple[Decimal, ...]


def parse_saved_monte_carlo_settings(lines: tuple[str, ...]) -> SavedMonteCarloSettings:
    """Bind the active references and controls shared by the observed Monte Carlo saves."""
    anchor = _arr2016_anchor(lines)
    if anchor is None or lines[1].strip() != "3" or lines[14].split() != ["ARR2016", "MCARR16"]:
        message = "Expected a characterised active ARR2016 Monte Carlo save"
        raise NotImplementedError(message)
    records = tuple(" ".join(line.split()) for line in lines)
    for line, expected in {9: "3", 11: "3", 12: "3", 13: "1", 16: "T F", anchor + 3: "1 0"}.items():
        _saved_profile_record(records, line, expected)
    axes = _saved_numeric_record(records, 14, 8)
    first, last, increments, override = axes[2:4] + axes[5:7]
    area = axes[7]
    if (
        axes[:2] != (0, 0)
        or axes[4] != 1
        or increments not in (200, 400)
        or any(value != value.to_integral_value() for value in (first, last))
        or not 1 <= first <= last <= 29
        or override not in (0, 1)
        or (override == 1 and area <= 0)
        or (override == 0 and area != 0)
    ):
        message = "Unsupported ARR2016 Monte Carlo duration, horizon or area selectors at record 14"
        raise NotImplementedError(message)
    _saved_ensemble_generation_records(lines, records, anchor - 530)
    flags = re.fullmatch(r"([01]) 0 [01] 1 [01] 1 0 0 0\s*(-999|1)", records[anchor + 9])
    standard = re.fullmatch(r"STANDARDAREA (\d+)", records[anchor + 5])
    if flags is None or standard is None or not 1 <= int(standard[1]) <= 14:
        message = "Unsupported ARR2016 Monte Carlo filter or standard-area controls"
        raise NotImplementedError(message)
    return SavedMonteCarloSettings(
        lines[3].strip(),
        lines[anchor].strip(),
        lines[anchor + 1].strip(),
        lines[anchor + 4].strip(),
        int(first),
        int(last),
        int(increments),
        area if override else None,
        _saved_monte_carlo_spatial_factors(records, anchor),
        int(standard[1]),
        flags[1] == "1",
        _saved_numeric_record(records, anchor + 4, 9),
    )


def _saved_monte_carlo_spatial_factors(records: tuple[str, ...], anchor: int) -> tuple[Decimal, ...]:
    for row in range(anchor - 5, anchor - 1):
        if (header := re.fullmatch(r"([TF]) (\d+)", records[row - 1])) is not None:
            count = int(header[2])
            widths = tuple(min(10, count - offset) for offset in range(0, count, 10))
            if 1 <= count <= 30 and row + len(widths) == anchor - 2:
                factors = tuple(
                    factor
                    for line, width in enumerate(widths, row + 1)
                    for factor in _saved_numeric_record(records, line, width)
                )
                if all(factor > 0 for factor in factors) and (
                    header[1] == "F" or all(factor == 100 for factor in factors)
                ):
                    return factors
    message = "Unsupported ARR2016 Monte Carlo spatial factor record layout"
    raise NotImplementedError(message)


def _read_saved_monte_carlo_controls(doc: RorbDocument, anchor: int, references: Section) -> None:
    try:
        settings = parse_saved_monte_carlo_settings(doc.lines)
    except (NotImplementedError, ValueError) as exc:
        doc.issue("saved_mc_controls_unverified", str(exc))
        return
    roles = {"catchment", "design_depths", "data_hub", "temporal_patterns"}
    for row in references.rows:
        if row["role"] in roles:
            row["active"] = True
    doc.metadata.update(
        saved_mc_first_duration_row=settings.first_duration_row,
        saved_mc_last_duration_row=settings.last_duration_row,
        saved_mc_calculation_increments=settings.calculation_increments,
        saved_mc_standard_area_selector=settings.standard_area_selector,
        saved_mc_embedded_burst_filter=settings.embedded_burst_filter,
    )
    doc.issue(
        "saved_mc_draw_settings_unavailable",
        "Monte Carlo sample count and seed require independent provenance.",
        anchor,
    )


def resembles_supplied_design(lines: tuple[str, ...]) -> bool:
    """Recognise the observed input-mode and dormant design-marker combination."""
    return len(lines) >= 15 and lines[1].strip() == "2" and lines[14].split() == ["ARR", "SinglARR87"]


def resembles_supplied_ensemble_design(lines: tuple[str, ...]) -> bool:
    """Identify the narrow ensemble-marker supplied-storm candidate, not general activity."""
    return (
        len(lines) == 755
        and lines[1].strip() == "2"
        and lines[14].split() == ["ARR2016", "EnsARR16"]
        and _arr2016_anchor(lines) == 530
    )


def resembles_supplied_interstation_design(lines: tuple[str, ...]) -> bool:
    """Identify the observed mode-2 layout with a dormant Monte Carlo marker."""
    return (
        len(lines) == 784
        and lines[1].strip() == "2"
        and lines[14].split() == ["ARR2016", "MCARR16"]
        and _arr2016_anchor(lines) == 531
    )


def resembles_supplied_fit(lines: tuple[str, ...]) -> bool:
    """Identify the mode-2 save with a retained FIT input and dormant MC tables."""
    return (
        len(lines) == 758
        and lines[1].strip() == "2"
        and lines[14].split() == ["ARR2016", "MCARR16"]
        and _arr2016_anchor(lines) == 533
    )


def _saved_profile_record(records: tuple[str, ...], line: int, expected: str) -> None:
    if records[line - 1] != expected:
        message = f"Unsupported RORBwin supplied DESIGN settings at record {line}"
        raise NotImplementedError(message)


def _saved_profile_header(
    lines: tuple[str, ...],
    records: tuple[str, ...],
    *,
    ensemble: bool,
    spatial_subareas: int | None,
    interstation: bool = False,
) -> None:
    # Bind the whole control tuple to the observed existing-storm DESIGN
    # configuration, rather than assigning guessed meanings to each switch.
    for line, expected in {
        2: "2",
        3: "",
        6: "",
        7: "",
        8: "",
        9: "3",
        10: "F" if interstation else "T",
        12: "3",
        13: "1",
        16: "T F",
        18: "",
        20: "1 11 1 1 11 12 12 5 1 4 2 2 1 1 100",
    }.items():
        _saved_profile_record(records, line, expected)
    _saved_mode_selectors(records, ensemble=ensemble, spatial_subareas=spatial_subareas, interstation=interstation)
    for line in (1, 4, 5, 17, 19):
        value = lines[line - 1].strip()
        if not value or any(ord(char) < 32 for char in value):
            message = f"Invalid RORBwin saved reference at record {line}"
            raise ValueError(message)
    if not lines[3].strip().lower().endswith((".catg", ".cat")) or not lines[4].strip().lower().endswith(".stm"):
        message = "Saved existing-storm DESIGN requires CATG and STM reference tokens"
        raise ValueError(message)
    if not lines[16].strip().lower().endswith(".map"):
        message = "Uncharacterised saved IFD map token"
        raise NotImplementedError(message)


def _saved_mode_selectors(
    records: tuple[str, ...], *, ensemble: bool, spatial_subareas: int | None, interstation: bool
) -> None:
    if spatial_subareas == 6:
        _saved_profile_record(records, 11, "3")
        _saved_profile_record(records, 14, "0 0 3 7 1 200 0 0.00")
        _saved_profile_record(records, 15, "ARR2016 MCARR16")
        return
    if interstation:
        _saved_profile_record(records, 14, "0 0 8 12 1 200 0 0.00")
        _saved_profile_record(records, 15, "ARR2016 MCARR16")
        if records[10] not in ("1", "3"):
            message = "Unsupported RORBwin supplied DESIGN settings at record 11"
            raise NotImplementedError(message)
    elif spatial_subareas is None:
        _saved_profile_record(records, 14, "12 12 21 21 1 200 0 0.00" if ensemble else "1 0 2 0 1 200 0 0.00")
    else:
        fields = _saved_numeric_record(records, 14, 8)
        selectors = (2, 7) if spatial_subareas == 9 else (3, 8)
        if fields[:7] != (*selectors, 4, 4, 1, 200, 1) or fields[7] <= 0:
            message = "Unsupported RORBwin supplied DESIGN settings at record 14"
            raise NotImplementedError(message)
    if not interstation:
        _saved_profile_record(records, 11, "3")
        _saved_profile_record(records, 15, "ARR2016 EnsARR16" if ensemble else "ARR SinglARR87")


def _saved_default_parameter_table(records: tuple[str, ...], *, inactive_loss: str = "0.000 0.000") -> None:
    # Only the first routing/loss pair is admitted. Every unused record in
    # the witnessed table must retain its observed default state.
    for line in range(23, 516):
        expected = "0.000 0.800" if (line - 21) % 5 == 0 else inactive_loss
        _saved_profile_record(records, line, expected)


def _saved_ensemble_parameter_table(records: tuple[str, ...], loss_pair: tuple[Decimal, Decimal]) -> None:
    # The observed populated save repeats the selected loss tuple throughout
    # the unused table. Refuse inconsistent values rather than choose one.
    for line in range(23, 516):
        if (line - 21) % 5 == 0:
            _saved_profile_record(records, line, "0.000 0.800")
        elif _saved_design_pair(records, line) != loss_pair:
            message = f"Inconsistent saved supplied DESIGN loss pair at record {line}"
            raise NotImplementedError(message)


# Populated ten-value rows followed by three-value/sentinel rows in the
# witnessed generation table. These are stored data slots, not routing or
# rainfall-preparation inputs. Do not recognise other populated positions.
_ENSEMBLE_DATA_ROWS = (641, 653, 659, 671, 677, 683, 695, 707, 713, 719, 725, 731, 737, 743)


def _saved_numeric_record(records: tuple[str, ...], line: int, count: int) -> tuple[Decimal, ...]:
    tokens = records[line - 1].split()
    if len(tokens) != count:
        message = f"Unsupported saved numeric record width at record {line}"
        raise NotImplementedError(message)
    try:
        return tuple(exact_number(token) for token in tokens)
    except (ValueError, InvalidOperation) as exc:
        message = f"Invalid saved numeric data at record {line}"
        raise ValueError(message) from exc


def _saved_ensemble_data_tail(records: tuple[str, ...], *, spatial_subareas: int | None) -> None:
    # The native A2/B2 test qualified the supplied event with these retained
    # selector records. Keep them fixed; do not decode their generation meaning.
    selectors = {
        573: "-999.00 0.25 -999.00 0.50 0.25 -999.00 1.00 1.00 3.00 -999.00",
        574: "3.00 -999.00 2.00 2.00 3.00 3.00 3.00 3.00 3.00 -999.00",
    }
    data_rows = _ENSEMBLE_DATA_ROWS
    if spatial_subareas is not None:
        selectors = {}
        stop = 641 if spatial_subareas == 9 else 653
        data_rows = (572, *range(575, stop, 6))
    for line in range(572, 755):
        if line in selectors:
            _saved_profile_record(records, line, selectors[line])
        elif line in data_rows:
            if any(value < 0 for value in _saved_numeric_record(records, line, 10)):
                message = f"Unsupported populated saved data at record {line}"
                raise NotImplementedError(message)
        elif line - 1 in data_rows:
            values = _saved_numeric_record(records, line, 10)
            count = 1 if line == 573 and spatial_subareas == 9 else 3
            if any(value < 0 for value in values[:count]) or values[count:] != (Decimal(-999),) * (10 - count):
                message = f"Unsupported saved data/sentinel layout at record {line}"
                raise NotImplementedError(message)
        else:
            _saved_profile_record(records, line, " ".join(("-999.00",) * 10))


def _saved_ensemble_generation_records(lines: tuple[str, ...], records: tuple[str, ...], offset: int = 0) -> None:
    # Retain the three references without following them during supplied-storm
    # projection. Native file-existence requirements are not qualified.
    for base_line, suffix in ((531, ".csv"), (532, ".txt"), (535, ".csv")):
        line = base_line + offset
        value = lines[line - 1].strip()
        if not value.lower().endswith(suffix) or any(ord(char) < 32 for char in value):
            message = f"Unsupported retained ARR2016 reference at record {line}"
            raise NotImplementedError(message)
    _saved_numeric_record(records, 534 + offset, 9)


def _saved_design_tables(
    lines: tuple[str, ...],
    records: tuple[str, ...],
    *,
    ensemble: bool,
    spatial_subareas: int | None,
    generated: bool = False,
) -> None:
    # Match the observed saved generation controls before selecting active fields.
    use_regional_losses = generated and records[532] == "1 1"
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        518: "0.4000 0.1400 0.7000 -0.4800 0.0002 0.4000 0.4100 0.3000",
        519: "0.1000 0.1400 0.8790 0.0290 0.2330 1.2550",
        520: "0 0 0 0",
        521: "1",
        522: "0.0000E+00" * 4,
        523: "0.0000E+00" * 3,
        524: "0.0000E+00" * 2,
        525: "0.0000E+00" * 2,
        529: " ".join(("1.00",) * 30),
        530: "ARR2016",
        533: "1 0" if spatial_subareas and not use_regional_losses else "1 1",
        536: "STANDARDAREA 2" if spatial_subareas else "STANDARDAREA 1",
        537: " ".join(("1",) * 30),
        538: records[537] if generated and records[537] in {"0", "1"} else "1",
        539: "",
        540: "1 0 1 1 1 1 0 0 0 -999" if spatial_subareas else "0 0 0 0 1 1 0 0 0 -999",
        541: "0",
        542: "0.00 0.00 0.00 0.00",
        755: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    selector = "100 50 10" if spatial_subareas else "50 20 10"
    _saved_profile_record(
        records, 526, f"{selector} 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400"
    )
    _saved_spatial_rows(records, spatial_subareas)
    if ensemble:
        _saved_ensemble_generation_records(lines, records)
        _saved_ensemble_data_tail(records, spatial_subareas=spatial_subareas)
    else:
        for line in (531, 532, 535):
            _saved_profile_record(records, line, "")
        _saved_profile_record(records, 534, " ".join(("0.0000",) * 9))
        for line in range(572, 755):
            _saved_profile_record(records, line, " ".join(("-999.00",) * 10))


def _saved_spatial_rows(records: tuple[str, ...], count: int | None) -> None:
    _saved_profile_record(records, 527, f"F {count}" if count else "T 5")
    defaults = " ".join(("100.00",) * (count or 5))
    if count is None:
        _saved_profile_record(records, 528, defaults)
        last_populated = 542
    else:
        last_populated = 552 if count == 9 else 554
        # These are the inactive generator's stored spatial vectors. The
        # supplied storm supplies the active rainfall instead.
        for line in (528, *range(543, last_populated + 1)):
            if any(value <= 0 for value in _saved_numeric_record(records, line, count)):
                message = f"Unsupported saved spatial factors at record {line}"
                raise NotImplementedError(message)
    for line in range(last_populated + 1, 572):
        _saved_profile_record(records, line, defaults)


def _saved_design_pair(lines: tuple[str, ...], line: int) -> tuple[Decimal, Decimal]:
    tokens = lines[line - 1].split()
    if len(tokens) != 2:
        message = f"Expected exactly two saved parameter tokens at record {line}"
        raise ValueError(message)
    try:
        return exact_number(tokens[0]), exact_number(tokens[1])
    except InvalidOperation as exc:
        message = f"Invalid saved decimal token at record {line}"
        raise ValueError(message) from exc


def _parse_interstation_design(lines: tuple[str, ...], records: tuple[str, ...]) -> SuppliedDesignSettings:
    _saved_profile_header(lines, records, ensemble=False, spatial_subareas=None, interstation=True)
    first, second, third = (
        (*_saved_design_pair(lines, line), *_saved_design_pair(lines, line + 1)) for line in (21, 26, 31)
    )
    for kc, m, initial, continuing in (first, second, third):
        if kc <= 0 or m <= 0 or initial < 0 or continuing < 0:
            message = "Saved routing must be positive and IL/CL nonnegative"
            raise ValueError(message)
    for line in range(23, 516):
        if line in (26, 27, 31, 32):
            continue
        if (line - 21) % 5 == 0:
            _saved_profile_record(records, line, "0.000 0.800")
        else:
            raw = lines[line - 1]
            if len(raw) != 20 or raw[10:].strip() != "NaN":
                message = f"Expected an inactive fixed-width Monte Carlo loss record at record {line}"
                raise NotImplementedError(message)
            exact_number(raw[:10].strip())
    _saved_interstation_generation(records, lines)
    return SuppliedDesignSettings(lines[3].strip(), lines[4].strip(), *first, additional_areas=(second, third))


def _saved_interstation_generation(records: tuple[str, ...], lines: tuple[str, ...]) -> None:
    for line, expected in {
        527: "T 11",
        531: "ARR2016",
        534: "1 0",
        537: "STANDARDAREA 1",
        539: "0",
        540: "",
        541: "1 0 0 1 1 1 0 0 0-999",
        542: "0.00 0.00 0.00 0.00",
        784: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    for line in (528, *range(543, 601, 2)):
        _saved_profile_record(records, line, " ".join(("100.00",) * 10))
    for line in (529, *range(544, 601, 2)):
        _saved_profile_record(records, line, "100.00")
    _saved_ensemble_generation_records(lines, records, 1)
    _saved_inactive_depth_table(records, 601, 784)


def _saved_inactive_depth_table(records: tuple[str, ...], start: int, stop: int) -> None:
    for line in range(start, stop):
        if any(value < 0 and value != -999 for value in _saved_numeric_record(records, line, 10)):
            message = f"Unsupported saved data/sentinel layout at record {line}"
            raise NotImplementedError(message)


def _saved_spatial_ensemble_header(records: tuple[str, ...], *, distributed: bool = False) -> None:
    for line, expected in {
        2: "3",
        3: "",
        6: "",
        7: "",
        8: "",
        9: "3",
        10: "F" if distributed else "T",
        11: "3",
        12: "3",
        13: "1",
        15: "ARR2016 EnsARR16",
        16: "T F",
        18: "",
        20: "1 11 1 1 11 12 12 5 1 4 2 2 1 1 100",
    }.items():
        _saved_profile_record(records, line, expected)


def _parse_saved_spatial_ensemble(lines: tuple[str, ...], records: tuple[str, ...]) -> SavedEnsembleSettings:
    """Bind the verified 100 km² filtered design profile."""
    axes = records[13].split()
    if len(axes) == 8 and axes[:7] in (
        ["7", "12", "3", "7", "1", "400", "1"],
        ["7", "12", "19", "19", "1", "200", "0"],
    ):
        return _parse_saved_filtered_spatial_ensemble(lines, records, compact_ifd=axes[2] == "3")
    subareas = {"F 9": 9, "F 10": 10}.get(records[526])
    if (
        subareas is None
        or tuple(axes[:2]) not in {("1", "7"), ("2", "7"), ("3", "8")}
        or axes[2:4] not in (["3", "4"], ["4", "4"])
        or axes[4:7] != ["1", "200", "1"]
        or len(axes) != 8
    ):
        message = "Unsupported saved spatial ensemble selectors at record 14 or 527"
        raise NotImplementedError(message)
    _saved_spatial_ensemble_header(records)
    _saved_design_tables(lines, records, ensemble=True, spatial_subareas=subareas, generated=True)
    spatial_factors = _saved_numeric_record(records, 528, subareas)
    for line in range(543, 553):
        if _saved_numeric_record(records, line, subareas) != spatial_factors:
            message = f"Saved spatial ensemble rainfall factors differ at record {line}"
            raise NotImplementedError(message)
    regional_losses = records[532] == "1 1"
    dormant_loss = _saved_design_pair(lines, 23)
    _saved_ensemble_parameter_table(records, dormant_loss)
    kc, m, il, cl = saved_routing_and_loss_values(lines, loss_line=23 if regional_losses else 22)
    area = exact_number(axes[7])
    if not 75 <= area < 140:
        message = "Saved 100 km² areal bin requires the characterised storm-area interval"
        raise NotImplementedError(message)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[530].strip(),
        lines[531].strip(),
        lines[534].strip(),
        "areal",
        subareas,
        int(axes[0]),
        int(axes[1]),
        int(axes[2]),
        int(axes[3]),
        200,
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 534, 9),
        spatial_factors,
        area,
        regional_losses,
    )


def _parse_saved_filtered_spatial_ensemble(
    lines: tuple[str, ...], records: tuple[str, ...], *, compact_ifd: bool
) -> SavedEnsembleSettings:
    """Bind the saved filtered six-probability projects and their active first parameter pair."""
    _saved_spatial_ensemble_header(records)
    count, increments, first, last = (8, 400, 3, 7) if compact_ifd else (9, 200, 19, 19)
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "0 0 0 0",
        521: "1",
        522: "0.0000E+00" * 4,
        523: "0.0000E+00" * 3,
        524: "0.0000E+00" * 2,
        525: "0.0000E+00" * 2,
        527: f"F {count}",
        529: " ".join(("1.00",) * 30),
        533: "1 0",
        536: f"STANDARDAREA {2 if compact_ifd else 1}",
        537: " ".join(("4" if compact_ifd else "1",) * 30),
        538: "1",
        539: "",
        540: f"1 0 1 1 1 1 0 0 0 {'1' if compact_ifd else '-999'}",
        541: "0",
        542: "0.00 0.00 0.00 0.00",
        755: "0 0 0 0 0 0 1 0 1 0 1 1 1 1 0 0 0 0 0 0" if compact_ifd else " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    _saved_ensemble_generation_records(lines, records)
    _saved_inactive_depth_table(records, 572, 755)
    _saved_filtered_spatial_parameters(lines, records, compact_ifd=compact_ifd)
    spatial = _saved_numeric_record(records, 528, count)
    active_rows = 10 if compact_ifd else 28
    for index, line in enumerate(range(543, 572)):
        expected_factors = spatial if index < active_rows else (Decimal(100),) * count
        if _saved_numeric_record(records, line, count) != expected_factors:
            message = f"Unexpected retained filtered spatial factors at record {line}"
            raise NotImplementedError(message)
    if any(value <= 0 for value in spatial):
        message = "Saved filtered spatial rainfall factors must be positive"
        raise NotImplementedError(message)
    area = exact_number(records[13].split()[-1])
    if not (75 <= area < 140 if compact_ifd else area == 0):
        message = "Unsupported filtered spatial storm area"
        raise NotImplementedError(message)
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[530].strip(),
        lines[531].strip(),
        lines[534].strip(),
        "areal",
        count,
        7,
        12,
        first,
        last,
        increments,
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 534, 9),
        spatial_factors_percent=spatial,
        storm_area_km2=area or None,
    )


def _saved_filtered_spatial_parameters(lines: tuple[str, ...], records: tuple[str, ...], *, compact_ifd: bool) -> None:
    if compact_ifd:
        _saved_ensemble_parameter_table(records, _saved_design_pair(lines, 23))
        return
    for line in range(23, 516):
        _saved_profile_record(records, line, "NaN NaN" if (line - 21) % 5 else "0.000 0.800")


def _parse_saved_wrapped_spatial_ensemble(lines: tuple[str, ...], records: tuple[str, ...]) -> SavedEnsembleSettings:
    """Bind areal and point ensembles whose spatial vectors wrap at ten fields."""
    axes = records[13].split()
    subareas = {f"F {count}": count for count in (11, 12, 15, 19, 20)}.get(records[526])
    point = subareas == 11 and axes[:7] == ["3", "8", "4", "6", "1", "200", "1"]
    if subareas is None or len(axes) != 8 or (not point and axes[:7] != ["7", "12", "3", "7", "1", "400", "1"]):
        message = "Unsupported wrapped spatial ensemble selectors at record 14 or 527"
        raise NotImplementedError(message)
    _saved_spatial_ensemble_header(records)
    bin_code = records[536]
    if bin_code not in ({"STANDARDAREA 1"} if point else {"STANDARDAREA 1", "STANDARDAREA 4"}):
        message = "Unsupported wrapped spatial ensemble area bin at record 537"
        raise NotImplementedError(message)
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "0 0 0 0",
        521: "1",
        522: "0.0000E+00" * 4,
        523: "0.0000E+00" * 3,
        524: "0.0000E+00" * 2,
        525: "0.0000E+00" * 2,
        526: "100 50 10 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400",
        530: " ".join(("1.00",) * 30),
        534: "1 0",
        538: " ".join(("1",) * 30),
        539: records[538] if point and records[538] in {"0", "1"} else "1",
        540: "",
        541: "1 0 1 1 1 1 0 0 0 -999",
        542: "0",
        543: "0.00 0.00 0.00 0.00",
        785: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    _saved_ensemble_generation_records(lines, records, 1)
    spatial = _saved_wrapped_spatial_factors(records, subareas, active_rows=17 if point else 10)
    _saved_ensemble_parameter_table(records, _saved_design_pair(lines, 23))
    _saved_inactive_depth_table(records, 602, 785)
    area = exact_number(axes[7])
    if not (0 < area <= 75 if point else 140 <= area <= 1000):
        message = "Wrapped spatial ensembles require a storm area in the witnessed pattern range"
        raise NotImplementedError(message)
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[531].strip(),
        lines[532].strip(),
        lines[535].strip(),
        "point" if point else "areal",
        subareas,
        int(axes[0]),
        int(axes[1]),
        int(axes[2]),
        int(axes[3]),
        int(axes[5]),
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 535, 9),
        spatial_factors_percent=spatial,
        storm_area_km2=area,
        standard_area_bin="500" if bin_code == "STANDARDAREA 4" else None,
    )


def _saved_wrapped_spatial_factors(records: tuple[str, ...], count: int, *, active_rows: int) -> tuple[Decimal, ...]:
    spatial = (*_saved_numeric_record(records, 528, 10), *_saved_numeric_record(records, 529, count - 10))
    if any(value <= 0 for value in spatial):
        message = "Wrapped spatial ensemble requires positive rainfall factors"
        raise NotImplementedError(message)
    defaults = (Decimal(100),) * count
    for index, line in enumerate(range(544, 602, 2)):
        saved = (*_saved_numeric_record(records, line, 10), *_saved_numeric_record(records, line + 1, count - 10))
        if saved != (spatial if index < active_rows else defaults):
            message = f"Unsupported wrapped spatial rainfall factors at record {line}"
            raise NotImplementedError(message)
    return spatial


def _parse_saved_distributed_spatial_ensemble(
    lines: tuple[str, ...], records: tuple[str, ...]
) -> SavedEnsembleSettings:
    """Bind the witnessed 26-subarea 24-hour spatial and interstation layout."""
    axes = records[13].split()
    if (
        len(axes) != 8
        or tuple(axes[:2]) not in {("3", "3"), ("4", "4"), ("5", "8"), ("7", "8")}
        or axes[2:6] != ["4", "4", "1", "200"]
        or axes[6] not in {"0", "1"}
    ):
        message = "Unsupported distributed spatial ensemble selectors at record 14"
        raise NotImplementedError(message)
    _saved_spatial_ensemble_header(records, distributed=True)
    bins: dict[str, str | None] = {
        "STANDARDAREA 1": None,
        "STANDARDAREA 4": "500",
        "STANDARDAREA 5": "1000",
        "STANDARDAREA 7": "5000",
    }
    bin_code = records[540]
    if bin_code not in bins:
        message = "Unsupported distributed spatial ensemble bin at record 541"
        raise NotImplementedError(message)
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "3 1 3 0",
        521: "1",
        530: "F 26",
        534: " ".join(("1.00",) * 30),
        538: "1 0",
        542: " ".join(("1",) * 30),
        543: "1",
        544: "",
        545: "1 0 1 1 1 1 0 0 0 -999",
        546: "0",
        547: "0.00 0.00 0.00 0.00",
        818: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    _saved_ensemble_generation_records(lines, records, 5)
    spatial = _saved_distributed_factors(records)
    _saved_inactive_depth_table(records, 635, 818)
    for line in range(23, 516):
        if line not in (26, 27):
            expected = "0.000 0.800" if (line - 21) % 5 == 0 else "0.000 0.000"
            _saved_profile_record(records, line, expected)
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    next_kc, next_m = _saved_design_pair(lines, 26)
    next_il, next_cl = _saved_design_pair(lines, 27)
    if min(next_kc, next_m) <= 0 or min(next_il, next_cl) < 0:
        message = "Saved second interstation routing and loss values are invalid"
        raise ValueError(message)
    area = exact_number(axes[7])
    if (axes[6] == "1" and not 300 <= area <= 5200) or (axes[6] == "0" and (area or bins[bin_code])):
        message = "Unsupported saved distributed spatial storm-area override"
        raise NotImplementedError(message)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[535].strip(),
        lines[536].strip(),
        lines[539].strip(),
        "areal",
        26,
        int(axes[0]),
        int(axes[1]),
        4,
        4,
        200,
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 539, 9),
        spatial_factors_percent=spatial,
        storm_area_km2=area or None,
        standard_area_bin=bins[bin_code],
        additional_areas=((next_kc, next_m, next_il, next_cl),),
    )


def _saved_distributed_factors(records: tuple[str, ...]) -> tuple[Decimal, ...]:
    widths = (10, 10, 6)
    spatial = tuple(
        value for line, width in enumerate(widths, 531) for value in _saved_numeric_record(records, line, width)
    )
    if any(value <= 0 for value in spatial):
        message = "Distributed spatial ensemble requires positive rainfall factors"
        raise NotImplementedError(message)
    defaults = (Decimal(100),) * 26
    for start in range(548, 635, 3):
        saved = tuple(
            value for line, width in enumerate(widths, start) for value in _saved_numeric_record(records, line, width)
        )
        if saved != (spatial if start < 578 else defaults):
            message = f"Unsupported distributed spatial rainfall factors at record {start}"
            raise NotImplementedError(message)
    return spatial


def _parse_saved_unfiltered_spatial(
    lines: tuple[str, ...], records: tuple[str, ...], offset: int
) -> SavedEnsembleSettings:
    """Bind the witnessed duration-specific spatial table with filtering disabled."""
    axes = records[13].split()
    count = 11 if offset else 6
    first_duration, last_duration = (8, 8) if offset else (8, 16)
    regional_axes = {("2", "2"), ("3", "7"), ("5", "6"), ("6", "9")} if offset else {("2", "2"), ("3", "7")}
    if (
        len(axes) != 8
        or tuple(axes[:2]) not in regional_axes
        or axes[2:4] != [str(first_duration), str(last_duration)]
        or axes[4:7] != ["1", "200", str(offset)]
    ):
        message = "Unsupported unfiltered saved spatial selectors at record 14"
        raise NotImplementedError(message)
    _saved_spatial_ensemble_header(records, distributed=True)
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "0 0 0 0",
        521: "1",
        527: f"F {count}",
        529 + offset: " ".join(("1.00",) * 30),
        533 + offset: "1 0",
        536 + offset: f"STANDARDAREA {2 if offset else 1}",
        538 + offset: "1",
        539 + offset: "",
        540 + offset: "0 0 1 1 1 1 0 0 0-999",
        541 + offset: "0.00 0.00 0.00 0.00",
        len(records): " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    inactive_ordinals = _saved_numeric_record(records, 537 + offset, 30)
    if any(value != value.to_integral_value() or not 1 <= value <= 30 for value in inactive_ordinals):
        message = "Invalid retained temporal-pattern ordinals in unfiltered spatial ensemble"
        raise NotImplementedError(message)
    _saved_ensemble_generation_records(lines, records, offset)
    _saved_inactive_depth_table(records, 601 if offset else 571, len(records))
    _saved_inactive_spatial_parameters(lines, records)
    area = exact_number(axes[7])
    if (offset and not 75 <= area < 140) or (not offset and area != 0):
        message = "Unsupported unfiltered spatial storm area"
        raise NotImplementedError(message)
    spatial = _saved_unfiltered_spatial_factors(records, offset)
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[530 + offset].strip(),
        lines[531 + offset].strip(),
        lines[534 + offset].strip(),
        "areal",
        count,
        int(axes[0]),
        int(axes[1]),
        first_duration,
        last_duration,
        200,
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 534 + offset, 9),
        spatial_factors_percent=spatial[0],
        storm_area_km2=area or None,
        standard_area_bin="100" if offset else None,
        spatial_factors_by_duration=spatial,
    )


def _saved_inactive_spatial_parameters(lines: tuple[str, ...], records: tuple[str, ...]) -> None:
    for line in range(23, 516):
        if line in (26, 27):
            _saved_design_pair(lines, line)
        elif (line - 21) % 5 == 0:
            _saved_profile_record(records, line, "0.000 0.800")
        else:
            raw = lines[line - 1]
            if len(raw) != 20 or raw[10:].strip() != "NaN":
                message = f"Expected an inactive fixed-width loss at record {line}"
                raise NotImplementedError(message)
            exact_number(raw[:10].strip())


def _saved_unfiltered_spatial_factors(records: tuple[str, ...], offset: int) -> tuple[tuple[Decimal, ...], ...]:
    widths = (10, 1) if offset else (6,)
    rows = tuple(
        tuple(
            value for line, width in enumerate(widths, start) for value in _saved_numeric_record(records, line, width)
        )
        for start in (528, *range(542 + offset, 571 + 30 * offset, len(widths)))
    )
    if any(value <= 0 for row in rows for value in row):
        message = "Saved unfiltered spatial rainfall factors must be positive"
        raise NotImplementedError(message)
    by_duration = rows[1:]
    if offset:
        # The witnessed wrapped, unfiltered save applies the last and first
        # factors at the two ends of the computational subarea vector.
        return tuple((row[-1], *((Decimal(0),) * 9), row[0]) for row in by_duration)
    return by_duration


def _parse_saved_point_override(lines: tuple[str, ...], records: tuple[str, ...], offset: int) -> SavedEnsembleSettings:
    """Bind witnessed uniform point ensembles with a saved storm area."""
    axes = records[13].split()
    captured = offset == 1 and records[526] == "T 11" and axes[:7] == ["7", "12", "10", "25", "1", "400", "1"]
    count = 11 if captured else {"T 9": 9, "T 10": 10, "T 12": 12}.get(records[526])
    if count is None or (count >= 11) != bool(offset) or len(axes) != 8:
        message = "Unsupported saved point catchment layout"
        raise NotImplementedError(message)
    limit = "400" if offset else "200"
    if not captured and axes[:7] != ["3", "8", "10", "19", "1", limit, "1"]:
        message = "Unsupported saved point probability, duration or storm-area selector"
        raise NotImplementedError(message)
    _saved_spatial_ensemble_header(records)
    _saved_point_override_generation(lines, records, count, offset, captured=captured)
    if captured:
        _saved_default_parameter_table(records, inactive_loss="NaN NaN")
    else:
        _saved_ensemble_parameter_table(records, _saved_design_pair(lines, 23))
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    area = exact_number(axes[7])
    if not (0 < area <= 75 if captured else 75 <= area <= 1000):
        message = "Saved point storm area is outside the witnessed interval for its controls"
        raise NotImplementedError(message)
    return SavedEnsembleSettings(
        lines[3].strip(),
        lines[530 + offset].strip(),
        lines[531 + offset].strip(),
        lines[534 + offset].strip(),
        "point",
        count,
        int(axes[0]),
        int(axes[1]),
        int(axes[2]),
        int(axes[3]),
        int(limit),
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 534 + offset, 9),
        storm_area_km2=area,
        captured_storms_required=captured,
    )


def _saved_point_override_generation(
    lines: tuple[str, ...], records: tuple[str, ...], count: int, offset: int, *, captured: bool
) -> None:
    for line, expected in {
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "0 0 0 0",
        521: "1",
        522: "0.0000E+00" * 4,
        523: "0.0000E+00" * 3,
        524: "0.0000E+00" * 2,
        525: "0.0000E+00" * 2,
    }.items():
        _saved_profile_record(records, line, expected)
    for line, expected in {
        529: " ".join(("1.00",) * 30),
        533: "1 0",
        536: f"STANDARDAREA {1 if offset else 2}",
        538: "1",
        539: "",
        540: "1 0 0 1 0 1 0 0 0 -999" if captured else "0 0 0 0 1 1 0 0 0 -999",
        541: "0",
        542: "0.00 0.00 0.00 0.00",
    }.items():
        _saved_profile_record(records, line + offset, expected)
    inactive_ordinals = _saved_numeric_record(records, 537 + offset, 30)
    if any(value != value.to_integral_value() or not 1 <= value <= 30 for value in inactive_ordinals):
        message = "Invalid retained temporal-pattern ordinals in saved point ensemble"
        raise NotImplementedError(message)
    widths = (10, count - 10) if offset else (count,)
    rows = tuple(" ".join(("100.00",) * width) for width in widths)
    for start in (528, *range(543 + offset, 572 + 30 * offset, len(rows))):
        for line, expected in enumerate(rows, start):
            _saved_profile_record(records, line, expected)
    _saved_ensemble_generation_records(lines, records, offset)
    _saved_inactive_depth_table(records, 572 + 30 * offset, len(lines))
    _saved_profile_record(records, len(lines), " ".join(("0",) * 20))


def saved_routing_and_loss_values(
    lines: tuple[str, ...], *, routing_line: int = 21, loss_line: int = 22
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Read the profile-selected saved routing and active loss pairs."""
    kc, m = _saved_design_pair(lines, routing_line)
    il, cl = _saved_design_pair(lines, loss_line)
    if kc <= 0 or m <= 0 or il < 0 or cl < 0:
        message = "Saved routing must be positive and IL/CL nonnegative"
        raise ValueError(message)
    if not lines[3].strip().lower().endswith(".catg"):
        message = "Saved ensemble requires an original graphical CATG reference"
        raise NotImplementedError(message)
    return kc, m, il, cl


def parse_saved_ensemble_settings(lines: tuple[str, ...]) -> SavedEnsembleSettings:
    """Bind the observed fixed-loss ARR2016 ensemble layouts."""
    anchor = _arr2016_anchor(lines)
    if anchor in (530, 531) and len(lines) in (754, 784) and lines[526].split()[:1] == ["F"]:
        return _parse_saved_unfiltered_spatial(lines, tuple(" ".join(line.split()) for line in lines), anchor - 530)
    if anchor == 535 and len(lines) == 818:
        return _parse_saved_distributed_spatial_ensemble(lines, tuple(" ".join(line.split()) for line in lines))
    if (anchor, len(lines)) in {(530, 755), (531, 785)} and lines[526].split()[:1] == ["T"]:
        return _parse_saved_point_override(
            lines, tuple(" ".join(line.split()) for line in lines), int(len(lines) == 785)
        )
    if anchor == 531 and len(lines) == 785:
        return _parse_saved_wrapped_spatial_ensemble(lines, tuple(" ".join(line.split()) for line in lines))
    if anchor == 530 and len(lines) == 755:
        return _parse_saved_spatial_ensemble(lines, tuple(" ".join(line.split()) for line in lines))
    if anchor not in (530, 531) or len(lines) not in (754, 784):
        message = "Unsupported ARR2016 saved ensemble layout"
        raise NotImplementedError(message)
    records = tuple(" ".join(line.split()) for line in lines)
    offset = anchor - 530
    subarea_count = 11 if offset else 7
    _saved_ensemble_controls(records, subarea_count)
    _saved_ensemble_generation_records(lines, records, offset)
    for line in range(23, 516):
        if (line - 21) % 5 == 0:
            _saved_profile_record(records, line, "0.000 0.800")
        else:
            raw = lines[line - 1]
            if len(raw) != 20 or raw[10:].strip() != "NaN":
                message = f"Expected an inactive fixed-width loss at record {line}"
                raise NotImplementedError(message)
            exact_number(raw[:10].strip())
    _saved_inactive_depth_table(records, 601 if offset else 571, len(lines))
    kc, m, il, cl = saved_routing_and_loss_values(lines)
    catchment = lines[3].strip()
    first_probability, last_probability, first, last, _, increments, _, _ = records[13].split()
    return SavedEnsembleSettings(
        catchment,
        lines[530 + offset].strip(),
        lines[531 + offset].strip(),
        lines[534 + offset].strip(),
        "point" if first == "6" else "areal",
        subarea_count,
        int(first_probability),
        int(last_probability),
        int(first),
        int(last),
        int(increments),
        kc,
        m,
        il,
        cl,
        _saved_numeric_record(records, 534 + offset, 9),
    )


def _saved_ensemble_controls(records: tuple[str, ...], subarea_count: int) -> None:
    large_layout = subarea_count == 11
    probabilities = {("7", "7"), ("9", "16")}
    if large_layout:
        probabilities.update((("7", "16"), *((str(column), str(column)) for column in (9, 11, 12, 13, 14, 15, 16))))
    else:
        probabilities.add(("9", "14"))
    axes = records[13].split()
    if (
        tuple(axes[:2]) not in probabilities
        or axes[2:4] not in (["19", "26"], ["6", "21"])
        or axes[4:] != ["1", "200", "0", "0.00"]
    ):
        message = "Unsupported saved ensemble selectors at record 14"
        raise NotImplementedError(message)
    for line, expected in {
        2: "3",
        3: "",
        6: "",
        7: "",
        8: "",
        9: "3",
        10: "T",
        11: "1",
        12: "3",
        13: "1",
        15: "ARR2016 EnsARR16",
        16: "T F",
        18: "",
        20: "1 11 1 1 11 12 12 5 1 4 2 2 1 1 100",
        516: " ".join(("1.00",) * 20),
        517: " ".join(("1.00",) * 20),
        520: "0 0 0 0",
        521: "1",
        527: f"T {subarea_count}",
        len(records): " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    _saved_uniform_generation_controls(records, large_layout)


def _saved_uniform_generation_controls(records: tuple[str, ...], large_layout: bool) -> None:
    offset = int(large_layout)
    for line, expected in {
        529: " ".join(("1.00",) * 30),
        533: "1 0",
        536: "STANDARDAREA 1",
        537: " ".join(("1",) * 30),
        538: "1",
        539: "",
        540: "0 0 0 0 1 1 0 0 0-999",
        541: "0.00 0.00 0.00 0.00",
    }.items():
        _saved_profile_record(records, line + offset, expected)
    width = 10 if large_layout else 7
    row = " ".join(("100.00",) * width)
    _saved_profile_record(records, 528, row)
    if large_layout:
        _saved_profile_record(records, 529, "100.00")
        for line in range(543, 601, 2):
            _saved_profile_record(records, line, row)
            _saved_profile_record(records, line + 1, "100.00")
    else:
        for line in range(542, 571):
            _saved_profile_record(records, line, row)


def _parse_supplied_fit(lines: tuple[str, ...], records: tuple[str, ...]) -> SuppliedDesignSettings:
    _saved_profile_header(lines, records, ensemble=False, spatial_subareas=6)
    kc, m = _saved_design_pair(lines, 21)
    initial, continuing = _saved_design_pair(lines, 22)
    if kc <= 0 or m <= 0 or initial < 0 or continuing < 0:
        message = "Saved routing must be positive and IL/CL nonnegative"
        raise ValueError(message)
    for line in range(23, 516):
        if line in (26, 27):
            _saved_design_pair(lines, line)
        else:
            expected = "0.000 0.800" if (line - 21) % 5 == 0 else "0.000 0.000"
            _saved_profile_record(records, line, expected)
    _saved_fit_generation(lines, records)
    return SuppliedDesignSettings(lines[3].strip(), lines[4].strip(), kc, m, initial, continuing, 6)


def _saved_fit_generation(lines: tuple[str, ...], records: tuple[str, ...]) -> None:
    for line, expected in {
        520: "3 1 3 0",
        521: "1",
        530: "F 6",
        533: "ARR2016",
        536: "1 0",
        539: "STANDARDAREA 1",
        541: "0",
        542: "",
        543: "1 0 1 1 1 1 0 0 0 -999",
        544: "0",
        545: "0.00 0.00 0.00 0.00",
        758: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    for line, width in enumerate((4, 3, 2, 2, 2, 2, 2), 522):
        raw = records[line - 1]
        if len(raw) != width * 10:
            message = f"Unsupported inactive FIT record width at record {line}"
            raise NotImplementedError(message)
        for start in range(0, len(raw), 10):
            exact_number(raw[start : start + 10])
    for line in (531, *range(546, 575)):
        _saved_profile_record(records, line, " ".join(("100.00",) * 6))
    _saved_ensemble_generation_records(lines, records, 3)
    _saved_inactive_depth_table(records, 575, 758)


def parse_supplied_design_settings(lines: tuple[str, ...]) -> SuppliedDesignSettings:
    """Decode the two witnessed 755-record supplied DESIGN control profiles.

    The existing DESIGN storm supplies its own timing and rainfall. The
    ensemble-marker variant has consistent repeated losses and the observed
    populated generation-table layout; data slots remain unconsumed.
    This is not a generator or a general native-equivalence claim.
    """
    if resembles_supplied_interstation_design(lines):
        return _parse_interstation_design(lines, tuple(" ".join(line.split()) for line in lines))
    if resembles_supplied_fit(lines):
        return _parse_supplied_fit(lines, tuple(" ".join(line.split()) for line in lines))
    if len(lines) != 755:
        message = "Only the characterised 755-record supplied DESIGN layout is supported"
        raise NotImplementedError(message)
    records = tuple(" ".join(line.split()) for line in lines)
    ensemble = records[14] == "ARR2016 EnsARR16"
    spatial_subareas = {"F 9": 9, "F 10": 10}.get(records[526]) if ensemble else None
    _saved_profile_header(lines, records, ensemble=ensemble, spatial_subareas=spatial_subareas)
    kc, m = _saved_design_pair(lines, 21)
    initial, continuing = _saved_design_pair(lines, 22)
    if kc <= 0 or m <= 0 or initial < 0 or continuing < 0:
        message = "Saved routing must be positive and IL/CL nonnegative"
        raise ValueError(message)
    if ensemble:
        # The spatial saves retain a separate dormant loss pair. The matched
        # supplied events all use the first pair, even when the pairs differ.
        dormant_loss = _saved_design_pair(records, 23) if spatial_subareas else (initial, continuing)
        if min(dormant_loss) < 0:
            message = "Unsupported negative inactive saved loss pair at record 23"
            raise NotImplementedError(message)
        _saved_ensemble_parameter_table(records, dormant_loss)
    else:
        _saved_default_parameter_table(records)
    _saved_design_tables(lines, records, ensemble=ensemble, spatial_subareas=spatial_subareas)
    return SuppliedDesignSettings(lines[3].strip(), lines[4].strip(), kc, m, initial, continuing, spatial_subareas)


def _read_effective_ensemble_settings(doc: RorbDocument) -> bool:
    if not (
        resembles_supplied_ensemble_design(doc.lines)
        or resembles_supplied_interstation_design(doc.lines)
        or resembles_supplied_fit(doc.lines)
    ):
        return False
    try:
        settings = parse_supplied_design_settings(doc.lines)
    except NotImplementedError:
        # Other recognised saved layouts retain the partial candidate reader.
        return False
    except ValueError as exc:
        doc.issue("saved_design_invalid", str(exc), error=True)
        return False
    _record_supplied_design_settings(doc, settings)
    return True


def read_supplied_design_settings(doc: RorbDocument) -> None:
    """Expose exact effective records; retain dormant records and source bytes."""
    doc.metadata["format_contract"] = "observed RORBwin supplied DESIGN profile"
    doc.metadata["engine_compatibility"] = "not_checked"
    try:
        settings = parse_supplied_design_settings(doc.lines)
    except NotImplementedError as exc:
        doc.issue("saved_design_unsupported", str(exc))
        return
    except ValueError as exc:
        doc.issue("saved_design_invalid", str(exc), error=True)
        return
    _record_supplied_design_settings(doc, settings)


def _record_supplied_design_settings(doc: RorbDocument, settings: SuppliedDesignSettings) -> None:
    marker = " ".join(doc.lines[14].split())
    doc.metadata["format_contract"] = "observed RORBwin supplied DESIGN profile"
    doc.metadata["engine_compatibility"] = "not_checked"
    doc.metadata["saved_record_count"] = len(doc.lines)
    doc.metadata["input_mode_token"] = doc.lines[1].strip()
    doc.metadata["stored_mode_marker"] = marker
    doc.metadata["activity_scope"] = "supplied_storm_projection"
    references = Section("reference_candidates", ["line", "role", "reference", "active"])
    references.rows.extend(
        [
            {"line": 4, "role": "catchment", "reference": settings.catchment_reference, "active": True},
            {"line": 5, "role": "storm", "reference": settings.storm_reference, "active": True},
            {"line": 17, "role": "ifd_map", "reference": doc.lines[16].rstrip(), "active": False},
        ]
    )
    anchor = _arr2016_anchor(doc.lines) if marker in ("ARR2016 EnsARR16", "ARR2016 MCARR16") else None
    if anchor is not None:
        doc.metadata["arr2016_reference_record"] = anchor
        for line, role in ((anchor + 1, "design_depths"), (anchor + 2, "data_hub"), (anchor + 5, "temporal_patterns")):
            references.rows.append(
                {"line": line, "role": role, "reference": doc.lines[line - 1].rstrip(), "active": False}
            )
    parameters = Section("effective_parameters", ["line", "record", "first", "second", "active"])
    first_records = ((21, "routing_pair"), (22, "loss_pair"))
    additional_records = ((26, "routing_pair"), (27, "loss_pair"), (31, "routing_pair"), (32, "loss_pair"))
    for line, label in (*first_records, *(additional_records if settings.additional_areas else ())):
        first, second = doc.lines[line - 1].split()
        parameters.rows.append({"line": line, "record": label, "first": first, "second": second, "active": True})
        parameters.source_tokens.append({"first": first, "second": second})
    parameters.completeness = "bounded_effective_settings"
    doc.sections.extend((references, parameters))
    doc.issue(
        "saved_design_bounded",
        "Only the supplied DESIGN settings are interpreted; dormant generation records are retained, not decoded.",
    )
