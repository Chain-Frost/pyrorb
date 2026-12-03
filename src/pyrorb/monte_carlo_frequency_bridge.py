"""CLI/report adapter from #149's verified peak ledger to #147's weighted estimator.

The statistical method, tail accounting and quantile inversion belong solely
to #147. No estimator, sampler, routing engine or duplicate source reader lives
in this module. The C implementation is loaded when it reaches the staging root.
"""

from __future__ import annotations

import csv
import importlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Never, Protocol, cast

from .engine_types import EngineSelection
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    read_header,
)
from .monte_carlo_native_sampling import NATIVE_SAMPLING_POLICY
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_json import load_project

if TYPE_CHECKING:
    from .monte_carlo_frequency import FrequencyCurve


class _VerifiedReader(Protocol):
    def __call__(
        self,
        project_path: Path,
        request_path: Path,
        ledger_path: Path,
        *,
        selection: EngineSelection | None = None,
        wheel_artifact: Path | None = None,
    ) -> Iterator[dict[str, object]]: ...


class _CSVWriter(Protocol):
    def writerow(self, row: Iterable[object], /) -> object: ...


class _PeakGroupView(Protocol):
    @property
    def peak_m3_s(self) -> float: ...

    @property
    def probability_mass(self) -> float: ...

    @property
    def cumulative_mass(self) -> float: ...


class _CurveView(Protocol):
    coverage: object
    groups: tuple[_PeakGroupView, ...]

    def estimate_many(
        self, aeps: Iterable[float], *, confidence_level: float, relative_aep_screen: float
    ) -> tuple[object, ...]: ...


class _FrequencyApi(Protocol):
    FrequencyScope: Callable[[str, str, str, str, int, str], object]
    StratumWeight: Callable[[str, float, int], object]
    UnmodelledTails: Callable[[float, float, float], object]
    CurvePopulation: Callable[[object, tuple[object, ...], object], object]
    PeakRecord: Callable[..., object]

    def build_frequency_curve(self, population: object, records: Iterable[object]) -> _CurveView: ...


@dataclass(frozen=True, slots=True)
class MCWeightedResult:
    """Receipt for files written exclusively; no scientific acceptance claim."""

    paths: tuple[Path, Path, Path]
    scopes: int
    point_results_complete: bool


def _fail(message: str) -> Never:
    raise MCInputError(message)


def _frequency_api() -> _FrequencyApi:
    try:
        module = importlib.import_module("pyrorb.monte_carlo_frequency")
    except ModuleNotFoundError as exc:
        message = "The #147 weighted frequency module must be staged/installed before this command"
        raise MCInputError(message) from exc
    return cast("_FrequencyApi", module)


def _policy_identity(identifier: str) -> tuple[str, str]:
    name, separator, version = identifier.rpartition("/")
    return (name, version) if separator else (identifier, "explicit-unversioned")


def _strata_for(population: MCPopulation, all_strata: tuple[MCAllocation, ...]) -> tuple[MCAllocation, ...]:
    return tuple(
        item
        for item in all_strata
        if (item.scenario_id, item.duration_min) == (population.scenario_id, population.duration_min)
    )


@dataclass(frozen=True, slots=True)
class _PeakRow:
    """One compact verified sample identity shared by every physical site."""

    stratum_id: str
    sample_id: str
    weight: float
    event_id: str
    effective_input_id: str
    status: str
    peaks: tuple[float | None, ...]


def _site_peak(match: dict[str, object] | None) -> float | None:
    if match is None:
        return None
    peak = match.get("peak_m3_s")
    if not isinstance(peak, (int, float)) or not math.isfinite(peak) or peak < 0:
        _fail("Verified ledger has an invalid computed physical-site peak")
    return float(peak)


def _project_site_peaks(row: dict[str, object], site_ids: tuple[str, ...]) -> tuple[str, tuple[float | None, ...]]:
    status = cast("str", row["status"])
    sites = row["sites"]
    if not isinstance(sites, list):
        _fail("Missing physical site list in verified MC ledger")
    if status != "computed_unvalidated":
        if status in {"unsupported_feature", "unavailable_engine"}:
            mapped = "unsupported"
        else:
            mapped = "missing" if status == "incomplete_output" else "failed"
        return mapped, (None,) * len(site_ids)
    matches: dict[str, dict[str, object] | None] = {}
    for item in cast("list[object]", sites):
        if isinstance(item, dict):
            values = cast("dict[str, object]", item)
            print_id = values.get("print_id")
            if isinstance(print_id, str):
                # An absent or duplicated site has no accepted physical peak.
                matches[print_id] = None if print_id in matches else values
    return "valid", tuple(_site_peak(matches.get(site_id)) for site_id in site_ids)


def _collect_peak_rows(
    ledger_rows: Iterable[dict[str, object]],
    populations: tuple[MCPopulation, ...],
    site_ids: tuple[str, ...],
) -> dict[tuple[str, int], list[_PeakRow]]:
    """Exhaust the verified reader once; retain scalar peaks, not raw ledger rows."""
    scopes = {(population.scenario_id, population.duration_min) for population in populations}
    result: dict[tuple[str, int], list[_PeakRow]] = defaultdict(list)
    for row in ledger_rows:
        key = (cast("str", row["scenario_id"]), cast("int", row["duration_min"]))
        if key not in scopes:
            continue
        status, peaks = _project_site_peaks(row, site_ids)
        result[key].append(
            _PeakRow(
                cast("str", row["stratum_id"]),
                cast("str", row["sample_id"]),
                float(cast("str", row["probability_weight"])),
                cast("str", row["event_id"]),
                cast("str", row["effective_event_sha256"]),
                status,
                peaks,
            )
        )
    return result


def _sample_records(
    rows: Iterable[_PeakRow], *, site_index: int, scope: object, api: _FrequencyApi
) -> Iterator[object]:
    """Preserve every recorded success/failure; missing planned rows belong to C."""
    for row in rows:
        peak = row.peaks[site_index]
        status = "missing" if row.status == "valid" and peak is None else row.status
        yield api.PeakRecord(
            scope=scope,
            stratum_id=row.stratum_id,
            sample_id=row.sample_id,
            event_probability_weight=row.weight,
            status=status,
            peak_m3_s=peak,
            event_id=row.event_id,
            effective_input_id=row.effective_input_id,
        )


def _curve_population(
    api: _FrequencyApi,
    header_plan_id: str,
    header_policy_id: str,
    population: MCPopulation,
    site_id: str,
    all_strata: tuple[MCAllocation, ...],
) -> tuple[object, object]:
    policy, version = _policy_identity(header_policy_id)
    scope = api.FrequencyScope(
        header_plan_id, policy, version, population.scenario_id, population.duration_min, site_id
    )
    weights = tuple(
        api.StratumWeight(item.stratum_id, float(item.probability_mass), item.planned_samples)
        for item in _strata_for(population, all_strata)
    )
    if not weights:
        _fail("A frequency population requires the full original #146 stratum allocation")
    rare = population.rare_unmodelled_mass
    frequent = population.frequent_unmodelled_mass
    if rare is None or frequent is None:
        # The original hand-authored E boundary may not distinguish tails.
        # It remains an explicitly unmodelled residual, not a zero-flow mass.
        other = max(0.0, 1.0 - float(population.modelled_mass))
        tails = api.UnmodelledTails(0.0, 0.0, other)
    else:
        tails = api.UnmodelledTails(float(frequent), float(rare), 0.0)
    return scope, api.CurvePopulation(scope, weights, tails)


def _validate_target_aeps(aeps: tuple[float, ...]) -> None:
    if not aeps or len(aeps) > 100:
        _fail("Provide 1..100 explicit target flood AEP fractions")
    if any(not math.isfinite(value) or not 0 < value < 1 for value in aeps) or len(set(aeps)) != len(aeps):
        _fail("Target flood AEPs must be unique fractions in (0,1), not percentages")


def format_selected_aep_table(
    site_id: str,
    targets: tuple[float, ...],
    estimates: list[dict[str, object]],
    *,
    confidence_level: float = 0.95,
    relative_aep_screen: float = 0.2,
) -> tuple[list[str], bool]:
    """One site's selected peaks; '!' is NOT RORBwin's unverified '*'."""
    lines = [
        (
            f"Peak flows for selected AEPs (! = conservative {confidence_level:.0%} conditional-iid "
            f"sampling AEP error > {relative_aep_screen:.0%} of target AEP; NOT RORBwin native *)"
        ),
        f"  No.      AEP(1inY)       Peak {site_id}",
    ]
    any_review = False
    for number, (aep, estimate) in enumerate(zip(targets, estimates, strict=True), start=1):
        diagnostic = estimate.get("scientific_sampling_diagnostic")
        review = isinstance(diagnostic, dict) and cast("dict[str, object]", diagnostic).get("status") == "review"
        any_review |= review
        value = estimate.get("peak_m3_s")
        peak_text = f"{float(value):.2f}{'!' if review else ''}" if isinstance(value, (float, int)) else "N/A"
        lines.append(f"{number:>5} {1 / aep:>14.4g} {peak_text:>20}")
    if any(estimate.get("status") == "incomplete" for estimate in estimates):
        lines.append("N/A = unresolved probability mass; no full-population point or uncertainty screen")
    lines.append("! = screening caution under stated iid assumptions; not a flood-flow confidence interval")
    lines.append("RORBwin 6.52 native interval warning (*) = NOT ASSESSED; no native stars are generated")
    lines.append("An absent ! is not engineering acceptance; independent-seed/boundary studies remain open")
    lines.append("")
    return lines, any_review


def _frequency_header(request: Path) -> MCRequestHeader:
    header = read_header(request)
    _validate_frequency_header(header)
    return header


def _require_weighted_sampling(header: MCRequestHeader) -> None:
    if header.policy_id == NATIVE_SAMPLING_POLICY:
        _fail("Native areal sampling requires a separate frequency policy; use plan, prepare and run for routed peaks")


def _validate_frequency_header(header: MCRequestHeader) -> None:
    _require_weighted_sampling(header)
    if header.policy_id == CONDITIONAL_PREBURST_POLICY:
        _fail("Fixed preburst table-cell sensitivity does not support annual flood-frequency output")
    if not header.strata:
        _fail("Frequency output requires the complete explicit #146 allocation, including zero-count strata")


def read_mc_representative_curve(
    project: Path,
    request: Path,
    ledger: Path,
    *,
    site_id: str,
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    read_rows: _VerifiedReader,
) -> FrequencyCurve:
    """Reuse verified scalar accounting for one conditional representative population.

    Unlike annual frequency reporting, the fixed-preburst conditional study
    is permitted here. Do not pool scenarios, durations, or physical sites.
    """
    header = read_header(request)
    _require_weighted_sampling(header)
    if len(header.populations) != 1 or not header.strata:
        _fail("Representative reporting requires one population and its complete original allocation")
    if site_id not in {item.identifier for item in load_project(project).run.catchment.print_locations}:
        _fail("Representative output site is absent from the existing project")
    population = header.populations[0]
    api = _frequency_api()
    verified = read_rows(project, request, ledger, selection=selection, wheel_artifact=wheel_artifact)
    rows = _collect_peak_rows(verified, header.populations, (site_id,))
    scope, planned = _curve_population(api, header.plan_sha256, header.policy_id, population, site_id, header.strata)
    relevant = _sample_records(
        rows.get((population.scenario_id, population.duration_min), ()), site_index=0, scope=scope, api=api
    )
    return cast("FrequencyCurve", api.build_frequency_curve(planned, relevant))


def _validate_report_options(confidence_level: float, relative_aep_screen: float, sites: tuple[str, ...]) -> None:
    if not math.isfinite(confidence_level) or not 0 < confidence_level < 1:
        _fail("sampling confidence level must be strictly between zero and one")
    if not math.isfinite(relative_aep_screen) or relative_aep_screen <= 0:
        _fail("relative AEP screen must be finite and positive")
    if not sites:
        _fail("A frequency output needs at least one physical site in the existing model")


def frequency_from_rows(
    header: MCRequestHeader,
    sites: tuple[str, ...],
    rows: Iterator[dict[str, object]],
    targets: tuple[float, ...],
    *,
    csv_writer: _CSVWriter | None = None,
    confidence_level: float = 0.95,
    relative_aep_screen: float = 0.2,
) -> tuple[dict[str, object], str, bool]:
    """Build the same weighted report from ordered computed or checkpointed peaks."""
    _validate_frequency_header(header)
    _validate_target_aeps(targets)
    _validate_report_options(confidence_level, relative_aep_screen, sites)
    api = _frequency_api()
    if csv_writer is not None:
        csv_writer.writerow(
            ("plan_id", "scenario_id", "duration_min", "print_id", "peak_m3_s", "mass", "cumulative_mass")
        )
    summaries: list[dict[str, object]] = []
    text_lines: list[str] = []
    all_complete = True
    any_scientific_warning = False
    by_population = _collect_peak_rows(rows, header.populations, sites)
    for population in header.populations:
        peaks = by_population.pop((population.scenario_id, population.duration_min), [])
        for site_index, site_id in enumerate(sites):
            scope, planned = _curve_population(
                api, header.plan_sha256, header.policy_id, population, site_id, header.strata
            )
            relevant = _sample_records(peaks, site_index=site_index, scope=scope, api=api)
            curve = api.build_frequency_curve(planned, relevant)
            if csv_writer is not None:
                for group in curve.groups:
                    csv_writer.writerow(
                        (
                            header.plan_sha256,
                            population.scenario_id,
                            population.duration_min,
                            site_id,
                            group.peak_m3_s,
                            group.probability_mass,
                            group.cumulative_mass,
                        )
                    )
            estimates = [
                cast("dict[str, object]", asdict(cast("Any", estimate)))
                for estimate in curve.estimate_many(
                    targets, confidence_level=confidence_level, relative_aep_screen=relative_aep_screen
                )
            ]
            for number, (aep, estimate) in enumerate(zip(targets, estimates, strict=True), start=1):
                estimate["row_number"] = number
                estimate["aep_1_in_y"] = 1 / aep
            coverage = cast("dict[str, object]", asdict(cast("Any", curve.coverage)))
            good = (
                bool(coverage["complete"]) if "complete" in coverage else (cast("Any", curve.coverage).complete is True)
            )
            if any(item.get("status") not in {"estimated", "zero_atom"} for item in estimates):
                good = False
            all_complete &= good
            summaries.append(
                {
                    "plan_id": header.plan_sha256,
                    "scenario_id": population.scenario_id,
                    "duration_min": population.duration_min,
                    "physical_site_id": site_id,
                    "coverage": coverage,
                    "targets": estimates,
                    "software_result_complete": good,
                }
            )
            text_lines.append(
                f"{population.scenario_id} {population.duration_min} min {site_id}: "
                f"{'complete' if good else 'incomplete'}"
            )
            warning_lines, flagged_here = format_selected_aep_table(
                site_id, targets, estimates, confidence_level=confidence_level, relative_aep_screen=relative_aep_screen
            )
            text_lines.extend(warning_lines)
            summaries[-1]["has_scientific_sampling_warning"] = flagged_here
            any_scientific_warning |= flagged_here
            # Release the one-site estimator before building the next site.
            del curve
    report: dict[str, object] = {
        "format": "python-runoff-routing-mc-frequency-summary",
        "schema_version": 1,
        "plan_sha256": header.plan_sha256,
        "statistical_policy_id": header.policy_id,
        **(
            {
                "preparation_profile": FLOAT64_PREPARATION,
                "representation_policy": DIRECT_RAINFALL_REPRESENTATION,
                "engine": "python",
                "numerical_profile": "engineering-v1",
            }
            if header.production_engineering
            else {}
        ),
        "target_aeps_fractions": list(targets),
        "frequency_scopes": summaries,
        "point_results_complete": all_complete,
        "has_scientific_sampling_warnings": any_scientific_warning,
        "scientific_sampling_policy": {
            "method": "conditional-stratum-dkw-uniform-bonferroni-v1",
            "confidence_level": confidence_level,
            "relative_aep_screen": relative_aep_screen,
            "assumption": "iid_within_rainfall_strata_and_fixed_project_population",
            "interpretation": "conservative_sampling_screen_not_engineering_acceptance",
        },
        "native_rorbwin_interval_warning": "not_assessed",
        "numerical_native_equivalence": "not_assessed",
        "statistical_convergence": "not_assessed",
    }
    return report, "\n".join(text_lines) + "\n", all_complete


def write_mc_frequency(
    project: Path,
    request: Path,
    ledger: Path,
    output_prefix: Path,
    *,
    target_aeps: tuple[float, ...],
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    read_rows: _VerifiedReader,
    confidence_level: float = 0.95,
    relative_aep_screen: float = 0.2,
) -> MCWeightedResult:
    """Use #147 for exact weighted frequency, write reports without clobbering."""
    paths = (
        Path(f"{output_prefix}.json"),
        Path(f"{output_prefix}.csv"),
        Path(f"{output_prefix}.txt"),
    )
    if any(path.exists() or path.is_symlink() for path in paths):
        _fail("Frequency report destination already exists; no overwrite allowed")
    created: list[Path] = []
    try:
        with paths[1].open("x", encoding="utf-8", newline="") as stream:
            created.append(paths[1])
            header = _frequency_header(request)
            sites = tuple(item.identifier for item in load_project(project).run.catchment.print_locations)
            report, text_output, complete = frequency_from_rows(
                header,
                sites,
                read_rows(project, request, ledger, selection=selection, wheel_artifact=wheel_artifact),
                target_aeps,
                csv_writer=csv.writer(stream, lineterminator="\n"),
                confidence_level=confidence_level,
                relative_aep_screen=relative_aep_screen,
            )
        report.update(source_effective_request=str(request.absolute()), source_ledger=str(ledger.absolute()))
        with paths[0].open("x", encoding="utf-8", newline="\n") as stream:
            created.append(paths[0])
            stream.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        with paths[2].open("x", encoding="utf-8", newline="\n") as stream:
            created.append(paths[2])
            stream.write(text_output)
    except (OSError, ValueError, TypeError):
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return MCWeightedResult(paths, len(cast("list[object]", report["frequency_scopes"])), complete)
