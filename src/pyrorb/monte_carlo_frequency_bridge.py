"""Report frequency from verified checkpointed or in-memory peak rows."""

from __future__ import annotations

import csv
import hashlib
import importlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Never, Protocol, cast

from .arr_data import ARRFormatError
from .bom_ifd import read_bom_ifd_csv
from .engine_types import EngineSelection
from .monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    encode_jsonl_line,
    read_header,
)
from .monte_carlo_native_frequency import NATIVE_FREQUENCY_POLICY, native_frequency
from .monte_carlo_native_sampling import NATIVE_SAMPLING_POLICY
from .monte_carlo_plan import native_ifd_anchor_tokens, native_ifd_from_bom
from .preparation_profile import DIRECT_RAINFALL_REPRESENTATION, FLOAT64_PREPARATION
from .project_json import load_project

if TYPE_CHECKING:
    from .monte_carlo_frequency import FrequencyCurve
    from .monte_carlo_native_frequency import NativeFrequencyMetadata, NativeFrequencyResult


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


def _require_native_anchors(metadata: NativeFrequencyMetadata, anchors: tuple[tuple[str, ...], ...]) -> None:
    expected = tuple(sorted((float(anchor[3]), anchor[0]) for anchor in anchors))
    reported = tuple(sorted((anchor.aep, anchor.source_label) for anchor in metadata.anchors))
    if reported != expected:
        _fail("Native frequency targets differ from the original IFD anchors")


def native_frequency_source_binding(
    header: MCRequestHeader, metadata: NativeFrequencyMetadata, ifd_path: Path | None
) -> str:
    """Bind report targets once, without reconstructing prepared event rainfall."""
    if header.native_sampling is not None:
        # The existing verified row stream authenticates the labelled native context.
        return "native_request_context"
    if ifd_path is not None:
        try:
            source = read_bom_ifd_csv(ifd_path)
        except ARRFormatError:
            # Hand-authored legacy sidecars can assert targets but cannot claim
            # verification against a source format not admitted by the reader.
            return "caller_supplied"
        if source.sha256 != metadata.ifd_sha256:
            _fail("Native frequency IFD must match an original request source")
        _require_native_anchors(metadata, native_ifd_anchor_tokens(native_ifd_from_bom(source, metadata.duration_min)))
        return "verified_bom_source"
    return "caller_supplied"


def _validate_native_sampling_binding(header: MCRequestHeader, metadata: NativeFrequencyMetadata) -> None:
    native = header.native_sampling
    if native is not None:
        if native.ifd_source_sha256 != metadata.ifd_sha256:
            _fail("Native frequency IFD must match the native sampling source")
        _require_native_anchors(metadata, native.ifd_anchors)
        if tuple(division.stratum_id for division in metadata.divisions) != tuple(
            allocation.stratum_id for allocation in reversed(header.strata)
        ):
            _fail("Native frequency divisions must follow the verified sampling order")


def _validate_native_binding(
    header: MCRequestHeader, sites: tuple[str, ...], metadata: NativeFrequencyMetadata
) -> MCPopulation:
    if (
        len(header.populations) != 1
        or sites != (metadata.physical_site_id,)
        or (header.plan_sha256, header.sample_population_id) != (metadata.plan_sha256, metadata.sample_population_id)
    ):
        _fail("Native frequency metadata must bind the evaluated plan, population and single physical site")
    population = header.populations[0]
    if (population.scenario_id, population.duration_min) != (metadata.scenario_id, metadata.duration_min):
        _fail("Native frequency metadata must bind the evaluated scenario and single duration")
    if not any(source.sha256 == metadata.ifd_sha256 for source in header.source_files) or (
        header.float64_context is not None and header.float64_context.bom_source_sha256 != metadata.ifd_sha256
    ):
        _fail("Native frequency IFD must match an original request source")
    _validate_native_sampling_binding(header, metadata)
    allocations = {item.stratum_id: item for item in header.strata}
    if allocations.keys() != {division.stratum_id for division in metadata.divisions}:
        _fail("Native frequency divisions must match the full original allocation")
    if not _native_support_matches(population, metadata):
        _fail("Native frequency outer sampling edges must match the finite request support")
    for division in metadata.divisions:
        allocation = allocations[division.stratum_id]
        if allocation.planned_samples != metadata.samples_per_division or not math.isclose(
            float(allocation.probability_mass),
            division.frequent_aep - division.rare_aep,
            rel_tol=0,
            abs_tol=2 * math.ulp(division.frequent_aep),
        ):
            _fail("Native frequency division edges and configured count must match the evaluated allocation")
    return population


def _native_support_matches(population: MCPopulation, metadata: NativeFrequencyMetadata) -> bool:
    rare = metadata.divisions[-1].rare_aep
    frequent = metadata.divisions[0].frequent_aep
    return (
        population.rare_unmodelled_mass is not None
        and population.frequent_unmodelled_mass is not None
        and math.isclose(float(population.rare_unmodelled_mass), rare, rel_tol=0, abs_tol=math.ulp(rare))
        and math.isclose(
            float(population.frequent_unmodelled_mass), 1 - frequent, rel_tol=0, abs_tol=math.ulp(frequent)
        )
    )


def _native_verified_peaks(
    rows: Iterable[dict[str, object]], metadata: NativeFrequencyMetadata
) -> tuple[list[_PeakRow], dict[str, tuple[float, ...]], str]:
    # Use the same status projection as the weighted estimator. Reject any
    # extra scope before it can be skipped by the usual multi-scope collector.
    divisions = {division.stratum_id: division for division in metadata.divisions}
    peaks: dict[str, list[float]] = {division.stratum_id: [] for division in metadata.divisions}
    sample_ids: set[str] = set()
    event_ids: set[str] = set()
    compact: list[_PeakRow] = []
    digest = hashlib.sha256()
    for row in rows:
        if (row["scenario_id"], row["duration_min"]) != (metadata.scenario_id, metadata.duration_min):
            _fail("Native frequency requires exactly one complete scenario/duration population")
        status, projected = _project_site_peaks(row, (metadata.physical_site_id,))
        peak = projected[0]
        if status != "valid" or peak is None:
            _fail("Native frequency requires a successful finite peak for every configured sample at the bound site")
        stratum, sample, event, effective = (
            cast("str", row[key]) for key in ("stratum_id", "sample_id", "event_id", "effective_event_sha256")
        )
        if stratum not in peaks or sample in sample_ids or event in event_ids:
            _fail("Native frequency requires unique sample/event IDs and declared divisions")
        division = divisions[stratum]
        aep = float(cast("str", row["rainfall_aep_percent"])) / 100
        if not math.nextafter(division.rare_aep, 0) <= aep <= math.nextafter(division.frequent_aep, 1):
            _fail("Verified rainfall probability lies outside its declared native frequency division")
        sample_ids.add(sample)
        event_ids.add(event)
        peaks[stratum].append(peak)
        compact.append(
            _PeakRow(
                stratum, sample, float(cast("str", row["probability_weight"])), event, effective, status, projected
            )
        )
        digest.update(encode_jsonl_line((stratum, sample, event, effective, peak)))
    return compact, {stratum: tuple(values) for stratum, values in peaks.items()}, digest.hexdigest()


def _native_report(
    header: MCRequestHeader,
    sites: tuple[str, ...],
    rows: Iterator[dict[str, object]],
    metadata: NativeFrequencyMetadata,
    csv_writer: _CSVWriter | None,
) -> tuple[dict[str, object], str, bool]:
    population = _validate_native_binding(header, sites, metadata)
    compact, peaks, digest = _native_verified_peaks(rows, metadata)
    result = native_frequency(metadata, peaks)
    api = _frequency_api()
    scope, planned = _curve_population(api, header.plan_sha256, header.policy_id, population, sites[0], header.strata)
    weighted = api.build_frequency_curve(planned, _sample_records(compact, site_index=0, scope=scope, api=api))
    targets = tuple(target.aep for target in result.targets)
    estimates = weighted.estimate_many(targets, confidence_level=0.95, relative_aep_screen=0.2)
    summary = {
        **asdict(result),
        "scenario_id": metadata.scenario_id,
        "duration_min": metadata.duration_min,
        "physical_site_id": metadata.physical_site_id,
        "omitted_outer_anchors": [asdict(metadata.anchors[0]), asdict(metadata.anchors[-1])],
        "verified_peak_rows_sha256": digest,
        "same_ledger_weighted_comparison": {
            "method": "weighted-step-inverse-v1",
            "interpretation": "finite_ledger_diagnostic_not_native_weighting",
            "coverage": asdict(cast("Any", weighted.coverage)),
            "targets": [asdict(cast("Any", estimate)) for estimate in estimates],
        },
    }
    if csv_writer is not None:
        _write_native_knots(csv_writer, metadata, result)
    lines = [
        f"RORBwin 6.52 imported-IFD convention for {metadata.physical_site_id} ({metadata.duration_min} min)",
        "Source anchor        Peak (m3/s)",
        *(
            f"{target.source_label:>13} {target.peak_m3_s:>18.2f}{'*' if target.native_interval_warning else ''}"
            for target in result.targets
        ),
        "* = outside the native reliability range",
        "Annual flood-frequency applicability is unassessed.",
    ]
    return (
        {
            "format": "pyrorb-native-mc-frequency-summary",
            "schema_version": 1,
            "plan_sha256": header.plan_sha256,
            "statistical_policy_id": header.policy_id,
            "result_policy_id": NATIVE_FREQUENCY_POLICY,
            "native_frequency_metadata": asdict(metadata),
            "ifd_anchor_binding": "native_request_context" if header.native_sampling is not None else "caller_supplied",
            "target_aeps_fractions": list(targets),
            "frequency_scopes": [summary],
            "point_results_complete": True,
            "native_rorbwin_interval_warning": "native-outer-division-reliability",
            "annual_flood_frequency_applicability": "not_assessed",
            "numerical_native_equivalence": "not_assessed",
            "statistical_convergence": "not_assessed",
        },
        "\n".join(lines) + "\n",
        True,
    )


def _write_native_knots(
    csv_writer: _CSVWriter, metadata: NativeFrequencyMetadata, result: NativeFrequencyResult
) -> None:
    csv_writer.writerow(
        (
            "plan_sha256",
            "scenario_id",
            "duration_min",
            "print_id",
            "threshold_m3_s",
            "stratum_id",
            "nominal_mass",
            "exceedance_contribution",
            "total_exceedance",
            "normal_score",
        )
    )
    for knot in result.knots:
        for division, mass, contribution in zip(
            metadata.divisions, result.nominal_division_masses, knot.division_contributions, strict=True
        ):
            csv_writer.writerow(
                (
                    metadata.plan_sha256,
                    metadata.scenario_id,
                    metadata.duration_min,
                    metadata.physical_site_id,
                    knot.threshold_m3_s,
                    division.stratum_id,
                    mass,
                    contribution,
                    knot.total_exceedance,
                    knot.normal_score,
                )
            )


def _preparation_metadata(header: MCRequestHeader, selection: EngineSelection | None) -> dict[str, object]:
    if not header.production_engineering:
        return {}
    return {
        "preparation_profile": FLOAT64_PREPARATION,
        "representation_policy": DIRECT_RAINFALL_REPRESENTATION,
        "engine": selection.engine if selection is not None else "python",
        "numerical_profile": selection.numerical_profile if selection is not None else "engineering-v1",
    }


def frequency_from_rows(
    header: MCRequestHeader,
    sites: tuple[str, ...],
    rows: Iterator[dict[str, object]],
    targets: tuple[float, ...] = (),
    *,
    csv_writer: _CSVWriter | None = None,
    confidence_level: float = 0.95,
    relative_aep_screen: float = 0.2,
    native_metadata: NativeFrequencyMetadata | None = None,
    selection: EngineSelection | None = None,
) -> tuple[dict[str, object], str, bool]:
    """Build an explicitly selected frequency report from verified peak rows."""
    _validate_frequency_header(header)
    if native_metadata is not None:
        if targets:
            _fail("Native frequency targets come from original IFD anchors; omit explicit target AEPs")
        if (confidence_level, relative_aep_screen) != (0.95, 0.2):
            _fail("Custom DKW screening options require the weighted frequency report")
        report, text, complete = _native_report(header, sites, rows, native_metadata, csv_writer)
        report.update(_preparation_metadata(header, selection))
        return report, text, complete
    _require_weighted_sampling(header)
    return _weighted_report(header, sites, rows, targets, csv_writer, confidence_level, relative_aep_screen, selection)


def _weighted_report(
    header: MCRequestHeader,
    sites: tuple[str, ...],
    rows: Iterator[dict[str, object]],
    targets: tuple[float, ...],
    csv_writer: _CSVWriter | None,
    confidence_level: float,
    relative_aep_screen: float,
    selection: EngineSelection | None,
) -> tuple[dict[str, object], str, bool]:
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
        **_preparation_metadata(header, selection),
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
    target_aeps: tuple[float, ...] = (),
    selection: EngineSelection | None = None,
    wheel_artifact: Path | None = None,
    read_rows: _VerifiedReader,
    confidence_level: float = 0.95,
    relative_aep_screen: float = 0.2,
    native_metadata: NativeFrequencyMetadata | None = None,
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
    anchor_binding: str | None = None
    try:
        with paths[1].open("x", encoding="utf-8", newline="") as stream:
            created.append(paths[1])
            header = _frequency_header(request)
            loaded = load_project(project)
            # Float64 verification and reporting must bind the same engine.
            # Preserve the optional selection contract for Decimal readers.
            if header.production_engineering and selection is None:
                selection = loaded.project.engine
            sites = tuple(item.identifier for item in loaded.run.catchment.print_locations)
            if native_metadata is not None:
                ifd_path = next(
                    (
                        request.absolute().parent / source.path
                        for source in header.source_files
                        if source.sha256 == native_metadata.ifd_sha256
                    ),
                    None,
                )
                anchor_binding = native_frequency_source_binding(header, native_metadata, ifd_path)
            report, text_output, complete = frequency_from_rows(
                header,
                sites,
                read_rows(project, request, ledger, selection=selection, wheel_artifact=wheel_artifact),
                target_aeps,
                csv_writer=csv.writer(stream, lineterminator="\n"),
                confidence_level=confidence_level,
                relative_aep_screen=relative_aep_screen,
                native_metadata=native_metadata,
                selection=selection,
            )
        if anchor_binding is not None:
            report["ifd_anchor_binding"] = anchor_binding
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
