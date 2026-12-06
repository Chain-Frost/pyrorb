"""Synthetic ordinary GE 6.45 multiple-print source binding controls."""

from __future__ import annotations

import pytest

from pyrorb.rorb_codec import FormatProblem, original_bytes, parse_catg


def _source() -> str:
    # Graphical reach IDs are deliberately not in computational order.
    # The middle print follows a confluence and the terminal print a route.
    return """Synthetic multiple-print control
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
C 5
C 1 0 0 1 1 0 2 Source_A 10 0 0 0 0
C 2 1 0 1 1 0 4 Source_B 20 0 0 0 0
C 3 0 1 1 1 0 4 Source_C 30 0 0 0 0
C 4 2 0 1 0 0 5 0 0 70 0 0
C Midpoint
C 5 3 0 1 0 1 0 Terminal 0 0 70 0 0
C #REACHES
C 4
C 1 Branch 3 4 0 1 0 1 0 1 0
C 2 Last 4 5 0 1 0 3 0 1 0
C 3 First 1 2 0 1 0 2 0 1 0
C 4 Second 2 4 0 1 0 4 0 1 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
0
1,1,2,-99
2,1,4,-99
3
1,1,1,-99
4
7
Midpoint
5,1,3,-99
7
Terminal
0
10,20,30,-99
0,-99
"""


def test_multiple_prints_bind_exact_nodes_and_preserve_order_and_bytes() -> None:
    raw = _source().encode()
    parsed = parse_catg(raw)
    assert original_bytes(parsed) == raw
    assert [step.code for step in parsed.model.controls] == [1, 2, 3, 1, 4, 7, 5, 7]
    assert [(point.identifier, point.label) for point in parsed.model.print_locations] == [
        ("print_1", "Midpoint"),
        ("print_2", "Terminal"),
    ]
    bindings = {span.field: span.source_text for span in parsed.source_map if "_graphical_" in span.field}
    assert bindings == {
        "reach_1_graphical_reach_id": "3",
        "reach_2_graphical_reach_id": "4",
        "reach_3_graphical_reach_id": "1",
        "print_1_graphical_node_id": "4",
        "reach_4_graphical_reach_id": "2",
        "print_2_graphical_node_id": "5",
    }


def test_one_unnamed_terminal_print_retains_drawing_only_upstream_selection() -> None:
    raw = _source().replace("7\nMidpoint\n", "").replace("7\nTerminal\n", "7\n\n").encode()
    parsed = parse_catg(raw)
    assert original_bytes(parsed) == raw
    assert [(point.identifier, point.label) for point in parsed.model.print_locations] == [("print_1", "")]
    assert [span.source_text for span in parsed.source_map if span.field == "print_1_graphical_node_id"] == ["5"]
    premature = raw.replace(b"5,1,3,-99\n7\n\n", b"7\n\n5,1,3,-99\n")
    with pytest.raises(FormatProblem):
        parse_catg(premature)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("7\nMidpoint\n", ""),
        ("7\nMidpoint\n", "7\nTerminal\n"),
        ("7\nMidpoint\n", "7\n\n"),
        ("7\nMidpoint\n", "7.1\nMidpoint\n"),
        ("C Midpoint", "C Terminal"),
        ("C 4 2 0 1 0 0 5 0 0 70 0 0", "C 4 2 0 1 0 0 5 Other 0 0 70 0 0"),
        ("C 4 2 0 1 0 0 5 0 0 70 0 0", "C 4 2 0 1 0 0 5 0 0 0 0 0"),
        ("C 4 2 0 1 0 0 5 0 0 70 0 0", "C 4 2 0 1 0 0 5 0 0 71 0 0"),
        ("C 4 2 0 1 0 0 5 0 0 70 0 0", "C 4 2 0 1 0 0 5 0 0 70 1 0"),
        ("C 1 Branch 3 4 0 1 0 1 0 1 0", "C 1 Branch 3 4 0 1 70 1 0 1 0"),
        ("C 1 Branch 3 4 0 1 0 1 0 1 0", "C 1 Branch 3 4 0 1 0 2 0 1 0"),
        ("C 1 Branch 3 4 0 1 0 1 0 1 0", "C 1 Branch 3 4 0 1 0 5 0 1 0"),
        ("1,1,2,-99", "11,1,2,-99"),
    ],
)
def test_unqualified_multiple_print_variants_fail_closed(before: str, after: str) -> None:
    raw = _source()
    assert before in raw
    with pytest.raises(FormatProblem):
        parse_catg(raw.replace(before, after).encode())


def test_graphical_confluence_must_match_running_stack_nodes() -> None:
    raw = _source().replace("C 3 0 1 1 1 0 4", "C 3 0 1 1 1 0 5")
    raw = raw.replace("C 1 Branch 3 4", "C 1 Branch 3 5")
    with pytest.raises(FormatProblem, match="confluence"):
        parse_catg(raw.encode())


def test_implicit_reach_mode_with_code_two_is_still_unsupported() -> None:
    raw = _source().replace("C END RORB_GE\n0", "C END RORB_GE\n1")
    raw = raw.replace("1,1,2,-99", "1,2,-99").replace("2,1,4,-99", "2,4,-99")
    raw = raw.replace("1,1,1,-99", "1,1,-99").replace("5,1,3,-99", "5,3,-99")
    with pytest.raises(FormatProblem, match="Uncharacterised numerical control code 2"):
        parse_catg(raw.encode())
