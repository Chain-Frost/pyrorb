"""Replay the sealed 32-archive ARR donor through the production reader, offline.

The pinned inventory is external evidence, not a bundled runtime dataset.
Run with the candidate PyRORB wheel installed, from outside the source tree.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import platform
import tempfile
import time
import tracemalloc
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from importlib.metadata import version
from itertools import product
from pathlib import Path
from typing import Never, TypedDict, cast

from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_patterns import (
    Pattern,
    PatternKind,
    PatternSet,
    parse_pattern_csv,
    parse_pattern_zip,
    read_pattern_file,
)
from pyrorb.arr_selection import select_arr2019_ensemble

# Git blob of the independently read-back donor inventory at Datapack d9621d16.
INVENTORY_BLOB = "f081696daae879e8da60a8e3484e81be25068451"
AEPS = tuple(Decimal(n) for n in (50, 20, 10, 5, 2, 1))


class Archive(TypedDict):
    archive: str
    bytes: int
    sha256: str
    members_sha256: dict[str, str]
    patterns: int
    allstats_rows: int
    increment_values: int


class Payload(TypedDict):
    id: str
    version: str
    schema: str
    manifest_path: str
    bytes: int
    sha256: str


class Inventory(TypedDict):
    archives: list[Archive]
    payloads: list[Payload]


class ManifestResource(TypedDict):
    id: str
    version: str
    schema: str
    path: str
    format: str


class Index(TypedDict):
    pack_version: str
    profile: str
    manifest_sha256: str


class Manifest(TypedDict):
    pack_version: str
    profile: str
    resources: list[ManifestResource]


def fail(message: str) -> Never:
    raise ValueError(message)


def check(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def verified(path: Path, expected: str, size: int | None = None) -> bytes:
    raw = path.read_bytes()
    check(digest(raw) == expected and (size is None or len(raw) == size), f"Identity mismatch: {path.name}")
    return raw


def inventory(path: Path) -> Inventory:
    raw = path.read_bytes()
    # This is Git object identity, not a substitute for the SHA-256 payload checks.
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    check(blob == INVENTORY_BLOB, "Expected the exact reviewed donor inventory Git blob")
    return cast("Inventory", json.loads(raw))


@dataclass(frozen=True)
class Profile:
    directory: Path
    pack_version: str
    profile: str
    manifest_sha256: str
    index_sha256: str
    payloads: dict[str, Payload]

    def pin(self, kind: PatternKind, role: str) -> dict[str, str]:
        item = self.payloads[f"arr.tp.{kind}.{role}"]
        path = self.directory / item["manifest_path"]
        return {
            "path": path.relative_to(self.directory.parent).as_posix(),
            "resource_id": item["id"],
            "resource_version": item["version"],
            "schema_id": item["schema"],
            "sha256": item["sha256"],
        }


def profile(directory: Path, donor: Inventory, index_sha: str, manifest_sha: str) -> Profile:
    directory = directory.absolute()
    index = cast("Index", json.loads(verified(directory / "installed-index.json", index_sha)))
    manifest = cast("Manifest", json.loads(verified(directory / "manifest.json", manifest_sha)))
    check(
        (index["pack_version"], index["profile"], index["manifest_sha256"])
        == (manifest["pack_version"], manifest["profile"], manifest_sha),
        "Detached index and installed manifest identities differ",
    )
    items = {item["id"]: item for item in manifest["resources"]}
    payloads = {item["id"]: item for item in donor["payloads"]}
    for key, payload in payloads.items():
        item = items[key]
        check(
            (item["version"], item["schema"], item["path"], item["format"])
            == (payload["version"], payload["schema"], payload["manifest_path"], "parquet"),
            f"Resource contract mismatch: {key}",
        )
        verified(directory / item["path"], payload["sha256"], payload["bytes"])
    return Profile(directory, manifest["pack_version"], manifest["profile"], manifest_sha, index_sha, payloads)


def components(members: dict[str, str]) -> list[dict[str, str]]:
    pairs: dict[str, dict[str, str]] = {}
    for member in members:
        prefix, _, role = Path(member).stem.rstrip().casefold().rpartition("_")
        check(role in {"increments", "allstats"}, f"Unrecognised donor member: {member}")
        pairs.setdefault(prefix, {})[role] = member
    check(all(set(pair) == {"increments", "allstats"} for pair in pairs.values()), "Incomplete donor component")
    return list(pairs.values())


def read_prepared(pack: Profile, kind: PatternKind, code: str, pairs: list[dict[str, str]]) -> PatternSet:
    data: dict[str, object] = {
        "format": "pyrorb-arr-prepared-patterns-v1",
        "family": kind,
        "pack_version": pack.pack_version,
        "profile": pack.profile,
        "manifest_sha256": pack.manifest_sha256,
        "trusted_index_sha256": pack.index_sha256,
        "archive_code": code,
        "components": pairs,
        "patterns": pack.pin(kind, "patterns"),
        "allstats": pack.pin(kind, "allstats"),
    }
    # Write only an ephemeral descriptor outside the immutable profile.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".json", dir=pack.directory.parent, delete=False
    ) as stream:
        reference = Path(stream.name)
        json.dump(data, stream)
    try:
        return read_pattern_file(reference, kind=kind)
    finally:
        reference.unlink()


def compare_stats(raw: bytes, source: PatternSet, member: str) -> int:
    provenance = source.prepared
    if provenance is None:
        fail("Prepared provenance missing")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = [field.strip() for field in next(reader)]
    while header and not header[-1]:
        header.pop()
    rows = list(reader)
    check(len(rows) == len(provenance.allstats_rows), f"AllStats row count mismatch: {member}")
    for number, (row, actual) in enumerate(zip(rows, provenance.allstats_rows, strict=True), 2):
        check(not any(value.strip() for value in row[len(header) :]), f"Unexpected AllStats values: {member}:{number}")
        expected = dict(zip(header, row[: len(header)], strict=True))
        values = {key: value for key, value in actual.values if value is not None}
        check(
            actual.identity.member == member and actual.identity.row == number and values == expected,
            f"AllStats mismatch: {member}:{number}",
        )
    return len(rows)


def selection(source: PatternSet, area: Decimal, duration: int, aep: Decimal, region: str) -> tuple[Pattern, ...] | str:
    try:
        return select_arr2019_ensemble(
            source, catchment_area_km2=area, duration_min=duration, aep_percent=aep, region=region
        ).patterns
    except ARRFormatError as exc:
        return str(exc)


def compare_selections(original: PatternSet, prepared: PatternSet) -> tuple[int, int, float, float]:
    matches = refusals = 0
    csv_seconds = parquet_seconds = 0.0
    durations = sorted({p.duration_min for p in original.patterns})
    regions = sorted({p.region for p in original.patterns})
    areas = (
        [Decimal(2)]
        if original.kind == "point"
        else sorted({Decimal(p.area_bin) for p in original.patterns if p.area_bin is not None})
    )
    for area, duration, aep, region in product(areas, durations, AEPS, regions):
        start = time.perf_counter()
        expected = selection(original, area, duration, aep, region)
        csv_seconds += time.perf_counter() - start
        start = time.perf_counter()
        actual = selection(prepared, area, duration, aep, region)
        parquet_seconds += time.perf_counter() - start
        check(actual == expected, f"Selection mismatch: {region}, {area}, {duration}, {aep}")
        if isinstance(actual, str):
            refusals += 1
        else:
            matches += 1
    return matches, refusals, csv_seconds, parquet_seconds


def peak_python_bytes(load: Callable[[], PatternSet]) -> int:
    # Separate memory observation from the timed comparisons; tracemalloc
    # observes Python allocations, not all native Arrow/RSS memory.
    tracemalloc.start()
    try:
        source = load()
        check(bool(source.patterns), "Empty memory-control pattern set")
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def _empty_peak_allocations() -> dict[str, dict[str, int]]:
    return {}


@dataclass
class Result:
    point: int = 0
    areal: int = 0
    refusals: int = 0
    patterns: int = 0
    allstats: int = 0
    increments: int = 0
    archives: int = 0
    components: int = 0
    zip_refusals: int = 0
    csv_load_seconds: float = 0.0
    prepared_load_seconds: float = 0.0
    csv_selection_seconds: float = 0.0
    prepared_selection_seconds: float = 0.0
    python_peak_allocations: dict[str, dict[str, int]] = field(default_factory=_empty_peak_allocations)


def compare_component(
    archive: zipfile.ZipFile, pair: dict[str, str], pack: Profile, kind: PatternKind, code: str, result: Result
) -> None:
    member = pair["increments"]
    start = time.perf_counter()
    original = parse_pattern_csv(archive.read(member), kind=kind, locator=member)
    result.csv_load_seconds += time.perf_counter() - start
    start = time.perf_counter()
    prepared = read_prepared(pack, kind, code, [pair])
    result.prepared_load_seconds += time.perf_counter() - start
    if code == "Rwest":
        result.python_peak_allocations[kind] = {
            "csv_load_bytes": peak_python_bytes(lambda: parse_pattern_csv(archive.read(member), kind=kind)),
            "prepared_load_bytes": peak_python_bytes(lambda: read_prepared(pack, kind, code, [pair])),
        }
    provenance = prepared.prepared
    if provenance is None:
        fail("Prepared provenance missing")
    check(original.patterns == prepared.patterns, f"Pattern parity failure: {code}/{member}")
    check(
        [(row.member, row.row) for row in provenance.pattern_rows]
        == [(member, number) for number in range(2, len(original.patterns) + 2)],
        f"Pattern row identity failure: {code}/{member}",
    )
    result.allstats += compare_stats(archive.read(pair["allstats"]), prepared, pair["allstats"])
    result.patterns += len(prepared.patterns)
    result.increments += sum(len(pattern.increments_percent) for pattern in prepared.patterns)
    result.components += 1
    matches, refusals, csv_seconds, parquet_seconds = compare_selections(original, prepared)
    if kind == "point":
        result.point += matches
        check(refusals == 0, "Unexpected point refusal")
    else:
        result.areal += matches
        result.refusals += refusals
    result.csv_selection_seconds += csv_seconds
    result.prepared_selection_seconds += parquet_seconds


def compare_archive(entry: Archive, cache: Path, pack: Profile, result: Result) -> None:
    name = entry["archive"]
    family, _, code = Path(name).stem.partition("_")
    kind: PatternKind = "point" if family == "Point" else "areal"
    check(family in {"Point", "Areal"}, f"Unexpected archive family: {name}")
    raw = verified(cache / name, entry["sha256"], entry["bytes"])
    pairs = components(entry["members_sha256"])
    before = (result.patterns, result.allstats, result.increments)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        check(set(archive.namelist()) == set(entry["members_sha256"]), f"Member inventory mismatch: {name}")
        for member, expected in entry["members_sha256"].items():
            check(digest(archive.read(member)) == expected, f"Member hash mismatch: {name}/{member}")
        for pair in pairs:
            compare_component(archive, pair, pack, kind, code, result)
    check(
        (result.patterns - before[0], result.allstats - before[1], result.increments - before[2])
        == (entry["patterns"], entry["allstats_rows"], entry["increment_values"]),
        f"Archive population mismatch: {name}",
    )
    try:
        original_zip = parse_pattern_zip(raw, kind=kind)
    except ARRFormatError as exc:
        check(
            name == "Point_FLTeast.zip" and "no *Increments.csv members" in str(exc), f"Unexpected ZIP refusal: {name}"
        )
        result.zip_refusals += 1
    else:
        check(name != "Point_FLTeast.zip", "Historical FLTeast ZIP refusal unexpectedly changed")
        prepared_zip = read_prepared(pack, kind, code, pairs)
        check(original_zip.patterns == prepared_zip.patterns, f"Combined archive order mismatch: {name}")
    result.archives += 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--archives", required=True, type=Path)
    parser.add_argument("--installed-profile", required=True, type=Path)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    donor = inventory(args.inventory)
    pack = profile(args.installed_profile, donor, args.index_sha256, args.manifest_sha256)
    result = Result()
    start = time.perf_counter()
    for entry in donor["archives"]:
        compare_archive(entry, args.archives, pack, result)
    check(
        (result.archives, result.components, result.patterns, result.allstats, result.increments)
        == (32, 40, 32220, 32783, 831120),
        "Donor population mismatch",
    )
    check(
        (result.point, result.areal, result.refusals, result.zip_refusals) == (2880, 10680, 120, 1),
        "Predeclared production comparison population mismatch",
    )
    receipt = {
        "status": "passed",
        "pyrorb": version("pyrorb"),
        "pyarrow": version("pyarrow"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "inventory_git_blob": INVENTORY_BLOB,
        "pack_version": pack.pack_version,
        "profile": pack.profile,
        "index_sha256": pack.index_sha256,
        "manifest_sha256": pack.manifest_sha256,
        "wall_seconds": time.perf_counter() - start,
        "memory_scope": "Separate warm Rwest load controls: Python traced peak bytes, excluding native Arrow/RSS.",
        **vars(result),
    }
    with args.receipt.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
