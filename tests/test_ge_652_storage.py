"""Authored storage graph and selected-engine checks for GE 6.52."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg
from pyrorb.rorb_model import (
    RunModel,
    StorageElevationFormula,
    StorageElevationTable,
    VolumeDrawdown,
    from_json,
    to_json,
)

_HEADER = """Storage binding control
C RORB_GE 6.52
C #FILE COMMENTS
C 0
C #SUB-AREA AREA COMMENTS
C 0
C #IMPERVIOUS FRACTION COMMENTS
C 0
C #BACKGROUND IMAGE
C T F
C #NODES
C 4
C 1 0 0 1 1 0 2 A 2.000000 0 0 0 0
C 2 1 0 1 0 0 3 Upstream 0.000000 0 70 0 0
C Inlet observation
C 3 2 0 1 0 0 4 Downstream 0.000000 0 0 0 0
C 4 3 0 1 0 1 0 End 0.000000 0 70 0 0
C Outlet observation
C #REACHES
C 2
C 1 Outlet 3 4 0 1 0 0.5 0 1 0
C 2.5
C 0
C 2 Inlet 1 2 0 1 0 0.5 0 1 0
C 0.5
C 0
C #STORAGES
C 1
C 1 Test basin 2 3 1.5 0 1 3 10 1 1 0 0 0 0
C 11 5
C 2 0 0 0
C 0 0 1 0 0 0 0
C 3
C 9 11 12
C 0 1000000 2000000
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
"""

_BODY = """1
1,0.5,-99,Reach 2 node 1 Sub-area A, Reach Inlet - Route
7,PRINT
Inlet observation
16,Storage
Test basin
3,10,1,Spillway data
11,5,
2,-99
1,3,Elevation-storage data
9,0,
11,1000000,
12,2000000,
-99
5,0.5,-99,Reach 1 Reach Outlet - Route
7,PRINT
Outlet observation
0
2.00000,-99
0,-99,No impervious areas in system
"""


@pytest.mark.parametrize(("code", "print_flag"), [(6, 0), (16, 1)])
def test_graphical_storage_binds_directed_reaches_and_original_prints(
    tmp_path: Path, code: int, print_flag: int
) -> None:
    header = _HEADER.replace("3 10 1 1 0 0 0 0", f"3 10 1 {print_flag} 0 0 0 0")
    raw = (header + _BODY.replace("16,Storage", f"{code},Storage")).replace("\n", "\r\n").encode()
    doc = parse_catg(raw)
    model = doc.model
    assert original_bytes(doc) == raw
    assert from_json(to_json(model)) == model
    assert tuple(step.code for step in model.controls) == (1, 7, code, 5, 7)
    assert tuple(item.label for item in model.print_locations) == ("Inlet observation", "Outlet observation")
    spans = {span.field: span.source_text for span in doc.source_map}
    assert spans["reach_1_graphical_reach_id"] == "2"
    assert spans["reach_2_graphical_reach_id"] == "1"
    assert spans["storage_1_graphical_inlet_node_id"] == "2"
    assert spans["storage_1_graphical_outlet_node_id"] == "3"
    assert spans["storage_1_graphical_print_flag"] == str(print_flag)
    assert spans["print_1_graphical_node_id"] == "2"
    assert spans["print_2_graphical_node_id"] == "4"

    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    run = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    project = Project("storage", "legacy-rorb", EmbeddedRun(replace(run, catchment=model)))
    path = tmp_path / "project.json"
    write_project(path, project)
    result = run_engine_project(path)
    assert result.status == "computed_unvalidated"
    assert tuple(series.print_id for series in result.hydrographs) == ("print_1", "print_2")
    storage_taps = tuple(
        (tap.series_id, tap.control_index_one_based)
        for tap in result.diagnostic_flows
        if tap.quantity_kind in ("storage_inflow", "storage_outflow")
    )
    expected = (("storage_1_outflow", 3), ("storage_1_inflow", 3)) if code == 16 else ()
    assert storage_taps == expected


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("3 10 1 1", "3 8 1 1", "flag or drawdown disagrees"),
        ("16,Storage", "6,Storage", "code or name disagrees"),
        ("Test basin\n3", "Another basin\n3", "code or name disagrees"),
        ("11,5,", "11,6,", "storage definitions disagree"),
        ("11,1000000,", "11,1100000,", "storage definitions disagree"),
        ("1 Test basin 2 3", "1 Test basin 3 2", "storage endpoints disagree"),
        ("C Inlet observation", "C Another observation", "location does not match"),
        ("7,PRINT\nInlet observation", "7.2,PRINT\nInlet observation", "print code disagrees"),
        ("C 0\nC END RORB_GE", "C 1\nC END RORB_GE", "#INFLOW/OUTFLOW feature"),
        ("C #STORAGES\nC 1", "C #STORAGES\nC 2", "graphical storage declaration"),
    ],
)
def test_graphical_storage_binding_rejects_mismatches(old: str, new: str, expected: str) -> None:
    with pytest.raises(RorbFormatError, match=expected):
        parse_catg((_HEADER + _BODY).replace(old, new).encode())


def test_graphical_storage_keeps_fractional_gauging_identity() -> None:
    header = _HEADER.replace("70 0 0\nC Inlet", "72 0 0\nC Inlet")
    body = _BODY.replace("7,PRINT\nInlet", "7.2,PRINT\nInlet")
    model = parse_catg((header + body).encode()).model
    assert model.controls[1].code == "7.2"
    assert model.print_locations[0].label == "Inlet observation"


def test_graphical_storage_preserves_gauge_print_and_unprinted_terminal() -> None:
    header = (
        _HEADER.replace("C #NODES\nC 4", "C #NODES\nC 5")
        .replace("70 0 0\nC Inlet", "72 0 0\nC Inlet")
        .replace("C 4 3 0 1 0 1 0 End", "C 4 3 0 1 0 0 5 Mid")
        .replace("C #REACHES\nC 2", "C 5 4 0 1 0 1 0 End 0.000000 0 0 0 0\nC #REACHES\nC 3")
        .replace("C #STORAGES", "C 3 Final 4 5 0 1 0 0.5 0 1 0\nC 3.5\nC 0\nC #STORAGES")
    )
    body = _BODY.replace("7,PRINT\nInlet", "7.2,PRINT\nInlet").replace(
        "Outlet observation\n0\n", "Outlet observation\n5,0.5,-99,Reach 3 Reach Final - Route\n0\n"
    )
    doc = parse_catg((header + body).encode())
    assert tuple(step.code for step in doc.model.controls) == (1, "7.2", 16, 5, 7, 5)
    assert tuple(point.label for point in doc.model.print_locations) == ("Inlet observation", "Outlet observation")
    assert doc.model.unprinted_outlet_node == 5
    assert from_json(to_json(doc.model)) == doc.model


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_graphical_storage_below_table_matches_explicit_first_point_deficit(tmp_path: Path, engine: str) -> None:
    header = _HEADER.replace("3 10 1 1", "3 8 1 1").replace("C 0 1000000 2000000", "C 1000 10000 100000")
    body = (
        _BODY.replace("3,10,1,", "3,8,1,")
        .replace("9,0,", "9,1000,")
        .replace("1000000,", "10000,")
        .replace("2000000,", "100000,")
    )
    doc = parse_catg((header + body).encode())
    assert original_bytes(doc) == (header + body).encode()
    assert from_json(to_json(doc.model)) == doc.model
    assert doc.model.storages[0].drawdown is not None
    assert any(span.field == "storage_initial_state" and span.source_text == "8" for span in doc.source_map)

    example = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    run = from_json(example.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    deficit = parse_catg((header + body).replace("3 8 1 1", "3 -9000 1 1").replace("3,8,1,", "3,-9000,1,").encode())
    for name, model in (("below", doc.model), ("explicit", deficit.model)):
        path = tmp_path / f"{name}.json"
        write_project(path, Project(name, "legacy-rorb", EmbeddedRun(replace(run, catchment=model))))
    below = run_engine_project(tmp_path / "below.json", selection=EngineSelection.for_engine(engine))
    explicit = run_engine_project(tmp_path / "explicit.json", selection=EngineSelection.for_engine(engine))
    assert below.status == explicit.status == "computed_unvalidated"
    assert below.physical_time_hours == explicit.physical_time_hours
    assert below.hydrographs == explicit.hydrographs
    assert below.diagnostic_flows == explicit.diagnostic_flows
    assert max(below.hydrographs[-1].discharge_m3_s) > 0


def test_graphical_storage_does_not_extrapolate_above_table() -> None:
    header = _HEADER.replace("3 10 1 1", "3 13 1 1")
    body = _BODY.replace("3,10,1,", "3,13,1,")
    source = header + body
    with pytest.raises(RorbFormatError, match="Water elevation is outside the storage table") as problem:
        parse_catg(source.encode())
    assert problem.value.status == "invalid"
    assert problem.value.line == source.splitlines().index("3,13,1,Spillway data") + 1


def test_graphical_pipe_only_storage_reaches_computational_boundary() -> None:
    header = (
        _HEADER[: _HEADER.index("C 1 Test basin")]
        + """C 1 2 3 1.5 0 1 2 0 0 0 0 0 0 0
C 0 0 0 1
C 10 0.03 20 2 1
C 0 0 1 0 0 0 0
C 0
"""
        + _HEADER[_HEADER.index("C #INFLOW/OUTFLOW") :]
    )
    start = _BODY.index("16,Storage")
    stop = _BODY.index("5,0.5")
    body = (
        _BODY[:start]
        + """6,Storage
Pipe basin
2,0,0,Spillway data
0,0,0,1,Pipe groups
10,0.03,20,2,1,
-99
1,0,Elevation-storage data
-99
"""
        + _BODY[stop:]
    )
    with pytest.raises(RorbFormatError, match="zero spillways") as problem:
        parse_catg((header + body).encode())
    assert problem.value.status == "unsupported"
    assert problem.value.line == (header + body).splitlines().index("2,0,0,Spillway data") + 1


_NATIVE_ROOT = Path(__file__).parent / "fixtures" / "rorb" / "ge652-native-storages"


@pytest.mark.parametrize(
    ("stem", "flags", "digest"),
    [
        ("branched", ((0, 0), (1, 0)), "b759cfa6094c3d0a66a07f538fdfe78fba225a7f789957af95edb7f59f2bf39d"),
        ("combined-formula", ((2, 2),), "fac96736e7f2871d73ee33cc16a9f235326d8dcb849dd49a73ba452ea20c9ac8"),
        ("combined-table", ((2, 1),), "fc46c8391e573026eca87da7ead99ff14c0be043514ac6f430325ff587448ebd"),
        ("free-weir-hs-formula", ((3, 2),), "0464103861ed7d4e8eed1d10b28f9736f701e2ea61756966f8c30ea1071e6a6d"),
        ("free-weir-hs-table", ((3, 1),), "15785e7767ae79d451bdea009d157ce6a49aa4a3e12b811c8adaf3710dd19f17"),
        ("parametric-hs-formula", ((0, 2),), "93733ebf89f6ffde46e70f27de1df02185d84b83a5f06980b4bb788b47712651"),
        ("parametric-hs-table", ((0, 1),), "a3b33560cd1fe960ffda054e539e8e0945a796c478f29a48b8039cf7f7a84a34"),
        ("parametric", ((0, 0),), "7ffa2bc66c6e08cb9d41df8f2de5df8d778df79851c0676ad94ce755b1b7efc8"),
        ("tabulated-hs-formula", ((1, 2),), "b3020b3181a1f50d19356d549dcbb22c372186b2a01bbe8ee3f8777b3605ca9c"),
        ("tabulated-hs-table", ((1, 1),), "89296bb86a5fa565d19937bb36fe843380ba355dc078f7e52ba3deb654ad99cf"),
        ("tabulated", ((1, 0),), "a10375840faed1952da455991bb0684756a5acbe2eef681c46bfb94951977e1d"),
    ],
)
def test_native_storage_original(stem: str, flags: tuple[tuple[int, int], ...], digest: str) -> None:
    data = (_NATIVE_ROOT / f"{stem}-native.catg").read_bytes()
    assert sha256(data).hexdigest() == digest
    document = parse_catg(data)
    assert original_bytes(document) == data
    assert from_json(to_json(document.model)) == document.model
    spans = {span.field: span.source_text for span in document.source_map}
    assert tuple(point.label for point in document.model.print_locations) == ("",)
    assert len(document.model.storages) == len(flags)
    for index, (storage, (discharge, elevation)) in enumerate(zip(document.model.storages, flags, strict=True)):
        identifier = storage.identifier
        assert spans[f"{identifier}_graphical_discharge_flag"] == str(discharge)
        assert spans[f"{identifier}_graphical_inlet_node_id"] == str(index + 2)
        assert spans[f"{identifier}_graphical_outlet_node_id"] == str(index + 3)
        assert spans[f"{identifier}_graphical_print_flag"] in ("0", "1")
        assert storage.kind == ("parametric", "tabulated", "weir", "weir")[discharge]
        assert (storage.pipe is not None) == (discharge == 2)
        assert (storage.weir is not None) == (discharge in (2, 3))
        relation = (type(None), StorageElevationTable, StorageElevationFormula)[elevation]
        assert isinstance(storage.elevation_storage, relation)
    if stem == "tabulated-hs-formula":
        assert document.model.storages[0].label == "Table power elevatio"
    if stem == "parametric":
        assert document.model.storages[0].drawdown == VolumeDrawdown(Decimal(99))


def test_native_storage_bindings_follow_names_and_running_graph() -> None:
    data = (_NATIVE_ROOT / "branched-native.catg").read_bytes()
    first, tail = data.split(b"C      1 First basin", 1)
    first_rows, tail = tail.split(b"C      2 Second basin", 1)
    second_rows, end = tail.split(b"C \r\nC #INFLOW/OUTFLOW", 1)
    swapped = (
        first
        + b"C      1 Second basin"
        + second_rows
        + b"C      2 First basin"
        + first_rows
        + b"C \r\nC #INFLOW/OUTFLOW"
        + end
    )
    model = parse_catg(swapped)
    assert tuple(step.code for step in model.model.controls) == (1, 16, 3, 1, 4, 6, 5, 7)
    fields = {span.field: span.source_text for span in model.source_map}
    assert fields["storage_1_graphical_id"] == "2"
    assert fields["storage_2_graphical_id"] == "1"
    assert fields["storage_1_graphical_print_flag"] == "1"
    assert fields["storage_2_graphical_print_flag"] == "0"


@pytest.mark.parametrize(
    ("stem", "before", "after", "message"),
    [
        ("combined-table", b"2, 99.500, 2,", b"2, 99.500, 1,", "spillway rows"),
        ("combined-table", b"1.700, .500, .200, 2,", b"1.700, .500, .300, 2,", "storage definitions disagree"),
        ("parametric-hs-formula", b"3780.000, 2.300,", b"3780.000, 2.400,", "storage definitions disagree"),
        (
            "tabulated",
            b"72000.000,             20.000",
            b"72000.000,             21.000",
            "storage definitions disagree",
        ),
    ],
)
def test_native_storage_rejects_operand_or_count_mismatches(
    stem: str, before: bytes, after: bytes, message: str
) -> None:
    data = (_NATIVE_ROOT / f"{stem}-native.catg").read_bytes()
    assert before in data
    with pytest.raises(RorbFormatError, match=message):
        parse_catg(data.replace(before, after, 1))
