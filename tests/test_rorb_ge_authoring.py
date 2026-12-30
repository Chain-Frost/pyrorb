"""Synthetic PyROMB-inspired RORB_GE authoring checks; never launch native RORB."""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pyrorb import rorb_ge_gis
from pyrorb.rorb_codec import parse_catg, serialize_catg, write_new
from pyrorb.rorb_ge_authoring import (
    GeDrawing,
    GeNode,
    GeReach,
    Point,
    serialize_catg_with_drawing,
)
from pyrorb.rorb_ge_gis import drawing_from_layers
from pyrorb.rorb_model import CatchmentModel, ControlStep, PrintLocation, Reach, SubArea


def _model() -> CatchmentModel:
    return CatchmentModel(
        "SYNTHETIC GIS AUTHORING",
        (SubArea("area_1", Decimal(1), "A"), SubArea("area_2", Decimal(1), "B")),
        (
            Reach("reach_1", Decimal(5), "Reach 1 Sub-area A"),
            Reach("reach_2", Decimal(4), "Reach 2 Sub-area B"),
            Reach("reach_3", Decimal("2.5"), "Reach 3"),
        ),
        (
            ControlStep(1, "area_1", "reach_1", label="Reach 1 Sub-area A"),
            ControlStep(3, label="Store"),
            ControlStep(1, "area_2", "reach_2", label="Reach 2 Sub-area B"),
            ControlStep(4, label="Join"),
            ControlStep(5, reach_id="reach_3", label="Reach 3"),
            ControlStep(7, print_id="print_1", label="Outlet"),
        ),
        (PrintLocation("print_1", "Outlet"),),
    )


def _drawing() -> GeDrawing:
    return GeDrawing(
        (
            GeNode("A", 0, 0, "area_1", display_label="A"),
            GeNode("JOIN", 5000, 0),
            GeNode("B", 5000, 4000, "area_2", display_label="B"),
            GeNode("OUT", 7500, 0, outlet=True),
        ),
        (
            GeReach("reach_1", ((0, 0), (5000, 0))),
            GeReach("reach_2", ((5000, 0), (5000, 4000))),  # reversed digitisation must work
            GeReach("reach_3", ((5000, 0), (7500, 0))),
        ),
        "EPSG:28350",
        "m",
    )


def test_graphical_catg_preserves_computational_bytes_and_roundtrips() -> None:
    model = _model()
    data = serialize_catg_with_drawing(model, _drawing())
    parsed = parse_catg(data)
    marker = b"C END RORB_GE\n"
    assert parsed.model == model
    assert data.split(marker, maxsplit=1)[1] == serialize_catg(model).split(marker, maxsplit=1)[1]
    assert b"C #NODES\nC      4\n" in data
    assert b"C #REACHES\nC      3\n" in data
    assert b"7, Outlet\nOutlet\n0\n" in data
    assert [step.code for step in parsed.model.controls] == [1, 3, 1, 4, 5, 7]
    assert b"RORB_GE 002" in data
    assert b"RORB_GE 6.45" not in data


def test_bare_code7_emission_when_graphical_annotation_is_explicitly_blank() -> None:
    model = _model()
    unannotated = replace(model, controls=(*model.controls[:-1], replace(model.controls[-1], label="")))
    data = serialize_catg_with_drawing(unannotated, _drawing())
    assert b"7\nOutlet\n0\n" in data
    assert parse_catg(data).model == unannotated


def test_flat_extent_and_multi_vertex_reaches() -> None:
    model = _model()
    nodes = (
        GeNode("A", 0, 0, "area_1"),
        GeNode("B", 9000, 0, "area_2"),
        GeNode("JOIN", 5000, 0),
        GeNode("OUT", 7500, 0, outlet=True),
    )
    reaches = (
        GeReach("reach_1", ((0, 0), (2500, 0), (5000, 0))),
        GeReach("reach_2", ((9000, 0), (5000, 0))),
        GeReach("reach_3", ((5000, 0), (7500, 0))),
    )
    data = serialize_catg_with_drawing(model, GeDrawing(nodes, reaches, "EPSG:28350", "m"))
    assert parse_catg(data).model == model


@pytest.mark.parametrize(
    ("replacement", "message"),
    [
        ({"outlet": False}, "one graphical outlet"),
        ({"x_m": float("nan")}, "finite"),
        ({"display_label": "a" * 29}, "28-character"),
    ],
)
def test_invalid_outlet_node_fail_closed(replacement: dict[str, Any], message: str) -> None:
    original = _drawing()
    if "x_m" in replacement or "display_label" in replacement:
        with pytest.raises(ValueError, match=message):
            replace(original.nodes[-1], **replacement)
    else:
        changed = replace(original.nodes[-1], **replacement)
        with pytest.raises(ValueError, match=message):
            serialize_catg_with_drawing(_model(), replace(original, nodes=(*original.nodes[:-1], changed)))


def test_wrong_topology_is_not_silently_reordered() -> None:
    original = _drawing()
    links = (*original.reaches[:2], GeReach("reach_3", ((0, 0), (2500, 0))))
    with pytest.raises(ValueError, match=r"tree|Parallel|matches|not downstream|source|length"):
        serialize_catg_with_drawing(_model(), replace(original, reaches=links))
    swapped = (
        original.reaches[1],
        original.reaches[0],
        original.reaches[2],
    )
    assert parse_catg(serialize_catg_with_drawing(_model(), replace(original, reaches=swapped))).model == _model()


def test_geometry_and_source_identity_rejection() -> None:
    original = _drawing()
    with pytest.raises(ValueError, match="globally unique"):
        serialize_catg_with_drawing(
            _model(), replace(original, nodes=(replace(original.nodes[0], identifier="JOIN"), *original.nodes[1:]))
        )
    longer_reach = replace(original.reaches[0], vertices_m=((0, 0), (2500, 100), (5000, 0)))
    with pytest.raises(ValueError, match="length differs"):
        serialize_catg_with_drawing(_model(), replace(original, reaches=(longer_reach, *original.reaches[1:])))
    shifted_reach = replace(original.reaches[0], vertices_m=((0.1, 0), (5000, 0)))
    with pytest.raises(ValueError, match="matches 0 nodes"):
        serialize_catg_with_drawing(_model(), replace(original, reaches=(shifted_reach, *original.reaches[1:])))
    with pytest.raises(ValueError, match="source IDs"):
        serialize_catg_with_drawing(
            _model(), replace(original, nodes=(replace(original.nodes[0], subarea_id=None), *original.nodes[1:]))
        )


def test_parallel_reaches_and_disconnected_graph_fail_closed() -> None:
    drawing = _drawing()
    parallel = replace(drawing.reaches[2], vertices_m=((0, 0), (5000, 0)))
    with pytest.raises(ValueError, match="Parallel"):
        serialize_catg_with_drawing(_model(), replace(drawing, reaches=(*drawing.reaches[:2], parallel)))
    disconnected = replace(drawing.reaches[2], vertices_m=((0, 0), (5000, 4000)))
    with pytest.raises(ValueError, match="Disconnected"):
        serialize_catg_with_drawing(_model(), replace(drawing, reaches=(*drawing.reaches[:2], disconnected)))


def test_ambiguous_endpoints_and_multiple_outlets_fail_closed() -> None:
    drawing = _drawing()
    coincident = replace(drawing.nodes[2], x_m=0, y_m=0)
    with pytest.raises(ValueError, match="matches 2 nodes"):
        serialize_catg_with_drawing(
            _model(), replace(drawing, nodes=(*drawing.nodes[:2], coincident, drawing.nodes[3]))
        )
    second_outlet = replace(drawing.nodes[1], outlet=True)
    with pytest.raises(ValueError, match="one graphical outlet"):
        serialize_catg_with_drawing(
            _model(), replace(drawing, nodes=(drawing.nodes[0], second_outlet, *drawing.nodes[2:]))
        )


def test_gis_area_mapping_cannot_swap_computational_sources() -> None:
    drawing = _drawing()
    changed = replace(
        drawing,
        nodes=(
            replace(drawing.nodes[0], subarea_id="area_2"),
            drawing.nodes[1],
            replace(drawing.nodes[2], subarea_id="area_1"),
            drawing.nodes[3],
        ),
    )
    with pytest.raises(ValueError, match="not upstream"):
        serialize_catg_with_drawing(_model(), changed)


def test_malformed_and_unsupported_drawing_rejected() -> None:
    drawing = _drawing()
    with pytest.raises(ValueError, match="projected CRS"):
        replace(drawing, crs="EPSG:4326")
    with pytest.raises(ValueError, match="finite"):
        replace(drawing, endpoint_tolerance_m=float("inf"))
    with pytest.raises(ValueError, match="zero geometric"):
        GeReach("reach_X", ((0, 0), (0, 0)))
    extra = PrintLocation("print_2", "Another")
    augmented = replace(
        _model(),
        print_locations=(*_model().print_locations, extra),
        controls=(*_model().controls, ControlStep(7, print_id="print_2", label="Another")),
    )
    with pytest.raises(ValueError, match="single final"):
        serialize_catg_with_drawing(augmented, drawing)


def test_drawing_writer_no_file_or_native_side_effects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def prohibit(*_args: object, **_kwargs: object) -> None:
        pytest.fail("A source writer cannot launch RORB")

    monkeypatch.setattr(subprocess, "run", prohibit)
    original = serialize_catg(_model())
    output = tmp_path / "authored.catg"
    write_new(output, serialize_catg_with_drawing(_model(), _drawing()))
    with pytest.raises(FileExistsError):
        write_new(output, b"clobber")
    assert parse_catg(output.read_bytes()).model == parse_catg(original).model


class _Layer:
    """Minimal PyROMB VectorLayer-shaped synthetic layer."""

    def __init__(self, records: list[tuple[list[Point], dict[str, object]]]) -> None:
        self.data = records

    def geometry(self, index: int) -> list[Point]:
        return self.data[index][0]

    def record(self, index: int) -> dict[str, object]:
        return self.data[index][1]

    def __len__(self) -> int:
        return len(self.data)


class _Shape:
    """Minimal rectangle-only fake for testing the optional OGR boundary."""

    def __init__(self, shape_kind: int) -> None:
        self.kind = shape_kind
        self.coords: list[Point] = []

    def AddPoint_2D(self, x: float, y: float) -> None:  # noqa: N802 -- exact external OGR naming convention
        self.coords.append((x, y))

    def AddGeometry(self, other: _Shape) -> None:  # noqa: N802 -- exact external OGR naming convention
        self.coords = other.coords

    def IsEmpty(self) -> bool:  # noqa: N802 -- exact external OGR naming convention
        return not self.coords

    def IsValid(self) -> bool:  # noqa: N802 -- exact external OGR naming convention
        return bool(self.coords)

    def GetArea(self) -> float:  # noqa: N802 -- exact external OGR naming convention
        return (max(x for x, _y in self.coords) - min(x for x, _y in self.coords)) * (
            max(y for _x, y in self.coords) - min(y for _x, y in self.coords)
        )

    def Contains(self, other: _Shape) -> bool:  # noqa: N802 -- exact external OGR naming convention
        x, y = other.coords[0]
        return min(point[0] for point in self.coords) < x < max(point[0] for point in self.coords) and min(
            point[1] for point in self.coords
        ) < y < max(point[1] for point in self.coords)


class _FakeOgr:
    wkbLinearRing = 1  # noqa: N815 -- faithful OGR test double
    wkbPolygon = 2  # noqa: N815 -- faithful OGR test double
    wkbPoint = 3  # noqa: N815 -- faithful OGR test double

    def Geometry(self, kind: int) -> _Shape:  # noqa: N802 -- exact external OGR naming convention
        return _Shape(kind)


def _layers() -> tuple[_Layer, _Layer, _Layer, _Layer]:
    centroids = _Layer(
        [
            ([(0, 0)], {"id": "area_1", "fi": 0}),
            ([(5000, 4000)], {"id": "area_2", "fi": 0}),
        ]
    )
    basins = _Layer(
        [
            ([(-500, -500), (500, -500), (500, 500), (-500, 500), (-500, -500)], {}),
            ([(4500, 3500), (5500, 3500), (5500, 4500), (4500, 4500), (4500, 3500)], {}),
        ]
    )
    confluences = _Layer(
        [
            ([(5000, 0)], {"id": "JOIN", "out": 0}),
            ([(7500, 0)], {"id": "OUT", "out": 1}),
        ]
    )
    reaches = _Layer(
        [
            ([(0, 0), (5000, 0)], {"id": "reach_1", "t": 1, "s": 0}),
            ([(5000, 4000), (5000, 0)], {"id": "reach_2", "t": 1, "s": 0}),
            ([(5000, 0), (7500, 0)], {"id": "reach_3", "t": 1, "s": 0}),
        ]
    )
    return centroids, basins, confluences, reaches


def test_optional_ogr_layer_adapter_preserves_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rorb_ge_gis, "_ogr", _FakeOgr)
    layers = _layers()
    drawing = drawing_from_layers(_model(), *layers, projected_crs="EPSG:28350")
    assert parse_catg(serialize_catg_with_drawing(_model(), drawing)).model == _model()
    assert drawing.nodes[0].outlet is False
    assert drawing.nodes[1].outlet is True


def test_optional_ogr_rejects_bad_basins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rorb_ge_gis, "_ogr", _FakeOgr)
    centroids, basins, confluences, reaches = _layers()
    misplaced = _Layer([([(500, 0)], centroids.data[0][1]), centroids.data[1]])
    with pytest.raises(ValueError, match="strictly inside"):
        drawing_from_layers(_model(), misplaced, basins, confluences, reaches, projected_crs="EPSG:28350")
    repeated = _Layer([basins.data[0], basins.data[0]])
    with pytest.raises(ValueError, match=r"already assigned|Unassigned|strictly inside"):
        drawing_from_layers(_model(), centroids, repeated, confluences, reaches, projected_crs="EPSG:28350")
    ring_with_hole = _Layer(
        [
            (basins.data[0][0] + [(10, 10), (20, 10), (10, 10)], {}),
            basins.data[1],
        ]
    )
    with pytest.raises(ValueError, match="holes or multipart"):
        drawing_from_layers(_model(), centroids, ring_with_hole, confluences, reaches, projected_crs="EPSG:28350")


@pytest.mark.parametrize("bad", ["negative_slope", "unknown_reach", "missing_field", "nonzero_fi", "null_field"])
def test_gis_attribute_checks(monkeypatch: pytest.MonkeyPatch, bad: str) -> None:
    monkeypatch.setattr(rorb_ge_gis, "_ogr", _FakeOgr)
    centroids, basins, confluences, reaches = _layers()
    if bad == "negative_slope":
        reaches.data[0][1]["s"] = -1
    elif bad == "unknown_reach":
        reaches.data[0][1]["id"] = "unmapped"
    elif bad == "missing_field":
        del reaches.data[0][1]["s"]
    elif bad == "nonzero_fi":
        centroids.data[0][1]["fi"] = 0.1
    else:
        centroids.data[0][1]["fi"] = None
    with pytest.raises((TypeError, ValueError), match="feature"):
        drawing_from_layers(_model(), centroids, basins, confluences, reaches, projected_crs="EPSG:28350")


def test_qgis_null_variant_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    class _QgisNull:
        def isNull(self) -> bool:  # noqa: N802 -- QGIS 3 QVariant protocol
            return True

    monkeypatch.setattr(rorb_ge_gis, "_ogr", _FakeOgr)
    centroids, basins, confluences, reaches = _layers()
    confluences.data[1][1]["out"] = _QgisNull()
    with pytest.raises(ValueError, match="empty required field"):
        drawing_from_layers(_model(), centroids, basins, confluences, reaches, projected_crs="EPSG:28350")


def test_optional_gdal_is_not_imported_for_pure_writer(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> None:
        message = "Simulated missing GDAL"
        raise RuntimeError(message)

    monkeypatch.setattr(rorb_ge_gis, "_ogr", missing)
    assert parse_catg(serialize_catg_with_drawing(_model(), _drawing())).model == _model()
    with pytest.raises(RuntimeError, match="Simulated missing GDAL"):
        drawing_from_layers(_model(), *_layers(), projected_crs="EPSG:28350")


def _modern_model_and_drawing() -> tuple[CatchmentModel, GeDrawing]:
    """Ordinary PR16 control 2/FI case; drawing coordinates never determine km."""
    model = CatchmentModel(
        "MODERN CODE TWO",
        (
            SubArea("area_1", Decimal("1.25"), impervious_fraction=Decimal("0.25")),
            SubArea("area_2", Decimal("2.0"), impervious_fraction=Decimal("0.5")),
        ),
        (Reach("reach_1", Decimal("5.000")), Reach("reach_2", Decimal("2.500"))),
        (
            ControlStep(1, "area_1", "reach_1"),
            ControlStep(2, "area_2", "reach_2"),
            ControlStep(7, print_id="print_1"),
        ),
        (PrintLocation("print_1", "Outlet"),),
        reach_mode="explicit_reach_types",
    )
    drawing = GeDrawing(
        (
            GeNode("A", 0, 0, "area_1"),
            GeNode("B", 5000, 0, "area_2"),
            GeNode("OUT", 7500, 0, outlet=True),
        ),
        (
            GeReach("reach_1", ((0, 0), (5000, 0))),
            GeReach("reach_2", ((5000, 0), (7500, 0))),
        ),
        "EPSG:28350",
        "m",
    )
    return model, drawing


def test_pyromb_modern_ordered_code_two_fi_and_physical_lengths() -> None:
    model, drawing = _modern_model_and_drawing()
    result = serialize_catg_with_drawing(model, drawing)
    parsed = parse_catg(result)
    assert parsed.dialect == "rorb_ge_645"
    assert parsed.model == model
    assert [step.code for step in parsed.model.controls] == [1, 2, 7]
    assert [reach.length_km for reach in parsed.model.reaches] == [Decimal("5.000"), Decimal("2.500")]
    assert [area.impervious_fraction for area in parsed.model.subareas] == [Decimal("0.25"), Decimal("0.5")]
    assert b"0\n1,1,5.000,-99\n2,1,2.500,-99\n7\nOutlet\n0\n" in result
    # With 7500 m total graphical extent, the display normalizer will
    # rescale XY into ~90 drawing units; it cannot replace 5/2.5 km.
    assert b"C RORB_GE 6.45" in result


def test_pyromb_writer_rejects_unrepresentable_reach_precision() -> None:
    model, drawing = _modern_model_and_drawing()
    short = replace(model.reaches[1], length_km=Decimal("2.5001"))
    edited = replace(model, reaches=(model.reaches[0], short))
    with pytest.raises(ValueError, match="3-decimal"):
        serialize_catg_with_drawing(edited, drawing)


def test_authoring_requires_no_external_pyromb(monkeypatch: pytest.MonkeyPatch) -> None:
    """An external PyRomb install cannot affect the reviewed authoring output."""
    model = _model()
    real_import = importlib.import_module

    def no_external_writer(name: str, package: str | None = None) -> object:
        if name == "pyromb" or name.startswith("pyromb."):
            pytest.fail("The writer must not import external PyRomb")
        return real_import(name, package)

    monkeypatch.setattr(importlib, "import_module", no_external_writer)
    expected = serialize_catg_with_drawing(model, _drawing())
    assert parse_catg(expected).model == model
    assert parse_catg(serialize_catg(model)).model == model
    assert "pyrorb._vendor.pyromb.models.rorb" in sys.modules


def test_missing_bundle_fails_closed_but_parsing_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _model()
    original = serialize_catg(model)
    real_import = importlib.import_module

    def no_writer(name: str, package: str | None = None) -> object:
        if name == "pyrorb._vendor.pyromb.models.rorb":
            message = "bundled writer missing"
            raise ImportError(message)
        return real_import(name, package)

    monkeypatch.setattr(importlib, "import_module", no_writer)
    assert parse_catg(original).model == model
    legacy = parse_catg(
        b"Legacy\nC RORB_GE 002\nC #NODES\nC 0\nC #REACHES\nC 0\n"
        b"C #STORAGES\nC 0\nC #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n"
        b"1\n1, 2.5, -99, Reach Sub-area A\n7\nOutlet\n0\n"
        b"C Sub Area Data\n1, -99\nC Impervious Fraction Data\n0, -99\n"
    )
    assert legacy.model.subareas[0].label == "A"
    with pytest.raises(ValueError, match="reinstall a complete PyRORB distribution"):
        serialize_catg(model)


def test_vendor_reproduces_original_pinned_writer_outputs() -> None:
    """Complete byte hashes captured from the exact external PyRomb 704180a renderer."""
    legacy, drawing = _model(), _drawing()
    modern, modern_drawing = _modern_model_and_drawing()
    bare = replace(legacy, controls=(*legacy.controls[:-1], replace(legacy.controls[-1], label="")))
    comma = replace(
        legacy,
        reaches=(replace(legacy.reaches[0], label="Reach 1, Sub-area A"), *legacy.reaches[1:]),
        controls=(replace(legacy.controls[0], label="Reach 1, Sub-area A"), *legacy.controls[1:]),
    )
    for data, expected in (
        (serialize_catg(legacy), "8bb29121178568b72c02446f33d25d34ba4b3fa872fcd8e4933458451e6d275b"),
        (
            serialize_catg_with_drawing(legacy, drawing),
            "fb45c9a7e69778cd01004a2f9b49d0a4828b4b99724ce9b838b24dd578dd7da9",
        ),
        (
            serialize_catg_with_drawing(modern, modern_drawing),
            "6fb7d315a029f390b2e62f57153fa798d4d044bdd1d89ab0ced4f496851c5202",
        ),
        (
            serialize_catg_with_drawing(bare, drawing),
            "16e214324086d1d9c570669af505473360fc04c51993b2da09937d3920f0d338",
        ),
        (serialize_catg(comma), "7a04028bafd6430e7af1796c77820c1345991f579ea9b95c84cc9a8a3a9ffee9"),
    ):
        assert hashlib.sha256(data).hexdigest() == expected


def test_vendored_snapshot_has_exact_source_bytes() -> None:
    """Check the source or installed closure against the reviewed donor manifest."""
    origin = importlib.util.find_spec("pyrorb._vendor.pyromb")
    assert origin is not None
    assert origin.origin is not None
    root = Path(origin.origin).parent
    provenance = Path(__file__).parents[1] / "docs" / "third_party" / "PYROMB_WRITER.json"
    expected = json.loads(provenance.read_text(encoding="utf-8"))["snapshot_sha256"]
    observed = {
        file.relative_to(root).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest() for file in root.rglob("*.py")
    }
    assert observed == expected


def test_graphical_node_name_overwidth_fails_without_truncation() -> None:
    model, drawing = _modern_model_and_drawing()
    explicit_name = replace(drawing.nodes[-1], display_label="Outlet")
    edited = replace(drawing, nodes=(*drawing.nodes[:-1], explicit_name))
    with pytest.raises(ValueError, match="Graphical node name"):
        serialize_catg_with_drawing(model, edited)


def test_bundled_ge652_preamble_matches_retained_editor_records() -> None:
    """Hash records 2-5 of PyRomb #69's parametric-native.catg after removing padding and CRLF."""
    formatter = importlib.import_module("pyrorb._vendor.pyromb.models.ge_format")
    for profile, reference in (("GE_652_TF", None), ("GE_652_TT", r"C:\Example\background.wmf")):
        header: str = formatter.graphical_header("Model", formatter.CatgProfile[profile], reference=reference)
        records = "\n".join(line.rstrip() for line in header.splitlines()[1:5])
        assert (
            hashlib.sha256(records.encode("ascii")).hexdigest()
            == "979ca22678dfc87d024163cf8d38509fe2f72834f0c30810551944e4e3284e13"
        )
