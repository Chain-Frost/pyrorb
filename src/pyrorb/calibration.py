"""Single-event fixed-loss parameter trials against independent observations.

A DESIGN project supplies rainfall and routing. Observations are never engine
inputs. Historical observed FIT/TEST can therefore never rebalance trial CL.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import random
import statistics
import sys
from dataclasses import asdict, dataclass
from itertools import pairwise, product
from pathlib import Path
from typing import Literal

from ._engine_warnings import formula_transfer_warnings, warning_line
from ._hydrograph import first_peak_index
from ._hydrograph import trapezoids_m3 as _volume
from .calibration_pool import ordered_map
from .cmd_engine import CmdImplementation, cmd_implementation_identity
from .engine_types import EngineOutcome, EngineSelection, EngineWarning
from .project_batch import PreparedProjectEvents, ProjectEvent, prepare_project_events, resolve_effective_model
from .project_json import Project, save_project_as
from .rorb_model import to_json as run_to_json

MAX_TRIALS = 100_000


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _finite(value: float) -> bool:
    return (
        type(value) in (int, float)
        and (type(value) is float or -(2**53) <= value <= 2**53)  # Reject integer precision loss.
        and math.isfinite(value)
    )


def _check_count(count: int, limit: int = MAX_TRIALS) -> None:
    _require(type(count) is int and 1 <= count <= limit, f"Expected a trial count in [1, {limit}]")


def axis(low: float, high: float, *, step: float | None = None, count: int | None = None) -> tuple[float, ...]:
    """Inclusive grid. A specified step must divide the range to floating-point precision."""
    _require(_finite(low) and _finite(high) and 0 <= low <= high, "Expected ordered finite nonnegative limits")
    _require((step is None) != (count is None), "Choose exactly one of step and count")
    if step is not None:
        _require(_finite(step) and step > 0, "Expected positive finite step")
        intervals = (high - low) / step
        _require(
            math.isfinite(intervals) and math.isclose(intervals, round(intervals), rel_tol=1e-14),
            "Step must reach high",
        )
        count = round(intervals) + 1
    if count is None:
        message = "Missing count"
        raise ValueError(message)
    _check_count(count)
    _require((low == high) == (count == 1), "Only a fixed axis takes count=1")
    values = (*(low + (high - low) * (i / (count - 1)) for i in range(count - 1)), high)
    _require(len(set(values)) == count, "Grid resolution exceeds numerical precision")
    return values


@dataclass(frozen=True, slots=True)
class Trial:
    kc: float
    il_mm: float
    cl_mm_h: float
    m: float

    def __post_init__(self) -> None:
        _require(all(_finite(v) for v in (self.kc, self.il_mm, self.cl_mm_h, self.m)), "Non-finite parameter")
        _require(self.kc > 0 and 0 < self.m <= 1 and min(self.il_mm, self.cl_mm_h) >= 0, "Invalid Kc, m or loss")

    def event(self) -> ProjectEvent:
        """Stable parameter identity within a project, independent of search order."""
        routing = {"kc": str(float(self.kc)), "m": str(float(self.m))}
        losses = {
            "initial_loss_mm": str(float(self.il_mm) or 0.0),
            "continuing_loss_mm_h": str(float(self.cl_mm_h) or 0.0),
        }
        digest = hashlib.sha256(json.dumps([routing, losses], sort_keys=True).encode()).hexdigest()
        return ProjectEvent(f"trial-{digest}", losses=losses, routing=routing)


def grid(
    *,
    kc: tuple[float, ...],
    il_mm: tuple[float, ...],
    cl_mm_h: tuple[float, ...],
    m: tuple[float, ...],
    budget: int,
    sample: int | None = None,
    seed: int | None = None,
    one_at_a_time: bool = False,
) -> tuple[Trial, ...]:
    """Preview an ordered grid, first-level baseline sweep or seeded discrete sample without replacement."""
    _check_count(budget)
    axes = (kc, il_mm, cl_mm_h, m)
    for levels in axes:
        _check_count(len(levels))
        _require(len(set(levels)) == len(levels), "Duplicate level")
    baseline = [levels[0] for levels in axes]

    def change(index: int, value: float) -> Trial:
        return Trial(*[value if index == j else ref for j, ref in enumerate(baseline)])

    for i, levels in enumerate(axes):
        for v in levels:
            change(i, v)
    _require(type(one_at_a_time) is bool, "Invalid sweep mode")
    _require((sample is None) == (seed is None), "Supply both sample and seed, or neither")
    if one_at_a_time:
        _require(sample is None, "Sampling requires Cartesian axes")
        _check_count(1 + sum(len(a) - 1 for a in axes), budget)
        return (
            Trial(*baseline),
            *(change(i, v) for i, levels in enumerate(axes) for v in levels[1:]),
        )
    size = math.prod(map(len, axes))
    if sample is None:
        _check_count(size, budget)
        return tuple(Trial(*values) for values in product(*axes))
    _check_count(sample, min(size, budget))
    _require(type(seed) is int and size <= sys.maxsize, "Expected integer seed and indexable grid")
    rng = random.Random(seed)  # noqa: S311 -- reproducible parameter design, no security use
    trials: list[Trial] = []
    for position in rng.sample(range(size), sample):
        index = position
        parts: list[float] = []
        for levels in reversed(axes):
            index, offset = divmod(index, len(levels))
            parts.append(levels[offset])
        trials.append(Trial(*reversed(parts)))
    return tuple(trials)


def _series(hours: tuple[float, ...], flows: tuple[float, ...]) -> None:
    _require(len(hours) == len(flows) >= 2, "Expected equal clock and flow lengths of at least two")
    _require(all(_finite(t) for t in hours) and all(b > a for a, b in pairwise(hours)), "Invalid physical clock")
    _require(all(_finite(q) and q >= 0 for q in flows), "Invalid discharge")


@dataclass(frozen=True, slots=True)
class Target:
    event_id: str
    print_id: str
    hours: tuple[float, ...] = ()
    discharge_m3_s: tuple[float, ...] = ()
    peak_m3_s: float | None = None
    volume_m3: float | None = None

    def __post_init__(self) -> None:
        _require(bool(self.event_id.strip() and self.print_id.strip()), "Missing target identity")
        scalars = tuple(x for x in (self.peak_m3_s, self.volume_m3) if x is not None)
        _require(len(scalars) + bool(self.hours or self.discharge_m3_s) == 1, "Choose one target type")
        if scalars:
            _require(_finite(scalars[0]) and scalars[0] >= 0, "Invalid scalar target")
        else:
            _series(self.hours, self.discharge_m3_s)


@dataclass(frozen=True, slots=True)
class Scores:
    """Signed residuals are calculated minus observed. Missing or undefined metrics are None."""

    rmse_m3_s: float | None
    peak_error_m3_s: float | None
    peak_error_pct: float | None
    first_peak_error_h: float | None
    volume_error_m3: float | None
    nse: float | None
    kge: float | None

    def __post_init__(self) -> None:
        _require(all(math.isfinite(v) for v in asdict(self).values() if v is not None), "Non-finite score")


def physical_volume_m3(hours: tuple[float, ...], discharge_m3_s: tuple[float, ...]) -> float:
    """Integrate an unshifted physical hydrograph using the same trapezoids as the trial scores."""
    _series(hours, discharge_m3_s)
    volume = _volume(hours, discharge_m3_s)
    _require(math.isfinite(volume), "Non-finite physical volume")
    return volume


def _efficiencies(
    actual: tuple[float, ...], model: tuple[float, ...], ss_error: float
) -> tuple[float | None, float | None]:
    """Nash-Sutcliffe efficiency and original (2009) Kling-Gupta efficiency."""
    mean = statistics.fmean(actual)
    if max(actual) == min(actual):
        return None, None
    variability = math.fsum((x - mean) ** 2 for x in actual)
    if variability == 0:
        return None, None
    nse = 1 - ss_error / variability
    if max(model) == min(model) or mean == 0:
        return nse, None
    correlation = statistics.correlation(actual, model)
    model_mean = statistics.fmean(model)
    alpha = math.sqrt(math.fsum((x - model_mean) ** 2 for x in model) / variability)
    beta = model_mean / mean
    return nse, 1 - math.hypot(correlation - 1, alpha - 1, beta - 1)


def score(target: Target, hours: tuple[float, ...], discharge_m3_s: tuple[float, ...]) -> Scores:
    """Compare the complete physical grid without interpolation, padding, lag search or missing-value deletion."""
    _series(hours, discharge_m3_s)
    predicted = max(discharge_m3_s)
    peak, volume = target.peak_m3_s, target.volume_m3
    rmse = timing = nse = kge = None
    actual = target.discharge_m3_s
    if actual:
        _require(hours == target.hours, "Observation clock differs from the physical simulation clock")
        peak, volume = max(actual), _volume(hours, actual)
        model_index = first_peak_index(discharge_m3_s, predicted)
        observed_index = first_peak_index(actual, peak)
        if model_index is not None and observed_index is not None:
            timing = hours[model_index] - hours[observed_index]
        ss_error = math.fsum((a - b) ** 2 for a, b in zip(discharge_m3_s, actual, strict=True))
        rmse = math.sqrt(ss_error / len(actual))
        nse, kge = _efficiencies(actual, discharge_m3_s, ss_error)
    residual = None if peak is None else predicted - peak
    return Scores(
        rmse,
        residual,
        (predicted - peak) / peak * 100 if peak else None,
        timing,
        None if volume is None else _volume(hours, discharge_m3_s) - volume,
        nse,
        kge,
    )


Objective = Literal[
    "rmse_m3_s", "peak_error_m3_s", "peak_error_pct", "first_peak_error_h", "volume_error_m3", "nse", "kge"
]


@dataclass(frozen=True, slots=True)
class TrialResult:
    trial: Trial
    trial_id: str
    status: str
    model_sha256: str | None
    scores: Scores | None
    reason: str

    def event(self) -> ProjectEvent:
        """Return a user-selected successful trial for explicit project batch replay."""
        _require(
            self.status == "computed_unvalidated" and self.scores is not None, "Cannot select an unsuccessful trial"
        )
        event = self.trial.event()
        _require(event.event_id == self.trial_id, "Calibration trial identity changed")
        return event


@dataclass(frozen=True, slots=True)
class SearchReport:
    project_id: str
    project_sha256: str
    base_model_sha256: str
    source_file_hashes: tuple[tuple[str, str], ...]
    selection: EngineSelection
    target: Target
    results: tuple[TrialResult, ...]
    cmd_implementation: CmdImplementation = "reference"
    model_warnings: tuple[EngineWarning, ...] = ()

    def ranked(self, objective: Objective) -> tuple[TrialResult, ...]:
        """Return all defined scores by descending efficiency or increasing error magnitude. Equal values retain input order."""
        _require(objective in Scores.__annotations__, "Unknown objective")
        pairs: list[tuple[float, TrialResult]] = []
        for row in self.results:
            if row.scores is not None:
                value: float | None = getattr(row.scores, objective)
                if value is not None:
                    pairs.append((-value if objective in ("nse", "kge") else abs(value), row))
        return tuple(row for _, row in sorted(pairs, key=lambda pair: pair[0]))

    def save_selected(self, project: Path, destination: Path, trial_id: str) -> Project:
        """Save one explicitly selected trial to a new DESIGN project after checking source identities."""
        row = next((r for r in self.results if r.trial_id == trial_id), None)
        if row is None:
            message = "Unknown calibration trial"
            raise ValueError(message)
        prepared = prepare_project_events(project)
        base = prepared.attributed
        _require(
            (base.project_sha256, base.model_sha256, base.source_file_hashes, prepared.effective)
            == (self.project_sha256, self.base_model_sha256, self.source_file_hashes, self.selection),
            "Calibration project changed",
        )
        selected = resolve_effective_model(prepared.loaded.run, row.event())
        digest = hashlib.sha256(run_to_json(selected.run).encode("utf-8")).hexdigest()
        _require(digest == row.model_sha256, "Selected effective model changed")
        return save_project_as(project, destination, effective_run=selected.run)

    def to_json(self) -> str:
        data = asdict(self)
        data.pop("cmd_implementation")
        if not self.model_warnings:
            data.pop("model_warnings")
        data.update(cmd_implementation_identity(self.cmd_implementation))
        return json.dumps(data, sort_keys=True, allow_nan=False, indent=2)

    def to_csv(self) -> str:
        stream = io.StringIO()
        writer = csv.writer(stream)
        warning_columns = (
            ("model_warning_codes", "model_warning_control_indices_one_based") if self.model_warnings else ()
        )
        warning_cells = (
            (
                ";".join(item.code for item in self.model_warnings),
                ";".join(",".join(map(str, item.control_indices_one_based)) for item in self.model_warnings),
            )
            if self.model_warnings
            else ()
        )
        writer.writerow(
            (
                "event_id",
                "print_id",
                "trial_id",
                "status",
                "reason",
                "model_sha256",
                *Trial.__annotations__,
                *Scores.__annotations__,
                *warning_columns,
            )
        )
        for row in self.results:
            scores = asdict(row.scores) if row.scores else {}
            writer.writerow(
                (
                    self.target.event_id,
                    self.target.print_id,
                    row.trial_id,
                    row.status,
                    row.reason,
                    row.model_sha256,
                    *asdict(row.trial).values(),
                    *(scores.get(name) for name in Scores.__annotations__),
                    *warning_cells,
                )
            )
        return stream.getvalue()


def _evaluate(trial: Trial, target: Target, result: EngineOutcome) -> TrialResult:
    if result.status != "computed_unvalidated":
        reason = "; ".join(f"{d.code}: {d.message}" for d in result.diagnostics)
        return TrialResult(trial, result.event_id, result.status, None, None, reason)
    try:
        (graph,) = (graph for graph in result.hydrographs if graph.print_id == target.print_id)
        scores = score(target, tuple(map(float, result.physical_time_hours)), graph.discharge_m3_s)
    except (ValueError, ArithmeticError) as exc:
        return TrialResult(trial, result.event_id, "scoring_failed", result.model_sha256, None, str(exc))
    return TrialResult(trial, result.event_id, result.status, result.model_sha256, scores, "")


def _score_chunk(job: tuple[PreparedProjectEvents, Target, tuple[Trial, ...]]) -> tuple[TrialResult, ...]:
    prepared, target, chunk = job
    outcomes = prepared.iter_events(t.event() for t in chunk)
    try:
        return tuple(_evaluate(t, target, outcome) for t, outcome in zip(chunk, outcomes, strict=True))
    finally:
        prepared.cmd_cache.clear()
        prepared.python_cache.clear()


def search(
    project: Path,
    target: Target,
    trials: tuple[Trial, ...],
    *,
    budget: int,
    workers: int = 1,
    cmd_implementation: CmdImplementation = "reference",
) -> SearchReport:
    """Score independent chunks using the admitted saved engine, in deterministic input order."""
    _require(cmd_implementation in ("reference", "numba"), "Unknown CMD implementation")
    _check_count(budget)
    _check_count(len(trials), budget)
    _require(len(set(trials)) == len(trials), "Duplicate trial")
    prepared = prepare_project_events(project, cmd_implementation=cmd_implementation, _detailed_cmd_diagnostics=False)
    run = prepared.loaded.run
    _require(
        prepared.effective in (EngineSelection.for_engine("python-cmd"), EngineSelection.for_engine("python")),
        "Requires saved python-cmd/cmd-6.44 or python/engineering-v1",
    )
    _require(
        prepared.effective.engine == "python-cmd" or cmd_implementation == "reference",
        "Compiled CMD implementation requires python-cmd",
    )
    _require(run.storm.mode == "DESIGN" and not run.storm.observations, "Requires DESIGN with independent targets")
    parameters = run.parameters
    _require(
        parameters.lumped_kc and parameters.num_isa == parameters.num_bursts == parameters.loss_model == 1,
        "Requires single-ISA, single-burst lumped IL/CL",
    )
    base = prepared.attributed
    _require(target.print_id in base.requested_print_ids, "Unknown physical print ID")
    chunk_size = 256
    jobs = tuple((prepared, target, trials[start : start + chunk_size]) for start in range(0, len(trials), chunk_size))
    batches = ordered_map(_score_chunk, jobs, workers=workers)
    return SearchReport(
        base.project_id,
        base.project_sha256,
        base.model_sha256,
        base.source_file_hashes,
        prepared.effective,
        target,
        tuple(row for batch in batches for row in batch),
        cmd_implementation,
        formula_transfer_warnings(run.catchment, prepared.effective.engine, prepared.effective.numerical_profile),
    )


def _target(args: argparse.Namespace) -> Target:
    if args.hydrograph is None:
        return Target(args.event, args.site, peak_m3_s=args.peak, volume_m3=args.volume)
    times: list[float] = []
    flows: list[float] = []
    with Path(args.hydrograph).open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.reader(stream, strict=True)
        _require(
            next(reader, None) == ["physical_time_hours", "discharge_m3_s"],
            "Expected physical_time_hours,discharge_m3_s",
        )
        for time, flow in reader:
            times.append(float(time))
            flows.append(float(flow))
    return Target(args.event, args.site, tuple(times), tuple(flows))


def _trials(args: argparse.Namespace) -> tuple[Trial, ...]:
    axes = (args.kc, args.il, args.cl, args.m)
    if args.trial is not None:
        _require(
            all(a is None for a in (*axes, args.sample, args.seed)) and not args.one_at_a_time,
            "Joint trials cannot be combined with grid options",
        )
        return tuple(Trial(*values) for values in args.trial)
    _require(all(a is not None for a in axes), "Provide --trial or each of --kc --il --cl --m")
    return grid(
        kc=tuple(args.kc),
        il_mm=tuple(args.il),
        cl_mm_h=tuple(args.cl),
        m=tuple(args.m),
        budget=args.budget,
        sample=args.sample,
        seed=args.seed,
        one_at_a_time=args.one_at_a_time,
    )


def main(argv: list[str] | None = None) -> int:
    """Score joint tuples or grid levels, writing an auditable JSON report to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--event", required=True)
    parser.add_argument("--site", required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--peak", type=float, help="Observed peak in m³/s")
    target.add_argument("--volume", type=float, help="Observed physical volume in m³")
    target.add_argument("--hydrograph", type=Path, help="CSV with physical_time_hours,discharge_m3_s")
    parser.add_argument("--trial", type=float, nargs=4, action="append", metavar=("KC", "IL", "CL", "M"))
    for name in ("kc", "il", "cl", "m"):
        parser.add_argument("--" + name, nargs="+", type=float, help="One or more discrete levels")
    parser.add_argument("--sample", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--one-at-a-time", action="store_true")
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cmd-implementation", choices=("reference", "numba"), default="reference")
    args = parser.parse_args(argv)
    try:
        report = search(
            args.project,
            _target(args),
            _trials(args),
            budget=args.budget,
            workers=args.workers,
            cmd_implementation=args.cmd_implementation,
        )
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    for warning in report.model_warnings:
        print(f"Model-level {warning_line(warning)}", file=sys.stderr)
    sys.stdout.write(report.to_json() + "\n")
    return 0 if all(row.scores is not None for row in report.results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
