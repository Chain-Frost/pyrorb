"""Conservative RORB parameter inspection: documented CMD subset and observed saved settings.

The installed RORB_CMD-documentation_V2 describes column-11 data and a specific
command-line layout. Recognition never certifies executable feature support.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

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

    def take(*, strip: bool = True) -> tuple[int, str]:
        nonlocal position
        if position >= len(doc.lines) - 1 or len(doc.lines[position]) < 11:
            msg = "Missing column-11 data record."
            raise ValueError(msg)
        line_no = position + 1
        value = doc.lines[position][10:].strip() if strip else doc.lines[position][10:].rstrip()
        position += 1
        return line_no, value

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
        doc.issue("cmd_record", str(exc), position + 1, error=True)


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


def read_saved_settings(doc: RorbDocument) -> None:
    """Expose exact candidate tokens without interpreting saved options as active."""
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
    for line, label in [(21, "routing_pair"), (22, "loss_pair")]:
        try:
            # Validate exact source decimals before producing convenience floats.
            # The token array, not the convenience view, is authoritative.
            _saved_design_pair(doc.lines, line)
            first, second = doc.lines[line - 1].split()
            records.rows.append(
                {
                    "line": line,
                    "record": label,
                    "first": number(first),
                    "second": number(second),
                    "active": None,
                }
            )
            records.source_tokens.append({"first": first, "second": second})
        except ValueError as exc:
            records.valid = False
            doc.issue("saved_record", str(exc), line, error=True)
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


def resembles_supplied_design(lines: tuple[str, ...]) -> bool:
    """Recognise the observed input-mode and dormant design-marker combination."""
    return len(lines) >= 15 and lines[1].strip() == "2" and lines[14].split() == ["ARR", "SinglARR87"]


def _saved_profile_record(records: tuple[str, ...], line: int, expected: str) -> None:
    if records[line - 1] != expected:
        message = f"Unsupported RORBwin supplied DESIGN settings at record {line}"
        raise NotImplementedError(message)


def _saved_profile_header(lines: tuple[str, ...], records: tuple[str, ...]) -> None:
    # Bind the whole control tuple to the observed existing-storm DESIGN
    # configuration, rather than assigning guessed meanings to each switch.
    for line, expected in {
        2: "2",
        3: "",
        6: "",
        7: "",
        8: "",
        9: "3",
        10: "T",
        11: "3",
        12: "3",
        13: "1",
        14: "1 0 2 0 1 200 0 0.00",
        15: "ARR SinglARR87",
        16: "T F",
        18: "",
        20: "1 11 1 1 11 12 12 5 1 4 2 2 1 1 100",
    }.items():
        _saved_profile_record(records, line, expected)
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


def _saved_default_parameter_table(records: tuple[str, ...]) -> None:
    # Only the first routing/loss pair is admitted. Every unused record in
    # the witnessed table must retain its observed default state.
    for line in range(23, 516):
        expected = "0.000 0.800" if (line - 21) % 5 == 0 else "0.000 0.000"
        _saved_profile_record(records, line, expected)


def _saved_default_design_tables(records: tuple[str, ...]) -> None:
    # Guards for the observed dormant settings, NOT a decoder of ARR
    # generation, loss-factor or spatial tables.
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
        526: "50 20 10 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400",
        527: "T 5",
        528: " ".join(("100.00",) * 5),
        529: " ".join(("1.00",) * 30),
        530: "ARR2016",
        531: "",
        532: "",
        533: "1 1",
        534: " ".join(("0.0000",) * 9),
        535: "",
        536: "STANDARDAREA 1",
        537: " ".join(("1",) * 30),
        538: "1",
        539: "",
        540: "0 0 0 0 1 1 0 0 0 -999",
        541: "0",
        542: "0.00 0.00 0.00 0.00",
        755: " ".join(("0",) * 20),
    }.items():
        _saved_profile_record(records, line, expected)
    for line in range(543, 572):
        _saved_profile_record(records, line, " ".join(("100.00",) * 5))
    for line in range(572, 755):
        _saved_profile_record(records, line, " ".join(("-999.00",) * 10))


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


def parse_supplied_design_settings(lines: tuple[str, ...]) -> SuppliedDesignSettings:
    """Decode the retained 755-record, five-subarea, one-ISA IL/CL profile.

    The existing DESIGN storm supplies its own timing and rainfall. Do not
    use stored generation options or reinterpret saved bytes as CMD inputs.
    """
    if len(lines) != 755:
        message = "Only the characterised 755-record supplied DESIGN layout is supported"
        raise NotImplementedError(message)
    records = tuple(" ".join(line.split()) for line in lines)
    _saved_profile_header(lines, records)
    _saved_default_parameter_table(records)
    _saved_default_design_tables(records)
    kc, m = _saved_design_pair(lines, 21)
    initial, continuing = _saved_design_pair(lines, 22)
    if kc <= 0 or m <= 0 or initial < 0 or continuing < 0:
        message = "Saved routing must be positive and IL/CL nonnegative"
        raise ValueError(message)
    return SuppliedDesignSettings(lines[3].strip(), lines[4].strip(), kc, m, initial, continuing)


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
    references = Section("reference_candidates", ["line", "role", "reference", "active"])
    references.rows.extend(
        [
            {"line": 4, "role": "catchment", "reference": settings.catchment_reference, "active": True},
            {"line": 5, "role": "storm", "reference": settings.storm_reference, "active": True},
            {"line": 17, "role": "ifd_map", "reference": doc.lines[16].rstrip(), "active": False},
        ]
    )
    parameters = Section("effective_parameters", ["line", "record", "first", "second", "active"])
    for line, label in ((21, "routing_pair"), (22, "loss_pair")):
        first, second = doc.lines[line - 1].split()
        parameters.rows.append({"line": line, "record": label, "first": first, "second": second, "active": True})
        parameters.source_tokens.append({"first": first, "second": second})
    parameters.completeness = "bounded_effective_settings"
    doc.sections.extend((references, parameters))
    doc.issue(
        "saved_design_bounded",
        "Only the supplied DESIGN settings are interpreted; dormant generation records are retained, not decoded.",
    )
