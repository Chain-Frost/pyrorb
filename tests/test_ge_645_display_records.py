"""Synthetic display variants of the admitted public source, never native goldens."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from pyrorb.rorb_codec import FormatProblem, original_bytes, parse_catg


def _source() -> bytes:
    root = Path(__file__).parent / "fixtures" / "regression-v1"
    register: dict[str, Any] = json.loads((root / "register.json").read_text(encoding="utf-8"))
    case = next(item for item in register["cases"] if item["case_id"] == "pyromb-pr2-full")
    entry = next(item for item in case["files"] if item["path"].endswith(".catg"))
    data = (root / entry["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == entry["sha256"]
    return data


def _entity(lines: list[str], section: str) -> int:
    return lines.index(f"C {section}") + 2


def _bytes(lines: list[str]) -> bytes:
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


@pytest.mark.parametrize("name", [(), ("Display", "label")])
@pytest.mark.parametrize("annotation", [(), ("C Note",), ("C Display annotation",)])
def test_node_display_records_preserve_source_and_computational_model(
    name: tuple[str, ...], annotation: tuple[str, ...]
) -> None:
    source = _source()
    lines = source.decode().splitlines()
    index = _entity(lines, "#NODES")
    tokens = lines[index].split()
    tokens[8:-5] = name
    lines[index] = " ".join(tokens)
    lines[index + 1 : index + 1] = annotation
    changed = _bytes(lines)
    parsed = parse_catg(changed)
    assert original_bytes(parsed) == changed
    assert parsed.model == parse_catg(source).model
    assert tuple(parsed.graphical_metadata) == tuple(lines[: lines.index("C END RORB_GE") + 1])


@pytest.mark.parametrize(
    "records",
    [("C Orphan",), ("C 123",), ("C 1 2 3",), ("unexpected text",)],
)
def test_unattached_or_numeric_node_continuation_is_rejected(records: tuple[str, ...]) -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#NODES")
    lines[index:index] = records
    with pytest.raises(FormatProblem, match="unattached #NODES"):
        parse_catg(_bytes(lines))


def test_duplicate_node_continuation_is_rejected() -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#NODES")
    lines[index + 1 : index + 1] = ["C First note", "C Second note"]
    with pytest.raises(FormatProblem, match="unattached #NODES"):
        parse_catg(_bytes(lines))


@pytest.mark.parametrize(
    ("field", "value"), [(5, "2"), (6, "2"), (7, "invalid"), (-4, "1.1"), (-3, "71"), (-2, "1")]
)
def test_optional_node_name_does_not_relax_numeric_or_print_fields(field: int, value: str) -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#NODES")
    tokens = lines[index].split()
    tokens[field] = value
    del tokens[8]
    lines[index] = " ".join(tokens)
    with pytest.raises(FormatProblem):
        parse_catg(_bytes(lines))


def test_missing_node_numeric_field_is_not_a_blank_name() -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#NODES")
    tokens = lines[index].split()
    del tokens[4]
    lines[index] = " ".join(tokens)
    with pytest.raises(FormatProblem):
        parse_catg(_bytes(lines))


def test_node_annotations_do_not_count_as_nodes() -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#NODES")
    lines[index - 1] = "C 9"
    lines[index + 1 : index + 1] = ["C Annotation"]
    with pytest.raises(FormatProblem, match="count or graphical IDs"):
        parse_catg(_bytes(lines))


def test_blank_reach_name_preserves_model_and_coordinate_pairs() -> None:
    source = _source()
    lines = source.decode().splitlines()
    index = _entity(lines, "#REACHES")
    tokens = lines[index].split()
    del tokens[2]
    lines[index] = " ".join(tokens)
    changed = _bytes(lines)
    parsed = parse_catg(changed)
    assert original_bytes(parsed) == changed
    assert parsed.model == parse_catg(source).model


def test_missing_reach_numeric_field_is_not_a_blank_name() -> None:
    lines = _source().decode().splitlines()
    index = _entity(lines, "#REACHES")
    tokens = lines[index].split()
    del tokens[3]
    lines[index] = " ".join(tokens)
    with pytest.raises(FormatProblem):
        parse_catg(_bytes(lines))


def _implicit_source(mode: str = "1", reach: str = "1,1.5,-99") -> bytes:
    lines = _source().decode().splitlines()
    end = lines.index("C END RORB_GE")
    return _bytes([*lines[: end + 1], mode, reach, "7", "Outlet", "0", "30,-99", "0,-99"])


def test_645_header_does_not_imply_explicit_reach_operands() -> None:
    source = _implicit_source()
    parsed = parse_catg(source)
    assert parsed.dialect == "rorb_ge_645"
    assert parsed.model.reach_mode == "implicit_natural"
    assert str(parsed.model.reaches[0].length_km) == "1.5"
    assert parsed.model.print_locations[0].label == "Outlet"
    assert original_bytes(parsed) == source


@pytest.mark.parametrize(
    ("mode", "reach"), [("2", "1,1.5,-99"), ("1", "1,1,1.5,-99"), ("0", "1,1.5,-99")]
)
def test_645_reach_mode_still_controls_exact_operand_grammar(mode: str, reach: str) -> None:
    with pytest.raises(FormatProblem):
        parse_catg(_implicit_source(mode, reach))


def test_645_implicit_mode_does_not_admit_unqualified_code11_placement() -> None:
    with pytest.raises(FormatProblem, match="Code 11 is characterised"):
        parse_catg(_implicit_source(reach="11,1.5,-99"))
