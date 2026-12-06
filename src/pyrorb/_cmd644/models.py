"""Immutable typed computational event and domain errors."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ..rorb_model import ReachType
from .precision import UnsupportedNumericPath


class InvalidInputError(ValueError):
    """Typed JSON event violates the declared structural or physical input contract."""


# Preserve the submitted public exception import and catch identity.
InvalidInput = InvalidInputError


@dataclass(frozen=True, slots=True)
class NumberInput:
    """Original decimal numeric token and the admitted binary64 -> binary32 value."""

    lexeme: str
    binary64: float
    stored: float


@dataclass(frozen=True, slots=True)
class PrescribedIO:
    """One stored input segment on the calculation grid."""

    start_increment: int
    discharge: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class DischargeFormula:
    """Stored CMD operands in the same order as the native formula."""

    a: float
    b: float
    c: float
    d: float


@dataclass(frozen=True, slots=True)
class DischargeTable:
    """Stored knots separating the search axis from interpolated transfer."""

    discharge: tuple[float, ...]
    transfer: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class StorageRating:
    """Stored volume and release knots of a fixed storage."""

    volume: tuple[float, ...]
    discharge: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Control:
    """Input-order control with original reach operands or separate translation increments."""

    code: int
    length: NumberInput
    reach_type: ReachType = ReachType.NATURAL
    slope: NumberInput | None = None
    translation_increments: int | None = None
    io_type: Literal[-1, 0, 1] | None = None
    io_definition: PrescribedIO | DischargeFormula | DischargeTable | None = None
    io_id: int = 0
    reuse_io: bool = False
    io_reaches: int = 0
    storage_ks: NumberInput | None = None
    storage_ms: NumberInput | None = None
    storage_rating: StorageRating | None = None
    storage_deficit: float = 0.0
    storage_rating_for_inflow: Callable[[tuple[float, ...]], StorageRating] | None = None

    def resolve_storage_rating(self, incoming: tuple[float, ...]) -> StorageRating | None:
        # Generate an inflow-dependent rating after the storage inlet is known.
        return (
            self.storage_rating if self.storage_rating_for_inflow is None else self.storage_rating_for_inflow(incoming)
        )


@dataclass(frozen=True, slots=True)
class InterstationArea:
    """Local routing and loss parameters with one-based source and reach membership."""

    end_control: int
    source_ids: tuple[int, ...]
    reach_ids: tuple[int, ...]
    upstream_areas: tuple[int, ...]
    kc: NumberInput
    m: NumberInput
    il: NumberInput
    cl: NumberInput


@dataclass(frozen=True, slots=True)
class Event:
    """One ordinary start-zero event, including original input text and identity."""

    event_id: str
    input_sha256: str
    original_json: str
    controls: tuple[Control, ...]
    areas: tuple[NumberInput, ...]
    depths: tuple[NumberInput, ...]
    impervious: tuple[NumberInput, ...]
    weights: tuple[NumberInput, ...]
    h: NumberInput
    kc: NumberInput
    m: NumberInput
    il: NumberInput
    cl: NumberInput
    n: int
    loss_model: Literal[1, 2] = 1
    interstation: tuple[InterstationArea, ...] = ()
    interval_depths: tuple[NumberInput, ...] = ()
    lumped_interstation_routing: bool = False

    def reach_exponent(self, reach_id: int) -> float:
        """Return the stored exponent for an original one-based reach index."""
        if self.interstation:
            return next(area.m.stored for area in self.interstation if reach_id in area.reach_ids)
        return self.m.stored

    @property
    def has_two_area_forward_translation(self) -> bool:
        """Identify the validated two-area dummy gauge with its single forward shift."""
        return (
            len(self.interstation) == 2
            and self.n >= 2
            and tuple(
                (control.code, control.translation_increments) for control in self.controls if control.code in (8, 18)
            )
            == ((8, 2),)
        )

    @property
    def needs_ordered_compiled_routing(self) -> bool:
        """Use the shared control traversal when the ordinary fused planner lacks a control."""
        return (
            not self.source_count
            or self.has_two_area_forward_translation
            or any(control.code in (6, 9, 16, 19) for control in self.controls)
        )

    def validate_code11_layout(self) -> None:
        """Do not reinterpret arbitrary diagnostic placement in the internal kernel."""
        codes = tuple(control.code for control in self.controls)
        if 11 in codes and (codes[0] != 11 or codes.count(11) != 1 or codes.count(7) != 1 or codes[-1] != 7):
            message = "Code 11 requires one first-source diagnostic control and one terminal print"
            raise UnsupportedNumericPath(message)

    @property
    def source_count(self) -> int:
        """Number of sources in original encounter order."""
        return len(self.areas)

    @property
    def reach_count(self) -> int:
        """Number of source and routing reaches, including the first code-11 reach."""
        return sum(control.code in (1, 2, 5, 11, 12, 15) for control in self.controls)
