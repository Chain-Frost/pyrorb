"""Physical length edits on parsed drawings with independent computational order."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb._codec.graphical_edits import graphical_length_edits
from pyrorb.rorb_codec import parse_catg

_SINGLE = b"""Mixed natural and unlined routes
C RORB_GE 6.45
C #FILE COMMENTS
C 0
C #SUB-AREA AREA COMMENTS
C 0
C #IMPERVIOUS FRACTION COMMENTS
C 0
C #BACKGROUND IMAGE
C T F
C #NODES
C 3
C 1 0 0 1 1 0 2 A 10 0 0 0 0
C 2 1 0 1 0 0 3 Mid 0 0 0 0 0
C 3 2 0 1 0 1 0 Out 0 0 70 0 0
C #REACHES
C 2
C 1 Lower 2 3 0 2 0 2.500 0.100 1 0
C 1.5
C 0
C 2 Upper 1 2 0 1 0 1.000 0.000 1 0
C 0.5
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
0
1,1,1.000,-99
5,2,2.500,0.100,-99
7
Long outlet name
0
10,-99
0,-99
"""


def test_single_print_follows_directed_edges_and_keeps_distinct_outlet_names() -> None:
    parsed = parse_catg(_SINGLE)
    changes = graphical_length_edits(parsed, {"reach_2": Decimal("3.125")})
    original = "C 1 Lower 2 3 0 2 0 2.500 0.100 1 0"
    assert changes == {parsed.source.lines.index(original) + 1: original.replace("2.500", "3.125")}


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        (b"2.500 0.100", b"2.500 0.200", "slope"),
        (b"2.500 0.100", b"2.501 0.100", "length"),
        (b"2.500 0.100", b"1.000 0.100", "unique"),
        (b"2.500,0.100,-99", b"2.500,0.100,-99,Reach 2 Reach Lower", "annotation"),
        (b"Lower 2 3", b"Lower 4 3", "integer"),
        (b"Lower 2 3", b"Lower 2 1", "directed"),
        (b"0 2 0 2.500", b"0 3 0 2.500", "type"),
    ],
)
def test_single_print_refuses_unproven_bindings(old: bytes, new: bytes, error: str) -> None:
    parsed = parse_catg(_SINGLE.replace(old, new))
    with pytest.raises(ValueError, match=error):
        graphical_length_edits(parsed, {"reach_2": Decimal("3.125")})


@pytest.mark.parametrize("length", ["1.000", "2.5001", "10000000000"])
def test_single_print_rejects_new_ambiguity_precision_loss_and_overflow(length: str) -> None:
    with pytest.raises(ValueError, match=r"unique|three-decimal"):
        graphical_length_edits(parse_catg(_SINGLE), {"reach_2": Decimal(length)})


def test_bound_native_length_keeps_fixed_width_and_following_fields() -> None:
    path = Path(__file__).parent / "fixtures/rorb/ge652-editor-gauges/actual-three-native.catg"
    parsed = parse_catg(path.read_bytes())
    (line,) = (span.line for span in parsed.source_map if span.field == "reach_1_graphical_reach_id")
    raw = parsed.source.lines[line - 1]
    assert raw[60:75].strip() == "3.000"
    assert graphical_length_edits(parsed, {"reach_1": Decimal("123.456")}) == {
        line: raw[:60] + "        123.456" + raw[75:]
    }


def test_compact_channel_header_has_no_parallel_drawing() -> None:
    parsed = parse_catg(b"Channel\nC RORB_GE 002\nC END RORB_GE\n1\n9,0,0,1,0,-99\n7\nInlet\n5,4,-99\n7\nOutlet\n0\n")
    assert graphical_length_edits(parsed, {"reach_1": Decimal("3.125")}) == {}
