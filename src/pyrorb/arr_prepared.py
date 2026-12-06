"""Read the source-bound Datapack ARR Parquet tables, without CSV/ZIP reconstruction."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Never, cast

import pyarrow as pa
import pyarrow.parquet as pq

from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_patterns import (
    Pattern,
    PatternKind,
    PatternSet,
    PatternSource,
    PreparedAllStatsRow,
    PreparedComponent,
    PreparedPatternProvenance,
    PreparedPatternReference,
    PreparedResourcePin,
    PreparedSourceRow,
)

REFERENCE_FORMAT = "pyrorb-arr-prepared-patterns-v1"
MAX_REFERENCE_BYTES = 64 * 1024
MAX_RESOURCE_BYTES = 32 * 1024 * 1024
MAX_RESOURCE_ROWS = 100_000

_PATTERN_SCHEMA = pa.schema(
    [
        ("family", pa.string()),
        ("archive_code", pa.string()),
        ("source_member", pa.string()),
        ("source_row", pa.int64()),
        ("event_id", pa.int64()),
        ("duration_minutes", pa.int64()),
        ("timestep_minutes", pa.int64()),
        ("region", pa.string()),
        ("aep_category", pa.string()),
        ("area_km2", pa.float64()),
        ("increments_percent", pa.list_(pa.field("element", pa.float64()))),
    ]
)
_IDENTITY = {
    "family": pa.string(),
    "archive_code": pa.string(),
    "source_member": pa.string(),
    "source_row": pa.int64(),
}


def _fail(message: str) -> Never:
    raise ARRFormatError(message)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"Duplicate prepared ARR reference field: {key}")
        result[key] = value
    return result


def _object(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict):
        _fail("Prepared ARR reference requires an object")
    result = cast("dict[str, object]", value)
    if set(result) != keys:
        _fail("Unknown or missing prepared ARR reference fields")
    return result


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        _fail("Expected a nonempty prepared ARR identity")
    return value


def _digest(value: object) -> str:
    digest = _text(value)
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        _fail("Expected an independently pinned lowercase SHA-256")
    return digest


def _resource(value: object, kind: PatternKind, role: str) -> PreparedResourcePin:
    row = _object(value, {"path", "resource_id", "resource_version", "schema_id", "sha256"})
    resource_id = f"arr.tp.{kind}.{role}"
    if (row["resource_id"], row["resource_version"], row["schema_id"]) != (
        resource_id,
        "1.0.0",
        f"{resource_id}-v1",
    ):
        _fail(f"Unsupported prepared ARR resource identity, version or schema: {resource_id}")
    return PreparedResourcePin(
        _text(row["path"]),
        _text(row["resource_id"]),
        _text(row["resource_version"]),
        _text(row["schema_id"]),
        _digest(row["sha256"]),
    )


def _component_key(member: str, role: str) -> tuple[PurePosixPath, str]:
    # Match the canonical preparation rule; retain the original member spelling.
    path = PurePosixPath(member)
    prefix, _, suffix = path.stem.rstrip().casefold().rpartition("_")
    if not prefix or path.suffix.casefold() != ".csv" or suffix != role:
        _fail(f"Invalid prepared ARR {role} member name")
    return path.parent, prefix


def _components(value: object) -> tuple[PreparedComponent, ...]:
    if not isinstance(value, list):
        _fail("Prepared ARR reference requires explicit component pairs")
    items = cast("list[object]", value)
    if not 1 <= len(items) <= 64:
        _fail("Prepared ARR reference requires explicit component pairs")
    result: list[PreparedComponent] = []
    for item in items:
        row = _object(item, {"increments", "allstats"})
        pair = PreparedComponent(_text(row["increments"]), _text(row["allstats"]))
        if _component_key(pair.increments, "increments") != _component_key(pair.allstats, "allstats"):
            _fail("Prepared ARR increment and AllStats members do not describe the same component")
        result.append(pair)
    if len({p.increments for p in result}) != len(result) or len({p.allstats for p in result}) != len(result):
        _fail("Duplicate prepared ARR component selection")
    return tuple(result)


def _reference(raw: bytes, kind: PatternKind) -> PreparedPatternReference:
    if not raw or len(raw) > MAX_REFERENCE_BYTES:
        _fail("Prepared ARR reference is empty or exceeds 64 KiB")
    try:
        decoded: object = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        msg = "Malformed prepared ARR reference JSON"
        raise ARRFormatError(msg) from exc
    row = _object(
        decoded,
        {
            "format",
            "family",
            "pack_version",
            "profile",
            "manifest_sha256",
            "trusted_index_sha256",
            "archive_code",
            "components",
            "patterns",
            "allstats",
        },
    )
    if row["format"] != REFERENCE_FORMAT or row["family"] != kind:
        _fail("Prepared ARR reference format or point/areal family differs from the explicit selection")
    patterns = _resource(row["patterns"], kind, "patterns")
    allstats = _resource(row["allstats"], kind, "allstats")
    if patterns.resource_id == allstats.resource_id or patterns.path == allstats.path:
        _fail("Prepared ARR increment and AllStats resources must be distinct")
    return PreparedPatternReference(
        _text(row["pack_version"]),
        _text(row["profile"]),
        _digest(row["manifest_sha256"]),
        _digest(row["trusted_index_sha256"]),
        _text(row["archive_code"]),
        _components(row["components"]),
        patterns,
        allstats,
    )


def _verified_bytes(root: Path, pin: PreparedResourcePin) -> bytes:
    relative = Path(pin.path)
    if (
        relative.is_absolute()
        or relative.drive
        or ".." in relative.parts
        or "\\" in pin.path
        or ":" in pin.path
        or relative.suffix.lower() != ".parquet"
    ):
        _fail("Prepared ARR resource must be a contained relative Parquet path")
    path = root / relative
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root.resolve(strict=True)) or not resolved.is_file():
        _fail("Prepared ARR resource is not a regular file within the reference directory")
    with resolved.open("rb") as stream:
        raw = stream.read(MAX_RESOURCE_BYTES + 1)
    if not raw or len(raw) > MAX_RESOURCE_BYTES or hashlib.sha256(raw).hexdigest() != pin.sha256:
        _fail(f"Prepared ARR resource size or SHA-256 mismatch: {pin.resource_id}")
    return raw


def _check_stats_schema(schema: pa.Schema) -> None:
    if len(set(schema.names)) != len(schema.names) or not _IDENTITY.keys() <= set(schema.names):
        _fail("Invalid prepared ARR AllStats identity columns")
    if not any(name.startswith("source_") and name not in _IDENTITY for name in schema.names):
        _fail("Prepared ARR AllStats source columns are absent")
    for name in schema.names:
        column = cast("pa.Field[pa.DataType]", schema.field(name))  # pyright: ignore[reportUnknownMemberType]
        if column.name in _IDENTITY:
            expected = _IDENTITY[column.name]
        elif column.name.startswith("source_"):
            expected = pa.string()
        else:
            _fail("Unknown prepared ARR AllStats column")
        if column.type != expected:
            _fail("Incompatible prepared ARR AllStats column type")


def _check_row_order(rows: list[dict[str, object]], family: str, archive: str, members: tuple[str, ...]) -> None:
    next_row = dict.fromkeys(members, 2)
    for row in rows:
        identity = _identity(row)
        if row["family"] != family or row["archive_code"] != archive or identity.row != next_row.get(identity.member):
            _fail("Prepared ARR source row identity or order is invalid")
        next_row[identity.member] += 1
    if any(row == 2 for row in next_row.values()):
        _fail("Explicit prepared ARR archive/component member is unavailable")


def _read_rows(
    raw: bytes,
    *,
    kind: PatternKind,
    archive: str,
    members: tuple[str, ...],
    stats: bool,
) -> list[dict[str, object]]:
    family = "Point" if kind == "point" else "Areal"
    try:
        reader = pq.ParquetFile(pa.BufferReader(raw))
        metadata = reader.metadata
        if not 1 <= metadata.num_rows <= MAX_RESOURCE_ROWS:
            _fail("Prepared ARR Parquet row population is empty or exceeds limit")
        if stats:
            _check_stats_schema(reader.schema_arrow)
        elif not reader.schema_arrow.equals(_PATTERN_SCHEMA):
            _fail("Incompatible prepared ARR increments schema")
        # Read only the explicit archive/member selection; retain table order.
        # PyArrow accepts this conjunction of filters; its stubs do not infer the mixed operators.
        table = pq.read_table(  # pyright: ignore[reportUnknownMemberType]
            pa.BufferReader(raw),
            filters=[  # pyright: ignore[reportArgumentType]
                ("family", "=", family),
                ("archive_code", "=", archive),
                ("source_member", "in", list(members)),
            ],
        )
    except (pa.ArrowException, OSError) as exc:
        msg = "Cannot decode prepared ARR Parquet resource"
        raise ARRFormatError(msg) from exc
    rows = cast("list[dict[str, object]]", table.to_pylist())
    _check_row_order(rows, family, archive, members)
    return rows


def _integer(value: object, *, minimum: int = 0, maximum: int | None = None) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        _fail("Invalid prepared ARR integer")
    if maximum is not None and value > maximum:
        _fail("Prepared ARR integer exceeds limit")
    return value


def _identity(row: dict[str, object]) -> PreparedSourceRow:
    return PreparedSourceRow(_text(row["source_member"]), _integer(row["source_row"], minimum=2))


def _decimal(value: object) -> Decimal:
    if not isinstance(value, float):
        _fail("Expected a float64 prepared ARR value")
    number = Decimal(str(value))
    if not number.is_finite():
        _fail("Nonfinite prepared ARR value")
    return number


def _pattern(row: dict[str, object], kind: PatternKind) -> Pattern:
    increments = row["increments_percent"]
    if not isinstance(increments, list):
        _fail("Prepared ARR increments must be an ordered array")
    area = row["area_km2"]
    band = row["aep_category"]
    area_bin: str | None = None
    aep_band: str | None = None
    if kind == "point":
        if area is not None:
            _fail("Unexpected area in prepared point pattern")
        aep_band = _text(band).strip().lower()
    else:
        if band is not None:
            _fail("Unexpected frequency metadata in prepared unbanded areal pattern")
        area_value = _decimal(area)
        if area_value <= 0 or area_value != area_value.to_integral_value():
            _fail("Invalid prepared ARR area bin")
        area_bin = str(int(area_value))
    return Pattern(
        event_id=str(_integer(row["event_id"])),
        duration_min=_integer(row["duration_minutes"], minimum=1, maximum=10080),
        timestep_min=_integer(row["timestep_minutes"], minimum=1, maximum=10080),
        region=_text(row["region"]).strip(),
        aep_band=aep_band,
        increments_percent=tuple(_decimal(value) for value in cast("list[object]", increments)),
        area_bin=area_bin,
    )


def _stats_row(row: dict[str, object]) -> PreparedAllStatsRow:
    values: list[tuple[str, str | None]] = []
    for column, value in row.items():
        if column in _IDENTITY:
            continue
        if value is not None and not isinstance(value, str):
            _fail("Invalid prepared ARR AllStats source value")
        values.append((column.removeprefix("source_"), value))
    return PreparedAllStatsRow(_identity(row), tuple(values))


def parse_prepared_pattern_reference(
    raw: bytes,
    *,
    path: Path,
    kind: PatternKind,
    rounding_budget_percent: Decimal = Decimal(0),
) -> PatternSet:
    """Consume verified-resource pins; never discover a pack or fall back to source archives.

    The caller must obtain the pins from an independently trusted registry
    or manifest. Rehash the exact bytes passed to PyArrow. The descriptor
    itself is the source identity for saved plans and replay.
    """
    reference = _reference(raw, kind)
    root = path.absolute().parent
    resources = (reference.patterns, reference.allstats)
    pattern_bytes, stats_bytes = (_verified_bytes(root, pin) for pin in resources)
    rows = _read_rows(
        pattern_bytes,
        kind=kind,
        archive=reference.archive_code,
        members=tuple(pair.increments for pair in reference.components),
        stats=False,
    )
    metadata = _read_rows(
        stats_bytes,
        kind=kind,
        archive=reference.archive_code,
        members=tuple(pair.allstats for pair in reference.components),
        stats=True,
    )
    provenance = PreparedPatternProvenance(
        reference, tuple(_identity(row) for row in rows), tuple(_stats_row(row) for row in metadata)
    )
    return PatternSet(
        kind=kind,
        source_sha256=hashlib.sha256(raw).hexdigest(),
        raw_bytes=raw,
        source_locator=str(path.absolute()),
        members=(
            PatternSource(reference.patterns.path, reference.patterns.sha256, len(pattern_bytes)),
            PatternSource(reference.allstats.path, reference.allstats.sha256, len(stats_bytes)),
        ),
        patterns=tuple(_pattern(row, kind) for row in rows),
        rounding_budget_percent=rounding_budget_percent,
        prepared=provenance,
    )
