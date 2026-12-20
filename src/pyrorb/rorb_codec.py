"""Evidence-limited RORB_CMD, RORB_GE and DESIGN parse/serialise boundaries.

Parse functions are pure and preserve original source bytes. Canonical emitters
operate only on validated typed models and never promise native compatibility.
"""

from __future__ import annotations

import hashlib
import importlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Generic, Literal, cast

from typing_extensions import TypeVar

from .rorb_documents import RorbSource, decimal_number
from .rorb_model import (
    MAX_FIXED_OUTLETS,
    MAX_TRANSLATION_INCREMENTS,
    CatchmentModel,
    ChannelIOFormula,
    ChannelIOTable,
    ControlCode,
    ControlStep,
    DirectDepthStorm,
    FractionalControlCode,
    FreeWeir,
    InitialStorageElevation,
    LossValue,
    ObservedHydrograph,
    ParameterSet,
    PatternBasis,
    PipeOutlet,
    PrescribedHydrograph,
    PrintLocation,
    Reach,
    ReachMode,
    ReachType,
    RoutingValue,
    RunModel,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    StormModel,
    SubArea,
    VolumeDrawdown,
    matches_filtered_dry_burst,
)
from .rorb_par import inspect_cmd_parameters

T = TypeVar("T", infer_variance=True)
_ORIGINAL_BYTES_T = TypeVar("_ORIGINAL_BYTES_T")

Dialect = Literal[
    "cmd_v2",
    "rorb_ge_002",
    "rorb_ge_645",
    "rorb_ge_645_ff",
    "rorb_ge_649",
    "rorb_ge_652",
    "design_explicit",
    "design_relative_weights",
    "design_preburst_combined",
    "design_direct_depth",
    "fit_direct_depth",
]
Status = Literal["invalid", "unsupported"]
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eEdD][+-]?[0-9]+)?\Z")
_GAUGING_CONTROLS: tuple[FractionalControlCode, ...] = ("7.1", "7.2")
_AREA_NAME = re.compile(r"Sub-area\s+(\S+)", re.IGNORECASE)


class RorbFormatError(ValueError):
    """A source error with a stable unsupported/invalid distinction."""

    def __init__(self, status: Status, code: str, message: str, line: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.line = line


FormatProblem = RorbFormatError


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """One-based source location and original semantic token."""

    field: str
    line: int
    source_text: str


@dataclass(frozen=True, slots=True)
class SourceDocument:
    """Source identity, including exact encoding, line endings and comments."""

    data: bytes
    encoding: str
    newline: Literal["lf", "crlf", "cr", "mixed", "none"]
    sha256: str
    lines: tuple[str, ...]

    @classmethod
    def from_bytes(cls, data: bytes) -> SourceDocument:
        try:
            content = data.decode("utf-8-sig")
            encoding = "utf-8-sig"
        except UnicodeDecodeError:
            try:
                content = data.decode("cp1252")
            except UnicodeDecodeError as exc:
                message = "Undecodable RORB source bytes"
                status: Status = "invalid"
                code = "source_encoding"
                raise RorbFormatError(status, code, message) from exc
            encoding = "cp1252"
        crlf = b"\r\n" in data
        bare_lf = b"\n" in data.replace(b"\r\n", b"")
        cr = b"\r" in data.replace(b"\r\n", b"")
        styles = sum((crlf, bare_lf, cr))
        if styles > 1:
            newline = "mixed"
        elif crlf:
            newline = "crlf"
        elif bare_lf:
            newline = "lf"
        elif cr:
            newline = "cr"
        else:
            newline = "none"
        return cls(data, encoding, newline, hashlib.sha256(data).hexdigest(), tuple(content.splitlines()))


@dataclass(frozen=True, slots=True)
class ParsedDocument(Generic[T]):
    """An untouched parsed source and its immutable, syntax-independent model."""

    dialect: Dialect
    source: SourceDocument
    model: T
    source_map: tuple[SourceSpan, ...]
    graphical_metadata: tuple[str, ...] = ()


def original_bytes(
    parsed: ParsedDocument[_ORIGINAL_BYTES_T], *, current_model: _ORIGINAL_BYTES_T | None = None
) -> bytes:
    """Original-byte mode: reject a changed model rather than silently discard edits."""
    if current_model is not None and current_model != parsed.model:
        message = "Original-byte export cannot represent edits; choose canonical export"
        raise ValueError(message)
    return parsed.source.data


def _problem(message: str, line: int | None = None, *, unsupported: bool = False) -> FormatProblem:
    return FormatProblem(
        "unsupported" if unsupported else "invalid",
        "unsupported_construct" if unsupported else "malformed_record",
        message,
        line,
    )


def _number(token: str, line: int) -> Decimal:
    clean = token.strip()
    if _NUMBER.fullmatch(clean) is None:
        message = f"Invalid numeric token {token!r}"
        raise _problem(message, line)
    try:
        return decimal_number(clean)
    except ValueError as exc:
        raise _problem(str(exc), line) from exc


def _integer(token: str, line: int, *, minimum: int = 0, maximum: int = 1_000_000) -> int:
    value = _number(token, line)
    if value != value.to_integral_value() or not minimum <= value <= maximum:
        message = f"Expected integer in [{minimum}, {maximum}]: {token!r}"
        raise _problem(message, line)
    return int(value)


def _raw_records(lines: tuple[str, ...], start: int) -> list[tuple[int, str]]:
    return [
        (index + 1, line.strip())
        for index, line in enumerate(lines[start:], start=start)
        if line.strip() and not _is_comment(line)
    ]


def _is_comment(line: str) -> bool:
    stripped = line.lstrip()
    return stripped == "C" or stripped.startswith(("C ", "C\t"))


def _csv(line: str, location: int) -> list[str]:
    tokens = [token.strip() for token in line.split(",")]
    if tokens and not tokens[-1]:
        tokens.pop()
    if not tokens or any(not token for token in tokens):
        message = "Missing or empty comma-separated numeric field"
        raise _problem(message, location)
    return tokens


def _terminated(
    records: list[tuple[int, str]],
    start: int,
    category: str,
    *,
    storage_table: bool = False,
    signed: bool = False,
    allow_tabs: bool = False,
) -> tuple[tuple[Decimal, ...], int, tuple[SourceSpan, ...]]:
    """Read a complete sentinel-delimited sequence without absorbing following records."""
    values: list[Decimal] = []
    spans: list[SourceSpan] = []
    for index in range(start, len(records)):
        line, raw = records[index]
        if allow_tabs and "," not in raw:
            raw = re.sub(r"\t+", ",", raw)
        tokens = _storage_fields(raw) if storage_table else _csv(raw, line)
        for token_index, token in enumerate(tokens):
            value = _number(token, line)
            if value == -99:
                if not values or token_index != len(tokens) - 1:
                    message = f"Malformed -99 terminator in {category}"
                    raise _problem(message, line)
                return tuple(values), index + 1, tuple(spans)
            if value < 0 and not signed:
                message = f"Negative {category} value"
                raise _problem(message, line)
            if len(values) >= 100_000:
                message = f"Excessive {category} sequence length"
                raise _problem(message, line)
            values.append(value)
            spans.append(SourceSpan(category, line, token))
    message = f"Missing -99 terminator in {category}"
    raise _problem(message)


def _storage_fields(raw: str, *, data_prefix_fields: int = 0, ge_annotation: bool = False) -> list[str]:
    if ge_annotation:
        # GE 6.52 annotates counted numeric definitions after a comma.
        raw = re.split(r",\s*(?=[A-Za-z])", raw, maxsplit=1)[0]
    separator = r"\s*,\s*|\s+"
    parts = re.split(separator, raw, maxsplit=data_prefix_fields) if data_prefix_fields else [raw]
    # Table 5-2 permits whitespace separators and a comma annotation after -99.
    data = re.split(r"(?<![^,\s])-99\s*,", parts[-1], maxsplit=1)
    record = data[0] if len(data) == 1 else f"{data[0]}-99"
    return [*parts[:-1], *re.split(separator, record.removesuffix(",").strip())]


def _fixed_storage(
    records: list[tuple[int, str]], start: int, identifier: str, *, graphical: bool = False
) -> tuple[Storage, int, tuple[SourceSpan, ...]]:
    control_line = records[start][0]
    if start + 3 >= len(records) or records[start + 1][0] != control_line + 1:
        message = "Storage needs its name on the next physical record and a relationship definition"
        raise _problem(message, control_line)
    name_line, name = records[start + 1]
    flag_line, raw = records[start + 2]
    # The discharge flag and signed drawdown precede any terminator.
    fields = _storage_fields(raw, data_prefix_fields=2, ge_annotation=graphical)
    flag = _integer(fields[0], flag_line)
    if flag not in (0, 1, 2, 3):
        message = "Only discharge flags 0, 1, 2 and 3 are characterised for fixed storage source import"
        raise _problem(message, flag_line, unsupported=True)
    if len(fields) != (5 if flag == 0 else 3):
        message = "Storage needs drawdown and its flag-specific relationship definition"
        raise _problem(message, flag_line)
    if graphical and flag == 2 and _integer(fields[2], flag_line) == 0:
        message = "Graphical flag-2 storage with zero spillways has no typed pipe-only profile"
        raise _problem(message, flag_line, unsupported=True)
    storage, stop, table_spans = _storage_discharge(
        records, start + 3, identifier, name, flag_line, flag, fields, graphical=graphical
    )
    relation, following, elevation_spans = _storage_elevation(records, stop, graphical=graphical)
    initial = _number(fields[1], flag_line)
    try:
        drawdown: VolumeDrawdown | InitialStorageElevation | None = None
        if initial < 0:
            drawdown = VolumeDrawdown(initial.copy_abs())
        elif initial > 0:
            drawdown = InitialStorageElevation(initial)
        storage = replace(storage, drawdown=drawdown, elevation_storage=relation)
    except (TypeError, ValueError) as exc:
        raise _problem(str(exc), flag_line) from exc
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
        raise _problem(message, records[-1][0])
    line, raw = records[start]
    fields = _storage_fields(raw, ge_annotation=graphical)
    flag = _integer(fields[0], line)
    if flag not in (0, 1, 2):
        message = "Uncharacterised elevation-storage relation flag"
        raise _problem(message, line, unsupported=True)
    lengths = {0: 2, 1: 2, 2: 5}
    if len(fields) != lengths[flag] or (flag != 1 and _number(fields[-1], line) != -99):
        message = "Malformed elevation-storage definition"
        raise _problem(message, line)
    try:
        if flag == 0:
            return None, start + 1, ()
        if flag == 2:
            a, b, datum = (_number(token, line) for token in fields[1:4])
            return (
                StorageElevationFormula(a, b, datum),
                start + 1,
                tuple(SourceSpan("storage_elevation_formula", line, token) for token in fields[1:4]),
            )
        count = _integer(fields[1], line, minimum=2, maximum=50_000)
        values, stop, spans = _terminated(
            records, start + 1, "storage_elevation_table", storage_table=True, signed=True
        )
        if len(values) != 2 * count:
            message = "Elevation-storage table pair count differs"
            raise _problem(message, line)
        return StorageElevationTable(tuple(zip(values[::2], values[1::2], strict=True))), stop, spans
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise _problem(str(exc), line) from exc


def _free_weirs(values: tuple[Decimal, ...], coefficient: Decimal) -> tuple[FreeWeir, ...]:
    return tuple(FreeWeir(h, length, coefficient) for h, length in zip(values[::2], values[1::2], strict=True))


def _read_pipe_group(
    values: tuple[Decimal, ...],
    entrance: Decimal,
    bend: Decimal,
    outlet_line: int,
) -> PipeOutlet:
    length, grade, invert, count, diameter = values
    if count != count.to_integral_value():
        message = "Pipe count in each group must be an integer"
        raise _problem(message, outlet_line)
    return PipeOutlet(length, grade, invert, int(count), diameter, entrance, bend)


def _combined_outlet_rows(
    records: list[tuple[int, str]], start: int, count: int, *, graphical: bool
) -> tuple[tuple[Decimal, ...], int, int, tuple[SourceSpan, ...]]:
    line, raw = records[start]
    fields = _storage_fields(raw, ge_annotation=graphical)
    if len(fields) == 2 * count + 4:
        dimensions = tuple(_number(token, line) for token in fields[:-1])
        groups = _integer(fields[-1], line, minimum=1, maximum=MAX_FIXED_OUTLETS)
        spans = tuple(SourceSpan("combined_outlet", line, token) for token in fields)
        return dimensions, groups, start + 1, spans
    if not graphical or start + count >= len(records):
        message = "Combined storage needs weir dimensions, coefficient, pipe losses and a group count"
        raise _problem(message, line)
    rows = tuple(
        (row_line, _storage_fields(raw, ge_annotation=True)) for row_line, raw in records[start : start + count + 1]
    )
    if tuple(len(tokens) for _, tokens in rows) != (2,) * count + (4,):
        message = "Combined storage spillway rows and separate pipe header do not match the declared count"
        raise _problem(message, line)
    pipe_line, pipe_fields = rows[-1]
    groups = _integer(pipe_fields[-1], pipe_line, minimum=1, maximum=MAX_FIXED_OUTLETS)
    spans = tuple(SourceSpan("combined_outlet", row_line, token) for row_line, tokens in rows for token in tokens)
    return tuple(_number(span.source_text, span.line) for span in spans[:-1]), groups, start + count + 1, spans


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
    count = _integer(weir_count, line, minimum=1, maximum=MAX_FIXED_OUTLETS)
    dimensions, pipe_count, pipe_start, outlet_spans = _combined_outlet_rows(records, start, count, graphical=graphical)
    outlet_line = records[start][0]
    values, stop, spans = _terminated(records, pipe_start, "pipe_group", storage_table=True, signed=True)
    if len(values) != 5 * pipe_count or stop >= len(records):
        message = "Pipe group data must match the declared group count and contain five operands per group"
        raise _problem(message, outlet_line)
    if pipe_start > start + 1 and (
        stop != pipe_start + pipe_count + 1
        or any(len(_storage_fields(raw)) != 5 for _, raw in records[pipe_start : stop - 1])
        or _storage_fields(records[stop - 1][1]) != ["-99"]
    ):
        message = "Native pipe group rows require five operands each and a separate -99 terminator"
        raise _problem(message, outlet_line)
    coefficient, entrance, bend = dimensions[-3:]
    weirs = _free_weirs(dimensions[:-3], coefficient)
    pipes = tuple(_read_pipe_group(values[i : i + 5], entrance, bend, outlet_line) for i in range(0, len(values), 5))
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
            if _number(fields[4], line) != -99:
                message = "Parametric storage coefficients must be followed by -99"
                raise _problem(message, line)
            storage = Storage(identifier, "parametric", name, ks=_number(fields[2], line), ms=_number(fields[3], line))
            return (
                storage,
                start,
                (SourceSpan("storage_ks", line, fields[2]), SourceSpan("storage_ms", line, fields[3])),
            )
        if flag == 2:
            return _combined_storage(records, start, identifier, name, line, fields[2], graphical=graphical)
        if flag == 3:
            count = _integer(fields[2], line, minimum=1, maximum=MAX_FIXED_OUTLETS)
            values, stop, spans = _terminated(records, start, "free_weir", storage_table=True, signed=True)
            if len(values) != 2 * count + 1 or stop >= len(records):
                message = (
                    "Weir count must match crest/length pairs followed by one coefficient and elevation-storage data"
                )
                raise _problem(message, line)
            weirs = _free_weirs(values[:-1], values[-1])
            return Storage(identifier, "weir", name, weir=weirs[0], additional_weirs=weirs[1:]), stop, spans
        count = _integer(fields[2], line, minimum=2, maximum=50_000)
        values, stop, spans = _terminated(records, start, "storage_discharge", storage_table=True)
        if len(values) != 2 * count or stop >= len(records):
            message = "Storage table pair count differs or the elevation-relationship flag is missing"
            raise _problem(message, line)
        return Storage(identifier, "tabulated", name, tuple(zip(values[::2], values[1::2], strict=True))), stop, spans
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise _problem(str(exc), line) from exc


def parse_cmd_par(data: bytes) -> ParsedDocument[ParameterSet]:
    """Reuse S1's fixed-column CMD V2 inspector without accepting GUI .par."""
    source = SourceDocument.from_bytes(data)
    view = RorbSource(Path("<source.par>"), source.sha256, len(data), source.encoding, source.lines)
    inspection = inspect_cmd_parameters(view)
    if inspection.parameters is None:
        issue = inspection.diagnostics[0]
        raise FormatProblem(
            "unsupported" if inspection.status == "unsupported" else "invalid", issue.code, issue.message, issue.line
        )
    original = inspection.parameters
    try:
        model = ParameterSet(
            original.catchment_reference,
            original.storm_reference,
            original.lumped_kc,
            original.verbosity,
            original.loss_model,
            original.num_isa,
            original.num_bursts,
            tuple(RoutingValue(item.isa, item.kc, item.m) for item in original.routing),
            tuple(LossValue(item.isa, item.burst, item.initial_loss_mm, item.continuing) for item in original.losses),
        )
    except ValueError as exc:
        raise _problem(str(exc)) from exc
    spans = tuple(SourceSpan(field.label.strip(), field.line, field.value) for field in inspection.fields)
    return ParsedDocument("cmd_v2", source, model, spans)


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
        raise _problem(message, unsupported=True)
    for section, following in pairwise(_GRAPHICAL_SECTIONS[:4]):
        indices = [index for index, line in enumerate(header) if line.strip() == f"C {section}"]
        if len(indices) != 1 or indices[0] + 1 >= len(header):
            message = f"Missing graphical {section} count"
            raise _problem(message)
        location = indices[0] + 1
        record = header[location].strip()
        if not record.startswith("C "):
            message = f"Malformed graphical {section} count"
            raise _problem(message, location + 1)
        count = _integer(record[2:].strip(), location + 1, maximum=100_000)
        if version == "6.49" and section != "#IMPERVIOUS FRACTION COMMENTS":
            end = next(i for i, line in enumerate(header) if line.strip() == f"C {following}")
            payload = [line for line in header[location + 1 : end] if line.strip() not in ("C", "")]
            if len(payload) != count or not all(_is_comment(line) for line in payload):
                message = f"Graphical {section} count does not match its comment records"
                raise _problem(message, location + 1, unsupported=True)
        elif count:
            message = f"Graphical {section} content is not characterised"
            raise _problem(message, location + 1, unsupported=True)
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    # GE 6.45 F F and GE 6.52 T T have separate bounded annotated profiles.
    # A characterised image reference is retained as text, never opened.
    pattern = r"C\s+[TF]\s+F" if version == "6.45" else r"C\s+T\s+F"
    record = header[index + 1].strip() if index + 1 < len(header) else ""
    reference_652 = version == "6.52" and bool(record) and _background_652_reference(header)
    if not reference_652 and re.fullmatch(pattern, record) is None:
        message = f"Uncharacterised RORB_GE {version} background-image flags"
        raise _problem(message, index + 2, unsupported=True)
    next_section = next((i for i in range(index + 2, len(header)) if header[i].strip().startswith("C #")), len(header))
    if any(line.strip() not in ("", "C") for line in header[index + 2 : next_section]):
        message = "Background-image asset payload is not characterised"
        raise _problem(message, index + 3, unsupported=True)


def _graphical(lines: tuple[str, ...]) -> tuple[int, tuple[str, ...]]:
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
        raise _problem(message, unsupported=True)
    if len(boundaries) != 1 or versions[0][0] >= boundaries[0]:
        message = "Missing or repeated RORB_GE completion marker"
        raise _problem(message)
    end = boundaries[0]
    header = lines[: end + 1]
    version = versions[0][1].split()[-1]
    if version != "002":
        _validate_graphical_sections(header, version)
    for section in ("#NODES", "#REACHES", "#STORAGES", "#INFLOW/OUTFLOW"):
        markers = [index for index, line in enumerate(header) if line.strip() == f"C {section}"]
        if len(markers) != 1 or markers[0] + 1 >= len(header):
            message = f"Missing or repeated graphical {section} section"
            raise _problem(message)
        count_line = header[markers[0] + 1].strip()
        if not count_line.startswith("C "):
            message = f"Malformed graphical {section} count"
            raise _problem(message, markers[0] + 2)
        count = _integer(count_line[2:].strip(), markers[0] + 2, maximum=100_000)
        if count > 0 and (
            (section == "#INFLOW/OUTFLOW" and (version != "6.52" or _background_652_reference(header)))
            or (section == "#STORAGES" and version != "6.52")
        ):
            message = f"Graphical {section} feature is not characterised"
            raise _problem(message, markers[0] + 2, unsupported=True)
    if version in ("6.49", "6.52") or (version == "6.45" and _background_645(header)):
        _validate_empty_graphical_sections(header, version)
    return end, header


def _background_645(header: tuple[str, ...]) -> bool:
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    return header[index + 1].split() == ["C", "F", "F"]


def _background_652_reference(header: tuple[str, ...]) -> bool:
    """Recognise the observed single-record Windows WMF reference without resolving it."""
    index = next(i for i, line in enumerate(header) if line.strip() == "C #BACKGROUND IMAGE")
    pattern = r'C\s+T\s+T\s+[A-Za-z]:\\[^<>\x00-\x1f:"|?*]+\.wmf'
    return re.fullmatch(pattern, header[index + 1].strip()) is not None


def _validate_empty_graphical_sections(header: tuple[str, ...], version: str) -> None:
    """A zero declared count cannot hide an additional graphical payload."""
    if any(line.strip() and not _is_comment(line) for line in header[1:]):
        message = f"GE {version} graphical envelope must contain only comment records"
        raise _problem(message, unsupported=True)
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
            and _integer(header[start + 1].split()[1], start + 2)
        ):
            continue
        stop = markers[index + 1][0] if index + 1 < len(markers) else len(header) - 1
        if any(line.strip() not in ("", "C") for line in header[start + 2 : stop]):
            message = f"Uncharacterised GE {version} payload in empty {section} section"
            raise _problem(message, start + 3, unsupported=True)


_GRAPHICAL_TRANSFER_COLUMNS = (1, 8, 29, 35, 41, 44, 47, 53, 56, 65, 80, 95, 110, 125, 131, 134, 137)
_GRAPHICAL_TRANSFER_CODES = {(0, 1, 0): 19, (0, 0, 0): 19, (1, 0, 2): 19, (1, 1, 2): 9}


@dataclass(frozen=True, slots=True)
class _GraphicalTransfer:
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
        raise _problem(message, line, unsupported=True)
    return _number(raw[2:17], line), _number(raw[17:32], line), _number(raw[32:47], line)


def _graphical_transfer(rows: list[tuple[int, str]], ordinal: int) -> _GraphicalTransfer:
    (line, header), x_axis, y_axis = rows
    if len(header) != _GRAPHICAL_TRANSFER_COLUMNS[-1] or not header.startswith("C "):
        message = "Uncharacterised GE 6.52 graphical transfer header width"
        raise _problem(message, line, unsupported=True)
    fields = [header[start:stop].strip() for start, stop in pairwise(_GRAPHICAL_TRANSFER_COLUMNS)]
    identity, label = fields[:2]
    upstream, downstream, printed, definition, count, direction, reuse = (
        _integer(token, line) for token in fields[2:9]
    )
    formula_fields = tuple(_number(token, line) for token in fields[9:13])
    code = _GRAPHICAL_TRANSFER_CODES.get((definition, direction, count))
    point_order = (upstream, downstream) if direction else (downstream, upstream)
    if (
        identity != str(ordinal)
        or not label
        or code is None
        or point_order[0] != 0
        or point_order[1] == 0
        or printed != (code == 19)
        or reuse
        or any(_integer(value, line) for value in fields[13:])
        or (definition == 0 and any(formula_fields))
        or min(formula_fields[0], formula_fields[2], formula_fields[3]) < 0
    ):
        message = "Uncharacterised GE 6.52 graphical transfer declaration, endpoint or diagnostic flag"
        raise _problem(message, line, unsupported=True)
    internal = 2 if direction else 0
    coordinates = _transfer_axis(x_axis)[internal], _transfer_axis(y_axis)[internal]
    return _GraphicalTransfer(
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


def _graphical_transfers(header: tuple[str, ...]) -> tuple[_GraphicalTransfer, ...]:
    marker = next(i for i, line in enumerate(header) if line.strip() == "C #INFLOW/OUTFLOW")
    count = _integer(header[marker + 1].split()[1], marker + 2)
    if not count:
        return ()
    rows = [
        (i + 1, raw.rstrip())
        for i, raw in enumerate(header[marker + 2 : -1], marker + 2)
        if raw.strip() not in ("", "C")
    ]
    if count not in (1, 2) or len(rows) != count * 3:
        message = "For the GE 6.52 #INFLOW/OUTFLOW feature, the transfer count must match one or two three-record declarations"
        raise _problem(message, marker + 2, unsupported=True)
    return tuple(_graphical_transfer(rows[i * 3 : i * 3 + 3], i + 1) for i in range(count))


@dataclass(frozen=True, slots=True)
class _GraphicalStorage:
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


def _graphical_storage(header: tuple[str, ...]) -> tuple[_GraphicalStorage, ...]:
    marker = next(i for i, row in enumerate(header) if row.strip() == "C #STORAGES")
    count = _integer(header[marker + 1].split()[1], marker + 2)
    if count == 0:
        return ()
    end = next(i for i in range(marker + 2, len(header)) if header[i].strip() == "C #INFLOW/OUTFLOW")
    rows = [(i + 1, row) for i, row in enumerate(header[marker + 2 : end], marker + 2) if row.strip() not in ("C", "")]
    message = "Uncharacterised GE 6.52 graphical storage declaration"
    if count not in (1, 2) or not rows:
        raise _problem(message, marker + 3, unsupported=True)
    boundaries = [0]
    if count == 2:
        boundaries.extend(
            i for i, (_, row) in enumerate(rows[1:], 1) if len(row.rstrip()) == 125 and row.split()[1] == "2"
        )
    if len(boundaries) != count:
        raise _problem(message, marker + 3, unsupported=True)
    stops = (*boundaries[1:], len(rows))
    declarations = tuple(
        _graphical_storage_declaration(rows[start:stop], str(index))
        for index, (start, stop) in enumerate(zip(boundaries, stops, strict=True), 1)
    )
    if len({item.inlet for item in declarations}) != count:
        message = "Graphical storage declarations require distinct inlets"
        raise _problem(message, marker + 3, unsupported=True)
    if count == 2 and (
        {(item.flag, item.code) for item in declarations} != {(0, 16), (1, 6)}
        or any(item.relationships.elevation is not None for item in declarations)
    ):
        message = "Uncharacterised GE 6.52 two-storage relationship or diagnostic layout"
        raise _problem(message, marker + 3, unsupported=True)
    return declarations


def _graphical_storage_declaration(rows: list[tuple[int, str]], identity: str) -> _GraphicalStorage:
    line, raw = rows[0]
    fields = raw.split()[1:]
    message = "Uncharacterised GE 6.52 graphical storage declaration"
    if len(fields) < 14 or fields[0] != identity:
        raise _problem(message, line, unsupported=True)
    name = " ".join(fields[1:-13])
    values = tuple(_number(token, line) for token in fields[-13:])
    inlet, outlet = (_integer(token, line, minimum=1) for token in fields[-13:-11])
    flag = _integer(fields[-8], line, maximum=3)
    count_weirs = _integer(fields[-6], line, maximum=MAX_FIXED_OUTLETS)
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
        raise _problem(message, line, unsupported=True)
    continuation = tuple(SourceSpan("graphical_storage_record", row_line, row) for row_line, row in rows[1:])
    data = tuple(tuple(_number(token, span.line) for token in span.source_text.split()[1:]) for span in continuation)
    try:
        if not native_width:
            _validate_compact_graphical_storage(data, count_weirs, flag, line)
        relationships = _graphical_storage_rows(data, count_weirs, flag, line)
    except RorbFormatError:
        raise
    except ValueError as exc:
        raise _problem(str(exc), line, unsupported=True) from exc
    return _GraphicalStorage(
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
            raise _problem(message, line, unsupported=True)
        return
    if len(rows) != count + 5 or any(rows[count][1:]) or rows[count + 1] != (0, 0, 1, 0, 0, 0, 0):
        raise _problem(message, line, unsupported=True)


def _graphical_pair_rows(
    rows: tuple[tuple[Decimal, ...], ...], count: Decimal, line: int
) -> tuple[tuple[Decimal, Decimal], ...]:
    if count < 2 or len(rows) != 2 or any(len(row) != count for row in rows):
        message = "Graphical storage continuation differs from its declared relationship count"
        raise _problem(message, line, unsupported=True)
    first, second = rows
    return tuple(zip(first, second, strict=True))


def _graphical_storage_elevation(
    relation: tuple[Decimal, ...], rows: tuple[tuple[Decimal, ...], ...], line: int
) -> StorageElevationTable | StorageElevationFormula | None:
    a, b, datum = relation[3:6]
    selector = relation[2]
    if not rows or len(rows[0]) != 1:
        message = "Graphical storage continuation omits its elevation count"
        raise _problem(message, line, unsupported=True)
    count = rows[0][0]
    if selector == 1:
        return StorageElevationTable(_graphical_pair_rows(rows[1:], count, line))
    if selector in (0, 2) and count == 0 and len(rows) == 1:
        return StorageElevationFormula(a, b, datum) if selector == 2 else None
    message = "Graphical storage continuation differs from its declared elevation layout"
    raise _problem(message, line, unsupported=True)


def _graphical_storage_rows(
    rows: tuple[tuple[Decimal, ...], ...], count: int, flag: int, line: int
) -> _GraphicalStorageRelations:
    message = "Graphical storage continuation differs from its declared outlet and elevation layout"
    if len(rows) < count + 3 or any(len(row) != 2 for row in rows[:count]) or len(rows[count]) != 4:
        raise _problem(message, line, unsupported=True)
    coefficient, entrance, bend, group_value = rows[count]
    groups = _integer(str(group_value), line, maximum=MAX_FIXED_OUTLETS)
    pipe_rows = rows[count + 1 : count + 1 + groups]
    tail = rows[count + 1 + groups :]
    if any(len(row) != 5 for row in pipe_rows) or len(pipe_rows) != groups or not tail or len(tail[0]) != 7:
        raise _problem(message, line, unsupported=True)
    weir_values = tuple(value for row in rows[:count] for value in row)
    weirs = _free_weirs(weir_values, coefficient)
    pipes = tuple(_read_pipe_group(row, entrance, bend, line) for row in pipe_rows) if flag == 2 else ()
    if flag == 2 and not pipes:
        raise _problem(message, line, unsupported=True)
    relation = tail[0]
    if flag == 2 and not count and rows[0] == (0, 0, 0, 1) and tail == ((0, 0, 1, 0, 0, 0, 0), (0,)):
        # Retain the existing pipe-only source discriminator. The computational
        # selector rejects zero-spillway flag 2 before a model can be constructed.
        return _GraphicalStorageRelations((), pipes, None, (), None)
    sq_count = relation[-1]
    pairs = _graphical_pair_rows(tail[1:3], sq_count, line) if sq_count else ()
    if flag == 1 and not pairs:
        raise _problem(message, line, unsupported=True)
    elevation = _graphical_storage_elevation(relation, tail[3:] if sq_count else tail[1:], line)
    if flag in (2, 3) and elevation is None:
        raise _problem(message, line, unsupported=True)
    ks_ms = (relation[0], relation[1]) if flag == 0 else None
    return _GraphicalStorageRelations(weirs, pipes, ks_ms, pairs if flag == 1 else (), elevation)


def _check_graphical_storage_control(
    declaration: _GraphicalStorage, records: list[tuple[int, str]], cursor: int, code: int | str
) -> None:
    line, name = records[cursor + 1]
    flag_line, raw = records[cursor + 2]
    fields = _storage_fields(raw, data_prefix_fields=2, ge_annotation=True)
    if code != declaration.code or (declaration.name and name != declaration.name):
        message = "Computational storage code or name disagrees with the graphical declaration"
        raise _problem(message, line, unsupported=True)
    if (
        len(fields) < 2
        or _integer(fields[0], flag_line) != declaration.flag
        or _number(fields[1], flag_line) != declaration.initial
    ):
        message = "Computational storage flag or drawdown disagrees with the graphical declaration"
        raise _problem(message, flag_line, unsupported=True)


def _storage_declaration_for_control(
    remaining: list[_GraphicalStorage], records: list[tuple[int, str]], cursor: int, code: int | str
) -> _GraphicalStorage:
    line = records[cursor][0]
    if cursor + 3 >= len(records):
        message = "Storage needs its name on the next physical record and a relationship definition"
        raise _problem(message, line)
    name = records[cursor + 1][1]
    candidates = remaining if len(remaining) == 1 else [item for item in remaining if item.name == name]
    if len(candidates) != 1:
        message = "Computational storage does not identify a unique graphical declaration"
        raise _problem(message, line, unsupported=True)
    declaration = candidates[0]
    _check_graphical_storage_control(declaration, records, cursor, code)
    remaining.remove(declaration)
    return declaration


def _check_graphical_storage(declaration: _GraphicalStorage, storage: Storage, line: int) -> None:
    weirs = () if storage.weir is None else (storage.weir, *storage.additional_weirs)
    pipes = () if storage.pipe is None else (storage.pipe, *storage.additional_pipes)
    ks_ms = None if storage.ks is None or storage.ms is None else (storage.ks, storage.ms)
    actual = _GraphicalStorageRelations(weirs, pipes, ks_ms, storage.storage_discharge, storage.elevation_storage)
    if actual != declaration.relationships:
        message = "Graphical and computational storage definitions disagree"
        raise _problem(message, line, unsupported=True)


def _is_node_text(tokens: list[str]) -> bool:
    return (
        len(tokens) >= 2 and tokens[0] == "C" and _NUMBER.fullmatch(tokens[1]) is None and not tokens[1].startswith("#")
    )


def _graphical_node_records(
    header: tuple[str, ...], start: int, end: int, *, ge649: bool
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
        if len(tokens) >= 13 and tokens[0] == "C" and _NUMBER.fullmatch(tokens[1]) is not None:
            if area_comment:
                message = "Missing GE 6.49 node area comment"
                raise _problem(message, i + 1, unsupported=True)
            records.append((i, raw))
            annotated = False
            area_comment = ge649 and tokens[-1] == "1"
        elif area_comment and len(tokens) == 2 and tokens[0] == "C":
            _number(tokens[1], i + 1)
            area_comment = False
        elif records and not annotated and _is_node_text(tokens):
            annotated = True
        else:
            message = "Uncharacterised or unattached #NODES graphical record"
            raise _problem(message, i + 1, unsupported=True)
    if area_comment:
        message = "Missing GE 6.49 node area comment"
        raise _problem(message, end, unsupported=True)
    return tuple(records)


def _coordinate_component_count(tokens: tuple[str, ...], line: int) -> int:
    """Validate numerical coordinate continuations without creating reach records."""
    for token in tokens[1:]:
        _number(token, line)
    return len(tokens) - 1


def _graphic_entity_rows(
    header: tuple[str, ...], section: str, *, columns: int, coordinate_points_max: int = 1, ge649: bool = False
) -> tuple[tuple[int, tuple[str, ...]], ...]:
    """Read characterised graphical header records, not computational topology."""
    marker = next((i for i, line in enumerate(header) if line.strip() == f"C {section}"), None)
    if marker is None:
        message = f"Missing graphical {section} section"
        raise _problem(message)
    count = _integer(header[marker + 1].strip()[2:].strip(), marker + 2)
    end = next(
        (i for i in range(marker + 2, len(header)) if header[i].strip().startswith("C #")),
        len(header) - 1,
    )
    rows: list[tuple[int, tuple[str, ...]]] = []
    reach_coordinate_components = 0
    coordinate_rows = 0
    records = (
        _graphical_node_records(header, marker + 2, end, ge649=ge649)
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
                raise _problem(message, i + 1)
            reach_coordinate_components += _coordinate_component_count(tokens, i + 1)
            coordinate_rows -= int(ge649)
            continue
        if len(tokens) < columns or tokens[0] != "C":
            message = f"Uncharacterised {section} graphical record"
            raise _problem(message, i + 1, unsupported=True)
        if section == "#REACHES" and reach_coordinate_components % 2:
            message = "Graphical reach coordinate continuations need complete x/y pairs"
            raise _problem(message, i + 1)
        _integer(tokens[1], i + 1, minimum=1)
        rows.append((i + 1, tokens))
        coordinate_rows = 2 if ge649 and section == "#REACHES" else 0
        reach_coordinate_components = 0
    if section == "#REACHES" and (coordinate_rows or reach_coordinate_components % 2):
        message = "Graphical reach coordinate continuations need complete x/y pairs"
        raise _problem(message, end)
    if len(rows) != count or tuple(_integer(tokens[1], line, minimum=1) for line, tokens in rows) != tuple(
        range(1, count + 1)
    ):
        message = f"RORB_GE {section} count or graphical IDs are inconsistent"
        raise _problem(message)
    return tuple(rows)


def _validate_645_print_flags(header: tuple[str, ...]) -> tuple[tuple[SourceSpan, ...], bool]:
    """Validate ordinary node flags; multiple prints require later vector binding."""
    nodes = _graphic_entity_rows(header, "#NODES", columns=13)
    reaches = _graphic_entity_rows(header, "#REACHES", columns=11)
    if not nodes or not reaches:
        message = "RORB_GE 6.45 requires graphical nodes and reaches"
        raise _problem(message)
    spans: list[SourceSpan] = []
    outlets = print_count = 0
    for line, tokens in nodes:
        _number(tokens[2], line)
        _number(tokens[3], line)
        _number(tokens[4], line)
        _integer(tokens[5], line, maximum=1)
        _integer(tokens[7], line, maximum=len(nodes))
        _number(tokens[-5], line)
        fi = _number(tokens[-4], line)
        if not Decimal(0) <= fi <= Decimal(1):
            message = "Graphical node impervious fraction must be between zero and one"
            raise _problem(message, line)
        native_print = _integer(tokens[-3], line, maximum=999)
        excess = _integer(tokens[-2], line, maximum=999)
        _integer(tokens[-1], line, maximum=999)
        end_flag = _integer(tokens[6], line, maximum=1)
        if excess != 0 or native_print not in (0, 70) or (end_flag == 1 and native_print != 70):
            message = "Only graphical node print 0/70 and zero excess are characterised; outlet requires print 70"
            raise _problem(message, line, unsupported=True)
        outlets += end_flag == 1
        print_count += native_print == 70
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
    if outlets != 1:
        message = "PR16 graphical header requires exactly one outlet print 70"
        raise _problem(message, unsupported=True)
    for line, tokens in reaches:
        # A blank inline name leaves nine required numerical suffix fields.
        # Validate those fields before relying on right-anchored flag offsets.
        for token in tokens[-9:]:
            _number(token, line)
        # Upstream ordinary writer sets reach translation, reach print and
        # comment to zero; other flag values need output/feature review.
        translation = _integer(tokens[-7], line)
        native_print = _integer(tokens[-5], line)
        if translation != 0 or native_print != 0:
            message = "Graphical reach translations/additional prints are outside PR16 export"
            raise _problem(message, line, unsupported=True)
        spans.append(SourceSpan("graphical_reach_id", line, tokens[1]))
    return tuple(spans), print_count > 1


@dataclass(frozen=True, slots=True)
class _GraphicalReach:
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
    attached = following[1:].strip() if _is_node_text(following.split()) else ""
    if _integer(tokens[5], line) != 0 or (inline and attached and inline != attached) or not (inline or attached):
        message = "Multiple graphical prints require unambiguous named non-source nodes"
        raise _problem(message, line, unsupported=True)
    return inline or attached


def _645_multiple_print_nodes(
    header: tuple[str, ...], nodes: dict[int, tuple[int, tuple[str, ...]]]
) -> dict[int, tuple[int, str]]:
    points = {
        node: (line, _645_print_label(header, line, tokens))
        for node, (line, tokens) in nodes.items()
        if _integer(tokens[-3], line) == 70
    }
    if len({label for _, label in points.values()}) != len(points):
        message = "Multiple graphical print labels must be distinct"
        raise _problem(message, unsupported=True)
    return points


def _645_multiple_print_reaches(
    header: tuple[str, ...], nodes: dict[int, tuple[int, tuple[str, ...]]], outlet: int
) -> dict[Decimal, _GraphicalReach]:
    """Use exact, unique reach lengths plus endpoints, not graphical record order."""
    reaches: dict[Decimal, _GraphicalReach] = {}
    starts: set[int] = set()
    for line, tokens in _graphic_entity_rows(header, "#REACHES", columns=11):
        start = _integer(tokens[-9], line, minimum=1, maximum=len(nodes))
        finish = _integer(tokens[-8], line, minimum=1, maximum=len(nodes))
        node_line, node_tokens = nodes[start]
        if _integer(tokens[-6], line) != 1 or start == finish or _integer(node_tokens[7], node_line) != finish:
            message = "Multiple graphical prints require consistent directed natural reaches"
            raise _problem(message, line, unsupported=True)
        length = _number(tokens[-4], line)
        if length in reaches or start in starts:
            message = "Multiple graphical prints require unique reach lengths and downstream edges"
            raise _problem(message, line, unsupported=True)
        starts.add(start)
        reaches[length] = _GraphicalReach(tokens[1], line, start, finish)
    if starts != set(nodes) - {outlet}:
        message = "Multiple graphical prints require one downstream reach per non-outlet node"
        raise _problem(message, unsupported=True)
    return reaches


def _645_print_span(
    node: int | None,
    point: PrintLocation,
    remaining: dict[int, tuple[int, str]],
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    *,
    code: int | FractionalControlCode = 7,
) -> SourceSpan:
    if node is None or node not in remaining:
        message = "Code 7 does not bind a remaining graphical print node"
        raise _problem(message, unsupported=True)
    line, label = remaining.pop(node)
    expected = 71 if code == "7.1" else 72 if code == "7.2" else 70
    if _integer(nodes[node][1][-3], line) != expected:
        message = "Computational print code disagrees with the graphical print flag"
        raise _problem(message, line, unsupported=True)
    if point.label != ("" if code == "7.1" else label):
        message = "Code-7 location does not match the graphical print node label"
        raise _problem(message, line, unsupported=True)
    return SourceSpan(f"{point.identifier}_graphical_node_id", line, nodes[node][1][1])


def _bind_645_multiple_prints(
    header: tuple[str, ...], model: CatchmentModel, *, bind_source_areas: bool = False
) -> tuple[SourceSpan, ...]:
    """Validate a bounded ordinary explicit-reach multi-print vector against its drawing.

    The already validated computational vector remains authoritative and unchanged.
    The drawing supplies independent endpoint and label checks; unsupported or
    non-unique mappings fail closed.
    """
    if model.reach_mode != "explicit_reach_types" and not bind_source_areas:
        message = "Multiple graphical prints are characterised only for explicit natural reaches"
        raise _problem(message, unsupported=True)
    nodes = {
        _integer(tokens[1], line): (line, tokens) for line, tokens in _graphic_entity_rows(header, "#NODES", columns=13)
    }
    if bind_source_areas and any(_number(tokens[-4], line) != 0 for line, tokens in nodes.values()):
        message = "Graphical impervious fractions disagree with the explicit zero table"
        raise _problem(message, unsupported=True)
    outlet = next(node for node, (line, tokens) in nodes.items() if _integer(tokens[6], line) == 1)
    points = _645_multiple_print_nodes(header, nodes)
    if len(model.print_locations) == 1 and not model.print_locations[0].label and len(points) == 2 and outlet in points:
        (upstream,) = points.keys() - {outlet}
        line, tokens = nodes[upstream]
        if _integer(tokens[7], line) == outlet:
            # A saved drawing can select the last two nodes while its vector
            # explicitly prints only the unnamed outlet. Verify that outlet
            # in the same directed walk without adding the drawing-only print.
            points = {outlet: (points[outlet][0], "")}
    if len(points) != len(model.print_locations):
        message = "Graphical print count differs from the ordinary code-7 vector"
        raise _problem(message, unsupported=True)
    by_length = _645_multiple_print_reaches(header, nodes, outlet)
    edges: dict[str, _GraphicalReach] = {}
    for reach in model.reaches:
        edge = by_length.pop(reach.length_km, None)
        if edge is None:
            message = "Computational reach has no unique exact graphical length match"
            raise _problem(message, unsupported=True)
        edges[reach.identifier] = edge
    if by_length:
        message = "Multiple graphical prints do not exhaust the drawing at the terminal outlet"
        raise _problem(message, unsupported=True)
    source_spans = _645_source_area_spans(model, nodes, edges) if bind_source_areas else ()
    return (*source_spans, *_walk_graphical_prints(model, nodes, points, edges, outlet))


def _645_source_area_spans(
    model: CatchmentModel, nodes: dict[int, tuple[int, tuple[str, ...]]], edges: dict[str, _GraphicalReach]
) -> tuple[SourceSpan, ...]:
    areas = {area.identifier: area for area in model.subareas}
    return tuple(
        _annotated_source_area_span(areas[step.subarea_id], *nodes[edges[step.reach_id].start])
        for step in model.controls
        if step.reach_id is not None and step.subarea_id is not None
    )


def _take_graphical_reach(
    edges: dict[str, _GraphicalReach],
    reach_id: str,
    running: int | None,
    source_nodes: set[int],
    *,
    consumes_source: bool,
    aliases: dict[int, int] | None = None,
) -> _GraphicalReach:
    edge = edges.pop(reach_id, None)
    if edge is None:
        message = "Computational reach has no remaining graphical binding"
        raise _problem(message, unsupported=True)
    start = edge.start if aliases is None else aliases.get(edge.start, edge.start)
    if (running is not None and running != start) or (consumes_source != (edge.start in source_nodes)):
        message = "Computational reach does not follow the graphical running node and source role"
        raise _problem(message, edge.line, unsupported=True)
    return edge


def _take_graphical_translation(
    running: int | None, translations: dict[int, _GraphicalReach], source_nodes: set[int], step: ControlStep
) -> _GraphicalReach:
    """Bind the characterised translation-only graphical edge, not a routed reach."""
    if running is None or running in source_nodes:
        message = "Graphical translation requires a running non-source node"
        raise _problem(message, unsupported=True)
    edge = translations.pop(running, None)
    if edge is None or edge.translation_marker != step.translation_increments:
        message = "Code-8 translation does not bind the characterised graphical edge and increment count"
        raise _problem(message, unsupported=True)
    return edge


def _graphical_connector_aliases(
    connectors: dict[int, _GraphicalReach], nodes: dict[int, tuple[int, tuple[str, ...]]]
) -> dict[int, int]:
    """Follow zero-length drawing connections to their directed endpoints."""
    downstream = {edge.start: edge.finish for edge in connectors.values()}
    aliases: dict[int, int] = {}
    for edge in connectors.values():
        line, tokens = nodes[edge.start]
        if _integer(tokens[5], line) != 0:
            message = "Drawing-only connector cannot consume a computational source"
            raise _problem(message, edge.line, unsupported=True)
        path: set[int] = set()
        node = edge.start
        while node in downstream and node not in aliases:
            if node in path:
                message = "Graphical connector chain contains a directed cycle"
                raise _problem(message, edge.line, unsupported=True)
            path.add(node)
            node = downstream[node]
        target = aliases.get(node, node)
        aliases.update(dict.fromkeys(path, target))
    return aliases


def _distributed_graphical_transfer_spans(
    controls: tuple[ControlStep, ...], edges: dict[str, _GraphicalReach], transfer: _GraphicalTransfer, index: int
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
    raise _problem(message, transfer.line, unsupported=True)


def _bind_graphical_transfer(
    model: CatchmentModel,
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    edges: dict[str, _GraphicalReach],
    remaining: list[_GraphicalTransfer],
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
        raise _problem(message, unsupported=True)
    transfer = matching[0]
    line, tokens = nodes[transfer.node]
    if transfer.coordinates != (_number(tokens[2], line), _number(tokens[3], line)):
        message = "Graphical transfer coordinates disagree with its declared physical node"
        raise _problem(message, transfer.line, unsupported=True)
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


def _walk_graphical_prints(  # noqa: C901 -- ordered reach, stack, storage, translation and print controls
    model: CatchmentModel,
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    points: dict[int, tuple[int, str]],
    edges: dict[str, _GraphicalReach],
    outlet: int,
    *,
    code_one_starts_branch: bool = False,
    storages: dict[str, _GraphicalStorage] | None = None,
    transfers: tuple[_GraphicalTransfer, ...] = (),
    translations: dict[int, _GraphicalReach] | None = None,
    aliases: dict[int, int] | None = None,
) -> tuple[SourceSpan, ...]:
    aliases = {} if aliases is None else aliases
    remaining_storages = {} if storages is None else storages.copy()
    source_nodes = {node for node, (line, tokens) in nodes.items() if _integer(tokens[5], line) == 1}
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
                raise _problem(message, unsupported=True)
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
                raise _problem(message, unsupported=True)
            stack.append(running)
            running = None
        elif step.code == 4:
            if running != stack.pop():
                message = "Computational confluence does not meet at one graphical node"
                raise _problem(message, unsupported=True)
        elif step.storage_id is not None:
            storage = remaining_storages.pop(step.storage_id, None)
            if storage is None or running != storage.inlet:
                message = "Computational storage does not follow the declared graphical inlet"
                raise _problem(message, storage.line if storage is not None else None, unsupported=True)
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
            spans.append(_645_print_span(node, point, points, nodes, code=step.code))
    if remaining_storages:
        message = "Graphical storage declaration has no remaining computational storage control"
        raise _problem(message, next(iter(remaining_storages.values())).line, unsupported=True)
    if remaining_transfers:
        message = "Graphical transfer declaration has no remaining computational control"
        raise _problem(message, remaining_transfers[0].line, unsupported=True)
    if edges or points or translations or running != outlet:
        message = "Multiple graphical prints do not exhaust the drawing at the terminal outlet"
        raise _problem(message, unsupported=True)
    return tuple(spans)


def _graphical_storage_spans(graphical: _GraphicalStorage, identifier: str) -> tuple[SourceSpan, ...]:
    return (
        SourceSpan(f"{identifier}_graphical_id", graphical.line, graphical.identifier),
        SourceSpan(f"{identifier}_graphical_discharge_flag", graphical.line, str(graphical.flag)),
        *graphical.continuation,
        SourceSpan(f"{identifier}_graphical_inlet_node_id", graphical.line, graphical.inlet_id),
        SourceSpan(f"{identifier}_graphical_outlet_node_id", graphical.line, graphical.outlet_id),
        SourceSpan(f"{identifier}_graphical_print_flag", graphical.line, "1" if graphical.code == 16 else "0"),
    )


_ANNOTATED_REACH_LABEL = re.compile(r"Reach\s+([0-9]+)(?:\s+node\s+([0-9]+)\s+Sub-area\s+([^,\s]+),)?\s+Reach\s+")


def _validate_annotated_node(
    line: int,
    tokens: tuple[str, ...],
    count: int,
    *,
    background_645: bool,
    reference_652: bool,
    storage: bool,
    translation_645: bool,
    ge649: bool,
    gauging: bool,
    source_fi: bool,
) -> None:
    """Validate the bounded annotated node record and preserve raw excess metadata."""
    widths = (13, 14)
    if len(tokens) not in widths:
        message = "Uncharacterised annotated graphical node record"
        raise _problem(message, line, unsupported=True)
    for token in tokens[2:5]:
        _number(token, line)
    source = _integer(tokens[5], line, maximum=1)
    end = _integer(tokens[6], line, maximum=1)
    downstream = _integer(tokens[7], line, maximum=count)
    area = _number(tokens[-5], line)
    fi = _number(tokens[-4], line)
    native_print = _integer(tokens[-3], line, maximum=999)
    excess = _integer(tokens[-2], line, maximum=999)
    # Some original F F non-source nodes retain a positive graphical area.
    # Only source-flagged nodes consume the ordered computational area table.
    # Preserve the non-source field as metadata; never add it to the runoff area.
    area_valid = area > 0 if source else area >= 0 if background_645 else area == 0
    area_comment = _integer(tokens[-1], line)
    fi_valid = 0 <= fi <= 1 if source_fi and source else fi == 0
    if not area_valid or not fi_valid or area_comment not in ((0, 1) if ge649 and source else (0,)):
        message = "Annotated graphical source area, impervious fraction or comment field is uncharacterised"
        raise _problem(message, line, unsupported=True)
    terminal_flags = (72,) if ge649 else (0,) if translation_645 else (70, 71) if gauging else (70,)
    if (end == 1) != (downstream == 0) or (
        end == 1 and (source != 0 or ((background_645 or ge649) and native_print not in terminal_flags))
    ):
        message = "Annotated graphical profile requires a terminal non-source node and characterised print selection"
        raise _problem(message, line, unsupported=True)
    allowed_excess = (0,) if background_645 or reference_652 or ge649 else (0, 1) if source else (0, 7) if end else (0,)
    unnamed_valid = source == 0 and excess == 0 if reference_652 or storage or ge649 else end == 1 and excess == 0
    if len(tokens) == 13 and not background_645 and not unnamed_valid:
        message = "Unnamed annotated node is outside the characterised layout"
        raise _problem(message, line, unsupported=True)
    print_flags = (0, 70, 71, 72) if gauging else (0, 70, 72) if ge649 or (storage and not (source or end)) else (0, 70)
    if native_print not in print_flags or excess not in allowed_excess:
        message = "Uncharacterised annotated graphical ordinary print or excess flag"
        raise _problem(message, line, unsupported=True)


_AnnotatedNodes = tuple[dict[int, tuple[int, tuple[str, ...]]], dict[int, tuple[int, str]], int, tuple[SourceSpan, ...]]
_EditorPrintLayout = Literal["actual", "dummy", "raw", "unprinted"]


def _ge652_editor_print_layout(controls: list[ControlStep], points: list[PrintLocation]) -> _EditorPrintLayout | None:
    """Select the GE 6.52 T F populations evidenced by the editor saves."""
    codes = tuple(step.code for step in controls)
    if any(code not in (1, 2, 3, 4, 5, 7, "7.1", "7.2") for code in codes):
        return None
    prints = tuple(step.code for step in controls if step.print_id is not None)
    if codes[-1:] == ("7.1",) and prints == ("7.1", "7.1", "7.1"):
        return "actual"
    if codes[-1:] == (7,) and prints == ("7.2", "7.2", 7):
        return "dummy"
    if all(not point.label for point in points):
        if codes[-1:] == (7,) and prints == (7, 7):
            return "raw"
        if codes[-1:] in ((2,), (5,)) and prints == (7,):
            return "unprinted"
    return None


def _annotated_gauging_layout(
    controls: list[ControlStep], *, background_645: bool, reference_652: bool, editor_layout: _EditorPrintLayout | None
) -> bool:
    """Recognise only the retained graphical gauging control populations.

    This is source admission. RunModel still checks the selected event's
    observed inputs, local ISA closure and supported numerical combinations.
    """
    codes = tuple(step.code for step in controls)
    prints = tuple(code for code in codes if code in (7, "7.1", "7.2"))
    if not any(code in _GAUGING_CONTROLS for code in prints):
        return False
    if editor_layout in ("actual", "dummy"):
        return True
    shifts = tuple(step.translation_increments for step in controls if step.code == 8)
    if reference_652:
        valid = prints == ("7.1",) and codes[-1] == "7.1" and not shifts
    else:
        valid = (
            background_645
            and prints in ((7, "7.2", 7), ("7.1", "7.1", "7.1"))
            and codes[-1] == prints[-1]
            and shifts == (2,)
            and 18 not in codes
        )
    if not valid:
        message = "Uncharacterised annotated graphical gauging control layout"
        raise _problem(message, unsupported=True)
    return True


def _bind_annotated_graphical_point(
    header: tuple[str, ...],
    points: dict[int, tuple[int, str]],
    spans: list[SourceSpan],
    node: int,
    line: int,
    tokens: tuple[str, ...],
    *,
    raw_excess: bool,
    storage: bool,
    allow_blank_terminal: bool,
    allow_blank_ordinary: bool,
) -> None:
    following = header[line].strip() if line < len(header) else ""
    unnamed_terminal = (raw_excess or allow_blank_terminal) and _integer(tokens[6], line) == 1 and following == "C"
    observed = _integer(tokens[-3], line) == 71
    attached = _is_node_text(following.split())
    blank_ordinary = allow_blank_ordinary and tokens[-3] == "70" and following == "C"
    if (not storage and _integer(tokens[5], line) != 0) or not (
        attached or unnamed_terminal or observed or blank_ordinary
    ):
        message = "Annotated ordinary prints require an attached physical location on a non-source node"
        raise _problem(message, line, unsupported=True)
    label = following[1:].strip() if attached else ""
    points[node] = (line, label)
    if not observed or attached:
        spans.append(SourceSpan("graphical_print_label", line + 1, label))


def _annotated_graphical_nodes(
    header: tuple[str, ...],
    *,
    background_645: bool,
    reference_652: bool,
    storage: bool = False,
    blank_storage_outlet: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
    gauging: bool = False,
    transfers: bool = False,
    editor_layout: _EditorPrintLayout | None = None,
    source_fi: bool = False,
) -> _AnnotatedNodes:
    rows = _graphic_entity_rows(header, "#NODES", columns=13, ge649=ge649)
    nodes: dict[int, tuple[int, tuple[str, ...]]] = {}
    points: dict[int, tuple[int, str]] = {}
    outlets: list[int] = []
    spans: list[SourceSpan] = []
    raw_sources = sum(tokens[5] == "1" and tokens[-2] == "1" for _, tokens in rows)
    raw_excess = not (background_645 or reference_652 or ge649) and raw_sources > 0
    for line, tokens in rows:
        _validate_annotated_node(
            line,
            tokens,
            len(rows),
            background_645=background_645,
            reference_652=reference_652,
            storage=storage,
            translation_645=translation_645,
            ge649=ge649,
            gauging=gauging,
            source_fi=source_fi,
        )
        node = _integer(tokens[1], line, minimum=1)
        nodes[node] = (line, tokens)
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
        if background_645 and _integer(tokens[5], line) == 0:
            spans.append(SourceSpan("graphical_non_source_area", line, tokens[-5]))
        if _integer(tokens[6], line) == 1:
            outlets.append(node)
            # No extra ordinary print is inferred from this graphical flag.
            spans.append(SourceSpan("graphical_excess_flag", line, tokens[-2]))
        if _integer(tokens[-3], line) in (70, 71, 72):
            _bind_annotated_graphical_point(
                header,
                points,
                spans,
                node,
                line,
                tokens,
                raw_excess=raw_excess,
                storage=storage,
                allow_blank_terminal=blank_storage_outlet or transfers,
                allow_blank_ordinary=editor_layout in ("raw", "unprinted"),
            )
    if len(outlets) != 1:
        message = "Annotated graphical profile requires exactly one physical terminal"
        raise _problem(message, unsupported=True)
    outlet = outlets[0]
    _validate_annotated_print_selection(
        nodes,
        points,
        outlet,
        raw_sources=raw_sources,
        raw_excess=raw_excess,
        background_645=background_645,
        reference_652=reference_652,
        storage=storage,
        translation_645=translation_645,
        ge649=ge649,
        gauging=gauging,
        editor_layout=editor_layout,
        transfers=transfers,
    )
    return nodes, points, outlet, tuple(spans)


def _validate_annotated_print_selection(
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    points: dict[int, tuple[int, str]],
    outlet: int,
    *,
    raw_sources: int,
    raw_excess: bool,
    background_645: bool,
    reference_652: bool,
    storage: bool,
    translation_645: bool,
    ge649: bool,
    gauging: bool,
    editor_layout: _EditorPrintLayout | None,
    transfers: bool,
) -> None:
    terminal_printed = outlet in points
    line, terminal = nodes[outlet]
    if editor_layout is not None:
        expected_raw = 2 if editor_layout == "raw" else 0
        if raw_sources != expected_raw or terminal[-2] != "0" or terminal_printed != (editor_layout != "unprinted"):
            message = "Graphical outlet or source excess flags disagree with the GE 6.52 editor print layout"
            raise _problem(message, line, unsupported=True)
    if gauging:
        names = tuple(label for node, (_, label) in points.items() if nodes[node][1][-3] != "71")
        if not terminal_printed or len(set(names)) != len(names):
            message = "Annotated gauging layout requires a terminal and distinct ordinary or dummy print names"
            raise _problem(message, unsupported=True)
        return
    allows_one_or_two = background_645 or raw_excess or (reference_652 and terminal_printed) or transfers
    counts = (1, 2) if allows_one_or_two and not translation_645 else (2,) if terminal_printed else (1,)
    if not (background_645 or raw_excess or reference_652 or storage or ge649 or editor_layout or transfers) and (
        terminal[-2] != "7"
    ):
        message = "Uncharacterised annotated graphical ordinary print or excess flag"
        raise _problem(message, line, unsupported=True)
    no_print = not points and terminal[-2] == "7" and not (background_645 or raw_excess or reference_652 or storage)
    distinct_names = editor_layout == "raw" or len({label for _, label in points.values()}) == len(points)
    if not distinct_names or (not no_print and (not points or (not (storage or ge649) and len(points) not in counts))):
        message = "Annotated graphical profile requires one outlet and distinct named ordinary prints"
        raise _problem(message, unsupported=True)


def _annotated_graphical_reaches(
    header: tuple[str, ...],
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    outlet: int,
    *,
    background_645: bool,
    reference_652: bool,
    storages: tuple[_GraphicalStorage, ...] = (),
    allow_zero_terminal: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
) -> dict[int, tuple[_GraphicalReach, Decimal]]:
    columns = 11 if background_645 or reference_652 or ge649 else 12
    coordinate_points_max = (
        199 if ge649 else 6 if translation_645 else 5 if reference_652 else 2 if background_645 else 1
    )
    rows = _graphic_entity_rows(
        header, "#REACHES", columns=columns, coordinate_points_max=coordinate_points_max, ge649=ge649
    )
    end = next(index for index, line in enumerate(header) if line.strip() == "C #STORAGES")
    reaches: dict[int, tuple[_GraphicalReach, Decimal]] = {}
    starts: set[int] = set()
    for index, (line, tokens) in enumerate(rows):
        if len(tokens) != columns:
            message = "Uncharacterised annotated graphical reach record"
            raise _problem(message, line, unsupported=True)
        for token in tokens[-9:]:
            _number(token, line)
        start = _integer(tokens[-9], line, minimum=1, maximum=len(nodes))
        finish = _integer(tokens[-8], line, minimum=1, maximum=len(nodes))
        node_line, node_tokens = nodes[start]
        length = _number(tokens[-4], line)
        flags = tuple(_integer(tokens[offset], line) for offset in (-7, -6, -5, -1))
        point_count = _integer(tokens[-2], line)
        connector = ge649 and flags == (0, 5, 0, 0) and length == 0
        length_valid = length > 0 or (length == 0 and allow_zero_terminal and finish == outlet) or connector
        translation = translation_645 and flags == (2, 1, 0, 0)
        if (
            (flags != (0, 1, 0, 0) and not (translation or connector))
            or not 1 <= point_count <= coordinate_points_max
            or not length_valid
        ):
            message = "Annotated graphical profile requires positive natural reaches and characterised coordinates"
            raise _problem(message, line, unsupported=True)
        if start == finish or start in starts or _integer(node_tokens[7], node_line) != finish:
            message = "Annotated graphical reach endpoints are inconsistent"
            raise _problem(message, line, unsupported=True)
        stop = rows[index + 1][0] - 1 if index + 1 < len(rows) else end
        coordinates = [raw.split()[1:] for raw in header[line:stop] if raw.strip() not in ("", "C")]
        coordinate_widths = tuple(len(row) for row in coordinates)
        expected_widths = (point_count, point_count)
        if coordinate_widths != expected_widths:
            message = "Graphical reach coordinate count does not match its declared point count"
            raise _problem(message, line, unsupported=True)
        starts.add(start)
        reaches[_integer(tokens[1], line)] = (
            _GraphicalReach(tokens[1], line, start, finish, flags[0], connector),
            length,
        )
    excluded = {outlet}
    for storage in storages:
        _check_graphical_storage_endpoints(storage, nodes, outlet)
        excluded.add(storage.inlet)
    if starts != set(nodes) - excluded:
        message = "Annotated graphical profile requires one downstream reach per non-outlet node"
        raise _problem(message, unsupported=True)
    return reaches


def _check_graphical_storage_endpoints(
    storage: _GraphicalStorage, nodes: dict[int, tuple[int, tuple[str, ...]]], outlet: int
) -> None:
    inlet_node = nodes.get(storage.inlet)
    outlet_node = nodes.get(storage.outlet)
    if (
        inlet_node is None
        or outlet_node is None
        or outlet in (storage.inlet, storage.outlet)
        or inlet_node[1][5] != "0"
        or outlet_node[1][5] != "0"
        or _integer(inlet_node[1][7], inlet_node[0]) != storage.outlet
    ):
        message = "Graphical storage endpoints disagree with the declared downstream node"
        raise _problem(message, storage.line, unsupported=True)


def _annotated_source_span(
    area: SubArea, edge: _GraphicalReach, node: tuple[int, tuple[str, ...]], annotation: re.Match[str]
) -> SourceSpan:
    line, tokens = node
    if annotation[2] != tokens[1] or annotation[3] != tokens[8] or area.label != tokens[8]:
        message = "Source annotation does not identify the graphical reach start and area label"
        raise _problem(message, edge.line, unsupported=True)
    return _annotated_source_area_span(area, line, tokens)


def _annotated_source_area_span(area: SubArea, line: int, tokens: tuple[str, ...]) -> SourceSpan:
    graphical_area = _number(tokens[-5], line)
    # The native drawing writes six decimal places, the calculation table five.
    # Their independent half-unit intervals must intersect; the ordered
    # computational value is retained exactly, never replaced by the drawing.
    if (
        graphical_area.as_tuple().exponent != -6
        or area.area_km2.as_tuple().exponent != -5
        or abs(graphical_area - area.area_km2) > Decimal("0.0000055")
    ):
        message = "Graphical and computational source areas disagree at their written precision"
        raise _problem(message, line, unsupported=True)
    return SourceSpan(f"{area.identifier}_graphical_node_id", line, tokens[1])


def _bind_annotated_graphics(  # noqa: C901 -- bind each source and reach before checking the ordered graph
    header: tuple[str, ...],
    model: CatchmentModel,
    node_binding: _AnnotatedNodes,
    *,
    background_645: bool,
    reference_652: bool,
    storages: dict[str, _GraphicalStorage] | None = None,
    transfers: tuple[_GraphicalTransfer, ...] = (),
    allow_zero_terminal: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
    source_fi: bool = False,
) -> tuple[SourceSpan, ...]:
    """Bind the unchanged computation vector by explicit IDs, not drawing order or unique lengths."""
    nodes, points, outlet, node_spans = node_binding
    if transfers and (set(points) != {outlet} or any(tokens[-2] != "0" for _, tokens in nodes.values())):
        message = "GE 6.52 graphical transfers require one ordinary outlet print and no raw excess"
        raise _problem(message, nodes[outlet][0], unsupported=True)
    if len(model.print_locations) != len(points):
        message = "Ordinary print count differs from the annotated graphical selection"
        raise _problem(message, unsupported=True)
    graphics = _annotated_graphical_reaches(
        header,
        nodes,
        outlet,
        background_645=background_645,
        reference_652=reference_652,
        storages=tuple(storages.values()) if storages is not None else (),
        allow_zero_terminal=allow_zero_terminal,
        translation_645=translation_645,
        ge649=ge649,
    )
    translations = {edge.start: edge for edge, _ in graphics.values() if edge.translation_marker}
    graphics = {identifier: pair for identifier, pair in graphics.items() if not pair[0].translation_marker}
    lengths = {reach.identifier: reach.length_km for reach in model.reaches}
    areas = {area.identifier: area for area in model.subareas}
    edges: dict[str, _GraphicalReach] = {}
    spans = list(node_spans)
    connectors = {key: edge for key, (edge, _) in graphics.items() if edge.connector}
    aliases = _graphical_connector_aliases(connectors, nodes)
    for key, edge in connectors.items():
        spans.append(SourceSpan("graphical_connector_reach_id", edge.line, edge.identifier))
        del graphics[key]
    for step in model.controls:
        if step.reach_id is None:
            continue
        annotation = _ANNOTATED_REACH_LABEL.match(step.label)
        if annotation is None:
            message = "Profile requires the observed explicit graphical reach annotation"
            raise _problem(message, unsupported=True)
        candidate = graphics.pop(int(annotation[1]), None)
        if candidate is None or candidate[1] != lengths[step.reach_id]:
            message = "Reach annotation has no remaining exact graphical length match"
            raise _problem(message, unsupported=True)
        edge = candidate[0]
        if step.subarea_id is not None:
            source_node = nodes[edge.start]
            area = areas[step.subarea_id]
            spans.append(_annotated_source_span(area, edge, source_node, annotation))
            if source_fi:
                line, tokens = source_node
                graphical_fi = _number(tokens[-4], line)
                if (
                    graphical_fi.as_tuple().exponent != -6
                    or area.impervious_fraction.as_tuple().exponent != -5
                    or abs(graphical_fi - area.impervious_fraction) > Decimal("0.0000055")
                ):
                    message = "Graphical and computational impervious fractions disagree at their written precision"
                    raise _problem(message, line, unsupported=True)
                spans.append(SourceSpan(f"{area.identifier}_graphical_impervious_fraction", line, tokens[-4]))
            if not background_645 and source_node[1][-2] == "1":
                spans.append(SourceSpan(f"{step.subarea_id}_raw_excess_flag", source_node[0], "1"))
        elif annotation[2] is not None:
            message = "Route-only control must not declare a source node"
            raise _problem(message, edge.line, unsupported=True)
        edges[step.reach_id] = edge
    if graphics:
        message = "Computation leaves an unused graphical reach"
        raise _problem(message, unsupported=True)
    spans.extend(
        _walk_graphical_prints(
            model,
            nodes,
            points,
            edges,
            outlet,
            code_one_starts_branch=True,
            storages=storages,
            transfers=transfers,
            translations=translations or None,
            aliases=aliases,
        )
    )
    return tuple(spans)


def _mixed_node_id(token: str, line: int) -> int:
    node = _integer(token, line)
    if token != str(node):
        message = "Mixed translated links require canonical graphical node identifiers"
        raise _problem(message, line, unsupported=True)
    return node


def _mixed_translated_nodes(
    header: tuple[str, ...], area: SubArea, *, native: bool
) -> tuple[dict[int, tuple[int, tuple[str, ...]]], tuple[int, ...], tuple[SourceSpan, ...]]:
    rows = _graphic_entity_rows(header, "#NODES", columns=14)
    if len(rows) != 5:
        message = "The mixed translated-link profile requires five graphical nodes"
        raise _problem(message, unsupported=True)
    nodes: dict[int, tuple[int, tuple[str, ...]]] = {}
    sources: list[int] = []
    spans: list[SourceSpan] = []
    for line, tokens in rows:
        _validate_annotated_node(
            line,
            tokens,
            len(rows),
            background_645=False,
            reference_652=False,
            storage=False,
            translation_645=False,
            ge649=False,
            gauging=False,
            source_fi=False,
        )
        node = _mixed_node_id(tokens[1], line)
        nodes[node] = (line, tokens)
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
        if tokens[5] == "1":
            sources.append(node)
    if len(sources) != 1 or area.impervious_fraction != 0:
        message = "Mixed translated links require one pervious graphical source"
        raise _problem(message, unsupported=True)
    line, tokens = nodes[sources[0]]
    if native:
        spans.append(_annotated_source_area_span(area, line, tokens))
    elif _number(tokens[-5], line) != area.area_km2:
        message = "Graphical translated-link source and computational area disagree"
        raise _problem(message, line, unsupported=True)
    else:
        spans.append(SourceSpan(f"{area.identifier}_graphical_node_id", line, tokens[1]))
    order = [sources[0]]
    for _ in range(len(nodes) - 1):
        current_line, current_tokens = nodes[order[-1]]
        next_node = _mixed_node_id(current_tokens[7], current_line)
        if next_node == 0 or next_node in order:
            message = "Mixed translated links require a single directed path from source to outlet"
            raise _problem(message, unsupported=True)
        order.append(next_node)
    terminal = nodes[order[-1]][1]
    if (
        any(nodes[node][1][-3:-1] != ("0", "0") for node in order[:-1])
        or terminal[-3:-1] != ("70", "0")
        or terminal[6:8] != ("1", "0")
    ):
        message = "Mixed translated links require only one ordinary outlet print and no raw excess"
        raise _problem(message, unsupported=True)
    return nodes, tuple(order), tuple(spans)


def _mixed_translated_edges(header: tuple[str, ...], order: tuple[int, ...]) -> tuple[tuple[int, tuple[str, ...]], ...]:
    rows = _graphic_entity_rows(header, "#REACHES", columns=12)
    if len(rows) != 4 or any(len(tokens) != 12 or tokens[-2:] != ("1", "0") for _, tokens in rows):
        message = "Mixed translated links require four reach rows with one coordinate per axis"
        raise _problem(message, unsupported=True)
    by_start = {_integer(tokens[-9], line, minimum=1): (line, tokens) for line, tokens in rows}
    if by_start.keys() != set(order[:-1]):
        message = "Mixed translated reach starts do not match the directed graphical path"
        raise _problem(message, unsupported=True)
    boundary = next(i for i, raw in enumerate(header) if raw.strip() == "C #STORAGES")
    stops = [line - 1 for line, _ in rows[1:]] + [boundary]
    for (line, _), stop in zip(rows, stops, strict=True):
        coordinates = [raw.split() for raw in header[line:stop] if raw.strip() not in ("", "C")]
        if [len(row) for row in coordinates] != [2, 2]:
            message = "Mixed translated reach requires a complete coordinate pair"
            raise _problem(message, line, unsupported=True)
    return tuple(by_start[node] for node in order[:-1])


def _mixed_routed_span(
    reach: Reach,
    step: ControlStep,
    edge: tuple[int, tuple[str, ...]],
    source: tuple[int, tuple[str, ...]] | None,
) -> SourceSpan:
    line, tokens = edge
    type_matches = _integer(tokens[-6], line) == reach.reach_type
    slope = _number(tokens[-3], line)
    if (
        not type_matches
        or reach.length_km <= 0
        or _number(tokens[-4], line) != reach.length_km
        or slope != (reach.slope_percent or 0)
        or tokens[-7] != "0"
        or tokens[-5] != "0"
    ):
        message = "Graphical routed reach type, length, slope or flags disagree with the computation"
        raise _problem(message, line, unsupported=True)
    if step.label:
        annotation = _ANNOTATED_REACH_LABEL.match(step.label)
        expected = (tokens[1], None, None) if source is None else (tokens[1], source[1][1], source[1][8])
        if annotation is None or annotation.groups() != expected:
            message = "Mixed graphical reach annotation disagrees with its directed edge or source"
            raise _problem(message, line, unsupported=True)
    return SourceSpan(f"{reach.identifier}_graphical_reach_id", line, tokens[1])


def _mixed_translation_spans(step: ControlStep, edge: tuple[int, tuple[str, ...]]) -> tuple[SourceSpan, ...]:
    line, tokens = edge
    shift = _integer(tokens[-7], line, minimum=-MAX_TRANSLATION_INCREMENTS, maximum=MAX_TRANSLATION_INCREMENTS)
    if (
        shift != -2
        or shift != step.translation_increments
        or tokens[-5] != ("1" if step.code == 18 else "0")
        or tokens[-6] != "2"
        or _number(tokens[-4], line) <= 0
        or _number(tokens[-3], line) <= 0
    ):
        message = "Translated graphical link disagrees with the signed shift, print flag or inactive reach layout"
        raise _problem(message, line, unsupported=True)
    fields = (
        ("reach_id", tokens[1]),
        ("upstream_node_id", tokens[-9]),
        ("downstream_node_id", tokens[-8]),
        ("shift", tokens[-7]),
        ("inactive_reach_type", tokens[-6]),
        ("print_flag", tokens[-5]),
        ("inactive_length_km", tokens[-4]),
        ("inactive_slope_percent", tokens[-3]),
    )
    return tuple(SourceSpan(f"control_2_graphical_translation_{name}", line, value) for name, value in fields)


def _bind_mixed_translated_link(
    header: tuple[str, ...], model: CatchmentModel, *, native: bool
) -> tuple[SourceSpan, ...]:
    codes = tuple(step.code for step in model.controls)
    if (
        codes not in ((1, 8, 5, 5, 7), (1, 18, 5, 5, 7))
        or tuple(reach.reach_type for reach in model.reaches) != (ReachType.NATURAL, ReachType.LINED, ReachType.DROWNED)
        or len(model.subareas) != 1
        or len(model.print_locations) != 1
        or tuple(bool(step.label) for step in model.controls[:4])
        != ((True, False, True, True) if native else (False,) * 4)
    ):
        message = "Uncharacterised GE mixed translated-link computation vector"
        raise _problem(message, unsupported=True)
    nodes, order, node_spans = _mixed_translated_nodes(header, model.subareas[0], native=native)
    edges = _mixed_translated_edges(header, order)
    if tuple(_integer(tokens[-8], line) for line, tokens in edges) != order[1:]:
        message = "Mixed translated reach endpoints disagree with the directed graphical path"
        raise _problem(message, unsupported=True)
    outlet = order[-1]
    line, tokens = nodes[outlet]
    following = header[line].strip()
    if following != "C":
        message = "Uncharacterised graphical outlet label record for a mixed translated link"
        raise _problem(message, line, unsupported=True)
    label = "" if native else "Outlet"
    routed = tuple(
        _mixed_routed_span(reach, model.controls[index], edges[index], nodes[order[0]] if index == 0 else None)
        for reach, index in zip(model.reaches, (0, 2, 3), strict=True)
    )
    return (
        *node_spans,
        *routed,
        *_mixed_translation_spans(model.controls[1], edges[1]),
        _645_print_span(outlet, model.print_locations[0], {outlet: (line, label)}, {outlet: (line, tokens)}),
    )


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
            raise _problem(message, line)
        type_token = operands[1].strip()
        reach_type = ReachType(_integer(type_token, line, minimum=1, maximum=4))
        spans.append(SourceSpan(f"{identifier}_type", line, type_token))
        first += 1
    has_slope = reach_type in (ReachType.UNLINED, ReachType.LINED)
    end = first + 1 + has_slope
    if len(operands) <= end or _number(operands[end].strip(), line) != -99:
        message = "Reach needs type-dependent operands followed by -99"
        raise _problem(message, line)
    length_token = operands[first].strip()
    spans.append(SourceSpan(identifier, line, length_token))
    slope = None
    if has_slope:
        slope_token = operands[first + 1].strip()
        slope = _number(slope_token, line)
        spans.append(SourceSpan(f"{identifier}_slope_percent", line, slope_token))
    label = ",".join(operands[end + 1 :]).strip()
    length = _number(length_token, line)
    if reach_type == ReachType.NATURAL and length < 0:
        message = "Natural reach length must be nonnegative"
        raise _problem(message, line)
    try:
        reach = Reach(identifier, length, label, reach_type, slope)
    except ValueError as exc:
        raise _problem(str(exc), line) from exc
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
            raise _problem(message, line)
        continuation_line, continuation = records[cursor]
        fields.extend((continuation_line, token.strip()) for token in continuation.split(",", maxsplit=2 - len(fields)))
    shift_line, shift_token = fields[0]
    sentinel_line, sentinel = fields[1]
    if _number(sentinel, sentinel_line) != -99:
        message = "Translation requires a -99 terminator"
        raise _problem(message, sentinel_line)
    shift = _integer(shift_token, shift_line, minimum=-MAX_TRANSLATION_INCREMENTS, maximum=MAX_TRANSLATION_INCREMENTS)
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
    count = _integer(raw_count.split(",", maxsplit=1)[0].strip(), count_line, minimum=2, maximum=50_000)
    values, after, spans = _terminated(records, count_index + 1, "channel_io_discharge_transfer")
    if len(values) != count * 2:
        message = "Channel I/O table must contain the declared number of discharge/transfer pairs"
        raise _problem(message, count_line)
    try:
        table = ChannelIOTable(tuple(zip(values[::2], values[1::2], strict=True)))
    except ValueError as exc:
        raise _problem(str(exc), count_line) from exc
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
            raise _problem(message, operand_line, unsupported=True)
        operands = ",".join(parts[:5])
        annotation = (SourceSpan("channel_io_formula_annotation", operand_line, suffix),)
    fields = _csv(operands, operand_line)
    if len(fields) != 5 or _number(fields[4], operand_line) != -99:
        message = "Discharge-formula I/O needs four parameters followed by -99"
        raise _problem(message, operand_line)
    values = tuple(_number(value, operand_line) for value in fields[:4])
    if min(values[0], values[2], values[3]) < 0:
        message = "Signed or singular channel I/O formula transfers are uncharacterised"
        raise _problem(message, operand_line, unsupported=True)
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
        raise _problem(message, line)
    definition, reaches, io_type, reuse = (_integer(token.strip(), line, minimum=-1_000_000) for token in parts[1:5])
    if definition not in (0, 1, 2, 3) or reaches < -1 or io_type not in (-1, 0, 1):
        message = "Uncharacterised channel I/O definition, type or number of reaches"
        raise _problem(message, line, unsupported=True)
    if annotated:
        _validate_annotated_transfer_control(code, records, cursor, definition, io_type, reaches, reuse, len(parts))
    try:
        return _parse_channel_io_definition(
            code, lines, records, cursor, (definition, io_type, reuse, reaches), parts, annotated=annotated
        )
    except ValueError as exc:
        if isinstance(exc, RorbFormatError):
            raise
        raise _problem(str(exc), line) from exc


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
        _GRAPHICAL_TRANSFER_CODES.get((definition, direction, reaches)) != code
        or reuse
        or field_count != (5 if definition else 6)
    ):
        message = "Uncharacterised GE 6.52 computational transfer operands"
        raise _problem(message, line, unsupported=True)
    if definition and tuple(location for location, _ in records[cursor + 1 : cursor + 3]) != (line + 1, line + 2):
        message = "GE 6.52 transfer location and formula must immediately follow its control"
        raise _problem(message, line, unsupported=True)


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
        if len(parts) < 6 or _number(parts[5].strip(), line) != -99:
            message = "Prescribed or reused channel I/O must terminate with -99"
            raise _problem(message, line)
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
        raise _problem(message, line)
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
        raise _problem(message)
    empty_header = tuple(line.strip() for line in lines[1:3]) == ("C RORB_GE 002", "C END RORB_GE")
    end, graphics = (2, lines[:3]) if empty_header else _graphical(lines)
    graphical_645 = any(line.strip() == "C RORB_GE 6.45" for line in graphics)
    ge649 = any(line.strip() == "C RORB_GE 6.49" for line in graphics)
    graphical_652 = any(line.strip() == "C RORB_GE 6.52" for line in graphics)
    background_645 = graphical_645 and _background_645(graphics)
    reference_652 = graphical_652 and _background_652_reference(graphics)
    annotated_graphics = graphical_652 or background_645 or ge649
    graphical_storage = _graphical_storage(graphics) if graphical_652 else ()
    unbound_storages = list(graphical_storage)
    storage_bindings: dict[str, _GraphicalStorage] = {}
    transfers = _graphical_transfers(graphics) if graphical_652 else ()
    if transfers and graphical_storage:
        message = "Combined GE 6.52 graphical storage and transfers are uncharacterised"
        raise _problem(message, unsupported=True)
    records = _raw_records(lines, end + 1)
    if not records:
        message = "Missing RORB_GE computation records"
        raise _problem(message)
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
        _validate_645_print_flags(graphics)
        if graphical_645 and not (background_645 or translated_link)
        else ((), False)
    )
    if graphical_652 and flag != "1" and not translated_link:
        message = "RORB_GE 6.52 recognised but unqualified outside the implicit natural reach mode"
        status: Status = "unsupported"
        code = "ge_652_unqualified"
        raise RorbFormatError(status, code, message, records[0][0])
    reach_mode = _REACH_MODES.get(flag)
    if reach_mode is None or ((background_645 or ge649) and reach_mode != ReachMode.IMPLICIT_NATURAL):
        message = "Unsupported reach mode for the declared graphical dialect"
        raise _problem(message, header_line, unsupported=True)
    implicit_645_prints = (
        graphical_645
        and multiple_graphical_prints
        and reach_mode == ReachMode.IMPLICIT_NATURAL
        and len(records) > 1
        and _ANNOTATED_REACH_LABEL.search(records[1][1]) is not None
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
        code = code_token if code_token in _GAUGING_CONTROLS else _integer(code_token, line_no, minimum=0)
        if code == 0:
            if raw != "0":
                message = "The terminating zero control must be a complete record"
                raise _problem(message, line_no)
            end_index = cursor + 1
            break
        if code == 11 and (graphical_645 or cursor != 1):
            message = "Code 11 is characterised only as the first implicit natural source control"
            raise _problem(message, line_no, unsupported=True)
        if code not in allowed_codes:
            message = f"Uncharacterised numerical control code {code}"
            raise _problem(message, line_no, unsupported=True)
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
                match = _AREA_NAME.search(label)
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
                _storage_declaration_for_control(unbound_storages, records, cursor, code) if graphical_storage else None
            )
            storage, stop, storage_spans = _fixed_storage(
                records, cursor, identifier, graphical=bool(graphical_storage)
            )
            if declaration is not None:
                _check_graphical_storage(declaration, storage, records[cursor + 2][0])
                storage_bindings[identifier] = declaration
            storages.append(storage)
            spans.extend(storage_spans)
            controls.append(ControlStep(code, label=raw.partition(",")[2].strip(), storage_id=identifier))
            cursor = stop - 1
        else:
            parts = [part.strip() for part in raw.split(",", maxsplit=3)]
            if len(parts) > 2:
                message = "Stack/print controls accept no numeric operands"
                raise _problem(message, line_no)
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
                    raise _problem(message, line_no)
                physical_label = lines[line_no]
                if code == "7.2" and (
                    not physical_label.strip()
                    or len(physical_label.strip()) > 28
                    or _NUMBER.fullmatch(physical_label.split(",", maxsplit=1)[0].strip()) is not None
                ):
                    message = "Code 7.2 requires the dummy station name on the following record"
                    raise _problem(message, line_no + 1)
                if physical_label.strip() == "0":
                    message = "Code 7 requires a location record distinct from the zero control terminator"
                    raise _problem(message, line_no + 1)
                if physical_label.strip():
                    if _is_comment(physical_label) and not (ge649 and code == 7):
                        message = "Comment-prefixed print locations are not characterised"
                        raise _problem(message, line_no + 1, unsupported=True)
                    if not _is_comment(physical_label):
                        if cursor + 1 >= len(records) or records[cursor + 1][0] != line_no + 1:
                            message = "Code 7 print location must immediately follow its control"
                            raise _problem(message, line_no + 1)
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
    if (
        translated_link
        and graphical_645
        and len(reaches) == len(_graphic_entity_rows(graphics, "#REACHES", columns=11))
    ):
        graphical_spans, multiple_graphical_prints = _validate_645_print_flags(graphics)
        translated_link = False
    if unbound_storages:
        message = "Graphical storage declaration has no remaining computational storage control"
        raise _problem(message, unbound_storages[0].line, unsupported=True)
    if end_index is None:
        message = "Missing zero control vector terminator"
        raise _problem(message)
    if controls and controls[0].code == 11 and len(prints) != 1:
        message = "Code 11 with multiple or missing ordinary prints is not characterised"
        raise _problem(message, unsupported=True)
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
            raise _problem(str(exc)) from exc
        return ParsedDocument("rorb_ge_002", source, model, tuple(spans))
    if empty_header:
        message = "The empty GE 002 header is supported only for prescribed channel or fixed storage"
        raise _problem(message, unsupported=True)
    areas, next_index, area_spans = _terminated(records, end_index, "subarea_area_km2")
    spans.extend(area_spans)
    if next_index >= len(records):
        message = "Missing explicit impervious-data sentinel"
        raise _problem(message)
    impervious_line, impervious = records[next_index]
    flag = _csv(impervious, impervious_line)
    zero_impervious_table = background_645 and flag == ["1"]
    editor_layout = (
        _ge652_editor_print_layout(controls, prints)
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
        raise _problem(message, impervious_line, unsupported=True)
    if (
        zero_impervious_table
        or source_fi
        or (reach_mode == ReachMode.EXPLICIT_REACH_TYPES and len(flag) == 1 and _number(flag[0], impervious_line) == 1)
    ):
        fractions, after_fractions, fraction_spans = _terminated(records, next_index + 1, "impervious_fraction")
        if len(fractions) != len(areas) or any(value > 1 for value in fractions):
            message = "Impervious fraction table must have one value in [0,1] for every original source"
            raise _problem(message, impervious_line)
        if zero_impervious_table and any(fractions):
            message = "The annotated GE 6.45 impervious table requires zero for every source"
            raise _problem(message, impervious_line, unsupported=True)
        spans.extend(fraction_spans)
        final_index = after_fractions
    else:
        if len(flag) < 2 or _number(flag[1], impervious_line) != -99:
            message = "Expected zero impervious flag followed by -99"
            raise _problem(message, impervious_line)
        if _number(flag[0], impervious_line) != 0:
            message = "Uncharacterised impervious table flag"
            raise _problem(message, impervious_line, unsupported=True)
        fractions = (Decimal(0),) * len(areas)
        final_index = next_index + 1
    if final_index != len(records):
        message = "Trailing catchment data after impervious sentinel"
        raise _problem(message, records[final_index][0])
    if len(areas) != len(names):
        message = f"Subarea count {len(areas)} differs from source controls {len(names)}"
        raise _problem(message)
    gauging = (
        annotated_graphics
        and not (ge649 or graphical_storage)
        and _annotated_gauging_layout(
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
        raise _problem(message, unsupported=True)
    node_binding = (
        _annotated_graphical_nodes(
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
        raise _problem(str(exc)) from exc
    if translated_link:
        graphical_spans = _bind_mixed_translated_link(graphics, model, native=graphical_652)
    elif node_binding is not None:
        graphical_spans = _bind_annotated_graphics(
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
        graphical_spans, multiple_graphical_prints = _validate_645_print_flags(graphics)
        if not multiple_graphical_prints or len(model.print_locations) != 2:
            message = "The explicit zero impervious table profile requires two ordinary prints"
            raise _problem(message, impervious_line, unsupported=True)
        graphical_spans = (*graphical_spans, *_bind_645_multiple_prints(graphics, model, bind_source_areas=True))
    elif graphical_645 and (multiple_graphical_prints or len(model.print_locations) > 1):
        graphical_spans = (*graphical_spans, *_bind_645_multiple_prints(graphics, model))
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
        raise _problem(message, first_depth_line, unsupported=True)
    average = re.compile(
        r"C\s+Sub-area rainfall depths\s*\(areally weighted average depth\s*=\s*(\S+)\s+mm\)",
        re.IGNORECASE,
    )
    matches = [(n, match[1]) for n, raw in enumerate(lines, 1) if (match := average.fullmatch(raw.strip()))]
    if len(matches) != 1 or matches[0][0] != first_depth_line - 1:
        message = "Combined pre-burst spatial depths require a unique areally weighted average above the depth record"
        raise _problem(message, first_depth_line, unsupported=True)
    line_number, token = matches[0]
    depth = _number(token, line_number)
    if not min(depths) <= depth <= max(depths):
        message = "Combined pre-burst areally weighted average is outside the supplied sub-area depth range"
        raise _problem(message, line_number, unsupported=True)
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
            raise _problem(message, unsupported=True)
        line_number, lexeme = matches[0]
        if label == "Storm duration":
            duration = re.fullmatch(r"([^ ]+)\s+hour(?:s)?", lexeme, re.IGNORECASE)
            if duration is None:
                message = "Only original hour-based design-burst duration is characterised"
                raise _problem(message, line_number, unsupported=True)
            lexeme = duration.group(1)
        values.append(_number(lexeme, line_number))
        annotations.append(SourceSpan("preburst_" + label.lower().replace(" ", "_"), line_number, lexeme))
    duration_h, burst_depth, preburst_depth = values
    duration_line = annotations[0].line
    if dt <= 0 or duration_h <= 0:
        message = "Original design-burst duration is not an exact positive count of storm increments"
        raise _problem(message, duration_line, unsupported=True)
    if duration_h >= dt * len(percentages):
        message = "Original design-burst duration leaves no pre-burst increments"
        raise _problem(message, duration_line, unsupported=True)
    burst_bins, off_grid = divmod(duration_h, dt)
    if off_grid:
        message = "Original design-burst duration is not an exact positive count of storm increments"
        raise _problem(message, duration_line, unsupported=True)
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
        raise _problem(message, unsupported=True)
    if abs(sum(suffix, Decimal(0)) - Decimal(100)) > Decimal("0.05"):
        message = "Combined storm must have a positive pre-burst and an independent 100% design burst"
        raise _problem(message, unsupported=True)
    if not _preburst_depths_reconcile(depth, preburst, burst, prefix, suffix, spatial=spatial):
        message = "Original pre-burst/burst depths do not reconcile with the recorded nonunit pattern"
        raise _problem(message, unsupported=True)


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
    clocks, cursor, spans = _terminated(records, start, "prescribed_hydrograph_increment")
    if len(clocks) % 2 or any(value != value.to_integral_value() or value > 1_000_000 for value in clocks):
        message = "Prescribed hydrograph clocks require integer start/finish pairs"
        raise _problem(message, records[start][0])
    hydrographs: list[PrescribedHydrograph] = []
    source_spans = list(spans)
    for first, last in zip(clocks[::2], clocks[1::2], strict=True):
        if cursor == len(records):
            message = "Missing named prescribed hydrograph"
            raise _problem(message)
        line = records[cursor - 1][0] + 1
        label = lines[line - 1].strip()
        value_index = cursor + int(records[cursor][0] == line)
        discharge, cursor, q_spans = _terminated(records, value_index, "prescribed_discharge_m3_s")
        if len(discharge) != last - first + 1:
            message = "Prescribed hydrograph ordinate count differs from inclusive start/finish clock"
            raise _problem(message, line)
        try:
            hydrographs.append(PrescribedHydrograph(label, int(first), discharge))
        except ValueError as exc:
            raise _problem(str(exc), line) from exc
        source_spans.extend((SourceSpan("prescribed_hydrograph_label", line, label), *q_spans))
    if cursor != len(records):
        message = "Trailing records after prescribed hydrographs"
        raise _problem(message, records[cursor][0])
    return tuple(hydrographs), tuple(source_spans)


def _parse_observed_hydrographs(
    records: list[tuple[int, str]], start: int, *, allow_tabs: bool = False
) -> tuple[tuple[ObservedHydrograph, ...], tuple[SourceSpan, ...]]:
    timing, cursor, times = _terminated(records, start, "observed_time_increment")
    line = records[start][0]
    if (
        not timing
        or len(timing) % 2
        or any(not 0 <= value <= 1_000_000 or value != value.to_integral_value() for value in timing)
    ):
        message = "Observed hydrographs require paired integer endpoint increments"
        raise _problem(message, line)
    observations: list[ObservedHydrograph] = []
    source_spans = list(times)
    for start_time, end_time in zip(timing[::2], timing[1::2], strict=True):
        if cursor + 1 >= len(records):
            message = "Missing observed station name or discharge record"
            raise _problem(message, line)
        name_line, name = records[cursor]
        if len(name) > 28:
            message = "Observed station name must fit its native 28-character field"
            raise _problem(message, name_line)
        values, cursor, spans = _terminated(records, cursor + 1, "observed_discharge_m3_s", allow_tabs=allow_tabs)
        try:
            observations.append(ObservedHydrograph(name, int(start_time), int(end_time), values))
        except ValueError as exc:
            raise _problem(str(exc), name_line) from exc
        source_spans.extend((SourceSpan("observed_station_name", name_line, name), *spans))
    if cursor != len(records):
        message = "Trailing records after observed hydrographs"
        raise _problem(message, records[cursor][0])
    return tuple(observations), tuple(source_spans)


def parse_design_stm(data: bytes, *, observed: bool = False) -> ParsedDocument[StormModel]:
    """Read supplied storms and terminal-gauge observations on their original grid."""
    return _parse_design_stm(SourceDocument.from_bytes(data), observed=observed)


def _parse_design_stm(source: SourceDocument, *, observed: bool) -> ParsedDocument[StormModel]:  # noqa: C901 -- distinct DESIGN input contracts
    lines = source.lines
    if len(lines) < 4:
        message = "Missing explicit storm records"
        raise _problem(message, unsupported=True)
    mode = lines[1].strip()
    if mode not in ("DESIGN", "FIT", "TEST") or (not observed and mode != "DESIGN"):
        message = "Requires an explicit DESIGN storm or a FIT/TEST storm with a terminal observed gauge"
        raise _problem(message, unsupported=True)
    records = _raw_records(lines, 2)
    if len(records) < 4:
        message = "Missing explicit DESIGN storm records"
        raise _problem(message)
    header_line, header = records[0]
    header_fields = _csv(header, header_line)
    if len(header_fields) == 3 and _number(header_fields[2], header_line) == -99:
        if observed:
            message = "Observed DESIGN requires rainfall records"
            raise _problem(message, header_line)
        hydrographs, spans = _parse_prescribed_hydrographs(lines, records, 1)
        try:
            model = StormModel(
                lines[0].strip(),
                _number(header_fields[0], header_line),
                _integer(header_fields[1], header_line, minimum=1),
                0,
                (),
                (),
                (),
                pluviograph_count=0,
                prescribed_hydrographs=hydrographs,
            )
        except ValueError as exc:
            raise _problem(str(exc), header_line) from exc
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
        raise _problem(message, header_line)
    dt = _number(header_fields[0], header_line)
    horizon = _integer(header_fields[1], header_line, minimum=1)
    flags = tuple(_integer(token, header_line, minimum=-99) for token in header_fields[2:])
    if flags != (1, 1, 1, -99):
        message = "Multiple pluviographs, ISAs or bursts not characterised"
        raise _problem(message, header_line, unsupported=True)
    timing_line, timing = records[1]
    timing_fields = _csv(timing, timing_line)
    if len(timing_fields) != 2:
        message = "Expected start increment and rainfall-bin count"
        raise _problem(message, timing_line)
    start = _integer(timing_fields[0], timing_line)
    count = _integer(timing_fields[1], timing_line, minimum=1)
    if start != 0:
        message = "Nonzero burst start requires a different storm convention"
        raise _problem(message, timing_line, unsupported=True)
    marker_line, marker = records[2]
    if marker.casefold() not in ("temporal pattern (% of depth)", "temporal weights"):
        message = "Missing supported temporal pattern marker"
        raise _problem(message, marker_line)
    relative_weights = marker.casefold() == "temporal weights"
    # Preserve original weights and the distinct denominator convention.
    percentages, next_index, percent_spans = _terminated(
        records, 3, "temporal_weight" if relative_weights else "temporal_percent"
    )
    if len(percentages) != count:
        message = "Temporal pattern length does not match the declared rainfall-bin count"
        raise _problem(message, timing_line)
    depths, final_index, depth_spans = _terminated(records, next_index, "rainfall_depth_mm")
    observations: tuple[ObservedHydrograph, ...] = ()
    hydrographs: tuple[PrescribedHydrograph, ...] = ()
    if observed:
        if final_index == len(records):
            message = "Code 7.1 requires an observed hydrograph record"
            raise _problem(message)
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
        raise _problem(str(exc)) from exc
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
    fields = _csv(header, header_line)
    if len(fields) != 6:
        message = "Expected six DESIGN metadata values"
        raise _problem(message, header_line)
    dt = _number(fields[0], header_line)
    horizon = _integer(fields[1], header_line, minimum=1, maximum=2000)
    flags = tuple(_integer(token, header_line, minimum=-99) for token in fields[2:])
    if flags != (1, 1, 0, -99):
        message = "Direct DESIGN requires one burst, one pluviograph and uniform flag zero"
        raise _problem(message, header_line, unsupported=True)
    timing_line, timing = records[1]
    timing_fields = _csv(timing, timing_line)
    if len(timing_fields) != 2:
        message = "Expected start and finish increment"
        raise _problem(message, timing_line)
    start = _integer(timing_fields[0], timing_line)
    finish = _integer(timing_fields[1], timing_line, minimum=1, maximum=2000)
    if start != 0:
        message = "Direct DESIGN supports only start increment zero"
        raise _problem(message, timing_line, unsupported=True)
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
        raise _problem(message, unsupported=True)
    return _parse_direct_depth_stm(source)


def _parse_direct_depth_stm(source: SourceDocument) -> ParsedDocument[DirectDepthStorm]:
    lines = source.lines
    fit = lines[1].strip() == "FIT"
    records = _raw_records(lines, 2)
    if len(records) < 4:
        message = "Missing direct DESIGN storm records"
        raise _problem(message)
    dt, horizon, start, finish, header_spans = _direct_design_header(records)
    marker_line, marker = records[2]
    if (fit and (len(marker) > 28 or any(ord(char) < 32 for char in marker))) or (
        not fit and marker != "Pluviograph 1"
    ):
        message = "Only the Pluviograph 1 direct DESIGN layout is characterised"
        raise _problem(message, marker_line, unsupported=True)
    depths, final_index, depth_spans = _terminated(records, 3, "interval_depth_mm", allow_tabs=fit)
    if len(depths) != finish - start:
        message = "Direct DESIGN rainfall length differs from the declared burst interval count"
        raise _problem(message, records[1][0])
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
        raise _problem(str(exc)) from exc
    spans = (*header_spans, SourceSpan("pluviograph_name", marker_line, marker), *depth_spans, *observation_spans)
    return ParsedDocument("fit_direct_depth" if fit else "design_direct_depth", source, model, spans)


def _direct_depth_observations(
    records: list[tuple[int, str]], start: int, *, fit: bool
) -> tuple[tuple[ObservedHydrograph, ...], tuple[SourceSpan, ...]]:
    if start == len(records):
        return (), ()
    line, timing = records[start]
    fields = _csv(timing, line)
    pair_fields = 3 if fit else 7
    if (
        len(fields) != pair_fields
        or _number(fields[-1], line) != -99
        or not any("\t" in raw for _, raw in records[start + 1 :])
    ):
        message = "Trailing records after the direct DESIGN rainfall depths"
        raise _problem(message, line)
    return _parse_observed_hydrographs(records, start, allow_tabs=True)


def _has_direct_design_signature(lines: tuple[str, ...]) -> bool:
    if len(lines) < 3 or lines[1].strip() not in ("DESIGN", "FIT"):
        return False
    for line_number, line in enumerate(lines[2:], start=3):
        if not line.strip() or _is_comment(line):
            continue
        try:
            fields = _csv(line, line_number)
            return len(fields) == 6 and tuple(_number(token, line_number) for token in fields[2:]) == (1, 1, 0, -99)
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
        raise _problem(message, unsupported=True)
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
            lines.extend((_safe_label(item.label), "\t".join([*map(str, item.discharge_m3_s), "-99"])))
    lines.append("")
    result = "\n".join(lines).encode("utf-8")
    if parse_direct_design_stm(result).model != model:
        message = "Direct DESIGN export would alter the typed storm model"
        raise ValueError(message)
    return result


def parse_bytes(
    data: bytes, suffix: str
) -> (
    ParsedDocument[ParameterSet]
    | ParsedDocument[CatchmentModel]
    | ParsedDocument[StormModel]
    | ParsedDocument[DirectDepthStorm]
):
    """Content parser; suffix is only a declared dialect selection."""
    extension = suffix.lower().lstrip(".")
    if extension == "par":
        return parse_cmd_par(data)
    if extension == "catg" or (extension == "cat" and b"C RORB_GE " in data[:1024]):
        return parse_catg(data)
    if extension == "stm":
        return parse_stm(data)
    message = f"Uncharacterised RORB input dialect: {extension}"
    raise _problem(message, unsupported=True)


def read_file(
    path: Path,
) -> (
    ParsedDocument[ParameterSet]
    | ParsedDocument[CatchmentModel]
    | ParsedDocument[StormModel]
    | ParsedDocument[DirectDepthStorm]
):
    """Opt-in, read-only filesystem adapter. References in a .par are never followed."""
    return parse_bytes(path.read_bytes(), path.suffix)


def _safe_label(label: str) -> str:
    if any(char in label for char in (",", "\n", "\r", "\x00")):
        message = "Canonical labels cannot contain commas or record delimiters"
        raise ValueError(message)
    if label.strip() != label:
        message = "Canonical labels cannot start or end with whitespace"
        raise ValueError(message)
    return label


def _canonical_ids(model: CatchmentModel | StormModel) -> None:
    if isinstance(model, CatchmentModel):
        collections = (
            (tuple(item.identifier for item in model.subareas), "area_"),
            (tuple(item.identifier for item in model.reaches), "reach_"),
            (tuple(item.identifier for item in model.print_locations), "print_"),
        )
    else:
        collections = ((model.subarea_ids, "area_"),)
    for ids, prefix in collections:
        if ids != tuple(f"{prefix}{index + 1}" for index in range(len(ids))):
            message = "Legacy format cannot represent arbitrary object IDs; use stable ordinal IDs"
            raise ValueError(message)


def serialize_cmd_par(model: ParameterSet) -> bytes:
    """Canonical CMD V2; all field labels have the documented fixed ten-column prefix."""
    model.__post_init__()
    if any("\t" in name or name != name.strip() for name in (model.catchment_reference, model.storm_reference)):
        message = "Canonical CMD references cannot contain tabs or surrounding spaces"
        raise ValueError(message)
    lines = [
        "# BEGIN",
        f"Cat file :{model.catchment_reference}",
        f"Stm file :{model.storm_reference}",
        f"Lumped kc:{'T' if model.lumped_kc else 'F'}",
        f"Verbosity:{model.verbosity}",
        f"Lossmodel:{model.loss_model}",
        f"Num ISA  :{model.num_isa}",
    ]
    lines.extend(f"ISA {item.isa:<5}:{item.kc},{item.m}" for item in model.routing)
    lines.append(f"Num burst:{model.num_bursts}")
    lines.extend(f"ISA {item.isa:<5}:{item.initial_loss_mm},{item.continuing}" for item in model.losses)
    return ("\n".join([*lines, "# END", ""])).encode("utf-8")


class CatgWriterLossError(ValueError):
    """The PyRomb representation would not round-trip all typed CATG semantics."""


# The writer's public ordered-record API is deliberately loaded only on export.
# Ordinary source parsing and routing never import PyRomb or its GIS dependencies.
_GraphNode = tuple[int, str, float, float, int, bool, bool, Decimal, Decimal]
_GraphReach = tuple[int, str, int, int, float, float, Decimal]


def _check_catg_renderability(model: CatchmentModel) -> None:
    """Refuse exports that the pinned writer cannot preserve."""
    if any(step.code in _GAUGING_CONTROLS for step in model.controls):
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
    _canonical_ids(model)
    try:
        writer = importlib.import_module("pyromb.models.rorb")
    except ImportError as exc:
        message = "PyRomb CATG writing requires the pinned optional dependency: install -r requirements-catg.txt"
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


def serialize_catg(model: CatchmentModel) -> bytes:
    """Emit a checked CATG through PyRomb; use original_bytes() for unchanged sources.

    Explicit-reach RORB_GE 6.45 needs validated graphical data supplied through
    serialize_catg_with_drawing(). No local CATG formatter or fallback exists.
    """
    return render_catg_with_graphics(model)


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
    _canonical_ids(model)
    annotations, depth_marker = _stm_rainfall_annotations(model, subarea_areas_km2)
    lines = [
        _safe_label(model.title),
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
        lines = [_safe_label(model.title), "DESIGN", f"{model.timestep_hours},{model.calculation_increments},-99", ""]
    if model.prescribed_hydrographs:
        clocks = [
            str(increment)
            for item in model.prescribed_hydrographs
            for increment in (item.start_increment, item.finish_increment)
        ]
        lines[-1:] = [", ".join([*clocks, "-99"])]
        for item in model.prescribed_hydrographs:
            lines.extend((_safe_label(item.label), ", ".join([*map(str, item.discharge_m3_s), "-99"])))
        lines.append("")
    if model.observations:
        clocks = [
            str(increment) for item in model.observations for increment in (item.start_increment, item.finish_increment)
        ]
        lines[-1:] = [", ".join([*clocks, "-99"])]
        for item in model.observations:
            lines.extend((_safe_label(item.label), ", ".join([*map(str, item.discharge_m3_s), "-99"])))
        lines.append("")
    result = "\n".join(lines).encode("utf-8")
    if parse_design_stm(result, observed=model.observed_hydrograph is not None).model != model:
        message = "DESIGN export would alter the typed storm model"
        raise ValueError(message)
    return result


def write_new(path: Path, data: bytes) -> None:
    """No-clobber explicit output adapter. Never follows source references."""
    with path.open("xb") as stream:
        stream.write(data)


@dataclass(frozen=True, slots=True)
class S2Payload:
    """Temporary numerical boundary; not a native-parity or solver acceptance statement."""

    controls: tuple[tuple[int, float], ...]
    areas_km2: tuple[float, ...]
    timestep_hours: float
    calculation_increments: int
    percentages: tuple[float, ...]
    depths_mm: tuple[float, ...]
    initial_loss_mm: float
    continuing_loss_mm_h: float
    kc: float
    m: float
    runoff_coefficient: float | None = None
    impervious_fractions: tuple[float, ...] = ()
    pattern_basis: PatternBasis = PatternBasis.PERCENT_OF_DEPTH
    preburst_bins: int = 0
    interval_depths_mm: tuple[float, ...] = ()
    translations: tuple[tuple[int, int], ...] = ()
    reach_profiles: tuple[tuple[ReachType, float | None], ...] = ()


def _as_float(value: Decimal) -> float:
    number = float(value)
    if not math.isfinite(number):
        message = "Decimal boundary value cannot be represented as a finite float"
        raise ValueError(message)
    if value != 0 and number == 0.0:
        message = "Nonzero Decimal boundary value underflowed to zero"
        raise ValueError(message)
    return number


def _check_s2_controls(catchment: CatchmentModel, *, observed: bool, dummy_interstation: bool) -> None:
    """Refuse controls outside the independent engine's supported source profile."""
    if any(step.code == 18 for step in catchment.controls):
        message = "The independent Python engine does not implement translation diagnostic output"
        raise ValueError(message)
    if any(step.code in (9, 19) for step in catchment.controls):
        message = "The independent Python engine does not implement channel I/O"
        raise ValueError(message)
    if any(
        storage.weir is None
        or storage.pipe is not None
        or not isinstance(storage.elevation_storage, StorageElevationTable)
        for storage in catchment.storages
    ):
        message = "The independent Python engine supports only fixed, tabulated free-weir storage"
        raise ValueError(message)
    if any(step.code in (11, 12, 14, 15) for step in catchment.controls):
        message = "The independent Python engine does not implement code-11 or extended routing diagnostic output"
        raise ValueError(message)
    if catchment.raw_excess_subarea_ids:
        message = "The independent Python engine does not implement selected raw rainfall-excess exports"
        raise ValueError(message)
    gauge_codes = tuple(step.code for step in catchment.controls if step.code in _GAUGING_CONTROLS)
    if gauge_codes and not (observed or (dummy_interstation and set(gauge_codes) == {"7.2"})):
        message = "The independent Python engine does not implement fractional gauging controls"
        raise ValueError(message)


def to_s2_payload(model: RunModel) -> S2Payload:
    """Convert only the explicitly supported S2 single-storm subset, without importing S2."""
    parameters, catchment, storm = model.parameters, model.catchment, model.storm
    if storm.interval_depths_mm and storm.observations:
        message = "The independent Python engine does not implement direct DESIGN with observed gauges"
        raise ValueError(message)
    terminal_observation = (
        storm.mode == "DESIGN" and len(storm.observations) == 1 and catchment.controls[-1].code == "7.1"
    )
    dummy_interstation = storm.mode == "DESIGN" and bool(model.interstation_boundaries)
    observed_interstation = storm.mode == "TEST" and bool(model.interstation_boundaries) and bool(storm.observations)
    _check_s2_controls(
        catchment, observed=terminal_observation or observed_interstation, dummy_interstation=dummy_interstation
    )
    for observation in storm.observations:
        for value in observation.discharge_m3_s:
            _as_float(value)
    if parameters.loss_model not in (1, 2) or (
        not (dummy_interstation or observed_interstation) and (parameters.num_isa != 1 or not parameters.lumped_kc)
    ):
        message = "S2 adapter only accepts one-ISA, lumped, pervious IL/CL or IL/RoC inputs"
        raise ValueError(message)
    if parameters.loss_model == 2 and not 0 <= parameters.losses[0].continuing <= 1:
        message = "Runoff coefficient for IL/RoC must be a fraction in [0, 1]"
        raise ValueError(message)
    if storm.start_increment != 0:
        message = "S2 adapter needs rainfall starting in the first increment"
        raise ValueError(message)
    basis = PatternBasis(storm.pattern_basis)
    # The typed model validates the separate pre-burst and full burst segments.
    # Preserve their weights and split; S2 normalizes the complete event depth once.
    lengths = {item.identifier: item.length_km for item in catchment.reaches}
    steps = tuple(
        (
            7 if step.code in _GAUGING_CONTROLS else int(step.code),
            _as_float(lengths[step.reach_id]) if step.reach_id is not None else 0.0,
        )
        for step in catchment.controls
    )
    return S2Payload(
        steps,
        tuple(_as_float(item.area_km2) for item in catchment.subareas),
        _as_float(storm.timestep_hours),
        storm.calculation_increments,
        tuple(_as_float(value) for value in storm.percentages),
        tuple(_as_float(value) for value in storm.depths_mm),
        _as_float(parameters.losses[0].initial_loss_mm),
        _as_float(parameters.losses[0].continuing) if parameters.loss_model == 1 else 0.0,
        _as_float(parameters.routing[0].kc),
        _as_float(parameters.routing[0].m),
        _as_float(parameters.losses[0].continuing) if parameters.loss_model == 2 else None,
        tuple(_as_float(area.impervious_fraction) for area in catchment.subareas),
        basis,
        storm.preburst_bins,
        tuple(_as_float(value) for value in storm.interval_depths_mm),
        tuple(
            (index, step.translation_increments)
            for index, step in enumerate(catchment.controls)
            if step.code == 8 and step.translation_increments is not None
        ),
        tuple(
            (ReachType(reach.reach_type), None if reach.slope_percent is None else _as_float(reach.slope_percent))
            for reach in catchment.reaches
        ),
    )
