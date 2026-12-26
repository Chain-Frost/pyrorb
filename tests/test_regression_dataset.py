"""Independent, entirely synthetic regression data and read-only integrity checks."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import subprocess
from dataclasses import replace
from decimal import ROUND_DOWN, ROUND_UP, localcontext
from pathlib import Path
from typing import Any

import pytest

from pyrorb import regression_dataset as rd
from pyrorb.engine_types import EngineHydrograph, EngineOutcome, EngineSelection
from pyrorb.regression_metrics import ScalarField, SiteMetrics

REPO = Path(__file__).absolute().parents[1]


def _stamp(path: Path, content: str) -> dict[str, str | int]:
    path.write_text(content, encoding="utf-8")
    raw = path.read_bytes()
    return {"path": path.name, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def dataset_fixture(tmp_path: Path, *, missing: bool = False) -> tuple[Path, Path]:
    reference = tmp_path / "original.json"
    stamp = _stamp(
        reference,
        json.dumps(
            {
                "tables": [
                    {
                        "columns": ["Inc", "Time", "Hyd001"],
                        "rows": [["1", "0.50", "0.000"], ["2", "1.00", "1.000"]],
                    }
                ]
            }
        ),
    )
    case: dict[str, Any] = {
        "case_id": "SYN-001",
        "coverage": "selected",
        "sets": ["all", "cmd-selected"],
        "reason": "",
        "reference_kind": "native_printed_interval",
        "files": [stamp],
        "reference": stamp,
        "clock": {"row_count": 2, "timestep_hours": "0.5"},
        "sites": [{"native_column_id": "Hyd001", "model_print_id": "print_1"}],
    }
    if missing:
        case.update(coverage="gap", reason="native data unavailable", sets=["all"])
    manifest = tmp_path / "register.json"
    manifest.write_text(
        json.dumps(
            {
                "format": rd.FORMAT,
                "schema_version": 1,
                "dataset_id": "synthetic",
                "data_root": ".",
                "policies": {
                    "python-cmd": "cmd644-printed-interval-v1",
                    "python": "engineering-analytic-v1",
                },
                "cases": [case],
            }
        ),
        encoding="utf-8",
    )
    predicted = tmp_path / "candidate.csv"
    with predicted.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(rd.CSV_COLUMNS)
        for index, increment, time, native in (
            (0, "1", "0.50", "0.000"),
            (1, "2", "1.00", "1.000"),
        ):
            writer.writerow(["SYN-001", "computed/pass", "print_1", "Hyd001", index, increment, time, native, native])
    return manifest, predicted


def test_manufactured_source_preflight_and_cached_comparison(tmp_path: Path) -> None:
    register, computed = dataset_fixture(tmp_path)
    assert rd.main(["preflight", str(register)]) == 0
    assert rd.main(["compare", str(register), "--csv", str(computed), "--implementation", "a" * 40]) == 0


def test_truncated_gzip_candidate_reports_invalid_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Corrupt compressed evidence must not crash or be labelled an incomplete comparison."""
    register, candidate = dataset_fixture(tmp_path)
    truncated = tmp_path / "candidate.csv.gz"
    truncated.write_bytes(gzip.compress(candidate.read_bytes(), mtime=0)[:-8])
    assert rd.main(["compare", str(register), "--csv", str(truncated), "--implementation", "a" * 40]) == 2
    assert "malformed compressed candidate CSV" in capsys.readouterr().err


def test_missing_coverage_cannot_be_accepted(tmp_path: Path) -> None:
    register, computed = dataset_fixture(tmp_path, missing=True)
    assert rd.main(["preflight", str(register), "--set", "all"]) == 1
    assert (
        rd.main(["compare", str(register), "--set", "all", "--csv", str(computed), "--implementation", "a" * 40]) == 1
    )


def test_original_source_hash_mismatch_is_invalid(tmp_path: Path) -> None:
    register, _ = dataset_fixture(tmp_path)
    (tmp_path / "original.json").write_text("changed", encoding="utf-8")
    report = tmp_path / "invalid-source.json"
    assert rd.main(["preflight", str(register), "--output", str(report)]) == 1
    outcome = json.loads(report.read_text(encoding="utf-8"))
    assert outcome["cases"][0]["classification"] == "invalid"


@pytest.mark.parametrize(
    "mutation",
    ["duplicate_case", "reorder", "truncate", "clock", "extra_column", "duplicate_site", "nonfinite"],
)
def test_reference_integrity_negative_controls(tmp_path: Path, mutation: str) -> None:
    register, computed = dataset_fixture(tmp_path)
    document = json.loads(register.read_text(encoding="utf-8"))
    case = document["cases"][0]
    source = tmp_path / "original.json"
    original = json.loads(source.read_text(encoding="utf-8"))
    table = original["tables"][0]
    if mutation == "duplicate_case":
        document["cases"].append(dict(case))
    elif mutation == "reorder":
        table["rows"].reverse()
    elif mutation == "truncate":
        table["rows"].pop()
    elif mutation == "clock":
        table["rows"][1][1] = "1.50"
    elif mutation == "extra_column":
        table["columns"].append("Hyd002")
        for row in table["rows"]:
            row.append("2.000")
    elif mutation == "duplicate_site":
        case["sites"].append(case["sites"][0])
    else:
        table["rows"][1][2] = "NaN"
    if mutation in {"reorder", "truncate", "clock", "extra_column", "nonfinite"}:
        fingerprint = _stamp(source, json.dumps(original))
        case["reference"], case["files"] = fingerprint, [fingerprint]
    register.write_text(json.dumps(document), encoding="utf-8")
    assert rd.main(["compare", str(register), "--csv", str(computed), "--implementation", "a" * 40]) != 0


def test_unrecorded_ordinate_and_exclusive_output(tmp_path: Path) -> None:
    register, computed = dataset_fixture(tmp_path)
    with computed.open("a", encoding="utf-8") as stream:
        stream.write("SYN-001,computed/pass,print_2,Hyd002,0,1,0.50,0.000,0.000\n")
    assert rd.main(["compare", str(register), "--csv", str(computed), "--implementation", "a" * 40]) == 1
    report = tmp_path / "outcome.json"
    assert rd.main(["preflight", str(register), "--output", str(report)]) == 0
    assert rd.main(["preflight", str(register), "--output", str(report)]) == 2


def test_public_authored_full_set_and_explicit_gaps() -> None:
    register = REPO / "tests" / "fixtures" / "regression-v1" / "register.json"
    assert rd.main(["preflight", str(register), "--set", "smoke", "--engine", "python"]) == 0
    assert rd.main(["preflight", str(register), "--set", "authored", "--engine", "python"]) == 0
    assert rd.main(["preflight", str(register), "--set", "all", "--engine", "python"]) == 1


def test_missing_candidate_horizon_is_incomplete(tmp_path: Path) -> None:
    register, candidate = dataset_fixture(tmp_path)
    lines = candidate.read_text(encoding="utf-8").splitlines()
    candidate.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    report = tmp_path / "missing-horizon.json"
    assert (
        rd.main(
            ["compare", str(register), "--csv", str(candidate), "--implementation", "a" * 40, "--output", str(report)]
        )
        == 1
    )
    outcome = json.loads(report.read_text(encoding="utf-8"))
    assert outcome["cases"][0]["classification"] == "incomplete"


def _independent_reference_value(case_id: str, position: int, time: float) -> float:
    """Mathematically authored controls, never imported from expected hydrograph rows."""
    controls: dict[str, float] = {
        "pub-zero-runoff": 0.0,
        "pub-equilibrium": 5.0,
        "pub-linear-recession": 10.0 * math.exp(-time / 2),
        "pub-linear-pulse": 4.0 * (1.0 - math.exp(-0.5)) * math.exp(-(time - 1.0) / 2),
        "pub-junction": (1.0, 3.0, 3.0, 0.0)[(position - 1) % 4],
        "pub-loss-equality": 0.0,
        "pub-loss-crossing": 1000.0 / 3600.0 if position == 2 else 0.0,
        "pub-initial-state": 2.0 * math.exp(-time),
        "pub-branch-order": (0.0, 4.0, 1.0)[(position - 1) % 3],
        "pub-full-recession": 3.0 * math.exp(-time / 2),
    }
    return controls[case_id]


def test_authored_reference_tokens_follow_independent_equations() -> None:
    """Reference values are analytic, not snapshots copied from a routing engine."""
    root = REPO / "tests" / "fixtures" / "regression-v1"
    register = json.loads((root / "register.json").read_text(encoding="utf-8"))
    cases = [case for case in register["cases"] if "authored" in case["sets"]]
    assert len(cases) == 10
    for case in cases:
        source = root / case["reference"]["path"]
        raw = source.read_bytes()
        assert len(raw) == case["reference"]["size_bytes"]
        assert hashlib.sha256(raw).hexdigest() == case["reference"]["sha256"]
        rows = json.loads(raw)["tables"][0]["rows"]
        assert len(rows) == case["clock"]["row_count"]
        for index, time_token, token in rows:
            time = float(time_token)
            position = int(index)
            expected = _independent_reference_value(case["case_id"], position, time)
            assert abs(float(token) - expected) <= 0.000000001, (case["case_id"], position)


def test_single_case_diagnosis_accepts_an_authenticated_full_population_csv(tmp_path: Path) -> None:
    register, candidate = dataset_fixture(tmp_path)
    document: dict[str, Any] = json.loads(register.read_text(encoding="utf-8"))
    second = json.loads(json.dumps(document["cases"][0]))
    second["case_id"] = "SYN-002"
    document["cases"].append(second)
    register.write_text(json.dumps(document), encoding="utf-8")
    lines = candidate.read_text(encoding="utf-8").splitlines(keepends=True)
    with candidate.open("a", encoding="utf-8") as stream:
        for line in lines[1:]:
            stream.write(line.replace("SYN-001,", "SYN-002,", 1))
    assert (
        rd.main(["diagnose", str(register), "--case", "SYN-001", "--csv", str(candidate), "--implementation", "a" * 40])
        == 0
    )
    assert (
        rd.main(["compare", str(register), "--set", "all", "--csv", str(candidate), "--implementation", "a" * 40]) == 0
    )


def test_a_real_numeric_mismatch_is_a_failed_comparison(tmp_path: Path) -> None:
    register, candidate = dataset_fixture(tmp_path)
    lines = candidate.read_text(encoding="utf-8").splitlines()
    cells = lines[-1].split(",")
    cells[-1] = "2.000"
    lines[-1] = ",".join(cells)
    candidate.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = tmp_path / "comparison-fail.json"
    assert (
        rd.main(
            ["compare", str(register), "--csv", str(candidate), "--implementation", "a" * 40, "--output", str(report)]
        )
        == 1
    )
    evaluated = json.loads(report.read_text(encoding="utf-8"))
    assert evaluated["cases"][0]["classification"] == "fail"
    assert evaluated["cases"][0]["mismatches"][0]["site"] == "Hyd001"


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "not-a-number", "1__0", "1E-9999999999"])
def test_candidate_invalid_numeric_tokens_fail_closed(tmp_path: Path, token: str) -> None:
    register, candidate = dataset_fixture(tmp_path)
    with candidate.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    rows[-1][-1] = token
    with candidate.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    assert rd.main(["compare", str(register), "--csv", str(candidate), "--implementation", "a" * 40]) == 2


@pytest.mark.parametrize("mutation", ["missing_column", "extra_column", "duplicate_ordinate", "clock", "site"])
def test_candidate_column_and_identity_corruption_fails_closed(tmp_path: Path, mutation: str) -> None:
    register, candidate = dataset_fixture(tmp_path)
    with candidate.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    expected = 2
    if mutation == "missing_column":
        rows = [row[:-1] for row in rows]
    elif mutation == "extra_column":
        rows = [[*row, "unexpected"] for row in rows]
    elif mutation == "duplicate_ordinate":
        rows.append(rows[-1])
    else:
        rows[-1][6 if mutation == "clock" else 2] = "changed"
        expected = 1
    with candidate.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    assert rd.main(["compare", str(register), "--csv", str(candidate), "--implementation", "a" * 40]) == expected


def test_native_process_never_launches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def prohibited(*_args: object, **_kwargs: object) -> None:
        pytest.fail("cached comparison unexpectedly launched a native executable")

    monkeypatch.setattr(subprocess, "run", prohibited)
    monkeypatch.setattr(subprocess, "Popen", prohibited)
    manifest, computed = dataset_fixture(tmp_path)
    assert rd.main(["preflight", str(manifest)]) == 0
    assert rd.main(["compare", str(manifest), "--csv", str(computed), "--implementation", "a" * 40]) == 0


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("invalid", "invalid"),
        ("unsupported", "unsupported"),
        ("incomplete", "incomplete"),
        ("not_run", "incomplete"),
        ("computed/fail", "fail"),
        ("computed_unvalidated", "invalid"),
    ],
)
def test_candidate_computation_status_cannot_be_promoted_to_pass(tmp_path: Path, state: str, expected: str) -> None:
    register, csv_path = dataset_fixture(tmp_path)
    with csv_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    for row in rows[1:]:
        row[1] = state
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    output = tmp_path / "candidate-status.json"
    assert (
        rd.main(
            ["compare", str(register), "--csv", str(csv_path), "--implementation", "a" * 40, "--output", str(output)]
        )
        == 1
    )
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["cases"][0]["classification"] == expected
    assert result["complete"] is False


def test_mixed_candidate_computation_states_are_invalid(tmp_path: Path) -> None:
    register, csv_path = dataset_fixture(tmp_path)
    with csv_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    rows[-1][1] = "unsupported"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    output = tmp_path / "mixed-status.json"
    assert (
        rd.main(
            ["compare", str(register), "--csv", str(csv_path), "--implementation", "a" * 40, "--output", str(output)]
        )
        == 1
    )
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["cases"][0]["classification"] == "invalid"


@pytest.mark.parametrize("mutation", ["extra", "extra_blank", "missing"])
def test_candidate_row_width_must_match_header(tmp_path: Path, mutation: str) -> None:
    register, csv_path = dataset_fixture(tmp_path)
    with csv_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    if mutation == "extra":
        rows[-1].append("unrecorded")
    elif mutation == "extra_blank":
        rows[-1].append("")
    else:
        rows[-1].pop()
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    assert rd.main(["compare", str(register), "--csv", str(csv_path), "--implementation", "a" * 40]) == 2


def _synthetic_fresh_cmd_outcome() -> EngineOutcome:
    """A known two-row Q match, with separately generated zero-based model time."""
    choice = EngineSelection.for_engine("python-cmd")
    return EngineOutcome(
        project_id="SYN-001",
        project_sha256="synthetic-project",
        model_sha256="synthetic-model",
        source_file_hashes=(),
        stored_selection=choice,
        effective_selection=choice,
        selection_source="project",
        status="computed_unvalidated",
        event_id="SYN-001",
        rainfall_profile="legacy-rorb",
        requested_print_ids=("print_1",),
        control_order=(1, 7),
        effective_inputs={"timestep_hours": "0.5", "calculation_increments": 1},
        hydrographs=(EngineHydrograph("print_1", "Synthetic outlet", (0.0, 1.0)),),
        physical_time_hours=("0.0", "0.5"),
    )


def test_fresh_cmd_comparator_records_generated_axis_and_unverified_native_site(tmp_path: Path) -> None:
    register, _ = dataset_fixture(tmp_path)
    case = json.loads(register.read_bytes())["cases"][0]
    result = rd.compare_fresh_cmd_case(tmp_path, case, _synthetic_fresh_cmd_outcome())
    assert result["classification"] == "pass"
    assert result["checked_ordinates"] == 2
    assert result["mismatches"] == []
    assert result["generated_time_axis"] == "verified_model_elapsed_i_times_original_timestep"
    assert result["native_physical_site_identity"] == "unverified"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("physical_time_hours", ()),
        ("physical_time_hours", ("0.0",)),
        ("physical_time_hours", ("0.0", "0.5", "1.0")),
        ("physical_time_hours", ("0.5", "1.0")),
        ("physical_time_hours", ("0.0", "1.0")),
        ("physical_time_hours", ("0.0", "NaN")),
        ("project_id", "wrong-project"),
        ("event_id", "wrong-event"),
        ("requested_print_ids", ()),
        ("control_order", (7, 1)),
        ("native_raw_increment_tokens", ("1", "2")),
        ("native_raw_time_tokens", ("0.50", "1.00")),
        ("effective_inputs", {"timestep_hours": "0.25", "calculation_increments": 1}),
        ("effective_inputs", {}),
        ("effective_inputs", {"timestep_hours": "0.5", "calculation_increments": 2}),
    ],
)
def test_fresh_cmd_comparator_cannot_borrow_native_clock_or_site(tmp_path: Path, field: str, value: object) -> None:
    """Retaining the matching Q series must not turn forged time/identity into a pass."""
    register, _ = dataset_fixture(tmp_path)
    case = json.loads(register.read_bytes())["cases"][0]
    bad = replace(_synthetic_fresh_cmd_outcome(), **{field: value})
    comparison = rd.compare_fresh_cmd_case(tmp_path, case, bad)
    assert comparison["classification"] in {"invalid", "incomplete"}, (field, comparison)


def test_fresh_cmd_reporting_uses_actual_q_not_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Manufactured native summary fields exercise the existing frozen scalar comparator."""
    register, _ = dataset_fixture(tmp_path)
    case = json.loads(register.read_bytes())["cases"][0]
    case["observations"] = {"physical_site_identity": "unverified"}
    case["scalar_binding"] = {
        "policy_id": "cmd644-report-scalars-v1",
        "stored_h_hex": (0.5).hex(),
        "stored_dt_hex": float(1800).hex(),
    }
    original = SiteMetrics(
        "Hyd001",
        "Synthetic outlet",
        ScalarField("1.000", 1, 1, 1, "m3/s"),
        ScalarField("0.50", 2, 1, 1, "h"),
        ScalarField("1800.000", 3, 1, 1, "m3"),
    )

    def fake_binding(_item: dict[str, Any], _root: Path, _custody: Path | None) -> SiteMetrics:
        return original

    monkeypatch.setattr(rd, "_binding", fake_binding)
    verified = rd.compare_fresh_cmd_case(tmp_path, case, _synthetic_fresh_cmd_outcome())
    assert verified["classification"] == "pass"
    reporting = verified["fresh_reporting"]
    assert reporting["classification"] == "pass"
    assert {name: value["verdict"] for name, value in reporting["metrics"].items()} == {
        "peak_magnitude": "pass",
        "peak_time": "pass",
        "native_reported_volume": "pass",
    }
    assert reporting["candidate_source"] == "actual_public_python_cmd_outcome_not_snapshot"
    assert reporting["original_native_physical_site_identity"] == "unverified"

    case["scalar_binding"]["stored_dt_hex"] = float(1801).hex()
    mismatched = rd.compare_fresh_cmd_case(tmp_path, case, _synthetic_fresh_cmd_outcome())
    assert mismatched["classification"] == "pass"
    assert mismatched["fresh_reporting"]["classification"] == "incomplete"
    assert "time representation" in mismatched["fresh_reporting"]["reason"]


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        ("0.9995", 0),
        ("1.0005", 0),
        ("1.0005000001", 1),
        ("0.9994999999", 1),
        ("1.000500000000000000000000000000000000001", 1),
    ],
)
def test_print_verdict_uses_full_decimal_text(tmp_path: Path, candidate: str, expected: int) -> None:
    register, path = dataset_fixture(tmp_path)
    content = path.read_text(encoding="utf-8").rsplit(",", 1)[0] + "," + candidate + "\n"
    path.write_text(content, encoding="utf-8")
    reports: list[dict[str, Any]] = []
    for precision, rounding in ((6, ROUND_DOWN), (28, ROUND_UP), (48, ROUND_UP)):
        destination = tmp_path / f"observed-{precision}.json"
        with localcontext(prec=precision, rounding=rounding):
            status = rd.main(
                [
                    "compare",
                    str(register),
                    "--csv",
                    str(path),
                    "--implementation",
                    "a" * 40,
                    "--output",
                    str(destination),
                ]
            )
        assert status == expected
        reports.append(json.loads(destination.read_text(encoding="utf-8"))["cases"][0])
    assert reports[0] == reports[1] == reports[2]
