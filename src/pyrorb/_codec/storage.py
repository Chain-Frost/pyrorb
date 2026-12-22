"""Computational storage tables, elevation relations and outlet definitions."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from ..rorb_model import (
    MAX_FIXED_OUTLETS,
    FreeWeir,
    InitialStorageElevation,
    PipeOutlet,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    VolumeDrawdown,
)
from .source import RorbFormatError, SourceSpan, parse_integer, parse_number, problem, storage_fields, terminated


def fixed_storage(
    records: list[tuple[int, str]], start: int, identifier: str, *, graphical: bool = False
) -> tuple[Storage, int, tuple[SourceSpan, ...]]:
    control_line = records[start][0]
    if start + 3 >= len(records) or records[start + 1][0] != control_line + 1:
        message = "Storage needs its name on the next physical record and a relationship definition"
        raise problem(message, control_line)
    name_line, name = records[start + 1]
    flag_line, raw = records[start + 2]
    # The discharge flag and signed drawdown precede any terminator.
    fields = storage_fields(raw, data_prefix_fields=2, ge_annotation=graphical)
    flag = parse_integer(fields[0], flag_line)
    if flag not in (0, 1, 2, 3):
        message = "Only discharge flags 0, 1, 2 and 3 are characterised for fixed storage source import"
        raise problem(message, flag_line, unsupported=True)
    if len(fields) != (5 if flag == 0 else 3):
        message = "Storage needs drawdown and its flag-specific relationship definition"
        raise problem(message, flag_line)
    if graphical and flag == 2 and parse_integer(fields[2], flag_line) == 0:
        message = "Graphical flag-2 storage with zero spillways has no typed pipe-only profile"
        raise problem(message, flag_line, unsupported=True)
    storage, stop, table_spans = _storage_discharge(
        records, start + 3, identifier, name, flag_line, flag, fields, graphical=graphical
    )
    relation, following, elevation_spans = _storage_elevation(records, stop, graphical=graphical)
    initial = parse_number(fields[1], flag_line)
    try:
        drawdown: VolumeDrawdown | InitialStorageElevation | None = None
        if initial < 0:
            drawdown = VolumeDrawdown(initial.copy_abs())
        elif initial > 0:
            drawdown = InitialStorageElevation(initial)
        storage = replace(storage, drawdown=drawdown, elevation_storage=relation)
    except (TypeError, ValueError) as exc:
        raise problem(str(exc), flag_line) from exc
    return (
        storage,
        following,
        (
            SourceSpan("storage_name", name_line, name),
            SourceSpan("storage_initial_state", flag_line, fields[1]),
            *table_spans,
            *elevation_spans,
        ),
    )


def _storage_elevation(
    records: list[tuple[int, str]], start: int, *, graphical: bool = False
) -> tuple[StorageElevationTable | StorageElevationFormula | None, int, tuple[SourceSpan, ...]]:
    if start >= len(records):
        message = "Missing elevation-storage definition"
        raise problem(message, records[-1][0])
    line, raw = records[start]
    fields = storage_fields(raw, ge_annotation=graphical)
    flag = parse_integer(fields[0], line)
    if flag not in (0, 1, 2):
        message = "Uncharacterised elevation-storage relation flag"
        raise problem(message, line, unsupported=True)
    lengths = {0: 2, 1: 2, 2: 5}
    if len(fields) != lengths[flag] or (flag != 1 and parse_number(fields[-1], line) != -99):
        message = "Malformed elevation-storage definition"
        raise problem(message, line)
    try:
        if flag == 0:
            return None, start + 1, ()
        if flag == 2:
            a, b, datum = (parse_number(token, line) for token in fields[1:4])
            return (
                StorageElevationFormula(a, b, datum),
                start + 1,
                tuple(SourceSpan("storage_elevation_formula", line, token) for token in fields[1:4]),
            )
        count = parse_integer(fields[1], line, minimum=2, maximum=50_000)
        values, stop, spans = terminated(records, start + 1, "storage_elevation_table", storage_table=True, signed=True)
        if len(values) != 2 * count:
            message = "Elevation-storage table pair count differs"
            raise problem(message, line)
        return StorageElevationTable(tuple(zip(values[::2], values[1::2], strict=True))), stop, spans
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise problem(str(exc), line) from exc


def free_weirs(values: tuple[Decimal, ...], coefficient: Decimal) -> tuple[FreeWeir, ...]:
    return tuple(FreeWeir(h, length, coefficient) for h, length in zip(values[::2], values[1::2], strict=True))


def read_pipe_group(
    values: tuple[Decimal, ...],
    entrance: Decimal,
    bend: Decimal,
    outlet_line: int,
) -> PipeOutlet:
    length, grade, invert, count, diameter = values
    if count != count.to_integral_value():
        message = "Pipe count in each group must be an integer"
        raise problem(message, outlet_line)
    return PipeOutlet(length, grade, invert, int(count), diameter, entrance, bend)


def _combined_outlet_rows(
    records: list[tuple[int, str]], start: int, count: int, *, graphical: bool
) -> tuple[tuple[Decimal, ...], int, int, tuple[SourceSpan, ...]]:
    line, raw = records[start]
    fields = storage_fields(raw, ge_annotation=graphical)
    if len(fields) == 2 * count + 4:
        dimensions = tuple(parse_number(token, line) for token in fields[:-1])
        groups = parse_integer(fields[-1], line, minimum=1, maximum=MAX_FIXED_OUTLETS)
        spans = tuple(SourceSpan("combined_outlet", line, token) for token in fields)
        return dimensions, groups, start + 1, spans
    if not graphical or start + count >= len(records):
        message = "Combined storage needs weir dimensions, coefficient, pipe losses and a group count"
        raise problem(message, line)
    rows = tuple(
        (row_line, storage_fields(raw, ge_annotation=True)) for row_line, raw in records[start : start + count + 1]
    )
    if tuple(len(tokens) for _, tokens in rows) != (2,) * count + (4,):
        message = "Combined storage spillway rows and separate pipe header do not match the declared count"
        raise problem(message, line)
    pipe_line, pipe_fields = rows[-1]
    groups = parse_integer(pipe_fields[-1], pipe_line, minimum=1, maximum=MAX_FIXED_OUTLETS)
    spans = tuple(SourceSpan("combined_outlet", row_line, token) for row_line, tokens in rows for token in tokens)
    return tuple(parse_number(span.source_text, span.line) for span in spans[:-1]), groups, start + count + 1, spans


def _combined_storage(
    records: list[tuple[int, str]],
    start: int,
    identifier: str,
    name: str,
    line: int,
    weir_count: str,
    *,
    graphical: bool,
) -> tuple[Storage, int, tuple[SourceSpan, ...]]:
    count = parse_integer(weir_count, line, minimum=1, maximum=MAX_FIXED_OUTLETS)
    dimensions, pipe_count, pipe_start, outlet_spans = _combined_outlet_rows(records, start, count, graphical=graphical)
    outlet_line = records[start][0]
    values, stop, spans = terminated(records, pipe_start, "pipe_group", storage_table=True, signed=True)
    if len(values) != 5 * pipe_count or stop >= len(records):
        message = "Pipe group data must match the declared group count and contain five operands per group"
        raise problem(message, outlet_line)
    if pipe_start > start + 1 and (
        stop != pipe_start + pipe_count + 1
        or any(len(storage_fields(raw)) != 5 for _, raw in records[pipe_start : stop - 1])
        or storage_fields(records[stop - 1][1]) != ["-99"]
    ):
        message = "Native pipe group rows require five operands each and a separate -99 terminator"
        raise problem(message, outlet_line)
    coefficient, entrance, bend = dimensions[-3:]
    weirs = free_weirs(dimensions[:-3], coefficient)
    pipes = tuple(read_pipe_group(values[i : i + 5], entrance, bend, outlet_line) for i in range(0, len(values), 5))
    storage = Storage(
        identifier, "weir", name, weir=weirs[0], pipe=pipes[0], additional_weirs=weirs[1:], additional_pipes=pipes[1:]
    )
    return storage, stop, (*outlet_spans, *spans)


def _storage_discharge(
    records: list[tuple[int, str]],
    start: int,
    identifier: str,
    name: str,
    line: int,
    flag: int,
    fields: list[str],
    *,
    graphical: bool,
) -> tuple[Storage, int, tuple[SourceSpan, ...]]:
    try:
        if flag == 0:
            if parse_number(fields[4], line) != -99:
                message = "Parametric storage coefficients must be followed by -99"
                raise problem(message, line)
            storage = Storage(
                identifier, "parametric", name, ks=parse_number(fields[2], line), ms=parse_number(fields[3], line)
            )
            return (
                storage,
                start,
                (SourceSpan("storage_ks", line, fields[2]), SourceSpan("storage_ms", line, fields[3])),
            )
        if flag == 2:
            return _combined_storage(records, start, identifier, name, line, fields[2], graphical=graphical)
        if flag == 3:
            count = parse_integer(fields[2], line, minimum=1, maximum=MAX_FIXED_OUTLETS)
            values, stop, spans = terminated(records, start, "free_weir", storage_table=True, signed=True)
            if len(values) != 2 * count + 1 or stop >= len(records):
                message = (
                    "Weir count must match crest/length pairs followed by one coefficient and elevation-storage data"
                )
                raise problem(message, line)
            weirs = free_weirs(values[:-1], values[-1])
            return Storage(identifier, "weir", name, weir=weirs[0], additional_weirs=weirs[1:]), stop, spans
        count = parse_integer(fields[2], line, minimum=2, maximum=50_000)
        values, stop, spans = terminated(records, start, "storage_discharge", storage_table=True)
        if len(values) != 2 * count or stop >= len(records):
            message = "Storage table pair count differs or the elevation-relationship flag is missing"
            raise problem(message, line)
        return Storage(identifier, "tabulated", name, tuple(zip(values[::2], values[1::2], strict=True))), stop, spans
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise problem(str(exc), line) from exc
