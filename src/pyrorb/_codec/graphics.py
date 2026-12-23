"""RORB_GE drawing records and their bindings to computational controls."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from typing import Literal

from ..rorb_documents import decimal_number
from ..rorb_model import (
    MAX_FIXED_OUTLETS,
    CatchmentModel,
    ChannelIOFormula,
    ControlStep,
    FractionalControlCode,
    FreeWeir,
    PipeOutlet,
    PrintLocation,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    SubArea,
)
from ..rorb_readers.reader_types import NUMBER
from .source import (
    RorbFormatError,
    SourceSpan,
    is_comment,
    parse_integer,
    parse_number,
    problem,
    storage_fields,
)
from .storage import free_weirs, read_pipe_group

AREA_NAME = re.compile(r"Sub-area\s+(\S+)", re.IGNORECASE)
_GRAPHICAL_SECTIONS = (
    "#FILE COMMENTS",
    "#SUB-AREA AREA COMMENTS",
    "#IMPERVIOUS FRACTION COMMENTS",
    "#BACKGROUND IMAGE",
    "#NODES",
    "#REACHES",
    "#STORAGES",
    "#INFLOW/OUTFLOW",
)


def _validate_graphical_sections(header: tuple[str, ...], version: str) -> None:
    """Validate the shared counted graphical sections, without numerical inference."""
    markers = tuple(line.strip()[2:] for line in header if line.strip().startswith("C #"))
    if markers != _GRAPHICAL_SECTIONS:
        message = f"Unknown, reordered, missing or repeated RORB_GE {version} graphical section"
        raise problem(message, unsupported=True)
    for section, following in pairwise(_GRAPHICAL_SECTIONS[:4]):
        indices = [index for index, line in enumerate(header) if line.strip() == f"C {section}"]
        if len(indices) != 1 or indices[0] + 1 >= len(header):
            message = f"Missing graphical {section} count"
            raise problem(message)
        location = indices[0] + 1
        record = header[location].strip()
        if not record.startswith("C "):
            message = f"Malformed graphical {section} count"
            raise problem(message, location + 1)
        count = parse_integer(record[2:].strip(), location + 1, maximum=100_000)
        if version == "6.49" and section != "#IMPERVIOUS FRACTION COMMENTS":
            end = next(i for i, line in enumerate(header) if line.strip() == f"C {following}")
            payload = [line for line in header[location + 1 : end] if line.strip() not in ("C", "")]
            if len(payload) != count or not all(is_comment(line) for line in payload):
                message = f"Graphical {section} count does not match its comment records"
                raise problem(message, location + 1, unsupported=True)
        elif count:
            message = f"Graphical {section} content is not characterised"
            raise problem(message, location + 1, unsupported=True)
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    # GE 6.45 F F and GE 6.52 T T have separate bounded annotated profiles.
    # A characterised image reference is retained as text, never opened.
    pattern = r"C\s+[TF]\s+F" if version == "6.45" else r"C\s+T\s+F"
    record = header[index + 1].strip() if index + 1 < len(header) else ""
    reference_652 = version == "6.52" and bool(record) and background_652_reference(header)
    if not reference_652 and re.fullmatch(pattern, record) is None:
        message = f"Uncharacterised RORB_GE {version} background-image flags"
        raise problem(message, index + 2, unsupported=True)
    next_section = next((i for i in range(index + 2, len(header)) if header[i].strip().startswith("C #")), len(header))
    if any(line.strip() not in ("", "C") for line in header[index + 2 : next_section]):
        message = "Background-image asset payload is not characterised"
        raise problem(message, index + 3, unsupported=True)


def parse_graphical_header(lines: tuple[str, ...]) -> tuple[int, tuple[str, ...]]:
    """Validate known graphical sections, never infer computational order from nodes."""
    versions = [
        (index, line.strip())
        for index, line in enumerate(lines)
        if re.fullmatch(r"C RORB_GE \d+(?:\.\d+)?", line.strip())
    ]
    boundaries = [index for index, line in enumerate(lines) if line.strip() == "C END RORB_GE"]
    if len(versions) != 1 or versions[0][1] not in (
        "C RORB_GE 002",
        "C RORB_GE 6.45",
        "C RORB_GE 6.49",
        "C RORB_GE 6.52",
    ):
        message = "Only bounded RORB_GE 002, 6.45, 6.49 and 6.52 graphical headers are characterised"
        raise problem(message, unsupported=True)
    if len(boundaries) != 1 or versions[0][0] >= boundaries[0]:
        message = "Missing or repeated RORB_GE completion marker"
        raise problem(message)
    end = boundaries[0]
    header = lines[: end + 1]
    version = versions[0][1].split()[-1]
    if version != "002":
        _validate_graphical_sections(header, version)
    for section in ("#NODES", "#REACHES", "#STORAGES", "#INFLOW/OUTFLOW"):
        markers = [index for index, line in enumerate(header) if line.strip() == f"C {section}"]
        if len(markers) != 1 or markers[0] + 1 >= len(header):
            message = f"Missing or repeated graphical {section} section"
            raise problem(message)
        count_line = header[markers[0] + 1].strip()
        if not count_line.startswith("C "):
            message = f"Malformed graphical {section} count"
            raise problem(message, markers[0] + 2)
        count = parse_integer(count_line[2:].strip(), markers[0] + 2, maximum=100_000)
        if count > 0 and (
            (section == "#INFLOW/OUTFLOW" and (version != "6.52" or background_652_reference(header)))
            or (section == "#STORAGES" and version != "6.52")
        ):
            message = f"Graphical {section} feature is not characterised"
            raise problem(message, markers[0] + 2, unsupported=True)
    if version in ("6.49", "6.52") or (version == "6.45" and has_background_645(header)):
        _validate_empty_graphical_sections(header, version)
    return end, header


def has_background_645(header: tuple[str, ...]) -> bool:
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    return header[index + 1].split() == ["C", "F", "F"]


def background_652_reference(header: tuple[str, ...]) -> bool:
    """Recognise the observed single-record Windows WMF reference without resolving it."""
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    pattern = r'C\s+T\s+T\s+[A-Za-z]:\\[^<>\x00-\x1f:"|?*]+\.wmf'
    return re.fullmatch(pattern, header[index + 1].strip()) is not None


def _validate_empty_graphical_sections(header: tuple[str, ...], version: str) -> None:
    """A zero declared count cannot hide an additional graphical payload."""
    if any(line.strip() and not is_comment(line) for line in header[1:]):
        message = f"GE {version} graphical envelope must contain only comment records"
        raise problem(message, unsupported=True)
    markers = [(index, line.strip()[2:]) for index, line in enumerate(header) if line.strip().startswith("C #")]
    empty = {*_GRAPHICAL_SECTIONS[:3], "#STORAGES", "#INFLOW/OUTFLOW"}
    if version == "6.49":
        empty.difference_update(_GRAPHICAL_SECTIONS[:2])
    for index, (start, section) in enumerate(markers):
        if section not in empty:
            continue
        if (
            section in ("#STORAGES", "#INFLOW/OUTFLOW")
            and version == "6.52"
            and parse_integer(header[start + 1].split()[1], start + 2)
        ):
            continue
        stop = markers[index + 1][0] if index + 1 < len(markers) else len(header) - 1
        if any(line.strip() not in ("", "C") for line in header[start + 2 : stop]):
            message = f"Uncharacterised GE {version} payload in empty {section} section"
            raise problem(message, start + 3, unsupported=True)


_GRAPHICAL_TRANSFER_COLUMNS = (1, 8, 29, 35, 41, 44, 47, 53, 56, 65, 80, 95, 110, 125, 131, 134, 137)
GRAPHICAL_TRANSFER_CODES = {(0, 1, 0): 19, (0, 0, 0): 19, (1, 0, 2): 19, (1, 1, 2): 9}


@dataclass(frozen=True, slots=True)
class GraphicalTransfer:
    line: int
    ordinal: str
    label: str
    upstream: int
    downstream: int
    print_flag: str
    direction: int
    count: int
    code: int
    formula: ChannelIOFormula | None
    coordinates: tuple[Decimal, Decimal]
    axes: tuple[tuple[int, str], tuple[int, str]]

    @property
    def node(self) -> int:
        return self.upstream or self.downstream


def _transfer_axis(row: tuple[int, str]) -> tuple[Decimal, Decimal, Decimal]:
    line, raw = row
    if len(raw) != 47 or not raw.startswith("C "):
        message = "GE 6.52 transfer axis requires three drawing coordinates"
        raise problem(message, line, unsupported=True)
    return parse_number(raw[2:17], line), parse_number(raw[17:32], line), parse_number(raw[32:47], line)


def _graphical_transfer(rows: list[tuple[int, str]], ordinal: int) -> GraphicalTransfer:
    (line, header), x_axis, y_axis = rows
    if len(header) != _GRAPHICAL_TRANSFER_COLUMNS[-1] or not header.startswith("C "):
        message = "Uncharacterised GE 6.52 graphical transfer header width"
        raise problem(message, line, unsupported=True)
    fields = [header[start:stop].strip() for start, stop in pairwise(_GRAPHICAL_TRANSFER_COLUMNS)]
    identity, label = fields[:2]
    upstream, downstream, printed, definition, count, direction, reuse = (
        parse_integer(token, line) for token in fields[2:9]
    )
    formula_fields = tuple(parse_number(token, line) for token in fields[9:13])
    code = GRAPHICAL_TRANSFER_CODES.get((definition, direction, count))
    point_order = (upstream, downstream) if direction else (downstream, upstream)
    if (
        identity != str(ordinal)
        or not label
        or code is None
        or point_order[0] != 0
        or point_order[1] == 0
        or printed != (code == 19)
        or reuse
        or any(parse_integer(value, line) for value in fields[13:])
        or (definition == 0 and any(formula_fields))
        or min(formula_fields[0], formula_fields[2], formula_fields[3]) < 0
    ):
        message = "Uncharacterised GE 6.52 graphical transfer declaration, endpoint or diagnostic flag"
        raise problem(message, line, unsupported=True)
    internal = 2 if direction else 0
    coordinates = _transfer_axis(x_axis)[internal], _transfer_axis(y_axis)[internal]
    return GraphicalTransfer(
        line,
        identity,
        label,
        upstream,
        downstream,
        fields[4],
        direction,
        count,
        code,
        ChannelIOFormula(*formula_fields) if definition else None,
        coordinates,
        (x_axis, y_axis),
    )


def graphical_transfers(header: tuple[str, ...]) -> tuple[GraphicalTransfer, ...]:
    marker = next(i for i, line in enumerate(header) if line.strip() == "C #INFLOW/OUTFLOW")
    count = parse_integer(header[marker + 1].split()[1], marker + 2)
    if not count:
        return ()
    rows = [
        (i + 1, raw.rstrip())
        for i, raw in enumerate(header[marker + 2 : -1], marker + 2)
        if raw.strip() not in ("", "C")
    ]
    if count not in (1, 2) or len(rows) != count * 3:
        message = "For the GE 6.52 #INFLOW/OUTFLOW feature, the transfer count must match one or two three-record declarations"
        raise problem(message, marker + 2, unsupported=True)
    return tuple(_graphical_transfer(rows[i * 3 : i * 3 + 3], i + 1) for i in range(count))


@dataclass(frozen=True, slots=True)
class GraphicalStorage:
    line: int
    identifier: str
    name: str
    inlet_id: str
    outlet_id: str
    flag: int
    initial: Decimal
    code: Literal[6, 16]
    native_width: bool
    continuation: tuple[SourceSpan, ...]
    relationships: _GraphicalStorageRelations

    @property
    def inlet(self) -> int:
        return int(decimal_number(self.inlet_id))

    @property
    def outlet(self) -> int:
        return int(decimal_number(self.outlet_id))


@dataclass(frozen=True, slots=True)
class _GraphicalStorageRelations:
    weirs: tuple[FreeWeir, ...]
    pipes: tuple[PipeOutlet, ...]
    ks_ms: tuple[Decimal, Decimal] | None
    discharge_pairs: tuple[tuple[Decimal, Decimal], ...]
    elevation: StorageElevationTable | StorageElevationFormula | None


def parse_graphical_storage(header: tuple[str, ...]) -> tuple[GraphicalStorage, ...]:
    marker = next(i for i, row in enumerate(header) if row.strip() == "C #STORAGES")
    count = parse_integer(header[marker + 1].split()[1], marker + 2)
    if count == 0:
        return ()
    end = next(i for i in range(marker + 2, len(header)) if header[i].strip() == "C #INFLOW/OUTFLOW")
    rows = [(i + 1, row) for i, row in enumerate(header[marker + 2 : end], marker + 2) if row.strip() not in ("C", "")]
    message = "Uncharacterised GE 6.52 graphical storage declaration"
    if count not in (1, 2) or not rows:
        raise problem(message, marker + 3, unsupported=True)
    boundaries = [0]
    if count == 2:
        boundaries.extend(
            i for i, (_, row) in enumerate(rows[1:], 1) if len(row.rstrip()) == 125 and row.split()[1] == "2"
        )
    if len(boundaries) != count:
        raise problem(message, marker + 3, unsupported=True)
    stops = (*boundaries[1:], len(rows))
    declarations = tuple(
        _graphical_storage_declaration(rows[start:stop], str(index))
        for index, (start, stop) in enumerate(zip(boundaries, stops, strict=True), 1)
    )
    if len({item.inlet for item in declarations}) != count:
        message = "Graphical storage declarations require distinct inlets"
        raise problem(message, marker + 3, unsupported=True)
    if count == 2 and (
        {(item.flag, item.code) for item in declarations} != {(0, 16), (1, 6)}
        or any(item.relationships.elevation is not None for item in declarations)
    ):
        message = "Uncharacterised GE 6.52 two-storage relationship or diagnostic layout"
        raise problem(message, marker + 3, unsupported=True)
    return declarations


def _graphical_storage_declaration(rows: list[tuple[int, str]], identity: str) -> GraphicalStorage:
    line, raw = rows[0]
    fields = raw.split()[1:]
    message = "Uncharacterised GE 6.52 graphical storage declaration"
    if len(fields) < 14 or fields[0] != identity:
        raise problem(message, line, unsupported=True)
    name = " ".join(fields[1:-13])
    values = tuple(parse_number(token, line) for token in fields[-13:])
    inlet, outlet = (parse_integer(token, line, minimum=1) for token in fields[-13:-11])
    flag = parse_integer(fields[-8], line, maximum=3)
    count_weirs = parse_integer(fields[-6], line, maximum=MAX_FIXED_OUTLETS)
    native_width = len(raw.rstrip()) == 125
    if (
        inlet == outlet
        or values[-9] != 1
        or values[-5] not in (0, 1)
        or any(values[-4:])
        or bool(count_weirs) != (flag == 3 or (flag == 2 and native_width))
        or bool(name) != (flag != 2 or native_width)
        or (not native_width and flag not in (2, 3))
    ):
        raise problem(message, line, unsupported=True)
    continuation = tuple(SourceSpan("graphical_storage_record", row_line, row) for row_line, row in rows[1:])
    data = tuple(
        tuple(parse_number(token, span.line) for token in span.source_text.split()[1:]) for span in continuation
    )
    try:
        if not native_width:
            _validate_compact_graphical_storage(data, count_weirs, flag, line)
        relationships = _graphical_storage_rows(data, count_weirs, flag, line)
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise problem(str(exc), line, unsupported=True) from exc
    return GraphicalStorage(
        line,
        identity,
        name,
        fields[-13],
        fields[-12],
        flag,
        values[-7],
        16 if values[-5] else 6,
        native_width,
        continuation,
        relationships,
    )


def _validate_compact_graphical_storage(
    rows: tuple[tuple[Decimal, ...], ...], count: int, flag: int, line: int
) -> None:
    """Preserve the narrower previously recognised compact drawing layouts."""
    message = "Graphical storage continuation differs from its declared outlet and elevation layout"
    if flag == 2:
        if tuple(map(len, rows)) != (4, 5, 7, 1) or rows[0] != (0, 0, 0, 1) or rows[3] != (0,):
            raise problem(message, line, unsupported=True)
        return
    if len(rows) != count + 5 or any(rows[count][1:]) or rows[count + 1] != (0, 0, 1, 0, 0, 0, 0):
        raise problem(message, line, unsupported=True)


def _graphical_pair_rows(
    rows: tuple[tuple[Decimal, ...], ...], count: Decimal, line: int
) -> tuple[tuple[Decimal, Decimal], ...]:
    if count < 2 or len(rows) != 2 or any(len(row) != count for row in rows):
        message = "Graphical storage continuation differs from its declared relationship count"
        raise problem(message, line, unsupported=True)
    first, second = rows
    return tuple(zip(first, second, strict=True))


def _graphical_storage_elevation(
    relation: tuple[Decimal, ...], rows: tuple[tuple[Decimal, ...], ...], line: int
) -> StorageElevationTable | StorageElevationFormula | None:
    a, b, datum = relation[3:6]
    selector = relation[2]
    if not rows or len(rows[0]) != 1:
        message = "Graphical storage continuation omits its elevation count"
        raise problem(message, line, unsupported=True)
    count = rows[0][0]
    if selector == 1:
        return StorageElevationTable(_graphical_pair_rows(rows[1:], count, line))
    if selector in (0, 2) and count == 0 and len(rows) == 1:
        return StorageElevationFormula(a, b, datum) if selector == 2 else None
    message = "Graphical storage continuation differs from its declared elevation layout"
    raise problem(message, line, unsupported=True)


def _graphical_storage_rows(
    rows: tuple[tuple[Decimal, ...], ...], count: int, flag: int, line: int
) -> _GraphicalStorageRelations:
    message = "Graphical storage continuation differs from its declared outlet and elevation layout"
    if len(rows) < count + 3 or any(len(row) != 2 for row in rows[:count]) or len(rows[count]) != 4:
        raise problem(message, line, unsupported=True)
    coefficient, entrance, bend, group_value = rows[count]
    groups = parse_integer(str(group_value), line, maximum=MAX_FIXED_OUTLETS)
    pipe_rows = rows[count + 1 : count + 1 + groups]
    tail = rows[count + 1 + groups :]
    if any(len(row) != 5 for row in pipe_rows) or len(pipe_rows) != groups or not tail or len(tail[0]) != 7:
        raise problem(message, line, unsupported=True)
    weir_values = tuple(value for row in rows[:count] for value in row)
    weirs = free_weirs(weir_values, coefficient)
    pipes = tuple(read_pipe_group(row, entrance, bend, line) for row in pipe_rows) if flag == 2 else ()
    if flag == 2 and not pipes:
        raise problem(message, line, unsupported=True)
    relation = tail[0]
    if flag == 2 and not count and rows[0] == (0, 0, 0, 1) and tail == ((0, 0, 1, 0, 0, 0, 0), (0,)):
        # Retain the existing pipe-only source discriminator. The computational
        # selector rejects zero-spillway flag 2 before a model can be constructed.
        return _GraphicalStorageRelations((), pipes, None, (), None)
    sq_count = relation[-1]
    pairs = _graphical_pair_rows(tail[1:3], sq_count, line) if sq_count else ()
    if flag == 1 and not pairs:
        raise problem(message, line, unsupported=True)
    elevation = _graphical_storage_elevation(relation, tail[3:] if sq_count else tail[1:], line)
    if flag in (2, 3) and elevation is None:
        raise problem(message, line, unsupported=True)
    ks_ms = (relation[0], relation[1]) if flag == 0 else None
    return _GraphicalStorageRelations(weirs, pipes, ks_ms, pairs if flag == 1 else (), elevation)


def _check_graphical_storage_control(
    declaration: GraphicalStorage, records: list[tuple[int, str]], cursor: int, code: int | str
) -> None:
    line, name = records[cursor + 1]
    flag_line, raw = records[cursor + 2]
    fields = storage_fields(raw, data_prefix_fields=2, ge_annotation=True)
    if code != declaration.code or (declaration.name and name != declaration.name):
        message = "Computational storage code or name disagrees with the graphical declaration"
        raise problem(message, line, unsupported=True)
    if (
        len(fields) < 2
        or parse_integer(fields[0], flag_line) != declaration.flag
        or parse_number(fields[1], flag_line) != declaration.initial
    ):
        message = "Computational storage flag or drawdown disagrees with the graphical declaration"
        raise problem(message, flag_line, unsupported=True)


def storage_declaration_for_control(
    remaining: list[GraphicalStorage], records: list[tuple[int, str]], cursor: int, code: int | str
) -> GraphicalStorage:
    line = records[cursor][0]
    if cursor + 3 >= len(records):
        message = "Storage needs its name on the next physical record and a relationship definition"
        raise problem(message, line)
    name = records[cursor + 1][1]
    candidates = remaining if len(remaining) == 1 else [item for item in remaining if item.name == name]
    if len(candidates) != 1:
        message = "Computational storage does not identify a unique graphical declaration"
        raise problem(message, line, unsupported=True)
    declaration = candidates[0]
    _check_graphical_storage_control(declaration, records, cursor, code)
    remaining.remove(declaration)
    return declaration


def check_graphical_storage(declaration: GraphicalStorage, storage: Storage, line: int) -> None:
    weirs = () if storage.weir is None else (storage.weir, *storage.additional_weirs)
    pipes = () if storage.pipe is None else (storage.pipe, *storage.additional_pipes)
    ks_ms = None if storage.ks is None or storage.ms is None else (storage.ks, storage.ms)
    actual = _GraphicalStorageRelations(weirs, pipes, ks_ms, storage.storage_discharge, storage.elevation_storage)
    if actual != declaration.relationships:
        message = "Graphical and computational storage definitions disagree"
        raise problem(message, line, unsupported=True)


def is_node_text(tokens: list[str]) -> bool:
    return (
        len(tokens) >= 2 and tokens[0] == "C" and NUMBER.fullmatch(tokens[1]) is None and not tokens[1].startswith("#")
    )


def _graphical_node_records(
    header: tuple[str, ...], start: int, end: int, *, ge649: bool, minimum_columns: int
) -> tuple[tuple[int, str], ...]:
    """Retain bounded 6.45 node names without treating them as numeric records.

    Native project nodes may omit the inline display name and may have one
    following text-only name/annotation record. Neither supplies computational
    order or a physical print location; the original header retains both.
    """
    records: list[tuple[int, str]] = []
    annotated = False
    area_comment = False
    for i in range(start, end):
        raw = header[i].strip()
        if not raw or raw == "C":
            continue
        tokens = raw.split()
        if len(tokens) >= minimum_columns and tokens[0] == "C" and NUMBER.fullmatch(tokens[1]) is not None:
            if area_comment:
                message = "Missing GE 6.49 node area comment"
                raise problem(message, i + 1, unsupported=True)
            records.append((i, raw))
            annotated = False
            area_comment = ge649 and tokens[-1] == "1"
        elif area_comment and len(tokens) == 2 and tokens[0] == "C":
            parse_number(tokens[1], i + 1)
            area_comment = False
        elif records and not annotated and is_node_text(tokens):
            annotated = True
        else:
            message = "Uncharacterised or unattached #NODES graphical record"
            raise problem(message, i + 1, unsupported=True)
    if area_comment:
        message = "Missing GE 6.49 node area comment"
        raise problem(message, end, unsupported=True)
    return tuple(records)


def _coordinate_component_count(tokens: tuple[str, ...], line: int) -> int:
    """Validate numerical coordinate continuations without creating reach records."""
    for token in tokens[1:]:
        parse_number(token, line)
    return len(tokens) - 1


def graphic_entity_rows(
    header: tuple[str, ...], section: str, *, columns: int, coordinate_points_max: int = 1, ge649: bool = False
) -> tuple[tuple[int, tuple[str, ...]], ...]:
    """Read characterised graphical header records, not computational topology."""
    marker = next((i for i, line in enumerate(header) if line.strip() == f"C {section}"), None)
    if marker is None:
        message = f"Missing graphical {section} section"
        raise problem(message)
    count = parse_integer(header[marker + 1].strip()[2:].strip(), marker + 2)
    end = next(
        (i for i in range(marker + 2, len(header)) if header[i].strip().startswith("C #")),
        len(header) - 1,
    )
    rows: list[tuple[int, tuple[str, ...]]] = []
    reach_coordinate_components = 0
    coordinate_rows = 0
    records = (
        _graphical_node_records(header, marker + 2, end, ge649=ge649, minimum_columns=min(13, columns))
        if section == "#NODES"
        else tuple((i, header[i].strip()) for i in range(marker + 2, end))
    )
    for i, line in records:
        if not line or line == "C":
            continue
        tokens = tuple(line.split())
        # Coordinate vectors are retained raw and do not represent another reach.
        legacy_coordinates = not ge649 and 2 <= len(tokens) <= coordinate_points_max + 1
        if section == "#REACHES" and (coordinate_rows or legacy_coordinates) and tokens[0] == "C":
            if not rows:
                message = "Graphical reach coordinate precedes its reach record"
                raise problem(message, i + 1)
            reach_coordinate_components += _coordinate_component_count(tokens, i + 1)
            coordinate_rows -= int(ge649)
            continue
        if len(tokens) < columns or tokens[0] != "C":
            message = f"Uncharacterised {section} graphical record"
            raise problem(message, i + 1, unsupported=True)
        if section == "#REACHES" and reach_coordinate_components % 2:
            message = "Graphical reach coordinate continuations need complete x/y pairs"
            raise problem(message, i + 1)
        parse_integer(tokens[1], i + 1, minimum=1)
        rows.append((i + 1, tokens))
        coordinate_rows = 2 if ge649 and section == "#REACHES" else 0
        reach_coordinate_components = 0
    if section == "#REACHES" and (coordinate_rows or reach_coordinate_components % 2):
        message = "Graphical reach coordinate continuations need complete x/y pairs"
        raise problem(message, end)
    if len(rows) != count or tuple(parse_integer(tokens[1], line, minimum=1) for line, tokens in rows) != tuple(
        range(1, count + 1)
    ):
        message = f"RORB_GE {section} count or graphical IDs are inconsistent"
        raise problem(message)
    return tuple(rows)


def validate_645_print_flags(header: tuple[str, ...]) -> tuple[tuple[SourceSpan, ...], bool]:
    """Validate ordinary node flags; multiple prints require later vector binding."""
    nodes = graphic_entity_rows(header, "#NODES", columns=13)
    reaches = graphic_entity_rows(header, "#REACHES", columns=11)
    if not nodes or not reaches:
        message = "RORB_GE 6.45 requires graphical nodes and reaches"
        raise problem(message)
    spans: list[SourceSpan] = []
    outlets = print_count = 0
    for line, tokens in nodes:
        parse_number(tokens[2], line)
        parse_number(tokens[3], line)
        parse_number(tokens[4], line)
        parse_integer(tokens[5], line, maximum=1)
        parse_integer(tokens[7], line, maximum=len(nodes))
        parse_number(tokens[-5], line)
        fi = parse_number(tokens[-4], line)
        if not Decimal(0) <= fi <= Decimal(1):
            message = "Graphical node impervious fraction must be between zero and one"
            raise problem(message, line)
        native_print = parse_integer(tokens[-3], line, maximum=999)
        excess = parse_integer(tokens[-2], line, maximum=999)
        parse_integer(tokens[-1], line, maximum=999)
        end_flag = parse_integer(tokens[6], line, maximum=1)
        if excess != 0 or native_print not in (0, 70) or (end_flag == 1 and native_print != 70):
            message = "Only graphical node print 0/70 and zero excess are characterised; outlet requires print 70"
            raise problem(message, line, unsupported=True)
        outlets += end_flag == 1
        print_count += native_print == 70
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
    if outlets != 1:
        message = "PR16 graphical header requires exactly one outlet print 70"
        raise problem(message, unsupported=True)
    for line, tokens in reaches:
        # A blank inline name leaves nine required numerical suffix fields.
        # Validate those fields before relying on right-anchored flag offsets.
        for token in tokens[-9:]:
            parse_number(token, line)
        # Upstream ordinary writer sets reach translation, reach print and
        # comment to zero; other flag values need output/feature review.
        translation = parse_integer(tokens[-7], line)
        native_print = parse_integer(tokens[-5], line)
        if translation != 0 or native_print != 0:
            message = "Graphical reach translations/additional prints are outside PR16 export"
            raise problem(message, line, unsupported=True)
        spans.append(SourceSpan("graphical_reach_id", line, tokens[1]))
    return tuple(spans), print_count > 1


@dataclass(frozen=True, slots=True)
class GraphicalReach:
    identifier: str
    line: int
    start: int
    finish: int
    translation_marker: int = 0
    connector: bool = False


def _645_print_label(header: tuple[str, ...], line: int, tokens: tuple[str, ...]) -> str:
    """Bind the observed inline or immediately attached name, never an ordinal."""
    inline = " ".join(tokens[8:-5])
    following = header[line].strip() if line < len(header) else ""
    attached = following[1:].strip() if is_node_text(following.split()) else ""
    if parse_integer(tokens[5], line) != 0 or (inline and attached and inline != attached) or not (inline or attached):
        message = "Multiple graphical prints require unambiguous named non-source nodes"
        raise problem(message, line, unsupported=True)
    return inline or attached


def _645_multiple_print_nodes(
    header: tuple[str, ...], nodes: dict[int, tuple[int, tuple[str, ...]]]
) -> dict[int, tuple[int, str]]:
    points = {
        node: (line, _645_print_label(header, line, tokens))
        for node, (line, tokens) in nodes.items()
        if parse_integer(tokens[-3], line) == 70
    }
    if len({label for _, label in points.values()}) != len(points):
        message = "Multiple graphical print labels must be distinct"
        raise problem(message, unsupported=True)
    return points


def ordinary_645_edges(
    header: tuple[str, ...],
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    outlet: int,
    model: CatchmentModel,
    *,
    natural_only: bool = True,
) -> dict[str, GraphicalReach]:
    """Use exact, unique reach lengths plus endpoints, not graphical record order."""
    reaches: dict[Decimal, GraphicalReach] = {}
    starts: set[int] = set()
    for line, tokens in graphic_entity_rows(header, "#REACHES", columns=11):
        start = parse_integer(tokens[-9], line, minimum=1, maximum=len(nodes))
        finish = parse_integer(tokens[-8], line, minimum=1, maximum=len(nodes))
        node_line, node_tokens = nodes[start]
        if (
            (natural_only and parse_integer(tokens[-6], line) != 1)
            or start == finish
            or parse_integer(node_tokens[7], node_line) != finish
        ):
            message = "Multiple graphical prints require consistent directed natural reaches"
            raise problem(message, line, unsupported=True)
        length = parse_number(tokens[-4], line)
        if length in reaches or start in starts:
            message = "Multiple graphical prints require unique reach lengths and downstream edges"
            raise problem(message, line, unsupported=True)
        starts.add(start)
        reaches[length] = GraphicalReach(tokens[1], line, start, finish)
    if starts != set(nodes) - {outlet}:
        message = "Multiple graphical prints require one downstream reach per non-outlet node"
        raise problem(message, unsupported=True)
    edges: dict[str, GraphicalReach] = {}
    for reach in model.reaches:
        edge = reaches.pop(reach.length_km, None)
        if edge is None:
            message = "Computational reach has no unique exact graphical length match"
            raise problem(message, unsupported=True)
        edges[reach.identifier] = edge
    if reaches:
        message = "Multiple graphical prints do not exhaust the drawing at the terminal outlet"
        raise problem(message, unsupported=True)
    return edges


def ge645_print_span(
    node: int | None,
    point: PrintLocation,
    remaining: dict[int, tuple[int, str]],
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    *,
    code: int | FractionalControlCode = 7,
) -> SourceSpan:
    if node is None or node not in remaining:
        message = "Code 7 does not bind a remaining graphical print node"
        raise problem(message, unsupported=True)
    line, label = remaining.pop(node)
    expected = 71 if code == "7.1" else 72 if code == "7.2" else 70
    if parse_integer(nodes[node][1][-3], line) != expected:
        message = "Computational print code disagrees with the graphical print flag"
        raise problem(message, line, unsupported=True)
    if point.label != ("" if code == "7.1" else label):
        message = "Code-7 location does not match the graphical print node label"
        raise problem(message, line, unsupported=True)
    return SourceSpan(f"{point.identifier}_graphical_node_id", line, nodes[node][1][1])


def bind_645_multiple_prints(
    header: tuple[str, ...], model: CatchmentModel, *, bind_source_areas: bool = False
) -> tuple[SourceSpan, ...]:
    """Validate a bounded ordinary explicit-reach multi-print vector against its drawing.

    The already validated computational vector remains authoritative and unchanged.
    The drawing supplies independent endpoint and label checks; unsupported or
    non-unique mappings fail closed.
    """
    if model.reach_mode != "explicit_reach_types" and not bind_source_areas:
        message = "Multiple graphical prints are characterised only for explicit natural reaches"
        raise problem(message, unsupported=True)
    nodes = {
        parse_integer(tokens[1], line): (line, tokens)
        for line, tokens in graphic_entity_rows(header, "#NODES", columns=13)
    }
    if bind_source_areas and any(parse_number(tokens[-4], line) != 0 for line, tokens in nodes.values()):
        message = "Graphical impervious fractions disagree with the explicit zero table"
        raise problem(message, unsupported=True)
    outlet = next(node for node, (line, tokens) in nodes.items() if parse_integer(tokens[6], line) == 1)
    points = _645_multiple_print_nodes(header, nodes)
    if len(model.print_locations) == 1 and not model.print_locations[0].label and len(points) == 2 and outlet in points:
        (upstream,) = points.keys() - {outlet}
        line, tokens = nodes[upstream]
        if parse_integer(tokens[7], line) == outlet:
            # A saved drawing can select the last two nodes while its vector
            # explicitly prints only the unnamed outlet. Verify that outlet
            # in the same directed walk without adding the drawing-only print.
            points = {outlet: (points[outlet][0], "")}
    if len(points) != len(model.print_locations):
        message = "Graphical print count differs from the ordinary code-7 vector"
        raise problem(message, unsupported=True)
    edges = ordinary_645_edges(header, nodes, outlet, model)
    source_spans = _645_source_area_spans(model, nodes, edges) if bind_source_areas else ()
    return (*source_spans, *walk_graphical_prints(model, nodes, points, edges, outlet))


def _645_source_area_spans(
    model: CatchmentModel, nodes: dict[int, tuple[int, tuple[str, ...]]], edges: dict[str, GraphicalReach]
) -> tuple[SourceSpan, ...]:
    areas = {area.identifier: area for area in model.subareas}
    return tuple(
        annotated_source_area_span(areas[step.subarea_id], *nodes[edges[step.reach_id].start])
        for step in model.controls
        if step.reach_id is not None and step.subarea_id is not None
    )


def _take_graphical_reach(
    edges: dict[str, GraphicalReach],
    reach_id: str,
    running: int | None,
    source_nodes: set[int],
    *,
    consumes_source: bool,
    aliases: dict[int, int] | None = None,
) -> GraphicalReach:
    edge = edges.pop(reach_id, None)
    if edge is None:
        message = "Computational reach has no remaining graphical binding"
        raise problem(message, unsupported=True)
    start = edge.start if aliases is None else aliases.get(edge.start, edge.start)
    if (running is not None and running != start) or (consumes_source != (edge.start in source_nodes)):
        message = "Computational reach does not follow the graphical running node and source role"
        raise problem(message, edge.line, unsupported=True)
    return edge


def _take_graphical_translation(
    running: int | None, translations: dict[int, GraphicalReach], source_nodes: set[int], step: ControlStep
) -> GraphicalReach:
    """Bind the characterised translation-only graphical edge, not a routed reach."""
    if running is None or running in source_nodes:
        message = "Graphical translation requires a running non-source node"
        raise problem(message, unsupported=True)
    edge = translations.pop(running, None)
    if edge is None or edge.translation_marker != step.translation_increments:
        message = "Code-8 translation does not bind the characterised graphical edge and increment count"
        raise problem(message, unsupported=True)
    return edge


def graphical_connector_aliases(
    connectors: dict[int, GraphicalReach], nodes: dict[int, tuple[int, tuple[str, ...]]]
) -> dict[int, int]:
    """Follow zero-length drawing connections to their directed endpoints."""
    downstream = {edge.start: edge.finish for edge in connectors.values()}
    aliases: dict[int, int] = {}
    for edge in connectors.values():
        line, tokens = nodes[edge.start]
        if parse_integer(tokens[5], line) != 0:
            message = "Drawing-only connector cannot consume a computational source"
            raise problem(message, edge.line, unsupported=True)
        path: set[int] = set()
        node = edge.start
        while node in downstream and node not in aliases:
            if node in path:
                message = "Graphical connector chain contains a directed cycle"
                raise problem(message, edge.line, unsupported=True)
            path.add(node)
            node = downstream[node]
        target = aliases.get(node, node)
        aliases.update(dict.fromkeys(path, target))
    return aliases


def _distributed_graphical_transfer_spans(
    controls: tuple[ControlStep, ...], edges: dict[str, GraphicalReach], transfer: GraphicalTransfer, index: int
) -> tuple[SourceSpan, ...]:
    spans: list[SourceSpan] = []
    node = transfer.node
    for step in controls[index:]:
        if step.channel_io_type is not None and not step.channel_io_reaches:
            continue  # The reversed witness places its point transfer before the first route.
        edge = edges.get(step.reach_id) if step.code == 5 and step.reach_id is not None else None
        if edge is None or edge.start != node:
            break
        spans.append(SourceSpan(f"control_{index}_graphical_transfer_reach_id", edge.line, edge.identifier))
        node = edge.finish
        if len(spans) == transfer.count:
            return tuple(spans)
    message = "Distributed graphical transfer requires two directed downstream routing controls"
    raise problem(message, transfer.line, unsupported=True)


def _bind_graphical_transfer(
    model: CatchmentModel,
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    edges: dict[str, GraphicalReach],
    remaining: list[GraphicalTransfer],
    running: int | None,
    index: int,
    step: ControlStep,
) -> tuple[SourceSpan, ...]:
    matching = [
        row
        for row in remaining
        if row.node == running
        and row.code == step.code
        and row.direction == step.channel_io_type
        and row.count == step.channel_io_reaches
        and row.formula == step.channel_io_formula
        and step.label == (row.label if row.formula is not None else "")
    ]
    if len(matching) != 1:
        message = "Computational transfer has no unique matching graphical declaration at its running node"
        raise problem(message, unsupported=True)
    transfer = matching[0]
    line, tokens = nodes[transfer.node]
    if transfer.coordinates != (parse_number(tokens[2], line), parse_number(tokens[3], line)):
        message = "Graphical transfer coordinates disagree with its declared physical node"
        raise problem(message, transfer.line, unsupported=True)
    remaining.remove(transfer)
    key = f"control_{index}_graphical_transfer"
    return (
        SourceSpan(f"{key}_id", transfer.line, transfer.ordinal),
        SourceSpan(f"{key}_node_id", transfer.line, tokens[1]),
        SourceSpan(f"{key}_label", transfer.line, transfer.label),
        SourceSpan(f"{key}_print_flag", transfer.line, transfer.print_flag),
        *(SourceSpan(f"{key}_{axis}", row[0], row[1]) for axis, row in zip(("x", "y"), transfer.axes, strict=True)),
        *(_distributed_graphical_transfer_spans(model.controls, edges, transfer, index) if transfer.count else ()),
    )


def walk_graphical_prints(  # noqa: C901 -- ordered reach, stack, storage, translation and print controls
    model: CatchmentModel,
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    points: dict[int, tuple[int, str]],
    edges: dict[str, GraphicalReach],
    outlet: int,
    *,
    code_one_starts_branch: bool = False,
    storages: dict[str, GraphicalStorage] | None = None,
    transfers: tuple[GraphicalTransfer, ...] = (),
    translations: dict[int, GraphicalReach] | None = None,
    aliases: dict[int, int] | None = None,
) -> tuple[SourceSpan, ...]:
    aliases = {} if aliases is None else aliases
    remaining_storages = {} if storages is None else storages.copy()
    source_nodes = {node for node, (line, tokens) in nodes.items() if parse_integer(tokens[5], line) == 1}
    prints = {point.identifier: point for point in model.print_locations}
    physical_points = {label: node for node, (_, label) in points.items()} if aliases else {}
    spans: list[SourceSpan] = []
    running: int | None = None
    stack: list[int] = []
    remaining_transfers = list(transfers)
    for index, step in enumerate(model.controls, start=1):
        if step.reach_id is not None:
            if code_one_starts_branch and step.code == 1 and running is not None:
                message = "Annotated graphical code 1 must begin a new running branch"
                raise problem(message, unsupported=True)
            edge = _take_graphical_reach(
                edges,
                step.reach_id,
                running,
                source_nodes,
                consumes_source=step.subarea_id is not None,
                aliases=aliases,
            )
            running = aliases.get(edge.finish, edge.finish)
            spans.append(SourceSpan(f"{step.reach_id}_graphical_reach_id", edge.line, edge.identifier))
        elif step.code == 3:
            if running is None:
                message = "No graphical running node for stored hydrograph"
                raise problem(message, unsupported=True)
            stack.append(running)
            running = None
        elif step.code == 4:
            if running != stack.pop():
                message = "Computational confluence does not meet at one graphical node"
                raise problem(message, unsupported=True)
        elif step.storage_id is not None:
            storage = remaining_storages.pop(step.storage_id, None)
            if storage is None or running != storage.inlet:
                message = "Computational storage does not follow the declared graphical inlet"
                raise problem(message, storage.line if storage is not None else None, unsupported=True)
            spans.extend(_graphical_storage_spans(storage, step.storage_id))
            running = storage.outlet
        elif step.code == 8 and translations is not None:
            edge = _take_graphical_translation(running, translations, source_nodes, step)
            running = edge.finish
            spans.append(SourceSpan(f"control_{index}_graphical_translation_reach_id", edge.line, edge.identifier))
        elif transfers and step.channel_io_type is not None:
            spans.extend(_bind_graphical_transfer(model, nodes, edges, remaining_transfers, running, index, step))
        elif step.print_id is not None:
            point = prints[step.print_id]
            node = physical_points.get(point.label) if aliases else running
            if node is not None and aliases.get(node, node) != running:
                node = None
            spans.append(ge645_print_span(node, point, points, nodes, code=step.code))
    if remaining_storages:
        message = "Graphical storage declaration has no remaining computational storage control"
        raise problem(message, next(iter(remaining_storages.values())).line, unsupported=True)
    if remaining_transfers:
        message = "Graphical transfer declaration has no remaining computational control"
        raise problem(message, remaining_transfers[0].line, unsupported=True)
    if edges or points or translations or running != outlet:
        message = "Multiple graphical prints do not exhaust the drawing at the terminal outlet"
        raise problem(message, unsupported=True)
    return tuple(spans)


def _graphical_storage_spans(graphical: GraphicalStorage, identifier: str) -> tuple[SourceSpan, ...]:
    return (
        SourceSpan(f"{identifier}_graphical_id", graphical.line, graphical.identifier),
        SourceSpan(f"{identifier}_graphical_discharge_flag", graphical.line, str(graphical.flag)),
        *graphical.continuation,
        SourceSpan(f"{identifier}_graphical_inlet_node_id", graphical.line, graphical.inlet_id),
        SourceSpan(f"{identifier}_graphical_outlet_node_id", graphical.line, graphical.outlet_id),
        SourceSpan(f"{identifier}_graphical_print_flag", graphical.line, "1" if graphical.code == 16 else "0"),
    )


def annotated_source_area_span(area: SubArea, line: int, tokens: tuple[str, ...]) -> SourceSpan:
    graphical_area = parse_number(tokens[-5], line)
    # The native drawing writes six decimal places, the calculation table five.
    # Their independent half-unit intervals must intersect; the ordered
    # computational value is retained exactly, never replaced by the drawing.
    if (
        graphical_area.as_tuple().exponent != -6
        or area.area_km2.as_tuple().exponent != -5
        or abs(graphical_area - area.area_km2) > Decimal("0.0000055")
    ):
        message = "Graphical and computational source areas disagree at their written precision"
        raise problem(message, line, unsupported=True)
    return SourceSpan(f"{area.identifier}_graphical_node_id", line, tokens[1])
