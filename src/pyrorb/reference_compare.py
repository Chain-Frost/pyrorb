"""Read-only reference-to-reference checks; this is not solver acceptance."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from pyrorb.reference import audit_manifest, check_capture_report
from pyrorb.rorb_readers.reader_types import Section


@dataclass(frozen=True, slots=True)
class Tolerance:
    """Predeclared policy; never select thresholds from observed differences."""

    policy_id: str
    absolute: float
    relative: float
    near_zero_floor: float = 0.0

    def __post_init__(self) -> None:
        if not self.policy_id or any(
            not math.isfinite(value) or value < 0 for value in (self.absolute, self.relative, self.near_zero_floor)
        ):
            message = "Comparison tolerance must have an ID and finite nonnegative values"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Comparison:
    status: Literal["pass", "fail", "not_comparable", "invalid_evidence"]
    differences: tuple[str, ...]
    policy_id: str
    compared_points: int


def _report(root: Path, manifest: dict[str, Any]) -> Section:
    reports = [row for row in manifest["outputs"] if str(row["path"]).lower().endswith(".out")]
    if len(reports) != 1:
        message = "Comparison requires exactly one retained .out report per case"
        raise ValueError(message)
    report = reports[0]
    outcome, summary, table = check_capture_report(
        root / report["path"],
        manifest["requested_print_locations"],
        manifest["expected_steps"],
        expected_sha256=report["sha256"],
    )
    if table is None or outcome != manifest["outcome"]:
        message = summary.get("reason", "Reported discharge contradicts the recorded capture outcome")
        raise ValueError(message)
    return table


def _input_hashes(manifest: dict[str, Any]) -> dict[str, str]:
    return {
        key: str(value["source_fingerprint"]["sha256"])
        for key, value in manifest["inputs"].items()
        if key in ("catchment", "storm")
    }


def _compatibility_issue(left: dict[str, Any], right: dict[str, Any]) -> str | None:
    if left["engine"] != right["engine"] or left["case_id"] != right["case_id"]:
        return "Engine identities or case IDs differ; GUI/CMD baselines stay separate"
    if _input_hashes(left).keys() != {"catchment", "storm"} or _input_hashes(right).keys() != {"catchment", "storm"}:
        return "Catchment/storm source hashes are required"
    if left["effective_settings"] != right["effective_settings"] or _input_hashes(left) != _input_hashes(right):
        return "Effective settings or original catchment/storm hashes differ"
    if left["requested_print_locations"] != right["requested_print_locations"]:
        return "Requested print identities differ"
    if left["expected_steps"] is None or left["expected_steps"] != right["expected_steps"]:
        return "Unverified or mismatched expected timestep horizon"
    if left["outcome"] not in ("success", "zero_runoff") or right["outcome"] not in ("success", "zero_runoff"):
        return "One or both captures lack verified complete output"
    return None


def _hydrograph_differences(a: Section, b: Section, policy: Tolerance) -> tuple[tuple[str, ...], int]:
    """Compare canonical numeric rows while retaining exact source clock labels."""
    names = a.columns[3:]
    differences: list[str] = []
    for name in names:
        peak_a = max(range(len(a.rows)), key=lambda i: cast("float", a.rows[i][name]))
        peak_b = max(range(len(b.rows)), key=lambda i: cast("float", b.rows[i][name]))
        if peak_a != peak_b:
            differences.append(f"{name}: first peak increment differs ({peak_a + 1} vs {peak_b + 1})")
    compared = 0
    for index, (row_a, row_b) in enumerate(zip(a.rows, b.rows, strict=True)):
        if any(a.source_tokens[index][label] != b.source_tokens[index][label] for label in ("Inc", "Time")):
            differences.append(f"Row {index + 1}: raw increment/time labels differ")
            continue
        for name in names:
            value_a = cast("float", row_a[name])
            value_b = cast("float", row_b[name])
            compared += 1
            allowance = max(policy.absolute, policy.relative * max(abs(value_a), abs(value_b), policy.near_zero_floor))
            if abs(value_a - value_b) > allowance:
                differences.append(f"Row {index + 1} {name}: {value_a} vs {value_b} (limit {allowance})")
    return tuple(differences), compared


def compare_cached(left_path: Path, right_path: Path, policy: Tolerance) -> Comparison:
    """Compare pinned same-profile cases, never launch either RORB executable."""
    try:
        left, left_errors = audit_manifest(left_path)
        right, right_errors = audit_manifest(right_path)
        if left_errors or right_errors:
            return Comparison("invalid_evidence", (*left_errors, *right_errors), policy.policy_id, 0)
        reason = _compatibility_issue(left, right)
        if reason is not None:
            return Comparison("not_comparable", (reason,), policy.policy_id, 0)
        a = _report(left_path.parent, left)
        b = _report(right_path.parent, right)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        return Comparison("invalid_evidence", (str(exc),), policy.policy_id, 0)
    if a.columns != b.columns:
        return Comparison("fail", ("Report columns differ",), policy.policy_id, 0)
    differences, compared = _hydrograph_differences(a, b, policy)
    return Comparison("fail" if differences else "pass", differences, policy.policy_id, compared)
