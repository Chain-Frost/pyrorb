"""Lossless source records, typed diagnostics and token grammar shared by the input formats."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Generic, Literal

from typing_extensions import TypeVar

from ..rorb_documents import decimal_number
from ..rorb_model import FractionalControlCode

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
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eEdD][+-]?[0-9]+)?\Z")
GAUGING_CONTROLS: tuple[FractionalControlCode, ...] = ("7.1", "7.2")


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


def problem(message: str, line: int | None = None, *, unsupported: bool = False) -> FormatProblem:
    return FormatProblem(
        "unsupported" if unsupported else "invalid",
        "unsupported_construct" if unsupported else "malformed_record",
        message,
        line,
    )


def parse_number(token: str, line: int) -> Decimal:
    clean = token.strip()
    if NUMBER.fullmatch(clean) is None:
        message = f"Invalid numeric token {token!r}"
        raise problem(message, line)
    try:
        return decimal_number(clean)
    except ValueError as exc:
        raise problem(str(exc), line) from exc


def parse_integer(token: str, line: int, *, minimum: int = 0, maximum: int = 1_000_000) -> int:
    value = parse_number(token, line)
    if value != value.to_integral_value() or not minimum <= value <= maximum:
        message = f"Expected integer in [{minimum}, {maximum}]: {token!r}"
        raise problem(message, line)
    return int(value)


def raw_records(lines: tuple[str, ...], start: int) -> list[tuple[int, str]]:
    return [
        (index + 1, line.strip())
        for index, line in enumerate(lines[start:], start=start)
        if line.strip() and not is_comment(line)
    ]


def is_comment(line: str) -> bool:
    stripped = line.lstrip()
    return stripped == "C" or stripped.startswith(("C ", "C\t"))


def csv_fields(line: str, location: int) -> list[str]:
    tokens = [token.strip() for token in line.split(",")]
    if tokens and not tokens[-1]:
        tokens.pop()
    if not tokens or any(not token for token in tokens):
        message = "Missing or empty comma-separated numeric field"
        raise problem(message, location)
    return tokens


def terminated(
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
        tokens = storage_fields(raw) if storage_table else csv_fields(raw, line)
        for token_index, token in enumerate(tokens):
            value = parse_number(token, line)
            if value == -99:
                if not values or token_index != len(tokens) - 1:
                    message = f"Malformed -99 terminator in {category}"
                    raise problem(message, line)
                return tuple(values), index + 1, tuple(spans)
            if value < 0 and not signed:
                message = f"Negative {category} value"
                raise problem(message, line)
            if len(values) >= 100_000:
                message = f"Excessive {category} sequence length"
                raise problem(message, line)
            values.append(value)
            spans.append(SourceSpan(category, line, token))
    message = f"Missing -99 terminator in {category}"
    raise problem(message)


def storage_fields(raw: str, *, data_prefix_fields: int = 0, ge_annotation: bool = False) -> list[str]:
    if ge_annotation:
        # GE 6.52 annotates counted numeric definitions after a comma.
        raw = re.split(r",\s*(?=[A-Za-z])", raw, maxsplit=1)[0]
    separator = r"\s*,\s*|\s+"
    parts = re.split(separator, raw, maxsplit=data_prefix_fields) if data_prefix_fields else [raw]
    # Table 5-2 permits whitespace separators and a comma annotation after -99.
    data = re.split(r"(?<![^,\s])-99\s*,", parts[-1], maxsplit=1)
    record = data[0] if len(data) == 1 else f"{data[0]}-99"
    return [*parts[:-1], *re.split(separator, record.removesuffix(",").strip())]
