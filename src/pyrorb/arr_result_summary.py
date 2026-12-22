"""Read-only, evidence-gated summaries of persisted ARR deterministic results.

This module never routes events or chooses a native representative. Its
observed-peak ranking is diagnostic, not a RORBwin representative rule.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import fmean, median
from typing import Any, Literal, Never, cast

from .arr_design_batch import RECIFD_EFFECTIVE_FORMAT, RECIFD_METHOD_PROFILE
from .arr_import import BASELINES
from .arr_selection import temporal_pattern_label
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_batch import physical_trapezoidal_volume_m3
from .rorbwin_preburst import POLICY as RORBWIN_PREBURST_POLICY

REPORT_FORMAT = "python-runoff-routing-arr2019-result-summary"
RECIFD_REPORT_FORMAT = "python-runoff-routing-arr2026-result-summary"
EFFECTIVE_FORMAT = "python-runoff-routing-arr2019-effective-events"
ROUTED_FORMAT = "python-runoff-routing-event-results"
REPORT_VERSION = 1
MAX_FILE_BYTES = 128 * 1024 * 1024
NATIVE_PROFILE_UNVERIFIED = "rorbwin-6.52/deterministic-design/report-reference-unqualified"


class ResultSummaryError(ValueError):
    """Invalid or incompatible persisted outcome population."""


def _fail(message: str) -> Never:
    raise ResultSummaryError(message)


def _object(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(f"{label} must be an object")
    return cast("dict[str, Any]", value)


def _array(value: object, label: str) -> list[Any]:
    if not isinstance(value, list):
        _fail(f"{label} must be an array")
    return cast("list[Any]", value)


def _int(value: object, label: str) -> int:
    if type(value) is not int:
        _fail(f"{label} must be a JSON integer")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{label} must be nonempty text")
    return value


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        _fail(f"{label} must be a finite number")
    return float(value)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            _fail(f"Duplicate JSON field: {name}")
        result[name] = value
    return result


def _constant(value: str) -> Never:
    _fail(f"Nonstandard JSON constant: {value}")


def _read_json(path: Path) -> dict[str, Any]:
    if path.stat().st_size > MAX_FILE_BYTES:
        _fail(f"Oversized results file: {path}")
    data = path.read_bytes()
    if not data or len(data) > MAX_FILE_BYTES:
        _fail(f"Empty or changed results file: {path}")
    try:
        parsed: object = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, ValueError, TypeError) as exc:
        message = f"Invalid JSON in {path}: {exc}"
        raise ResultSummaryError(message) from exc
    return _object(parsed, str(path))


def _format_check(effective: Mapping[str, Any], routed: Mapping[str, Any]) -> None:
    effective_format = effective.get("format")
    if effective_format not in (EFFECTIVE_FORMAT, RECIFD_EFFECTIVE_FORMAT):
        _fail("Unrecognised effective results contract")
    for payload, name, expected in (
        (effective, "effective", effective_format),
        (routed, "routed", ROUTED_FORMAT),
    ):
        if payload.get("format") != expected or type(payload.get("schema_version")) is not int:
            _fail(f"Unrecognised {name} results contract")
        if payload["schema_version"] != REPORT_VERSION:
            _fail(f"Unsupported {name} results version")
    methods = (
        (RECIFD_METHOD_PROFILE,)
        if effective_format == RECIFD_EFFECTIVE_FORMAT
        else (
            "arr2019-bom-published-arf-burst-only-v1",
            "arr2019-bom-published-arf-stm-2dp-burst-only-v1",
            "arr2019-bom-published-arf-complete-storm-v1",
            RORBWIN_PREBURST_POLICY,
        )
    )
    if effective.get("method_profile") not in methods:
        _fail("Unrecognised generated-rainfall method profile")


def _recifd_digest(value: object) -> str:
    token = _text(value, "RecIFD source SHA-256")
    if len(token) != 64 or any(char not in "0123456789abcdef" for char in token):
        _fail("Invalid RecIFD source SHA-256")
    return token


def _recifd_source_admission(effective: Mapping[str, Any], selection: Mapping[str, Any]) -> dict[str, Any]:
    """Require the producer's explicit admission, not just a recognised format."""
    sources = _object(effective.get("source_files"), "RecIFD source files")
    ifd = _object(sources.get("recifd"), "RecIFD source")
    patterns = _object(sources.get("temporal_patterns"), "RecIFD pattern source")
    admission = _object(selection.get("recifd_source_admission"), "RecIFD source admission")
    name = _text(admission.get("dataset_name"), "RecIFD dataset name")
    baseline = BASELINES.get(name)
    expected_source = {
        "source_system": "ARR Data Hub",
        "datahub_version": "2026v1",
        "source_layer": "RecIFD",
        "dataset_name": name,
        "baseline": baseline,
        "duration_unit": "min",
        "probability_unit": "AEP_PERCENT",
        "units": "mm",
        "climate_policy": "AS_EXPORTED_NO_FURTHER_UPLIFT",
        "depth_basis": "point_depth_as_exported_mm",
        "arf_policy": "published_book2_once",
    }
    if baseline is None or admission.get("baseline") != baseline:
        _fail("RecIFD baseline admission is inconsistent")
    if any(ifd.get(key) != value for key, value in expected_source.items()):
        _fail("RecIFD source metadata differs from the declared admission")
    if _recifd_digest(ifd.get("sha256")) != admission.get("ifd_source_sha256") or _recifd_digest(
        patterns.get("sha256")
    ) != admission.get("tp_source_sha256"):
        _fail("RecIFD admitted source hashes differ from the source records")
    references = (
        ifd.get("point_depth_applicability_reference"),
        admission.get("tp_cell_reference"),
        admission.get("loss_applicability_reference"),
    )
    if any(not isinstance(value, str) or not value.strip() for value in references):
        _fail("RecIFD applicability references are missing")
    if (
        selection.get("loss_profile") != "project_il_cl"
        or admission.get("loss_basis") != "adopted_burst_no_preburst"
        or admission.get("hydrological_qualification") != "caller_declared_not_assessed"
    ):
        _fail("RecIFD loss admission or qualification is inconsistent")
    _validate_recifd_pattern_context(selection, patterns, admission)
    return admission


def _validate_recifd_pattern_context(
    selection: Mapping[str, Any], patterns: Mapping[str, Any], admission: Mapping[str, Any]
) -> None:
    kind = selection.get("pattern_kind")
    if kind not in ("point", "areal") or patterns.get("kind") != kind:
        _fail("RecIFD pattern source kind differs from selection")
    if not {"tp_area_bin", "tp_aep_band"} <= admission.keys():
        _fail("RecIFD explicit pattern-cell metadata is missing")
    area = admission["tp_area_bin"]
    band = admission["tp_aep_band"]
    if kind == "point" and (area is not None or not isinstance(band, str) or not band):
        _fail("RecIFD point pattern cell requires frequency band and no area bin")
    if kind == "areal" and (not isinstance(area, str) or not area):
        _fail("RecIFD areal pattern cell requires an explicit area bin")
    if band is not None and band not in ("frequent", "intermediate", "rare", "very rare"):
        _fail("Unrecognised RecIFD pattern-cell frequency band")
    _text(selection.get("tp_region"), "RecIFD temporal region")


def _recifd_cell_probability(value: object) -> str:
    token = _text(value, "RecIFD admitted AEP percentage")
    try:
        probability = Decimal(token)
    except InvalidOperation as exc:
        message = "Invalid RecIFD admitted AEP percentage"
        raise ResultSummaryError(message) from exc
    if not probability.is_finite() or not 0 < probability <= 100 or token != str(probability):
        _fail("Invalid RecIFD admitted AEP percentage")
    return token


def _validate_recifd_cell(
    cells: list[dict[str, Any]], admission: Mapping[str, Any], selection: Mapping[str, Any]
) -> None:
    ids = [
        _text(value, "RecIFD admitted EventID")
        for value in _array(admission.get("declared_source_order_event_ids"), "RecIFD admitted cohort")
    ]
    if len(ids) != 10 or len(set(ids)) != 10:
        _fail("RecIFD admission requires ten distinct source-order EventIDs")
    if len(cells) != 1:
        _fail("RecIFD reporting requires exactly one admitted duration/AEP cell")
    cell = cells[0]
    aep = _recifd_cell_probability(admission.get("aep_percent"))
    if _int(cell.get("expected_count"), "RecIFD expected count") != 10 or cell.get("aep_label") != f"{aep}% AEP":
        _fail("RecIFD cell probability or expected population differs from admission")
    if cell.get("status") == "input_error":
        if cell.get("ready_count") != 0 or cell.get("original_tp_ids") not in ([], ids):
            _fail("RecIFD failed cell is inconsistent with the declared admission")
        return
    expected_cell = {
        "status": "ready",
        "original_tp_ids": ids,
        "aep_percent": aep,
        "source_kind": selection.get("pattern_kind"),
        "area_bin": admission["tp_area_bin"],
        "frequency_band": admission["tp_aep_band"],
        "selection_policy": "ARR2026_EXPLICIT_SOURCE_CELL_V1",
    }
    if any(key not in cell or cell[key] != value for key, value in expected_cell.items()):
        _fail("RecIFD selected cell differs from the declared source-order admission")


def _validate_recifd_members(
    effective: Mapping[str, Any], selection: Mapping[str, Any], admission: Mapping[str, Any]
) -> None:
    """Bind ready member source identities; general validator binds outcomes and clocks."""
    expected = {
        "ifd_source_sha256": admission["ifd_source_sha256"],
        "ifd_dataset_name": admission["dataset_name"],
        "ifd_baseline": admission["baseline"],
        "tp_source_sha256": admission["tp_source_sha256"],
        "pattern_kind": selection["pattern_kind"],
        "tp_region": selection["tp_region"],
        "tp_area_bin": admission["tp_area_bin"],
        "tp_aep_band": admission["tp_aep_band"],
        "aep_percent": admission["aep_percent"],
        "source_units": "mm",
        "rainfall_preparation": "published_decimal",
        "preburst_bins": 0,
        "effective_losses": None,
    }
    for raw in _array(effective.get("members"), "RecIFD members"):
        member = _object(raw, "RecIFD member")
        if member.get("event_id") is None:
            continue
        if any(key not in member or member[key] != value for key, value in expected.items()):
            _fail("RecIFD ready member source identity or preparation differs from admission")
        loss = _object(member.get("loss"), "RecIFD member loss")
        if loss.get("loss_basis") != "adopted_burst" or loss.get("preburst_applied_depth_mm") != "0":
            _fail("RecIFD ready member loss basis differs from admission")


def _validate_recifd_report(
    effective: Mapping[str, Any], selection: Mapping[str, Any], cells: list[dict[str, Any]]
) -> dict[str, Any]:
    """Internal consistency only; the reporter does not authenticate source files."""
    admission = _recifd_source_admission(effective, selection)
    _validate_recifd_cell(cells, admission, selection)
    _validate_recifd_members(effective, selection, admission)
    return admission


def _source_candidates(cell: Mapping[str, Any]) -> list[dict[str, object]]:
    names = _array(cell.get("unqualified_source_candidate_ids", []), "unqualified source IDs")
    orders = _array(cell.get("unqualified_source_candidate_orders", []), "unqualified source orders")
    if len(names) != len(orders):
        _fail("Source candidate ID/order lists disagree")
    return [
        {"original_tp_event_id": _text(name, "candidate EventID"), "source_order": _int(order, "source order")}
        for name, order in zip(names, orders, strict=True)
    ]


def _volume_map(routed: Mapping[str, Any]) -> dict[tuple[str, str], float | None]:
    found: dict[tuple[str, str], float | None] = {}
    for raw in _array(routed.get("volumes"), "routed.volumes"):
        row = _object(raw, "volume row")
        key = (_text(row.get("event_id"), "volume event ID"), _text(row.get("print_id"), "volume site ID"))
        if key in found:
            _fail(f"Repeated physical volume identity: {key}")
        value = row.get("physical_trapezoidal_volume_m3")
        found[key] = None if value is None else _finite(value, "physical volume")
    return found


def _horizon_audit(
    outcome: Mapping[str, Any], observed_samples: int, observed_times: int
) -> tuple[dict[str, Any], float | None]:
    """Get the declared N+1 population and validated timestep without inventing defaults."""
    settings = _object(outcome.get("effective_inputs"), "effective_inputs")
    increments = settings.get("calculation_increments")
    timestep_token = settings.get("timestep_hours")
    declared_count = increments + 1 if type(increments) is int and increments >= 1 else None
    audit = {
        "observed_sample_count": observed_samples,
        "observed_time_count": observed_times,
        "declared_sample_count": declared_count,
        "declared_timestep_hours": timestep_token if isinstance(timestep_token, str) else None,
    }
    if declared_count is None or not isinstance(timestep_token, str):
        return audit, None
    try:
        timestep = float(timestep_token)
    except ValueError:
        return audit, None
    if not math.isfinite(timestep) or timestep <= 0:
        return audit, None
    return audit, timestep


def _clock_matches_declared(times: list[Any], timestep: float) -> bool:
    """Only zero-origin, full-horizon elapsed clocks match the #136 Python result contract."""
    if not all(isinstance(item, str) for item in times):
        return False
    try:
        clock = [float(item) for item in times]
    except ValueError:
        return False
    if any(not math.isfinite(time) for time in clock):
        return False
    if len(clock) < 2 or any(b <= a for a, b in pairwise(clock)):
        return False
    return all(math.isclose(time, index * timestep, rel_tol=1e-10, abs_tol=1e-9) for index, time in enumerate(clock))


def _matches_preparation(
    member: Mapping[str, Any], selection: Mapping[str, Any], samples: int, timestep: float
) -> bool:
    """Cross-check routed elapsed hours against the prepared rainfall and dry tail in integer seconds."""
    step = _int(member.get("timestep_min"), "timestep_min")
    duration = _int(member.get("duration_min"), "duration_min")
    prefix = _int(member.get("preburst_bins"), "preburst_bins")
    burst = _int(member.get("burst_start_seconds"), "burst_start_seconds")
    rain_end = _int(member.get("rainfall_end_seconds"), "rainfall_end_seconds")
    end = _int(member.get("calculation_end_seconds"), "calculation_end_seconds")
    tail = 60 * _int(selection.get("dry_tail_min"), "dry_tail_min")
    horizon = selection.get("calculation_horizon_min")
    expected_end = rain_end + tail if horizon is None else 60 * _int(horizon, "calculation_horizon_min")
    edges = _array(member.get("time_edges_seconds"), "time_edges_seconds")
    bins = _array(member.get("prepared_gross_increments_mm"), "prepared_gross_increments_mm")
    storm = _object(member.get("effective_storm"), "effective_storm")
    if member.get("preparation_profile") == FLOAT64_PREPARATION:
        forcing = _array(storm.get("rainfall_mm"), "storm rainfall")
        if _int(storm.get("timestep_min"), "storm timestep") != step:
            return False
    else:
        forcing = _array(storm.get("percentages"), "storm percentages")
        if (
            _int(storm.get("start_increment"), "storm start") != 0
            or _int(storm.get("preburst_bins", 0), "storm preburst bins") != prefix
            or float(_text(storm.get("timestep_hours"), "storm timestep")) != timestep
        ):
            return False
    step_seconds = 60 * step
    return (
        step > 0
        and duration > 0
        and prefix >= 0
        and burst == prefix * step_seconds
        and rain_end == burst + duration * 60 == len(bins) * step_seconds
        and len(forcing) == len(bins)
        and len(edges) == len(bins) + 1
        and all(type(edge) is int and edge == i * step_seconds for i, edge in enumerate(edges))
        and 0 <= tail <= end - rain_end
        and end == expected_end == (samples - 1) * step_seconds
        and _int(storm.get("calculation_increments"), "storm calculation increments") == samples - 1
        and math.isclose(timestep * 60, step, rel_tol=1e-10)
    )


def _metric(
    member: Mapping[str, Any],
    selection: Mapping[str, Any],
    outcome: Mapping[str, Any],
    graph: Mapping[str, Any],
    volume: float | None,
) -> dict[str, Any]:
    """Accept only full declared-horizon series; retain audit counts for partial outcomes."""
    values = _array(graph.get("discharge_m3_s"), "discharge")
    times = _array(outcome.get("physical_time_hours"), "physical times")
    audit, timestep = _horizon_audit(outcome, len(values), len(times))
    if timestep is None:
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "invalid_declared_horizon"}
    if len(values) != audit["declared_sample_count"] or len(times) != audit["declared_sample_count"]:
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "declared_horizon_mismatch"}
    if volume is None:
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "missing_physical_volume"}
    if not _clock_matches_declared(times, timestep):
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "declared_time_grid_mismatch"}
    if not _matches_preparation(member, selection, len(times), timestep):
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "prepared_horizon_mismatch"}
    if graph.get("units") != "m3/s":
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "unsupported_discharge_units"}

    discharge = tuple(_finite(item, "discharge ordinate") for item in values)
    # The batch writer uses this same integral over the round-tripped clock and ordinates.
    if volume < 0 or min(discharge) < 0 or physical_trapezoidal_volume_m3(tuple(times), discharge) != volume:
        return {**audit, "metric_status": "incomplete_output", "metric_reason": "invalid_physical_volume"}
    peak = max(discharge)
    peak_indices = [index for index, item in enumerate(discharge) if item == peak]
    clock = json.dumps(times, ensure_ascii=False, separators=(",", ":"))
    return {
        **audit,
        "metric_status": "complete",
        "peak_m3_s": peak,
        "peak_sample_indices": peak_indices,
        "peak_time_hours": [times[i] for i in peak_indices],
        "sample_count": len(discharge),
        "time_start_hours": times[0],
        "time_end_hours": times[-1],
        "time_grid_sha256": sha256(clock.encode("utf-8")).hexdigest(),
        "timestep_hours": audit["declared_timestep_hours"],
        "physical_trapezoidal_volume_m3": volume,
        "native_inclusive_reported_volume_m3": None,
    }


def _members_by_cell(
    effective: Mapping[str, Any], cells: list[dict[str, Any]]
) -> dict[tuple[int, str], list[dict[str, Any]]]:
    result: dict[tuple[int, str], list[dict[str, Any]]] = {
        (_int(cell.get("duration_min"), "cell.duration_min"), _text(cell.get("aep_label"), "cell.aep_label")): []
        for cell in cells
    }
    for raw in _array(effective.get("members"), "effective.members"):
        member = _object(raw, "member")
        key = (
            _int(member.get("duration_min"), "member.duration_min"),
            _text(member.get("aep_label"), "member.aep_label"),
        )
        if key not in result:
            _fail(f"Member outside declared duration/AEP cells: {key}")
        result[key].append(member)
    return result


def _outcome_index(
    effective: Mapping[str, Any], routed: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], tuple[str, ...]]:
    selection = _object(effective.get("selection"), "effective.selection")
    project = _object(_object(effective.get("source_files"), "source files").get("project"), "project source")
    indexed: dict[str, dict[str, Any]] = {}
    sites: tuple[str, ...] | None = None
    for raw in _array(routed.get("outcomes"), "routed.outcomes"):
        outcome = _object(raw, "outcome")
        identifier = _text(outcome.get("event_id"), "routed event ID")
        if identifier in indexed:
            _fail(f"Duplicate routed event: {identifier}")
        selected = _object(outcome.get("effective_selection"), "effective selection")
        if (selected.get("engine"), selected.get("numerical_profile")) != (
            selection.get("engine"),
            selection.get("numerical_profile"),
        ):
            _fail(f"Mixed engine or numerical method for {identifier}")
        if outcome.get("project_sha256") != project.get("sha256"):
            _fail(f"Mixed project/source SHA-256 for {identifier}")
        requested = tuple(_text(item, "print site ID") for item in _array(outcome.get("requested_print_ids"), "sites"))
        if len(requested) != len(set(requested)) or (sites is not None and requested != sites):
            _fail("Mixed or duplicated physical print-site populations")
        graphs = _array(outcome.get("hydrographs"), "hydrographs")
        if any(_object(graph, "hydrograph").get("print_id") not in requested for graph in graphs):
            _fail(f"Routed hydrograph has undeclared physical print site: {identifier}")
        sites = requested
        indexed[identifier] = outcome
    if _int(routed.get("requested_event_count"), "requested_event_count") != len(indexed):
        _fail("Routed population count does not match the retained outcomes")
    return indexed, sites or ()


def _member_row(
    member: Mapping[str, Any],
    selection: Mapping[str, Any],
    site: str | None,
    outcome: Mapping[str, Any] | None,
    volumes: Mapping[tuple[str, str], float | None],
) -> dict[str, Any]:
    identifier = member.get("event_id")
    order = member.get("ensemble_order")
    label = temporal_pattern_label(_int(order, "ensemble order")) if order is not None else None
    if "tp_label" in member and member["tp_label"] != label:
        _fail("Temporal-pattern label does not match preserved ensemble order")
    status = outcome.get("status") if outcome is not None else member.get("status")
    row: dict[str, Any] = {
        "event_id": identifier,
        "original_tp_event_id": member.get("original_tp_id"),
        "source_order": member.get("source_order"),
        "ensemble_order": order,
        "tp_label": label,
        "pattern_kind": member.get("pattern_kind"),
        "tp_region": member.get("tp_region"),
        "tp_aep_band": member.get("tp_aep_band"),
        "tp_area_bin": member.get("tp_area_bin"),
        "tp_source_sha256": member.get("tp_source_sha256"),
        "native_ordinal": None,  # Not established by #136 or an admitted #142 report.
        "site_id": site,
        "routing_status": status,
        "input_status": member.get("status"),
        "execution_error_code": member.get("execution_error_code"),
        "metric_status": "not_computed",
        "diagnostics": outcome.get("diagnostics") if outcome is not None else None,
    }
    if outcome is None or site is None or status != "computed_unvalidated":
        return row
    graphs = [
        _object(raw, "hydrograph")
        for raw in _array(outcome.get("hydrographs"), "hydrographs")
        if _object(raw, "hydrograph").get("print_id") == site
    ]
    if len(graphs) != 1:
        row["metric_status"] = "incomplete_output"
        return row
    graph = graphs[0]
    row["site_label"] = graph.get("label")
    row["native_column_id"] = graph.get("native_column_id")
    row.update(_metric(member, selection, outcome, graph, volumes.get((_text(identifier, "event ID"), site))))
    return row


def _rank_observed(rows: list[dict[str, Any]]) -> list[dict[str, object]]:
    """Competition ranks of observed peaks only; ties never select an event."""
    valid = [row for row in rows if row["metric_status"] == "complete"]
    sorted_rows = sorted(valid, key=lambda row: -_finite(row["peak_m3_s"], "peak"))
    ranks: list[dict[str, object]] = []
    for ordinal, row in enumerate(sorted_rows, start=1):
        peak = _finite(row["peak_m3_s"], "peak")
        rank = ranks[-1]["rank"] if ranks and ranks[-1]["peak_m3_s"] == peak else ordinal
        ranks.append(
            {
                "rank": rank,
                "peak_m3_s": peak,
                "event_id": row["event_id"],
                "original_tp_event_id": row["original_tp_event_id"],
                "source_order": row["source_order"],
                "ensemble_order": row["ensemble_order"],
                "tp_label": row["tp_label"],
                "native_ordinal": None,
            }
        )
    return ranks


def _site_summary(
    cell: Mapping[str, Any], site: str | None, rows: list[dict[str, Any]], expected: int
) -> dict[str, Any]:
    complete = [row for row in rows if row["metric_status"] == "complete"]
    peaks = [_finite(row["peak_m3_s"], "peak") for row in complete]
    signatures = {(row["time_grid_sha256"], row["timestep_hours"], row.get("site_label")) for row in complete}
    accepted_members = [row for row in rows if isinstance(row["event_id"], str)]
    eligible = (
        cell.get("status") == "ready"
        and site is not None
        and len(accepted_members) == expected
        and len(complete) == expected
        and len(signatures) == 1
    )
    # Do not pool peaks from incompatible physical time grids or site labels.
    comparable = len(signatures) <= 1
    ranking = _rank_observed(rows) if comparable else []
    ties = [
        {"rank": rank, "event_ids": [item["event_id"] for item in ranking if item["rank"] == rank]}
        for rank in dict.fromkeys(item["rank"] for item in ranking)
        if sum(item["rank"] == rank for item in ranking) > 1
    ]
    return {
        "duration_min": cell["duration_min"],
        "aep_label": cell["aep_label"],
        "aep_percent": cell.get("aep_percent"),
        "site_id": site,
        "expected_member_count": expected,
        "prepared_member_count": len(accepted_members),
        "completed_member_count": len(complete),
        "failed_or_incomplete_member_count": len(accepted_members) - len(complete),
        "not_prepared_member_count": expected - len(accepted_members),
        "source_candidate_count": len(cell.get("unqualified_source_candidate_ids", [])),
        "horizon_and_site_comparable": len(signatures) == 1 and bool(complete),
        "time_grid_sha256": complete[0]["time_grid_sha256"] if comparable and complete else None,
        "complete_comparable_population": eligible,
        "observed_peak_min_m3_s": min(peaks) if comparable and peaks else None,
        "observed_peak_median_m3_s": median(peaks) if comparable and peaks else None,
        "observed_peak_mean_m3_s": fmean(peaks) if comparable and peaks else None,
        "observed_peak_max_m3_s": max(peaks) if comparable and peaks else None,
        "diagnostic_peak_ranking": ranking,
        "diagnostic_tie_groups": ties,
        "members": rows,
        "unqualified_source_candidates": _source_candidates(cell),
        "representative_selection": {
            "candidate_native_profile": NATIVE_PROFILE_UNVERIFIED,
            "statistic": "peak_m3_s_observed_diagnostic_only",
            "population_complete": eligible,
            "rule_status": "unverified",
            "reported_by_native": None,
            "calculated_by_package": None,
            "selection_reason": "No qualified #142 native reported-reference binding and distinguishing rule evidence",
        },
    }


@dataclass(frozen=True, slots=True)
class DeterministicSummary:
    """Derived aggregate; original full hydrographs remain in the input results file."""

    data: dict[str, Any]

    def to_json(self) -> str:
        return json.dumps(self.data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"

    def to_csv(self) -> str:
        columns = (
            "duration_min",
            "aep_label",
            "site_id",
            "event_id",
            "original_tp_event_id",
            "source_order",
            "ensemble_order",
            "tp_label",
            "pattern_kind",
            "tp_region",
            "tp_aep_band",
            "tp_area_bin",
            "tp_source_sha256",
            "native_ordinal",
            "input_status",
            "routing_status",
            "metric_status",
            "metric_reason",
            "declared_sample_count",
            "observed_sample_count",
            "observed_time_count",
            "declared_timestep_hours",
            "peak_m3_s",
            "peak_time_hours",
            "physical_trapezoidal_volume_m3",
            "diagnostic_peak_rank",
            "selection_status",
        )
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(columns)
        for cell in _array(self.data["cell_sites"], "cell_sites"):
            ranks = {item["event_id"]: item["rank"] for item in cell["diagnostic_peak_ranking"]}
            for member in cell["members"]:
                fields = {
                    **member,
                    "duration_min": cell["duration_min"],
                    "aep_label": cell["aep_label"],
                    "diagnostic_peak_rank": ranks.get(member["event_id"]),
                    "selection_status": "unverified",
                }
                if fields.get("peak_time_hours") is not None:
                    fields["peak_time_hours"] = json.dumps(fields["peak_time_hours"], separators=(",", ":"))
                writer.writerow([fields.get(key) for key in columns])
            for candidate in cell["unqualified_source_candidates"]:
                # Candidates are visible, but are not accepted ensemble members.
                fields = {
                    "duration_min": cell["duration_min"],
                    "aep_label": cell["aep_label"],
                    "site_id": cell["site_id"],
                    "original_tp_event_id": candidate["original_tp_event_id"],
                    "source_order": candidate["source_order"],
                    "input_status": "unqualified_source_candidate",
                    "routing_status": "not_dispatched",
                    "metric_status": "not_computed",
                    "selection_status": "unverified",
                }
                writer.writerow([fields.get(key) for key in columns])
        return output.getvalue()

    def to_text(self) -> str:
        lines = [
            (
                "ARR2026 explicit RecIFD outcome summaries (observed software metrics)"
                if self.data["format"] == RECIFD_REPORT_FORMAT
                else "ARR2019 deterministic outcome summaries (observed software metrics)"
            ),
            f"Engine: {self.data['engine']}/{self.data['numerical_profile']}",
            f"Prepared events: {self.data['prepared_population']}/{self.data['expected_population']}",
            f"Software population complete: {self.data['software_population_complete']}",
            f"Physical print sites: {self.data['physical_print_sites']}",
            "Generated-input qualification: not_assessed; routed native qualification: not_assessed",
            "Native representative and critical-duration selection: UNVERIFIED (no event/duration selected)",
        ]
        lines.extend(
            f"{cell['duration_min']} min / {cell['aep_label']} / {cell['site_id'] or 'SITE UNKNOWN'}: "
            f"complete {cell['completed_member_count']}/{cell['expected_member_count']}; "
            f"observed peak min/median/max (m3/s): "
            f"{cell['observed_peak_min_m3_s']}/{cell['observed_peak_median_m3_s']}/"
            f"{cell['observed_peak_max_m3_s']}; comparable={cell['complete_comparable_population']}"
            for cell in self.data["cell_sites"]
        )
        for cell in self.data["cell_sites"]:
            lines.extend(
                f"  {cell['duration_min']} min / {cell['aep_label']} / {cell['site_id']} / "
                f"{member['tp_label']} (ARR event {member['original_tp_event_id']}; {member['event_id']}): "
                f"{member['metric_status']}; peak={member.get('peak_m3_s')} m3/s"
                for member in cell["members"]
                if member["tp_label"] is not None
            )
        for record in self.data.get("engineering_selection", []):
            lines.append(
                f"Engineering selection {record['aep_label']} / {record['site_id']}: "
                f"{record['status']}; durations={record['critical_durations_min']}; "
                f"statistic={record['statistic']}; representative={record['representative_policy']}; "
                f"ranking={record['critical_ranking']}; critical ranking peak={record['critical_ranking_peak_m3_s']}; "
                f"adopted TP={record['adopted_tp_label']}; event ID={record['adopted_event_id']}"
            )
            lines.extend(
                f"  {row['duration_min']} min: statistic peak={row['statistic_peak_m3_s']}; "
                f"representative peak={row['representative_peak_m3_s']}; "
                f"ranking peak={row['critical_ranking_peak_m3_s']} m3/s"
                for row in record["duration_populations"]
            )
        return "\n".join(lines) + "\n"


def _validate_ready_members(
    cell: Mapping[str, Any],
    selected: list[dict[str, Any]],
    selection: Mapping[str, Any],
    key: tuple[int, str],
) -> None:
    """Reject missing or re-ordered eligible members and mixed design-loss policies."""
    if cell.get("status") != "ready":
        return
    if len(selected) != _int(cell["expected_count"], "expected count"):
        _fail(f"Ready cell has a missing temporal pattern: {key}")
    orders = [_int(row.get("ensemble_order"), "ensemble order") for row in selected]
    if orders != list(range(1, len(orders) + 1)):
        _fail(f"Ensemble ordinal is not preserved for {key}")
    event_ids = [_text(row.get("original_tp_id"), "original source EventID") for row in selected]
    if len(set(event_ids)) != len(event_ids) or cell.get("original_tp_ids", event_ids) != event_ids:
        _fail(f"Original source EventIDs do not match the selected ensemble for {key}")
    source_orders = [_int(row.get("source_order"), "original source order") for row in selected]
    if any(order < 1 for order in source_orders) or any(left >= right for left, right in pairwise(source_orders)):
        _fail(f"Original source order is not preserved for {key}")
    for row in selected:
        loss = _object(row.get("loss"), "effective loss selection")
        if loss.get("method") != selection.get("loss_profile"):
            _fail(f"Mixed design-loss method for {key}")


def _validate_preparation_identity(
    selection: Mapping[str, Any], member: Mapping[str, Any], outcome: Mapping[str, Any]
) -> None:
    if selection.get("preparation_profile") != FLOAT64_PREPARATION:
        inputs = _object(outcome.get("effective_inputs"), "routed effective inputs")
        if (
            selection.get("preparation_profile") not in (None, "decimal-28/1")
            or member.get("preparation_profile") is not None
            or inputs.get("preparation_profile") is not None
        ):
            _fail("Unrecognised or mixed direct preparation identity")
        return
    inputs = _object(outcome.get("effective_inputs"), "routed effective inputs")
    if (
        selection.get("engine") != "python"
        or selection.get("representation_policy") != DIRECT_RAINFALL_REPRESENTATION
        or member.get("preparation_profile") != FLOAT64_PREPARATION
        or member.get("representation_policy") != DIRECT_RAINFALL_REPRESENTATION
        or inputs.get("preparation_profile") != FLOAT64_PREPARATION
        or inputs.get("representation_policy") != DIRECT_RAINFALL_REPRESENTATION
        or inputs.get("preparation_source_sha256") != member.get("preparation_source_sha256")
    ):
        _fail("Mixed direct engineering preparation or source identity")


def _validate_population(
    effective: Mapping[str, Any],
    routed: Mapping[str, Any],
    cells: list[dict[str, Any]],
    selection: Mapping[str, Any],
) -> tuple[dict[tuple[int, str], list[dict[str, Any]]], dict[str, dict[str, Any]], tuple[str, ...]]:
    """Bind exactly the generated event ledger to all existing routed outcomes."""
    members = _members_by_cell(effective, cells)
    outcomes, sites = _outcome_index(effective, routed)
    seen: set[str] = set()
    for cell in cells:
        key = (_int(cell["duration_min"], "duration"), _text(cell["aep_label"], "AEP"))
        selected = [row for row in members[key] if isinstance(row.get("event_id"), str)]
        if len(selected) != _int(cell.get("ready_count"), "cell.ready_count"):
            _fail(f"Prepared event count inconsistent for {key}")
        _validate_ready_members(cell, selected, selection, key)
        for row in selected:
            event_id = _text(row.get("event_id"), "member.event_id")
            if event_id in seen or event_id not in outcomes:
                _fail(f"Missing or duplicated routed member: {event_id}")
            seen.add(event_id)
            outcome = outcomes[event_id]
            if row.get("execution_status") != outcome.get("status"):
                _fail(f"Execution status mismatch for {event_id}")
            if row.get("effective_model_sha256") != outcome.get("model_sha256"):
                _fail(f"Effective model SHA-256 mismatch for {event_id}")
            _validate_preparation_identity(selection, row, outcome)
    if set(outcomes) != seen or len(seen) != _int(effective.get("prepared_population"), "prepared_population"):
        _fail("Persisted routing population is not the generated design population")
    if sum(_int(cell.get("expected_count"), "expected count") for cell in cells) != _int(
        effective.get("expected_population"), "expected_population"
    ):
        _fail("Expected population is inconsistent with its per-cell denominators")
    return members, outcomes, sites


def _all_durations_comparable(population: list[dict[str, Any]]) -> bool:
    """Require every duration to have a complete eligible ensemble and a known common grid."""
    if not population:
        return False
    if any(not row["complete_comparable_population"] or row["time_grid_sha256"] is None for row in population):
        return False
    return len({row["time_grid_sha256"] for row in population}) == 1


def _critical_duration_records(
    aeps: list[Any], sites: tuple[str, ...], summaries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Retain all duration candidates; forbid unevidenced native duration selection."""
    critical: list[dict[str, Any]] = []
    for aep in aeps:
        for site in sites or (None,):
            population = [row for row in summaries if row["aep_label"] == aep and row["site_id"] == site]
            critical.append(
                {
                    "aep_label": aep,
                    "site_id": site,
                    "considered_durations_min": [row["duration_min"] for row in population],
                    "complete_comparable_within_each_duration": all(
                        row["complete_comparable_population"] for row in population
                    ),
                    "comparable_across_durations": _all_durations_comparable(population),
                    "duration_aggregation_rule": None,
                    "selected_duration_min": None,
                    "selection_status": "unverified",
                    "reason": "No qualified native duration-aggregation/representative rule or common-horizon policy",
                }
            )
    return critical


class PeakStatistic(StrEnum):
    """Scalar statistic of the ten simulated member peaks."""

    MEAN = "mean"
    MEDIAN = "median"
    MEDIAN_LOWER = "median_lower"
    MEDIAN_UPPER = "median_upper"


class RepresentativePolicy(StrEnum):
    """Policy for mapping an ensemble to an observed member peak."""

    NONE = "none"
    NEAREST_LOWER = "nearest_lower"
    NEAREST_UPPER = "nearest_upper"
    AT_OR_BELOW = "at_or_below"
    AT_OR_ABOVE = "at_or_above"
    LOWER_MIDDLE = "lower_middle"
    UPPER_MIDDLE = "upper_middle"


class CriticalRanking(StrEnum):
    """Duration score used for engineering critical-duration ranking."""

    STATISTIC = "statistic"
    REPRESENTATIVE = "representative"


EngineeringStatistic = PeakStatistic | Literal["mean", "median", "median_lower", "median_upper"]
EngineeringRepresentative = (
    RepresentativePolicy
    | Literal["none", "nearest_lower", "nearest_upper", "at_or_below", "at_or_above", "lower_middle", "upper_middle"]
)
EngineeringCriticalRanking = CriticalRanking | Literal["statistic", "representative"]


@dataclass(frozen=True, slots=True)
class _EngineeringPolicy:
    statistic: EngineeringStatistic
    representative: EngineeringRepresentative
    critical_ranking: EngineeringCriticalRanking

    def __post_init__(self) -> None:
        if self.statistic not in tuple(PeakStatistic):
            _fail("Unknown engineering statistic")
        if self.representative not in tuple(RepresentativePolicy):
            _fail("Unknown engineering representative policy")
        if self.critical_ranking not in tuple(CriticalRanking):
            _fail("Unknown critical-duration ranking policy")
        if self.critical_ranking == "representative" and self.representative == "none":
            _fail("Critical-duration ranking by representative requires a representative policy other than none")

    @property
    def ranking_field(self) -> str:
        return "statistic_peak_m3_s" if self.critical_ranking == "statistic" else "representative_peak_m3_s"


def _representative_peak(
    peaks: list[float], statistic: float, representative: EngineeringRepresentative
) -> float | None:
    """Choose a peak value, leaving ties between events at that peak unresolved."""
    if representative == "none":
        return None
    if representative == "lower_middle":
        return peaks[5]
    if representative == "upper_middle":
        return peaks[4]
    lower = next((peak for peak in peaks if peak <= statistic), None)
    upper = next((peak for peak in reversed(peaks) if peak >= statistic), None)
    if representative == "at_or_below":
        return lower
    if representative == "at_or_above":
        return upper
    if upper is None or upper == lower:
        return lower
    if lower is None:
        return upper
    # Compare to the rounded midpoint directly, so that a median at that
    # midpoint does not acquire an accidental preference from subtraction.
    midpoint = median((lower, upper))
    if statistic == midpoint:
        return lower if representative == "nearest_lower" else upper
    return lower if statistic < midpoint else upper


def _engineering_duration(cell: Mapping[str, Any], policy: _EngineeringPolicy) -> dict[str, Any]:
    """Describe the selected statistic and representative for a qualified duration."""
    record: dict[str, Any] = {
        "duration_min": cell["duration_min"],
        "expected_member_count": cell["expected_member_count"],
        "completed_member_count": cell["completed_member_count"],
        "median_peak_m3_s": None,
        "lower_middle": [],
        "upper_middle": [],
        "statistic_peak_m3_s": None,
        "representative_peak_m3_s": None,
        "representative_candidates": [],
        "critical_ranking_peak_m3_s": None,
    }
    if not cell["complete_comparable_population"] or cell["expected_member_count"] != 10:
        return record
    ranked = _array(cell["diagnostic_peak_ranking"], "diagnostic peak ranking")
    peaks = [_finite(row["peak_m3_s"], "duration member peak") for row in ranked]
    # Ranking is descending: the fifth is the upper middle, sixth the lower.
    upper, lower = peaks[4:6]
    middle = median((lower, upper))
    statistics = {"median": middle, "median_lower": lower, "median_upper": upper}
    statistic = (
        min(peaks[0], max(peaks[-1], _finite(cell["observed_peak_mean_m3_s"], "duration mean")))
        if policy.statistic == "mean"
        else statistics[policy.statistic]
    )
    representative = _representative_peak(peaks, statistic, policy.representative)
    record.update(
        median_peak_m3_s=middle,
        lower_middle=[row for row in ranked if row["peak_m3_s"] == lower],
        upper_middle=[row for row in ranked if row["peak_m3_s"] == upper],
        statistic_peak_m3_s=statistic,
        representative_peak_m3_s=representative,
        representative_candidates=[row for row in ranked if row["peak_m3_s"] == representative],
    )
    record["critical_ranking_peak_m3_s"] = record[policy.ranking_field]
    return record


def _common_engineering_horizon(cells: list[dict[str, Any]]) -> bool:
    """Compare elapsed horizons for scalar peaks, not the underlying time grids."""
    if not cells or any(not cell["complete_comparable_population"] for cell in cells):
        return False
    # Within each eligible cell all complete members already have the same
    # validated clock, timestep and sample count. Compare their declared ends.
    horizons = [
        (member["declared_sample_count"] - 1) * float(member["declared_timestep_hours"])
        for cell in cells
        for member in cell["members"]
        if member["metric_status"] == "complete"
    ]
    shortest = min(horizons)
    longest = max(horizons)
    required = max(cell["duration_min"] for cell in cells) / 60
    return math.isclose(shortest, longest, rel_tol=1e-10, abs_tol=1e-9) and (
        shortest >= required or math.isclose(shortest, required, rel_tol=1e-10, abs_tol=1e-9)
    )


def _engineering_record(
    critical: Mapping[str, Any], cells: list[dict[str, Any]], policy: _EngineeringPolicy
) -> dict[str, Any]:
    durations = [_engineering_duration(cell, policy) for cell in cells]
    clock = "grid" if critical["comparable_across_durations"] else "horizon"
    ranking_rule = policy.statistic if policy.critical_ranking == "statistic" else "representative"
    median_ranking = ranking_rule == "median"
    record: dict[str, Any] = {
        "aep_label": critical["aep_label"],
        "site_id": critical["site_id"],
        "rule": f"maximum_complete_common_{clock}_ten_member_{ranking_rule}_peak",
        "statistic": str(policy.statistic),
        "representative_policy": str(policy.representative),
        "critical_ranking": str(policy.critical_ranking),
        "native_selection_status": "unverified",
        "duration_populations": durations,
        "status": "ineligible_population",
        "critical_durations_min": [],
        "critical_median_peak_m3_s": None,
        "critical_ranking_peak_m3_s": None,
        "adopted_event_id": None,
        "adopted_tp_label": None,
    }
    site_labels = {member.get("site_label") for cell in cells for member in cell["members"]}
    if (
        len(site_labels) != 1
        or any(row["critical_ranking_peak_m3_s"] is None for row in durations)
        or not _common_engineering_horizon(cells)
    ):
        return record
    maximum = max(_finite(row["critical_ranking_peak_m3_s"], "duration ranking peak") for row in durations)
    winners = [row for row in durations if row["critical_ranking_peak_m3_s"] == maximum]
    record["critical_ranking_peak_m3_s"] = maximum
    if median_ranking:
        record["critical_median_peak_m3_s"] = maximum
    if maximum <= 0:
        record["status"] = "no_positive_median" if median_ranking else "no_positive_ranking_peak"
        return record
    record["critical_durations_min"] = [row["duration_min"] for row in winners]
    if len(winners) != 1:
        record["status"] = "tied_critical_durations"
        return record
    record["critical_median_peak_m3_s"] = winners[0]["median_peak_m3_s"]
    return _adopt_engineering_event(record, winners[0]["representative_candidates"], policy.representative)


def _adopt_engineering_event(
    record: dict[str, Any], candidates: list[dict[str, Any]], representative: EngineeringRepresentative
) -> dict[str, Any]:
    if representative == "none":
        record["status"] = "selected_duration_only"
        return record
    if len(candidates) != 1:
        record["status"] = "tied_representative_candidates" if candidates else "no_representative_candidate"
        return record
    record["adopted_event_id"] = candidates[0]["event_id"]
    record["adopted_tp_label"] = candidates[0]["tp_label"]
    record["status"] = "selected_engineering_only"
    return record


def select_engineering_design(
    summary: DeterministicSummary,
    *,
    statistic: EngineeringStatistic = "median",
    representative: EngineeringRepresentative = "none",
    critical_ranking: EngineeringCriticalRanking = "statistic",
) -> list[dict[str, Any]]:
    """Declare an engineering rule on canonical summary metrics, not a native selection rule.

    Require complete within-duration grids and a common declared elapsed horizon,
    not a shared cross-duration timestep. Retain every bracket/tie; never select
    an arbitrary tie winner or construct an interpolated hydrograph.
    """
    policy = _EngineeringPolicy(statistic, representative, critical_ranking)
    return [
        _engineering_record(
            critical,
            [
                cell
                for cell in summary.data["cell_sites"]
                if cell["aep_label"] == critical["aep_label"] and cell["site_id"] == critical["site_id"]
            ],
            policy,
        )
        for critical in summary.data["critical_durations"]
    ]


def _bound_outcome(member: Mapping[str, Any], outcomes: Mapping[str, dict[str, Any]]) -> dict[str, Any] | None:
    """An unprepared input candidate has no synthetic routing identity."""
    identifier = member.get("event_id")
    return outcomes.get(identifier) if isinstance(identifier, str) else None


def summarize_deterministic_results(
    effective: Mapping[str, Any],
    routed: Mapping[str, Any],
    *,
    engineering_representative: EngineeringRepresentative | None = None,
    statistic: EngineeringStatistic | None = None,
    representative: EngineeringRepresentative | None = None,
    critical_ranking: EngineeringCriticalRanking | None = None,
) -> DeterministicSummary:
    """Summarise persisted results with optional, independent engineering selection policies."""
    _format_check(effective, routed)
    selection = _object(effective.get("selection"), "selection")
    durations = _array(selection.get("duration_axis_min"), "duration axis")
    aeps = _array(selection.get("aep_label_axis"), "AEP axis")
    axes = [(_int(duration, "duration"), _text(aep, "AEP")) for duration in durations for aep in aeps]
    cells = [_object(raw, "cell") for raw in _array(effective.get("cells"), "cells")]
    if [(cell.get("duration_min"), cell.get("aep_label")) for cell in cells] != axes:
        _fail("Cell order/population differs from the recorded duration/AEP axes")
    is_recifd = effective.get("format") == RECIFD_EFFECTIVE_FORMAT
    admission = _validate_recifd_report(effective, selection, cells) if is_recifd else None
    members, outcomes, sites = _validate_population(effective, routed, cells, selection)
    volumes = _volume_map(routed)
    summaries: list[dict[str, Any]] = []
    for cell in cells:
        key = (cell["duration_min"], cell["aep_label"])
        for site in sites or (None,):
            rows = [
                _member_row(member, selection, site, _bound_outcome(member, outcomes), volumes)
                for member in members[key]
            ]
            summaries.append(_site_summary(cell, site, rows, _int(cell["expected_count"], "expected count")))
    if is_recifd or selection.get("preparation_profile") == FLOAT64_PREPARATION:
        for site_summary in summaries:
            site_summary["representative_selection"]["candidate_native_profile"] = None
    critical = _critical_duration_records(aeps, sites, summaries)
    complete = bool(sites) and all(row["complete_comparable_population"] for row in summaries)
    software_execution_success = bool(outcomes) and all(
        item.get("status") == "computed_unvalidated" for item in outcomes.values()
    )
    summary = DeterministicSummary(
        {
            "format": RECIFD_REPORT_FORMAT if is_recifd else REPORT_FORMAT,
            "schema_version": REPORT_VERSION,
            "source_effective_format": effective["format"],
            "source_routed_format": ROUTED_FORMAT,
            "method_profile": effective.get("method_profile"),
            "engine": selection.get("engine"),
            "numerical_profile": selection.get("numerical_profile"),
            **(
                {
                    "preparation_profile": FLOAT64_PREPARATION,
                    "representation_policy": DIRECT_RAINFALL_REPRESENTATION,
                }
                if selection.get("preparation_profile") == FLOAT64_PREPARATION
                else {}
            ),
            "duration_axis_min": durations,
            "aep_label_axis": aeps,
            "source_files": effective.get("source_files"),
            **({"recifd_source_admission": admission} if admission is not None else {}),
            "expected_population": effective["expected_population"],
            "prepared_population": len(outcomes),
            "physical_print_sites": list(sites),
            "site_identity_status": "from_common_requested_print_ids" if sites else "unknown_no_routed_outcome",
            "software_execution_success": software_execution_success,
            "software_population_complete": complete,
            "generated_input_reference_status": effective.get("generated_input_reference_status"),
            "routed_native_reference_status": effective.get("routed_native_reference_status"),
            "selection_qualification": "unverified",
            "native_reference_profile_candidate": (
                None
                if is_recifd or selection.get("preparation_profile") == FLOAT64_PREPARATION
                else NATIVE_PROFILE_UNVERIFIED
            ),
            "site_population_count": len(summaries),
            "cell_sites": summaries,
            "critical_durations": critical,
            "routed_status_counts": dict(
                sorted(Counter(outcome.get("status") for outcome in outcomes.values()).items())
            ),
            "original_full_hydrographs_preserved_in": "input routed JSON; this report is non-destructive",
        }
    )
    if engineering_representative is not None and representative is not None:
        _fail("Specify either engineering_representative or representative")
    representative = representative if representative is not None else engineering_representative
    if any(option is not None for option in (statistic, representative, critical_ranking)):
        summary.data["engineering_selection"] = select_engineering_design(
            summary,
            statistic="median" if statistic is None else statistic,
            representative="none" if representative is None else representative,
            critical_ranking="statistic" if critical_ranking is None else critical_ranking,
        )
    return summary


def read_deterministic_results(
    effective_path: Path,
    routed_path: Path,
    *,
    engineering_representative: EngineeringRepresentative | None = None,
    statistic: EngineeringStatistic | None = None,
    representative: EngineeringRepresentative | None = None,
    critical_ranking: EngineeringCriticalRanking | None = None,
) -> DeterministicSummary:
    """Read exactly the two current persisted output contracts, never source project files."""
    return summarize_deterministic_results(
        _read_json(effective_path),
        _read_json(routed_path),
        engineering_representative=engineering_representative,
        statistic=statistic,
        representative=representative,
        critical_ranking=critical_ranking,
    )


def write_summary(prefix: Path, summary: DeterministicSummary) -> tuple[Path, Path, Path]:
    """Exclusive output with rollback; original ensemble and hydrograph files are untouched."""
    paths = tuple(Path(f"{prefix}{suffix}") for suffix in (".analysis.json", ".analysis.csv", ".analysis.txt"))
    if any(path.exists() or path.is_symlink() for path in paths):
        _fail("Summary destination already exists; no files overwritten")
    contents = (summary.to_json(), summary.to_csv(), summary.to_text())
    created: list[Path] = []
    try:
        for path, content in zip(paths, contents, strict=True):
            with path.open("xb") as handle:
                created.append(path)
                handle.write(content.encode("utf-8"))
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return cast("tuple[Path, Path, Path]", paths)


def main(argv: list[str] | None = None) -> int:
    """Summarise persisted .effective.json and .json files without re-running routing."""
    parser = argparse.ArgumentParser(prog="python -m pyrorb.arr_result_summary")
    parser.add_argument("effective", type=Path)
    parser.add_argument("routed", type=Path)
    parser.add_argument("output_prefix", type=Path)
    parser.add_argument(
        "--statistic",
        choices=tuple(PeakStatistic),
        help="Calculate a peak for each duration. Median averages the middle pair, while median_lower and median_upper use the fifth and sixth peaks of ten.",
    )
    representatives = parser.add_mutually_exclusive_group()
    representatives.add_argument(
        "--representative",
        choices=tuple(RepresentativePolicy),
        help="Choose a run relative to the calculated peak or by ascending rank. Use none to leave the event unselected.",
    )
    representatives.add_argument("--engineering-representative", choices=("lower_middle", "upper_middle"))
    parser.add_argument(
        "--critical-ranking",
        choices=tuple(CriticalRanking),
        help="Choose the duration with the highest calculated peak or highest selected run peak. The latter requires a representative.",
    )
    try:
        options = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        summary = read_deterministic_results(
            options.effective,
            options.routed,
            engineering_representative=options.engineering_representative,
            statistic=options.statistic,
            representative=options.representative,
            critical_ranking=options.critical_ranking,
        )
        write_summary(options.output_prefix, summary)
    except (ResultSummaryError, OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Deterministic result summary failed: {exc}", file=sys.stderr)
        return 2
    print(summary.to_text(), end="")
    return 0 if summary.data["software_population_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
