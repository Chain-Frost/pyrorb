"""Bounded RORBwin 6.52 default preburst and written-storm representation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal

from .arr_data import ARRFormatError

GSAMZone = Literal["inland", "coastal"]
POLICY = "rorbwin-652-default-preburst/1"
_HUNDREDTH = Decimal("0.01")

# Chronological active intervals, in percent of design burst. Retained native
# events or written previews establish the trim and effective timestep.
# See docs/work/2026-12-03-rorbwin-preburst-323.md for source identities.
_ROWS: dict[str, tuple[int, int, int, str]] = {
    "jordan-60": (60, 15, 5, "0.31 0.35 0.08 0.03 0.03 0.05 0.08 0.27 0.67 1.21"),
    "jordan-120": (120, 30, 5, "0.21 0.03 0.42 0.11 0.08 0.35 1.88"),
    "jordan-180": (180, 15, 15, "0.01 0.02 0.11 0.11 0.08 0.38 0.07 0.03 0.07 0.21 0.60 1.42"),
    "jordan-360": (360, 60, 15, "0.22 0.36 0.29 2.21"),
    "jordan-540": (540, 60, 30, "0.22 0.36 0.29 2.21"),
    "jordan-720": (720, 60, 30, "0.08 0.16 0.51 0.18 2.16"),
    "inland-720": (720, 180, 30, "2.08 1.73 0.91 3.78 1.00 1.95 2.14 2.75"),
    "inland-1440": (1440, 180, 60, "0.78 1.41 1.41 1.31 2.71 0.98 1.85"),
    "inland-2160": (2160, 120, 120, "0.31 0.59 0.86 0.20 0.32 0.44 0.55 0.54 0.53"),
    "inland-2880": (2880, 120, 120, "0.05 0.31 0.48 0.82 0.72"),
    "inland-4320": (4320, 180, 180, "0.02 0.16"),
}


@dataclass(frozen=True, slots=True)
class RORBwinPreburstPattern:
    """An admitted chronological native row and its observed effective grid."""

    row_id: str

    def __post_init__(self) -> None:
        if self.row_id not in _ROWS:
            msg = f"No admitted {POLICY} table row for {self.row_id}"
            raise ARRFormatError(msg)

    @property
    def steps(self) -> int:
        _, source_step, event_step, tokens = _ROWS[self.row_id]
        return len(tokens.split()) * (source_step // event_step)

    def written_storm(
        self, duration_min: int, burst_mm: Decimal, ratio: Decimal, burst_weights: tuple[Decimal, ...]
    ) -> tuple[Decimal, tuple[Decimal, ...], Decimal]:
        """Return effective prefix depth, written weights and written combined depth."""
        duration, source_step, event_step, tokens = _ROWS[self.row_id]
        if duration != duration_min or event_step * len(burst_weights) != duration_min:
            msg = f"No admitted {POLICY} grid for {duration_min} min and {len(burst_weights)} burst bins"
            raise ARRFormatError(msg)
        if not burst_mm.is_finite() or burst_mm < 0 or not ratio.is_finite() or ratio < 0:
            msg = "RORBwin preburst requires finite nonnegative burst depth and depth ratio"
            raise ARRFormatError(msg)
        if (
            any(
                not weight.is_finite() or weight < 0 or weight != weight.quantize(_HUNDREDTH)
                for weight in burst_weights
            )
            or sum(burst_weights, Decimal(0)) != 100
        ):
            msg = "RORBwin written storm requires exact 100% burst weights at 0.01% resolution"
            raise ARRFormatError(msg)
        total_mm = (burst_mm * (1 + ratio)).quantize(_HUNDREDTH, rounding=ROUND_HALF_EVEN)
        if not ratio or not burst_mm:
            return Decimal(0), burst_weights, total_mm
        increments = tuple(Decimal(token) for token in tokens.split())
        repeats = source_step // event_step
        denominator = sum(increments, Decimal(0)) * repeats
        prefix = tuple(
            (increment * ratio * 100 / denominator).quantize(_HUNDREDTH, rounding=ROUND_HALF_EVEN)
            for increment in increments
            for _ in range(repeats)
        )
        prefix_total = sum(prefix, Decimal(0))
        if not prefix_total or not total_mm:
            msg = "Positive RORBwin preburst rounds to zero on the admitted written grid"
            raise ARRFormatError(msg)
        return total_mm * prefix_total / (100 + prefix_total), (*prefix, *burst_weights), total_mm


def select_rorbwin_preburst_pattern(duration_min: int, area_km2: Decimal, zone: GSAMZone) -> RORBwinPreburstPattern:
    """Select exactly one admitted row, independently of the burst TP source."""
    if not area_km2.is_finite() or area_km2 <= 0 or zone not in ("inland", "coastal"):
        msg = "RORBwin preburst requires a positive catchment area and a declared GSAM zone"
        raise ARRFormatError(msg)
    family = "jordan" if duration_min < 720 or (duration_min == 720 and area_km2 <= 75) else zone
    return RORBwinPreburstPattern(f"{family}-{duration_min}")
