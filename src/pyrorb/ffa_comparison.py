"""Compare selected PyRORB results with independent annual flood quantiles.

Every model difference is diagnostic. This module never fits distributions,
pools loss cases, closes missing tails or asserts annual flood applicability.
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Never

from .arr_arf import CMD_DIVISION_ARF_POLICY, EXTENDED_MC_ARF_POLICY
from .arr_result_summary import read_deterministic_results
from .monte_carlo_effective import CONDITIONAL_PREBURST_POLICY
from .monte_carlo_frequency import FrequencyCurve, FrequencyScope, QuantileEstimate

_HEADER = ["source", "site_id", "units", "probability", "aep", "peak", "lower", "upper", "interval"]
_WEIGHTED = {"monte-carlo-statistics/1", CMD_DIVISION_ARF_POLICY, EXTENDED_MC_ARF_POLICY}


@dataclass(frozen=True, slots=True)
class AnnualEstimate:
    """Independent annual flood AEP fraction and optional uncertainty in m³/s."""

    source: str
    site_id: str
    aep: float
    peak_m3_s: float | None
    lower_m3_s: float | None
    upper_m3_s: float | None
    interval: str | None


@dataclass(frozen=True, slots=True)
class Comparison:
    """One case and duration, including the original Monte Carlo scope and estimate where applicable."""

    case_id: str
    duration_min: int
    reference: AnnualEstimate
    basis: Literal["weighted_mc", "conditional_mc", "design_median"]
    status: Literal["complete", "incomplete", "absent"]
    model_m3_s: float | None
    difference_m3_s: float | None
    difference_percent: float | None
    scope: FrequencyScope | None = None
    estimate: QuantileEstimate | None = None
    unresolved_mass: float | None = None
    annual_applicability: Literal["not_assessed"] = "not_assessed"


def _fail(message: str) -> Never:
    raise ValueError(message)


def _identifier(value: object) -> None:
    if not isinstance(value, str) or not value or not value.isprintable() or value.strip() != value:
        _fail("Source, site, interval and case identifiers must be nonempty trimmed text")


def _number(token: str) -> float:
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", token):
        _fail("Expected an unsigned finite decimal number")
    value = float(token)
    if not math.isfinite(value) or (value == 0 and any(c in "123456789" for c in token.lower().split("e")[0])):
        _fail("Number is outside the supported flow/probability range")
    return value


def _reference_row(row: list[str]) -> AnnualEstimate:
    if len(row) != len(_HEADER):
        _fail("Unexpected reference column count")
    source, site, units, probability, token, point, low, high, interval = row
    _identifier(source)
    _identifier(site)
    if units != "m3/s" or probability != "annual_flood_aep_fraction":
        _fail("Require m3/s and annual_flood_aep_fraction")
    aep = _number(token)
    if not 0 < aep < 1:
        _fail("AEP must be a fraction strictly between zero and one")
    peak, lower, upper = (_number(field) if field else None for field in (point, low, high))
    if (low or high or interval) and not (low and high and interval):
        _fail("Bounds require both endpoints and an interval description")
    if interval:
        _identifier(interval)
    if lower is not None and upper is not None and lower > upper:
        _fail("Reversed uncertainty bounds")
    return AnnualEstimate(source, site, aep, peak, lower, upper, interval or None)


def read_annual_estimates(path: Path) -> tuple[AnnualEstimate, ...]:
    """Read one source and physical site, preserving source order and blank flow estimates."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != _HEADER:
            _fail("Invalid annual flood reference header")
        rows = tuple(_reference_row(row) for row in reader)
    if len({(row.source, row.site_id) for row in rows}) != 1:
        _fail("Require one reference source and site with at least one row")
    if len({row.aep for row in rows}) != len(rows):
        _fail("Duplicate reference AEP")
    return rows


def _differences(peak: float | None, reference: AnnualEstimate) -> tuple[float | None, float | None]:
    base = reference.peak_m3_s
    if peak is None or base is None:
        return None, None
    if not math.isfinite(peak) or peak < 0:
        _fail("Invalid model peak")
    difference = peak - base
    percent = difference / base * 100 if base else None
    if percent is not None and not math.isfinite(percent):
        _fail("Relative difference outside supported range")
    return difference, percent


def compare_mc(reference: Path, cases: Mapping[str, FrequencyCurve]) -> tuple[Comparison, ...]:
    """Evaluate each verified curve at the supplied fractions using the maintained weighted inverse."""
    refs = read_annual_estimates(reference)
    if not cases:
        _fail("Select at least one Monte Carlo case")
    results: list[Comparison] = []
    for name, curve in cases.items():
        _identifier(name)
        scope = curve.scope
        if scope.output_site_id != refs[0].site_id:
            _fail("Physical site differs from the reference")
        policy = f"{scope.policy_id}/{scope.policy_version}"
        conditional = policy == CONDITIONAL_PREBURST_POLICY
        if not conditional and policy not in _WEIGHTED:
            _fail("Unsupported Monte Carlo probability policy")
        estimates = curve.estimate_many(ref.aep for ref in refs)
        for ref, estimate in zip(refs, estimates, strict=True):
            peak = estimate.peak_m3_s if curve.coverage.complete else None
            results.append(
                Comparison(
                    name,
                    scope.duration_minutes,
                    ref,
                    "conditional_mc" if conditional else "weighted_mc",
                    "complete" if curve.coverage.complete else "incomplete",
                    peak,
                    *_differences(None if conditional else peak, ref),
                    scope,
                    estimate,
                    curve.coverage.unresolved_mass,
                )
            )
    return tuple(results)


def _aep(cell: dict[str, Any]) -> float:
    label = cell["aep_label"]
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*%(?:\s*AEP)?", label, re.IGNORECASE)
    if not match:
        _fail("Require a percentage AEP design label")
    token = match[1]
    percent = cell["aep_percent"]
    if percent is not None and (not isinstance(percent, str) or _number(percent) != _number(token)):
        _fail("Design AEP conflicts with the recorded percentage")
    aep = _number(token + "e-2")
    if not 0 < aep < 1:
        _fail("Unsupported design AEP")
    return aep


def compare_design(reference: Path, cases: Mapping[str, tuple[Path, Path]]) -> tuple[Comparison, ...]:
    """Align complete diagnostic medians by nominal rainfall AEP, retaining all durations independently."""
    refs = read_annual_estimates(reference)
    if not cases:
        _fail("Select at least one deterministic case")
    results: list[Comparison] = []
    for name, (effective, routed) in cases.items():
        _identifier(name)
        data = read_deterministic_results(effective, routed).data
        site = refs[0].site_id
        if site not in data["physical_print_sites"]:
            _fail("Reference site absent from design results")
        indexed: dict[tuple[int, float], dict[str, Any]] = {}
        for cell in data["cell_sites"]:
            if cell["site_id"] == site:
                key = cell["duration_min"], _aep(cell)
                if key in indexed:
                    _fail("Ambiguous design duration and AEP")
                indexed[key] = cell
        for duration in data["duration_axis_min"]:
            for ref in refs:
                item = indexed.get((duration, ref.aep))
                complete = item is not None and item["complete_comparable_population"]
                peak = item["observed_peak_median_m3_s"] if item is not None and complete else None
                results.append(
                    Comparison(
                        name,
                        duration,
                        ref,
                        "design_median",
                        "absent" if item is None else "complete" if complete else "incomplete",
                        peak,
                        *_differences(peak, ref),
                    )
                )
    return tuple(results)
