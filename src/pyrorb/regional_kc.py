"""Documented regional Kc estimates for m=0.8, independent of native menu behaviour."""

import math
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from typing import Literal

from .cmd_engine import prepare_cmd_model
from .project_json import LoadedProject
from .rorb_model import RunModel, edit_run_model, interstation_membership, to_json


class KcMethod(StrEnum):
    """Selecting a method explicitly declares its geographic applicability."""

    RORB_GENERAL = "rorb-general"
    YARRA_MARIBYRNONG = "yarra-maribyrnong"
    VICTORIA = "victoria"
    PILBARA = "pilbara"


@dataclass(frozen=True, slots=True)
class KcEquation:
    """Power law expressed in the specified descriptor units."""

    descriptor: Literal["area_km2", "dav_km"]
    coefficient: float
    exponent: float
    source: str


_TABLE = "Melbourne Water, Constructed Waterway Design Manual (2019), Part E, Table 28"
_EQUATIONS = {
    KcMethod.RORB_GENERAL: KcEquation("area_km2", 2.2, 0.5, f"{_TABLE}, row 3 (RORB v6 Eq. 2-5)"),
    KcMethod.YARRA_MARIBYRNONG: KcEquation("area_km2", 1.19, 0.56, f"{_TABLE}, row 5"),
    KcMethod.VICTORIA: KcEquation("dav_km", 1.25, 1.0, f"{_TABLE}, row 4 (Pearse et al. 2002)"),
    KcMethod.PILBARA: KcEquation(
        "dav_km",
        0.59,
        1.0,
        "Ashburton Salt Project, Surface Water Assessment and Modelling (28 Oct 2022), p. 22 (Pearcey et al. 2014)",
    ),
}


@dataclass(frozen=True, slots=True)
class KcEstimate:
    """One whole-catchment or incremental area calculation, in routing order."""

    isa: int
    subarea_ids: tuple[str, ...]
    descriptor_value: float
    original_kc: Decimal
    candidate_kc: float


@dataclass(frozen=True, slots=True)
class RegionalKc:
    """Reviewable estimates for an exact effective model. No parameters have changed."""

    run_sha256: str
    method: KcMethod
    equation: KcEquation
    estimates: tuple[KcEstimate, ...]


def _positive(value: float) -> float:
    if not math.isfinite(value) or value <= 0:
        message = "Regional Kc requires finite positive descriptors and results"
        raise ValueError(message)
    return value


def _area_km2(run: RunModel, members: tuple[int, ...]) -> float:
    try:
        return math.fsum(_positive(float(run.catchment.subareas[i - 1].area_km2)) for i in members)
    except OverflowError as exc:
        message = "Total area exceeds the finite regional Kc domain"
        raise ValueError(message) from exc


def _members(run: RunModel) -> tuple[tuple[int, ...], ...]:
    boundaries = run.interstation_boundaries
    if len(run.parameters.routing) != len(boundaries) + 1:
        message = "Regional Kc requires a known local catchment for each routing row"
        raise ValueError(message)
    if not boundaries:
        return (tuple(range(1, len(run.catchment.subareas) + 1)),)
    stops = (*boundaries, len(run.catchment.controls) - 1)
    return tuple(sources for sources, _, _ in interstation_membership(run.catchment, stops))


def estimate_regional_kc(loaded: LoadedProject, *, method: KcMethod) -> RegionalKc:
    """Estimate every existing routing row, using local source areas or CMD geometry.

    Select the region explicitly. Distance methods require the python-cmd 6.44
    project profile and its supported geometry. No rainfall event is routed.
    """
    method = KcMethod(method)
    equation = _EQUATIONS[method]
    run = loaded.run
    if any(row.m != Decimal("0.8") for row in run.parameters.routing):
        message = "Regional estimates require m=0.8 for every routing row"
        raise ValueError(message)
    members = _members(run)
    areas = run.catchment.subareas
    if equation.descriptor == "dav_km":
        selection = loaded.project.engine
        if selection.engine != "python-cmd" or selection.numerical_profile != "cmd-6.44":
            message = "Distance methods require python-cmd/cmd-6.44 geometry"
            raise ValueError(message)
        geometry = prepare_cmd_model(loaded).geometry
        values = geometry.interstation_means if run.interstation_boundaries else (geometry.mean_distance,)
    else:
        values = tuple(_area_km2(run, group) for group in members)
    estimates = tuple(
        KcEstimate(
            row.isa,
            tuple(areas[i - 1].identifier for i in group),
            value,
            row.kc,
            _positive(equation.coefficient * _positive(value) ** equation.exponent),
        )
        for row, group, value in zip(run.parameters.routing, members, values, strict=True)
    )
    return RegionalKc(sha256(to_json(run).encode()).hexdigest(), method, equation, estimates)


def adopt_regional_kc(loaded: LoadedProject, candidate: RegionalKc) -> RunModel:
    """Return an immutable edit for save_project_as after verifying every estimate."""
    checked = estimate_regional_kc(loaded, method=candidate.method)
    if checked != candidate:
        message = "Regional Kc estimates were modified or belong to a different effective run"
        raise ValueError(message)
    parameters = loaded.run.parameters
    routing = tuple(
        replace(row, kc=Decimal(str(estimate.candidate_kc)))
        for row, estimate in zip(parameters.routing, checked.estimates, strict=True)
    )
    return edit_run_model(loaded.run, parameters=replace(parameters, routing=routing))
