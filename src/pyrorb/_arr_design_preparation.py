"""Shared design member identity and clock rules, independent of rainfall arithmetic."""

from __future__ import annotations

from dataclasses import dataclass

from .arr_patterns import Pattern
from .arr_selection import TemporalPatternSelection, temporal_pattern_label


@dataclass(frozen=True, slots=True)
class DesignMember:
    """Bind the original pattern and its independent source and ensemble positions."""

    selection: TemporalPatternSelection
    pattern: Pattern
    aep_label: str
    aep_index: int
    ordinal: int
    source_ordinal: int

    @property
    def event_id(self) -> str:
        return f"arr-d{self.selection.duration_min}-a{self.aep_index:02d}-tp{self.ordinal:02d}"

    def source_fields(self) -> dict[str, object]:
        """Only these pattern fields participate in the float64 preparation hash."""
        return {
            "tp_source_sha256": self.selection.source_sha256,
            "original_tp_id": self.pattern.event_id,
            "source_order": self.source_ordinal,
            "raw_pattern_percent": [str(value) for value in self.pattern.increments_percent],
            "aep_percent": str(self.selection.aep_percent),
            "duration_min": self.selection.duration_min,
        }

    def ensemble_fields(self) -> dict[str, object]:
        """Retain the selected pattern identifiers even when preparation fails."""
        return {
            "ensemble_order": self.ordinal,
            "tp_label": temporal_pattern_label(self.ordinal),
            "pattern_kind": self.selection.source_kind,
            "tp_region": self.pattern.region,
            "tp_aep_band": self.pattern.aep_band,
            "tp_area_bin": self.pattern.area_bin,
        }


def calculation_steps(
    rainfall_steps: int, timestep_min: int, minimum_tail_min: int, horizon_min: int | None
) -> int | None:
    """Return the whole-step horizon, or None if it would truncate or resample a storm."""
    tail = minimum_tail_min if horizon_min is None else horizon_min - rainfall_steps * timestep_min
    if not minimum_tail_min <= tail <= 10080 or tail % timestep_min:
        return None
    return rainfall_steps + tail // timestep_min


def clock_fields(
    timestep_min: int, rainfall_steps: int, preburst_bins: int, calculation_increments: int
) -> dict[str, object]:
    """Report edges for rainfall only and the separately routed end time."""
    step_seconds = timestep_min * 60
    return {
        "time_edges_seconds": list(range(0, (rainfall_steps + 1) * step_seconds, step_seconds)),
        "preburst_bins": preburst_bins,
        "burst_start_seconds": preburst_bins * step_seconds,
        "rainfall_end_seconds": rainfall_steps * step_seconds,
        "calculation_end_seconds": calculation_increments * step_seconds,
    }
