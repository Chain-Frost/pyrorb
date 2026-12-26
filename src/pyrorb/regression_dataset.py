"""Read-only, source-pinned regression dataset and candidate-output comparator.

No native executables, model dispatch, golden regeneration or private imports.
This contract is intentionally separate from the engine/result API in issue #74.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
import math
import platform
import re
import sys
import zlib
from collections import Counter
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from pathlib import Path, PurePosixPath
from typing import Any, cast

from . import _printed, regression_metrics, regression_scalar_adapter, rorb_documents, rorb_out
from ._output import write_new_file
from ._printed import half_print_unit, print_interval, report_number
from .engine_types import EngineOutcome
from .integration import parse_run_bytes
from .regression_metrics import ScalarField, SiteMetrics
from .regression_scalar_adapter import POLICY, bind_scalars, compare_scalars, stored_cmd_reporting_clock, stored_float
from .rorb_documents import RorbSource
from .rorb_model import RunModel, to_json
from .rorb_out import checked_canonical_report, inspect_output
from .rorb_readers.output_reader import CmdDiagnosticColumn, bind_cmd_diagnostic_columns
from .rorb_readers.reader_types import RorbDocument

FORMAT = "runoff-regression-register"
RESULT_FORMAT = "runoff-regression-results"
VERSION = 1
HASH = re.compile(r"[0-9a-f]{64}\Z")
CSV_COLUMNS = (
    "case_id",
    "classification",
    "model_print_id",
    "native_column_id",
    "sample_index",
    "raw_native_increment",
    "raw_native_time",
    "native_discharge_token",
    "python_discharge_m3_s",
)


class RegressionError(ValueError):
    """Malformed, unsafe or otherwise unusable regression evidence."""


class IncompleteEvidenceError(RegressionError):
    """Requested field or full horizon is genuinely unavailable."""


class UnsupportedEvidenceError(RegressionError):
    """Source profile lies outside this frozen comparison policy."""


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            message = f"duplicate JSON key: {key}"
            raise RegressionError(message)
        result[key] = value
    return result


def _nonfinite(token: str) -> None:
    message = f"invalid nonfinite JSON token: {token}"
    raise RegressionError(message)


def _json(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 4_000_000:
        message = f"oversized JSON: {path}"
        raise RegressionError(message)
    item = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)
    if not isinstance(item, dict):
        message = f"expected a JSON object: {path}"
        raise RegressionError(message)
    return cast("dict[str, Any]", item)


def _scalar(token: object) -> Decimal:
    if not isinstance(token, (str, int)) or isinstance(token, bool):
        message = f"invalid scalar token: {token!r}"
        raise RegressionError(message)
    try:
        return report_number(str(token))
    except ValueError as exc:
        message = f"invalid scalar token: {token!r}"
        raise RegressionError(message) from exc


def _path(root: Path, relative: object) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        message = f"unsafe relative locator: {relative!r}"
        raise RegressionError(message)
    value = PurePosixPath(relative)
    if value.is_absolute() or any(part in {".", ".."} for part in value.parts):
        message = f"unsafe relative locator: {relative!r}"
        raise RegressionError(message)
    origin = root.resolve(strict=True)
    output = origin.joinpath(*value.parts)
    if not output.is_file():
        message = f"missing original source file: {relative}"
        raise IncompleteEvidenceError(message)
    if output.is_symlink() or not output.resolve().is_relative_to(origin):
        message = f"unsafe original source file: {relative}"
        raise RegressionError(message)
    return output


def _hash(path: Path) -> tuple[int, str]:
    sha = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            sha.update(block)
    return path.stat().st_size, sha.hexdigest()


def _comparison_module_hashes(*, scalar_evaluation: bool) -> dict[str, str]:
    """Fingerprint the imported comparison modules, including scalar helpers when used."""
    fingerprints = {"regression_dataset.py": _hash(Path(__file__))[1]}
    modules = {"_printed.py": _printed}
    if scalar_evaluation:
        modules.update(
            {
                "regression_scalar_adapter.py": regression_scalar_adapter,
                "regression_metrics.py": regression_metrics,
                "rorb_documents.py": rorb_documents,
                "rorb_out.py": rorb_out,
            }
        )
    for filename, module in modules.items():
        location = getattr(module, "__file__", None)
        if not isinstance(location, str):
            message = f"Cannot authenticate loaded comparator module: {filename}"
            raise RegressionError(message)
        fingerprints[filename] = _hash(Path(location))[1]
    return fingerprints


def _verify(root: Path, locator: dict[str, Any]) -> Path:
    target = _path(root, locator["path"])
    sha = locator.get("sha256")
    if sha is not None:
        if not isinstance(sha, str) or HASH.fullmatch(sha) is None:
            message = f"invalid expected SHA-256: {locator['path']}"
            raise RegressionError(message)
        actual = _hash(target)
    else:
        raw = target.read_bytes()
        actual = (len(raw), hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest())
    expected = (locator["size_bytes"], sha if sha is not None else locator["git_blob_sha1"])
    if actual != expected:
        message = f"changed original bytes {locator['path']}: expected {expected}, got {actual}"
        raise RegressionError(message)
    return target


def _time_and_values(rows: list[list[str]], step: str | None) -> None:
    if not rows:
        message = "empty original reference horizon"
        raise RegressionError(message)
    dt = Fraction(_scalar(step)) if step is not None else None
    for i, row in enumerate(rows, start=1):
        if len(row) < 3 or _scalar(row[0]) != i:
            message = f"shifted, missing or reordered native increment {i}"
            raise RegressionError(message)
        time = _scalar(row[1])
        if i > 1 and time <= _scalar(rows[i - 2][1]):
            message = f"non-increasing original native time {i}"
            raise RegressionError(message)
        if dt is not None:
            low, high = print_interval(time)
            if not low <= i * dt <= high:
                message = f"original native clock differs from effective step at increment {i}"
                raise RegressionError(message)
        for token in row[2:]:
            _scalar(token)


def _checked_rows(raw_rows: object, column_count: int, expected_count: int) -> list[list[str]]:
    """Retain the original tokens while rejecting missing, extra or malformed ordinates."""
    if not isinstance(raw_rows, list):
        message = "invalid original reference rows"
        raise RegressionError(message)
    row_objects = cast("list[object]", raw_rows)
    if len(row_objects) != expected_count:
        message = "truncated or reordered original reference horizon"
        raise RegressionError(message)
    rows: list[list[str]] = []
    for raw_row in row_objects:
        if not isinstance(raw_row, list):
            message = "ragged original native report"
            raise RegressionError(message)
        cells = cast("list[object]", raw_row)
        if len(cells) != column_count or not all(isinstance(value, str) for value in cells):
            message = "ragged or non-token native report"
            raise RegressionError(message)
        rows.append(cast("list[str]", cells))
    return rows


def _reference(root: Path, case: dict[str, Any]) -> tuple[list[str], list[list[str]]]:
    if case.get("reference_format") == "native_report":
        return _native_reference(_verify(root, case["reference"]), case)
    document = _json(_verify(root, case["reference"]))
    raw_tables: object = document.get("tables")
    if not isinstance(raw_tables, list):
        message = "reference lacks exactly one complete identifiable table"
        raise RegressionError(message)
    table_objects = cast("list[object]", raw_tables)
    if len(table_objects) != 1:
        message = "reference lacks exactly one complete identifiable table"
        raise RegressionError(message)
    raw_table = table_objects[0]
    if not isinstance(raw_table, dict):
        message = "reference table is not an object"
        raise RegressionError(message)
    table = cast("dict[str, object]", raw_table)
    raw_columns, raw_rows = table.get("columns"), table.get("rows")
    if not isinstance(raw_columns, list):
        message = "missing or invalid output column list"
        raise RegressionError(message)
    column_objects = cast("list[object]", raw_columns)
    if (
        len(column_objects) < 3
        or column_objects[:2] != ["Inc", "Time"]
        or not all(isinstance(column, str) for column in column_objects)
    ):
        message = "missing, duplicate or reordered output columns"
        raise RegressionError(message)
    columns = cast("list[str]", column_objects)
    if len(set(columns)) != len(columns):
        message = "duplicate output columns"
        raise RegressionError(message)
    rows = _checked_rows(raw_rows, len(columns), case["clock"]["row_count"])
    mapped = [site["native_column_id"] for site in case["sites"]]
    if len(mapped) != len(set(mapped)) or set(mapped) != set(columns[2:]):
        message = "physical print site map is duplicate or does not exhaust actual output columns"
        raise RegressionError(message)
    _time_and_values(rows, case["clock"].get("timestep_hours"))
    return columns, rows


def _native_reference(path: Path, case: dict[str, Any]) -> tuple[list[str], list[list[str]]]:
    source = RorbSource.read(path)
    headers = [i for i, line in enumerate(source.lines) if re.fullmatch(r"\s*Inc\s+Time(?:\s+Hyd\d+)+\s*", line)]
    if len(headers) != 1:
        message = "Original native report requires one identifiable table"
        raise RegressionError(message)
    rows: list[list[str]] = []
    for line in source.lines[headers[0] + 1 :]:
        fields = line.split()
        if fields and fields[0].isdigit():
            rows.append(fields)
        elif rows:
            break
    if len(rows) < case["clock"]["row_count"]:
        message = "Original native report lacks the complete declared horizon"
        raise IncompleteEvidenceError(message)
    inspection = inspect_output(source)
    if inspection.hydrographs is None:
        message = "Original native report contains invalid hydrograph records"
        raise RegressionError(message)
    columns = ["Inc", "Time", *inspection.hydrographs.columns]
    mapped = [site["native_column_id"] for site in case["sites"]]
    if columns[2:] != mapped or len(mapped) != len(set(mapped)) or len(rows) != case["clock"]["row_count"]:
        message = "Original native output sites/order or horizon differs from the register"
        raise RegressionError(message)
    _time_and_values(rows, case["clock"].get("timestep_hours"))
    return columns, rows


def _verify_scalar_policy(register: dict[str, Any], root: Path, cases: list[dict[str, Any]]) -> None:
    """Authenticate the frozen reporting policy and source binding requirements."""
    for name in ("reporting_acceptance_file", "scalar_policy_file"):
        if name in register:
            _verify(root, register[name])
    if any("scalar_binding" in item for item in cases) and "scalar_policy_file" not in register:
        message = "Dataset scalar bindings require the authenticated frozen policy file"
        raise RegressionError(message)
    if (
        "scalar_policy_file" in register
        and register["scalar_policy_file"]["sha256"]
        != "a0be5aa27e61813b120a30aaa8527961365c88af81ea77e881585bf68703bd50"
    ):
        message = "Scalar policy bytes differ from the frozen approved contract"
        raise RegressionError(message)


def _load_register(path: Path) -> tuple[dict[str, Any], Path, dict[str, Any], str, str | None]:
    register = _json(path)
    if register.get("format") != FORMAT or register.get("schema_version") != VERSION:
        message = "unrecognised regression register format or version"
        raise RegressionError(message)
    raw_cases: object = register.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        message = "empty regression case population"
        raise RegressionError(message)
    cases: list[dict[str, Any]] = []
    for raw_case in cast("list[object]", raw_cases):
        if not isinstance(raw_case, dict):
            message = "regression case must be an object"
            raise RegressionError(message)
        entry = cast("dict[str, Any]", raw_case)
        if not isinstance(entry.get("case_id"), str) or not isinstance(entry.get("sets"), list):
            message = "regression case requires string case_id and named sets"
            raise RegressionError(message)
        cases.append(entry)
    identifiers = [entry["case_id"] for entry in cases]
    if len(identifiers) != len(set(identifiers)):
        message = "duplicate case IDs"
        raise RegressionError(message)
    register["cases"] = cases
    root = (path.parent / register["data_root"]).resolve(strict=True)
    file_index = register.get("file_index")
    index = _json(_verify(root, file_index)) if file_index is not None else {}
    policy_file = register.get("policy_file")
    policy_hash = _hash(_verify(path.parent, policy_file))[1] if policy_file is not None else None
    _verify_scalar_policy(register, path.parent, cases)
    return register, root, index, _hash(path)[1], policy_hash


def _series(path: Path | None, implementation: str | None, wheel: Path | None) -> tuple[dict[str, Any], dict[str, Any]]:
    if path is None:
        return {}, {}
    document = _json(path)
    if document.get("format") != "runoff-regression-candidate-series" or document.get("schema_version") != 1:
        message = "Unrecognised candidate stored-series format"
        raise RegressionError(message)
    if document["implementation_revision"] != implementation:
        message = "Stored-series implementation identity differs from requested revision"
        raise RegressionError(message)
    if document["mode"] == "source" and (wheel is not None or document.get("wheel_sha256") is not None):
        message = "Source-mode stored series cannot attest a candidate wheel identity"
        raise RegressionError(message)
    if document["mode"] == "wheel" and (wheel is None or document["wheel_sha256"] != _hash(wheel)[1]):
        message = "Stored-series wheel identity requires the matching --wheel artifact"
        raise RegressionError(message)
    cases = document["cases"]
    records = {item["case_id"]: item for item in cases}
    if len(records) != len(cases):
        message = "Duplicate candidate stored-series case IDs"
        raise RegressionError(message)
    return document, records


def _case_root(item: dict[str, Any], archive: Path, custody: Path | None) -> Path:
    if item.get("data_scope", "archive") == "archive":
        return archive
    if item["data_scope"] != "custody":
        message = "Unsupported case data scope"
        raise RegressionError(message)
    if custody is None:
        message = "Supplemental references require --custody-root pointing to the authenticated external dataset"
        raise FileNotFoundError(message)
    return custody


def _binding(item: dict[str, Any], root: Path, custody: Path | None) -> SiteMetrics | None:
    binding = item.get("scalar_binding")
    if binding is None:
        return None
    if any(item["reference"][key] != binding["report"][key] for key in ("path", "sha256", "size_bytes")):
        message = "Ordinate and scalar comparisons must use the same original report path, SHA-256 and size"
        raise RegressionError(message)
    if binding["policy_id"] != POLICY:
        message = "Unsupported scalar policy"
        raise UnsupportedEvidenceError(message)
    custody = root if binding.get("data_scope") == "archive" else custody
    if custody is None:
        message = "Typed inputs require --custody-root pointing to the authenticated external dataset"
        raise IncompleteEvidenceError(message)
    _verify(custody, binding["typed_input"])
    _verify(custody, binding["source_binding"])
    report = _verify(root, binding["report"])
    return bind_scalars(RorbSource.read(report), binding)


def _scalar_result(
    item: dict[str, Any],
    series: dict[str, Any],
    supplied: dict[tuple[str, str, int], dict[str, str]],
    site: SiteMetrics,
) -> dict[str, Any]:
    binding = item["scalar_binding"]
    if series["event_input_sha256"] != binding["typed_input"]["sha256"]:
        message = "Stored-series typed-input identity mismatch"
        raise RegressionError(message)
    if (series["h_hex"], series["dt_hex"]) != (binding["stored_h_hex"], binding["stored_dt_hex"]):
        message = "Stored candidate clock differs from authenticated input preparation"
        raise RegressionError(message)
    flows = series["q_hex"]
    if len(flows) != item["clock"]["row_count"]:
        message = "Complete candidate scalar horizon is unavailable"
        raise IncompleteEvidenceError(message)
    for index, token in enumerate(flows):
        actual = supplied[(item["case_id"], binding["native_column"], index)]
        if float(actual["python_discharge_m3_s"]).hex() != stored_float(token).hex():
            message = "Scalar and ordinate candidate representations differ"
            raise RegressionError(message)
    return compare_scalars(series, site)


def _verify_index(root: Path, index: dict[str, Any]) -> int:
    raw_listed: object = index.get("files", {})
    if not isinstance(raw_listed, dict):
        message = "corrupt original native FILE_INDEX"
        raise RegressionError(message)
    entries = cast("dict[object, object]", raw_listed)
    for name, raw_fingerprint in entries.items():
        if not isinstance(name, str) or not isinstance(raw_fingerprint, dict):
            message = "invalid file index entry"
            raise RegressionError(message)
        fingerprint = cast("dict[str, Any]", raw_fingerprint)
        _verify(root, {"path": name, **fingerprint})
    return len(entries)


def _cases(register: dict[str, Any], group: str, single: str | None) -> list[dict[str, Any]]:
    matches = [
        entry for entry in register["cases"] if (entry["case_id"] == single if single else group in entry["sets"])
    ]
    if not matches:
        message = f"no registered case(s) for {single or group}"
        raise RegressionError(message)
    return matches


def _predictions(path: Path) -> dict[tuple[str, str, int], dict[str, str]]:
    found: dict[tuple[str, str, int], dict[str, str]] = {}
    opener = gzip.open if path.suffix == ".gz" else Path.open
    try:
        with opener(path, mode="rt", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames is None or tuple(reader.fieldnames) != CSV_COLUMNS:
                message = "candidate CSV has omitted, additional or reordered columns"
                raise RegressionError(message)
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    message = "candidate CSV record has missing or unexpected fields"
                    raise RegressionError(message)
                key = (row["case_id"], row["native_column_id"], int(row["sample_index"]))
                if key in found:
                    message = f"duplicate ordinate in candidate CSV: {key}"
                    raise RegressionError(message)
                _scalar(row["python_discharge_m3_s"])
                found[key] = row
    except (EOFError, zlib.error) as exc:
        message = f"malformed compressed candidate CSV: {path}"
        raise RegressionError(message) from exc
    return found


def _candidate_computation_state(
    expected: set[tuple[str, str, int]],
    supplied: dict[tuple[str, str, int], dict[str, str]],
    *,
    authenticated_snapshot: bool = False,
) -> tuple[str, str]:
    """Retain candidate execution states independently of discharge comparisons."""
    states = {supplied[key]["classification"] for key in expected}
    if len(states) != 1:
        return "invalid", "inconsistent candidate computation states"
    state = next(iter(states))
    if state in {"invalid", "unsupported", "incomplete", "not_run"}:
        reported = "incomplete" if state == "not_run" else state
        return reported, f"candidate computation declared {state}; no eligible numerical acceptance"
    if state == "computed_unvalidated" and authenticated_snapshot:
        return "computed", "authenticated cached candidate snapshot"
    if state not in {"computed/pass", "computed/fail"}:
        return "invalid", f"unrecognised candidate computation state: {state}"
    return "computed", state


def _compare(
    case: dict[str, Any],
    columns: list[str],
    rows: list[list[str]],
    supplied: dict[tuple[str, str, int], dict[str, str]],
    engine: str,
    *,
    authenticated_snapshot: bool = False,
    candidate_site_ids: dict[str, str] | None = None,
) -> dict[str, Any]:
    expected = {(case["case_id"], point["native_column_id"], i) for point in case["sites"] for i in range(len(rows))}
    observed = {key for key in supplied if key[0] == case["case_id"]}
    additional = sorted(observed - expected)
    if additional:
        return {
            "classification": "invalid",
            "reason": f"unmapped extra candidate output: {additional[:3]}",
            "mismatches": [],
        }
    if expected - observed:
        return {
            "classification": "incomplete",
            "reason": f"{len(expected - observed)} expected ordinates unavailable",
            "mismatches": [],
        }
    disposition, state_reason = _candidate_computation_state(
        expected, supplied, authenticated_snapshot=authenticated_snapshot
    )
    if disposition != "computed":
        return {"classification": disposition, "reason": state_reason, "mismatches": []}
    differences: list[dict[str, str | int]] = []
    for point in case["sites"]:
        column = point["native_column_id"]
        position = columns.index(column)
        candidate_site = point["model_print_id"] if candidate_site_ids is None else candidate_site_ids[column]
        for i, row in enumerate(rows):
            actual = supplied[(case["case_id"], column, i)]
            tokens = (row[0], row[1], row[position])
            retained = (actual["raw_native_increment"], actual["raw_native_time"], actual["native_discharge_token"])
            if retained != tokens or actual["model_print_id"] != candidate_site:
                return {
                    "classification": "invalid",
                    "reason": f"original clock/value/site identity changed: {column}[{i}]",
                    "mismatches": [],
                }
            target, prediction = _scalar(row[position]), _scalar(actual["python_discharge_m3_s"])
            if case["reference_kind"] == "independent_analytic":
                # Analytic controls retain their separate absolute + relative budget.
                with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
                    allowance = Decimal("0.000001") + abs(target) * Decimal("0.000001")
                    outside = abs(prediction - target) > allowance
            elif engine == "python-cmd":
                low, high = print_interval(target)
                outside = not low <= prediction <= high
                allowance = half_print_unit(target)
            else:
                return {
                    "classification": "incomplete",
                    "reason": "independent engineering accuracy and balance budget unavailable for this native reference",
                    "mismatches": [],
                }
            if outside:
                with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
                    signed_error = str(prediction - target)
                differences.append(
                    {
                        "site": column,
                        "index": i,
                        "expected_token": row[position],
                        "observed": str(prediction),
                        "signed_error": signed_error,
                        "frozen_allowance": str(allowance),
                    }
                )
    declared_failure = state_reason == "computed/fail"
    return {
        "classification": "fail" if differences or declared_failure else "pass",
        "reason": "candidate declared computed/fail" if declared_failure else None,
        "checked_ordinates": len(expected),
        "mismatches": differences,
    }


def _dry_repeat_problem(root: Path, case: dict[str, Any], repeat_of: dict[str, Any]) -> dict[str, str] | None:
    """Permit only the authenticated, byte-identical dry repeat-control source pair."""
    if (repeat_of.get("case_id"), case.get("case_id")) != (
        "fig67-zero",
        "wheel-zero",
    ) or "repeat-control" not in case.get("sets", ()):
        return {"classification": "invalid", "reason": "Unqualified repeated reference execution"}
    for field in ("inputs", "engine_profile", "effective_inputs"):
        if not case.get(field) or case[field] != repeat_of.get(field):
            return {"classification": "invalid", "reason": f"Repeated reference {field} differs from executed source"}
    for source in repeat_of["inputs"]:
        _verify(root, source)
    return None


def _fresh_cmd_identity_problem(
    root: Path,
    case: dict[str, Any],
    outcome: EngineOutcome,
    point: dict[str, Any],
    repeat_of: dict[str, Any] | None,
) -> dict[str, str] | None:
    """Check actual execution identity independently before assigning original reference labels."""
    if repeat_of is not None:
        repeat_problem = _dry_repeat_problem(root, case, repeat_of)
        if repeat_problem is not None:
            return repeat_problem
    executed_case_id = case["case_id"] if repeat_of is None else repeat_of["case_id"]
    if outcome.project_id != executed_case_id or outcome.event_id != executed_case_id:
        return {"classification": "invalid", "reason": "Computed project/event does not match original case"}
    if outcome.effective_selection.numerical_profile != "cmd-6.44":
        return {"classification": "invalid", "reason": "Unexpected CMD numerical profile"}
    if outcome.requested_print_ids != (point["model_print_id"],):
        return {"classification": "invalid", "reason": "Computed requested print ID differs from original case"}
    if not outcome.control_order or outcome.control_order[-1] != 7 or outcome.control_order.count(7) != 1:
        return {"classification": "invalid", "reason": "Computed outlet does not have one terminal code-7 print"}
    if outcome.native_raw_increment_tokens or outcome.native_raw_time_tokens:
        return {
            "classification": "invalid",
            "reason": "Python-generated time cannot claim observed native clock tokens",
        }
    return None


def _fresh_cmd_elapsed_problem(
    case: dict[str, Any], outcome: EngineOutcome, original_rows: int
) -> dict[str, str] | None:
    """Verify computed elapsed i*h, never substituting original one-based Inc/Time."""
    actual_rows = len(outcome.physical_time_hours)
    if actual_rows != original_rows:
        return {
            "classification": "incomplete" if actual_rows < original_rows else "invalid",
            "reason": "Generated elapsed-time horizon differs from original reference horizon",
        }
    step_hours = _scalar(case["clock"]["timestep_hours"])
    if step_hours <= 0:
        return {"classification": "invalid", "reason": "Invalid original timestep for generated clock"}
    try:
        generated_step_hours = _scalar(outcome.effective_inputs.get("timestep_hours"))
    except RegressionError:
        return {"classification": "invalid", "reason": "Malformed computed source timestep"}
    if (
        generated_step_hours != step_hours
        or outcome.effective_inputs.get("calculation_increments") != original_rows - 1
    ):
        return {"classification": "invalid", "reason": "Computed source timestep/horizon metadata differs"}
    context = Context(prec=28, rounding=ROUND_HALF_EVEN)
    for index, value in enumerate(outcome.physical_time_hours):
        try:
            computed_time = _scalar(value)
        except RegressionError:
            return {"classification": "invalid", "reason": "Malformed generated elapsed-time value"}
        # Independently apply the fixed precision used for elapsed model labels.
        if computed_time != context.multiply(index, step_hours):
            return {"classification": "invalid", "reason": f"Generated elapsed time differs at sample {index}"}
    return None


def _fresh_cmd_reporting_metrics(root: Path, case: dict[str, Any], outcome: EngineOutcome) -> dict[str, Any]:
    """Compare newly computed Q and clock to original native scalars, never the cached snapshot."""
    binding: dict[str, Any] | None = case.get("scalar_binding")
    if binding is None:
        return {"classification": "incomplete", "reason": "Original native scalar binding is unavailable"}
    if binding.get("policy_id") != POLICY:
        return {"classification": "unsupported", "reason": "Unreviewed native scalar reporting policy"}
    try:
        actual_hours = _scalar(outcome.effective_inputs.get("timestep_hours"))
        if actual_hours <= 0:
            return {"classification": "invalid", "reason": "Nonpositive actual computed source timestep"}
        stored_hours, stored_seconds = stored_cmd_reporting_clock(actual_hours)
        if (stored_hours.hex(), stored_seconds.hex()) != (binding["stored_h_hex"], binding["stored_dt_hex"]):
            return {"classification": "incomplete", "reason": "Unqualified source-to-stored CMD time representation"}
        original_site = _binding(case, root, root)
        if original_site is None:
            return {"classification": "incomplete", "reason": "Original native scalar report is not bound"}
        actual = outcome.hydrographs[0].discharge_m3_s
        generated = {
            "q_hex": [value.hex() for value in actual],
            "h_hex": stored_hours.hex(),
            "dt_hex": stored_seconds.hex(),
        }
        fields = compare_scalars(generated, original_site)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        return {"classification": "invalid", "reason": str(exc)}
    verdicts = {field["verdict"] for field in fields.values()}
    aggregate = "fail" if "fail" in verdicts else "incomplete" if "incomplete" in verdicts else "pass"
    first = next(
        (
            {"field_path": f"fresh_reporting.{name}", "actual_exact": field["actual_exact"]}
            for name, field in fields.items()
            if field["verdict"] == "fail"
        ),
        None,
    )
    return {
        "classification": aggregate,
        "policy_id": POLICY,
        "candidate_source": "actual_public_python_cmd_outcome_not_snapshot",
        "stored_h_hex": stored_hours.hex(),
        "stored_dt_hex": stored_seconds.hex(),
        "original_native_physical_site_identity": case.get("observations", {}).get(
            "physical_site_identity", "unverified"
        ),
        "metrics": fields,
        "first_discrepancy": first,
    }


# Retained Figure 6.7 diagnostic case only. These are the published
# path-sanitised identities, not replacements for the original custody hashes.
_CODE11_INPUT_HASHES = {
    ".par": "06faeb01f8b6874ba86dbc6931f5a53a7b542f54df8b0d45019ab0c8642e54a9",
    ".catg": "07ebaf604e30b26833914293bf205b668480c7ba7596db1cb8ea7f936132f71f",
    ".stm": "4371d9e952d3ba6ea9cd7b226c2f2b19a9998bce4186aab83cf61de91a9ccc3b",
}
_CODE11_REPORT_SHA = "abf184be82df77a081799ebe1bfc68b4b37e1ba1eef069298c0203483796aa13"
_CODE11_KINDS = (
    "subarea_upstream_flow",
    "rainfall_excess_flow",
    "reach_downstream_flow",
    "reach_upstream_flow",
    "calculated_flow",
)
# Peak, elapsed peak time, inclusive reported volume. Each selector retains
# its actual line, character and within-group ordinal; no global flattening.
_CODE11_SCALAR_SELECTORS = (
    ((391, 27, 1), (392, 27, 1), (393, 23, 1)),
    ((391, 35, 2), (392, 36, 2), (393, 32, 2)),
    ((404, 26, 1), (405, 27, 1), (406, 23, 1)),
    ((404, 35, 2), (405, 36, 2), (406, 32, 2)),
    ((417, 26, 1), (418, 27, 1), (419, 23, 1)),
)
_CODE11_SCALAR_FAMILIES = (("Peak discharge", "m³/s", "m3/s"), ("Time to peak", "h", "h"), ("Volume", "m³", "m3"))


def _code11_source_model(root: Path, case: dict[str, Any], outcome: EngineOutcome) -> RunModel:
    """Authenticate the exact retained input triplet, not merely a case name or peak."""
    inputs = {Path(item["path"]).suffix: item for item in case["inputs"]}
    if (
        len(case["inputs"]) != len(_CODE11_INPUT_HASHES)
        or {suffix: item["sha256"] for suffix, item in inputs.items()} != _CODE11_INPUT_HASHES
        or case["reference"]["sha256"] != _CODE11_REPORT_SHA
    ):
        message = "Unqualified code-11 input or report identity"
        raise RegressionError(message)
    if (
        len(outcome.source_file_hashes) != len(_CODE11_INPUT_HASHES)
        or {Path(name).suffix: digest for name, digest in outcome.source_file_hashes} != _CODE11_INPUT_HASHES
    ):
        message = "Computed code-11 original source identities differ"
        raise RegressionError(message)
    model = parse_run_bytes(
        _verify(root, inputs[".par"]).read_bytes(),
        _verify(root, inputs[".catg"]).read_bytes(),
        _verify(root, inputs[".stm"]).read_bytes(),
    ).model
    if (
        outcome.model_sha256 != hashlib.sha256(to_json(model).encode("utf-8")).hexdigest()
        or outcome.control_order != tuple(step.code for step in model.catchment.controls)
        or not outcome.implementation_revision
    ):
        message = "Computed code-11 effective model, control order or implementation identity differs"
        raise RegressionError(message)
    return model


def _code11_candidate_series(
    model: RunModel, outcome: EngineOutcome, row_count: int
) -> dict[str, tuple[str, tuple[float, ...]]]:
    """Keep the four diagnostic roles separate from the sole ordinary code-7 print."""
    if len(outcome.diagnostic_flows) < 4 or not outcome.hydrographs:
        message = "Missing code-11 diagnostic or ordinary outlet series"
        raise IncompleteEvidenceError(message)
    first = model.catchment.controls[0]
    expected = (
        ("subarea_upstream_flow", first.subarea_id, None),
        ("rainfall_excess_flow", first.subarea_id, None),
        ("reach_downstream_flow", None, first.reach_id),
        ("reach_upstream_flow", None, first.reach_id),
    )
    actual = tuple((item.quantity_kind, item.subarea_id, item.reach_id) for item in outcome.diagnostic_flows)
    if (
        actual != expected
        or any(
            item.control_index_one_based != 1
            or item.series_id != f"code11:1:{item.quantity_kind}"
            or item.units != "m3/s"
            for item in outcome.diagnostic_flows
        )
        or len(outcome.hydrographs) != 1
    ):
        message = "Computed code-11 diagnostic role, source/reach identity or units differ"
        raise RegressionError(message)
    outlet = outcome.hydrographs[0]
    if (
        outlet.print_id != model.catchment.print_locations[0].identifier
        or outlet.native_column_id is not None
        or outlet.native_discharge_tokens is not None
        or outlet.units != "m3/s"
    ):
        message = "Computed outlet identity or native token claims differ"
        raise RegressionError(message)
    series = {
        f"Hyd{ordinal:03d}": (item.series_id, item.flow_m3_s)
        for ordinal, item in enumerate(outcome.diagnostic_flows, start=1)
    }
    series["Hyd005"] = (outlet.print_id, outlet.discharge_m3_s)
    if any(len(values) != row_count for _, values in series.values()):
        message = "Full code-11 diagnostic horizon not computed"
        raise IncompleteEvidenceError(message)
    if any(not math.isfinite(value) or value < 0 for _, values in series.values() for value in values):
        message = "Computed code-11 flow contains nonfinite or negative values"
        raise RegressionError(message)
    return series


def _code11_scalar_sites(document: RorbDocument, columns: tuple[CmdDiagnosticColumn, ...]) -> tuple[SiteMetrics, ...]:
    """Select exact canonical scalar records for the retained report's three groups."""
    section = document.section("reported_scalars")
    rows = {(int(str(row["line"])), int(str(row["character"])), int(str(row["ordinal"]))): row for row in section.rows}
    if not section.valid or len(rows) != 15 or len(section.rows) != 15:
        message = "Incomplete or ambiguous code-11 scalar groups"
        raise IncompleteEvidenceError(message)
    sites: list[SiteMetrics] = []
    for column, selectors in zip(columns, _CODE11_SCALAR_SELECTORS, strict=True):
        fields: list[ScalarField] = []
        for selector, family in zip(selectors, _CODE11_SCALAR_FAMILIES, strict=True):
            row = rows.get(selector)
            if row is None or row["family"] != family[0] or row["unit"] != family[1]:
                message = "Code-11 scalar selector, family or unit differs"
                raise RegressionError(message)
            fields.append(ScalarField(str(row["token"]), *selector, family[2]))
        sites.append(SiteMetrics(column.column, column.description, fields[0], fields[1], fields[2]))
    return tuple(sites)


def _flow_trapezoid(values: tuple[Fraction, ...], seconds: Fraction) -> str:
    """A separately derived flow integral, never an assertion of physical conservation."""
    return str(seconds * (sum(values, start=Fraction()) - (values[0] + values[-1]) / 2))


def _code11_reporting(
    case: dict[str, Any],
    sites: tuple[SiteMetrics, ...],
    rows: list[list[str]],
    series: dict[str, tuple[str, tuple[float, ...]]],
) -> dict[str, Any]:
    source_hours = _scalar(case["clock"]["timestep_hours"])
    hours, seconds = stored_cmd_reporting_clock(source_hours)
    physical_seconds = Fraction(source_hours) * 3600
    per_column: dict[str, Any] = {}
    verdicts: set[str] = set()
    for position, site in enumerate(sites, start=2):
        _, values = series[site.column]
        generated = {"q_hex": [value.hex() for value in values], "h_hex": hours.hex(), "dt_hex": seconds.hex()}
        metrics = compare_scalars(generated, site)
        verdicts.update(field["verdict"] for field in metrics.values())
        printed = tuple(Fraction(_scalar(row[position])) for row in rows)
        per_column[site.column] = {
            "metrics": metrics,
            "model_elapsed_trapezoidal_flow_integral_m3": _flow_trapezoid(
                tuple(map(Fraction, values)), physical_seconds
            ),
            "native_printed_trapezoidal_flow_integral_m3": _flow_trapezoid(printed, physical_seconds),
        }
    return {
        "classification": "fail" if "fail" in verdicts else "incomplete" if "incomplete" in verdicts else "pass",
        "policy_id": POLICY,
        "stored_h_hex": hours.hex(),
        "stored_dt_hex": seconds.hex(),
        "per_column": per_column,
        "policy_application": "diagnostic_only_outside_frozen_terminal_population",
        "scope": "source-bound diagnostic scalar observations, not verified physical site or volume conservation",
    }


def _compare_fresh_code11_case(
    root: Path, case: dict[str, Any], outcome: EngineOutcome, columns: list[str], rows: list[list[str]]
) -> dict[str, Any]:
    """Apply the existing printed-interval comparator to the exact retained diagnostic case."""
    try:
        model = _code11_source_model(root, case, outcome)
        point = {"model_print_id": model.catchment.print_locations[0].identifier}
        problem = _fresh_cmd_identity_problem(root, case, outcome, point, None) or _fresh_cmd_elapsed_problem(
            case, outcome, len(rows)
        )
        if problem is not None:
            return problem
        series = _code11_candidate_series(model, outcome, len(rows))
        document = checked_canonical_report(RorbSource.read(_verify(root, case["reference"])))
        bindings = bind_cmd_diagnostic_columns(document)
        if (
            tuple(item.column for item in bindings) != tuple(series)
            or tuple(item.quantity_kind for item in bindings) != _CODE11_KINDS
            or tuple(item.description for item in bindings) != tuple(site["source_label"] for site in case["sites"])
            or any(site["model_print_id"] is not None for site in case["sites"])
        ):
            message = "Retained code-11 report or register diagnostic binding differs"
            raise RegressionError(message)
        sites = _code11_scalar_sites(document, bindings)
    except IncompleteEvidenceError as exc:
        return {"classification": "incomplete", "reason": str(exc)}
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        return {"classification": "invalid", "reason": str(exc)}
    supplied = {
        (case["case_id"], column, index): {
            "case_id": case["case_id"],
            "classification": "computed/pass",
            "model_print_id": identifier,
            "native_column_id": column,
            "sample_index": str(index),
            "raw_native_increment": row[0],
            "raw_native_time": row[1],
            "native_discharge_token": row[position],
            "python_discharge_m3_s": repr(value),
        }
        for position, (column, (identifier, values)) in enumerate(series.items(), start=2)
        for index, (row, value) in enumerate(zip(rows, values, strict=True))
    }
    # The historical model_print_id CSV field is an internal comparator
    # identity slot here; the register's unverified physical IDs stay unchanged.
    result = _compare(
        case,
        columns,
        rows,
        supplied,
        "python-cmd",
        candidate_site_ids={column: item[0] for column, item in series.items()},
    )
    result["fresh_reporting"] = _code11_reporting(case, sites, rows, series)
    result["candidate_site_ids"] = {column: item[0] for column, item in series.items()}
    result["generated_time_axis"] = "verified_model_elapsed_i_times_original_timestep"
    result["native_physical_site_identity"] = case["observations"]["physical_site_identity"]
    result["comparison_scope"] = "retained_code11_report_local_roles_not_verified_physical_sites"
    return result


def compare_fresh_cmd_case(
    root: Path, case: dict[str, Any], outcome: EngineOutcome, *, repeat_of: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Compare a freshly executed public CMD event with immutable printed evidence.

    The optional repeat binding is restricted to the exact registered dry pair,
    with independent source checks and the actual outcome's project/event identity.

    A result of "pass" means only that ordinates satisfy the case's frozen printed
    interval policy. It neither changes the engine's computed_unvalidated status
    nor establishes physical or general native numerical acceptance.
    """
    if outcome.effective_selection.engine != "python-cmd" or outcome.status != "computed_unvalidated":
        message = "Only a freshly computed public python-cmd event is eligible for this diagnostic"
        raise RegressionError(message)
    for source in case["files"]:
        _verify(root, source)
    columns, rows = _reference(root, case)
    if case["case_id"] == "fig67-code11":
        if repeat_of is not None:
            return {"classification": "invalid", "reason": "Code-11 requires its own execution"}
        return _compare_fresh_code11_case(root, case, outcome, columns, rows)
    if len(case["sites"]) != 1 or len(outcome.hydrographs) != 1 or len(columns) != 3:
        return {"classification": "incomplete", "reason": "One physical outlet print is required"}
    point = case["sites"][0]
    native_column = point["native_column_id"]
    printed = outcome.hydrographs[0]
    if printed.print_id != point["model_print_id"] or columns[2] != native_column:
        return {"classification": "invalid", "reason": "Source-to-native print-site mapping differs"}
    if len(rows) != len(printed.discharge_m3_s):
        return {"classification": "incomplete", "reason": "Full native horizon not computed"}
    identity_problem = _fresh_cmd_identity_problem(root, case, outcome, point, repeat_of)
    if identity_problem is not None:
        return identity_problem
    elapsed_problem = _fresh_cmd_elapsed_problem(case, outcome, len(rows))
    if elapsed_problem is not None:
        return elapsed_problem
    supplied = {
        (case["case_id"], native_column, index): {
            "case_id": case["case_id"],
            "classification": "computed/pass",
            "model_print_id": point["model_print_id"],
            "native_column_id": native_column,
            "sample_index": str(index),
            "raw_native_increment": row[0],
            "raw_native_time": row[1],
            "native_discharge_token": row[2],
            "python_discharge_m3_s": repr(value),
        }
        for index, (row, value) in enumerate(zip(rows, printed.discharge_m3_s, strict=True))
    }
    result = _compare(case, columns, rows, supplied, "python-cmd")
    result["fresh_reporting"] = _fresh_cmd_reporting_metrics(root, case, outcome)
    result["generated_time_axis"] = "verified_model_elapsed_i_times_original_timestep"
    result["native_physical_site_identity"] = case.get("observations", {}).get("physical_site_identity", "unverified")
    result["execution_case_id"] = outcome.project_id
    result["execution_reused"] = repeat_of is not None
    return result


def _run(
    path: Path,
    *,
    group: str,
    case_id: str | None,
    csv_path: Path | None,
    engine: str,
    full_index: bool,
    implementation: str | None,
    wheel: Path | None,
    custody: Path | None = None,
    series_path: Path | None = None,
    snapshot: bool = False,
) -> tuple[dict[str, Any], bool]:
    register, root, index, register_sha, policy_sha = _load_register(path)
    if snapshot:
        csv_path, series_path, implementation = _snapshot(
            register, root, (csv_path, series_path, implementation, wheel)
        )
    selected = _cases(register, group, case_id)
    checked = _verify_index(root, index) if full_index else 0
    candidates = _predictions(csv_path) if csv_path is not None else {}
    series_document, stored = _series(series_path, implementation, wheel)
    _verify_series_profile(register, series_document)
    _declared_candidates(register, stored, candidates)
    if csv_path is not None and not implementation:
        message = "candidate comparison requires exact --implementation revision"
        raise RegressionError(message)
    if implementation is not None and re.fullmatch(r"[0-9a-f]{40}", implementation) is None:
        message = "implementation revision must be a complete 40-character Git SHA"
        raise RegressionError(message)
    results: list[dict[str, Any]] = []
    for item in selected:
        case: dict[str, Any] = {
            "case_id": item["case_id"],
            "sets": item["sets"],
            "policy_id": item.get("expectations", {}).get(engine, {}).get("policy_id", register["policies"][engine]),
            "reference_kind": item.get("reference_kind"),
        }
        try:
            case_root = _case_root(item, root, custody)
            for source in item["files"]:
                _verify(case_root, source)
            if item["coverage"] != "selected":
                case.update(classification="incomplete", reason=item["reason"], mismatches=[])
            else:
                columns, rows = _reference(case_root, item)
                site = _binding(item, case_root, custody)
                if csv_path is not None:
                    case.update(_compare(item, columns, rows, candidates, engine, authenticated_snapshot=snapshot))
                else:
                    case.update(
                        classification="verified",
                        reason="original evidence only; candidate not executed",
                        mismatches=[],
                    )
                case["reference_rows"], case["reference_sites"] = len(rows), len(columns) - 2
                _attach_metrics(
                    case, item, stored.get(item["case_id"]), candidates, site, engine, enabled=series_path is not None
                )
        except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            status = _evidence_status(exc)
            if case.get("classification") == "fail":
                _record_scalar_unavailable(case, status, str(exc))
            else:
                case.update(classification=status, reason=str(exc), mismatches=[])
        results.append(case)
    counts = Counter(case["classification"] for case in results)
    complete = all(case["classification"] == ("pass" if csv_path is not None else "verified") for case in results)
    spec = importlib.util.find_spec("pyrorb")
    comparator_hashes = _comparison_module_hashes(scalar_evaluation=series_path is not None)
    outcome = {
        "format": RESULT_FORMAT,
        "schema_version": VERSION,
        "dataset_id": register["dataset_id"],
        "register_sha256": register_sha,
        "policy_sha256": policy_sha,
        "scalar_policy_sha256": register.get("scalar_policy_file", {}).get("sha256"),
        "policy_id": register["policies"][engine],
        "engine_id": engine,
        "implementation_revision": implementation,
        "implementation_revision_verified": False,
        "wheel_sha256": _hash(wheel)[1] if wheel is not None else None,
        "wheel_import_match_verified": False,
        "comparison_module_sha256": comparator_hashes["regression_dataset.py"],
        "comparison_modules_sha256": comparator_hashes,
        "run_kind": "cached_candidate_snapshot"
        if snapshot
        else ("candidate_comparison" if csv_path is not None else "reference_preflight"),
        "candidate_execution": "not_run; retained version-pinned snapshot" if snapshot else "external_or_not_run",
        "actual_package_import_origin": spec.origin if spec is not None else None,
        "candidate_csv_sha256": _hash(csv_path)[1] if csv_path is not None else None,
        "candidate_series_sha256": _hash(series_path)[1] if series_path is not None else None,
        "candidate_series_provenance": {k: v for k, v in series_document.items() if k != "cases"},
        "python": sys.version,
        "platform": platform.platform(),
        "case_count": len(selected),
        "index_files_verified": checked,
        "counts": dict(counts),
        "complete": complete,
        "cases": results,
    }
    return outcome, complete


def _declared_candidates(
    register: dict[str, Any], stored: dict[str, Any], candidates: dict[tuple[str, str, int], dict[str, str]]
) -> None:
    """Reject candidate identities outside the declared population."""
    all_case_ids = {entry["case_id"] for entry in register["cases"]}
    if set(stored) - all_case_ids:
        message = "Stored-series includes undeclared case IDs"
        raise RegressionError(message)
    if {key[0] for key in candidates} - all_case_ids:
        message = "candidate CSV includes undeclared case IDs"
        raise RegressionError(message)


def _snapshot(register: dict[str, Any], root: Path, supplied: tuple[object, ...]) -> tuple[Path, Path, str]:
    """Authenticate a retained candidate without claiming a fresh solver execution."""
    if any(value is not None for value in supplied):
        message = "--snapshot cannot mix external CSV, series, implementation or candidate wheel identities"
        raise RegressionError(message)
    snapshot = register["candidate_snapshot"]
    return _verify(root, snapshot["csv"]), _verify(root, snapshot["series"]), snapshot["implementation_revision"]


def _evidence_status(error: Exception) -> str:
    if isinstance(error, (FileNotFoundError, IncompleteEvidenceError)):
        return "incomplete"
    return "unsupported" if isinstance(error, UnsupportedEvidenceError) else "invalid"


def _verify_series_profile(register: dict[str, Any], series: dict[str, Any]) -> None:
    if not series:
        return
    profiles = register.get("qualified_candidates", {})
    profile = profiles.get(series["implementation_revision"])
    if profile is None:
        message = "Candidate implementation has no authenticated dataset profile"
        raise UnsupportedEvidenceError(message)
    if series["mode"] not in {"source", "wheel"} or series["module_sha256"] != profile["module_sha256"]:
        message = "Candidate module identities or mode differ from the authenticated profile"
        raise RegressionError(message)
    if series["mode"] == "wheel" and series["wheel_sha256"] != profile["wheel_sha256"]:
        message = "Candidate wheel differs from the qualified profile"
        raise RegressionError(message)


def _attach_metrics(
    result: dict[str, Any],
    item: dict[str, Any],
    series: dict[str, Any] | None,
    supplied: dict[tuple[str, str, int], dict[str, str]],
    site: SiteMetrics | None,
    engine: str,
    *,
    enabled: bool,
) -> None:
    if not enabled:
        return
    if result["classification"] == "incomplete":
        if series is not None and series.get("status") in {"invalid", "unsupported"}:
            status = series["status"]
            _record_scalar_unavailable(result, status, str(series.get("reason", status)))
        return
    if result["classification"] not in {"pass", "fail"}:
        return
    if series is None or site is None:
        _record_scalar_unavailable(result, "incomplete", "Original scalar binding or actual stored series unavailable")
        return
    if engine != "python-cmd":
        _record_scalar_unavailable(result, "unsupported", "Native scalar policy is not an engineering-engine policy")
        return
    if series.get("status", "computed") != "computed":
        status = series["status"]
        if status not in {"unsupported", "incomplete", "invalid"}:
            _record_scalar_unavailable(result, "invalid", "Unsupported candidate status")
        else:
            _record_scalar_unavailable(result, status, str(series.get("reason", status)))
        return
    fields = _scalar_result(item, series, supplied, site)
    _record_metrics(result, fields)


def _record_scalar_unavailable(result: dict[str, Any], classification: str, reason: str) -> None:
    """Retain any demonstrated ordinate failure when scalar evidence cannot be used."""
    result["scalar_evidence"] = {"classification": classification, "reason": reason}
    if result["classification"] in {"pass", "incomplete"}:
        result.update(classification=classification, reason=reason)


def _record_metrics(result: dict[str, Any], fields: dict[str, Any]) -> None:
    result["metrics"] = fields
    for name, field in fields.items():
        if field["verdict"] == "fail":
            result["mismatches"].append(
                {
                    "field_path": f"metrics.{name}",
                    "actual_exact": field["actual_exact"],
                    "original_reference": field["reference"],
                }
            )
    verdicts = {field["verdict"] for field in fields.values()}
    if "fail" in verdicts:
        result.update(classification="fail", reason="Native scalar discrepancy")
    elif "incomplete" in verdicts and result["classification"] == "pass":
        result.update(classification="incomplete", reason="Some scalar metrics remain incomplete")


def main(argv: list[str] | None = None) -> int:
    """Run source-only preflight or compare externally calculated outputs; no RORB process."""
    parser = argparse.ArgumentParser(description="Read-only offline regression dataset verification.")
    parser.add_argument("command", choices=("preflight", "compare", "diagnose"))
    parser.add_argument("register", type=Path)
    parser.add_argument("--set", default="cmd-selected")
    parser.add_argument("--case")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--engine", choices=("python", "python-cmd"), default="python-cmd")
    parser.add_argument("--implementation")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--full-index", action="store_true")
    parser.add_argument("--custody-root", type=Path)
    parser.add_argument("--series", type=Path)
    parser.add_argument("--snapshot", action="store_true", help="Compare the authenticated retained candidate snapshot")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command != "preflight" and args.csv is None and not args.snapshot:
            message = "compare/diagnose requires --csv with independently computed candidate ordinates"
            raise RegressionError(message)
        if args.command == "diagnose" and args.case is None:
            message = "diagnose requires one --case"
            raise RegressionError(message)
        result, complete = _run(
            args.register,
            group=args.set,
            case_id=args.case,
            csv_path=args.csv,
            engine=args.engine,
            full_index=args.full_index,
            implementation=args.implementation,
            wheel=args.wheel,
            custody=args.custody_root,
            series_path=args.series,
            snapshot=args.snapshot,
        )
        text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output is not None:
            write_new_file(args.output, text)
        print(
            json.dumps(
                {
                    name: result[name]
                    for name in ("dataset_id", "case_count", "counts", "index_files_verified", "complete")
                }
            )
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"regression error: {exc}", file=sys.stderr)
        return 2
    return 0 if complete else 1


if __name__ == "__main__":
    sys.exit(main())
