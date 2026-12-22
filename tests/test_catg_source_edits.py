"""Source-backed edits must preserve the drawing and unrelated record bytes."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from pyrorb.rorb_codec import CatgWriterLossError, original_bytes, parse_catg, serialize_catg

_HEADLESS = (
    b"Legacy\r\nC RORB_GE 002\nC #NODES\nC 0\nC #REACHES\nC 0\n"
    b"C #STORAGES\nC 0\nC #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\r1\r\n"
    b"  1,  1.250  , -99, Headwater, Sub-area A, 1.250\r\n"
    b"C keep this 1.250\n7\nOutlet\r0\n1,-99\n0,-99"
)


@pytest.mark.parametrize("prefix", [b"", b"\xef\xbb\xbf"])
@pytest.mark.parametrize("label", [b"Legacy", b"Rivi\xc3\xa8re"])
def test_headless_edit_preserves_bom_mixed_newlines_and_unrelated_tokens(prefix: bytes, label: bytes) -> None:
    data = prefix + _HEADLESS.replace(b"Legacy", label)
    source = parse_catg(data)
    assert serialize_catg(source.model, source=source) == data
    edited = replace(source.model, reaches=(replace(source.model.reaches[0], length_km=Decimal("1.251")),))
    exported = serialize_catg(edited, source=source)
    assert exported == data.replace(b"  1.250  ", b"  1.251  ")
    assert parse_catg(exported).model == edited
    assert original_bytes(source) == data
    with pytest.raises(ValueError, match="Original-byte"):
        original_bytes(source, current_model=edited)


def test_legacy_encoding_and_changed_title() -> None:
    data = _HEADLESS.replace(b"Headwater", b"Rivi\xe8re")
    source = parse_catg(data)
    edited = replace(source.model, title="Catchment B")
    assert serialize_catg(edited, source=source) == data.replace(b"Legacy", b"Catchment B")


def test_source_edit_rejects_stale_bindings_and_other_changes() -> None:
    source = parse_catg(_HEADLESS)
    model = source.model
    with pytest.raises(CatgWriterLossError, match="original bytes"):
        serialize_catg(model, source=replace(source, source_map=()))
    with pytest.raises(CatgWriterLossError, match="original bytes"):
        serialize_catg(model, source=replace(source, model=replace(model, title="Wrong")))
    with pytest.raises(CatgWriterLossError, match="Only title"):
        serialize_catg(replace(model, subareas=(replace(model.subareas[0], area_km2=Decimal(2)),)), source=source)
    with pytest.raises(CatgWriterLossError, match="title"):
        serialize_catg(replace(model, title="A\n7"), source=source)


def test_canonical_legacy_annotation_edit_preserves_commas() -> None:
    model = parse_catg(_HEADLESS).model
    edited = replace(model, reaches=(replace(model.reaches[0], length_km=Decimal("1.251")),))
    assert parse_catg(serialize_catg(edited)).model == edited
