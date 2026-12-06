"""Approved artificial structural MC fixtures; no native execution or scientific inference."""

import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from pyrorb.rorb_readers.readers import read_rorb_bytes, read_rorb_file

FIXTURES = Path(__file__).parent / "fixtures" / "rorb" / "mc-artificial"
REPORT = FIXTURES / "candidate-artificial-mc-report.out"


def _multi_duration_report() -> bytes:
    blocks = [
        f"Results for Storm Duration of {hours} hour\n"
        "Monte-Carlo sampling undertaken using 2 runs over each rainfall interval,\n"
        "where the rainfall distribution is discretised into 1 intervals.\n"
        "Peak 01 Synthetic upstream outlet\n"
        "Peak 02 Synthetic terminal outlet\n"
        "Div Run AEP Depth TPat %Filt FType Pb I.L. IL_F LR_F Peak 01 Peak 02\n"
        "1 1 2.000 10.9 1 0.50 Y 0.07 0.89 1.00 1.00 3.20 4.50\n"
        "Routing calcs. not converging, time inc.113 storage = 0.253E+08 m3, discharge = 0.157E+00 m3/s.\n"
        "1 2 3.000 13.4 2 0.00 N 0.70 1.67 1.00 1.00 8.00 8.50\n"
        ">>> Analysis of flow results\n"
        for hours in (12, 24)
    ]
    return (
        "RORBWin Monte-Carlo Run Summary\nProgram version 6.52 (last updated 1 January 2000)\n"
        + "".join(blocks)
        + "Elapsed Run Time (hh:mm:ss) = 00:00:01\n"
    ).encode("ascii")


def test_mc_duration_tables_retain_native_tokens_outputs_and_warnings() -> None:
    raw = _multi_duration_report()
    doc = read_rorb_bytes(raw)
    assert doc.original_bytes == raw
    assert doc.status == "partial"
    assert doc.metadata["mc_structure_complete"] is False
    assert doc.metadata["mc_duration_event_tables_complete"] is True
    assert doc.metadata["mc_exact_effective_inputs"] is False
    events = doc.section("mc_duration_events")
    assert events.completeness == "complete"
    assert [row["duration_hours"] for row in events.rows] == [12, 12, 24, 24]
    assert events.source_tokens[0]["Peak 02"] == "4.50"
    assert events.source_tokens[0]["Pb"] == "0.07"
    assert events.rows[0]["FType"] == "Y"
    assert [row["ordinal"] for row in doc.section("mc_duration_outputs").rows] == [1, 2, 1, 2]
    warnings = doc.section("mc_routing_warnings")
    assert len(warnings.rows) == 2
    assert warnings.rows[0]["line"] == 10
    assert "Run" not in warnings.rows[0]


@pytest.mark.parametrize(
    ("before", "after"),
    [(b"1 2 3.000", b"1 1 3.000"), (b"0.50 Y", b"0.50 Q"), (b"Peak 02 Synthetic", b"Peak 03 Synthetic")],
)
def test_mc_duration_tables_reject_changed_event_and_output_identities(before: bytes, after: bytes) -> None:
    doc = read_rorb_bytes(_multi_duration_report().replace(before, after, 1))
    assert doc.status == "invalid"
    assert not doc.metadata.get("mc_duration_event_tables_complete")
    assert all(not section.valid for section in doc.sections if section.name.startswith("mc_"))


_MULTI_FLOW_SUMMARY = (
    b">>> Analysis of flow results\n"
    b"Peak flows for selected AEPs (* indicates value unreliable, ie bounded by interval contributions to AEP > 20% total)\n"
    b"No. AEP(1inY) Peak 01 Peak 02\n"
    b"01 2.000 3.20 4.50*\n"
    b"02 100.0 8.00* 8.50\n"
)


def test_mc_duration_probability_summary_keeps_each_site_and_report_print_flag() -> None:
    raw = _multi_duration_report().replace(b">>> Analysis of flow results\n", _MULTI_FLOW_SUMMARY)
    raw = raw.replace(b"Elapsed Run Time", b"Summary of Runs for Critical Duration Analysis\nElapsed Run Time")
    doc = read_rorb_bytes(raw)
    section = doc.section("mc_duration_probability_summary")
    assert doc.original_bytes == raw
    assert doc.metadata["mc_duration_probability_tables_complete"] is True
    assert section.valid
    assert section.completeness == "unverified"
    assert [
        (row["duration_hours"], row["ordinal"], row["peak_ordinal"], row["unreliable"]) for row in section.rows
    ] == [
        (duration, ordinal, site, (ordinal, site) in {(1, 2), (2, 1)})
        for duration in (12, 24)
        for ordinal in (1, 2)
        for site in (1, 2)
    ]
    assert section.source_decimal(1, "coordinate") == Decimal("2.000")
    assert section.source_decimal(1, "peak") == Decimal("4.50")
    assert section.source_tokens[1]["peak_with_marker"] == "4.50*"
    assert raw.splitlines()[int(str(section.rows[1]["line"])) - 1] == b"01 2.000 3.20 4.50*"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"No. AEP(1inY) Peak 01 Peak 02", b"No. AEP(1inY) Peak 02 Peak 01"),
        (b"02 100.0", b"02 2.000"),
        (b"4.50*\n", b"\n"),
    ],
)
def test_mc_rejects_malformed_duration_summary_without_invalidating_events(before: bytes, after: bytes) -> None:
    raw = _multi_duration_report().replace(b">>> Analysis of flow results\n", _MULTI_FLOW_SUMMARY)
    doc = read_rorb_bytes(raw.replace(before, after, 1))
    assert doc.status == "partial"
    assert doc.metadata["mc_duration_event_tables_complete"] is True
    assert doc.metadata["mc_duration_probability_tables_complete"] is False
    assert doc.section("mc_duration_events").valid
    summary = doc.section("mc_duration_probability_summary")
    assert not summary.valid
    assert summary.completeness == "incomplete"
    assert len(summary.rows) == 4


_MULTI_CRITICAL_SUMMARY = (
    b"Summary of Runs for Critical Duration Analysis\n"
    b"~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\n"
    b"Peak 01: Synthetic upstream outlet\n"
    b"Num AEP (1:Y) 12 hour 24 hour Maximum Tcrit\n"
    b"1 2 3.20 3.10 3.20 12 hour\n"
    b"2 2 4.50 4.80 4.80 24 hour\n"
    b"Peak 02: Synthetic terminal outlet\n"
    b"Num AEP (1:Y) 12 hour 24 hour Maximum Tcrit\n"
    b"1 2 8.00 8.50 8.50 24 hour\n"
    b"2 2 9.00 10.50 10.50 24 hour\n"
)


def test_mc_critical_summary_preserves_distinct_ordinals_with_the_same_printed_aep() -> None:
    raw = _multi_duration_report().replace(b"Elapsed Run Time", _MULTI_CRITICAL_SUMMARY + b"Elapsed Run Time")
    doc = read_rorb_bytes(raw)
    assert doc.status == "partial"
    assert doc.original_bytes == raw
    assert doc.metadata["mc_critical_duration_table_complete"] is True
    summary = doc.section("mc_critical_duration_summary")
    assert [row["coordinate"] for row in summary.rows] == [2, 2, 2, 2]
    assert [(row["peak_ordinal"], row["ordinal"]) for row in summary.rows] == [(1, 1), (1, 2), (2, 1), (2, 2)]
    assert summary.source_tokens[1]["12 hour"] == "4.50"
    assert summary.source_tokens[1]["24 hour"] == "4.80"
    assert summary.source_tokens[1]["maximum"] == "4.80"
    assert summary.source_tokens[1]["critical_hours"] == "24"
    assert summary.source_tokens[1]["description"] == "Synthetic upstream outlet"


def test_mc_rejects_unknown_critical_duration_without_invalidating_events() -> None:
    bad = _MULTI_CRITICAL_SUMMARY.replace(b"4.80 24 hour", b"4.80 36 hour")
    raw = _multi_duration_report().replace(b"Elapsed Run Time", bad + b"Elapsed Run Time")
    doc = read_rorb_bytes(raw)
    assert doc.status == "partial"
    assert doc.metadata["mc_duration_event_tables_complete"] is True
    assert not doc.metadata.get("mc_critical_duration_table_complete")
    assert any(diagnostic.code == "mc_invalid_critical_duration_summary" for diagnostic in doc.diagnostics)


def _changed(line: int, replacement: str) -> bytes:
    lines = REPORT.read_bytes().decode("cp1252").splitlines()
    lines[line - 1] = replacement
    return ("\r\n".join(lines) + "\r\n").encode("cp1252")


def test_mc_full_artificial_expected_tokens_and_source_identity() -> None:
    expected: dict[str, Any] = json.loads((FIXTURES / "candidate-artificial-expected.json").read_text())
    raw = REPORT.read_bytes()
    by_file = read_rorb_file(REPORT)
    doc = read_rorb_bytes(raw, path=REPORT)
    assert doc.kind == "monte_carlo_output"
    assert doc.status == "partial"
    assert doc.original_bytes == by_file.original_bytes == raw
    assert doc.sha256 == by_file.sha256 == sha256(raw).hexdigest()
    assert doc.encoding == "cp1252"
    assert doc.metadata["mc_structure_complete"] is True
    assert doc.metadata["mc_duration_hours_token"] == expected["duration_display_token_hours"]
    assert doc.metadata["mc_peak_ordinal"] == expected["report_local_peak_ordinal"]
    events = doc.section("mc_events")
    assert events.valid
    assert events.completeness == "complete"
    assert len(events.rows) == len(expected["events"]) == 25
    for index, event in enumerate(expected["events"]):
        assert events.rows[index]["line"] == event["source_line"]
        assert list(events.source_tokens[index].values()) == event["tokens"]
        assert events.source_decimal(index, "Peak") == Decimal(event["tokens"][-1])
    summary = doc.section("mc_probability_summary")
    for index, row in enumerate(expected["published_summary_rows"]):
        assert summary.rows[index]["line"] == row["source_line"]
        assert summary.source_tokens[index]["coordinate"] == row["coordinate_token"]
        assert summary.source_tokens[index]["Peak"] == row["peak_token"]
        assert summary.source_tokens[index]["peak_with_marker"] == row["peak_token"] + row["unreliable_marker"]
        assert summary.rows[index]["unreliable"] == bool(row["unreliable_marker"])


def test_mc_sections_and_scientific_absences_are_not_conflated() -> None:
    doc = read_rorb_bytes(REPORT.read_bytes())
    assert len(doc.section("mc_tp_diagnostic").rows) == 10
    assert len(doc.section("mc_loss_percentiles").rows) == 21
    assert len(doc.section("mc_loss_histogram").rows) == 10
    assert len(doc.section("mc_loss_histogram_totals").rows) == 1
    assert len(doc.section("mc_flow_extrema").rows) == 1
    for key in (
        "mc_peak_unit",
        "mc_physical_site_id",
        "mc_probability_interpretation",
        "mc_native_event_weights",
        "mc_frequency_law",
    ):
        assert doc.metadata[key] is None
    assert doc.metadata["mc_exact_effective_inputs"] is False
    assert doc.section("mc_events").source_tokens[0]["Peak"] == "0.00"
    assert doc.section("mc_events").source_tokens[0]["AEP"] == "2.043"
    assert doc.section("mc_events").source_tokens[-1]["AEP"].isdigit()
    assert any(issue.code == "mc_scientific_fields_unavailable" for issue in doc.diagnostics)


@pytest.mark.parametrize("line", [53, 77, 81, 89, 110, 115, 127, 132, 137, 153, 154])
def test_mc_truncated_mandatory_sections_cannot_supply_valid_events(line: int) -> None:
    raw = b"\r\n".join(REPORT.read_bytes().splitlines()[:line])
    doc = read_rorb_bytes(raw)
    assert doc.status == "invalid"
    assert doc.metadata["mc_structure_complete"] is False
    assert all(not section.valid for section in doc.sections if section.name.startswith("mc_"))


@pytest.mark.parametrize(
    ("line", "replacement"),
    [
        (54, " 1 1 2.060 18.5 6 0.28 0.83 1.17 15.34"),
        (54, " 6 1 2.060 18.5 6 0.28 0.83 1.17 15.34"),
        (54, " 1 2 NaN 18.5 6 0.28 0.83 1.17 15.34"),
        (54, " 1 2 2.060 18.5 6 0.28 0.83 1.17 inf"),
        (54, " 1 2 2.060 18.5 6 0.28 0.83 1.17 1e2"),
        (54, " 1 2 2.060 18.5 6 0.28 0.83 1.17 -1.00"),
        (54, " 1 2 2.060 18.5 6 0.28 0.83 1.17 15.34*"),
        (54, " 1 2 2.060 18.5 11 0.28 0.83 1.17 15.34"),
        (54, " 1 2 2.060 18.5 6 0.28 0.83 1.17"),
        (84, "Freq% : 100.01"),
        (84, "Freq%garbage: 10 10 10 10 10 10 10 10 10 10"),
        (84, "Freq%: 100.00000000000000000001 0 0 0 0 0 0 0 0 0"),
        (90, " 5 3.87"),
        (91, " 5.00000000000000000001 3.71"),
        (117, "0.31 10.00 0.25"),
        (117, "0.31 1000.00 0.25 10.00"),
        (127, "1000.00 100.00"),
        (133, " 08 0.00 107.33 ARTIFICIAL_OUTPUT_DESCRIPTION,"),
        (138, " 2 3.000 2.33"),
        (145, " 8 31.000 2.33**"),
        (46, "I.L. Effective storm loss (mm)"),
        (34, "Number of hydrographs to track = 2"),
        (17, "Num avail 11"),
        (16, "Duration(hr) 12.0"),
        (25, "Results for Storm Duration of 48 hour"),
        (24, ">>> Representative records"),
        (155, "Elapsed Run Time (hh:mm:ss) = 00:99:00"),
    ],
)
def test_mc_malformed_or_unadmitted_layouts_fail_closed(line: int, replacement: str) -> None:
    doc = read_rorb_bytes(_changed(line, replacement))
    assert doc.status == "invalid"
    assert doc.metadata["mc_structure_complete"] is False


def test_mc_duplicate_blocks_and_trailing_records_are_rejected() -> None:
    raw = REPORT.read_bytes()
    for changed in (raw + raw, raw + b"unknown appended record\r\n"):
        doc = read_rorb_bytes(changed)
        assert doc.metadata["mc_structure_complete"] is False


def test_mc_version_banner_does_not_authenticate_unknown_profile() -> None:
    doc = read_rorb_bytes(_changed(4, " Program version 6.99 (last updated ARTIFICIAL_DATE)"))
    assert doc.kind == "monte_carlo_output"
    assert doc.status == "partial"
    assert doc.metadata["mc_structure_complete"] is False
    assert all(section.name != "mc_events" for section in doc.sections)
    assert any(issue.code == "mc_profile_not_admitted" for issue in doc.diagnostics)


def test_mc_complete_final_record_without_terminal_newline_is_retained() -> None:
    raw = REPORT.read_bytes().removesuffix(b"\r\n")
    doc = read_rorb_bytes(raw)
    assert doc.metadata["mc_structure_complete"] is True
    assert doc.original_bytes == raw


def _short_summary(count: int) -> bytes:
    """Artificial control with the existing footer, not a new native reference."""
    lines = REPORT.read_bytes().splitlines(keepends=True)
    return b"".join(lines[: 137 + count] + lines[153:])


@pytest.mark.parametrize("count", [10, 13])
def test_mc_short_summary_retains_observed_rows_without_claiming_target_completeness(count: int) -> None:
    raw = _short_summary(count)
    doc = read_rorb_bytes(raw)
    assert doc.status == "partial"
    assert doc.metadata["mc_structure_complete"] is True
    assert doc.original_bytes == raw
    assert len(doc.section("mc_events").rows) == 25
    section = doc.section("mc_probability_summary")
    assert section.valid
    assert section.completeness == "unverified"
    assert [row["ordinal"] for row in section.rows] == list(range(1, count + 1))
    original = read_rorb_bytes(REPORT.read_bytes()).section("mc_probability_summary")
    assert [row["coordinate"] for row in section.source_tokens] == [
        row["coordinate"] for row in original.source_tokens[:count]
    ]
    assert any(issue.code == "mc_summary_target_coverage_unverified" for issue in doc.diagnostics)


@pytest.mark.parametrize("count", [9, 12, 15])
def test_mc_unadmitted_summary_lengths_fail_closed(count: int) -> None:
    doc = read_rorb_bytes(_short_summary(count))
    assert doc.status == "invalid"
    assert doc.metadata["mc_structure_complete"] is False


@pytest.mark.parametrize("coordinate", ["3.000", "0.900"])
def test_mc_short_summary_rejects_invalid_coordinates(coordinate: str) -> None:
    lines = _short_summary(10).decode("cp1252").splitlines()
    lines[138] = f"    2          {coordinate}           8.00*"
    doc = read_rorb_bytes(("\r\n".join(lines) + "\r\n").encode("cp1252"))
    assert doc.status == "invalid"
    assert doc.metadata["mc_structure_complete"] is False
