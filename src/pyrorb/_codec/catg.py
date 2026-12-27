"""Ordered CATG control parsing, drawing validation and checked PyRomb export."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Literal, cast

from ..rorb_model import (
    MAX_TRANSLATION_INCREMENTS,
    CatchmentModel,
    ChannelIOFormula,
    ChannelIOTable,
    ControlCode,
    ControlStep,
    PrintLocation,
    Reach,
    ReachMode,
    ReachType,
    Storage,
    SubArea,
)
from ..rorb_readers.reader_types import NUMBER
from .annotations import (
    ANNOTATED_REACH_LABEL,
    annotated_gauging_layout,
    annotated_graphical_nodes,
    bind_annotated_graphics,
    bind_mixed_translated_link,
    ge652_editor_print_layout,
)
from .graphical_edits import graphical_length_edits
from .graphics import (
    AREA_NAME,
    GRAPHICAL_TRANSFER_CODES,
    GraphicalStorage,
    background_652_reference,
    bind_645_multiple_prints,
    check_graphical_storage,
    graphic_entity_rows,
    graphical_transfers,
    has_background_645,
    parse_graphical_header,
    parse_graphical_storage,
    storage_declaration_for_control,
    validate_645_print_flags,
)
from .source import (
    GAUGING_CONTROLS,
    Dialect,
    ParsedDocument,
    RorbFormatError,
    SourceDocument,
    SourceSpan,
    Status,
    csv_fields,
    is_comment,
    parse_integer,
    parse_number,
    problem,
    raw_records,
    terminated,
)
from .storage import fixed_storage
from .writers import canonical_ids

_REACH_MODES = {
    "0": ReachMode.EXPLICIT_REACH_TYPES,
    "1": ReachMode.IMPLICIT_NATURAL,
    "2": ReachMode.IMPLICIT_UNLINED,
    "3": ReachMode.IMPLICIT_LINED,
    "4": ReachMode.IMPLICIT_DROWNED,
}


def _parse_reach(raw: str, line: int, identifier: str, mode: ReachMode) -> tuple[Reach, list[SourceSpan]]:
    operands = raw.split(",")
    reach_type = mode.homogeneous_type
    first = 1
    spans: list[SourceSpan] = []
    if reach_type is None:
        if len(operands) < 2:
            message = "Explicit reach is missing its type operand"
            raise problem(message, line)
        type_token = operands[1].strip()
        reach_type = ReachType(parse_integer(type_token, line, minimum=1, maximum=4))
        spans.append(SourceSpan(f"{identifier}_type", line, type_token))
        first += 1
    has_slope = reach_type in (ReachType.UNLINED, ReachType.LINED)
    end = first + 1 + has_slope
    if len(operands) <= end or parse_number(operands[end].strip(), line) != -99:
        message = "Reach needs type-dependent operands followed by -99"
        raise problem(message, line)
    length_token = operands[first].strip()
    spans.append(SourceSpan(identifier, line, length_token))
    slope = None
    if has_slope:
        slope_token = operands[first + 1].strip()
        slope = parse_number(slope_token, line)
        spans.append(SourceSpan(f"{identifier}_slope_percent", line, slope_token))
    label = ",".join(operands[end + 1 :]).strip()
    length = parse_number(length_token, line)
    if reach_type == ReachType.NATURAL and length < 0:
        message = "Natural reach length must be nonnegative"
        raise problem(message, line)
    try:
        reach = Reach(identifier, length, label, reach_type, slope)
    except ValueError as exc:
        raise problem(str(exc), line) from exc
    return reach, spans


def _translation_control(
    code: Literal[8, 18], records: list[tuple[int, str]], cursor: int
) -> tuple[ControlStep, SourceSpan, int]:
    """Read Table 5-2 items 4.1 and 4.2, including physical record continuations."""
    line, raw = records[cursor]
    fields = [(line, token.strip()) for token in raw.split(",", maxsplit=3)[1:]]
    while len(fields) < 2 or (len(fields) == 2 and not fields[-1][1]):
        if fields and not fields[-1][1]:
            fields.pop()
        cursor += 1
        if cursor >= len(records):
            message = "Translation requires an increment count and -99 terminator"
            raise problem(message, line)
        continuation_line, continuation = records[cursor]
        fields.extend((continuation_line, token.strip()) for token in continuation.split(",", maxsplit=2 - len(fields)))
    shift_line, shift_token = fields[0]
    sentinel_line, sentinel = fields[1]
    if parse_number(sentinel, sentinel_line) != -99:
        message = "Translation requires a -99 terminator"
        raise problem(message, sentinel_line)
    shift = parse_integer(
        shift_token, shift_line, minimum=-MAX_TRANSLATION_INCREMENTS, maximum=MAX_TRANSLATION_INCREMENTS
    )
    label = fields[2][1] if len(fields) > 2 else ""
    return (
        ControlStep(code, label=label, translation_increments=shift),
        SourceSpan("translation_increments", shift_line, shift_token),
        cursor,
    )


def _parse_channel_io_table(
    records: list[tuple[int, str]], count_index: int
) -> tuple[ChannelIOTable, int, tuple[SourceSpan, ...]]:
    count_line, raw_count = records[count_index]
    count = parse_integer(raw_count.split(",", maxsplit=1)[0].strip(), count_line, minimum=2, maximum=50_000)
    values, after, spans = terminated(records, count_index + 1, "channel_io_discharge_transfer")
    if len(values) != count * 2:
        message = "Channel I/O table must contain the declared number of discharge/transfer pairs"
        raise problem(message, count_line)
    try:
        table = ChannelIOTable(tuple(zip(values[::2], values[1::2], strict=True)))
    except ValueError as exc:
        raise problem(str(exc), count_line) from exc
    return table, after - 1, (SourceSpan("channel_io_pair_count", count_line, raw_count), *spans)


def _parse_channel_io_formula(
    operand: tuple[int, str], *, annotated: bool = False
) -> tuple[ChannelIOFormula, tuple[SourceSpan, ...]]:
    operand_line, operands = operand
    annotation = ()
    if annotated and len(parts := operands.split(",", maxsplit=5)) == 6:
        suffix = parts[-1].strip()
        if suffix != "I/O formula parameters: a,b,c,d ( ln D=a+c(Q-b)**d)":
            message = "Uncharacterised GE 6.52 transfer formula annotation"
            raise problem(message, operand_line, unsupported=True)
        operands = ",".join(parts[:5])
        annotation = (SourceSpan("channel_io_formula_annotation", operand_line, suffix),)
    fields = csv_fields(operands, operand_line)
    if len(fields) != 5 or parse_number(fields[4], operand_line) != -99:
        message = "Discharge-formula I/O needs four parameters followed by -99"
        raise problem(message, operand_line)
    values = tuple(parse_number(value, operand_line) for value in fields[:4])
    if min(values[0], values[2], values[3]) < 0:
        message = "Signed or singular channel I/O formula transfers are uncharacterised"
        raise problem(message, operand_line, unsupported=True)
    spans = tuple(SourceSpan("channel_io_formula", operand_line, token) for token in fields[:4])
    return ChannelIOFormula(*values), (*spans, *annotation)


def _parse_channel_io(
    code: Literal[9, 19],
    lines: tuple[str, ...],
    records: list[tuple[int, str]],
    cursor: int,
    *,
    annotated: bool = False,
) -> tuple[ControlStep, int, tuple[SourceSpan, ...]]:
    line, raw = records[cursor]
    parts = raw.split(",", maxsplit=6)
    if len(parts) < 5:
        message = "Code 9/19 expects definition, reach count, type and reuse ID"
        raise problem(message, line)
    definition, reaches, io_type, reuse = (
        parse_integer(token.strip(), line, minimum=-1_000_000) for token in parts[1:5]
    )
    if definition not in (0, 1, 2, 3) or reaches < -1 or io_type not in (-1, 0, 1):
        message = "Uncharacterised channel I/O definition, type or number of reaches"
        raise problem(message, line, unsupported=True)
    if annotated:
        _validate_annotated_transfer_control(code, records, cursor, definition, io_type, reaches, reuse, len(parts))
    try:
        return _parse_channel_io_definition(
            code, lines, records, cursor, (definition, io_type, reuse, reaches), parts, annotated=annotated
        )
    except ValueError as exc:
        if isinstance(exc, RorbFormatError):
            raise
        raise problem(str(exc), line) from exc


def _validate_annotated_transfer_control(
    code: int,
    records: list[tuple[int, str]],
    cursor: int,
    definition: int,
    direction: int,
    reaches: int,
    reuse: int,
    field_count: int,
) -> None:
    line = records[cursor][0]
    if (
        GRAPHICAL_TRANSFER_CODES.get((definition, direction, reaches)) != code
        or reuse
        or field_count != (5 if definition else 6)
    ):
        message = "Uncharacterised GE 6.52 computational transfer operands"
        raise problem(message, line, unsupported=True)
    if definition and tuple(location for location, _ in records[cursor + 1 : cursor + 3]) != (line + 1, line + 2):
        message = "GE 6.52 transfer location and formula must immediately follow its control"
        raise problem(message, line, unsupported=True)


def _parse_channel_io_definition(
    code: Literal[9, 19],
    lines: tuple[str, ...],
    records: list[tuple[int, str]],
    cursor: int,
    header: tuple[int, Literal[-1, 0, 1], int, int],
    parts: list[str],
    *,
    annotated: bool = False,
) -> tuple[ControlStep, int, tuple[SourceSpan, ...]]:
    definition, io_type, reuse, reaches = header
    line = records[cursor][0]
    if definition in (0, 2):
        if len(parts) < 6 or parse_number(parts[5].strip(), line) != -99:
            message = "Prescribed or reused channel I/O must terminate with -99"
            raise problem(message, line)
        label = parts[6].strip() if len(parts) == 7 else ""
        step = ControlStep(
            code,
            label=label,
            channel_io_type=io_type,
            channel_io_id=reuse,
            reuse_channel_io=definition == 2,
            channel_io_reaches=reaches,
        )
        return step, cursor, ()

    if len(parts) != 5 or cursor + 2 >= len(records):
        message = "Discharge-formula I/O requires a location line and a four-parameter record"
        raise problem(message, line)
    label = lines[line].strip()
    operand_index = cursor + 1 + int(records[cursor + 1][0] == line + 1)
    if definition == 3:
        table, last_index, table_spans = _parse_channel_io_table(records, operand_index)
        step = ControlStep(
            code,
            label=label,
            channel_io_type=io_type,
            channel_io_table=table,
            channel_io_id=reuse,
            channel_io_reaches=reaches,
        )
        return step, last_index, (SourceSpan("channel_io_location", line + 1, label), *table_spans)
    formula, formula_spans = _parse_channel_io_formula(records[operand_index], annotated=annotated)
    step = ControlStep(
        code,
        label=label,
        channel_io_type=io_type,
        channel_io_formula=formula,
        channel_io_id=reuse,
        channel_io_reaches=reaches,
    )
    return step, operand_index, (SourceSpan("channel_io_location", line + 1, label), *formula_spans)


def parse_catg(data: bytes) -> ParsedDocument[CatchmentModel]:  # noqa: C901 -- ordered control vector states
    """Read characterised graphical CATG and its ordered ordinary-reach computation vector."""
    source = SourceDocument.from_bytes(data)
    lines = source.lines
    if not lines:
        message = "Empty RORB_GE catchment"
        raise problem(message)
    empty_header = tuple(line.strip() for line in lines[1:3]) == ("C RORB_GE 002", "C END RORB_GE")
    end, graphics = (2, lines[:3]) if empty_header else parse_graphical_header(lines)
    graphical_645 = any(line.strip() == "C RORB_GE 6.45" for line in graphics)
    ge649 = any(line.strip() == "C RORB_GE 6.49" for line in graphics)
    graphical_652 = any(line.strip() == "C RORB_GE 6.52" for line in graphics)
    background_645 = graphical_645 and has_background_645(graphics)
    reference_652 = graphical_652 and background_652_reference(graphics)
    annotated_graphics = graphical_652 or background_645 or ge649
    graphical_storage = parse_graphical_storage(graphics) if graphical_652 else ()
    unbound_storages = list(graphical_storage)
    storage_bindings: dict[str, GraphicalStorage] = {}
    transfers = graphical_transfers(graphics) if graphical_652 else ()
    if transfers and graphical_storage:
        message = "Combined GE 6.52 graphical storage and transfers are uncharacterised"
        raise problem(message, unsupported=True)
    records = raw_records(lines, end + 1)
    if not records:
        message = "Missing RORB_GE computation records"
        raise problem(message)
    header_line, header = records[0]
    flag = header.split(",", maxsplit=1)[0].strip()
    translated_link = (
        flag == "0"
        and ((graphical_645 and not background_645) or (graphical_652 and not reference_652))
        and not graphical_storage
        and not transfers
        and len(records) > 2
        and records[2][1].partition(",")[0].strip() in ("8", "18")
    )
    graphical_spans, multiple_graphical_prints = (
        validate_645_print_flags(graphics) if graphical_645 and not (background_645 or translated_link) else ((), False)
    )
    if graphical_652 and flag != "1" and not translated_link:
        message = "RORB_GE 6.52 recognised but unqualified outside the implicit natural reach mode"
        status: Status = "unsupported"
        code = "ge_652_unqualified"
        raise RorbFormatError(status, code, message, records[0][0])
    reach_mode = _REACH_MODES.get(flag)
    if reach_mode is None or ((background_645 or ge649) and reach_mode != ReachMode.IMPLICIT_NATURAL):
        message = "Unsupported reach mode for the declared graphical dialect"
        raise problem(message, header_line, unsupported=True)
    implicit_645_prints = (
        graphical_645
        and multiple_graphical_prints
        and reach_mode == ReachMode.IMPLICIT_NATURAL
        and len(records) > 1
        and ANNOTATED_REACH_LABEL.search(records[1][1]) is not None
    )
    annotated_graphics = annotated_graphics or implicit_645_prints
    ordinary_codes = (1, 2, 3, 4, 5, 7) if reference_652 or implicit_645_prints else (1, 2, 3, 4, 5, 7, 8, 18)
    if reach_mode != ReachMode.IMPLICIT_NATURAL or annotated_graphics:
        allowed_codes = ordinary_codes
    elif graphical_645:
        allowed_codes = (1, 3, 4, 5, 7, 8, 9, 11, 18, 19)
    else:
        allowed_codes = (1, 2, 3, 4, 5, 7, 8, 9, 11, 12, 14, 15, 18, 19)
    if empty_header and 9 not in allowed_codes:
        allowed_codes = (*allowed_codes, 9)
    if not graphical_645 and not graphical_652:
        allowed_codes = (*allowed_codes, 6, 16)
        if reach_mode != ReachMode.IMPLICIT_NATURAL:
            allowed_codes = (*allowed_codes, *(code for code in (9, 19) if code not in allowed_codes))
    if not graphical_645 and not graphical_652:
        allowed_codes = (*allowed_codes, "7.2")
        if reach_mode == ReachMode.IMPLICIT_NATURAL or (
            reach_mode == ReachMode.EXPLICIT_REACH_TYPES
            and sum(raw.partition(",")[0].strip() == "7.1" for _, raw in records) == 3
        ):
            allowed_codes = (*allowed_codes, "7.1")
    elif background_645:
        allowed_codes = (*allowed_codes, "7.1", "7.2")
    elif reference_652:
        allowed_codes = (*allowed_codes, "7.1")
    elif graphical_652:
        allowed_codes = (*allowed_codes, "7.1", "7.2")
    if ge649:
        allowed_codes = (1, 3, 4, 5, 7, "7.2")
    if graphical_storage:
        allowed_codes = (1, 2, 3, 4, 5, 6, 7, 16, "7.2")
    if transfers:
        allowed_codes = (1, 2, 3, 4, 5, 7, 9, 19)
    controls: list[ControlStep] = []
    reaches: list[Reach] = []
    names: list[str] = []
    prints: list[PrintLocation] = []
    storages: list[Storage] = []
    spans = [SourceSpan("reach_mode", header_line, flag)] if reach_mode != ReachMode.IMPLICIT_NATURAL else []
    end_index: int | None = None
    cursor = 1
    while cursor < len(records):
        line_no, raw = records[cursor]
        code_token = raw.split(",", maxsplit=1)[0].strip()
        code = code_token if code_token in GAUGING_CONTROLS else parse_integer(code_token, line_no, minimum=0)
        if code == 0:
            if raw != "0":
                message = "The terminating zero control must be a complete record"
                raise problem(message, line_no)
            end_index = cursor + 1
            break
        if code == 11 and (graphical_645 or cursor != 1):
            message = "Code 11 is characterised only as the first implicit natural source control"
            raise problem(message, line_no, unsupported=True)
        if code not in allowed_codes:
            message = f"Uncharacterised numerical control code {code}"
            raise problem(message, line_no, unsupported=True)
        if code in (8, 18):
            translation, shift_span, cursor = _translation_control(code, records, cursor)
            controls.append(translation)
            spans.append(shift_span)
        elif code in (1, 2, 5, 11, 12, 15):
            reach_id = f"reach_{len(reaches) + 1}"
            reach, reach_spans = _parse_reach(raw, line_no, reach_id, reach_mode)
            label = reach.label
            reaches.append(reach)
            spans.extend(reach_spans)
            if code in (1, 2, 11, 12):
                area_id = f"area_{len(names) + 1}"
                match = AREA_NAME.search(label)
                name = match[1] if match is not None else ""
                names.append(name.removesuffix(",") if annotated_graphics else name)
                controls.append(ControlStep(cast("ControlCode", code), area_id, reach_id, None, label))
            else:
                controls.append(ControlStep(cast("ControlCode", code), None, reach_id, None, label))
        elif code in (9, 19):
            step, cursor, io_spans = _parse_channel_io(code, lines, records, cursor, annotated=bool(transfers))
            controls.append(step)
            spans.extend(io_spans)
        elif code in (6, 16):
            identifier = f"storage_{len(storages) + 1}"
            declaration = (
                storage_declaration_for_control(unbound_storages, records, cursor, code) if graphical_storage else None
            )
            storage, stop, storage_spans = fixed_storage(records, cursor, identifier, graphical=bool(graphical_storage))
            if declaration is not None:
                check_graphical_storage(declaration, storage, records[cursor + 2][0])
                storage_bindings[identifier] = declaration
            storages.append(storage)
            spans.extend(storage_spans)
            controls.append(ControlStep(code, label=raw.partition(",")[2].strip(), storage_id=identifier))
            cursor = stop - 1
        else:
            parts = [part.strip() for part in raw.split(",", maxsplit=3)]
            if len(parts) > 2:
                message = "Stack/print controls accept no numeric operands"
                raise problem(message, line_no)
            label = parts[1] if len(parts) == 2 else ""
            if code == "7.1":
                # The observation supplies the station name in STM item 9.4.
                print_id = f"print_{len(prints) + 1}"
                prints.append(PrintLocation(print_id))
                controls.append(ControlStep("7.1", print_id=print_id, label=label))
            elif code in (7, "7.2"):
                # Item 3.1 is the NEXT PHYSICAL record, not the text
                # following a comma on the control line.
                if line_no >= len(lines):
                    message = "Code 7 is missing its physical print-location record"
                    raise problem(message, line_no)
                physical_label = lines[line_no]
                if code == "7.2" and (
                    not physical_label.strip()
                    or len(physical_label.strip()) > 28
                    or NUMBER.fullmatch(physical_label.split(",", maxsplit=1)[0].strip()) is not None
                ):
                    message = "Code 7.2 requires the dummy station name on the following record"
                    raise problem(message, line_no + 1)
                if physical_label.strip() == "0":
                    message = "Code 7 requires a location record distinct from the zero control terminator"
                    raise problem(message, line_no + 1)
                if physical_label.strip():
                    if is_comment(physical_label) and not (ge649 and code == 7):
                        message = "Comment-prefixed print locations are not characterised"
                        raise problem(message, line_no + 1, unsupported=True)
                    if not is_comment(physical_label):
                        if cursor + 1 >= len(records) or records[cursor + 1][0] != line_no + 1:
                            message = "Code 7 print location must immediately follow its control"
                            raise problem(message, line_no + 1)
                        cursor += 1
                    native_location = physical_label.strip()
                else:
                    native_location = ""
                print_id = f"print_{len(prints) + 1}"
                prints.append(PrintLocation(print_id, native_location))
                # Inline annotation and the physical native record are distinct.
                controls.append(ControlStep(code, None, None, print_id, label))
                spans.append(SourceSpan("print_location", line_no + 1, physical_label))
            else:
                controls.append(ControlStep(cast("ControlCode", code), None, None, None, label))
        spans.append(SourceSpan("control", line_no, code_token))
        cursor += 1
    # An inserted 8/18 shift in an ordinary GE 6.45 vector leaves every
    # graphical reach routed. Only a replacement removes a route.
    if translated_link and graphical_645 and len(reaches) == len(graphic_entity_rows(graphics, "#REACHES", columns=11)):
        graphical_spans, multiple_graphical_prints = validate_645_print_flags(graphics)
        translated_link = False
    if unbound_storages:
        message = "Graphical storage declaration has no remaining computational storage control"
        raise problem(message, unbound_storages[0].line, unsupported=True)
    if end_index is None:
        message = "Missing zero control vector terminator"
        raise problem(message)
    if controls and controls[0].code == 11 and len(prints) != 1:
        message = "Code 11 with multiple or missing ordinary prints is not characterised"
        raise problem(message, unsupported=True)
    if (
        empty_header
        and controls
        and controls[0].requires_prescribed_hydrograph
        and not names
        and end_index == len(records)
    ):
        try:
            model = CatchmentModel(
                lines[0].strip(),
                (),
                tuple(reaches),
                tuple(controls),
                tuple(prints),
                tuple(storages),
                reach_mode=reach_mode,
            )
        except ValueError as exc:
            raise problem(str(exc)) from exc
        return ParsedDocument("rorb_ge_002", source, model, tuple(spans))
    if empty_header:
        message = "The empty GE 002 header is supported only for prescribed channel or fixed storage"
        raise problem(message, unsupported=True)
    areas, next_index, area_spans = terminated(records, end_index, "subarea_area_km2")
    spans.extend(area_spans)
    if next_index >= len(records):
        message = "Missing explicit impervious-data sentinel"
        raise problem(message)
    impervious_line, impervious = records[next_index]
    flag = csv_fields(impervious, impervious_line)
    zero_impervious_table = background_645 and flag == ["1"]
    editor_layout = (
        ge652_editor_print_layout(controls, prints)
        if graphical_652 and not reference_652 and not graphical_storage
        else None
    )
    source_fi = editor_layout == "dummy" and flag == ["1"]
    if (
        annotated_graphics
        and not (zero_impervious_table or source_fi)
        and (len(flag) not in (2, 3) or (len(flag) == 3 and flag[2] != "No impervious areas in system"))
    ):
        message = "Annotated graphical impervious sentinel is uncharacterised"
        raise problem(message, impervious_line, unsupported=True)
    if (
        zero_impervious_table
        or source_fi
        or (
            reach_mode == ReachMode.EXPLICIT_REACH_TYPES
            and len(flag) == 1
            and parse_number(flag[0], impervious_line) == 1
        )
    ):
        fractions, after_fractions, fraction_spans = terminated(records, next_index + 1, "impervious_fraction")
        if len(fractions) != len(areas) or any(value > 1 for value in fractions):
            message = "Impervious fraction table must have one value in [0,1] for every original source"
            raise problem(message, impervious_line)
        if zero_impervious_table and any(fractions):
            message = "The annotated GE 6.45 impervious table requires zero for every source"
            raise problem(message, impervious_line, unsupported=True)
        spans.extend(fraction_spans)
        final_index = after_fractions
    else:
        if len(flag) < 2 or parse_number(flag[1], impervious_line) != -99:
            message = "Expected zero impervious flag followed by -99"
            raise problem(message, impervious_line)
        if parse_number(flag[0], impervious_line) != 0:
            message = "Uncharacterised impervious table flag"
            raise problem(message, impervious_line, unsupported=True)
        fractions = (Decimal(0),) * len(areas)
        final_index = next_index + 1
    if final_index != len(records):
        message = "Trailing catchment data after impervious sentinel"
        raise problem(message, records[final_index][0])
    if len(areas) != len(names):
        message = f"Subarea count {len(areas)} differs from source controls {len(names)}"
        raise problem(message)
    gauging = (
        annotated_graphics
        and not (ge649 or graphical_storage)
        and annotated_gauging_layout(
            controls, background_645=background_645, reference_652=reference_652, editor_layout=editor_layout
        )
    )
    translation_645 = (
        background_645
        and not zero_impervious_table
        and not gauging
        and [step.code for step in controls if step.code in (8, 18)] == [8]
    )
    if ge649 and (not controls or controls[-1].code != "7.2" or sum(step.code == "7.2" for step in controls) != 2):
        message = "GE 6.49 requires one intermediate and one terminal dummy gauge"
        raise problem(message, unsupported=True)
    node_binding = (
        annotated_graphical_nodes(
            graphics,
            background_645=background_645 or implicit_645_prints,
            reference_652=reference_652,
            storage=bool(graphical_storage),
            blank_storage_outlet=any(item.native_width for item in graphical_storage),
            translation_645=translation_645,
            ge649=ge649,
            gauging=gauging,
            transfers=bool(transfers),
            editor_layout=editor_layout,
            source_fi=source_fi,
        )
        if annotated_graphics and not (zero_impervious_table or translated_link)
        else None
    )
    unprinted_outlet = node_binding[2] if node_binding is not None and node_binding[2] not in node_binding[1] else None
    try:
        model = CatchmentModel(
            lines[0].strip(),
            tuple(
                SubArea(f"area_{index + 1}", area, names[index], fractions[index]) for index, area in enumerate(areas)
            ),
            tuple(reaches),
            tuple(controls),
            tuple(prints),
            tuple(storages),
            reach_mode=reach_mode,
            unprinted_outlet_node=unprinted_outlet,
        )
    except ValueError as exc:
        raise problem(str(exc)) from exc
    if translated_link:
        graphical_spans = bind_mixed_translated_link(graphics, model, native=graphical_652)
    elif node_binding is not None:
        graphical_spans = bind_annotated_graphics(
            graphics,
            model,
            node_binding,
            background_645=background_645,
            reference_652=reference_652,
            storages=storage_bindings or None,
            transfers=transfers,
            allow_zero_terminal=implicit_645_prints,
            translation_645=translation_645 or (gauging and background_645),
            ge649=ge649,
            source_fi=source_fi,
        )
        flag_fields = {span.field for span in graphical_spans}
        model = replace(
            model,
            raw_excess_subarea_ids=tuple(
                area.identifier for area in model.subareas if f"{area.identifier}_raw_excess_flag" in flag_fields
            ),
        )
        if unprinted_outlet is not None:
            line, tokens = node_binding[0][unprinted_outlet]
            graphical_spans = (*graphical_spans, SourceSpan("physical_outlet_node_id", line, tokens[1]))
    elif zero_impervious_table:
        graphical_spans, multiple_graphical_prints = validate_645_print_flags(graphics)
        if not multiple_graphical_prints or len(model.print_locations) != 2:
            message = "The explicit zero impervious table profile requires two ordinary prints"
            raise problem(message, impervious_line, unsupported=True)
        graphical_spans = (*graphical_spans, *bind_645_multiple_prints(graphics, model, bind_source_areas=True))
    elif graphical_645 and (multiple_graphical_prints or len(model.print_locations) > 1):
        graphical_spans = (*graphical_spans, *bind_645_multiple_prints(graphics, model))
    dialect: Dialect
    if graphical_652:
        dialect = "rorb_ge_652"
    elif ge649:
        dialect = "rorb_ge_649"
    elif background_645:
        dialect = "rorb_ge_645_ff"
    else:
        dialect = "rorb_ge_645" if graphical_645 else "rorb_ge_002"
    return ParsedDocument(dialect, source, model, (*graphical_spans, *spans), graphics)


class CatgWriterLossError(ValueError):
    """The PyRomb representation would not round-trip all typed CATG semantics."""


# The writer's public ordered-record API is deliberately loaded only on export.
# Ordinary source parsing and routing do not load the private vendored writer.
_GraphNode = tuple[int, str, float, float, int, bool, bool, Decimal, Decimal]
_GraphReach = tuple[int, str, int, int, float, float, Decimal]


def _check_catg_renderability(model: CatchmentModel) -> None:
    """Refuse exports that the pinned writer cannot preserve."""
    if any(step.code in GAUGING_CONTROLS for step in model.controls):
        message = "Edited fractional gauging CATG export is unsupported; use the unchanged original bytes"
        raise CatgWriterLossError(message)
    if model.unprinted_outlet_node is not None:
        message = "Edited intermediate-only CATG export is unsupported; preserve the unchanged original bytes"
        raise CatgWriterLossError(message)
    if any(step.code in (9, 19) for step in model.controls):
        message = "Edited channel I/O CATG export is unsupported by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)
    if any(step.code in (11, 12, 14, 15) for step in model.controls):
        message = "Edited CATG export for code-11 or extended routing diagnostics is unsupported by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)
    if model.raw_excess_subarea_ids:
        message = "Edited raw rainfall-excess selections cannot be written by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)
    if any(step.code in (8, 18) for step in model.controls):
        message = "Edited translation CATG export is unsupported by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)
    if any(reach.reach_type != ReachType.NATURAL for reach in model.reaches):
        message = "Edited extended-reach CATG export is unsupported by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)
    if model.storages:
        message = "Edited storage CATG export is unsupported by the pinned PyRomb renderer"
        raise CatgWriterLossError(message)


def render_catg_with_graphics(
    model: CatchmentModel,
    *,
    node_records: tuple[_GraphNode, ...] = (),
    reach_records: tuple[_GraphReach, ...] = (),
) -> bytes:
    """Adapt validated ordered model records to the pinned PyRomb renderer."""
    model.__post_init__()
    _check_catg_renderability(model)
    canonical_ids(model)
    try:
        writer = importlib.import_module("pyrorb._vendor.pyromb.models.rorb")
    except ImportError as exc:
        message = "The bundled PyRomb CATG writer is missing; reinstall a complete PyRORB distribution"
        raise ValueError(message) from exc
    control_factory = cast("Callable[[int, Decimal | None, str, str], object]", writer.OrderedControl)
    node_factory = cast("Callable[..., object]", writer.OrderedNode)
    reach_factory = cast("Callable[..., object]", writer.OrderedReach)
    render = cast("Callable[..., str]", writer.render_ordered_catg)
    reaches = {reach.identifier: reach.length_km for reach in model.reaches}
    locations = {point.identifier: point.label for point in model.print_locations}
    ordered = tuple(
        control_factory(
            int(step.code),
            reaches[step.reach_id] if step.reach_id is not None else None,
            step.label,
            locations[step.print_id] if step.print_id is not None else "",
        )
        for step in model.controls
    )
    nodes = tuple(node_factory(*record) for record in node_records)
    graphics_reaches = tuple(reach_factory(*record) for record in reach_records)
    output = render(
        model.title,
        ordered,
        tuple(area.area_km2 for area in model.subareas),
        tuple(area.impervious_fraction for area in model.subareas),
        explicit_reach_types=model.reach_mode == "explicit_reach_types",
        nodes=nodes,
        reaches=graphics_reaches,
    ).encode("utf-8")
    try:
        restored = parse_catg(output).model
    except RorbFormatError as exc:
        message = f"PyRomb CATG cannot be reparsed as a supported model ({exc.status}): {exc}"
        raise ValueError(message) from exc
    if restored != model:
        message = "PyRomb CATG export would lose source order, labels, physical lengths or output intent"
        raise CatgWriterLossError(message)
    return output


def _edited_lengths(original: CatchmentModel, target: CatchmentModel) -> dict[str, Decimal]:
    """Require identical topology, operands, labels, station and output selections."""
    if len(original.reaches) != len(target.reaches):
        message = "Source edits cannot change the reach count"
        raise CatgWriterLossError(message)
    lengths: dict[str, Decimal] = {}
    for old, new in zip(original.reaches, target.reaches, strict=True):
        if old != replace(new, length_km=old.length_km):
            message = "Source edits cannot change reach identities, order, types, labels or slopes"
            raise CatgWriterLossError(message)
        if old.length_km != new.length_km:
            lengths[old.identifier] = new.length_km
    if replace(target, reaches=original.reaches, title=original.title) != original:
        message = "Only title and physical reach length edits are supported with a CATG source"
        raise CatgWriterLossError(message)
    return lengths


def _computational_length_edits(source: ParsedDocument[CatchmentModel], lengths: dict[str, Decimal]) -> dict[int, str]:
    column = 2 if source.model.reach_mode == ReachMode.EXPLICIT_REACH_TYPES else 1
    edits: dict[int, str] = {}
    for span in source.source_map:
        if span.field not in lengths:
            continue
        fields = source.source.lines[span.line - 1].split(",")
        if span.line in edits or fields[column].strip() != span.source_text:
            message = "Ambiguous CATG reach length source location"
            raise CatgWriterLossError(message)
        fields[column] = fields[column].replace(span.source_text, str(lengths[span.field]), 1)
        edits[span.line] = ",".join(fields)
    if len(edits) != len(lengths):
        message = "Missing or repeated CATG reach length source location"
        raise CatgWriterLossError(message)
    return edits


def _patch_source(source: SourceDocument, edits: dict[int, str]) -> bytes:
    """Preserve any BOM and each individual line terminator, including a missing final one."""
    encoding = "utf-8" if source.encoding == "utf-8-sig" else source.encoding
    lines = source.data.decode(source.encoding).splitlines(keepends=True)
    for number, replacement in edits.items():
        index = number - 1
        lines[index] = replacement + lines[index][len(source.lines[index]) :]
    prefix = b"\xef\xbb\xbf" if source.data.startswith(b"\xef\xbb\xbf") and encoding == "utf-8" else b""
    return prefix + "".join(lines).encode(encoding)


def _source_catg(model: CatchmentModel, source: ParsedDocument[CatchmentModel]) -> bytes:
    if parse_catg(source.source.data) != source:
        message = "CATG source model or bindings disagree with the original bytes"
        raise CatgWriterLossError(message)
    lengths = _edited_lengths(source.model, model)
    edits = _computational_length_edits(source, lengths)
    if model.title != source.model.title:
        if (
            not model.title.isascii()
            or not model.title.isprintable()
            or len(model.title) > 80
            or model.title.startswith(("#", "C #", "RORB_GE", "END RORB_GE", "C RORB_GE", "C END RORB_GE"))
        ):
            message = "Edited CATG title must be printable ASCII, at most 80 characters and not a reserved header"
            raise CatgWriterLossError(message)
        edits[1] = source.source.lines[0].replace(source.model.title, model.title, 1)
    if not edits:
        return source.source.data
    graphics = graphical_length_edits(source, lengths) if lengths else {}
    output = _patch_source(source.source, edits | graphics)
    restored = parse_catg(output)
    if restored.model != model or restored.dialect != source.dialect:
        message = "CATG source edit changed the model or source dialect"
        raise CatgWriterLossError(message)
    before = tuple(span for span in source.source_map if span.field not in lengths)
    after = tuple(span for span in restored.source_map if span.field not in lengths)
    if before != after or (lengths and graphical_length_edits(restored, lengths) != graphics):
        message = "CATG edit would change graphical or computational bindings"
        raise CatgWriterLossError(message)
    return output


def serialize_catg(model: CatchmentModel, *, source: ParsedDocument[CatchmentModel] | None = None) -> bytes:
    """Write a canonical model with PyRomb or edit a verified parse_catg source.

    Supply source for edits limited to title and physical reach lengths. This
    preserves the original drawing, comments, stations and output selections.
    Without source, explicit GE 6.45 needs serialize_catg_with_drawing().
    """
    if source is None:
        return render_catg_with_graphics(model)
    try:
        return _source_catg(model, source)
    except CatgWriterLossError:
        raise
    except ValueError as exc:
        message = f"Cannot safely edit CATG source: {exc}"
        raise CatgWriterLossError(message) from exc
