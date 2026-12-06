"""Prepared ARR input route: synthetic component and production selection parity."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_design_batch import run_design_batch
from pyrorb.arr_patterns import PatternKind, PatternSet, read_pattern_file
from pyrorb.arr_selection import select_arr2019_ensemble
from pyrorb.arr_storm import storm_from_bom
from pyrorb.bom_ifd import read_bom_ifd_csv
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).parents[1] / "examples"


def _write_table(path: Path, rows: list[dict[str, object]], schema: pa.Schema) -> None:
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)  # pyright: ignore[reportUnknownMemberType]


def _pin(path: Path, resource_id: str) -> dict[str, object]:
    return {
        "path": path.name,
        "resource_id": resource_id,
        "resource_version": "1.0.0",
        "schema_id": f"{resource_id}-v1",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def _fixture(root: Path, kind: PatternKind, *, count: int = 10) -> tuple[Path, Path, dict[str, object]]:
    family = "Point" if kind == "point" else "Areal"
    increment_name = "FLT_Increments .csv"
    stats_name = "FLT_AllStats.csv"
    source_csv = root / increment_name
    header = (
        "EventID,Duration,TimeStep,Region,AEP,Increments"
        if kind == "point"
        else "EventID,Duration,TimeStep,Region,Area,Increments"
    )
    group = "rare" if kind == "point" else "100"
    values = [f"{n},60,30,Component,{group},12.5,87.5" for n in range(1, count + 1)]
    source_csv.write_text("\n".join((header, *values)) + "\n", encoding="utf-8")
    rows: list[dict[str, object]] = []
    stats: list[dict[str, object]] = []
    for archive, member, region in (
        ("Combined", increment_name, "Component"),
        ("Combined", "Second_Increments.csv", "Second"),
        ("Other", "Other_Increments.csv", "Other"),
    ):
        rows.extend(
            {
                "family": family,
                "archive_code": archive,
                "source_member": member,
                "source_row": n + 1,
                "event_id": n,
                "duration_minutes": 60,
                "timestep_minutes": 30,
                "region": region,
                "aep_category": group if kind == "point" else None,
                "area_km2": 100.0 if kind == "areal" else None,
                "increments_percent": [12.5, 87.5],
            }
            for n in range(1, count + 1)
        )
        stats.extend(
            {
                "family": family,
                "archive_code": archive,
                "source_member": stats_name if member == increment_name else f"{region}_AllStats.csv",
                "source_row": n + 1,
                "source_Event ID": str(n),
                "source_Burst Loading": "extra" if n == count + 1 else "front",
            }
            for n in range(1, count + 2)
        )
    increments = root / "patterns.parquet"
    allstats = root / "allstats.parquet"
    _write_table(
        increments,
        rows,
        pa.schema(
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
        ),
    )
    _write_table(
        allstats,
        stats,
        pa.schema(
            [
                ("family", pa.string()),
                ("archive_code", pa.string()),
                ("source_member", pa.string()),
                ("source_row", pa.int64()),
                ("source_Event ID", pa.string()),
                ("source_Burst Loading", pa.string()),
            ]
        ),
    )
    data: dict[str, object] = {
        "format": "pyrorb-arr-prepared-patterns-v1",
        "family": kind,
        "pack_version": "synthetic.1",
        "profile": "arr-temporal-patterns",
        "manifest_sha256": "a" * 64,
        "trusted_index_sha256": "b" * 64,
        "archive_code": "Combined",
        "components": [{"increments": increment_name, "allstats": stats_name}],
        "patterns": _pin(increments, f"arr.tp.{kind}.patterns"),
        "allstats": _pin(allstats, f"arr.tp.{kind}.allstats"),
    }
    reference = root / "prepared.json"
    reference.write_text(json.dumps(data), encoding="utf-8")
    return reference, source_csv, data


def _select(source: PatternSet, kind: PatternKind) -> tuple[str, ...]:
    selection = select_arr2019_ensemble(
        source,
        catchment_area_km2=Decimal(2 if kind == "point" else 100),
        duration_min=60,
        aep_percent=Decimal(1),
        region="Component",
    )
    return selection.event_ids


@pytest.mark.parametrize("kind", ["point", "areal"])
def test_prepared_selection_and_rainfall_match_csv(tmp_path: Path, kind: PatternKind) -> None:
    reference, source_csv, _ = _fixture(tmp_path, kind)
    original = read_pattern_file(source_csv, kind=kind)
    prepared = read_pattern_file(reference, kind=kind)
    assert original.patterns == prepared.patterns
    assert _select(original, kind) == _select(prepared, kind) == tuple(str(n) for n in range(1, 11))
    assert prepared.source_sha256 == hashlib.sha256(reference.read_bytes()).hexdigest()
    assert prepared.raw_bytes == reference.read_bytes()
    assert prepared.prepared is not None
    assert prepared.prepared.reference.archive_code == "Combined"
    assert [row.member for row in prepared.prepared.pattern_rows] == [source_csv.name] * 10
    assert [row.row for row in prepared.prepared.pattern_rows] == list(range(2, 12))
    assert len(prepared.prepared.allstats_rows) == 11
    assert dict(prepared.prepared.allstats_rows[-1].values)["Burst Loading"] == "extra"
    bom = read_bom_ifd_csv(EXAMPLES / "arr-design-synthetic-ifd.csv")
    left = storm_from_bom(bom, bom.probability("1%"), original, original.patterns[0])
    source_csv.unlink()
    right = storm_from_bom(bom, bom.probability("1%"), prepared, prepared.patterns[0])
    assert left.increments_mm == right.increments_mm
    assert left.total_mm == right.total_mm
    assert left.end_times_min == right.end_times_min
    assert read_pattern_file(reference, kind=kind) == prepared


def test_prepared_combined_component_order(tmp_path: Path) -> None:
    reference, source_csv, data = _fixture(tmp_path, "point")
    data["components"] = [
        {"increments": "Second_Increments.csv", "allstats": "Second_AllStats.csv"},
        {"increments": source_csv.name, "allstats": "FLT_AllStats.csv"},
    ]
    reference.write_text(json.dumps(data), encoding="utf-8")
    prepared = read_pattern_file(reference, kind="point")
    assert prepared.prepared is not None
    assert [row.member for row in prepared.prepared.pattern_rows] == [source_csv.name] * 10 + [
        "Second_Increments.csv"
    ] * 10
    assert _select(prepared, "point") == tuple(str(n) for n in range(1, 11))
    assert len(prepared.prepared.allstats_rows) == 22


def test_prepared_incomplete_ensemble_preserves_refusal(tmp_path: Path) -> None:
    reference, source_csv, _ = _fixture(tmp_path, "areal", count=1)
    for path in (reference, source_csv):
        with pytest.raises(ARRFormatError, match="Expected 10 areal ARR2019 patterns, got 1"):
            _select(read_pattern_file(path, kind="areal"), "areal")


def test_prepared_requires_exact_member_names_and_family(tmp_path: Path) -> None:
    reference, _, data = _fixture(tmp_path, "point")
    with pytest.raises(ARRFormatError, match="family"):
        read_pattern_file(reference, kind="areal")
    data["components"] = [{"increments": "FLT_Increments.csv", "allstats": "FLT_AllStats.csv"}]
    reference.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ARRFormatError, match="member is unavailable"):
        read_pattern_file(reference, kind="point")


def test_prepared_digest_and_containment_fail_closed(tmp_path: Path) -> None:
    reference, _, data = _fixture(tmp_path, "point")
    pin = cast("dict[str, object]", data["patterns"])
    pin["sha256"] = "c" * 64
    reference.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ARRFormatError, match="SHA-256"):
        read_pattern_file(reference, kind="point")
    pin["path"] = "../patterns.parquet"
    reference.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ARRFormatError, match="contained relative"):
        read_pattern_file(reference, kind="point")


def test_prepared_design_config_routes_same_rainfall(tmp_path: Path) -> None:
    reference, source_csv, _ = _fixture(tmp_path, "point")
    run = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    project = tmp_path / "project.json"
    write_project(project, Project("arr_design_synthetic", "explicit", EmbeddedRun(run)))
    config = tmp_path / "design.json"
    data: dict[str, object] = {
        "format": "python-runoff-routing-arr2019-design",
        "schema_version": 1,
        "project": str(project),
        "bom_ifd": str(EXAMPLES / "arr-design-synthetic-ifd.csv"),
        "temporal_patterns": str(source_csv),
        "pattern_kind": "point",
        "temporal_region": "Component",
        "arf_region": "South-West Western Australia",
        "catchment_area_km2": "2",
        "durations_min": [60],
        "aep_labels": ["1%"],
        "dry_tail_min": 120,
        "engine": "python-cmd",
        "numerical_profile": "cmd-6.44",
        "loss": {"mode": "project_il_cl"},
    }
    config.write_text(json.dumps(data), encoding="utf-8")
    original = run_design_batch(config)
    assert original.succeeded
    source_csv.unlink()
    data["temporal_patterns"] = str(reference)
    config.write_text(json.dumps(data), encoding="utf-8")
    prepared = run_design_batch(config)
    assert prepared.succeeded
    assert prepared.event_request["events"] == original.event_request["events"]
    assert [outcome.hydrographs for outcome in prepared.routed.outcomes] == [
        outcome.hydrographs for outcome in original.routed.outcomes
    ]


@pytest.mark.parametrize(
    ("key", "wrong"),
    [
        ("resource_id", "arr.tp.areal.patterns"),
        ("resource_version", "2.0.0"),
        ("schema_id", "arr.tp.point.patterns-v2"),
    ],
)
def test_prepared_resource_contract_is_explicit(tmp_path: Path, key: str, wrong: str) -> None:
    reference, _, data = _fixture(tmp_path, "point")
    cast("dict[str, object]", data["patterns"])[key] = wrong
    reference.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ARRFormatError, match="Unsupported prepared ARR resource identity"):
        read_pattern_file(reference, kind="point")
