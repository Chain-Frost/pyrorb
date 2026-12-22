"""Read-only drawing and operation interchange on retained public CATGs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from pyrorb.catg_network import inspect_network

_FIXTURES = Path(__file__).parent / "fixtures" / "rorb"
_TRANSFERS = _FIXTURES / "ge652-graphical-transfers"
_HEADLESS = _FIXTURES / "cmd644-gauging" / "isa-three" / "model.catg"


def test_drawing_and_control_orders_are_independent() -> None:
    path = _FIXTURES / "ge652-editor-gauges" / "actual-three-native.catg"
    original = path.read_bytes()
    view = inspect_network(path)
    assert path.read_bytes() == original
    assert view["sha256"] == hashlib.sha256(original).hexdigest()
    assert view["status"] == "parsed"
    assert view["schema"] == "catg-network/1"
    assert json.loads(json.dumps(view, allow_nan=False)) == view
    assert [node["id"] for node in view["nodes"] if node["outlet"]] == ["N7"]
    assert [source["node_id"] for source in view["subareas"]] == ["N2", "N3", "N1", "N4"]
    ops = view["operations"]
    assert [op["reach_id"] for op in ops if op["routing_id"]] == ["R3", "R4", "R5", "R1", "R2", "R6"]
    assert [op["node_id"] for op in ops if op["code"] == "7.1"] == ["N6", "N5", "N7"]
    assert ops[6]["line"] == 73
    assert ops[6]["stack_depth"] == 1
    assert ops[8]["inputs"] == ["op8", "op5"]


def test_storage_links_and_join() -> None:
    view = inspect_network(_FIXTURES / "ge652-native-storages" / "branched-native.catg")
    assert [(s["upstream"], s["downstream"]) for s in view["storages"]] == [("N2", "N3"), ("N3", "N4")]
    ops = view["operations"]
    assert ops[1]["storage_id"] == "storage_1"
    assert ops[3]["inputs"] == []
    assert ops[4]["inputs"] == ["op4", "op3"]
    assert ops[4]["stack_depth"] == 0
    assert ops[5]["storage_id"] == "storage_2"


def test_transfer_geometry_and_distributed_membership() -> None:
    view = inspect_network(_TRANSFERS / "distributed.catg")
    assert view["reaches"][0]["points"] == [[15.206, 13.088]]
    assert view["reaches"][0]["upstream"] == "N1"
    assert view["reaches"][0]["downstream"] == "N2"
    assert view["operations"][2]["transfer_reach_ids"] == ["R2", "R3"]
    assert view["operations"][2]["node_id"] == "N2"
    assert view["operations"][1]["transfer_reach_ids"] == []


def test_translation_has_no_active_length() -> None:
    view = inspect_network(_FIXTURES / "ge-mixed-translated-links" / "code18-native.catg")
    assert view["operations"][1]["translation_increments"] == -2
    assert view["operations"][1]["reach_id"] == "R2"
    assert view["operations"][1]["routing_id"] is None
    assert view["reaches"][1]["reach_type"] == 0
    assert view["reaches"][1]["length_km"] is None
    assert view["reaches"][1]["slope_percent"] is None


def test_headless_controls_have_no_invented_endpoints() -> None:
    view = inspect_network(_HEADLESS)
    assert view["nodes"] == view["reaches"] == []
    assert view["operations"][0]["reach_id"] is None
    assert view["operations"][0]["routing_id"] == "reach_1"
    assert view["operations"][2]["code"] == "7.2"
    assert view["operations"][2]["line"] == 23
    assert view["subareas"][0]["node_id"] is None
    assert view["routing_reaches"][0]["length_km"] == 2


def test_incomplete_drawing_retains_independent_computation(tmp_path: Path) -> None:
    path = tmp_path / "model.catg"
    path.write_text(_HEADLESS.read_text(encoding="ascii").replace("#NODES\nC 0", "#NODES\nC 1"), encoding="ascii")
    view = inspect_network(path)
    assert view["status"] == "partial"
    assert view["operations"]
    assert view["nodes"] == view["reaches"] == []
    assert view["diagnostics"][-1]["code"] == "network_unavailable"


def test_unresolved_graphical_control_preserves_failure() -> None:
    view = inspect_network(_TRANSFERS / "mixed.catg")
    assert view["status"] == "partial"
    assert view["diagnostics"][0]["line"] == 51
    assert view["diagnostics"][0]["severity"] == "unsupported"
    assert view["operations"] == view["nodes"] == []


def test_bad_sources_are_not_empty_valid_graphs(tmp_path: Path) -> None:
    path = tmp_path / "model.catg"
    path.write_bytes(b"")
    assert inspect_network(path)["status"] == "invalid"
    with pytest.raises(ValueError, match=r"requires a \.catg"):
        inspect_network(path.with_suffix(".stm"))


def test_645_inspection_preserves_dialect_and_binding() -> None:
    view = inspect_network(_FIXTURES / "ge-mixed-translated-links" / "code8.catg")
    assert view["kind"] == "rorb_ge_645"
    assert view["operations"][1]["reach_id"] == "R2"
    assert view["operations"][1]["translation_increments"] == -2


def test_legacy_drawing_has_no_implicit_routing_binding(tmp_path: Path) -> None:
    path = tmp_path / "old.catg"
    text = _HEADLESS.read_text(encoding="ascii").replace(
        "C #NODES\nC 0\nC #REACHES\nC 0",
        "C #NODES\nC 2\nC 1 11 22 1 1 0 2 A 1.0 0.0 0 0\nC 2 33 44 1 0 1 0 0.0 0.0 70 0\n"
        "C #REACHES\nC 1\nC 1 1 2 0 1 0 1.0 0.0 1 0\nC 22\nC 33",
    )
    path.write_text(text, encoding="ascii")
    view = inspect_network(path)
    assert view["nodes"][0]["label"] == "A"
    assert view["reaches"][0]["points"] == [[22.0, 33.0]]
    assert view["operations"][0]["reach_id"] is None
    assert [note["code"] for note in view["diagnostics"]][-2:] == ["unbound_drawing", "drawing_count_mismatch"]
