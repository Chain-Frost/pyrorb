"""Opt-in prepared adaptive routing timing and fixed-grid numerical comparison.

No native executables, private fixtures or stochastic inputs. The fixed-grid
runs are numerical comparators, not independently observed truth. Run on the
same host/interpreter/revision with an explicit implementation selection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
from dataclasses import asdict, dataclass, field, replace
from importlib.metadata import PackageNotFoundError, version
from itertools import groupby, pairwise
from statistics import median
from time import perf_counter
from typing import Literal

from pyrorb.engine_provenance import identify_implementation
from pyrorb.reach_routing import ADAPTIVE_SHAPE_TOLERANCE, MAX_ADAPTIVE_SUBSTEPS, RoutingDomainError, storage_volume
from pyrorb.single_storm import (
    AdaptiveReachBalance,
    AdaptiveStormResult,
    Catchment,
    ConservativeReachBalance,
    ConservativeStormResult,
    Control,
    Losses,
    PreparedCatchment,
    Storm,
    _route_network,  # pyright: ignore[reportPrivateUsage] -- reuse production control ordering
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    prepare_catchment,
)

_Rows = tuple[tuple[float, ...], ...]


def _workload(sources: int, reaches: int, wet: int, horizon: int, m: float) -> tuple[PreparedCatchment, Storm, Losses]:
    midway = sources // 2
    geometry = Catchment(
        (
            *(Control(1, float(i % 4 + 1)) for i in range(midway)),
            Control(7),
            Control(3),
            *(Control(1, float(i % 4 + 1)) for i in range(midway, sources)),
            Control(4),
            *(Control(5, float(i % 4 + 1)) for i in range(sources, reaches)),
            Control(7),
        ),
        tuple(float(i % 4 + 1) for i in range(sources)),
    )
    storm = Storm(0.5, horizon, (100.0 / wet,) * wet, (50.0,) * sources)
    return prepare_catchment(geometry, kc=0.5, m=m), storm, Losses(5.0, 0.1)


def _closure(result: ConservativeStormResult) -> float:
    source = math.fsum(
        (0.5 * a + 0.5 * b) * 3600.0 * result.dt_hours for q in result.source_hydrographs_m3_s for a, b in pairwise(q)
    )
    change = math.fsum(b.storage_m3[-1] - b.storage_m3[0] for b in result.reach_balances)
    return math.fsum((source, -math.fsum(result.outlet_interval_volumes_m3[-1]), -change))


def _compare(candidate: ConservativeStormResult, reference: ConservativeStormResult) -> dict[str, object]:
    return _compare_rows(
        candidate.outlets_m3_s,
        reference.outlets_m3_s,
        candidate.outlet_interval_volumes_m3,
        reference.outlet_interval_volumes_m3,
        reference.dt_hours,
    )


def _compare_rows(
    candidate_q: _Rows, reference_q: _Rows, candidate_v: _Rows, reference_v: _Rows, hours: float
) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    for q, ref, v, ref_v in zip(candidate_q, reference_q, candidate_v, reference_v, strict=True):
        peak = max(ref)
        error = max(abs(a - b) for a, b in zip(q, ref, strict=True))
        signed_peak_error = max(q) - peak
        peak_error = abs(signed_peak_error)
        volume = math.fsum(ref_v)
        signed_volume_error = math.fsum(v) - volume
        peak_offset = q.index(max(q)) - ref.index(peak)
        rms = math.sqrt(math.fsum((a - b) ** 2 for a, b in zip(q, ref, strict=True)) / len(q))
        rows.append(
            {
                "reference_peak_m3_s": peak,
                "peak_abs_m3_s": peak_error,
                "peak_signed_m3_s": signed_peak_error,
                "peak_pct": 100.0 * peak_error / peak if peak else None,
                "max_abs_m3_s": error,
                "max_pct": 100.0 * error / peak if peak else None,
                "rms_pct": 100.0 * rms / peak if peak else None,
                "peak_index_offset": peak_offset,
                "peak_time_offset_hours": peak_offset * hours,
                "reference_actual_volume_m3": volume,
                "actual_volume_abs_m3": abs(signed_volume_error),
                "max_interval_volume_abs_m3": max(abs(a - b) for a, b in zip(v, ref_v, strict=True)),
                "actual_volume_signed_m3": signed_volume_error,
                "actual_volume_signed_pct": 100.0 * signed_volume_error / volume if volume else None,
            }
        )
    return {"sites": rows}


def _fixed_comparisons(
    prepared: PreparedCatchment, storm: Storm, losses: Losses, initial: AdaptiveStormResult
) -> dict[str, object]:
    comparisons: dict[str, object] = {}
    previous: ConservativeStormResult | None = None
    for subdivisions in (16, 32, 64, 128, 256):
        try:
            reference = calculate_prepared_conservative_storm(
                prepared, storm, losses=losses, routing_substeps=subdivisions
            )
        except (RoutingDomainError, ArithmeticError) as exc:
            comparisons[str(subdivisions)] = {"status": "refused", "reason": str(exc)}
            previous = None
            continue
        comparisons[str(subdivisions)] = {
            "status": "computed_unvalidated",
            "closure_m3": _closure(reference),
            "adaptive_vs_fixed": _compare(initial, reference),
            "previous_fixed_vs_fixed": None if previous is None else _compare(previous, reference),
        }
        previous = reference
    return comparisons


def _schedule(prepared: PreparedCatchment, sources: _Rows, hours: float) -> tuple[int, ...]:
    """Screen the dry-start, common-exponent benchmark networks before routing."""
    m = prepared.m
    if (
        not 0 < m < 1
        or any(exponent != m for exponent in prepared.reach_exponents)
        or min(prepared.reach_coefficients) <= 0
    ):
        message = "Screening requires positive storage and one common exponent between zero and one."
        raise ValueError(message)
    bound = math.fsum(max(row) for row in sources)
    blocks = [1] * (len(sources[0]) - 1)
    if not bound:
        return tuple(blocks)
    response = tuple(k * m * bound ** (m - 1) for k in prepared.reach_coefficients)
    tick = hours / MAX_ADAPTIVE_SUBSTEPS
    risk = tick / min(response)
    # Heuristic window only. Peak response times cannot bound transit in a dry tail.
    hold = 1 + math.ceil(math.fsum(response) / hours)
    for i, (before, after) in enumerate(pairwise(zip(*sources, strict=True))):
        change = math.fsum(abs(a - b) for a, b in zip(before, after, strict=True))
        if change and (risk > 2 or (2 - m) * risk**2 * change > 8 * ADAPTIVE_SHAPE_TOLERANCE * bound):
            for j in range(i, min(len(blocks), i + hold)):
                blocks[j] = 4
    return tuple(blocks)


@dataclass
class _Record:
    q: list[float] = field(default_factory=lambda: [0.0])
    volumes: list[float] = field(default_factory=list[float])
    incoming: list[float] = field(default_factory=list[float])
    storage: list[float] = field(default_factory=lambda: [0.0])
    steps: int = 0
    implicit: int = 0


def _split(values: tuple[float, ...], count: int) -> tuple[float, ...]:
    if count == 1:
        return values
    return (*(a + (b - a) * i / count for a, b in pairwise(values) for i in range(count)), values[-1])


def _totals(values: tuple[float, ...], count: int) -> tuple[float, ...]:
    if count == 1:
        return values
    return tuple(math.fsum(values[i : i + count]) for i in range(0, len(values), count))


def _run_grid(prepared: PreparedCatchment, sources: _Rows, hours: float, blocks: tuple[int, ...]) -> list[_Record]:
    """Route contiguous windows, preserving the original reporting clock."""
    if not sources or len(sources) != len(prepared.catchment.areas_km2):
        message = "Refinement requires one forcing series per source."
        raise ValueError(message)
    if len(blocks) != len(sources[0]) - 1 or any(count not in (1, 4) for count in blocks):
        message = "Invalid experimental time grid."
        raise ValueError(message)
    if any(row[0] != 0.0 or len(row) != len(blocks) + 1 for row in sources):
        message = "Refinement requires aligned dry-start sources."
        raise ValueError(message)
    if (
        any(c.code not in (1, 2, 3, 4, 5, 7) for c in prepared.catchment.controls)
        or min(prepared.reach_coefficients) <= 0
    ):
        message = "Refinement requires ordinary positive-storage reaches."
        raise ValueError(message)
    records = [_Record() for _ in prepared.reach_coefficients]
    start = 0
    for count, group in groupby(blocks):
        end = start + sum(1 for _ in group)
        _advance(prepared, tuple(row[start : end + 1] for row in sources), hours / count, count, records)
        start = end
    for row in records:
        ConservativeReachBalance(tuple(row.incoming), tuple(row.volumes), tuple(row.storage), row.implicit)
    return records


def _advance(prepared: PreparedCatchment, sources: _Rows, dt: float, count: int, records: list[_Record]) -> None:
    from pyrorb._adaptive_compiled import PackedFlow, PackedWorkspace  # noqa: PLC0415 -- optional runtime

    flows = tuple(PackedFlow.source(_split(row, count)) for row in sources)
    space = PackedWorkspace(len(flows[0].samples_m3_s))
    ordered = iter(records)

    def route(incoming: PackedFlow, k: float, m: float) -> PackedFlow:
        record = next(ordered)
        # The kernel seeds outflow from sample zero. Keep the original flux
        # segments intact, including any discontinuity at the window boundary.
        samples = incoming.samples_m3_s[:]
        samples[0] = record.q[-1]
        out, work = space.route(replace(incoming, samples_m3_s=samples), k, m, dt, True)
        endpoints = out.samples_m3_s[count::count]
        record.q.extend(endpoints)
        record.incoming.extend(_totals(incoming.volumes(dt), count))
        record.volumes.extend(_totals(out.volumes(dt), count))
        record.storage.extend(storage_volume(q, coefficient_k=k, exponent_m=m) for q in endpoints)
        record.steps += work.accepted
        record.implicit += work.implicit
        return out

    _route_network(prepared, flows, route=route, combine=space.combine)


def _study(prepared: PreparedCatchment, initial: AdaptiveStormResult, repetitions: int) -> dict[str, object]:
    sources = initial.source_hydrographs_m3_s
    dt = initial.dt_hours
    selected = _schedule(prepared, sources, dt)
    grids = {"one_block": (1,) * len(selected), "selective": selected, "four_blocks": (4,) * len(selected)}
    records = {key: _run_grid(prepared, sources, dt, grid) for key, grid in grids.items()}
    times: dict[str, list[float]] = {key: [] for key in grids}
    order = list(grids)
    for i in range(repetitions):
        for name in order[i % 3 :] + order[: i % 3]:
            start = perf_counter()
            blocks = _schedule(prepared, sources, dt) if name == "selective" else grids[name]
            current = _run_grid(prepared, sources, dt, blocks)
            times[name].append(perf_counter() - start)
            if current != records[name]:
                message = "Refinement result changed across repetitions."
                raise RuntimeError(message)
    # The benchmark's two prints follow the first tributary and final reach.
    sites = (len(sources) // 2 - 1, -1)
    if tuple(tuple(records["one_block"][i].q) for i in sites) != initial.outlets_m3_s or any(
        tuple(row.volumes) != balance.outflow_volume_m3
        or tuple(row.incoming) != balance.inflow_volume_m3
        or tuple(row.storage) != balance.storage_m3
        or not isinstance(balance, AdaptiveReachBalance)
        or row.steps != balance.accepted_steps
        for row, balance in zip(records["one_block"], initial.reach_balances, strict=True)
    ):
        message = "One-block replay differs from the prepared v2 result."
        raise RuntimeError(message)
    return {
        "refined_intervals_zero_based": [i for i, n in enumerate(selected) if n == 4],
        "grids": {
            name: _grid_summary(rows, times[name], sites, initial, records["four_blocks"])
            for name, rows in records.items()
        },
    }


def _grid_summary(
    rows: list[_Record], times: list[float], sites: tuple[int, int], initial: AdaptiveStormResult, fine: list[_Record]
) -> dict[str, object]:
    source_volume = math.fsum(
        1800.0 * initial.dt_hours * (a + b) for q in initial.source_hydrographs_m3_s for a, b in pairwise(q)
    )
    residual = max(
        abs(math.fsum((a, -b, s, -t)))
        for row in rows
        for a, b, (s, t) in zip(row.incoming, row.volumes, pairwise(row.storage), strict=True)
    )
    return {
        "versus_four_blocks": _compare_rows(
            tuple(tuple(rows[i].q) for i in sites),
            tuple(tuple(fine[i].q) for i in sites),
            tuple(tuple(rows[i].volumes) for i in sites),
            tuple(tuple(fine[i].volumes) for i in sites),
            initial.dt_hours,
        ),
        "times_s": times,
        "median_s": median(times),
        "reach_storage_m3": [row.storage for row in rows],
        "accepted_steps": sum(row.steps for row in rows),
        "implicit_steps": sum(row.implicit for row in rows),
        "max_interval_residual_m3": residual,
        "closure_m3": math.fsum(
            (source_volume, -math.fsum(rows[-1].volumes), -math.fsum(row.storage[-1] for row in rows))
        ),
        "outlets_m3_s": [rows[i].q for i in sites],
        "first_peak_indices": [rows[i].q.index(max(rows[i].q)) for i in sites],
        "outlet_interval_volumes_m3": [rows[i].volumes for i in sites],
    }


def _case(
    sources: int,
    reaches: int,
    wet: int,
    horizon: int,
    m: float,
    repetitions: int,
    implementation: Literal["reference", "numba"],
    flux_shape: bool,
    compare_backends: bool = False,
    refinement_study: bool = False,
) -> dict[str, object]:
    prepared, storm, losses = _workload(sources, reaches, wet, horizon, m)

    other: Literal["reference", "numba"] = "reference" if implementation == "numba" else "numba"

    def execute(backend: Literal["reference", "numba"]) -> AdaptiveStormResult:
        return calculate_prepared_adaptive_storm(
            prepared, storm, losses=losses, reach_implementation=backend, flux_shape=flux_shape
        )

    first_start = perf_counter()
    initial = execute(implementation)
    first_s = perf_counter() - first_start
    backends = (implementation, other) if compare_backends else (implementation,)
    elapsed: dict[str, list[float]] = {name: [] for name in backends}
    other_first_s: float | None = None
    if compare_backends:
        start = perf_counter()
        alternate = execute(other)
        other_first_s = perf_counter() - start
        if alternate != initial:
            message = "Reference and Numba adaptive results differ."
            raise RuntimeError(message)
        del alternate
    for index in range(repetitions):
        for backend in backends if index % 2 == 0 else backends[::-1]:
            start = perf_counter()
            current = execute(backend)
            elapsed[backend].append(perf_counter() - start)
            if current != initial:
                message = f"{backend} adaptive result changed across identical repetitions."
                raise RuntimeError(message)
            del current
    times = elapsed[implementation]
    balances = tuple(b for b in initial.reach_balances if isinstance(b, AdaptiveReachBalance))
    record: dict[str, object] = {
        "sources": sources,
        "reaches": reaches,
        "wet_bins": wet,
        "horizon": horizon,
        "m": m,
        "first_s": first_s,
        "median_s": median(times),
        "times_s": times,
        "closure_m3": _closure(initial),
        "complete_result_sha256": hashlib.sha256(json.dumps(asdict(initial), allow_nan=False).encode()).hexdigest(),
        "steps": sum(b.accepted_steps for b in balances),
        "subdivision_limit": initial.max_routing_substeps,
        "max_segments_by_reach": tuple(b.max_segments for b in balances),
        "fully_subdivided_reaches": sum(b.max_segments == initial.max_routing_substeps for b in balances),
        "first_peak_indices": tuple(q.index(max(q)) for q in initial.outlets_m3_s),
        "peak_m3_s": tuple(max(q) for q in initial.outlets_m3_s),
    }
    if compare_backends:
        record["paired_backend"] = {
            "implementation": other,
            "first_s": other_first_s,
            "times_s": elapsed[other],
            "median_s": median(elapsed[other]),
            "complete_results_equal": True,
        }
    if refinement_study:
        record["refinement_study"] = _study(prepared, initial, repetitions)
    if reaches == 3:
        record["convergence"] = _fixed_comparisons(prepared, storm, losses, initial)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--implementation", choices=("reference", "numba"), default="reference")
    parser.add_argument("--flux-shape", action="store_true", help="Select the adaptive v2 profile")
    parser.add_argument(
        "--compare-backends",
        action="store_true",
        help="Alternate reference and Numba calls and require complete result equality before comparing cost",
    )
    parser.add_argument(
        "--nonlinear-only", action="store_true", help="Time only the nonlinear (m=0.8) prepared workloads"
    )
    parser.add_argument(
        "--refinement-study",
        action="store_true",
        help="Compare forcing-aware and uniform blocks on the nonlinear v2 Numba workloads",
    )
    parser.add_argument("--host-label", default=None, help="CPU and allocation description for the receipt")
    options = parser.parse_args()
    if options.repetitions < 1:
        parser.error("--repetitions must be positive")
    if options.refinement_study and not (
        options.nonlinear_only and options.flux_shape and options.implementation == "numba"
    ):
        parser.error("--refinement-study requires --nonlinear-only --flux-shape --implementation numba")
    dependencies = {}
    for package in ("numba", "numpy", "llvmlite"):
        try:
            dependencies[package] = version(package)
        except PackageNotFoundError:
            dependencies[package] = "unavailable"
    implementation: Literal["reference", "numba"] = options.implementation
    exponents = (0.8,) if options.nonlinear_only else (0.8, 1.0)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "processor": platform.processor(),
                "host_label": options.host_label,
                "package_code_identity": identify_implementation().revision,
                "platform": platform.platform(),
                "dependencies": dependencies,
                "implementation": implementation,
                "flux_shape": options.flux_shape,
                "results": [
                    _case(
                        s,
                        r,
                        w,
                        t,
                        m,
                        options.repetitions,
                        implementation,
                        options.flux_shape,
                        options.compare_backends,
                        options.refinement_study,
                    )
                    for s, r, w, t in ((2, 3, 4, 48), (11, 17, 20, 200), (60, 90, 40, 384))
                    for m in exponents
                ],
            },
            allow_nan=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
