"""Immutable, source-independent RORB input models and versioned JSON interchange.

The models describe source semantics, not permission to execute a native engine.
All file-boundary numbers are Decimal; no implicit float conversion occurs here.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import IntEnum, StrEnum
from itertools import pairwise
from typing import Any, Literal, TypeVar, cast

from ._json import decode_json
from .rorb_readers.reader_types import exact_number

_NATIVE_CODE_T = TypeVar("_NATIVE_CODE_T", bound=IntEnum)

SCHEMA_VERSION = 1


class LossMode(IntEnum):
    INITIAL_CONTINUING = 1
    INITIAL_RUNOFF_COEFFICIENT = 2


# RORB Version 6 User Manual, special-storage form and Table 5-2.
MAX_FIXED_OUTLETS = 100


class ControlCode(IntEnum):
    SOURCE = 1
    ADD_SOURCE = 2
    STORE_BRANCH = 3
    JOIN_BRANCH = 4
    ROUTE_REACH = 5
    ROUTE_STORAGE = 6
    PRINT = 7
    TRANSLATE = 8
    CHANNEL_IO = 9
    SOURCE_DIAGNOSTICS = 11
    ADD_SOURCE_DIAGNOSTICS = 12
    JOIN_BRANCH_DIAGNOSTICS = 14
    ROUTE_REACH_DIAGNOSTICS = 15
    ROUTE_STORAGE_DIAGNOSTICS = 16
    TRANSLATION_DIAGNOSTICS = 18
    CHANNEL_IO_DIAGNOSTICS = 19


FractionalControlCode = Literal["7.1", "7.2"]


# CMD reads the operand as a real before checking that it is integral.
MAX_TRANSLATION_INCREMENTS = 2**24


class ReachType(IntEnum):
    NATURAL = 1
    UNLINED = 2
    LINED = 3
    DROWNED = 4


class ReachMode(StrEnum):
    IMPLICIT_NATURAL = "implicit_natural"
    EXPLICIT_REACH_TYPES = "explicit_reach_types"
    IMPLICIT_UNLINED = "implicit_unlined"
    IMPLICIT_LINED = "implicit_lined"
    IMPLICIT_DROWNED = "implicit_drowned"

    @property
    def homogeneous_type(self) -> ReachType | None:
        """Reach type supplied by the header, or None for per-record types."""
        return {
            ReachMode.IMPLICIT_NATURAL: ReachType.NATURAL,
            ReachMode.IMPLICIT_UNLINED: ReachType.UNLINED,
            ReachMode.IMPLICIT_LINED: ReachType.LINED,
            ReachMode.IMPLICIT_DROWNED: ReachType.DROWNED,
        }.get(self)


class PatternBasis(StrEnum):
    PERCENT_OF_DEPTH = "percent_of_depth"
    RELATIVE_WEIGHTS = "relative_weights"
    COMBINED_PREBURST_PERCENT = "combined_preburst_percent"
    DIRECT_INTERVAL_DEPTH = "direct_interval_depth"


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
    reach_type: ReachType | int = ReachType.NATURAL
    slope_percent: Decimal | None = None

    def __post_init__(self) -> None:
        _identity(self.identifier, "Reach")
        reach_type = _native_code(self.reach_type, ReachType, "Unknown ordinary reach type")
        object.__setattr__(self, "reach_type", reach_type)
        _finite(self.length_km, "reach length", positive=reach_type != ReachType.NATURAL)
        if reach_type in (ReachType.UNLINED, ReachType.LINED):
            if self.slope_percent is None:
                message = "Unlined/lined reaches require a slope in percent"
                raise ValueError(message)
            _finite(self.slope_percent, "reach slope")
        elif self.slope_percent is not None:
            message = "Natural/drowned reaches do not take a slope operand"
            raise ValueError(message)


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
class FreeWeir:
    """One free spillway on the elevation-storage datum."""

    crest_m: Decimal
    length_m: Decimal
    coefficient: Decimal

    def __post_init__(self) -> None:
        if type(self.crest_m) is not Decimal or not self.crest_m.is_finite():
            message = "Weir crest elevation must be finite"
            raise ValueError(message)
        _finite(self.length_m, "Weir length", positive=True)
        _finite(self.coefficient, "Weir coefficient", positive=True)


@dataclass(frozen=True, slots=True)
class PipeOutlet:
    """One group of identical circular pipes with common entrance and bend losses."""

    length_m: Decimal
    slope_percent: Decimal
    invert_m: Decimal
    count: int
    diameter_m: Decimal
    entrance_loss: Decimal
    bend_loss: Decimal

    def __post_init__(self) -> None:
        _finite(self.length_m, "Pipe length", positive=True)
        _finite(self.slope_percent, "Pipe slope", positive=True)
        _finite(self.diameter_m, "Pipe diameter", positive=True)
        _finite(self.entrance_loss, "Pipe entrance loss")
        _finite(self.bend_loss, "Pipe bend loss")
        if (
            type(self.invert_m) is not Decimal
            or not self.invert_m.is_finite()
            or type(self.count) is not int
            or self.count < 1
        ):
            message = "Pipe outlet needs a finite invert and a positive pipe count"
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

    weir: FreeWeir | None = None
    pipe: PipeOutlet | None = None
    additional_weirs: tuple[FreeWeir, ...] = ()
    additional_pipes: tuple[PipeOutlet, ...] = ()

    def __post_init__(self) -> None:
        _identity(self.identifier, "Storage")
        _identity(self.kind, "Storage kind")
        if self.kind in ("tabulated", "parametric", "weir"):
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
        self._validate_weir()
        self._validate_initial_elevation()

    def _validate_weir(self) -> None:
        if self.kind == "weir":
            if self.weir is None or self.ks is not None or self.ms is not None or self.storage_discharge:
                message = "Weir storage requires a free spillway definition"
                raise ValueError(message)
            if self.additional_pipes and self.pipe is None:
                message = "Additional pipe groups require a first pipe group"
                raise ValueError(message)
        elif self.weir is not None or self.pipe is not None or self.additional_weirs or self.additional_pipes:
            message = "Only weir storage can carry a free spillway definition"
            raise ValueError(message)

    def _validate_initial_elevation(self) -> None:
        if not isinstance(self.drawdown, InitialStorageElevation):
            return
        relation = self.elevation_storage
        initial = self.drawdown.elevation_m
        if isinstance(relation, StorageElevationFormula):
            if initial < relation.zero_storage_elevation_m:
                message = "Initial elevation is below the elevation-storage formula datum"
                raise ValueError(message)
            if self.weir is not None:
                outlet = self.weir.crest_m if self.pipe is None else self.pipe.invert_m
                below_cease_to_flow = initial < outlet
            elif self.storage_discharge:
                storage = relation.a * (initial - relation.zero_storage_elevation_m) ** relation.b
                below_cease_to_flow = storage < self.storage_discharge[0][0]
            else:
                below_cease_to_flow = False
        elif isinstance(relation, StorageElevationTable):
            cease_to_flow_m3 = self.storage_discharge[0][0] if self.storage_discharge else Decimal(0)
            if self.weir is not None:
                outlet = self.weir.crest_m if self.pipe is None else self.pipe.invert_m
                cease_to_flow_m3 = relation.volume_at(outlet)
                if self.pipe is None:
                    # The fixed free-weir profile uses the first table volume for
                    # initial levels below the table, as observed in CMD 6.44.
                    initial = max(initial, relation.pairs[0][0])
            below_cease_to_flow = relation.volume_at(initial) < cease_to_flow_m3
        else:
            message = "Initial elevation requires an elevation-storage relation"
            raise TypeError(message)
        if not below_cease_to_flow:
            message = "Initial elevation must represent storage below cease-to-flow"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class PrintLocation:
    identifier: str
    label: str = ""

    def __post_init__(self) -> None:
        _identity(self.identifier, "Print location")


@dataclass(frozen=True, slots=True)
class ChannelIOFormula:
    """Discharge-dependent concentrated I/O in the documented a,b,c,d order."""

    a: Decimal
    b: Decimal
    c: Decimal
    d: Decimal

    def __post_init__(self) -> None:
        for value in (self.a, self.c, self.d):
            _finite(value, "Channel I/O formula a, c and d")
        if not self.b.is_finite():
            message = "Channel I/O threshold b must be finite"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class ChannelIOTable:
    """Ordered pairs of incoming discharge and requested transfer, both in m3/s."""

    pairs: tuple[tuple[Decimal, Decimal], ...]

    def __post_init__(self) -> None:
        if len(self.pairs) < 2 or self.pairs[0][1] != 0:
            message = "Channel I/O table requires at least two pairs and a zero transfer at the first point"
            raise ValueError(message)
        for discharge, transfer in self.pairs:
            _finite(discharge, "Channel I/O table discharge")
            _finite(transfer, "Channel I/O table transfer")
        if any(left[0] >= right[0] for left, right in pairwise(self.pairs)):
            message = "Channel I/O table discharges must strictly increase"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class ControlStep:
    code: ControlCode | Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 18, 19] | FractionalControlCode
    subarea_id: str | None = None
    reach_id: str | None = None
    print_id: str | None = None
    label: str = ""
    translation_increments: int | None = None
    channel_io_type: Literal[-1, 0, 1] | None = None
    channel_io_formula: ChannelIOFormula | None = None
    channel_io_table: ChannelIOTable | None = None
    channel_io_id: int = 0
    reuse_channel_io: bool = False
    channel_io_reaches: int = 0
    storage_id: str | None = None

    @property
    def requires_prescribed_hydrograph(self) -> bool:
        """Whether this control consumes the next supplied STM series."""
        return (
            self.channel_io_type is not None
            and not self.reuse_channel_io
            and self.channel_io_formula is None
            and self.channel_io_table is None
        )

    def __post_init__(self) -> None:
        code = (
            self.code
            if self.code in ("7.1", "7.2")
            else _native_code(self.code, ControlCode, f"Unsupported control code {self.code}")
        )
        object.__setattr__(self, "code", code)
        if (code in (6, 16)) != (self.storage_id is not None):
            message = "Only storage control code 6 or 16 requires a storage ID"
            raise ValueError(message)
        shift = self.translation_increments
        if code in (8, 18):
            if type(shift) is not int or abs(shift) > MAX_TRANSLATION_INCREMENTS:
                message = "Translation requires a signed integer increment count within the exact CMD input range"
                raise ValueError(message)
            if any(value is not None for value in (self.subarea_id, self.reach_id, self.print_id)):
                message = "Translation cannot reference a subarea, routing reach or physical print"
                raise ValueError(message)
        elif shift is not None:
            message = "Translation increments are only valid on code 8 or 18"
            raise ValueError(message)
        if code in (9, 19):
            if (
                type(self.channel_io_type) is not int
                or self.channel_io_type not in (-1, 0, 1)
                or any(value is not None for value in (self.subarea_id, self.reach_id, self.print_id))
            ):
                message = "Channel I/O needs a type flag of -1, 0 or 1"
                raise ValueError(message)
            _validate_channel_io_definition(self)
        elif (
            self.channel_io_id
            or self.reuse_channel_io
            or self.channel_io_reaches
            or any(item is not None for item in (self.channel_io_type, self.channel_io_formula, self.channel_io_table))
        ):
            message = "Only codes 9 and 19 accept a channel I/O flag"
            raise ValueError(message)


def _validate_channel_io_definition(step: ControlStep) -> None:
    if type(step.channel_io_reaches) is not int or step.channel_io_reaches < -1:
        message = "Channel I/O reach count must be zero, positive or -1"
        raise ValueError(message)
    if step.channel_io_reaches and (step.channel_io_type == -1 or (step.channel_io_id and not step.reuse_channel_io)):
        message = "Distributed channel I/O cannot store a hydrograph or continue onto an effluent branch"
        raise ValueError(message)
    if step.channel_io_formula is not None and step.channel_io_table is not None:
        message = "Channel I/O can have one discharge transfer definition"
        raise ValueError(message)
    if type(step.channel_io_id) is not int or type(step.reuse_channel_io) is not bool:
        message = "Channel I/O storage requires an integer ID and boolean reuse indicator"
        raise ValueError(message)
    if step.reuse_channel_io:
        if (
            not step.channel_io_id
            or step.channel_io_type == -1
            or any(item is not None for item in (step.channel_io_formula, step.channel_io_table))
        ):
            message = "Flag 2 requires a prior nonzero hydrograph ID and cannot define a second transfer"
            raise ValueError(message)
        return
    if step.channel_io_type == -1 and not step.channel_io_id:
        message = "Effluent-first diversion requires a nonzero ID to store the main hydrograph"
        raise ValueError(message)
    if not step.requires_prescribed_hydrograph and (not step.label.strip() or len(step.label) > 28):
        message = "Discharge-dependent channel I/O requires a 1 to 28 character location"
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
    reach_mode: (
        ReachMode
        | Literal["implicit_natural", "explicit_reach_types", "implicit_unlined", "implicit_lined", "implicit_drowned"]
    ) = ReachMode.IMPLICIT_NATURAL
    # Explicit terminal identity for the characterised GE 6.52 intermediate-only profile.
    # None retains the original final-code-7 contract.
    unprinted_outlet_node: int | None = None
    raw_excess_subarea_ids: tuple[str, ...] = ()
    formula_control_indices_one_based: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        try:
            mode = ReachMode(self.reach_mode)
        except (TypeError, ValueError) as exc:
            message = "Unknown reach encoding mode"
            raise ValueError(message) from exc
        object.__setattr__(self, "reach_mode", mode)
        validate_catchment(self)
        object.__setattr__(
            self,
            "formula_control_indices_one_based",
            tuple(
                index for index, control in enumerate(self.controls, start=1) if control.channel_io_formula is not None
            ),
        )


def _validate_code11_layout(model: CatchmentModel) -> None:
    """Only the observed first-source, single-terminal-print diagnostic layout is admitted."""
    codes = tuple(step.code for step in model.controls)
    if 11 not in codes:
        return
    if (
        model.reach_mode != "implicit_natural"
        or codes[0] != 11
        or codes.count(11) != 1
        or any(code in (2, 12, 14, 15) for code in codes)
        or codes.count(7) != 1
        or codes[-1] != 7
    ):
        message = (
            "Code 11 requires one first-source diagnostic control and one terminal code-7 in implicit natural mode"
        )
        raise ValueError(message)


def _has_gauged_free_weir_layout(model: CatchmentModel) -> bool:
    """Identify the single dummy gauge and tabulated free-weir control layout."""
    return (
        len(model.storages) == 1
        and model.storages[0].weir is not None
        and model.storages[0].pipe is None
        and isinstance(model.storages[0].elevation_storage, StorageElevationTable)
        and sum(step.code == "7.2" for step in model.controls) == 1
        and all(step.code in (1, 2, 3, 4, 5, 6, 7, 16, "7.2") for step in model.controls)
    )


def _validate_unprinted_outlet(model: CatchmentModel) -> None:
    """Require the bounded intermediate print layout and an explicit physical terminal."""
    node = model.unprinted_outlet_node
    if node is None:
        return
    gauged_storage = model.controls[-1].code == 5 and _has_gauged_free_weir_layout(model)
    no_print = not model.print_locations and all(step.code in (1, 2, 3, 4, 5) for step in model.controls)
    if (
        type(node) is not int
        or node <= 0
        or model.reach_mode != "implicit_natural"
        or (len(model.print_locations) != 1 and not (gauged_storage or no_print))
        or model.controls[-1].code == 7
        or any(reach.length_km <= 0 for reach in model.reaches)
        or any(area.impervious_fraction != 0 for area in model.subareas)
    ):
        message = "Unprinted outlet requires one intermediate print and an explicit positive natural-reach terminal"
        raise ValueError(message)


def _bind_channel_io_membership(step: ControlStep, running: set[str] | None, stored_ids: set[int]) -> set[str] | None:
    if step.reuse_channel_io:
        if step.channel_io_id not in stored_ids:
            message = f"Unresolved channel I/O hydrograph ID {step.channel_io_id}"
            raise ValueError(message)
        if step.channel_io_type == 1 and running is None and not step.channel_io_reaches:
            # CMD treats the recovered flow as its own branch boundary for dav.
            return set()
    if step.channel_io_reaches:
        return running
    if running is None:
        message = "Concentrated channel I/O requires an existing running hydrograph"
        raise ValueError(message)
    if step.channel_io_id and not step.reuse_channel_io:
        if step.channel_io_id in stored_ids:
            message = f"Duplicate stored channel I/O hydrograph ID {step.channel_io_id}"
            raise ValueError(message)
        stored_ids.add(step.channel_io_id)
    return running


def _validate_distributed_channel_io(model: CatchmentModel) -> None:
    reached = end = 0
    for step in model.controls:
        if step.code in (1, 2, 5, 11, 12, 15):
            reached += 1
        count = step.channel_io_reaches
        if not count:
            continue
        if reached < end:
            message = "Distributed channel I/O reach populations overlap"
            raise ValueError(message)
        end = len(model.reaches) if count == -1 else min(reached + count, len(model.reaches))
        if reached >= end:
            message = "Distributed channel I/O requires at least one remaining reach"
            raise ValueError(message)
        if not any(reach.length_km > 0 for reach in model.reaches[reached:end]):
            message = "Distributed channel I/O requires positive total reach length"
            raise ValueError(message)


def _validate_raw_excess_selection(model: CatchmentModel) -> None:
    selected = set(model.raw_excess_subarea_ids)
    if model.raw_excess_subarea_ids != tuple(area.identifier for area in model.subareas if area.identifier in selected):
        message = "Raw rainfall-excess selections must be distinct known subareas in computational order"
        raise ValueError(message)


def _is_prescribed_only_catchment(model: CatchmentModel) -> bool:
    """Recognise ordered area-free networks driven by prescribed inflows."""
    if model.subareas or not model.controls:
        return False
    inlet = model.controls[0]
    if not inlet.requires_prescribed_hydrograph or inlet.channel_io_type != 1 or inlet.channel_io_reaches:
        return False
    return (
        all(step.code in (3, 4, 5, 6, 7, 8, 9, 16, 18) for step in model.controls)
        and all(
            step.requires_prescribed_hydrograph
            and step.channel_io_type == 1
            and not step.channel_io_reaches
            and not step.channel_io_id
            for step in model.controls
            if step.code == 9
        )
        and all(reach.length_km > 0 for reach in model.reaches)
        and model.unprinted_outlet_node is None
        and bool(model.reaches or model.storages)
    )


def validate_catchment(model: CatchmentModel) -> None:  # noqa: C901 -- explicit stack-machine validation
    """Validate the supported stack machine and one-to-one source/reach identity order."""
    prescribed_only = _is_prescribed_only_catchment(model)
    if (
        not model.title.strip()
        or not model.controls
        or (not prescribed_only and (not model.subareas or not model.reaches))
    ):
        message = "Catchment requires a title, subareas, reaches and controls"
        raise ValueError(message)
    homogeneous = ReachMode(model.reach_mode).homogeneous_type
    if homogeneous is not None and any(reach.reach_type != homogeneous for reach in model.reaches):
        message = "Reach type differs from the homogeneous catchment mode"
        raise ValueError(message)
    _validate_code11_layout(model)
    _validate_unprinted_outlet(model)
    _validate_distributed_channel_io(model)
    _validate_raw_excess_selection(model)
    if model.controls and model.controls[-1].code == "7.2" and sum(step.code == "7.2" for step in model.controls) != 2:
        message = "A terminal dummy gauge requires one intermediate dummy gauge"
        raise ValueError(message)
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
    if any(storage.kind not in ("tabulated", "parametric", "weir") for storage in model.storages):
        message = "The fixed storage source relationship is uncharacterised"
        raise ValueError(message)
    areas = tuple(area.identifier for area in model.subareas)
    reaches = tuple(reach.identifier for reach in model.reaches)
    prints = tuple(point.identifier for point in model.print_locations)
    area_cursor = reach_cursor = print_cursor = storage_cursor = 0
    running: set[str] | None = None
    stack: list[set[str]] = []
    stored_io_ids: set[int] = set()
    for step in model.controls:
        if step.code in (1, 2, 11, 12):
            if (
                area_cursor >= len(areas)
                or reach_cursor >= len(reaches)
                or step.subarea_id != areas[area_cursor]
                or step.reach_id != reaches[reach_cursor]
                or step.print_id is not None
            ):
                message = f"Code {step.code} must consume the next subarea and reach exactly once"
                raise ValueError(message)
            if step.code in (2, 12) and running is None:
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
        elif step.code in (5, 15):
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
        elif step.code in (4, 14):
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
        elif step.code in (9, 19):
            if prescribed_only and running is None:
                running = set()
            running = _bind_channel_io_membership(step, running, stored_io_ids)
        elif step.code in (7, "7.1", "7.2"):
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
        elif step.code in (8, 18):
            if running is None:
                message = "Translation requires a running hydrograph"
                raise ValueError(message)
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
        or (model.unprinted_outlet_node is None and model.controls[-1].code not in (7, "7.1", "7.2"))
    ):
        message = "Unbalanced catchment vector or missing final complete outlet print"
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class DirectDepthStorm:
    """Single uniform DESIGN hyetograph, in mm per interval (not weights).

    This format-only model fixes one burst, one pluviograph (Pluviograph 1),
    uniform rainfall flag 0 and start increment zero. The observed variant
    preserves three gauge tables on a shared clock. Catchment binding and
    numerical support are checked separately.
    """

    title: str
    timestep_hours: Decimal
    calculation_increments: int
    interval_depths_mm: tuple[Decimal, ...]
    start_increment: int = 0
    observations: tuple[ObservedHydrograph, ...] = ()
    mode: Literal["DESIGN", "FIT"] = "DESIGN"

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
        if self.mode == "FIT":
            if len(self.observations) != 1 or self.observations[0].start_increment > self.calculation_increments:
                message = "Direct FIT requires one observed series overlapping the run grid"
                raise ValueError(message)
        elif self.observations and (
            len(self.observations) != 3
            or len({item.label.casefold() for item in self.observations}) != 3
            or len({(item.start_increment, item.finish_increment) for item in self.observations}) != 1
            or any(item.finish_increment > self.calculation_increments for item in self.observations)
        ):
            message = "Direct observed DESIGN requires three distinct gauges on one grid within the run horizon"
            raise ValueError(message)

    @property
    def finish_increment(self) -> int:
        """Right edge of the last rainfall interval, not the routing horizon."""
        return self.start_increment + len(self.interval_depths_mm)


@dataclass(frozen=True, slots=True)
class PrescribedHydrograph:
    """Input series in m3/s, starting at a zero-based calculation increment."""

    label: str
    start_increment: int
    discharge_m3_s: tuple[Decimal, ...]

    def __post_init__(self) -> None:
        _identity(self.label, "Prescribed hydrograph")
        if len(self.label) > 28:
            message = "Prescribed hydrograph label exceeds 28 characters"
            raise ValueError(message)
        if type(self.start_increment) is not int or self.start_increment < 0 or len(self.discharge_m3_s) < 2:
            message = "Prescribed hydrograph requires at least two ordinates and a nonnegative start increment"
            raise ValueError(message)
        for value in self.discharge_m3_s:
            _finite(value, "Prescribed discharge")

    @property
    def finish_increment(self) -> int:
        """Last increment at which an ordinate is supplied."""
        return self.start_increment + len(self.discharge_m3_s) - 1


@dataclass(frozen=True, slots=True)
class ObservedHydrograph:
    """Original fixed-grid discharge in m?/s, inclusive of both endpoints."""

    label: str
    start_increment: int
    finish_increment: int
    discharge_m3_s: tuple[Decimal, ...]

    def __post_init__(self) -> None:
        if (
            not self.label.strip()
            or type(self.start_increment) is not int
            or type(self.finish_increment) is not int
            or not 0 <= self.start_increment <= self.finish_increment <= 1_000_000
            or len(self.discharge_m3_s) != self.finish_increment - self.start_increment + 1
        ):
            message = "Observed hydrograph requires a name and exact inclusive start/finish grid"
            raise ValueError(message)
        for discharge in self.discharge_m3_s:
            _finite(discharge, "observed discharge")


@dataclass(frozen=True, slots=True)
class StormModel:
    """Supplied storm bound to ordered catchment subareas.

    Direct interval depths apply uniformly. Other rainfall retains its source
    pattern basis and one total depth per ordered subarea.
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
    prescribed_hydrographs: tuple[PrescribedHydrograph, ...] = ()
    observed_hydrograph: ObservedHydrograph | None = None
    mode: Literal["DESIGN", "FIT", "TEST"] = "DESIGN"
    additional_observed_hydrographs: tuple[ObservedHydrograph, ...] = ()
    interval_depths_mm: tuple[Decimal, ...] = ()

    def direct_depth_storm(self) -> DirectDepthStorm | None:
        """Recover the uniform wire model when the rainfall is in mm per interval."""
        if not self.interval_depths_mm:
            return None
        return DirectDepthStorm(
            self.title,
            self.timestep_hours,
            self.calculation_increments,
            self.interval_depths_mm,
            self.start_increment,
            self.observations,
            "FIT" if self.mode == "FIT" else "DESIGN",
        )

    @property
    def observations(self) -> tuple[ObservedHydrograph, ...]:
        """Observed hydrographs in source gauge order."""
        first = self.observed_hydrograph
        return () if first is None else (first, *self.additional_observed_hydrographs)

    def __post_init__(self) -> None:
        try:
            basis = PatternBasis(self.pattern_basis)
        except (TypeError, ValueError) as exc:
            message = "Unknown temporal pattern basis"
            raise ValueError(message) from exc
        object.__setattr__(self, "pattern_basis", basis)
        validate_storm(self)


def matches_filtered_dry_burst(
    timestep_hours: Decimal | float, preburst_bins: int, burst_weights: tuple[Decimal, ...] | tuple[float, ...]
) -> bool:
    """Recognise the characterised written suffix after a known dry prefix."""
    weight = Decimal("5.56") if isinstance(timestep_hours, Decimal) else 5.56
    return timestep_hours == 0.5 and preburst_bins == 48 and burst_weights == (weight,) * 24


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
        burst_weights = model.percentages[model.preburst_bins :]
        burst = sum(burst_weights, Decimal(0))
        valid_burst = (
            matches_filtered_dry_burst(model.timestep_hours, model.preburst_bins, burst_weights)
            if prefix == 0
            else abs(burst - Decimal(100)) <= Decimal("0.05")
        )
        if not valid_burst:
            message = (
                "Dry pre-burst requires the characterised filtered pattern"
                if prefix == 0
                else "Combined pre-burst requires positive preceding weights and a full 100% burst segment"
            )
            raise ValueError(message)
    else:
        message = "Unknown temporal pattern basis"
        raise ValueError(message)
    if model.pattern_basis != "combined_preburst_percent" and model.preburst_bins != 0:
        message = "Only an authenticated combined pre-burst storm may store a pre-burst split"
        raise ValueError(message)


def validate_storm(model: StormModel) -> None:
    if model.direct_depth_storm() is not None:
        _validate_direct_rainfall_binding(model)
        return
    if model.mode not in ("DESIGN", "FIT", "TEST") or (
        (model.mode != "DESIGN" or model.additional_observed_hydrographs) and model.observed_hydrograph is None
    ):
        message = "FIT and TEST require an observed hydrograph"
        raise ValueError(message)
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
    if (model.pluviograph_count, model.isa_count, model.burst_count) not in ((0, 1, 1), (1, 1, 1)):
        message = "Only one explicit DESIGN pluviograph, ISA and burst or prescribed-only DESIGN is characterised"
        raise ValueError(message)
    if model.observed_hydrograph is not None and (model.pluviograph_count != 1 or model.prescribed_hydrographs):
        message = "Observed DESIGN requires rainfall and cannot also consume prescribed hydrographs"
        raise ValueError(message)
    if model.pluviograph_count == 0:
        _validate_prescribed_only_storm(model)
    else:
        _validate_storm_rainfall(model)
    if any(item.finish_increment > model.calculation_increments for item in model.prescribed_hydrographs):
        message = "Prescribed hydrograph extends beyond the calculation horizon"
        raise ValueError(message)


def _validate_direct_rainfall_binding(model: StormModel) -> None:
    if (
        not model.subarea_ids
        or any(type(count) is not int for count in (model.pluviograph_count, model.isa_count, model.burst_count))
        or (model.pluviograph_count, model.isa_count, model.burst_count) != (1, 1, 1)
        or model.mode not in ("DESIGN", "FIT")
        or model.pattern_basis != PatternBasis.DIRECT_INTERVAL_DEPTH
        or type(model.preburst_bins) is not int
        or (model.observed_hydrograph is None and bool(model.additional_observed_hydrographs))
        or any(
            (
                model.percentages,
                model.depths_mm,
                model.preburst_bins,
                model.prescribed_hydrographs,
            )
        )
    ):
        message = "Uniform direct DESIGN requires one burst and ISA, rainfall subareas and interval depths alone"
        raise ValueError(message)
    _distinct(model.subarea_ids, "storm subarea")
    for name in model.subarea_ids:
        _identity(name, "Storm subarea")


def _validate_prescribed_only_storm(model: StormModel) -> None:
    """No rainfall records; inlet timing and initial flow are method-specific."""
    if (
        not model.prescribed_hydrographs
        or any((model.percentages, model.depths_mm, model.subarea_ids, model.start_increment, model.preburst_bins))
        or model.pattern_basis != PatternBasis.PERCENT_OF_DEPTH
    ):
        message = "Prescribed-only DESIGN requires prescribed hydrographs and no rainfall records"
        raise ValueError(message)


def _validate_storm_rainfall(model: StormModel) -> None:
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

    @property
    def uses_distributed_direct_design(self) -> bool:
        """A supplied direct DESIGN event with separate observed-gauge parameters."""
        return bool(
            self.storm.mode == "DESIGN"
            and self.storm.interval_depths_mm
            and len(self.storm.observations) == 3
            and not self.parameters.lumped_kc
        )

    @property
    def interstation_boundary(self) -> int | None:
        """Zero-based index of the dummy gauging control in the bounded serial vector."""
        return next(iter(self.interstation_boundaries), None)

    @property
    def interstation_boundaries(self) -> tuple[int, ...]:
        """Zero-based indices of the dummy gauges in computational order."""
        include_observed = self.uses_distributed_direct_design or (
            self.storm.mode != "DESIGN" and bool(self.storm.additional_observed_hydrographs)
        )
        return tuple(
            index
            for index, step in enumerate(self.catchment.controls)
            if index + 1 < len(self.catchment.controls)
            and (step.code == "7.2" or (include_observed and step.code == "7.1"))
        )

    def __post_init__(self) -> None:
        boundaries = self.interstation_boundaries
        if boundaries:
            _validate_interstation_profile(self, boundaries)
        expected_isa_count = len(boundaries) + 1 if boundaries else self.storm.isa_count
        if self.parameters.num_isa != expected_isa_count or self.parameters.num_bursts != self.storm.burst_count:
            message = "Parameter ISA/burst counts differ from explicit storm mappings"
            raise ValueError(message)
        if tuple(item.identifier for item in self.catchment.subareas) != self.storm.subarea_ids:
            message = "Storm depth source order/IDs differ from catchment subarea order"
            raise ValueError(message)
        if bool(self.catchment.subareas) != bool(self.storm.pluviograph_count):
            message = "Area-free catchment requires a prescribed-only DESIGN storm"
            raise ValueError(message)
        prescribed = sum(step.requires_prescribed_hydrograph for step in self.catchment.controls)
        if prescribed != len(self.storm.prescribed_hydrographs):
            message = "Prescribed hydrograph count differs from channel I/O controls in source order"
            raise ValueError(message)
        _validate_observed_profile(self)


def _branched_gauging_translation(model: RunModel) -> bool:
    """Bound the translated gauge layout with a parked branch at the middle site."""
    controls = model.catchment.controls
    shifts = tuple((step.code, step.translation_increments) for step in controls if step.code in (8, 18))
    if shifts != ((8, 2),) or any(reach.reach_type != ReachType.NATURAL for reach in model.catchment.reaches):
        return False
    sites: list[tuple[int | FractionalControlCode, int]] = []
    depth = 0
    for step in controls:
        if step.code == 3:
            depth += 1
        elif step.code == 4:
            depth -= 1
        elif step.code == 8 and (len(sites) != 1 or depth < 1):
            return False
        elif step.print_id is not None:
            sites.append((step.code, depth))
    match model.storm.mode:
        case "DESIGN":
            if model.uses_distributed_direct_design:
                return sites == [("7.1", 0), ("7.1", 1), ("7.1", 0)]
            return sites == [(7, 0), ("7.2", 1), (7, 0)]
        case "TEST":
            return sites == [("7.1", 0), ("7.1", 1), ("7.1", 0)]
        case _:
            return False


def _validate_observed_profile(model: RunModel) -> None:
    catchment, storm = model.catchment, model.storm
    gauges = tuple(step for step in catchment.controls if step.code == "7.1")
    observed = storm.observations
    if storm.interval_depths_mm and observed:
        if (
            len(gauges) != len(observed)
            or gauges[-1] != catchment.controls[-1]
            or tuple(gauge.print_id for gauge in gauges) != tuple(site.identifier for site in catchment.print_locations)
        ):
            message = "Direct observed DESIGN requires three ordered code-7.1 print bindings including the terminal"
            raise ValueError(message)
        return
    allowed_codes = (1, 2, 3, 4, 5, "7.1", 8) if _branched_gauging_translation(model) else (1, 2, 3, 4, 5, "7.1")
    if (gauges or observed) and (
        len(gauges) != len(observed)
        or not gauges
        or gauges[-1] != catchment.controls[-1]
        or len(catchment.print_locations) != len(gauges)
        or (storm.mode == "DESIGN" and len(gauges) != 1)
        or any(point.label for point in catchment.print_locations)
        or any(item.start_increment > storm.calculation_increments for item in observed)
        or len({item.label.casefold() for item in observed}) != len(observed)
        or any(step.code not in allowed_codes for step in catchment.controls)
        or any(reach.reach_type != ReachType.NATURAL for reach in catchment.reaches)
        or catchment.raw_excess_subarea_ids
        or storm.prescribed_hydrographs
    ):
        message = "Observed DESIGN requires one terminal code 7.1; FIT/TEST require matched ordered 7.1 records"
        raise ValueError(message)


def _supports_cross_boundary_inflow(model: RunModel, codes: tuple[int | str, ...]) -> bool:
    """The two-area serial DESIGN profile with one prescribed input witnessed in #397."""
    catchment, storm = model.catchment, model.storm
    if codes != (1, 19, 2, "7.2", 2, 5, 7) or len(storm.prescribed_hydrographs) != 1:
        return False
    transfer = catchment.controls[1]
    (inflow,) = storm.prescribed_hydrographs
    return (
        storm.mode == "DESIGN"
        and storm.observed_hydrograph is None
        and 0 < inflow.start_increment <= inflow.finish_increment <= storm.calculation_increments
        and transfer.requires_prescribed_hydrograph
        and transfer.channel_io_type == 1
        and transfer.channel_io_reaches == 2
        and catchment.reach_mode == ReachMode.EXPLICIT_REACH_TYPES
        and tuple(reach.reach_type for reach in catchment.reaches)
        == (ReachType.NATURAL, ReachType.UNLINED, ReachType.NATURAL, ReachType.LINED)
    )


def interstation_membership(
    catchment: CatchmentModel, stops: tuple[int, ...]
) -> tuple[tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]], ...]:
    """Assign each source and reach to the next gauge on its running branch."""
    source_ids = {area.identifier: index for index, area in enumerate(catchment.subareas, 1)}
    reach_ids = {reach.identifier: index for index, reach in enumerate(catchment.reaches, 1)}
    sources: list[int] = []
    reaches: list[int] = []
    upstream: list[int] = []
    stack: list[tuple[list[int], list[int], list[int]]] = []
    areas: list[tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]] = []
    # The lists belong to the running branch. A gauge consumes its unassigned
    # members and records its observation as the new upstream boundary.
    for index, step in enumerate(catchment.controls):
        if step.code == 3:
            stack.append((sources, reaches, upstream))
            sources, reaches, upstream = [], [], []
        elif step.code == 4:
            branch_sources, branch_reaches, branch_upstream = stack.pop()
            sources.extend(branch_sources)
            reaches.extend(branch_reaches)
            upstream.extend(branch_upstream)
        if step.subarea_id is not None:
            sources.append(source_ids[step.subarea_id])
        if step.reach_id is not None:
            reaches.append(reach_ids[step.reach_id])
        if index in stops:
            if not sources or not reaches:
                message = "Each interstation area needs local rainfall and routing"
                raise ValueError(message)
            areas.append((tuple(sorted(sources)), tuple(sorted(reaches)), tuple(sorted(upstream))))
            sources, reaches, upstream = [], [], [len(areas) - 1]
    return tuple(areas)


def _validate_interstation_profile(model: RunModel, boundaries: tuple[int, ...]) -> None:
    """Check the supplied forcing and the supported interstation branch profile."""
    catchment, parameters, storm = model.catchment, model.parameters, model.storm
    codes = tuple(step.code for step in catchment.controls)
    distributed_direct = model.uses_distributed_direct_design
    observed = distributed_direct or (storm.mode != "DESIGN" and bool(storm.additional_observed_hydrographs))
    outlet_code = "7.1" if observed else 7
    allowed_codes = (1, 2, 3, 4, 5, "7.1") if observed else (1, 2, 3, 4, 5, 6, 9, 16, 19, "7.2")
    unprinted = catchment.unprinted_outlet_node is not None
    branched = _branched_gauging_translation(model)
    terminal_dummy = not observed and codes[-1] == "7.2"
    if branched:
        allowed_codes = (1, 2, 3, 4, 5, 8, 7, "7.1", "7.2")
    if terminal_dummy:
        outlet_code = "7.2"
        allowed_codes = (1, 3, 4, 5, 7, "7.2")
    if not observed and _has_gauged_free_weir_layout(catchment):
        allowed_codes = (*allowed_codes, 7)
        if unprinted:
            outlet_code = 5
    if (
        (observed and catchment.reach_mode != ReachMode.IMPLICIT_NATURAL and not branched)
        or (distributed_direct and (not branched or len(boundaries) != 2))
        or (terminal_dummy and catchment.reach_mode != ReachMode.IMPLICIT_NATURAL)
        or (unprinted and outlet_code != 5)
        or codes[0] != 1
        or codes[-1] != outlet_code
        or any(code not in allowed_codes for code in codes[:-1])
        or any(reach.length_km <= 0 for reach in catchment.reaches)
        or any(area.impervious_fraction != 0 for area in catchment.subareas)
        or (
            any(step.channel_io_reaches for step in catchment.controls)
            and not _supports_cross_boundary_inflow(model, codes)
        )
    ):
        message = "Code 7.2 requires positive pervious reaches and concentrated channel flows"
        raise ValueError(message)
    for start, stop in pairwise((-1, *boundaries, len(codes) - int(not unprinted))):
        segment = codes[start + 1 : stop]
        if not any(code in (1, 2) for code in segment) or (not branched and segment.count(3) != segment.count(4)):
            message = "Each interstation area needs a rainfall source and locally balanced branches"
            raise ValueError(message)
    _validate_interstation_site_names(catchment, storm, observed=observed, terminal_dummy=terminal_dummy)
    if (
        parameters.lumped_kc
        or parameters.loss_model != 1
        or any(item.m <= 0 for item in parameters.routing)
        or (storm.observed_hydrograph is not None and not observed)
        or catchment.raw_excess_subarea_ids
        or storm.start_increment != 0
        or (
            not distributed_direct
            and storm.pattern_basis != PatternBasis.PERCENT_OF_DEPTH
            and not (storm.mode == "DESIGN" and storm.pattern_basis == PatternBasis.RELATIVE_WEIGHTS)
            and not (
                storm.pattern_basis == PatternBasis.COMBINED_PREBURST_PERCENT
                and storm.timestep_hours == 1
                and storm.preburst_bins == 21
                and len(storm.percentages) == 45
                and len(boundaries) == 1
            )
        )
    ):
        message = "Code 7.2 requires distributed kc and IL/CL with positive m and one supported storm pattern"
        raise ValueError(message)


def _validate_interstation_site_names(
    catchment: CatchmentModel, storm: StormModel, *, observed: bool, terminal_dummy: bool
) -> None:
    names = (
        tuple(item.label for item in storm.observations)
        if observed
        else tuple(site.label for site in catchment.print_locations)
    )
    if terminal_dummy:
        dummy_ids = {step.print_id for step in catchment.controls if step.code == "7.2"}
        names = tuple(site.label for site in catchment.print_locations if site.identifier in dummy_ids)
    folded = {name.casefold() for name in names}
    if (
        any(not name or len(name) > 28 or name != " ".join(name.split()) for name in names)
        or len(folded) != len(names)
        or any(name.casefold() == "catchment outlet" for name in names[:-1])
    ):
        message = "Code 7.2 and the outlet require distinct native site names"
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


def _units(kind: str, loss_model: int, model: RorbModel) -> dict[str, str]:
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
    storm = model.storm if isinstance(model, RunModel) else model
    if isinstance(storm, StormModel) and storm.interval_depths_mm:
        common["interval_depth"] = "mm"
    elif kind in ("storm", "run"):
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


def _weir_data(weir: FreeWeir) -> dict[str, str]:
    return {"crest_m": str(weir.crest_m), "length_m": str(weir.length_m), "coefficient": str(weir.coefficient)}


def _pipe_data(pipe: PipeOutlet) -> dict[str, object]:
    return {
        "length_m": str(pipe.length_m),
        "slope_percent": str(pipe.slope_percent),
        "invert_m": str(pipe.invert_m),
        "count": pipe.count,
        "diameter_m": str(pipe.diameter_m),
        "entrance_loss": str(pipe.entrance_loss),
        "bend_loss": str(pipe.bend_loss),
    }


def storage_data(item: Storage) -> dict[str, object]:
    """Return the supplied storage and outlet definitions with exact decimal tokens."""
    data: dict[str, object] = {"identifier": item.identifier, "kind": item.kind, "label": item.label}
    if item.kind == "parametric":
        data.update(ks=str(item.ks), ms=str(item.ms))
    elif item.weir is not None:
        data["weir"] = _weir_data(item.weir)
    else:
        data["storage_discharge"] = [[str(s), str(q)] for s, q in item.storage_discharge]
    if item.pipe is not None:
        data["pipe"] = _pipe_data(item.pipe)
    if item.additional_weirs:
        data["additional_weirs"] = [_weir_data(weir) for weir in item.additional_weirs]
    if item.additional_pipes:
        data["additional_pipes"] = [_pipe_data(pipe) for pipe in item.additional_pipes]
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
            {
                "identifier": item.identifier,
                "length_km": str(item.length_km),
                "label": item.label,
                **({"reach_type": int(item.reach_type)} if item.reach_type != ReachType.NATURAL else {}),
                **({"slope_percent": str(item.slope_percent)} if item.slope_percent is not None else {}),
            }
            for item in model.reaches
        ],
        "controls": [
            {
                "code": item.code if isinstance(item.code, str) else int(item.code),
                **({"channel_io_id": item.channel_io_id} if item.channel_io_id else {}),
                **({"reuse_channel_io": True} if item.reuse_channel_io else {}),
                **({"channel_io_reaches": item.channel_io_reaches} if item.channel_io_reaches else {}),
                **(
                    {"channel_io_table": [[str(q), str(transfer)] for q, transfer in item.channel_io_table.pairs]}
                    if item.channel_io_table is not None
                    else {}
                ),
                "subarea_id": item.subarea_id,
                "reach_id": item.reach_id,
                "print_id": item.print_id,
                "label": item.label,
                **(
                    {"translation_increments": item.translation_increments}
                    if item.translation_increments is not None
                    else {}
                ),
                **({"channel_io_type": item.channel_io_type} if item.channel_io_type is not None else {}),
                **(
                    {
                        "channel_io_formula": [
                            str(item.channel_io_formula.a),
                            str(item.channel_io_formula.b),
                            str(item.channel_io_formula.c),
                            str(item.channel_io_formula.d),
                        ]
                    }
                    if item.channel_io_formula is not None
                    else {}
                ),
                **({"storage_id": item.storage_id} if item.storage_id is not None else {}),
            }
            for item in model.controls
        ],
        "print_locations": [{"identifier": item.identifier, "label": item.label} for item in model.print_locations],
        "storages": [storage_data(item) for item in model.storages],
        **({"reach_mode": str(model.reach_mode)} if model.reach_mode != "implicit_natural" else {}),
        **({"unprinted_outlet_node": model.unprinted_outlet_node} if model.unprinted_outlet_node is not None else {}),
        **({"raw_excess_subarea_ids": list(model.raw_excess_subarea_ids)} if model.raw_excess_subarea_ids else {}),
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
    if model.interval_depths_mm:
        data["interval_depths_mm"] = [str(value) for value in model.interval_depths_mm]
    if model.prescribed_hydrographs:
        data["prescribed_hydrographs"] = [
            {
                "label": item.label,
                "start_increment": item.start_increment,
                "discharge_m3_s": [str(value) for value in item.discharge_m3_s],
            }
            for item in model.prescribed_hydrographs
        ]
    if model.mode != "DESIGN":
        data["mode"] = model.mode
    if (observed := model.observed_hydrograph) is not None:
        data["observed_hydrograph"] = _observed_data(observed)
    if model.additional_observed_hydrographs:
        data["additional_observed_hydrographs"] = [
            _observed_data(item) for item in model.additional_observed_hydrographs
        ]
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
    return {"schema_version": SCHEMA_VERSION, "kind": kind, "units": _units(kind, loss_model, model), "model": body}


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
    if raw != raw.strip():
        message = "Invalid decimal string in JSON"
        raise ValueError(message)
    try:
        return exact_number(raw)
    except ValueError as exc:
        message = "Invalid decimal string in JSON"
        raise ValueError(message) from exc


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
    fields = {"identifier", "length_km", "label"}
    if isinstance(raw, dict):
        fields.update(key for key in ("reach_type", "slope_percent") if key in raw)
    record = _object(cast("object", raw), fields)
    return Reach(
        _field_str(record, "identifier"),
        _decimal(record["length_km"]),
        _field_str(record, "label"),
        _integer_field(record, "reach_type") if "reach_type" in record else ReachType.NATURAL,
        _decimal(record["slope_percent"]) if "slope_percent" in record else None,
    )


def _discharge_pair(raw: object) -> tuple[Decimal, Decimal]:
    values = _items(raw)
    if len(values) != 2:
        message = "Channel I/O table rows require a discharge and transfer pair"
        raise ValueError(message)
    return _decimal(values[0]), _decimal(values[1])


def _control_code(record: dict[str, object]) -> ControlCode | FractionalControlCode:
    raw_code = record["code"]
    if raw_code in ("7.1", "7.2"):
        return raw_code
    code = _integer_field(record, "code")
    if code not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 18, 19):
        message = "Unrecognised RORB computational control code"
        raise ValueError(message)
    return ControlCode(code)


def _control(raw: object) -> ControlStep:
    fields = {"code", "subarea_id", "reach_id", "print_id", "label"}
    if isinstance(raw, dict):
        fields.update(
            key
            for key in (
                "translation_increments",
                "storage_id",
                "channel_io_type",
                "channel_io_formula",
                "channel_io_table",
                "channel_io_id",
                "reuse_channel_io",
                "channel_io_reaches",
            )
            if key in raw
        )
    record = _object(cast("object", raw), fields)
    io_type = _integer_field(record, "channel_io_type") if "channel_io_type" in record else None
    if io_type not in (None, -1, 0, 1):
        message = "Invalid prescribed channel I/O type"
        raise ValueError(message)
    formula = None
    if "channel_io_formula" in record:
        values = tuple(_decimal(value) for value in _items(record["channel_io_formula"]))
        if len(values) != 4:
            message = "Channel I/O formula requires four parameters"
            raise ValueError(message)
        formula = ChannelIOFormula(*values)
    table = (
        ChannelIOTable(tuple(_discharge_pair(item) for item in _items(record["channel_io_table"])))
        if "channel_io_table" in record
        else None
    )
    return ControlStep(
        _control_code(record),
        _optional_str(record, "subarea_id"),
        _optional_str(record, "reach_id"),
        _optional_str(record, "print_id"),
        _field_str(record, "label"),
        translation_increments=(
            _integer_field(record, "translation_increments") if "translation_increments" in record else None
        ),
        channel_io_type=io_type,
        channel_io_formula=formula,
        channel_io_table=table,
        channel_io_id=_integer_field(record, "channel_io_id") if "channel_io_id" in record else 0,
        reuse_channel_io=_bool_field(record, "reuse_channel_io") if "reuse_channel_io" in record else False,
        channel_io_reaches=_integer_field(record, "channel_io_reaches") if "channel_io_reaches" in record else 0,
        storage_id=_field_str(record, "storage_id") if "storage_id" in record else None,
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


def _pipe_outlet(raw: object) -> PipeOutlet:
    record = _object(
        raw, {"length_m", "slope_percent", "invert_m", "count", "diameter_m", "entrance_loss", "bend_loss"}
    )
    return PipeOutlet(
        _decimal(record["length_m"]),
        _decimal(record["slope_percent"]),
        _decimal(record["invert_m"]),
        _integer_field(record, "count"),
        _decimal(record["diameter_m"]),
        _decimal(record["entrance_loss"]),
        _decimal(record["bend_loss"]),
    )


def _free_weir(raw: object) -> FreeWeir:
    values = _object(raw, {"crest_m", "length_m", "coefficient"})
    return FreeWeir(_decimal(values["crest_m"]), _decimal(values["length_m"]), _decimal(values["coefficient"]))


def _storage(raw: object) -> Storage:
    fields = {"identifier", "kind", "label"}
    parametric = False
    if isinstance(raw, dict):
        data = cast("dict[object, object]", raw)
        parametric = data.get("kind") == "parametric"
        fields.update(
            key
            for key in ("drawdown", "elevation_storage", "pipe", "additional_weirs", "additional_pipes")
            if key in data
        )
    weir_storage = isinstance(raw, dict) and cast("dict[object, object]", raw).get("kind") == "weir"
    fields.update({"ks", "ms"} if parametric else ({"weir"} if weir_storage else {"storage_discharge"}))
    record = _object(cast("object", raw), fields)
    return Storage(
        _field_str(record, "identifier"),
        _field_str(record, "kind"),
        _field_str(record, "label"),
        _storage_pairs(record["storage_discharge"]) if "storage_discharge" in record else (),
        _decimal(record["ks"]) if parametric else None,
        _decimal(record["ms"]) if parametric else None,
        _drawdown(record["drawdown"]) if "drawdown" in record else None,
        _elevation_storage(record["elevation_storage"]) if "elevation_storage" in record else None,
        _free_weir(record["weir"]) if weir_storage else None,
        _pipe_outlet(record["pipe"]) if "pipe" in record else None,
        tuple(_free_weir(item) for item in _items(record.get("additional_weirs", []))),
        tuple(_pipe_outlet(item) for item in _items(record.get("additional_pipes", []))),
    )


def _catchment(raw: object) -> CatchmentModel:
    fields = {"title", "subareas", "reaches", "controls", "print_locations", "storages"}
    if isinstance(raw, dict):
        fields.update(key for key in ("reach_mode", "unprinted_outlet_node", "raw_excess_subarea_ids") if key in raw)
    record = _object(cast("object", raw), fields)
    mode = _string(record.get("reach_mode", "implicit_natural"))
    return CatchmentModel(
        _field_str(record, "title"),
        tuple(_subarea(item) for item in _items(record["subareas"])),
        tuple(_reach(item) for item in _items(record["reaches"])),
        tuple(_control(item) for item in _items(record["controls"])),
        tuple(_print_location(item) for item in _items(record["print_locations"])),
        tuple(_storage(item) for item in _items(record["storages"])),
        ReachMode(mode),
        _integer_field(record, "unprinted_outlet_node") if "unprinted_outlet_node" in record else None,
        tuple(_string(item) for item in _items(record.get("raw_excess_subarea_ids", []))),
    )


def _prescribed_hydrograph(raw: object) -> PrescribedHydrograph:
    record = _object(raw, {"label", "start_increment", "discharge_m3_s"})
    return PrescribedHydrograph(
        _field_str(record, "label"),
        _integer_field(record, "start_increment"),
        tuple(_decimal(item) for item in _items(record["discharge_m3_s"])),
    )


def _observed_data(observed: ObservedHydrograph) -> dict[str, object]:
    return {
        "label": observed.label,
        "start_increment": observed.start_increment,
        "finish_increment": observed.finish_increment,
        "discharge_m3_s": [str(value) for value in observed.discharge_m3_s],
    }


def _observed_hydrograph(raw: object) -> ObservedHydrograph:
    record = _object(raw, {"label", "start_increment", "finish_increment", "discharge_m3_s"})
    return ObservedHydrograph(
        _field_str(record, "label"),
        _integer_field(record, "start_increment"),
        _integer_field(record, "finish_increment"),
        tuple(_decimal(item) for item in _items(record["discharge_m3_s"])),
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
        fields.update(
            {
                "pattern_basis",
                "preburst_bins",
                "prescribed_hydrographs",
                "observed_hydrograph",
                "mode",
                "additional_observed_hydrographs",
                "interval_depths_mm",
            }.intersection(cast("dict[object, object]", raw))
        )
    record = _object(cast("object", raw), fields)
    mode = _string(record.get("mode", "DESIGN"))
    if mode not in ("DESIGN", "FIT", "TEST"):
        message = "Unknown storm mode"
        raise ValueError(message)
    try:
        basis = PatternBasis(_string(record.get("pattern_basis", "percent_of_depth")))
    except ValueError as exc:
        message = "Unknown temporal pattern basis"
        raise ValueError(message) from exc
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
        basis,
        _integer_field(record, "preburst_bins") if "preburst_bins" in record else 0,
        tuple(_prescribed_hydrograph(item) for item in _items(record.get("prescribed_hydrographs", []))),
        _observed_hydrograph(record["observed_hydrograph"]) if "observed_hydrograph" in record else None,
        mode,
        tuple(_observed_hydrograph(item) for item in _items(record.get("additional_observed_hydrographs", []))),
        tuple(_decimal(item) for item in _items(record.get("interval_depths_mm", []))),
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
    if data["units"] != _units(kind, loss_model, model):
        message = "RORB JSON units do not match the explicit model unit contract"
        raise ValueError(message)
    return model


def from_json(text: str) -> RorbModel:
    """Load only an explicit interchange schema; JSON cannot silently carry NaN."""

    decoded = decode_json(text, ValueError)
    if not isinstance(decoded, dict):
        message = "RORB JSON root must be an object"
        raise TypeError(message)
    return from_dict(cast("dict[str, Any]", decoded))
