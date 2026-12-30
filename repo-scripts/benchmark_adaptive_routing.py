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
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from itertools import pairwise
from statistics import median
from time import perf_counter
from typing import Literal

from pyrorb.engine_provenance import identify_implementation
from pyrorb.reach_routing import RoutingDomainError
from pyrorb.single_storm import (
    AdaptiveReachBalance,
    AdaptiveStormResult,
    Catchment,
    ConservativeStormResult,
    Control,
    Losses,
    PreparedCatchment,
    Storm,
    calculate_prepared_adaptive_storm,
    calculate_prepared_conservative_storm,
    prepare_catchment,
)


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
    rows: list[dict[str, object]] = []
    for q, ref, v, ref_v in zip(
        candidate.outlets_m3_s,
        reference.outlets_m3_s,
        candidate.outlet_interval_volumes_m3,
        reference.outlet_interval_volumes_m3,
        strict=True,
    ):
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
                "peak_time_offset_hours": peak_offset * reference.dt_hours,
                "reference_actual_volume_m3": volume,
                "actual_volume_abs_m3": abs(signed_volume_error),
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
    parser.add_argument("--host-label", default=None, help="CPU and allocation description for the receipt")
    options = parser.parse_args()
    if options.repetitions < 1:
        parser.error("--repetitions must be positive")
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
                        s, r, w, t, m, options.repetitions, implementation, options.flux_shape, options.compare_backends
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
