"""Read-only profiling and annotated GE 6.45 and 6.52 source and execution regressions."""

from __future__ import annotations

import hashlib
import json
import math
import re
import runpy
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.integration import run_conservative_model, run_model
from pyrorb.native_cmd import NativeConfiguration
from pyrorb.native_export import NativeCmdExportTarget, NativeExportError, export_cmd_package
from pyrorb.project_batch import main as run_batch_cli
from pyrorb.project_json import (
    EmbeddedRun,
    LegacyRunFiles,
    Project,
    ProjectError,
    SourceFile,
    import_rorb_project,
    load_project,
    write_project,
)
from pyrorb.project_native_review import review_project_native_capture
from pyrorb.rorb_codec import (
    CatgWriterLossError,
    FormatProblem,
    original_bytes,
    parse_catg,
    parse_direct_design_stm,
    render_catg_with_graphics,
    serialize_catg,
    serialize_cmd_par,
    serialize_design_stm,
    serialize_direct_design_stm,
)
from pyrorb.rorb_ge_profile import profile_graphical_catg
from pyrorb.rorb_inspect import inspect_file
from pyrorb.rorb_model import ObservedHydrograph, RunModel, from_json, to_json
from pyrorb.rorb_readers.readers import read_rorb_file
from pyrorb.single_storm import ConservativeStormResult

_TRANSFER_FIXTURES = Path(__file__).parent / "fixtures" / "rorb" / "ge652-graphical-transfers"
_TRANSFER_HASHES = {
    "point-in": "b674f18a35f529b162649dccfdf75dbb5f249e7e85e3cf465d6458279ef58f60",
    "distributed": "cb669c8dbca71087eede724afe449afb87084353754596311477cfd3066ddf02",
    "reversed": "0412ecc5c832dbb6e430904b6cad60e3d17ea07d90ffd48da58a5d8db94d2fea",
    "mixed": "a08c92e07a87e0e27b0dc2caba5b6800a99bef1f8c74313874aa62b5ba1cef12",
}


def _transfer_bytes(case: str) -> bytes:
    return (_TRANSFER_FIXTURES / f"{case}.catg").read_bytes()


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("point-in", ((2, "1", 19, 1, 0, "Point in J1"),)),
        ("distributed", ((2, "1", 19, 1, 0, "Point in J1"), (3, "2", 19, 0, 2, "Lateral out J1"))),
        ("reversed", ((2, "2", 9, 1, 2, "Lateral in J1"), (3, "1", 19, 0, 0, "Point out J1"))),
    ],
)
def test_native_652_graphical_transfer_bindings(
    case: str, expected: tuple[tuple[int, str, int, int, int, str], ...]
) -> None:
    data = _transfer_bytes(case)
    parsed = parse_catg(data)
    assert parsed.dialect == "rorb_ge_652"
    assert parsed.source.sha256 == _TRANSFER_HASHES[case]
    assert original_bytes(parsed) == data
    model = parsed.model
    assert from_json(to_json(model)) == model
    assert tuple(step.code for step in model.controls) == (1, *(item[2] for item in expected), 5, 5, 7)
    assert tuple(reach.length_km for reach in model.reaches) == (Decimal("1.25"), Decimal("2.5"), Decimal("4.75"))
    assert tuple(area.area_km2 for area in model.subareas) == (2,)
    assert tuple(site.label for site in model.print_locations) == ("",)
    for index, ordinal, code, direction, count, label in expected:
        step = model.controls[index - 1]
        assert (step.channel_io_type, step.channel_io_reaches, step.channel_io_id) == (direction, count, 0)
        assert not step.reuse_channel_io
        assert step.label == (label if count else "")
        key = f"control_{index}_graphical_transfer_"
        bindings = [span for span in parsed.source_map if span.field.startswith(key)]
        fields = {span.field.removeprefix(key): span.source_text for span in bindings}
        assert (fields["id"], fields["node_id"], fields["label"], fields["print_flag"]) == (
            ordinal,
            "2",
            label,
            str(int(code == 19)),
        )
        for span in bindings:
            if span.field in (f"{key}x", f"{key}y"):
                assert span.source_text == parsed.source.lines[span.line - 1]
        reached = tuple(span.source_text for span in bindings if span.field == f"{key}reach_id")
        if count:
            formula = step.channel_io_formula
            assert formula is not None
            assert (formula.a, formula.b, formula.c, formula.d) == tuple(
                Decimal(token) for token in ("0.125", "0.250", "0.375", "1.000")
            )
            assert reached == ("2", "3")
            assert any(span.field == "channel_io_formula_annotation" for span in parsed.source_map)
        else:
            assert step.requires_prescribed_hydrograph
            assert reached == ()


@pytest.mark.parametrize(
    ("original", "changed", "message"),
    [
        (b"C #INFLOW/OUTFLOW\r\nC      2", b"C #INFLOW/OUTFLOW\r\nC      1", "transfer count must match"),
        (
            b"         28.196         28.971",
            b"         28.196         28.970",
            "disagree with its declared physical node",
        ),
        (b"31.091", b"   NaN", "Invalid numeric token"),
        (b"0     2  1  0     0  1", b"0     3  1  0     0  1", "no unique matching graphical declaration"),
        (b"     0  0  0\r\nC          31.091", b"     0  0  1\r\nC          31.091", "transfer declaration"),
        (b"19, 0, 0, 1, 0,  -99", b"19, 0, 0, 1, 1,  -99", "computational transfer operands"),
        (b" 0.125", b"-0.125", "transfer declaration"),
        (b" 0.375", b"-0.375", "transfer declaration"),
        (b" 0.375          1.000", b" 0.375         -1.000", "transfer declaration"),
        (b"ln D=a+c", b"xy D=a+c", "formula annotation"),
        (b".125, .250, .375,", b".125, .250, .376,", "no unique matching graphical declaration"),
        (b"C  T  F", b"C  T  T C:\\map.wmf", "feature is not characterised"),
    ],
)
def test_ge652_graphical_transfers_reject_contradictions(original: bytes, changed: bytes, message: str) -> None:
    data = _transfer_bytes("distributed")
    assert original in data
    with pytest.raises(FormatProblem, match=message):
        parse_catg(data.replace(original, changed, 1))


def test_ge652_graphical_transfer_cannot_choose_between_matching_native_declarations() -> None:
    records = _transfer_bytes("distributed").splitlines(keepends=True)
    first = records.index(b"C #INFLOW/OUTFLOW\r\n") + 2
    records[first + 3 : first + 6] = [
        records[first].replace(b"C      1", b"C      2", 1),
        *records[first + 1 : first + 3],
    ]
    with pytest.raises(FormatProblem, match="no unique matching graphical declaration"):
        parse_catg(b"".join(records))


def test_ge652_graphical_transfer_preserves_and_refuses_the_zeroed_native_attempt() -> None:
    data = _transfer_bytes("mixed")
    assert hashlib.sha256(data).hexdigest() == _TRANSFER_HASHES["mixed"]
    with pytest.raises(FormatProblem, match="graphical transfer declaration"):
        parse_catg(data)


_ROOT = Path(__file__).resolve().parents[1]
_FIXTURE = (
    _ROOT
    / "tests"
    / "fixtures"
    / "regression-v1"
    / "native-cmd"
    / "objects"
    / "2ad4663ddeaacdfd4bba4b199a29d3eed7bcb6d9f096ff62f6d9d107330bd247.catg"
)


def _synthetic_652() -> bytes:
    original = _FIXTURE.read_bytes()
    assert hashlib.sha256(original).hexdigest() == _FIXTURE.stem
    assert original.count(b"C RORB_GE 6.45") == 1
    return original.replace(b"C RORB_GE 6.45", b"C RORB_GE 6.52", 1)


def test_ge_652_profile_is_structure_only_and_parser_remains_fail_closed() -> None:
    source = _synthetic_652()
    shape = profile_graphical_catg(source)
    assert shape.qualification == "structure_only_unqualified"
    assert shape.envelope == "bounded"
    assert shape.declared_ge_version == "6.52"
    assert shape.version_marker_count == shape.end_marker_count == 1
    assert shape.source_newline == "crlf"
    assert shape.source_size_bytes == len(source)
    assert shape.source_sha256 is None
    assert shape.tail_first_record == "0"
    assert shape.tail_noncomment_record_count > 0
    counts = {item.section: item.declared_count for item in shape.sections}
    assert counts["#NODES"] == 8
    assert counts["#REACHES"] == 7
    assert counts["#STORAGES"] == counts["#INFLOW/OUTFLOW"] == 0
    assert all(record.section != "other_section" for record in shape.sections)
    assert shape.diagnostics == ()

    with pytest.raises(FormatProblem, match=r"6\.52 recognised but unqualified") as caught:
        parse_catg(source)
    assert caught.value.status == "unsupported"
    assert caught.value.code == "ge_652_unqualified"


def test_ge_652_profile_does_not_emit_custom_headings_paths_or_coordinates() -> None:
    source = _synthetic_652()
    confidential = b"C #CLIENT_NAME_PRIVATE_PATH\nC Customer XYZ, 123.4567, C:\\\\Internal\\\\Map.wmf\n"
    edited = source.replace(b"C #NODES", confidential + b"C #NODES", 1)
    assert edited != source
    shape = profile_graphical_catg(edited)
    payload = shape.to_json()
    assert "other_section" in payload
    assert "unknown_graphical_sections_present" in shape.diagnostics
    assert "CLIENT_NAME_PRIVATE_PATH" not in payload
    assert "Customer XYZ" not in payload
    assert "123.4567" not in payload
    assert "Map.wmf" not in payload
    assert '"source_sha256": null' in payload
    assert shape.source_size_bytes == len(edited)

    with_hash = profile_graphical_catg(edited, include_sha256=True)
    assert with_hash.source_sha256 == hashlib.sha256(edited).hexdigest()
    assert with_hash.to_json() != payload
    assert "Customer XYZ" not in with_hash.to_json()


@pytest.mark.parametrize(
    ("needle", "replacement", "expected"),
    [
        (
            b"C END RORB_GE",
            b"C END RORB_GE\nC END RORB_GE",
            "missing_or_multiple_end_markers",
        ),
        (
            b"C RORB_GE 6.52",
            b"C RORB_GE 6.52\nC RORB_GE 6.52",
            "missing_or_multiple_version_markers",
        ),
        (b"C END RORB_GE", b"C END GRAPHICAL", "missing_or_multiple_end_markers"),
    ],
)
def test_ge_652_profile_reports_envelope_gaps_without_claiming_input_acceptance(
    needle: bytes, replacement: bytes, expected: str
) -> None:
    source = _synthetic_652().replace(needle, replacement, 1)
    shape = profile_graphical_catg(source)
    assert shape.envelope == "incomplete"
    assert expected in shape.diagnostics
    assert shape.qualification == "structure_only_unqualified"


def test_ge_652_profile_disambiguates_file_header_from_rorbwin_program_version() -> None:
    source = _synthetic_652().replace(b"C RORB_GE 6.52", b"C RORB_GE 002", 1)
    shape = profile_graphical_catg(source)
    assert shape.declared_ge_version == "002"
    assert shape.qualification == "structure_only_unqualified"
    assert shape.tail_first_record == "0"


def test_ge_652_read_only_cli_redacts_hash_unless_explicitly_requested(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _synthetic_652()
    path = tmp_path / "sensitive-client-model.catg"
    path.write_bytes(source)
    before = path.read_bytes()
    namespace = runpy.run_path(str(_ROOT / "repo-scripts" / "rorb_inspect.py"))
    main = cast("Callable[[list[str]], int]", namespace["main"])

    assert main([str(path), "--ge-profile"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["declared_ge_version"] == "6.52"
    assert result["qualification"] == "structure_only_unqualified"
    assert result["source_sha256"] is None
    assert "sensitive-client-model" not in json.dumps(result)
    assert "b1" not in json.dumps(result)
    assert path.read_bytes() == before

    assert main([str(path), "--ge-profile", "--ge-profile-sha256"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["source_sha256"] == hashlib.sha256(source).hexdigest()
    assert path.read_bytes() == before


def _bounded_652() -> str:
    # Authored graph: deliberately different reach and vector order, equal
    # lengths on two distinct reaches, display labels distinct from prints.
    return """Synthetic GE 6.52 source binding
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
C 5
C 1 0 0 1.000 1 0 2 A 10.000004 0 0 0 0
C 2 1 0 1.000 1 0 4 B 20.000000 0 0 0 0
C 3 0 1 1.000 1 0 4 C 30.000000 0 0 0 0
C 4 2 0 1.000 0 0 5 Junction 0.000000 0 70 0 0
C Intermediate observation
C 5 3 0 1.000 0 1 0 Outlet 0.000000 0 70 7 0
C Final observation
C #REACHES
C 4
C 1 Third 3 4 0 1 0 2 0.1 1 0
C 1.5
C 0.5
C 2 Final 4 5 0 1 0 3 0.1 1 0
C 2.5
C 0
C 3 First 1 2 0 1 0 2 0.1 1 0
C 0.5
C 0
C 4 Second 2 4 0 1 0 4 0.1 1 0
C 1.5
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,2,-99,Reach 3 node 1 Sub-area A, Reach First - Generate rainfall excess h'graph and route downstream
2,4,-99,Reach 4 node 2 Sub-area B, Reach Second - Generate rainfall excess h'graph, add to running h'graph, and route downstream
3,Store running hydrograph
1,2,-99,Reach 1 node 3 Sub-area C, Reach Third - Generate rainfall excess h'graph and route downstream
4,Add running h'graph to last stored h'graph
7,PRINT
Intermediate observation
5,3,-99,Reach 2 Reach Final - Route running h'graph downstream
7,PRINT
Final observation
0
10.00000,20.00000,30.00000,
-99
0,-99,No impervious areas in system
"""


def _intermediate_652() -> str:
    """Authored print-selection variant, not a changed original or new native reference."""
    return _bounded_652().replace("70 7 0\nC Final observation", "0 7 0").replace("7,PRINT\nFinal observation\n", "")


def _zero_print_652() -> str:
    return (
        _intermediate_652()
        .replace("70 0 0\nC Intermediate observation", "0 0 0")
        .replace("7,PRINT\nIntermediate observation\n", "")
    )


def test_645_implicit_multiprint_binds_code_two_and_terminal_copy() -> None:
    source = (
        _bounded_652()
        .replace("Synthetic GE 6.52", "Synthetic GE 6.45")
        .replace("C RORB_GE 6.52", "C RORB_GE 6.45")
        .replace("70 7 0\nC Final observation", "70 0 0\nC Final observation")
        .replace("4 5 0 1 0 3 0.1", "4 5 0 1 0 0 0.1")
        .replace("5,3,-99,Reach 2", "5,0,-99,Reach 2")
    )
    doc = parse_catg(source.encode())
    assert original_bytes(doc) == source.encode()
    assert tuple(step.code for step in doc.model.controls) == (1, 2, 3, 1, 4, 7, 5, 7)
    assert doc.model.reaches[-1].length_km == 0
    assert tuple(point.label for point in doc.model.print_locations) == (
        "Intermediate observation",
        "Final observation",
    )
    source_map = {span.field: span.source_text for span in doc.source_map}
    assert source_map["reach_1_graphical_reach_id"] == "3"
    assert source_map["reach_3_graphical_reach_id"] == "1"
    assert source_map["print_2_graphical_node_id"] == "5"
    with pytest.raises(FormatProblem, match="exact graphical length"):
        parse_catg(source.replace("5,0,-99,Reach 2", "5,0,-99,Reach 1").encode())


def _reference_652(layout: str) -> str:
    """Authored analogue of an ordinary GE 6.52 opaque background-reference profile."""
    source = (
        _bounded_652()
        .replace("C T F\n", "C T T Z:\\Authored Test\\missing.wmf\n")
        .replace("70 7 0\nC Final observation", "70 0 0\nC Final observation")
        .replace("5 Junction 0.000000", "5 0.000000")
        .replace("0 Outlet 0.000000", "0 0.000000")
    )
    for number, name in ((1, "Third"), (2, "Final"), (3, "First"), (4, "Second")):
        source = source.replace(f"C {number} {name} ", f"C {number} ", 1)
    source = source.replace(
        "C 1 3 4 0 1 0 2 0.1 1 0\nC 1.5\nC 0.5\n",
        "C 1 3 4 0 1 0 2 0.1 5 0\nC 0 1 2 3 4\nC 0 1 0 1 0\n",
    )
    source = source.replace(
        "C 2 4 5 0 1 0 3 0.1 1 0\nC 2.5\nC 0\n",
        "C 2 4 5 0 1 0 3 0.1 3 0\nC 2 3 4\nC 0 0 1\n",
    )
    source = source.replace(
        "C 4 2 4 0 1 0 4 0.1 1 0\nC 1.5\nC 0\n",
        "C 4 2 4 0 1 0 4 0.1 2 0\nC 1 2\nC 0 1\n",
    )
    if layout == "intermediate":
        source = source.replace("70 0 0\nC Final observation", "0 0 0").replace("7,PRINT\nFinal observation\n", "")
    elif layout == "terminal":
        source = source.replace("70 0 0\nC Intermediate observation", "0 0 0").replace(
            "7,PRINT\nIntermediate observation\n", ""
        )
    return source


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("layout", ["both", "intermediate", "terminal"])
def test_652_background_reference_preserves_original_and_computational_binding(newline: str, layout: str) -> None:
    source = _reference_652(layout).replace("\n", newline).encode()
    parsed = parse_catg(source)
    model = parsed.model
    baseline = parse_catg(_bounded_652().encode()).model
    assert parsed.dialect == "rorb_ge_652"
    assert original_bytes(parsed) == source
    assert from_json(to_json(model)) == model
    assert model.subareas == baseline.subareas
    assert model.reaches == baseline.reaches
    assert model.raw_excess_subarea_ids == ()
    assert model.unprinted_outlet_node == (5 if layout == "intermediate" else None)
    labels = {
        "both": ("Intermediate observation", "Final observation"),
        "intermediate": ("Intermediate observation",),
        "terminal": ("Final observation",),
    }
    assert tuple(point.label for point in model.print_locations) == labels[layout]
    codes = {
        "both": (1, 2, 3, 1, 4, 7, 5, 7),
        "intermediate": (1, 2, 3, 1, 4, 7, 5),
        "terminal": (1, 2, 3, 1, 4, 5, 7),
    }
    assert tuple(step.code for step in model.controls) == codes[layout]
    print_nodes = {"both": ("4", "5"), "intermediate": ("4",), "terminal": ("5",)}
    assert (
        tuple(
            span.source_text
            for span in parsed.source_map
            if span.field.startswith("print_") and span.field.endswith("_graphical_node_id")
        )
        == print_nodes[layout]
    )


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("C T T Z:\\Authored Test\\missing.wmf\n", "C T T missing.wmf\n"),
        ("C T T Z:\\Authored Test\\missing.wmf\n", "C T T Z:\\Authored Test\\missing.png\n"),
        ("C T T Z:\\Authored Test\\missing.wmf\n", "C T T Z:\\Authored Test\\missing.wmf\nC unexpected\n"),
        ("C T T Z:\\Authored Test\\missing.wmf\n", "C T F\n"),
        ("C 0 1 0 1 0\n", "C 0 1 0 1\n"),
        ("0.1 5 0\nC 0 1 2 3 4\n", "0.1 6 0\nC 0 1 2 3 4\n"),
        ("C 1 3 4 0 1 0", "C 1 Named 3 4 0 1 0"),
        ("70 0 0\nC Final observation", "70 7 0\nC Final observation"),
        ("10.000004 0 0 0 0", "10.000006 0 0 0 0"),
        ("C Intermediate observation\n", "C Different physical label\n"),
        ("C #STORAGES\nC 0", "C #STORAGES\nC 1"),
        ("7,PRINT\nIntermediate observation\n", "8\n7,PRINT\nIntermediate observation\n"),
    ],
)
def test_652_background_reference_variants_fail_closed(before: str, after: str) -> None:
    source = _reference_652("both")
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


def test_652_background_reference_does_not_invent_zero_print_output() -> None:
    source = _reference_652("intermediate").replace("70 0 0\nC Intermediate observation", "0 0 0")
    source = source.replace("7,PRINT\nIntermediate observation\n", "")
    with pytest.raises(FormatProblem):
        parse_catg(source.encode())


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_652_original_intermediate_only_preserves_terminal_and_print(newline: str) -> None:
    raw = _intermediate_652().replace("\n", newline).encode()
    parsed = parse_catg(raw)
    model = parsed.model
    assert parsed.dialect == "rorb_ge_652"
    assert original_bytes(parsed) == raw
    assert from_json(to_json(model)) == model
    assert model.unprinted_outlet_node == 5
    assert tuple(step.code for step in model.controls) == (1, 2, 3, 1, 4, 7, 5)
    full = parse_catg(_bounded_652().encode()).model
    assert full.unprinted_outlet_node is None
    assert "unprinted_outlet_node" not in to_json(full)
    assert model.controls == full.controls[:-1]
    assert model.reaches == full.reaches
    assert model.subareas == full.subareas
    assert model.print_locations == full.print_locations[:1]
    assert [span.source_text for span in parsed.source_map if span.field == "physical_outlet_node_id"] == ["5"]
    assert [span.source_text for span in parsed.source_map if span.field == "graphical_excess_flag"] == ["7"]
    assert [span.source_text for span in parsed.source_map if span.field == "print_1_graphical_node_id"] == ["4"]
    with pytest.raises(ValueError, match="missing final complete outlet print"):
        replace(model, unprinted_outlet_node=None)
    with pytest.raises(CatgWriterLossError, match="intermediate-only"):
        render_catg_with_graphics(model)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("7,PRINT\nIntermediate observation\n", ""),
        ("0.000000 0 70 0 0\nC Intermediate observation", "0.000000 0 0 0 0"),
        ("5,3,-99,Reach 2 Reach Final - Route running h'graph downstream\n", ""),
        ("C 2 Final 4 5 0 1 0", "C 2 Final 4 3 0 1 0"),
        ("C 5 3 0 1.000 0 1 0", "C 5 3 0 1.000 0 0 0"),
        ("4,Add running h'graph to last stored h'graph\n", ""),
        ("7,PRINT\nIntermediate observation", "7,PRINT\nOutlet"),
    ],
)
def test_652_intermediate_only_refuses_incomplete_graph_or_unbound_print(before: str, after: str) -> None:
    source = _intermediate_652()
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


@pytest.mark.parametrize(
    ("before", "after", "field", "value"),
    [
        (
            "C #STORAGES\nC 0",
            "C #STORAGES\nC 1\nC original storage payload",
            "#STORAGES record",
            "C original storage payload",
        ),
        ("C RORB_GE 6.52", "C RORB_GE 6.99", "graphical_version", "6.99"),
        ("7,PRINT", "7.2,PRINT", "computational_source_record", "7.2,PRINT"),
    ],
)
def test_inspect_catg_exposes_partial_records_without_admitting_a_model(
    tmp_path: Path, before: str, after: str, field: str, value: str
) -> None:
    raw = _bounded_652().replace(before, after, 1).replace("\n", "\r\n").encode()
    path = tmp_path / "model.catg"
    path.write_bytes(raw)
    with pytest.raises(FormatProblem) as exc:
        parse_catg(raw)

    inspection = inspect_file(path)
    assert inspection.status == "partial"
    assert inspection.catchment is None
    assert inspection.source.sha256 == hashlib.sha256(raw).hexdigest()
    assert [(d.code, d.line, d.message) for d in inspection.diagnostics] == [
        (exc.value.code, exc.value.line, str(exc.value))
    ]
    assert any(entry.label == field and entry.value == value for entry in inspection.fields)
    assert all(inspection.source.lines[entry.line - 1] == entry.raw for entry in inspection.fields)
    assert [entry.line for entry in inspection.fields] == sorted({entry.line for entry in inspection.fields})
    assert path.read_bytes() == raw


def test_inspect_zero_print_catg_through_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raw = _zero_print_652().encode()
    path = tmp_path / "model.catg"
    path.write_bytes(raw)
    cli = _ROOT / "repo-scripts" / "rorb_inspect.py"
    main = cast("Callable[[list[str]], int]", runpy.run_path(str(cli))["main"])

    assert main([str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "parsed"
    assert result["catchment"]["print_locations"] == []
    assert result["catchment"]["unprinted_outlet_node"] == 5
    assert path.read_bytes() == raw


def test_inspect_catg_with_unbounded_header_stays_unsupported(tmp_path: Path) -> None:
    path = tmp_path / "model.catg"
    path.write_bytes(_bounded_652().replace("C RORB_GE 6.52", "C RORB_GE 6.99").replace("C END RORB_GE", "").encode())

    inspection = inspect_file(path)
    assert inspection.status == "unsupported"
    assert not inspection.fields


def _wet_run(source: str) -> RunModel:
    catchment = parse_catg(source.encode()).model
    template = from_json((_ROOT / "examples" / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(template, RunModel)
    storm = replace(
        template.storm,
        timestep_hours=Decimal("0.1"),
        calculation_increments=120,
        subarea_ids=tuple(area.identifier for area in catchment.subareas),
        depths_mm=(Decimal(20),) * len(catchment.subareas),
    )
    return RunModel(template.parameters, catchment, storm)


@pytest.mark.parametrize("detailed", [True, False])
@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_zero_print_652_preserves_outlet_as_a_diagnostic(tmp_path: Path, detailed: bool, engine: str) -> None:
    no_print = _wet_run(_zero_print_652())
    printed = _wet_run(_bounded_652())
    paths = (tmp_path / "no-print.json", tmp_path / "printed.json")
    for path, model in zip(paths, (no_print, printed), strict=True):
        write_project(path, Project(path.stem, "legacy-rorb", EmbeddedRun(model)))
    result, reference = (
        run_engine_project(path, selection=EngineSelection.for_engine(engine), detailed_cmd_diagnostics=detailed)
        for path in paths
    )
    assert result.status == reference.status == "computed_unvalidated"
    assert result.requested_print_ids == result.hydrographs == ()
    assert result.physical_time_hours == reference.physical_time_hours
    assert result.python_diagnostics is not None
    assert result.python_diagnostics["unprinted_outlet_node"] == 5
    assert result.python_diagnostics["unprinted_outlet_m3_s"] == reference.hydrographs[-1].discharge_m3_s
    assert max(reference.hydrographs[-1].discharge_m3_s) > 0


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_652_intermediate_only_wet_engine_preserves_complete_routing(tmp_path: Path, engine: str) -> None:
    full = _wet_run(_bounded_652())
    intermediate = _wet_run(_intermediate_652())
    results: list[EngineOutcome] = []
    for name, model in (("full", full), ("intermediate", intermediate)):
        project = tmp_path / f"{name}.json"
        write_project(project, Project(name, "explicit", EmbeddedRun(model)))
        result = run_engine_project(project, selection=EngineSelection.for_engine(engine))
        assert result.status == "computed_unvalidated", result.diagnostics
        assert result.native_parity_status == "not_assessed"
        assert len(result.physical_time_hours) == 121
        results.append(result)
    printed, unprinted = results
    assert unprinted.requested_print_ids == ("print_1",)
    assert unprinted.hydrographs == printed.hydrographs[:1]
    assert printed.hydrographs[0].discharge_m3_s != printed.hydrographs[1].discharge_m3_s
    assert max(unprinted.hydrographs[0].discharge_m3_s) > 0
    assert unprinted.physical_time_hours == printed.physical_time_hours
    assert printed.python_diagnostics is not None
    assert unprinted.python_diagnostics is not None
    assert "unprinted_outlet_m3_s" not in printed.python_diagnostics
    assert unprinted.python_diagnostics["unprinted_outlet_m3_s"] == printed.hydrographs[1].discharge_m3_s
    assert unprinted.python_diagnostics["unprinted_outlet_node"] == 5
    if engine == "python-cmd":
        keys = ("reaches", "source_distances_km_stored", "mean_distance_km_stored", "source_inflow_m3_s_stored")
    else:
        keys = ("route_factors", "average_distance_km", "source_hydrographs_m3_s")
    for key in keys:
        assert unprinted.python_diagnostics[key] == printed.python_diagnostics[key]


@pytest.mark.parametrize("layout", ["both", "intermediate", "terminal"])
def test_652_background_reference_wet_cmd_outputs_match_ordinary_graph(tmp_path: Path, layout: str) -> None:
    results: list[EngineOutcome] = []
    for name, model in (
        ("ordinary", _wet_run(_bounded_652())),
        ("reference", _wet_run(_reference_652(layout))),
    ):
        project = tmp_path / f"{name}.json"
        write_project(project, Project(name, "explicit", EmbeddedRun(model)))
        result = run_engine_project(project, selection=EngineSelection.for_engine("python-cmd"))
        assert result.status == "computed_unvalidated", result.diagnostics
        assert result.native_parity_status == "not_assessed"
        results.append(result)
    ordinary, reference = results
    assert reference.physical_time_hours == ordinary.physical_time_hours
    expected = {
        "both": ordinary.hydrographs,
        "intermediate": ordinary.hydrographs[:1],
        "terminal": ordinary.hydrographs[1:],
    }
    assert tuple(item.discharge_m3_s for item in reference.hydrographs) == tuple(
        item.discharge_m3_s for item in expected[layout]
    )
    assert all(max(item.discharge_m3_s) > 0 for item in reference.hydrographs)


def test_652_intermediate_only_linear_network_continuity() -> None:
    """Independent linear recurrence and whole-network trapezoidal storage budget."""
    model = _wet_run(_intermediate_652())
    result = run_model(model).numerical
    assert result.unprinted_outlet_m3_s is not None
    # Source-to-terminal distances include the last, unprinted reach.
    dav = (10 * 9 + 20 * 7 + 30 * 5) / 60
    assert result.average_distance_km == pytest.approx(dav)
    assert result.route_factors == pytest.approx(tuple(length / dav for length in (2, 4, 2, 3)))
    dt = result.dt_hours
    kc = float(model.parameters.routing[0].kc)

    def linear(incoming: tuple[float, ...], length: int) -> tuple[float, ...]:
        k = kc * length / dav
        half = dt / 2
        q = [0.0]
        for a, b in pairwise(incoming):
            q.append(((k - half) * q[-1] + half * (a + b)) / (k + half))
        return tuple(q)

    a, b, c = result.source_hydrographs_m3_s
    r1 = linear(a, 2)
    r2 = linear(tuple(x + y for x, y in zip(r1, b, strict=True)), 4)
    r3 = linear(c, 2)
    mid = tuple(x + y for x, y in zip(r2, r3, strict=True))
    terminal = linear(mid, 3)
    assert result.outlets_m3_s[0] == pytest.approx(mid, rel=1e-10, abs=1e-10)
    assert result.unprinted_outlet_m3_s == pytest.approx(terminal, rel=1e-10, abs=1e-10)

    def volume(q: tuple[float, ...]) -> float:
        return 3600 * dt * math.fsum((x + y) / 2 for x, y in pairwise(q))

    source_volume = math.fsum(volume(q) for q in (a, b, c))
    storage = (
        3600
        * kc
        / dav
        * math.fsum(
            length * q[-1] for length, q in zip((2, 4, 2, 3), (r1, r2, r3, result.unprinted_outlet_m3_s), strict=True)
        )
    )
    assert volume(result.unprinted_outlet_m3_s) + storage == pytest.approx(source_volume, rel=1e-10)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_652_original_mode_one_graph_binding_and_byte_preservation(newline: str) -> None:
    raw = _bounded_652().replace("\n", newline).encode()
    parsed = parse_catg(raw)
    model = parsed.model
    assert parsed.dialect == "rorb_ge_652"
    assert original_bytes(parsed) == raw
    assert model.reach_mode == "implicit_natural"
    assert tuple(step.code for step in model.controls) == (1, 2, 3, 1, 4, 7, 5, 7)
    assert tuple(area.label for area in model.subareas) == ("A", "B", "C")
    assert tuple(area.area_km2 for area in model.subareas) == (
        Decimal("10.00000"),
        Decimal("20.00000"),
        Decimal("30.00000"),
    )
    assert tuple(reach.length_km for reach in model.reaches) == (Decimal(2), Decimal(4), Decimal(2), Decimal(3))
    assert tuple(point.label for point in model.print_locations) == ("Intermediate observation", "Final observation")
    assert from_json(to_json(model)) == model
    bindings = {span.field: span.source_text for span in parsed.source_map if "_graphical_" in span.field}
    assert bindings == {
        "area_1_graphical_node_id": "1",
        "area_2_graphical_node_id": "2",
        "area_3_graphical_node_id": "3",
        "reach_1_graphical_reach_id": "3",
        "reach_2_graphical_reach_id": "4",
        "reach_3_graphical_reach_id": "1",
        "reach_4_graphical_reach_id": "2",
        "print_1_graphical_node_id": "4",
        "print_2_graphical_node_id": "5",
    }
    assert [span.source_text for span in parsed.source_map if span.field == "graphical_excess_flag"] == ["7"]
    with pytest.raises(ValueError, match="Original-byte export cannot represent edits"):
        original_bytes(parsed, current_model=replace(model, title="Edited"))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("C T F\n", "C T T asset.wmf\n"),
        ("C T F\n", "C T F\nC asset.wmf\n"),
        ("C #STORAGES\nC 0", "C #STORAGES\nC 1"),
        ("C #STORAGES\nC 0", "C #STORAGES\nC 0\nC unexpected payload"),
        ("C #INFLOW/OUTFLOW\nC 0", "C #INFLOW/OUTFLOW\nC 1"),
        ("C #NODES\nC 5", "C #NODES\nC 6"),
        ("C 1.5\nC 0.5\n", "C 1.5\nC 0.5\nC 1.6\nC 0.6\n"),
        ("0.1 1 0\nC 1.5\nC 0.5", "0.1 2 0\nC 1.5\nC 0.5"),
        ("C 1 Third 3 4 0 1 0", "C 1 Third 3 4 0 2 0"),
        ("C 1 Third 3 4 0 1 0", "C 1 Third 3 5 0 1 0"),
        ("C 1 Third 3 4 0 1 0", "C 1 Third 3 4 1 1 0"),
        ("10.000004 0 0 0 0", "10.000006 0 0 0 0"),
        ("10.000004 0 0 0 0", "10.000004 0.1 0 0 0"),
        ("70 7 0\nC Final", "70 0 0\nC Final"),
        ("70 7 0\nC Final", "70 8 0\nC Final"),
        ("70 0 0\nC Intermediate", "70 7 0\nC Intermediate"),
        ("C Intermediate observation\n", "C Different physical label\n"),
        ("7,PRINT\nIntermediate observation\n", ""),
        ("7,PRINT\nFinal observation\n", ""),
        ("7,PRINT\nFinal observation\n", "7.1,PRINT\nFinal observation\n"),
        ("Reach 3 node 1 Sub-area A,", "Reach 1 node 1 Sub-area A,"),
        ("Reach 3 node 1 Sub-area A,", "Reach 3 node 2 Sub-area A,"),
        ("Reach 3 node 1 Sub-area A,", "Reach 3 node 1 Sub-area D,"),
        ("1,2,-99,Reach 3", "2,2,-99,Reach 3"),
        ("1,2,-99,Reach 3", "11,2,-99,Reach 3"),
        ("0,-99,No impervious areas in system", "1,-99,No impervious areas in system"),
        ("0,-99,No impervious areas in system", "0,-99,Unknown numeric method"),
        ("C RORB_GE 6.52", "C RORB_GE 6.49"),
        ("C RORB_GE 6.52", "C RORB_GE 6.45"),
    ],
)
def test_652_uncharacterised_variants_fail_closed(before: str, after: str) -> None:
    source = _bounded_652()
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


def _bounded_645_background() -> str:
    # Independent synthetic geometry, not a private source or native reference.
    return """Synthetic GE 6.45 background source binding
C RORB_GE 6.45
C #FILE COMMENTS
C 0
C #SUB-AREA AREA COMMENTS
C 0
C #IMPERVIOUS FRACTION COMMENTS
C 0
C #BACKGROUND IMAGE
C F F
C #NODES
C 5
C 1 0 0 1 1 0 2 Alpha 10.000004 0 0 0 0
C 2 1 0 1 1 0 4 Beta 20.000000 0 0 0 0
C 3 0 1 1 1 0 4 Gamma 30.000000 0 0 0 0
C 4 2 0 1 0 0 5 0.000000 0 70 0 0
C Mid observation
C 5 3 0 1 0 1 0 9.876543 0 70 0 0
C Final observation
C #REACHES
C 4
C 1 3 4 0 1 0 2 0 1 0
C 1.5
C 0.5
C 2 4 5 0 1 0 3 0 1 0
C 2.5
C 0
C 3 1 2 0 1 0 2 0 2 0
C 0.25 0
C 0.75 0
C 4 2 4 0 1 0 4 0 1 0
C 1.5
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,2,-99,Reach 3 node 1 Sub-area Alpha, Reach  - Generate rainfall excess and route
2,4,-99,Reach 4 node 2 Sub-area Beta, Reach  - Add source and route
3,Store running hydrograph
1,2,-99,Reach 1 node 3 Sub-area Gamma, Reach  - Generate rainfall excess and route
4,Add stored hydrograph
7,PRINT
Mid observation
5,3,-99,Reach 2 Reach  - Route running hydrograph
7,PRINT
Final observation
0
10.00000,20.00000,30.00000,
-99
0,-99,No impervious areas in system
"""


def _observed_reference_652() -> str:
    return (
        _reference_652("terminal")
        .replace("70 0 0\nC Final observation", "71 0 0\nC Drawing gauge")
        .replace("7,PRINT\nFinal observation\n", "7.1,PRINT\n")
    )


def _mixed_gauging_645(observed: bool) -> str:
    """Authored analogue with a translation-only edge between two print sites."""
    source = (
        _bounded_645_background()
        .replace("C #NODES\nC 5\n", "C #NODES\nC 6\n")
        .replace("C 4 2 0 1 0 0 5 ", "C 4 2 0 1 0 0 6 ")
        .replace("C #REACHES\nC 4\n", "C 6 2.5 0 1 0 0 5 0.000000 0 72 0 0\nC Dummy gauge\nC #REACHES\nC 5\n")
        .replace("C 2 4 5 0 1 0 3 0 1 0\nC 2.5\nC 0\n", "C 2 4 6 2 1 0 3 0 1 0\nC 2.5\nC 0\n")
        .replace("C #STORAGES\n", "C 5 6 5 0 1 0 1 0 6 0\nC 0 1 2 3 4 5\nC 0 0 1 1 0 0\nC #STORAGES\n")
        .replace(
            "5,3,-99,Reach 2 Reach  - Route running hydrograph\n",
            "8,2,-99,Translate running hydrograph\n7.2,PRINT\nDummy gauge\n5,1,-99,Reach 5 Reach  - Route running hydrograph\n",
        )
    )
    if observed:
        source = (
            source.replace("70 0 0\nC Mid observation", "71 0 0\nC Mid observation")
            .replace("72 0 0\nC Dummy gauge\n", "71 0 0\n")
            .replace("70 0 0\nC Final observation", "71 0 0\nC Final observation")
            .replace("7,PRINT\nMid observation\n", "7.1,PRINT\n")
            .replace("7.2,PRINT\nDummy gauge\n", "7.1,PRINT\n")
            .replace("7,PRINT\nFinal observation\n", "7.1,PRINT\n")
        )
    return source


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_652_terminal_observed_gauge_source_binding(newline: str) -> None:
    raw = _observed_reference_652().replace("\n", newline).encode()
    parsed = parse_catg(raw)
    model = parsed.model
    assert parsed.dialect == "rorb_ge_652"
    assert original_bytes(parsed) == raw
    assert from_json(to_json(model)) == model
    assert tuple(step.code for step in model.controls) == (1, 2, 3, 1, 4, 5, "7.1")
    assert tuple(point.label for point in model.print_locations) == ("",)
    assert model.unprinted_outlet_node is None
    assert [span.source_text for span in parsed.source_map if span.field == "print_1_graphical_node_id"] == ["5"]
    assert [span.source_text for span in parsed.source_map if span.field == "graphical_print_label"] == [
        "Drawing gauge"
    ]


def test_652_terminal_observed_gauge_uses_stm_identity_and_existing_wet_engine(tmp_path: Path) -> None:
    ordinary = _wet_run(_reference_652("terminal"))
    catchment = parse_catg(_observed_reference_652().encode()).model
    observation = ObservedHydrograph("Actual gauge", 1, 3, (Decimal(1), Decimal(3), Decimal(1)))
    observed = RunModel(ordinary.parameters, catchment, replace(ordinary.storm, observed_hydrograph=observation))
    results: list[EngineOutcome] = []
    for name, run in (("ordinary", ordinary), ("observed", observed)):
        project = tmp_path / f"{name}.json"
        write_project(project, Project(name, "explicit", EmbeddedRun(run)))
        result = run_engine_project(project, selection=EngineSelection.for_engine("python-cmd"))
        assert result.status == "computed_unvalidated", result.diagnostics
        results.append(result)
    plain, gauged = results
    assert gauged.physical_time_hours == plain.physical_time_hours
    assert tuple(graph.print_id for graph in gauged.hydrographs) == ("print_1", "print_1_actual")
    assert gauged.hydrographs[0].discharge_m3_s == plain.hydrographs[0].discharge_m3_s
    assert max(gauged.hydrographs[0].discharge_m3_s) > 0
    assert gauged.hydrographs[1].discharge_m3_s[:5] == (0, 1, 3, 1, 0)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("observed", [False, True])
def test_645_mixed_gauging_translation_source_only(newline: str, observed: bool) -> None:
    raw = _mixed_gauging_645(observed).replace("\n", newline).encode()
    parsed = parse_catg(raw)
    model = parsed.model
    assert parsed.dialect == "rorb_ge_645_ff"
    assert original_bytes(parsed) == raw
    assert from_json(to_json(model)) == model
    prints = ("7.1", "7.1", "7.1") if observed else (7, "7.2", 7)
    assert tuple(step.code for step in model.controls) == (1, 2, 3, 1, 4, prints[0], 8, prints[1], 5, prints[2])
    assert len(model.reaches) == 4  # The translated graphical edge is not a routed distance.
    assert model.controls[6].translation_increments == 2
    assert tuple(point.label for point in model.print_locations) == (
        ("", "", "") if observed else ("Mid observation", "Dummy gauge", "Final observation")
    )
    bindings = {span.field: span.source_text for span in parsed.source_map if "_graphical_" in span.field}
    assert bindings["control_7_graphical_translation_reach_id"] == "2"
    assert tuple(bindings[f"print_{index}_graphical_node_id"] for index in (1, 2, 3)) == ("4", "6", "5")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("8,2,-99", "8,-2,-99"),
        ("C 2 4 6 2 1 0", "C 2 4 6 0 1 0"),
        ("C 2 4 6 2 1 0", "C 2 4 5 2 1 0"),
        ("C 5 6 5 0 1 0", "C 5 6 5 2 1 0"),
        ("C 0 1 2 3 4 5\n", "C 0 1 2 3 4\n"),
        ("72 0 0\nC Dummy gauge", "70 0 0\nC Dummy gauge"),
        ("7.2,PRINT\nDummy gauge", "7.2,PRINT\nWrong gauge"),
        ("7.2,PRINT\nDummy gauge\n", ""),
    ],
)
def test_645_mixed_gauging_translation_refuses_unbound_source(before: str, after: str) -> None:
    source = _mixed_gauging_645(False)
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("71 0 0\nC Drawing gauge", "70 0 0\nC Drawing gauge"),
        ("7.1,PRINT\n", "7.1,PRINT\nUnbound computational label\n"),
        ("C T T Z:\\Authored Test\\missing.wmf\n", "C T F\n"),
    ],
)
def test_652_terminal_observed_gauge_refuses_unbound_source(before: str, after: str) -> None:
    source = _observed_reference_652()
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


def test_645_mixed_gauging_translation_retains_run_boundary() -> None:
    ordinary = _wet_run(_bounded_645_background())
    catchment = parse_catg(_mixed_gauging_645(False).encode()).model
    with pytest.raises(ValueError, match=r"Code 7\.2 requires"):
        RunModel(ordinary.parameters, catchment, ordinary.storm)
    actual = parse_catg(_mixed_gauging_645(True).encode()).model
    observations = tuple(ObservedHydrograph(f"Gauge {index}", 1, 2, (Decimal(1), Decimal(2))) for index in (1, 2, 3))
    storm = replace(
        ordinary.storm,
        mode="FIT",
        observed_hydrograph=observations[0],
        additional_observed_hydrographs=observations[1:],
    )
    with pytest.raises(ValueError, match=r"Code 7\.2 requires"):
        RunModel(ordinary.parameters, actual, storm)


def test_645_direct_observed_design_import_reopens_all_three_gauges(tmp_path: Path) -> None:
    ordinary = _wet_run(_bounded_645_background())
    stm = tmp_path / ordinary.parameters.storm_reference
    par = tmp_path / "model.par"
    catg = tmp_path / ordinary.parameters.catchment_reference
    par.write_bytes(serialize_cmd_par(ordinary.parameters))
    catg.write_bytes(_mixed_gauging_645(True).encode())
    rainfall = (
        b"Authored direct observed DESIGN\nDESIGN\n0.25,10,1,1,0,-99\n0,3\nPluviograph 1\n"
        b"8,0,4,-99\n0,2,0,2,0,2,-99\n"
        b"Gauge A\n0\t\t1\t2\t-99\nGauge B\n0\t3\t4\t-99\nGauge C\n0\t5\t6\t-99\n"
    )
    stm.write_bytes(rainfall)
    parsed = parse_direct_design_stm(rainfall)
    assert original_bytes(parsed) == rainfall
    assert inspect_file(stm).storm == parsed.model
    assert parse_direct_design_stm(serialize_direct_design_stm(parsed.model)).model == parsed.model

    target = tmp_path / "observed.json"
    selection = EngineSelection.for_engine("python")
    project = import_rorb_project(
        target, identifier="observed", rainfall_profile="explicit", parameters=par, engine=selection
    )
    write_project(target, project)
    reopened = load_project(target)
    assert reopened.project.engine == selection
    assert reopened.run.storm.observations == parsed.model.observations
    assert reopened.run == from_json(to_json(reopened.run))
    assert isinstance(project.model_source, LegacyRunFiles)
    assert (tmp_path / project.model_source.storm.path).read_bytes() == rainfall
    sites = (
        (site.identifier, gauge.label)
        for site, gauge in zip(reopened.run.catchment.print_locations, reopened.run.storm.observations, strict=True)
    )
    assert tuple(sites) == (("print_1", "Gauge A"), ("print_2", "Gauge B"), ("print_3", "Gauge C"))
    outcome = run_engine_project(target)
    assert outcome.status == "unsupported_feature"
    assert "does not implement direct DESIGN with observed gauges" in outcome.diagnostics[0].message
    assert not outcome.hydrographs

    catg.write_bytes(_bounded_645_background().encode())
    with pytest.raises(ProjectError, match=r"requires three ordered code-7\.1"):
        import_rorb_project(
            tmp_path / "unbound.json",
            identifier="unbound",
            rainfall_profile="explicit",
            parameters=par,
            engine=selection,
        )


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("multiple", [True, False])
def test_645_background_original_order_and_bindings(newline: str, multiple: bool) -> None:
    source = _bounded_645_background()
    if not multiple:
        source = source.replace("0.000000 0 70 0 0\nC Mid observation", "0.000000 0 0 0 0")
        source = source.replace("7,PRINT\nMid observation\n", "")
    raw = source.replace("\n", newline).encode()
    parsed = parse_catg(raw)
    assert parsed.dialect == "rorb_ge_645_ff"
    assert original_bytes(parsed) == raw
    assert from_json(to_json(parsed.model)) == parsed.model
    assert parsed.model.reach_mode == "implicit_natural"
    assert tuple(area.label for area in parsed.model.subareas) == ("Alpha", "Beta", "Gamma")
    assert tuple(area.area_km2 for area in parsed.model.subareas) == (
        Decimal("10.00000"),
        Decimal("20.00000"),
        Decimal("30.00000"),
    )
    # A non-source graphical area remains in the source map only.
    assert "9.876543" in [span.source_text for span in parsed.source_map if span.field == "graphical_non_source_area"]
    expected_codes = (1, 2, 3, 1, 4, 7, 5, 7) if multiple else (1, 2, 3, 1, 4, 5, 7)
    assert tuple(step.code for step in parsed.model.controls) == expected_codes
    expected = {
        "area_1_graphical_node_id": "1",
        "area_2_graphical_node_id": "2",
        "area_3_graphical_node_id": "3",
        "reach_1_graphical_reach_id": "3",
        "reach_2_graphical_reach_id": "4",
        "reach_3_graphical_reach_id": "1",
        "reach_4_graphical_reach_id": "2",
        "print_1_graphical_node_id": "4" if multiple else "5",
    }
    if multiple:
        expected["print_2_graphical_node_id"] = "5"
    bindings = {span.field: span.source_text for span in parsed.source_map if "_graphical_" in span.field}
    assert bindings == expected


def _645_translation() -> str:
    return (
        _bounded_645_background()
        .replace("C 5\nC 1", "C 6\nC 1", 1)
        .replace(
            "C 5 3 0 1 0 1 0 9.876543 0 70 0 0\nC Final observation",
            "C 5 3 0 1 0 0 6 0 0 0 0 0\nC 6 4 0 1 0 1 0 0 0 0 0 0",
        )
        .replace("C #REACHES\nC 4", "C #REACHES\nC 5")
        .replace("C #STORAGES", "C 5 5 6 2 1 0 0.1 0 1 0\nC 3.5\nC 0\nC #STORAGES")
        .replace("7,PRINT\nFinal observation", "8,2,-99")
    )


def test_645_translation_edge_preserves_vector_and_unprinted_outlet(tmp_path: Path) -> None:
    raw = _645_translation().encode()
    parsed = parse_catg(raw)
    assert original_bytes(parsed) == raw
    assert from_json(to_json(parsed.model)) == parsed.model
    assert tuple(step.code for step in parsed.model.controls) == (1, 2, 3, 1, 4, 7, 5, 8)
    assert len(parsed.model.reaches) == 4
    assert parsed.model.controls[-1].translation_increments == 2
    assert tuple(point.label for point in parsed.model.print_locations) == ("Mid observation",)
    assert parsed.model.unprinted_outlet_node == 6
    bindings = {span.field: span.source_text for span in parsed.source_map}
    assert bindings["control_8_graphical_translation_reach_id"] == "5"
    assert bindings["physical_outlet_node_id"] == "6"
    project = tmp_path / "translated.json"
    write_project(project, Project("translated", "legacy-rorb", EmbeddedRun(_wet_run(_645_translation()))))
    engineering = run_engine_project(project, selection=EngineSelection.for_engine("python"))
    cmd = run_engine_project(project, selection=EngineSelection.for_engine("python-cmd"))
    assert engineering.status == cmd.status == "computed_unvalidated"
    assert engineering.requested_print_ids == cmd.requested_print_ids == ("print_1",)
    assert engineering.physical_time_hours == cmd.physical_time_hours
    assert engineering.python_diagnostics is not None
    assert cmd.python_diagnostics is not None
    assert engineering.python_diagnostics["unprinted_outlet_m3_s"] == pytest.approx(
        cmd.python_diagnostics["unprinted_outlet_m3_s"], rel=0.01, abs=0.001
    )


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ("8,2,-99", "8,3,-99", "Code-8 translation"),
        (
            "5,3,-99,Reach 2 Reach  - Route running hydrograph\n8,2,-99",
            "8,2,-99\n5,3,-99,Reach 2 Reach  - Route running hydrograph",
            "Code-8 translation",
        ),
        ("C 5 5 6 2 1 0", "C 5 5 6 0 1 0", "unused graphical reach"),
    ],
)
def test_645_translation_requires_the_matching_directed_edge(before: str, after: str, reason: str) -> None:
    with pytest.raises(FormatProblem, match=reason):
        parse_catg(_645_translation().replace(before, after).encode())


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("C F F\n", "C T T\n"),
        ("C F F\n", "C F F\nC unqualified.wmf\n"),
        ("C #STORAGES\nC 0", "C #STORAGES\nC 1"),
        ("C #STORAGES\nC 0", "C #STORAGES\nC 0\nC unexpected payload"),
        ("C END RORB_GE\n1", "C END RORB_GE\n0"),
        ("C 3 1 2 0 1 0 2 0 2 0", "C 3 1 2 0 1 0 2 0 1 0"),
        ("C 0.25 0\nC 0.75 0", "C 0.25 0"),
        ("C 0.25 0\nC 0.75 0", "C 0.25\nC 0\nC 0.75\nC 0"),
        ("C 1 3 4 0 1 0", "C 1 3 5 0 1 0"),
        ("C 1 3 4 0 1 0", "C 1 3 4 0 2 0"),
        ("Reach 3 node 1 Sub-area Alpha,", "Reach 1 node 1 Sub-area Alpha,"),
        ("Reach 3 node 1 Sub-area Alpha,", "Reach 3 node 2 Sub-area Alpha,"),
        ("Reach 3 node 1 Sub-area Alpha,", "Reach 3 node 1 Sub-area Wrong,"),
        ("10.000004 0 0 0 0", "10.000006 0 0 0 0"),
        ("10.000004 0 0 0 0", "10.000004 0.1 0 0 0"),
        ("2,4,-99,Reach 4", "8,4,-99,Reach 4"),
        ("7,PRINT\nMid observation", "7.1,PRINT\nMid observation"),
        ("7,PRINT\nMid observation", "7,PRINT\nWrong observation"),
        ("7,PRINT\nFinal observation\n", ""),
        ("70 0 0\nC Final observation", "70 7 0\nC Final observation"),
        ("0,-99,No impervious areas in system", "1,-99,No impervious areas in system"),
        ("C RORB_GE 6.45", "C RORB_GE 6.52"),
    ],
)
def test_645_background_uncharacterised_variants_fail_closed(before: str, after: str) -> None:
    source = _bounded_645_background()
    assert before in source
    with pytest.raises(FormatProblem):
        parse_catg(source.replace(before, after).encode())


@pytest.mark.parametrize("source", [_bounded_652(), _bounded_645_background()])
def test_annotated_ordinary_output_bridge_uses_exact_computational_order(tmp_path: Path, source: str) -> None:
    catchment = parse_catg(source.encode()).model
    template = from_json((_ROOT / "examples" / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(template, RunModel)
    storm = replace(
        template.storm,
        calculation_increments=40,
        subarea_ids=tuple(area.identifier for area in catchment.subareas),
        depths_mm=(Decimal(20),) * len(catchment.subareas),
    )
    parameters = replace(template.parameters, routing=(replace(template.parameters.routing[0], m=Decimal(1)),))
    model = RunModel(parameters, catchment, storm)
    project = tmp_path / "ge652.json"
    write_project(project, Project("ge652_control", "explicit", EmbeddedRun(model)))
    result = run_engine_project(project, selection=EngineSelection.for_engine("python-cmd"))
    assert result.status == "computed_unvalidated", result.diagnostics
    assert result.native_parity_status == "not_assessed"
    assert result.requested_print_ids == ("print_1", "print_2")
    assert tuple(item.print_id for item in result.hydrographs) == result.requested_print_ids
    assert all(len(item.discharge_m3_s) == 41 for item in result.hydrographs)
    assert all(max(item.discharge_m3_s) > 0 for item in result.hydrographs)


@pytest.mark.parametrize(
    ("source", "dialect", "code", "version"),
    [
        (_bounded_652(), "rorb_ge_652", "native_ge652_source", r"GE 6\.52"),
        (_intermediate_652(), "rorb_ge_652", "native_ge652_source", r"GE 6\.52"),
        (_reference_652("both"), "rorb_ge_652", "native_ge652_source", r"GE 6\.52"),
        (_bounded_645_background(), "rorb_ge_645_ff", "native_ge645_ff_source", r"GE 6\.45 F F"),
    ],
)
def test_annotated_import_does_not_expand_native_cmd_execution_export_or_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, dialect: str, code: str, version: str
) -> None:
    """Retain the source profile without persisting a new project schema or launching native CMD."""
    catg = source.encode()
    catchment = parse_catg(catg).model
    template = from_json((_ROOT / "examples" / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(template, RunModel)
    storm = replace(
        template.storm,
        calculation_increments=40,
        subarea_ids=tuple(area.identifier for area in catchment.subareas),
        depths_mm=(Decimal(20),) * len(catchment.subareas),
    )
    sources: list[SourceFile] = []
    for name, raw in (
        ("model.par", serialize_cmd_par(template.parameters)),
        ("catchment.catg", catg),
        ("design.stm", serialize_design_stm(storm)),
    ):
        (tmp_path / name).write_bytes(raw)
        sources.append(SourceFile(name, hashlib.sha256(raw).hexdigest()))
    project = tmp_path / "original.json"
    write_project(project, Project("ge652_original", "legacy-rorb", LegacyRunFiles(sources[0], sources[1], sources[2])))
    loaded = load_project(project)
    assert loaded.catchment_source_dialect == dialect
    assert loaded.run.catchment == catchment
    assert loaded.run.storm == storm

    def must_not_launch(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Unqualified annotated source must not launch native CMD")

    monkeypatch.setattr("pyrorb.native_cmd.capture_cmd", must_not_launch)
    config = NativeConfiguration(
        tmp_path / "unused.exe",
        "0" * 64,
        "6.44",
        "synthetic test banner",
        "cmd-6.44",
        tmp_path / "native-output",
        tuple((point.identifier, f"Hyd{index:03}") for index, point in enumerate(catchment.print_locations, 1)),
    )
    refused = run_engine_project(project, selection=EngineSelection.for_engine("rorb-cmd"), native_config=config)
    assert refused.status == "unsupported_feature"
    assert refused.diagnostics[0].code == code
    destination = tmp_path / "native-package"
    with pytest.raises(NativeExportError, match=version):
        export_cmd_package(project, destination, target=NativeCmdExportTarget("cmd-6.44"))
    assert not destination.exists()
    with pytest.raises(ProjectError, match=version):
        review_project_native_capture(
            project,
            tmp_path / "unavailable-manifest.json",
            manifest_sha256="0" * 64,
            engine_executable_sha256="0" * 64,
            model_print_id="print_1",
            native_column_id="Hyd001",
        )


def test_652_nonalphabetic_source_labels_keep_computational_area_depth_order() -> None:
    # Rename graphical sources and corresponding annotations only. The numeric
    # area table, source controls, and reach graph remain in traversal order.
    source = (
        _intermediate_652()
        .replace("2 A 10.000004", "2 C 10.000004")
        .replace("4 B 20.000000", "4 A 20.000000")
        .replace("4 C 30.000000", "4 B 30.000000")
        .replace("node 1 Sub-area A,", "node 1 Sub-area C,")
        .replace("node 2 Sub-area B,", "node 2 Sub-area A,")
        .replace("node 3 Sub-area C,", "node 3 Sub-area B,")
    )
    model = _wet_run(source)
    model = replace(
        model,
        storm=replace(model.storm, depths_mm=(Decimal(11), Decimal(19), Decimal(37))),
        parameters=replace(
            model.parameters,
            losses=(replace(model.parameters.losses[0], initial_loss_mm=Decimal(0), continuing=Decimal(0)),),
        ),
    )
    assert tuple(area.label for area in model.catchment.subareas) == ("C", "A", "B")
    assert tuple(area.area_km2 for area in model.catchment.subareas) == (Decimal(10), Decimal(20), Decimal(30))
    assert model.storm.subarea_ids == ("area_1", "area_2", "area_3")
    numerical = run_conservative_model(model, routing_substeps=64).numerical
    assert isinstance(numerical, ConservativeStormResult)
    first, second, third, _ = numerical.reach_balances
    injections = (
        first.inflow_volume_m3,
        tuple(
            incoming - upstream
            for incoming, upstream in zip(second.inflow_volume_m3, first.outflow_volume_m3, strict=True)
        ),
        third.inflow_volume_m3,
    )
    for values, expected_total in zip(injections, (110000.0, 380000.0, 1110000.0), strict=True):
        # The original-grid 60/40 pulse is represented by linear source flow:
        # its three nonzero interval integrals are 30%, 50%, and 20% of total.
        assert values[:3] == pytest.approx(tuple(expected_total * fraction for fraction in (0.3, 0.5, 0.2)))
        assert values[3:] == pytest.approx((0.0,) * (len(values) - 3), abs=1e-7)
        assert math.fsum(values) == pytest.approx(expected_total, rel=1e-9)


def test_raw_excess_selection_is_independent_and_preserves_computational_order(tmp_path: Path) -> None:
    source = _bounded_652()
    flagged = source.replace("10.000004 0 0 0 0", "10.000004 0 0 1 0").replace("30.000000 0 0 0 0", "30.000000 0 0 1 0")
    model = _wet_run(flagged)
    parsed = parse_catg(flagged.encode())
    assert original_bytes(parsed) == flagged.encode()
    assert model.catchment.raw_excess_subarea_ids == ("area_1", "area_3")
    assert [span.field for span in parsed.source_map if span.field.endswith("_raw_excess_flag")] == [
        "area_1_raw_excess_flag",
        "area_3_raw_excess_flag",
    ]
    assert from_json(to_json(model)) == model
    assert model.catchment.controls == _wet_run(source).catchment.controls
    ordinary_path, selected_path = tmp_path / "plain.json", tmp_path / "selected.json"
    write_project(ordinary_path, Project("plain", "explicit", EmbeddedRun(_wet_run(source))))
    write_project(selected_path, Project("selected", "explicit", EmbeddedRun(model)))
    ordinary = run_engine_project(ordinary_path)
    result = run_engine_project(selected_path)
    assert result.hydrographs == ordinary.hydrographs
    assert not ordinary.raw_rainfall_excess
    assert not result.diagnostic_flows
    first, third = result.raw_rainfall_excess
    assert (first.subarea_id, third.subarea_id) == ("area_1", "area_3")
    assert first.flow_m3_s != third.flow_m3_s
    assert not run_engine_project(selected_path, detailed_cmd_diagnostics=False).raw_rainfall_excess

    prefix = tmp_path / "results"
    assert run_batch_cli([str(selected_path), str(prefix)]) == 0
    csv_path = tmp_path / "results_excess.csv"
    data = read_rorb_file(csv_path).section("rainfall_excess")
    assert data.valid
    assert data.columns == ["line", "Inc", "Time (hrs)", "Subarea A (1)", "Subarea C (3)"]
    assert [row["Inc"] for row in data.rows] == list(range(1, len(result.physical_time_hours) + 1))
    assert tuple(data.source_decimal(i, "Time (hrs)") for i in range(len(data.rows))) == tuple(
        Decimal(h) + model.storm.timestep_hours for h in result.physical_time_hours
    )
    for label, series in zip(data.columns[3:], (first, third), strict=True):
        assert tuple(float(data.source_decimal(i, label)) for i in range(len(data.rows))) == series.flow_m3_s

    blocked = tmp_path / "blocked_excess.csv"
    blocked.write_text("existing", encoding="utf-8")
    assert run_batch_cli([str(selected_path), str(tmp_path / "blocked")]) == 2
    assert blocked.read_text(encoding="utf-8") == "existing"
    assert not (tmp_path / "blocked.json").exists()


_EDITOR_FIXTURES = Path(__file__).parent / "fixtures" / "rorb" / "ge652-editor-gauges"
_EDITOR_SAVES = {
    "actual-three": "b4683d8d59ded17d651f293bf12f8f6007464abb68cc86ee50e9d85e3baf59f3",
    "actual-to-design": "fcbec199879f7cd682c4da0fe798f050bbe8ebc1626cc635119740eafa267095",
    "mixed-fi-stations": "75fb5e04f92090bd6af80b169f720deeeb4092d1d2dfbfcaf30c51f01c003707",
    "raw-source-selection": "658d71b8d5730d3b7fe197f6deabb3f119515d1729d08e4aec3d5fb830eb3b67",
    "unprinted-terminal": "d25d0eb112d7e4c66ac9cbe510542211b144f0935b40a8ecd0bf49e245b4bb31",
}
_EDITOR_DUMMY_NAMES = ("Lower Gauge", "Upper Gauge", "Outlet")


def _native_bytes(case: str) -> bytes:
    return (_EDITOR_FIXTURES / f"{case}-native.catg").read_bytes()


@pytest.mark.parametrize(
    ("case", "gauge_codes", "labels", "nodes", "control_order"),
    [
        (
            "actual-three",
            ("7.1", "7.1", "7.1"),
            ("", "", ""),
            ("6", "5", "7"),
            (1, 2, "7.1", 5, 3, 1, "7.1", 5, 4, 2, "7.1"),
        ),
        (
            "actual-to-design",
            ("7.2", "7.2", 7),
            _EDITOR_DUMMY_NAMES,
            ("6", "5", "7"),
            (1, 2, "7.2", 5, 3, 1, "7.2", 5, 4, 2, 7),
        ),
        (
            "mixed-fi-stations",
            ("7.2", "7.2", 7),
            _EDITOR_DUMMY_NAMES,
            ("6", "5", "7"),
            (1, 2, "7.2", 5, 3, 1, "7.2", 5, 4, 2, 7),
        ),
        ("raw-source-selection", (7, 7), ("", ""), ("5", "7"), (1, 2, 5, 3, 1, 7, 5, 4, 2, 7)),
        ("unprinted-terminal", (7,), ("",), ("5",), (1, 2, 5, 3, 1, 7, 5, 4, 2)),
    ],
)
def test_native_editor_saves(
    case: str,
    gauge_codes: tuple[int | str, ...],
    labels: tuple[str, ...],
    nodes: tuple[str, ...],
    control_order: tuple[int | str, ...],
) -> None:
    data = _native_bytes(case)
    parsed = parse_catg(data)
    assert parsed.dialect == "rorb_ge_652"
    assert parsed.source.sha256 == _EDITOR_SAVES[case]
    assert parsed.source.data == data
    model = parsed.model
    assert from_json(to_json(model)) == model
    assert tuple(step.code for step in model.controls) == control_order
    assert tuple(step.code for step in model.controls if step.print_id is not None) == gauge_codes
    assert tuple(site.label for site in model.print_locations) == labels
    spans = {span.field: span.source_text for span in parsed.source_map}
    assert tuple(spans[f"{site.identifier}_graphical_node_id"] for site in model.print_locations) == nodes
    assert tuple(area.label for area in model.subareas) == ("B", "C", "A", "J")
    assert tuple(area.area_km2 for area in model.subareas) == (5, 7, 3, 11)
    assert tuple(spans[f"{area.identifier}_graphical_node_id"] for area in model.subareas) == ("2", "3", "1", "4")
    assert tuple(spans[f"{reach.identifier}_graphical_reach_id"] for reach in model.reaches) == (
        "3",
        "4",
        "5",
        "1",
        "2",
        "6",
    )
    assert tuple(reach.length_km for reach in model.reaches) == (3, 4, 5, 2, 7, 6)
    fractions = tuple(area.impervious_fraction for area in model.subareas)
    if case == "mixed-fi-stations":
        assert fractions == (Decimal("0.25"), Decimal("0.10"), 0, 0)
        assert tuple(spans[f"{area.identifier}_graphical_impervious_fraction"] for area in model.subareas) == (
            "0.250000",
            "0.100000",
            "0.000000",
            "0.000000",
        )
    else:
        assert fractions == (0, 0, 0, 0)
    assert model.raw_excess_subarea_ids == (("area_2", "area_3") if case == "raw-source-selection" else ())
    assert model.unprinted_outlet_node == (7 if case == "unprinted-terminal" else None)
    assert spans["graphical_excess_flag"] == "0"


@pytest.mark.parametrize(
    ("case", "pattern", "replacement", "message"),
    [
        ("mixed-fi-stations", rb"0\.250000", b"0.260000", "impervious fractions disagree"),
        ("actual-three", rb"71  0  0", b"70  0  0", "ordinary prints require an attached physical location"),
        ("actual-to-design", rb"(7\.2[^\r]*\r\n)[ ]*Lower Gauge[^\r]*", rb"\1", "requires the dummy station name"),
        ("raw-source-selection", rb"0  1  0\r\n", b"0  0  0\r\n", "source excess flags disagree"),
        ("unprinted-terminal", rb"Reach 6 node 4", b"Reach 6 node 1", "does not identify the graphical reach start"),
    ],
)
def test_editor_saves_reject_mismatched_graphical_or_computational_records(
    case: str,
    pattern: bytes,
    replacement: bytes,
    message: str,
) -> None:
    data, count = re.subn(pattern, replacement, _native_bytes(case), count=1)
    assert count == 1
    with pytest.raises(FormatProblem, match=f"(?i){message}"):
        parse_catg(data)


@pytest.mark.parametrize("text", [_intermediate_652(), _mixed_gauging_645(True), _mixed_gauging_645(False)])
def test_edit_lengths_preserves_station_and_terminal_bindings(text: str) -> None:
    source = parse_catg(text.encode())
    reaches = list(source.model.reaches)
    reaches[0] = replace(reaches[0], length_km=Decimal("2.125"))
    reaches[-1] = replace(reaches[-1], length_km=Decimal("3.625"))
    changed = replace(source.model, reaches=tuple(reaches))
    output = serialize_catg(changed, source=source)
    restored = parse_catg(output)
    assert restored.model == changed
    assert restored.model.print_locations == source.model.print_locations
    assert restored.model.unprinted_outlet_node == source.model.unprinted_outlet_node
    assert sum(a != b for a, b in zip(source.source.lines, restored.source.lines, strict=True)) == 4
    assert serialize_catg(changed, source=restored) == output
    with pytest.raises(CatgWriterLossError):
        serialize_catg(changed)
