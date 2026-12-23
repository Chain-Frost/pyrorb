"""Read-only, physical-clock result views. Rendering is an optional last step."""

from __future__ import annotations

import csv
import io
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from importlib import import_module
from itertools import pairwise
from typing import Any, Literal, Protocol, cast

from .arr_result_summary import (
    DeterministicSummary,
    EngineeringCriticalRanking,
    EngineeringRepresentative,
    EngineeringStatistic,
    select_engineering_design,
    summarize_deterministic_results,
)
from .engine_types import EngineOutcome, ResultStatus
from .monte_carlo_frequency import FrequencyCurve
from .single_storm import ConservativeReachBalance

_TIME = "Physical time (h)"
_FLOW = "Discharge (m³/s)"


class StaticFigure(Protocol):
    """Small surface available without Matplotlib at type-checking time."""

    def savefig(self, fname: object, **kwargs: object) -> None: ...


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Series:
    """Paired samples in source order. Box plots retain individual member IDs."""

    label: str
    x: tuple[float, ...]
    y: tuple[float, ...]
    members: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require(bool(self.label and self.x) and len(self.x) == len(self.y), "Expected labelled, paired samples")
        _require(not self.members or len(self.members) == len(self.x), "Member count mismatch")
        _require(all(math.isfinite(v) for values in (self.x, self.y) for v in values), "Non-finite plot value")


@dataclass(frozen=True, slots=True)
class ResultPlot:
    """Export full precision samples without importing a graphics backend."""

    title: str
    xlabel: str
    ylabel: str
    series: tuple[Series, ...]
    kind: Literal["line", "box", "frequency", "rain"] = "line"

    def __post_init__(self) -> None:
        labels = {s.label for s in self.series}
        _require(bool(labels) and len(labels) == len(self.series), "Missing or duplicate plot series")
        for s in self.series:
            if self.kind == "box":
                _require(len(set(s.x)) == 1, "Expected a single duration per box")
            else:
                _require(all(a < b for a, b in pairwise(s.x)), "Expected strictly increasing abscissas")

    def to_json(self) -> str:
        return json.dumps(asdict(self), allow_nan=False, ensure_ascii=False) + "\n"

    def to_csv(self) -> str:
        stream = io.StringIO(newline="")
        rows = csv.writer(stream)
        rows.writerow(("title", "series", "member", "x_quantity", "x", "y_quantity", "y"))
        for s in self.series:
            unit = "Interval depth (mm)" if self.kind == "rain" and s is self.series[-1] else self.ylabel
            for index, (x, y) in enumerate(zip(s.x, s.y, strict=True)):
                rows.writerow((self.title, s.label, s.members[index] if s.members else "", self.xlabel, x, unit, y))
        return stream.getvalue()

    def figure(self) -> StaticFigure:
        """Return a standalone Matplotlib Figure without pyplot, show or file writes."""
        figure = import_module("matplotlib.figure").Figure(figsize=(10, 5), layout="constrained")
        ax = figure.subplots()
        ax.set(title=self.title, xlabel=self.xlabel, ylabel=self.ylabel)
        if self.kind == "box":
            ax.boxplot([s.y for s in self.series])
            ax.set_xticks(range(1, len(self.series) + 1), [s.label for s in self.series])
        else:
            for s in self.series:
                if self.kind == "rain" and s is self.series[-1]:
                    rain = ax.twinx()
                    rain.bar(s.x, s.y, width=[a - b for a, b in pairwise(self.series[0].x)], align="edge", alpha=0.28)
                    rain.set_ylabel("Interval depth (mm)")
                    rain.invert_yaxis()
                else:
                    ax.plot(s.x, s.y, label=s.label, marker="o" if self.kind == "frequency" or len(s.x) == 1 else None)
            if self.kind == "frequency":
                ax.set_xscale("log")
                ax.invert_xaxis()
            ax.legend()
        ax.grid(axis="y", alpha=0.25)
        return figure


def _clock(result: EngineOutcome) -> tuple[float, ...]:
    _require(result.status == ResultStatus.COMPUTED_UNVALIDATED, f"Cannot plot {result.event_id}: {result.status}")
    hours = tuple(map(float, result.physical_time_hours))
    _require(
        bool(hours) and all(map(math.isfinite, hours)) and all(a < b for a, b in pairwise(hours)),
        "Invalid physical clock",
    )
    return hours


def _identity(result: EngineOutcome) -> str:
    choice = result.effective_selection
    return f"{result.event_id} · {choice.engine}/{choice.numerical_profile}"


def _discharge(result: EngineOutcome, site: str) -> Series:
    clock = _clock(result)
    matches = [g for g in result.hydrographs if g.print_id == site]
    _require(len(matches) == 1, f"Missing or ambiguous print site {site}")
    graph = matches[0]
    _require(graph.units == "m3/s", "Unsupported discharge units")
    return Series(_identity(result), clock, graph.discharge_m3_s)


def hydrographs(
    results: Sequence[EngineOutcome], site: str, *, rainfall_mm: Sequence[float] | None = None
) -> ResultPlot:
    """Overlay events or engines without aligning, interpolating or clipping their clocks."""
    series = tuple(_discharge(result, site) for result in results)
    title = f"{site} · computed, unvalidated"
    if rainfall_mm is None:
        return ResultPlot(title, _TIME, _FLOW, series)
    _require(len(series) == 1 and all(d >= 0 for d in rainfall_mm), "Supply one event and nonnegative interval depths")
    rain = Series("Rainfall", series[0].x[1:], tuple(rainfall_mm))
    return ResultPlot(title, _TIME, _FLOW, (*series, rain), "rain")


def storage(
    result: EngineOutcome, storage_id: str, quantity: Literal["flow", "volume", "level"] = "flow"
) -> ResultPlot:
    """View the engine's retained fixed-storage state, without reconstructing missing levels."""
    clock = _clock(result)
    diagnostics = result.python_diagnostics or {}
    states = cast("Sequence[Mapping[str,Any]]", diagnostics.get("fixed_storages", ()))
    if "fixed_storage" in diagnostics:
        states = (cast("Mapping[str,Any]", diagnostics["fixed_storage"]),)
    matches = [s for s in states if s["storage_id"] == storage_id]
    _require(len(matches) == 1, f"Missing or ambiguous storage {storage_id}")
    state = matches[0]
    volume_field = "volume_m3" if "volume_m3" in state else "storage_m3"
    ylabel, fields = {
        "flow": (_FLOW, ("inflow_m3_s", "outflow_m3_s")),
        "volume": ("Volume (m³)", (volume_field,)),
        "level": ("Elevation (m)", ("elevation_m",)),
    }[quantity]
    for field in fields:
        _require(field in state and None not in state[field], f"Unavailable or incomplete {field}")
    return ResultPlot(
        f"{storage_id} · {_identity(result)}",
        _TIME,
        ylabel,
        tuple(Series(field, clock, tuple(state[field])) for field in fields),
    )


def continuity(balance: ConservativeReachBalance, hours: Sequence[float], reach: str) -> ResultPlot:
    """Interval-end ΔS - (Vin - Vout), exclusively from integrated conservative fluxes."""
    _require(
        len(hours) == len(balance.storage_m3)
        and all(a < b for a, b in pairwise(hours))
        and all(map(math.isfinite, hours)),
        "Invalid storage clock",
    )
    residuals = tuple(
        (after - before) - (incoming - outgoing)
        for (before, after), incoming, outgoing in zip(
            pairwise(balance.storage_m3), balance.inflow_volume_m3, balance.outflow_volume_m3, strict=True
        )
    )
    return ResultPlot(
        "Conservative routing", _TIME, "Continuity residual (m³)", (Series(reach, tuple(hours[1:]), residuals),)
    )


def duration_boxplots(summary: DeterministicSummary, site: str, aep: str) -> ResultPlot:
    """One box per complete cell. Different horizons do not imply a critical ranking."""
    boxes: list[Series] = []
    for cell in summary.data["cell_sites"]:
        if (cell["site_id"], cell["aep_label"]) != (site, aep):
            continue
        _require(cell["complete_comparable_population"], "Incomplete or incomparable duration")
        members = cell["members"]
        duration = cell["duration_min"]
        boxes.append(
            Series(
                str(duration),
                (duration,) * len(members),
                tuple(m["peak_m3_s"] for m in members),
                tuple(m["event_id"] for m in members),
            )
        )
    return ResultPlot(f"{site} · {aep} AEP", "Duration (min)", "Peak discharge (m³/s)", tuple(boxes), "box")


def critical_hydrograph(
    effective: Mapping[str, Any],
    routed: Mapping[str, Any],
    site: str,
    aep: str,
    *,
    representative: EngineeringRepresentative,
    statistic: EngineeringStatistic = "median",
    critical_ranking: EngineeringCriticalRanking = "statistic",
) -> ResultPlot:
    """Use the established engineering selector on the same batch, refusing unresolved ties."""
    summary = summarize_deterministic_results(effective, routed)
    records = select_engineering_design(
        summary, statistic=statistic, representative=representative, critical_ranking=critical_ranking
    )
    matches = [r for r in records if (r["site_id"], r["aep_label"]) == (site, aep)]
    _require(len(matches) == 1, "Missing or ambiguous site/AEP")
    record = matches[0]
    _require(record["status"] == "selected_engineering_only", f"No unique engineering event: {record['status']}")
    event = record["adopted_event_id"]
    (outcome,) = (r for r in routed["outcomes"] if r["event_id"] == event)
    (graph,) = (g for g in outcome["hydrographs"] if g["print_id"] == site)
    title = f"{site} · {aep} AEP · {record['critical_durations_min'][0]} min · engineering only"
    label = f"{event} · {statistic}/{representative}/{critical_ranking}"
    return ResultPlot(
        title,
        _TIME,
        _FLOW,
        (Series(label, tuple(map(float, outcome["physical_time_hours"])), tuple(graph["discharge_m3_s"])),),
    )


def _peaks(curve: FrequencyCurve, aeps: Sequence[float]) -> tuple[float, ...]:
    values: list[float] = []
    for estimate in curve.estimate_many(aeps):
        if estimate.status == "incomplete" or estimate.peak_m3_s is None:
            message = f"Incomplete frequency estimate at {estimate.aep}"
            raise ValueError(message)
        values.append(estimate.peak_m3_s)
    return tuple(values)


def frequency(curve: FrequencyCurve, aeps: Sequence[float]) -> ResultPlot:
    """AEP inputs are probabilities. Expose only estimated targets and resolved zero atoms."""
    targets = tuple(sorted(aeps))
    scope = curve.scope
    line = Series(scope.plan_id, tuple(p * 100 for p in targets), _peaks(curve, targets))
    return ResultPlot(
        f"{scope.output_site_id} · {scope.scenario_id} · {scope.duration_minutes} min · provisional",
        "AEP (%)",
        "Peak discharge (m³/s)",
        (line,),
        "frequency",
    )


def convergence(checkpoints: Sequence[FrequencyCurve], aep: float) -> ResultPlot:
    """Track one target across nested, complete populations from a common plan."""
    _require(bool(checkpoints), "Missing checkpoints")
    scope = checkpoints[0].scope
    _require(all(c.scope == scope for c in checkpoints), "Mixed frequency scopes")
    previous: set[tuple[str, str, str | None, str | None, float | None]] = set()
    for curve in checkpoints:
        rows = {
            (r.stratum_id, r.sample_id, r.event_id, r.effective_input_id, r.peak_m3_s)
            for item in curve.positive_weight_observations
            for r in (item.record,)
        }
        _require(previous < rows, "Expected nested samples from increasing checkpoints")
        previous = rows
    counts = tuple(len(c.positive_weight_observations) for c in checkpoints)
    peaks = tuple(_peaks(c, (aep,))[0] for c in checkpoints)
    return ResultPlot(
        f"{scope.output_site_id} · {aep * 100:g}% AEP · provisional",
        "Positive-weight events",
        "Peak discharge (m³/s)",
        (Series(scope.plan_id, counts, peaks),),
    )


def peak_map(
    result: EngineOutcome, locations: Mapping[str, tuple[float, float]], *, axes: object | None = None
) -> StaticFigure:
    """Annotate explicitly bound print sites on supplied catchment axes or a new coordinate plane."""
    _require(bool(locations), "Supply print-site coordinates")
    points = [(site, x, y, max(_discharge(result, site).y)) for site, (x, y) in locations.items()]
    _require(all(math.isfinite(x) and math.isfinite(y) for _, x, y, _ in points), "Non-finite site position")
    ax: Any = axes
    if ax is None:
        ax = import_module("matplotlib.figure").Figure(figsize=(9, 6), layout="constrained").subplots()
        ax.set_title(f"{_identity(result)} · computed, unvalidated")
        ax.set_aspect("equal")
    layer = ax.scatter(
        [p[1] for p in points], [p[2] for p in points], c=[p[3] for p in points], cmap="viridis", zorder=10
    )
    ax.figure.colorbar(layer, ax=ax, label="Peak discharge (m³/s)")
    for site, x, y, peak in points:
        ax.annotate(f"{site} · {peak:.4g}", (x, y), xytext=(5, 5), textcoords="offset points", zorder=11)
    return ax.figure
