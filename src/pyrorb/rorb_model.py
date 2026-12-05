"""Immutable, source-independent RORB input models and versioned JSON interchange.

The models describe source semantics, not permission to execute a native engine.
All file-boundary numbers are Decimal; no implicit float conversion occurs here.
"""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import IntEnum, StrEnum
from itertools import pairwise
from typing import Any, Literal, TypeVar, cast

_NATIVE_CODE_T = TypeVar("_NATIVE_CODE_T", bound=IntEnum)

SCHEMA_VERSION = 1


class LossMode(IntEnum):
    INITIAL_CONTINUING = 1
    INITIAL_RUNOFF_COEFFICIENT = 2


class ControlCode(IntEnum):
    SOURCE = 1
    ADD_SOURCE = 2
    STORE_BRANCH = 3
    JOIN_BRANCH = 4
    ROUTE_REACH = 5
    ROUTE_STORAGE = 6
    PRINT = 7
    SOURCE_DIAGNOSTICS = 11
    ROUTE_STORAGE_DIAGNOSTICS = 16


class ReachMode(StrEnum):
    IMPLICIT_NATURAL = "implicit_natural"
    EXPLICIT_REACH_TYPES = "explicit_reach_types"


class PatternBasis(StrEnum):
    PERCENT_OF_DEPTH = "percent_of_depth"
    RELATIVE_WEIGHTS = "relative_weights"
    COMBINED_PREBURST_PERCENT = "combined_preburst_percent"


def _native_code(value: object, enum_type: type[_NATIVE_CODE_T], label: str) -> _NATIVE_CODE_T:
    """Reject bool before native-code enum conversion (bool is an int subtype)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(label)
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(label) from exc


def _finite(value: Decimal, label: str, *, positive: bool = False) -> None:
    if type(value) is not Decimal or not value.is_finite() or value < 0 or (positive and value == 0):
        message = f"{label} must be a finite {'positive' if positive else 'nonnegative'} Decimal"
        raise ValueError(message)


def _identity(value: str, label: str) -> None:
    if not value or value.strip() != value or any(ord(char) < 32 for char in value):
        message = f"{label} must be a nonempty, unambiguous identifier"
        raise ValueError(message)


def _distinct(values: tuple[str, ...], label: str) -> None:
    if len(values) != len(set(values)):
        message = f"Duplicate {label} identifier"
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class RoutingValue:
    isa: int
    kc: Decimal
    m: Decimal

    def __post_init__(self) -> None:
        if type(self.isa) is not int or self.isa < 1:
            message = "Routing ISA must be a positive integer"
            raise ValueError(message)
        _finite(self.kc, "kc", positive=True)
        _finite(self.m, "m", positive=True)


@dataclass(frozen=True, slots=True)
class LossValue:
    isa: int
    burst: int
    initial_loss_mm: Decimal
    continuing: Decimal

    def __post_init__(self) -> None:
        if type(self.isa) is not int or self.isa < 1 or type(self.burst) is not int or self.burst < 1:
            message = "Loss ISA and burst must be positive integers"
            raise ValueError(message)
        _finite(self.initial_loss_mm, "initial loss")
        _finite(self.continuing, "continuing loss/coefficient")


@dataclass(frozen=True, slots=True)
class InitialContinuingLoss:
    """Mode 1: initial loss in mm and continuing loss in mm/hour."""

    isa: int
    burst: int
    initial_loss_mm: Decimal
    continuing_loss_mm_h: Decimal

    def __post_init__(self) -> None:
        if type(self.isa) is not int or self.isa < 1 or type(self.burst) is not int or self.burst < 1:
            message = "Loss ISA and burst must be positive integers"
            raise ValueError(message)
        _finite(self.initial_loss_mm, "initial loss")
        _finite(self.continuing_loss_mm_h, "continuing loss")


@dataclass(frozen=True, slots=True)
class InitialRunoffCoefficientLoss:
    """Mode 2: initial loss in mm and dimensionless runoff coefficient."""

    isa: int
    burst: int
    initial_loss_mm: Decimal
    runoff_coefficient: Decimal

    def __post_init__(self) -> None:
        if type(self.isa) is not int or self.isa < 1 or type(self.burst) is not int or self.burst < 1:
            message = "Loss ISA and burst must be positive integers"
            raise ValueError(message)
        _finite(self.initial_loss_mm, "initial loss")
        _finite(self.runoff_coefficient, "runoff coefficient")
        if self.runoff_coefficient > 1:
            message = "Runoff coefficient must not exceed 1"
            raise ValueError(message)


LossPolicy = InitialContinuingLoss | InitialRunoffCoefficientLoss


@dataclass(frozen=True, slots=True)
class ParameterSet:
    """Documented CMD parameter values; path spellings are references, not dereferenced paths."""

    catchment_reference: str
    storm_reference: str
    lumped_kc: bool
    verbosity: int
    loss_model: LossMode | Literal[1, 2]
    num_isa: int
    num_bursts: int
    routing: tuple[RoutingValue, ...]
    losses: tuple[LossValue, ...]

    def __post_init__(self) -> None:
        for reference in (self.catchment_reference, self.storm_reference):
            if not reference.strip() or "\r" in reference or "\n" in reference or "\x00" in reference:
                message = "Parameter file reference is empty or contains control characters"
                raise ValueError(message)
        if type(self.lumped_kc) is not bool or type(self.verbosity) is not int or self.verbosity not in (1, 2, 3):
            message = "Invalid CMD lumped flag or verbosity"
            raise ValueError(message)
        mode = _native_code(self.loss_model, LossMode, "Unsupported CMD loss model")
        object.__setattr__(self, "loss_model", mode)
        if (
            type(self.num_isa) is not int
            or not 1 <= self.num_isa <= 10_000
            or type(self.num_bursts) is not int
            or self.num_bursts != 1
        ):
            message = "Only a positive ISA count and one explicit burst are characterised"
            raise ValueError(message)
        routing_ids = tuple(item.isa for item in self.routing)
        expected_routing = (1,) if self.lumped_kc else tuple(range(1, self.num_isa + 1))
        if routing_ids != expected_routing:
            message = "Routing ISA identifiers/order do not match CMD count and lumping flag"
            raise ValueError(message)
        if tuple((item.burst, item.isa) for item in self.losses) != tuple(
            (1, index) for index in range(1, self.num_isa + 1)
        ):
            message = "Loss ISA/burst identifiers/order do not match CMD headers"
            raise ValueError(message)
        if mode is LossMode.INITIAL_RUNOFF_COEFFICIENT and any(item.continuing > 1 for item in self.losses):
            message = "Runoff coefficient must not exceed 1"
            raise ValueError(message)

    @property
    def loss_policies(self) -> tuple[LossPolicy, ...]:
        """Mode-discriminated, unit-labelled editing view of native loss records."""
        if self.loss_model is LossMode.INITIAL_CONTINUING:
            return tuple(
                InitialContinuingLoss(item.isa, item.burst, item.initial_loss_mm, item.continuing)
                for item in self.losses
            )
        return tuple(
            InitialRunoffCoefficientLoss(item.isa, item.burst, item.initial_loss_mm, item.continuing)
            for item in self.losses
        )

    def with_loss_policies(self, policies: tuple[LossPolicy, ...]) -> ParameterSet:
        """Create validated replacement without editing original native records."""
        if len(policies) != len(self.losses):
            message = "Loss policy count must match the existing source map"
            raise ValueError(message)
        converted: list[LossValue] = []
        for policy in policies:
            if self.loss_model is LossMode.INITIAL_CONTINUING and isinstance(policy, InitialContinuingLoss):
                value = policy.continuing_loss_mm_h
            elif self.loss_model is LossMode.INITIAL_RUNOFF_COEFFICIENT and isinstance(
                policy, InitialRunoffCoefficientLoss
            ):
                value = policy.runoff_coefficient
            else:
                message = "Loss policy type is incompatible with selected loss mode"
                raise ValueError(message)
            converted.append(LossValue(policy.isa, policy.burst, policy.initial_loss_mm, value))
        return replace(self, losses=tuple(converted))


@dataclass(frozen=True, slots=True)
class SubArea:
    identifier: str
    area_km2: Decimal
    label: str = ""
    impervious_fraction: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        _identity(self.identifier, "Subarea")
        _finite(self.area_km2, "subarea area", positive=True)
        _finite(self.impervious_fraction, "impervious fraction")
        if self.impervious_fraction > 1:
            message = "Impervious fraction cannot exceed unity"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Reach:
    identifier: str
    length_km: Decimal
    label: str = ""

    def __post_init__(self) -> None:
        _identity(self.identifier, "Reach")
        # A zero-length reach is valid only in the terminal code-5 copy form.
        _finite(self.length_km, "natural reach length")


@dataclass(frozen=True, slots=True)
class VolumeDrawdown:
    """Positive deficit below cease-to-flow storage, in m³."""

    volume_m3: Decimal

    def __post_init__(self) -> None:
        _finite(self.volume_m3, "Drawdown volume", positive=True)


@dataclass(frozen=True, slots=True)
class InitialStorageElevation:
    """Initial water elevation in metres on the storage/outlet datum."""

    elevation_m: Decimal

    def __post_init__(self) -> None:
        _finite(self.elevation_m, "Initial storage elevation", positive=True)
        if self.elevation_m < Decimal("1e-10"):
            message = "Initial storage elevation must be at least 1e-10 m in this source encoding"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class StorageElevationTable:
    """Ordered (elevation m, signed storage m³) pairs on the supplied datum."""

    pairs: tuple[tuple[Decimal, Decimal], ...]

    def __post_init__(self) -> None:
        if len(self.pairs) < 2 or any(
            type(value) is not Decimal or not value.is_finite() for pair in self.pairs for value in pair
        ):
            message = "Elevation-storage table needs two or more finite pairs"
            raise ValueError(message)
        if any(h0 >= h1 or s0 > s1 for (h0, s0), (h1, s1) in pairwise(self.pairs)):
            message = "Elevation-storage table needs strictly increasing elevation and nondecreasing volume"
            raise ValueError(message)

    def volume_at(self, elevation_m: Decimal) -> Decimal:
        """Linearly interpolate within the supplied table domain."""
        if not elevation_m.is_finite() or not self.pairs[0][0] <= elevation_m <= self.pairs[-1][0]:
            message = "Water elevation is outside the storage table"
            raise ValueError(message)
        index = bisect_right(self.pairs, (elevation_m, Decimal("Infinity"))) - 1
        h0, s0 = self.pairs[index]
        if elevation_m == h0:
            return s0
        h1, s1 = self.pairs[index + 1]
        return s0 + (elevation_m - h0) * (s1 - s0) / (h1 - h0)


@dataclass(frozen=True, slots=True)
class StorageElevationFormula:
    """S = a(H - H₀)^b above H₀, with metres on the supplied datum."""

    a: Decimal
    b: Decimal
    zero_storage_elevation_m: Decimal

    def __post_init__(self) -> None:
        _finite(self.a, "Elevation-storage coefficient a", positive=True)
        _finite(self.b, "Elevation-storage exponent b", positive=True)
        if type(self.zero_storage_elevation_m) is not Decimal or not self.zero_storage_elevation_m.is_finite():
            message = "Zero-storage elevation must be finite"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Storage:
    """Source storage identity and ordered volume (m³), discharge (m³/s) pairs."""

    identifier: str
    kind: str
    label: str = ""
    storage_discharge: tuple[tuple[Decimal, Decimal], ...] = ()
    ks: Decimal | None = None
    ms: Decimal | None = None
    drawdown: VolumeDrawdown | InitialStorageElevation | None = None
    elevation_storage: StorageElevationTable | StorageElevationFormula | None = None

    def __post_init__(self) -> None:
        _identity(self.identifier, "Storage")
        _identity(self.kind, "Storage kind")
        if self.kind in ("tabulated", "parametric"):
            _identity(self.label, "Storage label")
            if len(self.label) > 28:
                message = "Storage label must have at most 28 characters"
                raise ValueError(message)
        if self.kind == "parametric":
            if self.ks is None or self.ms is None or self.storage_discharge:
                message = "Parametric storage requires ks and ms only"
                raise ValueError(message)
            _finite(self.ks, "Storage ks", positive=True)
            _finite(self.ms, "Storage ms", positive=True)
        elif self.kind == "tabulated":
            if self.ks is not None or self.ms is not None or len(self.storage_discharge) < 2:
                message = "Tabulated storage requires two or more S-Q pairs without formula coefficients"
                raise ValueError(message)
            if self.storage_discharge[0][1] != 0:
                message = "Storage table must start at Q=0"
                raise ValueError(message)
            previous_s = previous_q = Decimal(-1)
            for volume, discharge in self.storage_discharge:
                _finite(volume, "Storage volume in m³")
                _finite(discharge, "Storage discharge in m³/s")
                if volume < previous_s or discharge <= previous_q:
                    message = "Storage table needs nondecreasing volume and strictly increasing discharge"
                    raise ValueError(message)
                previous_s, previous_q = volume, discharge
        self._validate_initial_elevation()

    def _validate_initial_elevation(self) -> None:
        if not isinstance(self.drawdown, InitialStorageElevation):
            return
        if not isinstance(self.elevation_storage, StorageElevationTable):
            message = "Initial elevation requires a characterised elevation-storage table"
            raise TypeError(message)
        cease_to_flow_m3 = self.storage_discharge[0][0] if self.storage_discharge else Decimal(0)
        if self.elevation_storage.volume_at(self.drawdown.elevation_m) >= cease_to_flow_m3:
            message = "Initial elevation must represent storage below cease-to-flow"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class PrintLocation:
    identifier: str
    label: str = ""

    def __post_init__(self) -> None:
        _identity(self.identifier, "Print location")


@dataclass(frozen=True, slots=True)
class ControlStep:
    code: ControlCode | Literal[1, 2, 3, 4, 5, 6, 7, 11, 16]
    subarea_id: str | None = None
    reach_id: str | None = None
    print_id: str | None = None
    label: str = ""
    storage_id: str | None = None

    def __post_init__(self) -> None:
        code = _native_code(self.code, ControlCode, f"Unsupported control code {self.code}")
        object.__setattr__(self, "code", code)
        if (code in (6, 16)) != (self.storage_id is not None):
            message = "Only storage control code 6 or 16 requires a storage ID"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class CatchmentModel:
    """Explicit computational order, independent of RORB_GE drawing geometry."""

    title: str
    subareas: tuple[SubArea, ...]
    reaches: tuple[Reach, ...]
    controls: tuple[ControlStep, ...]
    print_locations: tuple[PrintLocation, ...]
    storages: tuple[Storage, ...] = ()
    reach_mode: ReachMode | Literal["implicit_natural", "explicit_reach_types"] = ReachMode.IMPLICIT_NATURAL
    # Explicit terminal identity for the characterised GE 6.52 intermediate-only profile.
    # None retains the original final-code-7 contract.
    unprinted_outlet_node: int | None = None

    def __post_init__(self) -> None:
        try:
            mode = ReachMode(self.reach_mode)
        except (TypeError, ValueError) as exc:
            message = "Unknown reach encoding mode"
            raise ValueError(message) from exc
        object.__setattr__(self, "reach_mode", mode)
        validate_catchment(self)


def _validate_code11_layout(model: CatchmentModel) -> None:
    """Only the observed first-source, single-terminal-print diagnostic layout is admitted."""
    codes = tuple(step.code for step in model.controls)
    if 11 not in codes:
        return
    if (
        model.reach_mode != "implicit_natural"
        or codes[0] != 11
        or codes.count(11) != 1
        or 2 in codes
        or codes.count(7) != 1
        or codes[-1] != 7
    ):
        message = (
            "Code 11 requires one first-source diagnostic control and one terminal code-7 in implicit natural mode"
        )
        raise ValueError(message)


def _validate_unprinted_outlet(model: CatchmentModel) -> None:
    """Admit only the explicit positive natural-reach intermediate-only contract."""
    node = model.unprinted_outlet_node
    if node is None:
        return
    if (
        type(node) is not int
        or node <= 0
        or model.reach_mode != "implicit_natural"
        or len(model.print_locations) != 1
        or model.controls[-1].code == 7
        or any(reach.length_km <= 0 for reach in model.reaches)
        or any(area.impervious_fraction != 0 for area in model.subareas)
    ):
        message = "Unprinted outlet requires one intermediate print and an explicit positive natural-reach terminal"
        raise ValueError(message)


def validate_catchment(model: CatchmentModel) -> None:  # noqa: C901 -- explicit stack-machine validation
    """Validate the supported stack machine and one-to-one source/reach identity order."""
    if not model.title.strip() or not model.subareas or not model.reaches or not model.controls:
        message = "Catchment requires a title, subareas, reaches and controls"
        raise ValueError(message)
    if model.reach_mode not in ("implicit_natural", "explicit_reach_types"):
        message = "Unknown reach encoding mode"
        raise ValueError(message)
    _validate_code11_layout(model)
    _validate_unprinted_outlet(model)
    # The natural-reach stack semantics do not depend on the source wire encoding.
    # CATG dialect-specific admission (including implicit code 2) belongs to the reader.
    zero_reaches = {reach.identifier for reach in model.reaches if reach.length_km == 0}
    if zero_reaches and (
        len(zero_reaches) != 1
        or len(model.controls) < 2
        or model.controls[-2].code != 5
        or model.controls[-2].reach_id != model.reaches[-1].identifier
        or zero_reaches != {model.reaches[-1].identifier}
    ):
        message = "Zero-length natural reach is supported only as terminal code 5 before the final code-7 print"
        raise ValueError(message)
    _distinct(tuple(area.identifier for area in model.subareas), "subarea")
    _distinct(tuple(reach.identifier for reach in model.reaches), "reach")
    _distinct(tuple(point.identifier for point in model.print_locations), "print")
    _distinct(tuple(storage.identifier for storage in model.storages), "storage")
    if any(storage.kind not in ("tabulated", "parametric") for storage in model.storages):
        message = "The fixed storage source relationship is uncharacterised"
        raise ValueError(message)
    areas = tuple(area.identifier for area in model.subareas)
    reaches = tuple(reach.identifier for reach in model.reaches)
    prints = tuple(point.identifier for point in model.print_locations)
    area_cursor = reach_cursor = print_cursor = storage_cursor = 0
    running: set[str] | None = None
    stack: list[set[str]] = []
    for step in model.controls:
        if step.code in (1, 2, 11):
            if (
                area_cursor >= len(areas)
                or reach_cursor >= len(reaches)
                or step.subarea_id != areas[area_cursor]
                or step.reach_id != reaches[reach_cursor]
                or step.print_id is not None
            ):
                message = f"Code {step.code} must consume the next subarea and reach exactly once"
                raise ValueError(message)
            if step.code == 2 and running is None:
                message = "Code 2 needs a running hydrograph before adding another source"
                raise ValueError(message)
            # Adjacent code-1 sources in legacy cases also accumulate. Code 3
            # saves *and clears* the current branch; code 4 restores via addition.
            next_area = areas[area_cursor]
            if running is None:
                running = {next_area}
            else:
                if next_area in running:
                    message = "A subarea cannot be added twice to the running hydrograph"
                    raise ValueError(message)
                running.add(next_area)
            area_cursor += 1
            reach_cursor += 1
        elif step.code == 5:
            if (
                running is None
                or reach_cursor >= len(reaches)
                or step.reach_id != reaches[reach_cursor]
                or step.subarea_id is not None
                or step.print_id is not None
            ):
                message = "Code 5 requires a running hydrograph and the next reach"
                raise ValueError(message)
            reach_cursor += 1
        elif step.code in (6, 16):
            if (
                running is None
                or storage_cursor >= len(model.storages)
                or step.storage_id != model.storages[storage_cursor].identifier
                or any(value is not None for value in (step.reach_id, step.subarea_id, step.print_id))
            ):
                message = f"Code {step.code} requires a running hydrograph and the next storage"
                raise ValueError(message)
            storage_cursor += 1
        elif step.code == 3:
            if running is None or step.reach_id is not None or step.subarea_id is not None or step.print_id is not None:
                message = "Code 3 requires a running hydrograph without additional operands"
                raise ValueError(message)
            stack.append(set(running))
            running = None
        elif step.code == 4:
            if (
                running is None
                or not stack
                or any(value is not None for value in (step.reach_id, step.subarea_id, step.print_id))
            ):
                message = "Code 4 requires a stored and a running hydrograph"
                raise ValueError(message)
            stored = stack.pop()
            if stored & running:
                message = "Confluence would count a subarea more than once"
                raise ValueError(message)
            running = stored | running
        elif step.code == 7:
            if (
                running is None
                or print_cursor >= len(prints)
                or step.print_id != prints[print_cursor]
                or step.reach_id is not None
                or step.subarea_id is not None
            ):
                message = "Code 7 must reference the next explicit print location"
                raise ValueError(message)
            print_cursor += 1
        else:
            message = f"Unsupported control code {step.code}"
            raise ValueError(message)
    if (
        stack
        or running != set(areas)
        or area_cursor != len(areas)
        or reach_cursor != len(reaches)
        or print_cursor != len(prints)
        or storage_cursor != len(model.storages)
        or not prints
        or (model.unprinted_outlet_node is None and model.controls[-1].code != 7)
    ):
        message = "Unbalanced catchment vector or missing final complete outlet print"
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class DirectDepthStorm:
    """Single uniform DESIGN hyetograph, in mm per interval (not weights).

    This format-only model fixes one burst, one pluviograph (Pluviograph 1),
    uniform rainfall flag 0 and start increment zero. No subarea mapping or
    numerical execution is implied.
    """

    title: str
    timestep_hours: Decimal
    calculation_increments: int
    interval_depths_mm: tuple[Decimal, ...]
    start_increment: int = 0

    def __post_init__(self) -> None:
        if (
            not self.title.strip()
            or len(self.title) > 68
            or self.title.splitlines() != [self.title]
            or any(ord(char) < 32 for char in self.title)
        ):
            message = "Direct DESIGN title must be a single nonempty line of at most 68 characters"
            raise ValueError(message)
        _finite(self.timestep_hours, "storm timestep", positive=True)
        if type(self.start_increment) is not int or self.start_increment != 0:
            message = "Direct DESIGN supports only start increment zero"
            raise ValueError(message)
        if type(self.calculation_increments) is not int or not 1 <= self.calculation_increments <= 2000:
            message = "Direct DESIGN run increments must be in [1, 2000]"
            raise ValueError(message)
        if (
            type(self.interval_depths_mm) is not tuple
            or not 1 <= len(self.interval_depths_mm) <= self.calculation_increments
        ):
            message = "Direct DESIGN run length must cover at least one and all rainfall intervals"
            raise ValueError(message)
        for value in self.interval_depths_mm:
            _finite(value, "interval depth in mm")

    @property
    def finish_increment(self) -> int:
        """Right edge of the last rainfall interval, not the routing horizon."""
        return self.start_increment + len(self.interval_depths_mm)


@dataclass(frozen=True, slots=True)
class StormModel:
    """DESIGN raw temporal tokens; basis distinguishes percentages from weights.

    Source-order depth mapping is not a spatial join. The legacy weights are
    never overwritten by normalised percentages in the source/domain model.
    """

    title: str
    timestep_hours: Decimal
    calculation_increments: int
    start_increment: int
    percentages: tuple[Decimal, ...]
    depths_mm: tuple[Decimal, ...]
    subarea_ids: tuple[str, ...]
    pluviograph_count: int = 1
    isa_count: int = 1
    burst_count: int = 1
    pattern_basis: PatternBasis | Literal["percent_of_depth", "relative_weights", "combined_preburst_percent"] = (
        PatternBasis.PERCENT_OF_DEPTH
    )
    preburst_bins: int = 0

    def __post_init__(self) -> None:
        try:
            basis = PatternBasis(self.pattern_basis)
        except (TypeError, ValueError) as exc:
            message = "Unknown temporal pattern basis"
            raise ValueError(message) from exc
        object.__setattr__(self, "pattern_basis", basis)
        validate_storm(self)


def _validate_pattern_basis(model: StormModel) -> None:
    """Separate the strict 100% convention from native relative weights."""
    total = sum(model.percentages, Decimal(0))
    if model.pattern_basis == "percent_of_depth":
        if abs(total - Decimal(100)) > Decimal("0.05"):
            message = "Temporal pattern percentages must total 100 within recorded precision"
            raise ValueError(message)
    elif model.pattern_basis == "relative_weights":
        if total <= 0:
            message = "Relative temporal weights require a positive denominator"
            raise ValueError(message)
    elif model.pattern_basis == "combined_preburst_percent":
        if type(model.preburst_bins) is not int or not 0 < model.preburst_bins < len(model.percentages):
            message = "Combined pre-burst storm requires a validated positive prefix and separate burst"
            raise ValueError(message)
        prefix = sum(model.percentages[: model.preburst_bins], Decimal(0))
        burst = sum(model.percentages[model.preburst_bins :], Decimal(0))
        if prefix <= 0 or abs(burst - Decimal(100)) > Decimal("0.05"):
            message = "Combined pre-burst requires positive preceding weights and a full 100% burst segment"
            raise ValueError(message)
    else:
        message = "Unknown temporal pattern basis"
        raise ValueError(message)
    if model.pattern_basis != "combined_preburst_percent" and model.preburst_bins != 0:
        message = "Only an authenticated combined pre-burst storm may store a pre-burst split"
        raise ValueError(message)


def validate_storm(model: StormModel) -> None:
    if not model.title.strip():
        message = "Storm title is required"
        raise ValueError(message)
    _finite(model.timestep_hours, "storm timestep", positive=True)
    if any(
        type(value) is not int
        for value in (model.pluviograph_count, model.isa_count, model.burst_count, model.preburst_bins)
    ):
        message = "Storm counts and pre-burst split must be integers"
        raise ValueError(message)
    if (
        type(model.calculation_increments) is not int
        or type(model.start_increment) is not int
        or model.start_increment < 0
        or model.calculation_increments < model.start_increment + len(model.percentages)
        or model.calculation_increments > 1_000_000
    ):
        message = "Storm horizon must cover all defined rainfall intervals"
        raise ValueError(message)
    if (model.pluviograph_count, model.isa_count, model.burst_count) != (1, 1, 1):
        message = "Only one explicit DESIGN pluviograph, ISA and burst is characterised"
        raise ValueError(message)
    if not model.percentages or not model.depths_mm or len(model.depths_mm) != len(model.subarea_ids):
        message = "Storm needs a pattern and one depth per ordered subarea"
        raise ValueError(message)
    _distinct(model.subarea_ids, "storm subarea")
    for name in model.subarea_ids:
        _identity(name, "Storm subarea")
    for value in model.percentages:
        _finite(value, "temporal pattern percentage")
    _validate_pattern_basis(model)
    for depth in model.depths_mm:
        _finite(depth, "storm rainfall depth")


@dataclass(frozen=True, slots=True)
class RunModel:
    """Cross-document domain model; still not verified for numerical execution."""

    parameters: ParameterSet
    catchment: CatchmentModel
    storm: StormModel

    def __post_init__(self) -> None:
        if self.parameters.num_isa != self.storm.isa_count or self.parameters.num_bursts != self.storm.burst_count:
            message = "Parameter ISA/burst counts differ from explicit storm mappings"
            raise ValueError(message)
        if tuple(item.identifier for item in self.catchment.subareas) != self.storm.subarea_ids:
            message = "Storm depth source order/IDs differ from catchment subarea order"
            raise ValueError(message)


RorbModel = ParameterSet | CatchmentModel | StormModel | RunModel


def edit_run_model(
    original: RunModel,
    *,
    parameters: ParameterSet | None = None,
    catchment: CatchmentModel | None = None,
    storm: StormModel | None = None,
) -> RunModel:
    """Return an independently validated immutable edit; never mutate source documents."""
    return RunModel(
        original.parameters if parameters is None else parameters,
        original.catchment if catchment is None else catchment,
        original.storm if storm is None else storm,
    )


def _units(kind: str, loss_model: int = 1) -> dict[str, str]:
    common = {"area": "km2", "reach_length": "km", "time": "hour", "rainfall_depth": "mm"}
    if kind in ("parameters", "run"):
        common.update(
            {
                "kc": "RORB_coefficient",
                "m": "dimensionless",
                "initial_loss": "mm",
                "continuing": "mm/hour" if loss_model == 1 else "runoff_coefficient",
            }
        )
    if kind in ("storm", "run"):
        common["temporal_pattern"] = "percent"
    return common


def _parameter_data(model: ParameterSet) -> dict[str, Any]:
    return {
        "catchment_reference": model.catchment_reference,
        "storm_reference": model.storm_reference,
        "lumped_kc": model.lumped_kc,
        "verbosity": model.verbosity,
        "loss_model": int(model.loss_model),
        "num_isa": model.num_isa,
        "num_bursts": model.num_bursts,
        "routing": [{"isa": item.isa, "kc": str(item.kc), "m": str(item.m)} for item in model.routing],
        "losses": [
            {
                "isa": item.isa,
                "burst": item.burst,
                "initial_loss_mm": str(item.initial_loss_mm),
                "continuing": str(item.continuing),
            }
            for item in model.losses
        ],
    }


def _storage_data(item: Storage) -> dict[str, object]:
    data: dict[str, object] = {"identifier": item.identifier, "kind": item.kind, "label": item.label}
    if item.kind == "parametric":
        data.update(ks=str(item.ks), ms=str(item.ms))
    else:
        data["storage_discharge"] = [[str(s), str(q)] for s, q in item.storage_discharge]
    if isinstance(item.drawdown, VolumeDrawdown):
        data["drawdown"] = {"volume_m3": str(item.drawdown.volume_m3)}
    elif isinstance(item.drawdown, InitialStorageElevation):
        data["drawdown"] = {"elevation_m": str(item.drawdown.elevation_m)}
    if isinstance(item.elevation_storage, StorageElevationTable):
        data["elevation_storage"] = {"pairs": [[str(h), str(s)] for h, s in item.elevation_storage.pairs]}
    elif isinstance(item.elevation_storage, StorageElevationFormula):
        relation = item.elevation_storage
        data["elevation_storage"] = {
            "a": str(relation.a),
            "b": str(relation.b),
            "zero_storage_elevation_m": str(relation.zero_storage_elevation_m),
        }
    return data


def _catchment_data(model: CatchmentModel) -> dict[str, Any]:
    return {
        "title": model.title,
        "subareas": [
            {
                "identifier": item.identifier,
                "area_km2": str(item.area_km2),
                "label": item.label,
                **({"impervious_fraction": str(item.impervious_fraction)} if item.impervious_fraction != 0 else {}),
            }
            for item in model.subareas
        ],
        "reaches": [
            {"identifier": item.identifier, "length_km": str(item.length_km), "label": item.label}
            for item in model.reaches
        ],
        "controls": [
            {
                "code": int(item.code),
                "subarea_id": item.subarea_id,
                "reach_id": item.reach_id,
                "print_id": item.print_id,
                "label": item.label,
                **({"storage_id": item.storage_id} if item.storage_id is not None else {}),
            }
            for item in model.controls
        ],
        "print_locations": [{"identifier": item.identifier, "label": item.label} for item in model.print_locations],
        "storages": [_storage_data(item) for item in model.storages],
        **({"reach_mode": str(model.reach_mode)} if model.reach_mode != "implicit_natural" else {}),
        **({"unprinted_outlet_node": model.unprinted_outlet_node} if model.unprinted_outlet_node is not None else {}),
    }


def _storm_data(model: StormModel) -> dict[str, Any]:
    data: dict[str, Any] = {
        "title": model.title,
        "timestep_hours": str(model.timestep_hours),
        "calculation_increments": model.calculation_increments,
        "start_increment": model.start_increment,
        "percentages": [str(value) for value in model.percentages],
        "depths_mm": [str(value) for value in model.depths_mm],
        "subarea_ids": list(model.subarea_ids),
        "pluviograph_count": model.pluviograph_count,
        "isa_count": model.isa_count,
        "burst_count": model.burst_count,
    }
    # Omit the default in schema-1 JSON to preserve existing 36-case
    # model hashes and source/installed-wheel identity contracts.
    if model.pattern_basis != "percent_of_depth":
        data["pattern_basis"] = str(model.pattern_basis)
    if model.preburst_bins != 0:
        data["preburst_bins"] = model.preburst_bins
    return data


def to_dict(model: RorbModel) -> dict[str, Any]:
    """Stable, explicitly versioned JSON-compatible data. Decimals are strings."""
    if isinstance(model, RunModel):
        kind = "run"
        body = {
            "parameters": _parameter_data(model.parameters),
            "catchment": _catchment_data(model.catchment),
            "storm": _storm_data(model.storm),
        }
        loss_model = model.parameters.loss_model
    elif isinstance(model, ParameterSet):
        kind, body, loss_model = "parameters", _parameter_data(model), model.loss_model
    elif isinstance(model, CatchmentModel):
        kind, body, loss_model = "catchment", _catchment_data(model), 1
    else:
        kind, body, loss_model = "storm", _storm_data(model), 1
    return {"schema_version": SCHEMA_VERSION, "kind": kind, "units": _units(kind, loss_model), "model": body}


def to_json(model: RorbModel) -> str:
    return json.dumps(to_dict(model), ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def _object(raw: object, names: set[str]) -> dict[str, object]:
    if not isinstance(raw, dict):
        message = "Expected JSON object"
        raise TypeError(message)
    record = cast("dict[str, object]", raw)
    if set(record) != names:
        message = f"Expected exact JSON object fields: {sorted(names)}"
        raise ValueError(message)
    return record


def _items(raw: object) -> list[object]:
    if not isinstance(raw, list):
        message = "Expected JSON array"
        raise TypeError(message)
    return cast("list[object]", raw)


def _string(value: object) -> str:
    if not isinstance(value, str):
        message = "Expected JSON string"
        raise TypeError(message)
    return value


def _field_str(record: dict[str, object], key: str) -> str:
    return _string(record[key])


def _optional_str(record: dict[str, object], key: str) -> str | None:
    raw = record[key]
    return None if raw is None else _string(raw)


def _integer_field(record: dict[str, object], key: str) -> int:
    value = record[key]
    if type(value) is not int:
        message = f"Expected integer for {key}"
        raise TypeError(message)
    return value


def _bool_field(record: dict[str, object], key: str) -> bool:
    value = record[key]
    if type(value) is not bool:
        message = f"Expected boolean for {key}"
        raise TypeError(message)
    return value


def _decimal(raw: object) -> Decimal:
    if not isinstance(raw, str):
        message = "JSON numeric values must be decimal strings"
        raise TypeError(message)
    if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eEdD][+-]?[0-9]+)?", raw) is None:
        message = "Invalid decimal string in JSON"
        raise ValueError(message)
    try:
        result = Decimal(raw.replace("D", "E").replace("d", "E"))
    except InvalidOperation as exc:
        message = "Invalid decimal string in JSON"
        raise ValueError(message) from exc
    if not result.is_finite():
        message = "Non-finite decimal string in JSON"
        raise ValueError(message)
    return result


def _routing(raw: object) -> RoutingValue:
    record = _object(raw, {"isa", "kc", "m"})
    return RoutingValue(_integer_field(record, "isa"), _decimal(record["kc"]), _decimal(record["m"]))


def _loss(raw: object) -> LossValue:
    record = _object(raw, {"isa", "burst", "initial_loss_mm", "continuing"})
    return LossValue(
        _integer_field(record, "isa"),
        _integer_field(record, "burst"),
        _decimal(record["initial_loss_mm"]),
        _decimal(record["continuing"]),
    )


def _params(raw: object) -> ParameterSet:
    record = _object(
        raw,
        {
            "catchment_reference",
            "storm_reference",
            "lumped_kc",
            "verbosity",
            "loss_model",
            "num_isa",
            "num_bursts",
            "routing",
            "losses",
        },
    )
    loss_model = _integer_field(record, "loss_model")
    if loss_model not in (1, 2):
        message = "Unsupported CMD loss model"
        raise ValueError(message)
    recognised_loss = LossMode(loss_model)
    return ParameterSet(
        _field_str(record, "catchment_reference"),
        _field_str(record, "storm_reference"),
        _bool_field(record, "lumped_kc"),
        _integer_field(record, "verbosity"),
        recognised_loss,
        _integer_field(record, "num_isa"),
        _integer_field(record, "num_bursts"),
        tuple(_routing(item) for item in _items(record["routing"])),
        tuple(_loss(item) for item in _items(record["losses"])),
    )


def _subarea(raw: object) -> SubArea:
    fields = {"identifier", "area_km2", "label"}
    if isinstance(raw, dict) and "impervious_fraction" in raw:
        fields.add("impervious_fraction")
    record = _object(cast("object", raw), fields)
    return SubArea(
        _field_str(record, "identifier"),
        _decimal(record["area_km2"]),
        _field_str(record, "label"),
        _decimal(record["impervious_fraction"]) if "impervious_fraction" in record else Decimal(0),
    )


def _reach(raw: object) -> Reach:
    record = _object(raw, {"identifier", "length_km", "label"})
    return Reach(_field_str(record, "identifier"), _decimal(record["length_km"]), _field_str(record, "label"))


def _control(raw: object) -> ControlStep:
    fields = {"code", "subarea_id", "reach_id", "print_id", "label"}
    if isinstance(raw, dict) and "storage_id" in raw:
        fields.add("storage_id")
    record = _object(cast("object", raw), fields)
    code = _integer_field(record, "code")
    return ControlStep(
        ControlCode(code),
        _optional_str(record, "subarea_id"),
        _optional_str(record, "reach_id"),
        _optional_str(record, "print_id"),
        _field_str(record, "label"),
        _field_str(record, "storage_id") if "storage_id" in record else None,
    )


def _print_location(raw: object) -> PrintLocation:
    record = _object(raw, {"identifier", "label"})
    return PrintLocation(_field_str(record, "identifier"), _field_str(record, "label"))


def _storage_pairs(raw: object) -> tuple[tuple[Decimal, Decimal], ...]:
    pairs: list[tuple[Decimal, Decimal]] = []
    for item in _items(raw):
        pair = _items(item)
        if len(pair) != 2:
            message = "Each storage table entry must have exactly two values"
            raise ValueError(message)
        pairs.append((_decimal(pair[0]), _decimal(pair[1])))
    return tuple(pairs)


def _drawdown(raw: object) -> VolumeDrawdown | InitialStorageElevation:
    if isinstance(raw, dict) and "volume_m3" in raw:
        return VolumeDrawdown(_decimal(_object(cast("object", raw), {"volume_m3"})["volume_m3"]))
    return InitialStorageElevation(_decimal(_object(cast("object", raw), {"elevation_m"})["elevation_m"]))


def _elevation_storage(raw: object) -> StorageElevationTable | StorageElevationFormula:
    if isinstance(raw, dict) and "pairs" in raw:
        return StorageElevationTable(_storage_pairs(_object(cast("object", raw), {"pairs"})["pairs"]))
    formula = _object(cast("object", raw), {"a", "b", "zero_storage_elevation_m"})
    return StorageElevationFormula(
        _decimal(formula["a"]), _decimal(formula["b"]), _decimal(formula["zero_storage_elevation_m"])
    )


def _storage(raw: object) -> Storage:
    fields = {"identifier", "kind", "label"}
    parametric = False
    if isinstance(raw, dict):
        data = cast("dict[object, object]", raw)
        parametric = data.get("kind") == "parametric"
        fields.update(key for key in ("drawdown", "elevation_storage") if key in data)
    fields.update({"ks", "ms"} if parametric else {"storage_discharge"})
    record = _object(cast("object", raw), fields)
    return Storage(
        _field_str(record, "identifier"),
        _field_str(record, "kind"),
        _field_str(record, "label"),
        _storage_pairs(record["storage_discharge"]) if not parametric else (),
        _decimal(record["ks"]) if parametric else None,
        _decimal(record["ms"]) if parametric else None,
        _drawdown(record["drawdown"]) if "drawdown" in record else None,
        _elevation_storage(record["elevation_storage"]) if "elevation_storage" in record else None,
    )


def _catchment(raw: object) -> CatchmentModel:
    fields = {"title", "subareas", "reaches", "controls", "print_locations", "storages"}
    if isinstance(raw, dict):
        fields.update(key for key in ("reach_mode", "unprinted_outlet_node") if key in raw)
    record = _object(cast("object", raw), fields)
    mode = _string(record.get("reach_mode", "implicit_natural"))
    if mode not in ("implicit_natural", "explicit_reach_types"):
        message = "Unknown reach encoding mode"
        raise ValueError(message)
    return CatchmentModel(
        _field_str(record, "title"),
        tuple(_subarea(item) for item in _items(record["subareas"])),
        tuple(_reach(item) for item in _items(record["reaches"])),
        tuple(_control(item) for item in _items(record["controls"])),
        tuple(_print_location(item) for item in _items(record["print_locations"])),
        tuple(_storage(item) for item in _items(record["storages"])),
        ReachMode(mode),
        _integer_field(record, "unprinted_outlet_node") if "unprinted_outlet_node" in record else None,
    )


def _storm(raw: object) -> StormModel:
    fields = {
        "title",
        "timestep_hours",
        "calculation_increments",
        "start_increment",
        "percentages",
        "depths_mm",
        "subarea_ids",
        "pluviograph_count",
        "isa_count",
        "burst_count",
    }
    if isinstance(raw, dict):
        if "pattern_basis" in raw:
            fields.add("pattern_basis")
        if "preburst_bins" in raw:
            fields.add("preburst_bins")
    record = _object(cast("object", raw), fields)
    basis = _string(record.get("pattern_basis", "percent_of_depth"))
    if basis not in ("percent_of_depth", "relative_weights", "combined_preburst_percent"):
        message = "Unknown temporal pattern basis"
        raise ValueError(message)
    return StormModel(
        _field_str(record, "title"),
        _decimal(record["timestep_hours"]),
        _integer_field(record, "calculation_increments"),
        _integer_field(record, "start_increment"),
        tuple(_decimal(item) for item in _items(record["percentages"])),
        tuple(_decimal(item) for item in _items(record["depths_mm"])),
        tuple(_string(item) for item in _items(record["subarea_ids"])),
        _integer_field(record, "pluviograph_count"),
        _integer_field(record, "isa_count"),
        _integer_field(record, "burst_count"),
        PatternBasis(basis),
        _integer_field(record, "preburst_bins") if "preburst_bins" in record else 0,
    )


def from_dict(raw: dict[str, Any]) -> RorbModel:
    """Reject unknown schema fields/units instead of constructing a partial model."""
    data = _object(raw, {"schema_version", "kind", "units", "model"})
    if type(data["schema_version"]) is not int or data["schema_version"] != SCHEMA_VERSION:
        message = "Unknown RORB JSON schema version"
        raise ValueError(message)
    kind = _field_str(data, "kind")
    if kind not in ("parameters", "catchment", "storm", "run"):
        message = "Unknown RORB JSON model kind"
        raise ValueError(message)
    body = data["model"]
    if kind == "parameters":
        model: RorbModel = _params(body)
    elif kind == "catchment":
        model = _catchment(body)
    elif kind == "storm":
        model = _storm(body)
    else:
        d = _object(body, {"parameters", "catchment", "storm"})
        model = RunModel(_params(d["parameters"]), _catchment(d["catchment"]), _storm(d["storm"]))
    loss_model = (
        model.parameters.loss_model
        if isinstance(model, RunModel)
        else (model.loss_model if isinstance(model, ParameterSet) else 1)
    )
    if data["units"] != _units(kind, loss_model):
        message = "RORB JSON units do not match the explicit model unit contract"
        raise ValueError(message)
    return model


def from_json(text: str) -> RorbModel:
    """Load only an explicit interchange schema; JSON cannot silently carry NaN."""

    def reject_constant(value: str) -> None:
        message = f"Nonstandard JSON constant: {value}"
        raise ValueError(message)

    decoded: object = json.loads(text, parse_constant=reject_constant)
    if not isinstance(decoded, dict):
        message = "RORB JSON root must be an object"
        raise TypeError(message)
    return from_dict(cast("dict[str, Any]", decoded))
