"""Versioned rainfall arithmetic, independent of scientific policy and routing."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Literal

PreparationProfile = Literal["decimal-28/1", "float64/1"]
DECIMAL_PREPARATION: PreparationProfile = "decimal-28/1"
FLOAT64_PREPARATION: PreparationProfile = "float64/1"
DIRECT_RAINFALL_REPRESENTATION = "direct-gross-bins/1"
SPATIAL_RAINFALL_REPRESENTATION = "direct-spatial-gross-bins/1"


def model_clock_hours(timestep_hours: Decimal, count: int) -> tuple[str, ...]:
    """Return elapsed i*h under the historical reporting precision, starting at zero."""
    with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
        return tuple(str(index * timestep_hours) for index in range(count))


def direct_clock_hours(timestep_min: int, count: int) -> tuple[str, ...]:
    """Convert the direct rainfall step to hours under the same explicit policy."""
    with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
        step = Decimal(timestep_min) / 60
    return model_clock_hours(step, count)


class PreparationProfileError(ValueError):
    """An unknown or inadmissible preparation arithmetic profile."""


def parse_preparation_profile(value: object) -> PreparationProfile:
    """Recognise a versioned identifier without admitting its execution."""
    if isinstance(value, str):
        if value == DECIMAL_PREPARATION:
            return DECIMAL_PREPARATION
        if value == FLOAT64_PREPARATION:
            return FLOAT64_PREPARATION
    message = f"Unknown rainfall preparation arithmetic profile: {value!r}"
    raise PreparationProfileError(message)


def preparation_provenance(profile: PreparationProfile) -> dict[str, str]:
    """Describe arithmetic intent only, not routing or scientific acceptance."""
    selected = parse_preparation_profile(profile)
    if selected == DECIMAL_PREPARATION:
        return {
            "preparation_profile": selected,
            "arithmetic": "decimal-28",
            "numerical_intent": "preserve_existing_pyrorb_contract",
        }
    return {
        "preparation_profile": selected,
        "arithmetic": "ieee754-binary64",
        "numerical_intent": "independent_engineering_candidate",
    }


@dataclass(frozen=True, slots=True)
class PreparedFloat64Rainfall:
    """Prospective gross-rainfall kernel result; not an admitted effective event.

    Source tokens, draw identities, weights, loss policy and clocks remain
    authoritative on the existing source/draw structures. The adapter must
    bind those inputs and independently verify the selected kernel result.
    """

    arf_factor: float
    gross_burst_increments_mm: tuple[float, ...]
    areal_burst_increments_mm: tuple[float, ...]
    preburst_depth_mm: float
    preburst_increments_mm: tuple[float, ...]
    preburst_prefix_percentages: tuple[float, ...]
    total_mm: float

    @property
    def preparation_profile(self) -> Literal["float64/1"]:
        return "float64/1"
