"""Compatibility-only S2 fixture API backed by the authoritative S1 grammar.

New callers should use :mod:`pyrorb.integration` and typed RunModel.
No second .catg/.stm grammar is maintained here. Legacy text adapters reject
S1-unsupported formats rather than interpreting or silently dropping fields.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import cast

from .rorb_codec import FormatProblem, parse_catg, parse_design_stm
from .rorb_model import PatternBasis
from .single_storm import Catchment, Control, Storm
from .single_storm import ControlCode as S2ControlCode


class LegacyInputError(ValueError):
    """A legacy fixture cannot be represented by the supported S1 dialect."""


def _float(value: Decimal) -> float:
    number = float(value)
    if not math.isfinite(number) or (value > 0 and number == 0):
        message = "A source number underflows or overflows at the S2 float boundary"
        raise LegacyInputError(message)
    return number


def parse_control_bytes(data: bytes) -> Catchment:
    """Adapt original verified source bytes using only the S1 .catg parser."""
    try:
        model = parse_catg(data).model
    except FormatProblem as exc:
        message = f"S1 {exc.status} catchment: {exc}"
        raise LegacyInputError(message) from exc
    if model.unprinted_outlet_node is not None:
        message = "Legacy S2 fixture adapter cannot represent an unprinted physical outlet"
        raise LegacyInputError(message)
    # This legacy fixture adapter deliberately retains its older restricted
    # contract; the project/API adapter supports code 2 and source fractions.
    if (
        model.reach_mode != "implicit_natural"
        or any(step.code in (2, "7.1", "7.2") for step in model.controls)
        or any(area.impervious_fraction != 0 for area in model.subareas)
    ):
        message = "Legacy S2 fixture adapter cannot represent explicit reaches, control 2 or impervious fractions"
        raise LegacyInputError(message)
    lengths = {reach.identifier: _float(reach.length_km) for reach in model.reaches}
    controls = tuple(
        Control(cast("S2ControlCode", int(step.code)), lengths[step.reach_id] if step.reach_id is not None else 0.0)
        for step in model.controls
    )
    return Catchment(controls, tuple(_float(area.area_km2) for area in model.subareas))


def parse_control_vector(text: str) -> Catchment:
    """Historical text fixture interface; byte-based sources should avoid decoding."""
    return parse_control_bytes(text.encode("utf-8"))


def parse_explicit_design_storm_bytes(data: bytes) -> Storm:
    """Adapt original verified source bytes using only the S1 .stm parser."""
    try:
        model = parse_design_stm(data).model
    except FormatProblem as exc:
        message = f"S1 {exc.status} DESIGN storm: {exc}"
        raise LegacyInputError(message) from exc
    if model.observed_hydrograph is not None or model.prescribed_hydrographs:
        message = "Legacy fixture adapter cannot represent observed or prescribed hydrographs"
        raise LegacyInputError(message)
    if model.pattern_basis not in ("percent_of_depth", "relative_weights"):
        message = "Legacy fixture adapter cannot represent a combined preburst/burst pattern"
        raise LegacyInputError(message)
    return Storm(
        _float(model.timestep_hours),
        model.calculation_increments,
        tuple(_float(value) for value in model.percentages),
        tuple(_float(value) for value in model.depths_mm),
        PatternBasis(model.pattern_basis),
    )


def parse_explicit_design_storm(text: str) -> Storm:
    """Historical text fixture interface; byte-based sources should avoid decoding."""
    return parse_explicit_design_storm_bytes(text.encode("utf-8"))
