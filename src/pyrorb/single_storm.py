"""Bounded, independent RORB-style single-storm calculation.

Accepts typed DESIGN storms or prepared rainfall, including combined pre-burst
forcing. The calculation resolves IL/CL or IL/RoC losses, ordinary impervious
fractions and profile-specific reach and network controls. It operates on typed
inputs without native execution, file I/O, GIS or inferred print-site identities.

The first output sample is at t=0. Rainfall in each bin enters at its end sample.
For engine selection and the scope of native comparisons, see the PyRORB
documentation in `docs/ENGINES.md`, `docs/COMPATIBILITY.md` and
`docs/CMD_FEATURE_MATRIX.md`.
"""

import math
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from typing import Generic, Literal, TypeVar

from pyrorb.reach_routing import (
    ADAPTIVE_LOCAL_RELATIVE_TOLERANCE,
    ADAPTIVE_NEGLIGIBLE_FLOW_RATIO,
    ADAPTIVE_SHAPE_TOLERANCE,
    MAX_ADAPTIVE_SUBSTEPS,
    MAX_ADAPTIVE_TICKS,
    AdaptiveFlow,
    AdaptiveSteps,
    ConservativeFlow,
    FluxSegment,
    NegativeRoutingTargetError,
    ReachImplementation,
    RoutingDomainError,
    RoutingNumericalError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
    linear_source_flow,
    route_adaptive_reach,
    route_conservative_reach,
    route_reach,
    storage_volume,
    translate_hydrograph,
    validate_reach_implementation,
)
from pyrorb.rorb_model import PatternBasis, ReachType, Storage, matches_filtered_dry_burst

from ._transfer_flux import (
    FormulaFlux,
    TableFlux,
    fixed_exchange,
    partition_exchange,
    scale_adaptive_flux,
    scale_fixed_flux,
    scale_transfer,
)

ControlCode = Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 18, 19]
_Flow = TypeVar("_Flow")


@dataclass(frozen=True, slots=True)
class Control:
    """Route/stack/print operation in original computational order."""

    code: ControlCode
    reach_length_km: float = 0.0
    translation_increments: int | None = None
    reach_type: ReachType = ReachType.NATURAL
    slope: float | None = None
    storage: Storage | None = None
    channel_io_type: Literal[-1, 0, 1] | None = None
    channel_io_formula: tuple[float, float, float, float] | None = None
    channel_io_table: tuple[tuple[float, float], ...] = ()
    channel_io_id: int = 0
    reuse_channel_io: bool = False
    channel_io_reaches: int = 0


@dataclass(frozen=True, slots=True)
class Storm:
    """Define a design storm with one temporal pattern shared across subareas.

    Parameters
    ----------
    timestep_hours : float
        Width of a rainfall interval and of the reporting timestep, in hours.
    calculation_increments : int
        Number of reporting intervals, including any dry recession. The
        hydrograph has one additional sample at time zero.
    percentages : tuple of float
        One temporal weight per rainfall interval starting at time zero.
        The first weight describes the interval ending at `timestep_hours`.
    depths_mm : tuple of float
        Total depth in millimetres for each subarea, in source order.
    pattern_basis : PatternBasis, optional
        Interpretation of weights as percentages, relative weights, or
        combined pre-burst percentages.
    preburst_bins : int, optional
        Number of leading pre-burst intervals for a combined pattern, zero
        for the other bases.
    """

    timestep_hours: float
    calculation_increments: int
    percentages: tuple[float, ...]
    depths_mm: tuple[float, ...]
    pattern_basis: PatternBasis = PatternBasis.PERCENT_OF_DEPTH
    preburst_bins: int = 0


@dataclass(frozen=True, slots=True)
class PreparedRainfallStorm:
    """Bind precomputed gross interval depths for the independent Python engine.

    Parameters
    ----------
    timestep_hours : float
        Width of each rainfall interval and reporting timestep, in hours.
    calculation_increments : int
        Number of reporting intervals, with one extra hydrograph sample
        at time zero.
    rainfall_mm : tuple of float
        Uniform gross depth in millimetres per interval, broadcast to all
        sources. Supply an empty tuple when using spatial rainfall.
    subarea_count : int
        Number of catchment sources bound to the rainfall.
    rainfall_by_subarea_mm : tuple of tuple of float, optional
        Gross depths in millimetres indexed by computational source, then
        by interval. Each source uses the same clock and series length.

    Notes
    -----
    The caller binds the rainfall source, preparation profile and exact
    grid. The first depth covers the interval from time zero to the first
    reporting timestep. The typed forcing is specific to the independent
    engine. Use `Storm` for forcing represented as depths and weights.
    """

    timestep_hours: float
    calculation_increments: int
    rainfall_mm: tuple[float, ...]
    subarea_count: int
    rainfall_by_subarea_mm: tuple[tuple[float, ...], ...] = ()

    @property
    def rainfall_count(self) -> int:
        """Return the number of supplied rainfall intervals.

        Returns
        -------
        int
            Length of a single source series before any dry routing tail.
        """
        return len(self.rainfall_by_subarea_mm[0]) if self.rainfall_by_subarea_mm else len(self.rainfall_mm)


@dataclass(frozen=True, slots=True)
class Losses:
    """Specify initial and continuing loss or initial loss and runoff coefficient.

    Parameters
    ----------
    initial_mm : float
        Initial loss depth on the pervious area, in millimetres.
    continuing_mm_h : float
        Continuing loss rate on the pervious area, in millimetres per hour.
        Use zero with a runoff coefficient.
    runoff_coefficient : float, optional
        Dimensionless fraction of post-initial-loss rainfall that becomes
        excess in IL/RoC mode, between zero and one inclusive. Use `None`
        for IL/CL mode.
    """

    initial_mm: float
    continuing_mm_h: float
    runoff_coefficient: float | None = None


@dataclass(frozen=True, slots=True)
class InterstationRouting:
    """Parameter area ending at one ordered gauge or the physical outlet."""

    end_control: int
    source_ids: tuple[int, ...]
    reach_ids: tuple[int, ...]
    kc: float
    m: float
    losses: Losses
    observed_volume_m3: float | None = None


@dataclass(frozen=True, slots=True)
class Catchment:
    """Describe a catchment in computational source and control order.

    Parameters
    ----------
    controls : tuple of Control
        Routing, branch, storage, transfer and print operations, in execution order.
    areas_km2 : tuple of float
        Area in square kilometres for each rainfall source, in source order.
    impervious_fractions : tuple of float, optional
        Dimensionless ordinary impervious fraction from zero to one for
        each source. Omit to use zero for every source.
    unprinted_outlet_node : int, optional
        Identity of a physical terminal without an outlet print control.
    interstation : tuple of InterstationRouting, optional
        Ordered gauge and outlet parameter areas with local routing and losses.
    """

    controls: tuple[Control, ...]
    areas_km2: tuple[float, ...]
    impervious_fractions: tuple[float, ...] = ()
    unprinted_outlet_node: int | None = None
    interstation: tuple[InterstationRouting, ...] = ()


@dataclass(frozen=True, slots=True)
class TranslationDiagnostic:
    """Immutable engineering-v1 snapshots of one code-18 control."""

    control_index_one_based: int
    before: tuple[float, ...]
    after: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class ChannelTransferDiagnostic:
    """Sampled node balance; actual transfer is nonnegative in either direction."""

    control_index_one_based: int
    inflow_to_channel: bool
    upstream: tuple[float, ...]
    requested: tuple[float, ...]
    downstream: tuple[float, ...]
    transfer: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class LateralChannelTransferDiagnostic(ChannelTransferDiagnostic):
    """One physical end of a distributed channel exchange on an identified reach."""

    reach_index_one_based: int
    at_reach_outlet: bool


@dataclass(frozen=True, slots=True)
class StormResult:
    """Hold independent-engine hydrographs and rainfall on their respective clocks.

    Attributes
    ----------
    outlets_m3_s : tuple of tuple of float
        Sampled discharge in cubic metres per second, indexed by print
        control in computational order, then by reporting time.
    rainfall_excess_mm : tuple of tuple of float
        Effective rainfall depth in millimetres, indexed by source, then
        by rainfall interval. Includes only the supplied rainfall bins.
    source_hydrographs_m3_s : tuple of tuple of float
        Source discharge in cubic metres per second, indexed by source,
        then by reporting time. Dry recession bins are zero for each source.
    average_distance_km : float
        Area-weighted source-to-terminal distance in kilometres. Zero is
        the sentinel for an admitted area-free catchment.
    route_factors : tuple of float
        Reach factors in computational reach order. See `distance_analysis`
        for the length conventions and the area-free exception.
    dt_hours : float
        Spacing in hours between successive discharge samples.
    unprinted_outlet_m3_s : tuple of float or None
        Physical terminal discharge series when represented without a print.
    translations : tuple of TranslationDiagnostic
        Sampled before and after discharge for code-18 translation controls.
    channel_transfers : tuple of ChannelTransferDiagnostic
        Sampled channel exchanges, with transfer direction stored separately.

    Notes
    -----
    The reporting clock starts at zero. For N calculation increments each
    discharge series has N + 1 samples at times 0, dt, ..., N times dt.
    Rainfall bin i contributes source discharge at reporting sample i + 1
    for zero-based indices. Completion of the calculation alone does not
    establish agreement with native RORB. See the engine and CMD feature
    matrix guides in the PyRORB documentation.
    """

    outlets_m3_s: tuple[tuple[float, ...], ...]
    rainfall_excess_mm: tuple[tuple[float, ...], ...]
    source_hydrographs_m3_s: tuple[tuple[float, ...], ...]
    average_distance_km: float
    route_factors: tuple[float, ...]
    dt_hours: float
    unprinted_outlet_m3_s: tuple[float, ...] | None = None
    translations: tuple[TranslationDiagnostic, ...] = ()
    channel_transfers: tuple[ChannelTransferDiagnostic, ...] = ()

    def to_diagnostics(self) -> dict[str, object]:
        """Return the result and available diagnostics as a mapping.

        Returns
        -------
        dict of str to object
            Result fields including any profile-specific balances. The physical
            terminal remains distinct from the requested prints. Unavailable
            optional terminal and diagnostic fields are omitted.
        """
        # Preserve the full recursive reporting contract for other profiles
        # and public subclasses, including their additional fields.
        data: dict[str, object]
        if type(self) is not StormResult:
            data = asdict(self)
            if self.unprinted_outlet_m3_s is None:
                del data["unprinted_outlet_m3_s"]
            for key in (
                "translations",
                "channel_transfers",
                "channel_transfer_balances",
                "translation_balances",
                "fixed_storage_balances",
            ):
                if key in data and not data[key]:
                    del data[key]
            return data
        # The numerical arrays are immutable nested tuples. Reuse them instead
        # of recursively copying every ordinate for the diagnostic mapping.
        data = {
            "outlets_m3_s": self.outlets_m3_s,
            "rainfall_excess_mm": self.rainfall_excess_mm,
            "source_hydrographs_m3_s": self.source_hydrographs_m3_s,
            "average_distance_km": self.average_distance_km,
            "route_factors": self.route_factors,
            "dt_hours": self.dt_hours,
        }
        if self.unprinted_outlet_m3_s is not None:
            data["unprinted_outlet_m3_s"] = self.unprinted_outlet_m3_s
        if self.translations:
            data["translations"] = tuple(
                {"control_index_one_based": item.control_index_one_based, "before": item.before, "after": item.after}
                for item in self.translations
            )
        if self.channel_transfers:
            data["channel_transfers"] = tuple(_channel_transfer_diagnostics(item) for item in self.channel_transfers)
        return data


def _channel_transfer_diagnostics(item: ChannelTransferDiagnostic) -> dict[str, object]:
    """Expose immutable vectors without recursively copying every ordinate."""
    result: dict[str, object] = {
        "control_index_one_based": item.control_index_one_based,
        "inflow_to_channel": item.inflow_to_channel,
        "upstream": item.upstream,
        "requested": item.requested,
        "downstream": item.downstream,
        "transfer": item.transfer,
    }
    if isinstance(item, LateralChannelTransferDiagnostic):
        result["reach_index_one_based"] = item.reach_index_one_based
        result["at_reach_outlet"] = item.at_reach_outlet
    return result


@dataclass(frozen=True, slots=True)
class ConservativeReachBalance:
    """Record integrated reach flux and sampled storage on the reporting grid.

    Attributes
    ----------
    inflow_volume_m3, outflow_volume_m3 : tuple of float
        Integrated inflow and outflow in cubic metres per reporting interval.
    storage_m3 : tuple of float
        Storage in cubic metres at reporting times, including time zero.
        There is one more storage sample than interval volume.
    implicit_steps : int
        Number of implicit Euler or precision-boundary flux steps.

    Notes
    -----
    The interval storage change must equal integrated inflow minus outflow
    within the continuity tolerance. These volumes use the internal routing
    representation.

    Raises
    ------
    RoutingNumericalError
        If a storage change exceeds the interval continuity tolerance.
    ValueError
        If the series lengths do not describe the same interval grid.
    """

    inflow_volume_m3: tuple[float, ...]
    outflow_volume_m3: tuple[float, ...]
    storage_m3: tuple[float, ...]
    implicit_steps: int

    def __post_init__(self) -> None:
        """Check the storage change against each interval flux balance."""
        for (previous, current), incoming, outgoing in zip(
            pairwise(self.storage_m3), self.inflow_volume_m3, self.outflow_volume_m3, strict=True
        ):
            change = current - previous
            scale = max(abs(change), incoming, outgoing, 1e-12)
            if abs(change - (incoming - outgoing)) > 1e-9 * scale:
                message = "Conservative reach source-interval continuity exceeds the existing relative tolerance."
                raise RoutingNumericalError(message)


@dataclass(frozen=True, slots=True)
class ConservativeChannelTransferBalance:
    """Record actual interval volumes at a channel exchange boundary.

    Attributes
    ----------
    control_index_one_based : int
        Position of the transfer operation in computational control order.
    reach_index_one_based : int or None
        Position in computational reach order for a distributed transfer.
    at_reach_outlet : bool or None
        Distributed transfer boundary, true at the outlet and false at the
        inlet. Concentrated transfers use `None`.
    upstream_volume_m3, downstream_volume_m3, transfer_volume_m3 : tuple of float
        Nonnegative integrated volumes in cubic metres per reporting interval.
    inflow_to_channel : bool
        True for an addition to the channel and false for a removal.
    external_sign : {-1, 0, 1}
        Sign of the transfer in the external water account. Zero denotes
        a retained internal volume or a recovery from that volume.
    diverted_storage_change_m3 : tuple of float
        Signed change in retained diverted water in cubic metres per interval,
        when applicable.

    Raises
    ------
    RoutingNumericalError
        If a volume is invalid or the exchange fails its continuity check.
    ValueError
        If the three flux volume series have different lengths.
    """

    control_index_one_based: int
    reach_index_one_based: int | None
    at_reach_outlet: bool | None
    upstream_volume_m3: tuple[float, ...]
    downstream_volume_m3: tuple[float, ...]
    transfer_volume_m3: tuple[float, ...]
    inflow_to_channel: bool = True
    external_sign: Literal[-1, 0, 1] = 1
    diverted_storage_change_m3: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        """Check continuity of each zero-storage exchange."""
        for upstream, downstream, transfer in zip(
            self.upstream_volume_m3, self.downstream_volume_m3, self.transfer_volume_m3, strict=True
        ):
            if any(not math.isfinite(value) or value < 0 for value in (upstream, downstream, transfer)):
                message = "Conservative channel exchange requires finite nonnegative interval volumes."
                raise RoutingNumericalError(message)
            scale = max(upstream, downstream, transfer, 1e-12)
            signed = transfer if self.inflow_to_channel else -transfer
            if abs(downstream - upstream - signed) > 1e-9 * scale:
                message = "Conservative channel exchange interval continuity exceeds the existing relative tolerance."
                raise RoutingNumericalError(message)


@dataclass(frozen=True, slots=True)
class ConservativeFixedStorageBalance:
    """Record fixed-storage discharge and interval continuity.

    Attributes
    ----------
    control_index_one_based : int
        Position of the storage control in computational order.
    inflow_m3_s, outflow_m3_s : tuple of float
        Sampled discharges in cubic metres per second, including time zero.
    continuity : ConservativeReachBalance
        Integrated fluxes and sampled storage on the reporting grid.
    """

    control_index_one_based: int
    inflow_m3_s: tuple[float, ...]
    outflow_m3_s: tuple[float, ...]
    continuity: ConservativeReachBalance


@dataclass(frozen=True, slots=True, kw_only=True)
class ConservativeStormResult(StormResult):
    """Extend `StormResult` with actual interval volumes and continuity records.

    Attributes
    ----------
    routing_substeps : int or None
        Number of fixed substeps per reporting interval, or `None` for adaptive routing.
    outlet_interval_volumes_m3 : tuple of tuple of float
        Integrated outflow volumes in cubic metres, indexed by print control,
        then by reporting interval.
    reach_balances : tuple of ConservativeReachBalance
        Integrated flux and sampled storage for reaches in computational order.
    unprinted_outlet_interval_volumes_m3 : tuple of float or None
        Integrated physical outlet volume in cubic metres for each interval
        when there is an unprinted terminal.
    channel_transfer_balances : tuple of ConservativeChannelTransferBalance
        Continuity records for channel exchanges and the sign at the physical boundary.
    translation_balances : tuple of ConservativeReachBalance
        Interval flux and in-transit storage for translated hydrographs.
    fixed_storage_balances : tuple of ConservativeFixedStorageBalance
        Sampled inflow and outflow, and interval continuity for fixed storages.
    routing_method : str
        Selected method, including `engineering-v1` for a refined ordinary storm.

    Notes
    -----
    For N calculation increments, each volume series has N entries and
    each sampled discharge series has N + 1 entries. Use the recorded
    interval volumes for continuity accounting. Trapezoidal integration of
    the reported endpoint discharges can give different volumes.
    """

    routing_substeps: int | None
    outlet_interval_volumes_m3: tuple[tuple[float, ...], ...]
    reach_balances: tuple[ConservativeReachBalance, ...]
    unprinted_outlet_interval_volumes_m3: tuple[float, ...] | None = None
    channel_transfer_balances: tuple[ConservativeChannelTransferBalance, ...] = ()
    translation_balances: tuple[ConservativeReachBalance, ...] = ()
    fixed_storage_balances: tuple[ConservativeFixedStorageBalance, ...] = ()
    routing_method: Literal[
        "conservative-theta/1", "conservative-adaptive/1", "conservative-adaptive/2", "engineering-v1"
    ] = "conservative-theta/1"


@dataclass(frozen=True, slots=True)
class AdaptiveReachBalance(ConservativeReachBalance):
    """Local work counts in addition to actual interval volumes."""

    accepted_steps: int
    split_steps: int
    max_segments: int
    precision_steps: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AdaptiveStormResult(ConservativeStormResult):
    """Extend the conservative result with the adaptive routing limits.

    Attributes
    ----------
    max_routing_substeps : int
        Upper bound for dyadic subdivision of a reporting interval.
    local_relative_tolerance : float
        Dimensionless relative tolerance used by the local error control.
    negligible_flow_ratio : float
        Dimensionless flow ratio used by the negligible-flow criterion.

    Notes
    -----
    Adaptive internal intervals may have different durations. The output
    stays on the reporting clock, with actual volumes per reporting interval.
    """

    max_routing_substeps: int = MAX_ADAPTIVE_SUBSTEPS
    local_relative_tolerance: float = ADAPTIVE_LOCAL_RELATIVE_TOLERANCE
    negligible_flow_ratio: float = ADAPTIVE_NEGLIGIBLE_FLOW_RATIO


@dataclass(frozen=True, slots=True)
class _LateralShare:
    control_index_one_based: int
    half_share: float


@dataclass(frozen=True, slots=True)
class PreparedCatchment:
    """Only immutable event-independent geometry, ordering and coefficients.

    Rainfall, losses, source, routing, branch stack and output state are
    recomputed for every event. Construct through prepare_catchment.
    """

    catchment: Catchment
    kc: float
    m: float
    average_distance_km: float
    route_factors: tuple[float, ...]
    reach_coefficients: tuple[float, ...]
    reach_exponents: tuple[float, ...] = ()
    lateral_plan: tuple[_LateralShare | None, ...] = ()


def _check_finite_nonnegative(value: float, label: str) -> None:
    if not math.isfinite(value) or value < 0:
        message = f"{label} must be finite and nonnegative."
        raise RoutingDomainError(message)


def _check_outlet(catchment: Catchment) -> None:
    """Require a final print unless an explicit intermediate-only terminal is declared."""
    if not catchment.controls or (catchment.unprinted_outlet_node is None and catchment.controls[-1].code != 7):
        message = "The model must terminate at a printed outlet or declare an unprinted terminal."
        raise RoutingDomainError(message)
    node = catchment.unprinted_outlet_node
    gauged_storage = catchment.interstation and any(command.storage is not None for command in catchment.controls)
    if node is not None and (
        type(node) is not int
        or node <= 0
        or catchment.controls[-1].code == 7
        or (not gauged_storage and sum(command.code == 7 for command in catchment.controls) > 1)
        or any(command.reach_length_km <= 0 for command in catchment.controls if command.code in (1, 2, 5))
        or any(catchment.impervious_fractions)
    ):
        message = "Unprinted outlet requires at most one intermediate print and positive natural reaches."
        raise RoutingDomainError(message)


def _check_catchment(catchment: Catchment) -> None:
    if not catchment.areas_km2 and catchment.interstation:
        message = "Interstation routing requires rainfall subareas for local flow distances."
        raise RoutingDomainError(message)
    for area in catchment.areas_km2:
        _check_finite_nonnegative(area, "Subarea area")
    if not all(area > 0 for area in catchment.areas_km2):
        message = "All subarea areas must be positive."
        raise RoutingDomainError(message)
    if catchment.impervious_fractions and len(catchment.impervious_fractions) != len(catchment.areas_km2):
        message = "Every source needs one ordered impervious fraction."
        raise RoutingDomainError(message)
    if any(not math.isfinite(fi) or not 0 <= fi <= 1 for fi in catchment.impervious_fractions):
        message = "Impervious fractions must be finite values in [0, 1]."
        raise RoutingDomainError(message)
    _check_outlet(catchment)
    for command in catchment.controls:
        _check_control(command)


def _check_control(command: Control) -> None:
    if command.code not in {1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 18, 19}:
        message = f"Unsupported control code: {command.code}."
        raise RoutingDomainError(message)
    if (command.code in (8, 18) and type(command.translation_increments) is not int) or (
        command.code not in (8, 18) and command.translation_increments is not None
    ):
        message = "Only codes 8 and 18 accept an integer translation increment count."
        raise RoutingDomainError(message)
    _check_channel_transfer(command)
    _check_finite_nonnegative(command.reach_length_km, "Reach length")
    if command.code not in {1, 2, 5} and (command.reach_length_km != 0 or command.reach_type != ReachType.NATURAL):
        message = "Only control codes 1, 2 and 5 may specify reach geometry."
        raise RoutingDomainError(message)
    needs_slope = command.reach_type in (ReachType.UNLINED, ReachType.LINED)
    if needs_slope != (command.slope is not None):
        message = "Only lined and unlined reaches require a slope."
        raise RoutingDomainError(message)
    if command.slope is not None:
        _check_finite_nonnegative(command.slope, "Reach slope")
    if (command.code in (6, 16)) != (command.storage is not None):
        message = "A fixed-storage control requires exactly one storage relation."
        raise RoutingDomainError(message)


def _check_channel_transfer(command: Control) -> None:
    direction = command.channel_io_type
    if (command.code in (9, 19)) != (direction is not None) or (
        direction is not None and (type(direction) is not int or direction not in (-1, 0, 1))
    ):
        message = "Only codes 9 and 19 require a channel transfer direction (-1, 0 or 1)."
        raise RoutingDomainError(message)
    if command.channel_io_formula is not None:
        a, b, c, d = command.channel_io_formula
        if direction is None or not math.isfinite(b):
            message = "Channel I/O formula requires a transfer control and finite threshold."
            raise RoutingDomainError(message)
        for value in (a, c, d):
            _check_finite_nonnegative(value, "Channel I/O formula a, c and d")

    if command.channel_io_table:
        pairs = command.channel_io_table
        if direction is None or command.channel_io_formula is not None or len(pairs) < 2 or pairs[0][1] != 0:
            message = "Channel I/O table requires a transfer control, two knots and zero first transfer."
            raise RoutingDomainError(message)
        for q, transfer in pairs:
            _check_finite_nonnegative(q, "Channel I/O table discharge")
            _check_finite_nonnegative(transfer, "Channel I/O table transfer")
        if any(left[0] >= right[0] for left, right in pairwise(pairs)):
            message = "Channel I/O table discharges must strictly increase at the float boundary."
            raise RoutingDomainError(message)
    _check_channel_transfer_membership(command)


def _check_channel_transfer_membership(command: Control) -> None:
    direction = command.channel_io_type
    if type(command.channel_io_id) is not int or type(command.reuse_channel_io) is not bool:
        message = "Channel I/O storage requires an integer ID and boolean reuse indicator."
        raise RoutingDomainError(message)
    if type(command.channel_io_reaches) is not int or command.channel_io_reaches < -1:
        message = "Channel I/O reach count must be zero, positive or -1."
        raise RoutingDomainError(message)
    if direction is None and (command.channel_io_id or command.reuse_channel_io or command.channel_io_reaches):
        message = "Only channel I/O controls can specify storage or distribution."
        raise RoutingDomainError(message)
    if command.reuse_channel_io and (
        not command.channel_io_id
        or direction == -1
        or command.channel_io_formula is not None
        or command.channel_io_table
    ):
        message = "Recovery requires a prior hydrograph ID and no other transfer definition."
        raise RoutingDomainError(message)
    if direction == -1 and not command.channel_io_id:
        message = "Effluent-first diversion requires a hydrograph ID."
        raise RoutingDomainError(message)
    if command.channel_io_reaches and (direction == -1 or (command.channel_io_id and not command.reuse_channel_io)):
        message = "Distributed channel I/O cannot store a hydrograph or continue onto effluent."
        raise RoutingDomainError(message)


def _effective_length(reach: Control) -> float:
    """Apply the RORB reach-type delay factor to physical reach length."""
    if reach.reach_type == ReachType.DROWNED:
        return 0.0
    if reach.slope is None:
        return reach.reach_length_km
    slope = min(5.0, max(0.05, reach.slope))
    if reach.reach_type == ReachType.UNLINED:
        return reach.reach_length_km / (3 * math.sqrt(math.sqrt(slope)))
    return reach.reach_length_km / (9 * math.sqrt(slope))


def _distance_analysis(  # noqa: C901 -- stack machine
    catchment: Catchment,
) -> tuple[float, tuple[float, ...], tuple[float, ...]]:
    """Area-weighted final-outlet paths; kr=length/dav for natural reaches."""
    _check_catchment(catchment)
    running: dict[int, float] | None = None
    stack: list[dict[int, float]] = []
    source_index = 0
    reaches: list[float] = []
    boundaries = {area.end_control: area.source_ids for area in catchment.interstation}
    local: dict[int, float] = {}
    for index, command in enumerate(catchment.controls):
        match command.code:
            case 1 | 2:
                if source_index >= len(catchment.areas_km2):
                    message = "More source operations than subarea areas."
                    raise RoutingDomainError(message)
                if command.code == 2 and running is None:
                    message = "Code 2 requires an existing running branch."
                    raise RoutingDomainError(message)
                running = (
                    {index: distance + command.reach_length_km for index, distance in running.items()}
                    if running is not None
                    else {}
                )
                running[source_index] = command.reach_length_km
                source_index += 1
                reaches.append(_effective_length(command))
            case 3:
                if running is None:
                    message = "Cannot store an uninitialised running hydrograph."
                    raise RoutingDomainError(message)
                stack.append(dict(running))
                running = None
            case 4:
                if running is None or not stack:
                    message = "Confluence has no running/stored hydrographs."
                    raise RoutingDomainError(message)
                previous = stack.pop()
                if previous.keys() & running.keys():
                    message = "A subarea would be counted twice at a confluence."
                    raise RoutingDomainError(message)
                running = previous | running
            case 5:
                if running is None:
                    message = "Cannot route an uninitialised hydrograph."
                    raise RoutingDomainError(message)
                running = {index: distance + command.reach_length_km for index, distance in running.items()}
                reaches.append(_effective_length(command))
            case 9 | 19:
                if running is None and not command.channel_io_reaches:
                    if command.channel_io_type == 1 and (
                        command.reuse_channel_io
                        or (
                            not catchment.areas_km2
                            and command.channel_io_formula is None
                            and not command.channel_io_table
                        )
                    ):
                        # Prescribed/recovered flows introduce no rainfall area or source distance.
                        running = {}
                    else:
                        message = "Concentrated exchange requires a running hydrograph."
                        raise RoutingDomainError(message)
            case 6 | 7 | 8 | 16 | 18:
                if running is None:
                    message = "Cannot print or translate an uninitialised hydrograph."
                    raise RoutingDomainError(message)
        if (members := boundaries.get(index)) is not None:
            if running is None or any(source - 1 not in running for source in members):
                message = "Parameter area source does not reach its computational gauge."
                raise RoutingDomainError(message)
            local.update((source, running[source - 1]) for source in members)
    if source_index != len(catchment.areas_km2) or stack:
        message = "Control vector does not consume each source exactly once or leaves stored flows."
        raise RoutingDomainError(message)
    if running is None or set(running) != set(range(source_index)):
        message = "Final computational outlet must contain each subarea once."
        raise RoutingDomainError(message)
    if not catchment.areas_km2:
        # Area-free flood routing uses relative delay F*L (R1 Eq. 2-4).
        # No average source distance exists; 0.0 is the numerical sentinel.
        return 0.0, tuple(reaches), ()
    total_area = math.fsum(catchment.areas_km2)
    dav = math.fsum(area * running[index] for index, area in enumerate(catchment.areas_km2)) / total_area
    if not math.isfinite(dav) or dav <= 0:
        message = "Average flow distance must be finite and positive."
        raise RoutingDomainError(message)
    means = tuple(
        math.fsum(catchment.areas_km2[source - 1] * local[source] for source in area.source_ids)
        / math.fsum(catchment.areas_km2[source - 1] for source in area.source_ids)
        for area in catchment.interstation
    )
    if any(not math.isfinite(mean) or mean <= 0 for mean in means):
        message = "Interstation average distance must be finite and positive."
        raise RoutingDomainError(message)
    return dav, tuple(length / dav for length in reaches), means


def distance_analysis(catchment: Catchment) -> tuple[float, tuple[float, ...]]:
    """Compute the catchment's area-weighted distance and ordered reach factors.

    Parameters
    ----------
    catchment : Catchment
        Sources and controls in computational order.

    Returns
    -------
    average_distance_km : float
        Area-weighted physical source-to-terminal distance in kilometres,
        or zero for an admitted area-free catchment.
    route_factors : tuple of float
        Effective lengths divided by the average distance, in computational
        reach order. For area-free routing the factors are effective lengths
        in kilometres.

    Raises
    ------
    RoutingDomainError
        If catchment controls, source assignments or distances are invalid.

    Notes
    -----
    For a catchment with runoff sources, the average distance is
    `sum(A_i * L_i) / sum(A_i)`, where `A_i` is the subarea in square
    kilometres and `L_i` is its physical flow path length in kilometres.
    The effective reach length incorporates the reach-type delay factor.
    A natural reach uses its physical length.

    References
    ----------
    .. [1] RORB Version 6 User Manual, January 2010, sections 2.2 and 2.4.
           See R1 in the PyRORB source register.
    """
    dav, factors, _means = _distance_analysis(catchment)
    return dav, factors


def rainfall_excess(
    rainfall_mm: Sequence[float], *, losses: Losses, timestep_hours: float, impervious_fraction: float = 0.0
) -> tuple[float, ...]:
    """Apply CMD-referenced IL/CL or IL/RoC losses to interval rainfall.

    Parameters
    ----------
    rainfall_mm : sequence of float
        Finite nonnegative gross depth in millimetres per interval. The
        first entry covers the interval from time zero to `timestep_hours`.
    losses : Losses
        Initial and continuing losses or initial loss and runoff coefficient.
    timestep_hours : float
        Positive finite length of each interval in hours.
    impervious_fraction : float, optional
        Fraction in [0, 1] for ordinary imperviousness. Initial and continuing
        losses are scaled by the pervious fraction `1 - impervious_fraction`.

    Returns
    -------
    tuple of float
        Excess depth in millimetres for each input interval in the same
        order. The length equals the length of `rainfall_mm`.

    Raises
    ------
    RoutingDomainError
        If inputs violate the loss-model or rainfall bounds, or the
        continuing loss per interval is unrepresentable.

    Notes
    -----
    Initial loss persists over dry intervals and produces zero excess at
    exact exhaustion. In IL/CL mode an interval with post-initial-loss
    rainfall is charged the full continuing rate times interval duration
    times pervious fraction, including the crossing interval. Negative
    excess is clipped at zero. Unused allowance does not carry forward.
    In IL/RoC mode the dimensionless coefficient scales post-initial-loss
    rainfall and continuing loss is zero.

    References
    ----------
    .. [1] RORB Version 6 User Manual, January 2010, sections 3.3 and 3.4.
           The PyRORB compatibility and CMD feature matrix guides describe
           the bounds of the observed behaviour.

    Examples
    --------
    With half-hour intervals beginning at time zero, the first value is
    2.5 mm over the first half hour. The result has three depths covering
    the same three intervals.

    >>> rainfall_excess((2.5, 0.0, 4.5), losses=Losses(1.0, 1.0), timestep_hours=0.5)
    (1.0, 0.0, 4.0)
    """
    _check_finite_nonnegative(losses.initial_mm, "Initial loss")
    _check_finite_nonnegative(losses.continuing_mm_h, "Continuing loss")
    if not math.isfinite(impervious_fraction) or not 0 <= impervious_fraction <= 1:
        message = "Impervious fraction must be between 0 and 1."
        raise RoutingDomainError(message)
    if losses.runoff_coefficient is not None:
        coefficient = losses.runoff_coefficient
        if not math.isfinite(coefficient) or not 0.0 <= coefficient <= 1.0 or losses.continuing_mm_h != 0:
            message = "IL/RoC needs a fractional runoff coefficient and no continuing loss rate."
            raise RoutingDomainError(message)
    if not math.isfinite(timestep_hours) or timestep_hours <= 0:
        message = "Timestep must be finite and positive."
        raise RoutingDomainError(message)
    pervious = 1.0 - impervious_fraction
    continuing_per_bin = losses.continuing_mm_h * timestep_hours * pervious
    if not math.isfinite(continuing_per_bin):
        message = "Continuing loss per increment overflowed."
        raise RoutingDomainError(message)
    initial_remaining = losses.initial_mm * pervious
    excess: list[float] = []
    for rainfall in rainfall_mm:
        _check_finite_nonnegative(rainfall, "Rainfall")
        consumed = min(initial_remaining, rainfall)
        initial_remaining -= consumed
        post_initial_rain = rainfall - consumed
        if post_initial_rain <= 0.0:
            excess.append(0.0)
        elif losses.runoff_coefficient is not None:
            excess.append(post_initial_rain * losses.runoff_coefficient)
        else:
            # Full-bin mode-1 CL after IL exhaustion; no allowance carry-over.
            excess.append(max(0.0, post_initial_rain - continuing_per_bin))
    return tuple(excess)


def _validate_saved_channel_reuse(catchment: Catchment) -> None:
    """Do not reintroduce the same physical diverted volume more than once.

    A saved positive inflow is a reusable external forcing template (each
    application is a separate external exchange). A saved diversion instead
    represents a physical separated branch, not a source of additional water.
    """
    definitions: dict[int, Literal[-1, 0, 1]] = {}
    recovered: set[int] = set()
    for command in catchment.controls:
        identifier = command.channel_io_id
        direction = command.channel_io_type
        if not identifier or direction is None:
            continue
        if not command.reuse_channel_io:
            if identifier in definitions:
                message = f"Duplicate stored channel I/O hydrograph ID {identifier}."
                raise RoutingDomainError(message)
            definitions[identifier] = direction
            continue
        if identifier not in definitions:
            message = f"Unresolved channel I/O hydrograph ID {identifier}."
            raise RoutingDomainError(message)
        if definitions[identifier] != 1:
            if direction != 1 or identifier in recovered:
                message = "A physical diverted hydrograph can be recovered as inflow only once."
                raise RoutingDomainError(message)
            recovered.add(identifier)


def _prepare_lateral_plan(catchment: Catchment) -> tuple[_LateralShare | None, ...]:
    """Allocate half-length shares using physical reaches in computational order."""
    if not any(command.channel_io_reaches for command in catchment.controls):
        return ()
    lengths = tuple(command.reach_length_km for command in catchment.controls if command.code in (1, 2, 5))
    shares: list[_LateralShare | None] = [None] * len(lengths)
    reached = end = 0
    for position, command in enumerate(catchment.controls, start=1):
        if command.code in (1, 2, 5):
            reached += 1
        count = command.channel_io_reaches
        if not count:
            continue
        if reached < end:
            message = "Distributed channel I/O reach populations overlap."
            raise RoutingDomainError(message)
        end = len(lengths) if count == -1 else min(reached + count, len(lengths))
        total = math.fsum(lengths[reached:end])
        if reached >= end or not math.isfinite(total) or total <= 0:
            message = "Distributed channel I/O requires a positive remaining reach population."
            raise RoutingDomainError(message)
        for index in range(reached, end):
            share = lengths[index] / total / 2
            if lengths[index] > 0 and share <= 0:
                message = "Distributed channel I/O reach share underflowed."
                raise RoutingNumericalError(message)
            shares[index] = _LateralShare(position, share)
    return tuple(shares)


def prepare_catchment(catchment: Catchment, *, kc: float, m: float) -> PreparedCatchment:
    """Validate the control vector and prepare event-independent reach coefficients.

    Parameters
    ----------
    catchment : Catchment
        Controls and rainfall sources in computational order.
    kc : float
        Finite nonnegative catchment routing coefficient in RORB's hourly
        convention. Its dimensions depend on `m`.
    m : float
        Finite positive dimensionless storage exponent.

    Returns
    -------
    PreparedCatchment
        Validated geometry, ordered factors, reach coefficients and exponents
        reusable across events on the same catchment.

    Raises
    ------
    RoutingDomainError
        If routing parameters, distances, controls or transfer recoveries are
        invalid, or a coefficient is unrepresentable.

    Notes
    -----
    Each reach coefficient is the catchment coefficient times its reach
    factor. A parameter area can override `kc` and `m` for its reaches.
    Its coefficient is scaled by the ratio of catchment to parameter-area
    mean flow distance. For discharge Q in cubic metres per second, the
    storage relation with the effective reach coefficient k is
    `S = 3600 * k * Q**m` in cubic metres.
    """
    _check_finite_nonnegative(kc, "kc")
    if not math.isfinite(m) or m <= 0:
        message = "m must be finite and positive."
        raise RoutingDomainError(message)
    dav, factors, means = _distance_analysis(catchment)
    _validate_saved_channel_reuse(catchment)
    local_routing = {
        reach: (area.kc * (dav / mean), area.m)
        for area, mean in zip(catchment.interstation, means, strict=True)
        for reach in area.reach_ids
    }
    routing = tuple(local_routing.get(reach, (kc, m)) for reach in range(1, len(factors) + 1))
    coefficients = tuple(scale * factor for (scale, _), factor in zip(routing, factors, strict=True))
    if any(not math.isfinite(value) or value < 0.0 for value in coefficients):
        message = "Prepared reach coefficient overflowed or became negative."
        raise RoutingDomainError(message)
    return PreparedCatchment(
        catchment,
        kc,
        m,
        dav,
        factors,
        coefficients,
        tuple(exponent for _, exponent in routing),
        _prepare_lateral_plan(catchment),
    )


def calculate_storm(
    catchment: Catchment,
    storm: Storm | PreparedRainfallStorm,
    *,
    losses: Losses,
    kc: float,
    m: float,
    reach_implementation: ReachImplementation = "reference",
) -> StormResult:
    """Prepare and route a single event using the independent engineering-v1 method.

    Parameters
    ----------
    catchment : Catchment
        Ordered catchment controls and source areas.
    storm : Storm or PreparedRainfallStorm
        Explicit storm or precomputed gross interval depths on a uniform clock.
    losses : Losses
        Catchment-wide loss parameters. Where defined, parameter areas override
        them for their sources.
    kc : float
        Catchment routing coefficient in RORB's hourly convention.
    m : float
        Dimensionless storage exponent.
    reach_implementation : ReachImplementation, optional
        Explicit numerical backend for supported reach controls.

    Returns
    -------
    StormResult
        Rainfall excess in millimetres and sampled discharges in cubic
        metres per second. Discharge series use `calculation_increments + 1`
        reporting times starting at zero.

    Raises
    ------
    RoutingDomainError
        If forcing, geometry, parameters or the requested backend's control
        profile is outside the supported domain.
    RoutingNumericalError
        If routing exceeds its numerical bounds.
    ReachImplementationUnavailableError
        If the selected backend is unavailable.

    Notes
    -----
    Use `calculate_prepared_storm` for repeated events on reusable geometry
    or to supply a fixed-storage callback or prescribed transfer series.
    This calculation does not change an engine selected in a project. See
    the PyRORB engine and compatibility guides for validation status.

    Examples
    --------
    At a half-hour timestep, the three rainfall depths cover three intervals.
    A four-interval simulation has five hydrograph samples, starting at zero.
    The first rainfall contribution appears at 0.5 hours.

    >>> catchment = Catchment((Control(1, 1.0), Control(7)), (1.0,))
    >>> storm = PreparedRainfallStorm(0.5, 4, (2.5, 0.0, 4.5), 1)
    >>> result = calculate_storm(catchment, storm, losses=Losses(1.0, 1.0), kc=0.0, m=1.0)
    >>> result.rainfall_excess_mm
    ((1.0, 0.0, 4.0),)
    >>> q = result.outlets_m3_s[0]
    >>> (len(q), q[0], q[1] > 0.0, result.dt_hours)
    (5, 0.0, True, 0.5)
    """
    return calculate_prepared_storm(
        prepare_catchment(catchment, kc=kc, m=m), storm, losses=losses, reach_implementation=reach_implementation
    )


def _validate_temporal_basis(storm: Storm, total_percent: float) -> None:
    """Preserve the combined-storm split even when ratios use a shared denominator."""
    if type(storm.preburst_bins) is not int:
        message = "Pre-burst split must be an integer."
        raise RoutingDomainError(message)
    if storm.pattern_basis == "combined_preburst_percent":
        split = storm.preburst_bins
        if not 0 < split < len(storm.percentages):
            message = "Combined pre-burst requires a positive prefix and a separate burst."
            raise RoutingDomainError(message)
        prefix = math.fsum(storm.percentages[:split])
        burst_weights = storm.percentages[split:]
        burst = math.fsum(burst_weights)
        # S1 checks the inclusive Decimal bounds exactly. Permit one adjacent
        # binary64 value at each bound for conversion and fsum roundoff only.
        # This is not an expansion of the source model's tolerance.
        lower = math.nextafter(99.95, -math.inf)
        upper = math.nextafter(100.05, math.inf)
        valid_burst = (
            matches_filtered_dry_burst(storm.timestep_hours, split, burst_weights)
            if prefix == 0
            else lower <= burst <= upper
        )
        if not valid_burst:
            message = (
                "Dry pre-burst requires the characterised filtered pattern."
                if prefix == 0
                else "Combined pre-burst requires positive weights and a full 100% burst segment."
            )
            raise RoutingDomainError(message)
        return
    if storm.preburst_bins != 0:
        message = "Only a combined pre-burst basis may carry a pre-burst split."
        raise RoutingDomainError(message)
    if storm.pattern_basis == "percent_of_depth":
        # Compare the endpoints directly: subtracting 100 in binary64 can reject
        # the existing inclusive 0.01% written-precision boundary.
        if not 99.99 <= total_percent <= 100.01:
            message = "Temporal pattern percentages must total 100 within printed precision."
            raise RoutingDomainError(message)
    elif storm.pattern_basis != "relative_weights":
        message = "Unsupported temporal basis."
        raise RoutingDomainError(message)


def _storm_rainfalls(catchment: Catchment, storm: Storm | PreparedRainfallStorm) -> tuple[tuple[float, ...], ...]:
    """Resolve forcing once; preserve the original percentage arithmetic."""
    rainfall_count = storm.rainfall_count if isinstance(storm, PreparedRainfallStorm) else len(storm.percentages)
    if not math.isfinite(storm.timestep_hours) or storm.timestep_hours <= 0:
        message = "Timestep must be finite and positive."
        raise RoutingDomainError(message)
    if (
        type(storm.calculation_increments) is not int
        or storm.calculation_increments < rainfall_count
        or not 0 < storm.calculation_increments <= 1_000_000
    ):
        message = "Calculation horizon must cover all rainfall bins."
        raise RoutingDomainError(message)
    return represented_storm_rainfalls(catchment, storm)


def _prepared_storm_rainfalls(catchment: Catchment, storm: PreparedRainfallStorm) -> tuple[tuple[float, ...], ...]:
    if (
        type(storm.subarea_count) is not int
        or storm.subarea_count != len(catchment.areas_km2)
        or storm.rainfall_count == 0
    ):
        message = "Prepared rainfall must bind every subarea and at least one increment."
        raise RoutingDomainError(message)
    if storm.rainfall_by_subarea_mm:
        if (
            storm.rainfall_mm
            or len(storm.rainfall_by_subarea_mm) != storm.subarea_count
            or any(len(series) != storm.rainfall_count for series in storm.rainfall_by_subarea_mm)
        ):
            message = "Spatial prepared rainfall requires exactly one series per subarea on a common grid."
            raise RoutingDomainError(message)
        return storm.rainfall_by_subarea_mm
    # The existing rainfall_excess kernel validates finite nonnegative depths
    # and applies losses once. Only the explicit uniform form broadcasts.
    return (storm.rainfall_mm,) * storm.subarea_count


def _area_free_rainfall(storm: Storm) -> tuple[tuple[float, ...], ...]:
    if storm.percentages or storm.depths_mm or storm.preburst_bins or storm.pattern_basis != "percent_of_depth":
        message = "Area-free routing requires an empty rainfall representation."
        raise RoutingDomainError(message)
    return ()


def represented_storm_rainfalls(
    catchment: Catchment, storm: Storm | PreparedRainfallStorm
) -> tuple[tuple[float, ...], ...]:
    """Return represented gross interval depths in catchment source order.

    Parameters
    ----------
    catchment : Catchment
        Catchment supplying the number and order of rainfall sources.
    storm : Storm or PreparedRainfallStorm
        Explicit weights and source depths or bound uniform or spatial
        interval depths.

    Returns
    -------
    tuple of tuple of float
        Depth in millimetres indexed first by source, then by rainfall
        interval. The result excludes the time-zero sample and any dry
        routing tail.

    Raises
    ------
    RoutingDomainError
        If the rainfall representation or its binding to sources is invalid.

    Notes
    -----
    This resolves the rainfall representation before applying losses.
    It does not validate the routing horizon or the values of precomputed
    gross depths. The event calculation checks these before routing.
    """
    if isinstance(storm, PreparedRainfallStorm):
        return _prepared_storm_rainfalls(catchment, storm)
    if not catchment.areas_km2:
        return _area_free_rainfall(storm)
    return _weighted_storm_rainfalls(catchment, storm)


def _weighted_storm_rainfalls(catchment: Catchment, storm: Storm) -> tuple[tuple[float, ...], ...]:
    if len(storm.depths_mm) != len(catchment.areas_km2):
        message = "Each subarea must have one rainfall depth."
        raise RoutingDomainError(message)
    for depth in storm.depths_mm:
        _check_finite_nonnegative(depth, "Rainfall depth")
    for percent in storm.percentages:
        _check_finite_nonnegative(percent, "Temporal percentage")
    try:
        total_percent = math.fsum(storm.percentages)
    except OverflowError as exc:
        message = "Temporal weights must have a finite positive denominator."
        raise RoutingDomainError(message) from exc
    if not math.isfinite(total_percent) or total_percent <= 0:
        message = "Temporal weights must have a finite positive denominator."
        raise RoutingDomainError(message)
    _validate_temporal_basis(storm, total_percent)
    # Ordinary percent-of-depth storms keep their original arithmetic. Relative
    # weights and combined pre-burst weights use the same scaled-ratio calculation.
    # For a combined storm, depth is the total event depth; carry losses through
    # the preceding bins into the full burst, without changing source tokens.
    relative_shares: tuple[float, ...] = ()
    if storm.pattern_basis in ("relative_weights", "combined_preburst_percent"):
        maximum = max(storm.percentages)
        scaled = tuple(value / maximum for value in storm.percentages)
        scaled_total = math.fsum(scaled)
        relative_shares = tuple(value / scaled_total for value in scaled)
        if any(value > 0 and share == 0 for value, share in zip(storm.percentages, relative_shares, strict=True)):
            message = "Relative storm weight ratios underflow to zero."
            raise RoutingDomainError(message)
    rainfalls = tuple(
        (
            tuple(share * depth for share in relative_shares)
            if relative_shares
            else tuple(percent * depth / total_percent for percent in storm.percentages)
        )
        for depth in storm.depths_mm
    )
    if relative_shares and any(
        depth > 0 and share > 0 and rainfall == 0
        for depth, bins in zip(storm.depths_mm, rainfalls, strict=True)
        for share, rainfall in zip(relative_shares, bins, strict=True)
    ):
        message = "Relative storm depth contribution underflows to zero."
        raise RoutingDomainError(message)
    return rainfalls


def _prepare_sources(
    prepared: PreparedCatchment, storm: Storm | PreparedRainfallStorm, losses: Losses
) -> tuple[tuple[tuple[float, ...], ...], tuple[tuple[float, ...], ...]]:
    catchment = prepared.catchment
    rainfalls = _storm_rainfalls(catchment, storm)
    fractions = catchment.impervious_fractions or (0.0,) * len(catchment.areas_km2)
    local_losses: dict[int, Losses] = {}
    for area in catchment.interstation:
        losses_at_site = area.losses
        if area.observed_volume_m3 is not None:
            continuing = _fit_interstation_continuing_loss(
                area, rainfalls, catchment.areas_km2, timestep_hours=storm.timestep_hours
            )
            losses_at_site = Losses(area.losses.initial_mm, continuing)
        local_losses.update(dict.fromkeys(area.source_ids, losses_at_site))
    excesses = tuple(
        rainfall_excess(
            rainfall,
            losses=local_losses.get(index, losses),
            timestep_hours=storm.timestep_hours,
            impervious_fraction=fi,
        )
        for index, (rainfall, fi) in enumerate(zip(rainfalls, fractions, strict=True), start=1)
    )
    count = storm.calculation_increments + 1
    sources = tuple(
        tuple(
            [0.0]
            + [depth * area / (3.6 * storm.timestep_hours) for depth in excess]
            + [0.0] * (count - len(excess) - 1)
        )
        for area, excess in zip(catchment.areas_km2, excesses, strict=True)
    )
    return excesses, sources


def _fit_interstation_continuing_loss(
    area: InterstationRouting,
    rainfalls: tuple[tuple[float, ...], ...],
    areas_km2: tuple[float, ...],
    *,
    timestep_hours: float,
) -> float:
    """Solve the continuous clipped-bin loss balance on independently prepared rainfall."""
    target = area.observed_volume_m3
    if target is None or not math.isfinite(target) or target <= 0.0:
        message = "Observed net interstation flow must be positive and finite."
        raise RoutingDomainError(message)
    bins = sorted(
        (depth, areas_km2[source - 1] * 1000)
        for source in area.source_ids
        for depth in rainfall_excess(
            rainfalls[source - 1], losses=Losses(area.losses.initial_mm, 0), timestep_hours=timestep_hours
        )
        if depth > 0.0
    )
    volume = math.fsum(depth * scale for depth, scale in bins)
    area_sum = math.fsum(scale for _, scale in bins)
    if target > volume:
        message = "Observed net interstation flow exceeds rainfall available after initial loss."
        raise RoutingDomainError(message)
    for depth, scale in bins:
        allowance = (volume - target) / area_sum
        if allowance <= depth:
            return allowance / timestep_hours
        volume -= depth * scale
        area_sum -= scale
    message = "No continuing loss satisfies the observed interstation volume."
    raise RoutingDomainError(message)


def _sum_series(left: tuple[float, ...], right: tuple[float, ...], message: str) -> tuple[float, ...]:
    summed: list[float] = []
    finite = True
    for a, b in zip(left, right, strict=True):
        value = a + b
        if not math.isfinite(value):
            finite = False
        summed.append(value)
    # Finish the strict zip before refusing overflow, as in the reference path.
    if not finite:
        raise RoutingNumericalError(message)
    return tuple(summed)


def _apply_channel_transfer(
    incoming: tuple[float, ...], requested: tuple[float, ...], *, inflow: bool, position: int
) -> ChannelTransferDiagnostic:
    """Apply a zero-storage exchange at existing sample times, with no legacy precision casts."""
    actual = requested if inflow else tuple(min(q, demand) for q, demand in zip(incoming, requested, strict=True))
    downstream = (
        _sum_series(incoming, actual, "Channel inflow discharge overflowed.")
        if inflow
        else tuple(q - removed for q, removed in zip(incoming, actual, strict=True))
    )
    return ChannelTransferDiagnostic(position, inflow, incoming, requested, downstream, actual)


def _requested_channel_transfer(
    incoming: tuple[float, ...],
    command: Control,
    position: int,
    transfer_grid: dict[int, tuple[float, ...]],
    saved: dict[int, tuple[float, ...]],
) -> tuple[float, ...]:
    """Resolve a fresh request on the existing physical grid."""
    if command.reuse_channel_io:
        try:
            return saved[command.channel_io_id]
        except KeyError as exc:
            message = "Unresolved channel I/O hydrograph ID."
            raise RoutingDomainError(message) from exc
    if command.channel_io_formula is None and not command.channel_io_table:
        return transfer_grid[position]
    return _sampled_demand(incoming, command)


def _sampled_demand(incoming: tuple[float, ...], command: Control) -> tuple[float, ...]:
    if (formula := command.channel_io_formula) is not None:
        a, b, c, d = formula
        try:
            requested = tuple(a + c * max(q - b, 0.0) ** d for q in incoming)
        except OverflowError as exc:
            message = "Channel I/O formula overflowed."
            raise RoutingNumericalError(message) from exc
        if any(not math.isfinite(value) for value in requested):
            message = "Channel I/O formula overflowed."
            raise RoutingNumericalError(message)
        return requested
    if pairs := command.channel_io_table:
        discharges = tuple(q for q, _ in pairs)
        requested_list: list[float] = []
        for q in incoming:
            if q <= discharges[0]:
                requested_list.append(0.0)
                continue
            upper = bisect_left(discharges, q)
            if upper == len(pairs):
                message = f"Discharge {q} m3/s is outside the channel I/O table range."
                raise RoutingDomainError(message)
            q0, y0 = pairs[upper - 1]
            q1, y1 = pairs[upper]
            fraction = (q - q0) / (q1 - q0)
            requested_list.append(y0 + fraction * (y1 - y0))
        return tuple(requested_list)
    message = "Expected a formula or table for discharge-dependent channel demand."
    raise RoutingDomainError(message)


def _concentrated_channel_transfer(
    incoming: tuple[float, ...] | None,
    command: Control,
    position: int,
    transfer_grid: dict[int, tuple[float, ...]],
    saved: dict[int, tuple[float, ...]],
    horizon: int,
) -> ChannelTransferDiagnostic:
    """Execute a concentrated operation and retain its identified stored branch."""
    if incoming is None:
        if command.channel_io_type != 1 or (
            not command.reuse_channel_io and (command.channel_io_formula is not None or command.channel_io_table)
        ):
            message = "Channel I/O needs a running hydrograph or a prescribed/recovered inflow."
            raise RoutingDomainError(message)
        incoming = (0.0,) * horizon
    requested = _requested_channel_transfer(incoming, command, position, transfer_grid, saved)
    record = _apply_channel_transfer(incoming, requested, inflow=command.channel_io_type == 1, position=position)
    if command.channel_io_id and not command.reuse_channel_io:
        if command.channel_io_id in saved:
            message = f"Duplicate stored channel I/O hydrograph ID {command.channel_io_id}."
            raise RoutingDomainError(message)
        saved[command.channel_io_id] = record.downstream if command.channel_io_type == -1 else record.transfer
    return record


def _prescribed_transfer_grid(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    prescribed_transfers: tuple[tuple[int, int, tuple[float, ...]], ...],
) -> dict[int, tuple[float, ...]]:
    transfer_positions = tuple(
        index for index, command in enumerate(prepared.catchment.controls) if command.code in (9, 19)
    )
    prescribed_positions = tuple(
        index
        for index in transfer_positions
        if prepared.catchment.controls[index].channel_io_formula is None
        and not prepared.catchment.controls[index].channel_io_table
        and not prepared.catchment.controls[index].reuse_channel_io
    )
    if tuple(item[0] for item in prescribed_transfers) != prescribed_positions:
        message = "Prescribed transfer definitions must match channel I/O controls in order."
        raise RoutingDomainError(message)
    if transfer_positions and not isinstance(storm, Storm) and not prepared.catchment.areas_km2:
        message = "Channel transfer requires a supplied DESIGN storm."
        raise RoutingDomainError(message)
    transfer_grid: dict[int, tuple[float, ...]] = {}
    count = storm.calculation_increments + 1
    for index, start, values in prescribed_transfers:
        finish = start + len(values)
        if type(start) is not int or start < 0 or len(values) < 2 or finish > count:
            message = "Prescribed channel transfer does not fit the calculation grid."
            raise RoutingDomainError(message)
        for value in values:
            _check_finite_nonnegative(value, "Prescribed channel transfer")
        transfer_grid[index + 1] = (0.0,) * start + values + (0.0,) * (count - finish)
    return transfer_grid


def _validate_area_free_event(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    losses: Losses,
    transfer_grid: dict[int, tuple[float, ...]],
) -> None:
    if prepared.catchment.areas_km2:
        return
    # The empty rainfall sequence validates losses without creating sources.
    rainfall_excess((), losses=losses, timestep_hours=storm.timestep_hours)
    wet_inlet = any(
        values[0] and prepared.catchment.controls[position - 1].channel_io_type == 1
        for position, values in transfer_grid.items()
    )
    if prepared.route_factors and (losses != Losses(0, 0) or wet_inlet):
        message = "Area-free channel routing requires zero first-sample inflow and zero IL/CL losses."
        raise RoutingDomainError(message)


def _validate_engineering_reach_backend(prepared: PreparedCatchment, reach_implementation: ReachImplementation) -> bool:
    """Refuse unsupported selections without silently changing reach kernels."""
    has_transfers = any(command.code in (9, 19) for command in prepared.catchment.controls)
    if reach_implementation != "reference":
        if not has_transfers and any(
            command.code not in (1, 2, 3, 4, 5, 7) or command.reach_type != ReachType.NATURAL
            for command in prepared.catchment.controls
        ):
            message = "Compiled engineering reaches require ordinary natural-reach controls 1/2/3/4/5/7."
            raise RoutingDomainError(message)
        validate_reach_implementation(reach_implementation)
    return has_transfers


def calculate_prepared_storm(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    *,
    losses: Losses,
    route_storage: Callable[[Storage, tuple[float, ...], int], tuple[float, ...]] | None = None,
    prescribed_transfers: tuple[tuple[int, int, tuple[float, ...]], ...] = (),
    reach_implementation: ReachImplementation = "reference",
) -> StormResult:
    """Route the engineering-v1 method with reusable geometry and fresh event state.

    Parameters
    ----------
    prepared : PreparedCatchment
        Event-independent geometry and coefficients from `prepare_catchment`.
    storm : Storm or PreparedRainfallStorm
        Explicit storm or precomputed gross interval depths on a uniform clock.
    losses : Losses
        Catchment losses, subject to overrides for interstation parameter areas.
    route_storage : callable, optional
        Fixed-storage routing callback receiving a `Storage` relation, the
        incoming discharge series in cubic metres per second, and the
        one-based control index. It returns discharge on the same grid.
    prescribed_transfers : tuple of tuple, optional
        Tuples of zero-based control index, starting sample index, and
        requested discharge series in cubic metres per second. Supply
        entries in the order of the controls that require prescribed input.
        Values outside each series on the calculation grid are zero.
    reach_implementation : ReachImplementation, optional
        Explicit numerical backend for supported reach controls.

    Returns
    -------
    StormResult
        One discharge series per print control, with `calculation_increments + 1`
        samples at the original reporting step. Includes available sampled
        transfer and translation diagnostics.

    Raises
    ------
    RoutingDomainError
        If forcing, losses, transfer bindings or the requested control
        profile are outside the supported domain.
    RoutingNumericalError
        If a numerical operation exceeds its supported bounds.
    ReachImplementationUnavailableError
        If the selected backend is unavailable.

    Notes
    -----
    Excess depth P in millimetres over source area A in square kilometres
    contributes `P * A / (3.6 * dt)` cubic metres per second at the end of
    the interval of duration dt hours. Use the conservative methods for
    actual routed interval volumes and storage continuity records. See
    the PyRORB engine and CMD feature matrix guides for applicability.

    For a finite negative trapezoidal target on an eligible short grid,
    repeat the event with finer ordinary steps. A refined result includes
    `routing_substeps` and actual interval volumes on the reporting grid.
    Fixed storage, translation, or exhaustion of the refinement budget
    causes explicit refusal when the original step cannot be solved.
    """
    has_transfers = _validate_engineering_reach_backend(prepared, reach_implementation)
    transfer_grid = _prescribed_transfer_grid(prepared, storm, prescribed_transfers)
    _validate_area_free_event(prepared, storm, losses, transfer_grid)
    excesses, sources = _prepare_sources(prepared, storm, losses)
    try:
        return _ordinary_network(
            prepared, storm, excesses, sources, transfer_grid, route_storage, reach_implementation, has_transfers
        )
    except NegativeRoutingTargetError:
        # Never replay a stateful storage callback or reinterpret a transport delay.
        # Preserve the existing strict refusal for coarser event grids.
        if storm.timestep_hours > 0.5:
            raise
        if any(c.code in (6, 16, 8, 18) for c in prepared.catchment.controls):
            message = (
                "Negative routing target. Ordinary recession refinement cannot replay storage or translation. "
                "Reduce the reporting timestep."
            )
            raise RoutingNumericalError(message) from None

    # With a negative target, even zero endpoint outflow would discharge more
    # than the available water. Restart from the original event, not a clipped
    # state. Keep every confluence and transfer on the same internal clock.
    return _refine_ordinary_network(
        prepared, storm, excesses, sources, transfer_grid, reach_implementation, has_transfers
    )


def _ordinary_network(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    excesses: tuple[tuple[float, ...], ...],
    sources: tuple[tuple[float, ...], ...],
    transfer_grid: dict[int, tuple[float, ...]],
    route_storage: Callable[[Storage, tuple[float, ...], int], tuple[float, ...]] | None,
    reach_implementation: ReachImplementation,
    has_transfers: bool,
) -> StormResult:
    if reach_implementation == "numba" and not has_transfers:
        outputs, terminal = _route_compiled_network(prepared, sources, storm.timestep_hours)
        return StormResult(
            outputs,
            excesses,
            sources,
            prepared.average_distance_km,
            prepared.route_factors,
            storm.timestep_hours,
            terminal if prepared.catchment.unprinted_outlet_node is not None else None,
        )

    def route(incoming: tuple[float, ...], coefficient: float, exponent: float) -> tuple[float, ...]:
        if not prepared.catchment.areas_km2 and incoming[0] != 0:
            message = "Area-free channel routing requires zero effective first-sample reach inflow."
            raise RoutingDomainError(message)
        return route_reach(
            incoming,
            coefficient_k=coefficient,
            exponent_m=exponent,
            time_step_hours=storm.timestep_hours,
            implementation=reach_implementation,
        )

    translations: list[TranslationDiagnostic] = []

    def record_translation(position: int, before: tuple[float, ...], after: tuple[float, ...]) -> None:
        translations.append(TranslationDiagnostic(position, before, after))

    transfers: list[ChannelTransferDiagnostic] = []
    saved: dict[int, tuple[float, ...]] = {}

    def route_transfer(incoming: tuple[float, ...] | None, command: Control, position: int) -> tuple[float, ...]:
        record = _concentrated_channel_transfer(
            incoming, command, position, transfer_grid, saved, storm.calculation_increments + 1
        )
        transfers.append(record)
        return record.transfer if command.channel_io_type == -1 else record.downstream

    def route_lateral(
        incoming: tuple[float, ...], share: _LateralShare, reach_index: int, at_outlet: bool
    ) -> tuple[float, ...]:
        position = share.control_index_one_based
        command = prepared.catchment.controls[position - 1]
        requested = _requested_channel_transfer(incoming, command, position, transfer_grid, saved)
        half = tuple(q * share.half_share for q in requested)
        record = _apply_channel_transfer(incoming, half, inflow=command.channel_io_type == 1, position=position)
        transfers.append(
            LateralChannelTransferDiagnostic(
                position,
                record.inflow_to_channel,
                record.upstream,
                record.requested,
                record.downstream,
                record.transfer,
                reach_index,
                at_outlet,
            )
        )
        return record.downstream

    outputs, terminal = _route_network(
        prepared,
        sources,
        route=route,
        combine=_sum_series,
        translate=translate_hydrograph,
        route_storage=route_storage,
        record_translation=record_translation,
        route_transfer=route_transfer,
        route_lateral=route_lateral,
    )
    return StormResult(
        outputs,
        excesses,
        sources,
        prepared.average_distance_km,
        prepared.route_factors,
        storm.timestep_hours,
        terminal if prepared.catchment.unprinted_outlet_node is not None else None,
        tuple(translations),
        tuple(transfers),
    )


def _route_compiled_network(
    prepared: PreparedCatchment, sources: tuple[tuple[float, ...], ...], timestep_hours: float
) -> tuple[tuple[tuple[float, ...], ...], tuple[float, ...] | None]:
    """Keep binary64 buffers across ordinary controls; retain the shared stack machine."""
    from array import array  # noqa: PLC0415 -- buffers are only needed on the optional path

    from ._engineering_compiled import combine_arrays, route_array  # noqa: PLC0415 -- optional dependency is lazy

    def route(incoming: "array[float]", coefficient: float, exponent: float) -> "array[float]":
        return route_array(
            incoming,
            coefficient_k=coefficient,
            exponent_m=exponent,
            time_step_hours=timestep_hours,
            recession_floor=False,
        )

    outputs, terminal = _route_network(
        prepared,
        tuple(array("d", source) for source in sources),
        route=route,
        combine=combine_arrays,
    )
    return tuple(tuple(output) for output in outputs), None if terminal is None else tuple(terminal)


def _interval_volumes(flow: ConservativeFlow, substeps: int, step: float) -> tuple[float, ...]:
    means = flow.interval_means_m3_s
    volumes = tuple(
        3600.0 * step * math.fsum(means[index : index + substeps]) for index in range(0, len(means), substeps)
    )
    if any(not math.isfinite(value) for value in volumes):
        message = "Conservative flux volume overflowed."
        raise RoutingNumericalError(message)
    return volumes


def _combine_conservative(left: ConservativeFlow, right: ConservativeFlow, message: str) -> ConservativeFlow:
    edges = tuple(
        (a + c, b + d) for (a, b), (c, d) in zip(left.interval_fluxes_m3_s, right.interval_fluxes_m3_s, strict=True)
    )
    if any(not math.isfinite(a) or not math.isfinite(b) for a, b in edges):
        raise RoutingNumericalError(message)
    return ConservativeFlow(
        _sum_series(left.samples_m3_s, right.samples_m3_s, message),
        _sum_series(left.interval_means_m3_s, right.interval_means_m3_s, message),
        edges,
    )


def _needs_fixed_flux_shapes(prepared: PreparedCatchment) -> bool:
    return any(
        command.channel_io_type != 1
        or command.channel_io_formula is not None
        or command.channel_io_table
        or command.channel_io_id
        or command.reuse_channel_io
        for command in prepared.catchment.controls
        if command.code in (9, 19)
    )


class _ConservativeInflows(Generic[_Flow]):
    """Event-local zero-storage source addition, independent of the internal flux representation."""

    def __init__(
        self,
        transfer_grid: dict[int, tuple[float, ...]],
        *,
        hours: float,
        lift: Callable[[tuple[float, ...]], _Flow],
        combine: Callable[[_Flow, _Flow, str], _Flow],
        samples: Callable[[_Flow], tuple[float, ...]],
        volumes: Callable[[_Flow], tuple[float, ...]],
    ) -> None:
        self._transfer_grid = transfer_grid
        self._half_interval_seconds = 1800 * hours
        self._lift = lift
        self._combine = combine
        self._samples = samples
        self._volumes = volumes
        self.records: list[ChannelTransferDiagnostic] = []
        self.balances: list[ConservativeChannelTransferBalance] = []

    def concentrated(self, incoming: _Flow | None, _command: Control, position: int) -> _Flow:
        return self._add(incoming, position, self._transfer_grid[position], None, None)

    def lateral(self, incoming: _Flow, share: _LateralShare, reach: int, at_outlet: bool) -> _Flow:
        position = share.control_index_one_based
        values = tuple(value * share.half_share for value in self._transfer_grid[position])
        if share.half_share > 0 and any(
            original > 0 and weighted == 0
            for original, weighted in zip(self._transfer_grid[position], values, strict=True)
        ):
            message = "Positive distributed channel inflow underflowed at the half-share."
            raise RoutingNumericalError(message)
        return self._add(incoming, position, values, reach, at_outlet)

    def verify_totals(self, *, exclude: set[int] | None = None) -> None:
        """Reconcile each declaration against its unsplit actual forcing."""
        grouped: dict[int, list[ConservativeChannelTransferBalance]] = {}
        for balance in self.balances:
            grouped.setdefault(balance.control_index_one_based, []).append(balance)
        for position, values in self._transfer_grid.items():
            if exclude is not None and position in exclude:
                continue
            records = grouped.get(position)
            if not records:
                message = "Conservative channel inflow declaration has no physical operation."
                raise RoutingNumericalError(message)
            for (left, right), portions in zip(
                pairwise(values), zip(*(record.transfer_volume_m3 for record in records), strict=True), strict=True
            ):
                # Independent linear-forcing integral: scale before halving
                # ordinates so representable subnormal water cannot disappear
                # in the lift or the distributed half-share.
                target = left * self._half_interval_seconds + right * self._half_interval_seconds
                actual = math.fsum(portions)
                if not math.isfinite(target) or (target == 0 and (left > 0 or right > 0)):
                    message = "Prescribed channel inflow volume is not representable."
                    raise RoutingNumericalError(message)
                if not math.isfinite(actual) or abs(target - actual) > 1e-9 * max(target, actual):
                    message = "Conservative channel inflow volume does not reconcile with its prescribed forcing."
                    raise RoutingNumericalError(message)

    def _add(
        self,
        incoming: _Flow | None,
        position: int,
        values: tuple[float, ...],
        reach: int | None,
        at_outlet: bool | None,
    ) -> _Flow:
        forcing = self._lift(values)
        actual = self._volumes(forcing)
        if incoming is None:
            zero_samples = (0.0,) * len(values)
            zero_volumes = (0.0,) * len(actual)
            upstream_samples, upstream_volumes = zero_samples, zero_volumes
            outgoing = forcing
        else:
            upstream_samples, upstream_volumes = self._samples(incoming), self._volumes(incoming)
            outgoing = self._combine(incoming, forcing, "Conservative channel inflow discharge overflowed.")
        downstream_samples = self._samples(outgoing)
        # The reporting samples and actual interval volumes serve distinct contracts.
        if reach is None:
            record = ChannelTransferDiagnostic(position, True, upstream_samples, values, downstream_samples, values)
        else:
            if at_outlet is None:
                message = "Conservative lateral inflow requires a reach end."
                raise RoutingDomainError(message)
            record = LateralChannelTransferDiagnostic(
                position, True, upstream_samples, values, downstream_samples, values, reach, at_outlet
            )
        self.records.append(record)
        self.balances.append(
            ConservativeChannelTransferBalance(
                position, reach, at_outlet, upstream_volumes, self._volumes(outgoing), actual
            )
        )
        return outgoing


class _ConservativeTransfers(_ConservativeInflows[_Flow]):
    """Resolve event-local requests and retain one physical account per operation."""

    def __init__(
        self,
        prepared: PreparedCatchment,
        transfer_grid: dict[int, tuple[float, ...]],
        *,
        horizon: int,
        hours: float,
        lift: Callable[[tuple[float, ...]], _Flow],
        combine: Callable[[_Flow, _Flow, str], _Flow],
        samples: Callable[[_Flow], tuple[float, ...]],
        volumes: Callable[[_Flow], tuple[float, ...]],
        partition: Callable[[_Flow, _Flow | FormulaFlux | TableFlux, ChannelTransferDiagnostic], tuple[_Flow, _Flow]],
        scale: Callable[[_Flow, float], _Flow],
        sampled_law: Callable[[_Flow, Control, float], _Flow] | None = None,
    ) -> None:
        self._sampled_law = sampled_law
        super().__init__(transfer_grid, hours=hours, lift=lift, combine=combine, samples=samples, volumes=volumes)
        self._controls = prepared.catchment.controls
        self._horizon = horizon
        self._partition = partition
        self._scale = scale
        self._saved: dict[int, tuple[_Flow, bool]] = {}
        self._recoveries: dict[int, list[tuple[float, ...]]] = {}

    def concentrated(self, incoming: _Flow | None, command: Control, position: int) -> _Flow:
        if position in self._transfer_grid and command.channel_io_type == 1 and not command.channel_io_id:
            return super().concentrated(incoming, command, position)
        if incoming is None:
            if command.channel_io_type != 1 or not (command.reuse_channel_io or position in self._transfer_grid):
                message = "Channel I/O needs a running hydrograph or a prescribed/recovered inflow."
                raise RoutingDomainError(message)
            incoming = self._lift((0.0,) * self._horizon)
        return self._exchange(incoming, command, position)

    def lateral(self, incoming: _Flow, share: _LateralShare, reach: int, at_outlet: bool) -> _Flow:
        position = share.control_index_one_based
        command = self._controls[position - 1]
        if position in self._transfer_grid and command.channel_io_type == 1:
            return super().lateral(incoming, share, reach, at_outlet)
        return self._exchange(incoming, command, position, share.half_share, reach, at_outlet)

    def _forcing(self, command: Control, position: int, share: float) -> tuple[_Flow | FormulaFlux | TableFlux, bool]:
        if command.reuse_channel_io:
            saved, diverted = self._saved[command.channel_io_id]
            return (saved if share == 1 else self._scale(saved, share)), diverted
        if command.channel_io_formula is not None:
            a, b, c, d = command.channel_io_formula
            return FormulaFlux(scale_transfer(a, share), b, scale_transfer(c, share), d), False
        if command.channel_io_table:
            return TableFlux(
                tuple(q for q, _ in command.channel_io_table),
                tuple(scale_transfer(q, share) for _, q in command.channel_io_table),
            ), False
        return self._lift(tuple(scale_transfer(q, share) for q in self._transfer_grid[position])), False

    def _exchange(
        self,
        incoming: _Flow,
        command: Control,
        position: int,
        share: float = 1.0,
        reach: int | None = None,
        at_outlet: bool | None = None,
    ) -> _Flow:
        if self._sampled_law is not None and (command.channel_io_formula is not None or command.channel_io_table):
            forcing, recovered = self._sampled_law(incoming, command, share), False
        else:
            forcing, recovered = self._forcing(command, position, share)
        inflow = command.channel_io_type == 1
        upstream = self._samples(incoming)
        if isinstance(forcing, (FormulaFlux, TableFlux)):
            requested = tuple(forcing(q) for q in upstream)
        else:
            requested = self._samples(forcing)
        record = _apply_channel_transfer(upstream, requested, inflow=inflow, position=position)
        if inflow and not isinstance(forcing, (FormulaFlux, TableFlux)):
            actual, downstream = forcing, self._combine(incoming, forcing, "Conservative channel inflow overflowed.")
        else:
            actual, downstream = self._partition(incoming, forcing, record)
        return self._retain(record, command, incoming, actual, downstream, recovered, reach, at_outlet)

    def _retain(
        self,
        record: ChannelTransferDiagnostic,
        command: Control,
        incoming: _Flow,
        actual: _Flow,
        downstream: _Flow,
        recovered: bool,
        reach: int | None,
        at_outlet: bool | None,
    ) -> _Flow:
        if reach is not None and at_outlet is not None:
            record = LateralChannelTransferDiagnostic(
                record.control_index_one_based,
                record.inflow_to_channel,
                record.upstream,
                record.requested,
                record.downstream,
                record.transfer,
                reach,
                at_outlet,
            )
        self.records.append(record)
        outgoing, transferred = self._volumes(downstream), self._volumes(actual)
        sign: Literal[-1, 0, 1] = 1 if record.inflow_to_channel else -1
        change: tuple[float, ...] = ()
        identifier = command.channel_io_id
        effluent_first = command.channel_io_type == -1
        if identifier and not command.reuse_channel_io:
            self._saved[identifier] = (downstream if effluent_first else actual, not record.inflow_to_channel)
            if not record.inflow_to_channel:
                sign = 0
                change = outgoing if effluent_first else transferred
        if recovered:
            sign = 0
            change = tuple(-volume for volume in transferred)
            self._recoveries.setdefault(identifier, []).append(transferred)
        self.balances.append(
            ConservativeChannelTransferBalance(
                record.control_index_one_based,
                reach,
                at_outlet,
                self._volumes(incoming),
                outgoing,
                transferred,
                record.inflow_to_channel,
                sign,
                change,
            )
        )
        return actual if effluent_first else downstream

    def verify_totals(self, *, exclude: set[int] | None = None) -> None:
        positions = {index for index, ctl in enumerate(self._controls, 1) if ctl.channel_io_type != 1}
        super().verify_totals(exclude=positions if exclude is None else positions | exclude)
        for identifier, records in self._recoveries.items():
            saved, _ = self._saved[identifier]
            for original, portions in zip(self._volumes(saved), zip(*records, strict=True), strict=True):
                recovered = math.fsum(portions)
                if abs(original - recovered) > 1e-9 * max(original, recovered):
                    message = "Conservative recovery does not reconcile with the stored diversion volume."
                    raise RoutingNumericalError(message)


def calculate_prepared_conservative_storm(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    *,
    losses: Losses,
    routing_substeps: int,
    prescribed_transfers: tuple[tuple[int, int, tuple[float, ...]], ...] = (),
) -> ConservativeStormResult:
    """Route the conservative-theta/1 method with a fixed internal subdivision.

    Parameters
    ----------
    prepared : PreparedCatchment
        Event-independent geometry and coefficients.
    storm : Storm or PreparedRainfallStorm
        Gross rainfall forcing on the reporting grid.
    losses : Losses
        Catchment losses, subject to overrides for interstation parameter areas.
    routing_substeps : int
        Number of equal routing substeps in each reporting interval, from
        1 to 256. The routing grid is limited to one million increments.
    prescribed_transfers : tuple of tuple, optional
        Prescribed channel input on the reporting grid. See
        `calculate_prepared_storm` for the indices and units.

    Returns
    -------
    ConservativeStormResult
        Sampled discharges in cubic metres per second on the reporting clock
        and actual integrated interval volumes and storage in cubic metres.

    Raises
    ------
    RoutingDomainError
        If forcing, network controls or the selected resolution are unsupported.
    RoutingNumericalError
        If numerical limits or continuity tolerances are exceeded.

    Notes
    -----
    The loss calculation and reported samples retain the original clocks.
    This method integrates linearly interpolated source flux on the finer grid
    and passes actual interval means between reaches. Select this method
    explicitly. It does not replace engineering-v1 or a persisted engine
    selection, and calculation success establishes no native equivalence.
    """
    has_transfers = any(command.code in (9, 19) for command in prepared.catchment.controls)
    _validate_conservative_mixed_controls(prepared, storm.calculation_increments + 1)
    track_flux = _needs_fixed_flux_shapes(prepared)
    excesses, sources = _prepare_sources(prepared, storm, losses)
    transfer_grid = _prescribed_transfer_grid(prepared, storm, prescribed_transfers)
    if has_transfers:
        _validate_area_free_event(prepared, storm, losses, transfer_grid)

    def lift(source: tuple[float, ...]) -> ConservativeFlow:
        return linear_source_flow(source, substeps=routing_substeps, retain_flux=track_flux)

    flows = tuple(lift(source) for source in sources)
    if has_transfers and not sources:
        # The ordinary source constructor enforces these existing bounds.
        # Area-free transfers have no rainfall source on which to run it.
        if type(routing_substeps) is not int or not 1 <= routing_substeps <= 256:
            message = "Routing substeps must be an explicit integer in [1, 256]."
            raise RoutingDomainError(message)
        if storm.calculation_increments * routing_substeps > 1_000_000:
            message = "Explicit routing grid exceeds one million increments."
            raise RoutingDomainError(message)
    step = storm.timestep_hours / routing_substeps
    if step <= 0.0:
        message = "Explicit routing subdivision underflowed."
        raise RoutingDomainError(message)
    return _fixed_network_result(
        prepared,
        storm.timestep_hours,
        storm.calculation_increments + 1,
        excesses,
        sources,
        flows,
        routing_substeps=routing_substeps,
        step=step,
        transfer_grid=transfer_grid,
        lift=lift,
        has_transfers=has_transfers,
    )


def _refine_ordinary_network(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    excesses: tuple[tuple[float, ...], ...],
    sources: tuple[tuple[float, ...], ...],
    transfer_grid: dict[int, tuple[float, ...]],
    implementation: ReachImplementation,
    has_transfers: bool,
) -> ConservativeStormResult:
    """Repeat the ordinary recurrence, retaining its chosen backend and actual volumes."""
    subdivisions = 16
    while True:
        step = storm.timestep_hours / subdivisions
        if step <= 0 or storm.calculation_increments * subdivisions > 1_000_000:
            message = "Ordinary recession refinement exceeds the representable or supported routing grid."
            raise RoutingNumericalError(message)

        def lift(source: tuple[float, ...], count: int = subdivisions) -> ConservativeFlow:
            return linear_source_flow(source, substeps=count)

        try:
            return _fixed_network_result(
                prepared,
                storm.timestep_hours,
                storm.calculation_increments + 1,
                excesses,
                sources,
                tuple(lift(source) for source in sources),
                routing_substeps=subdivisions,
                step=step,
                transfer_grid=transfer_grid,
                lift=lift,
                has_transfers=has_transfers,
                ordinary_backend=implementation,
            )
        except NegativeRoutingTargetError:
            if subdivisions == 256:
                raise
            subdivisions *= 4


def _fixed_network_result(
    prepared: PreparedCatchment,
    hours: float,
    horizon: int,
    excesses: tuple[tuple[float, ...], ...],
    sources: tuple[tuple[float, ...], ...],
    flows: tuple[ConservativeFlow, ...],
    *,
    routing_substeps: int,
    step: float,
    transfer_grid: dict[int, tuple[float, ...]],
    lift: Callable[[tuple[float, ...]], ConservativeFlow],
    has_transfers: bool,
    ordinary_backend: ReachImplementation | None = None,
) -> ConservativeStormResult:
    balances: list[ConservativeReachBalance] = []

    def samples(flow: ConservativeFlow) -> tuple[float, ...]:
        return flow.samples_m3_s[::routing_substeps]

    def volumes(flow: ConservativeFlow) -> tuple[float, ...]:
        return _interval_volumes(flow, routing_substeps, step)

    def route_with_balance(
        incoming: ConservativeFlow, coefficient: float, exponent: float
    ) -> tuple[ConservativeFlow, ConservativeReachBalance]:
        if ordinary_backend is None:
            outgoing, implicit_steps = route_conservative_reach(
                incoming, coefficient_k=coefficient, exponent_m=exponent, time_step_hours=step
            )
        else:
            routed = route_reach(
                incoming.samples_m3_s,
                coefficient_k=coefficient,
                exponent_m=exponent,
                time_step_hours=step,
                implementation=ordinary_backend,
            )
            outgoing = linear_source_flow(routed, substeps=1)
            implicit_steps = 0
        storage = tuple(storage_volume(q, coefficient_k=coefficient, exponent_m=exponent) for q in samples(outgoing))
        return outgoing, ConservativeReachBalance(volumes(incoming), volumes(outgoing), storage, implicit_steps)

    def route(incoming: ConservativeFlow, coefficient: float, exponent: float) -> ConservativeFlow:
        if not prepared.catchment.areas_km2 and incoming.samples_m3_s[0] != 0:
            message = "Area-free channel routing requires zero effective first-sample reach inflow."
            raise RoutingDomainError(message)
        outgoing, balance = route_with_balance(incoming, coefficient, exponent)
        balances.append(balance)
        return outgoing

    def partition(
        incoming: ConservativeFlow,
        forcing: ConservativeFlow | FormulaFlux | TableFlux,
        record: ChannelTransferDiagnostic,
    ) -> tuple[ConservativeFlow, ConservativeFlow]:
        return fixed_exchange(incoming, forcing, inflow=record.inflow_to_channel)

    inflows = (
        _ConservativeTransfers(
            prepared,
            transfer_grid,
            horizon=horizon,
            hours=hours,
            lift=lift,
            combine=_combine_conservative,
            samples=samples,
            volumes=volumes,
            partition=partition if ordinary_backend is None else _partition_ordinary_flow,
            scale=scale_fixed_flux if ordinary_backend is None else _scale_ordinary_flow,
            sampled_law=_sampled_ordinary_law if ordinary_backend is not None else None,
        )
        if has_transfers
        else None
    )
    controls = _ConservativeControls(
        route_with_balance,
        samples,
        volumes,
        lambda flow, shift: _delay_fixed_flux(flow, shift * routing_substeps),
    )
    outputs, terminal = _route_network(
        prepared,
        flows,
        route=route,
        combine=_combine_conservative,
        route_storage=controls.route_storage if has_transfers else None,
        translate=controls.translate if has_transfers else None,
        record_translation=controls.record_translation if has_transfers else None,
        route_transfer=None if inflows is None else inflows.concentrated,
        route_lateral=None if inflows is None else inflows.lateral,
    )
    if inflows is not None:
        inflows.verify_totals()
    unprinted = terminal if prepared.catchment.unprinted_outlet_node is not None else None
    return ConservativeStormResult(
        tuple(flow.samples_m3_s[::routing_substeps] for flow in outputs),
        excesses,
        sources,
        prepared.average_distance_km,
        prepared.route_factors,
        hours,
        unprinted_outlet_m3_s=None if unprinted is None else unprinted.samples_m3_s[::routing_substeps],
        channel_transfers=() if inflows is None else tuple(inflows.records),
        channel_transfer_balances=() if inflows is None else tuple(inflows.balances),
        translations=tuple(controls.translations),
        translation_balances=tuple(controls.translation_balances),
        fixed_storage_balances=tuple(controls.storage_balances),
        routing_substeps=routing_substeps,
        routing_method="engineering-v1" if ordinary_backend is not None else "conservative-theta/1",
        outlet_interval_volumes_m3=tuple(_interval_volumes(flow, routing_substeps, step) for flow in outputs),
        reach_balances=tuple(balances),
        unprinted_outlet_interval_volumes_m3=(
            None if unprinted is None else _interval_volumes(unprinted, routing_substeps, step)
        ),
    )


def _sampled_ordinary_law(incoming: ConservativeFlow, command: Control, share: float) -> ConservativeFlow:
    # Evaluate the full ordinary demand first, including at internal
    # extrema. Scaling a law before applying it can mask overflow.
    requested = _sampled_demand(incoming.samples_m3_s, command)
    return linear_source_flow(tuple(q * share for q in requested), substeps=1)


def _partition_ordinary_flow(
    incoming: ConservativeFlow,
    forcing: ConservativeFlow | FormulaFlux | TableFlux,
    record: ChannelTransferDiagnostic,
) -> tuple[ConservativeFlow, ConservativeFlow]:
    # Ordinary exchanges are sampled, including threshold and availability
    # clipping. Apply them at every refined knot before integrating.
    q = incoming.samples_m3_s
    if not isinstance(forcing, ConservativeFlow):
        message = "Refined ordinary exchange requires sampled forcing."
        raise RoutingDomainError(message)
    fine = _apply_channel_transfer(
        q, forcing.samples_m3_s, inflow=record.inflow_to_channel, position=record.control_index_one_based
    )
    return linear_source_flow(fine.transfer, substeps=1), linear_source_flow(fine.downstream, substeps=1)


def _scale_ordinary_flow(flow: ConservativeFlow, share: float) -> ConservativeFlow:
    return linear_source_flow(tuple(scale_transfer(q, share) for q in flow.samples_m3_s), substeps=1)


def _delay_fixed_flux(flow: ConservativeFlow, shift: int) -> ConservativeFlow:
    return ConservativeFlow(
        (0.0,) * shift + flow.samples_m3_s[:-shift],
        (0.0,) * shift + flow.interval_means_m3_s[:-shift],
        ((0.0, 0.0),) * shift + flow.interval_fluxes_m3_s[:-shift] if flow.interval_fluxes_m3_s else (),
    )


class _ConservativeControls(Generic[_Flow]):
    """Shared ordering and continuity accounting for storage and transport delay."""

    def __init__(
        self,
        route: Callable[[_Flow, float, float], tuple[_Flow, ConservativeReachBalance]],
        samples: Callable[[_Flow], tuple[float, ...]],
        volumes: Callable[[_Flow], tuple[float, ...]],
        delay: Callable[[_Flow, int], _Flow],
    ) -> None:
        self._route = route
        self._samples = samples
        self._volumes = volumes
        self._delay = delay
        self.storage_balances: list[ConservativeFixedStorageBalance] = []
        self.translation_balances: list[ConservativeReachBalance] = []
        self.translations: list[TranslationDiagnostic] = []

    def route_storage(self, storage: Storage, incoming: _Flow, position: int) -> _Flow:
        coefficient, exponent = _conservative_storage_parameters(storage)
        outgoing, balance = self._route(incoming, coefficient, exponent)
        self.storage_balances.append(
            ConservativeFixedStorageBalance(
                position,
                self._samples(incoming),
                self._samples(outgoing),
                balance,
            )
        )
        return outgoing

    def translate(self, before: _Flow, shift: int) -> _Flow:
        after = self._delay(before, shift)
        incoming = self._volumes(before)
        self.translation_balances.append(
            ConservativeReachBalance(
                incoming,
                self._volumes(after),
                _in_transit_volume(incoming, shift),
                0,
            )
        )
        return after

    def record_translation(self, position: int, before: _Flow, after: _Flow) -> None:
        self.translations.append(TranslationDiagnostic(position, self._samples(before), self._samples(after)))


def _conservative_storage_parameters(storage: Storage) -> tuple[float, float]:
    if (
        storage.kind != "parametric"
        or storage.ks is None
        or storage.ms is None
        or storage.drawdown is not None
        or storage.elevation_storage is not None
    ):
        message = "Conservative fixed storage requires a parametric discharge law without drawdown or elevation state."
        raise RoutingDomainError(message)
    return float(storage.ks), float(storage.ms)


def _in_transit_volume(incoming: tuple[float, ...], delay: int) -> tuple[float, ...]:
    """Sum each delay window exactly in linear time before rounding its storage."""
    # Every finite binary64 volume is an integer multiple of the least
    # subnormal. Exact units prevent a large expired value erasing a dry tail.
    units = math.ulp(0.0).as_integer_ratio()[1]
    window: list[int] = []
    storage = [0.0]
    running = 0
    for index, value in enumerate(incoming):
        numerator, denominator = value.as_integer_ratio()
        amount = numerator << (units.bit_length() - denominator.bit_length())
        if index >= delay:
            running -= window[index % delay]
            window[index % delay] = amount
        else:
            window.append(amount)
        running += amount
        storage.append(running / units)
    return tuple(storage)


def _validate_conservative_mixed_controls(prepared: PreparedCatchment, horizon: int) -> None:
    for command in prepared.catchment.controls:
        if command.storage is not None:
            _conservative_storage_parameters(command.storage)
        if command.translation_increments is not None and not 0 < command.translation_increments <= horizon // 2:
            message = "Conservative translation requires a positive delay within half the reporting horizon."
            raise RoutingDomainError(message)


def calculate_prepared_adaptive_storm(
    prepared: PreparedCatchment,
    storm: Storm | PreparedRainfallStorm,
    *,
    losses: Losses,
    reach_implementation: ReachImplementation = "reference",
    prescribed_transfers: tuple[tuple[int, int, tuple[float, ...]], ...] = (),
    flux_shape: bool = False,
) -> AdaptiveStormResult:
    """Route the selected adaptive method with local dyadic subdivision.

    Parameters
    ----------
    prepared : PreparedCatchment
        Event-independent geometry and coefficients.
    storm : Storm or PreparedRainfallStorm
        Gross rainfall forcing on the reporting grid.
    losses : Losses
        Catchment losses, subject to overrides for interstation parameter areas.
    reach_implementation : ReachImplementation, optional
        Explicit adaptive reach backend.
    flux_shape : bool, default=False
        Select v2 endpoint and midpoint refinement.
    prescribed_transfers : tuple of tuple, optional
        Prescribed channel input on the reporting grid. See
        `calculate_prepared_storm` for the indices and units.

    Returns
    -------
    AdaptiveStormResult
        Discharge in m³/s on the original reporting clock, integrated interval
        volumes and sampled storage in m³, and local routing work counts.

    Raises
    ------
    RoutingDomainError
        If the grid, forcing or requested control profile is unsupported.
    RoutingNumericalError
        If a routing step fails numerically or a continuity check fails.
    ReachImplementationUnavailableError
        If the selected backend is unavailable.

    Notes
    -----
    The method refines the internal routing intervals when required and
    passes actual flux downstream. At the minimum step the solver accepts
    a valid step without a further local error comparison. Reporting times
    remain evenly spaced.
    Select this method explicitly for applicable control profiles.
    See the PyRORB engine and CMD feature matrix guides for the profile limits
    and separate native validation status.
    """
    has_transfers = any(command.code in (9, 19) for command in prepared.catchment.controls)
    if not has_transfers and any(command.code not in (1, 2, 3, 4, 5, 7) for command in prepared.catchment.controls):
        message = "Adaptive routing supports only ordinary source/reach/confluence/print controls without a transfer."
        raise RoutingDomainError(message)
    _validate_conservative_mixed_controls(prepared, storm.calculation_increments + 1)
    if not math.isfinite(storm.timestep_hours) or storm.timestep_hours / MAX_ADAPTIVE_SUBSTEPS <= 0.0:
        message = "Adaptive routing timestep is not representable."
        raise RoutingDomainError(message)
    validate_reach_implementation(reach_implementation, adaptive=True)
    excesses, sources = _prepare_sources(prepared, storm, losses)
    transfer_grid = _prescribed_transfer_grid(prepared, storm, prescribed_transfers)
    if has_transfers:
        _validate_area_free_event(prepared, storm, losses, transfer_grid)
    if has_transfers and not sources and storm.calculation_increments * MAX_ADAPTIVE_SUBSTEPS > MAX_ADAPTIVE_TICKS:
        # The rainfall source constructor enforces the same bound where present.
        message = "Adaptive routing requires a reporting grid within the bounded horizon."
        raise RoutingDomainError(message)
    hours = storm.timestep_hours
    if reach_implementation == "numba":
        from ._adaptive_compiled import PackedFlow, PackedWorkspace  # noqa: PLC0415 -- explicit optional path

        packed = tuple(PackedFlow.source(source) for source in sources)
        workspace = PackedWorkspace(storm.calculation_increments + 1)
        return _adaptive_network_result(
            prepared,
            excesses,
            sources,
            hours,
            packed,
            transfer_grid=transfer_grid,
            horizon=storm.calculation_increments + 1,
            flux_shape=flux_shape,
            unpack=PackedFlow.unpack,
            pack=PackedFlow.pack,
            lift=PackedFlow.source,
            route_reach=lambda flow, k, m: workspace.route(flow, k, m, hours, flux_shape),
            combine=workspace.combine,
            samples=lambda flow: tuple(flow.samples_m3_s),
            volumes=lambda flow: flow.volumes(hours),
        )
    return _adaptive_network_result(
        prepared,
        excesses,
        sources,
        hours,
        tuple(adaptive_source_flow(source) for source in sources),
        transfer_grid=transfer_grid,
        horizon=storm.calculation_increments + 1,
        flux_shape=flux_shape,
        unpack=lambda flow: flow,
        pack=lambda flow: flow,
        lift=adaptive_source_flow,
        route_reach=lambda flow, k, m: route_adaptive_reach(
            flow, coefficient_k=k, exponent_m=m, time_step_hours=hours, flux_shape=flux_shape
        ),
        combine=combine_adaptive_flows,
        samples=lambda flow: flow.samples_m3_s,
        volumes=lambda flow: adaptive_interval_volumes(flow, hours),
    )


def _adaptive_network_result(
    prepared: PreparedCatchment,
    excesses: tuple[tuple[float, ...], ...],
    sources: tuple[tuple[float, ...], ...],
    hours: float,
    flows: tuple[_Flow, ...],
    *,
    transfer_grid: dict[int, tuple[float, ...]],
    horizon: int,
    pack: Callable[[AdaptiveFlow], _Flow],
    flux_shape: bool,
    unpack: Callable[[_Flow], AdaptiveFlow],
    lift: Callable[[tuple[float, ...]], _Flow],
    route_reach: Callable[[_Flow, float, float], tuple[_Flow, AdaptiveSteps]],
    combine: Callable[[_Flow, _Flow, str], _Flow],
    samples: Callable[[_Flow], tuple[float, ...]],
    volumes: Callable[[_Flow], tuple[float, ...]],
) -> AdaptiveStormResult:
    """Use the same ordered diagnostics and immutable reporting boundary for either representation."""
    balances: list[ConservativeReachBalance] = []

    def route_with_balance(incoming: _Flow, coefficient: float, exponent: float) -> tuple[_Flow, AdaptiveReachBalance]:
        outgoing, work = route_reach(incoming, coefficient, exponent)
        storage = tuple(storage_volume(q, coefficient_k=coefficient, exponent_m=exponent) for q in samples(outgoing))
        return outgoing, AdaptiveReachBalance(
            volumes(incoming),
            volumes(outgoing),
            storage,
            work.implicit,
            work.accepted,
            work.splits,
            work.max_segments,
            work.precision_steps,
        )

    def route(incoming: _Flow, coefficient: float, exponent: float) -> _Flow:
        if not prepared.catchment.areas_km2 and samples(incoming)[0] != 0:
            message = "Area-free channel routing requires zero effective first-sample reach inflow."
            raise RoutingDomainError(message)
        outgoing, balance = route_with_balance(incoming, coefficient, exponent)
        balances.append(balance)
        return outgoing

    def delay(before: _Flow, shift: int) -> _Flow:
        forcing = unpack(before)
        zero = (FluxSegment(MAX_ADAPTIVE_SUBSTEPS, 0.0, 0.0),)
        return pack(
            AdaptiveFlow((0.0,) * shift + forcing.samples_m3_s[:-shift], (zero,) * shift + forcing.intervals[:-shift])
        )

    def partition(
        incoming: _Flow, forcing: _Flow | FormulaFlux | TableFlux, record: ChannelTransferDiagnostic
    ) -> tuple[_Flow, _Flow]:
        flux = forcing if isinstance(forcing, (FormulaFlux, TableFlux)) else unpack(forcing)
        transferred, downstream = partition_exchange(
            unpack(incoming),
            flux,
            inflow=record.inflow_to_channel,
            transfer_samples=record.transfer,
            downstream_samples=record.downstream,
        )
        return pack(transferred), pack(downstream)

    controls = _ConservativeControls(route_with_balance, samples, volumes, delay)
    inflows = (
        _ConservativeTransfers(
            prepared,
            transfer_grid,
            horizon=horizon,
            hours=hours,
            lift=lift,
            combine=combine,
            samples=samples,
            volumes=volumes,
            partition=partition,
            scale=lambda flow, weight: pack(scale_adaptive_flux(unpack(flow), weight)),
        )
        if any(command.code in (9, 19) for command in prepared.catchment.controls)
        else None
    )
    outputs, terminal = _route_network(
        prepared,
        flows,
        route=route,
        combine=combine,
        route_storage=controls.route_storage,
        translate=controls.translate,
        record_translation=controls.record_translation,
        route_transfer=None if inflows is None else inflows.concentrated,
        route_lateral=None if inflows is None else inflows.lateral,
    )
    if inflows is not None:
        inflows.verify_totals()
    unprinted = terminal if prepared.catchment.unprinted_outlet_node is not None else None
    return AdaptiveStormResult(
        tuple(samples(flow) for flow in outputs),
        excesses,
        sources,
        prepared.average_distance_km,
        prepared.route_factors,
        hours,
        unprinted_outlet_m3_s=None if unprinted is None else samples(unprinted),
        channel_transfers=() if inflows is None else tuple(inflows.records),
        channel_transfer_balances=() if inflows is None else tuple(inflows.balances),
        routing_substeps=None,
        outlet_interval_volumes_m3=tuple(volumes(flow) for flow in outputs),
        reach_balances=tuple(balances),
        unprinted_outlet_interval_volumes_m3=None if unprinted is None else volumes(unprinted),
        translations=tuple(controls.translations),
        translation_balances=tuple(controls.translation_balances),
        fixed_storage_balances=tuple(controls.storage_balances),
        routing_method="conservative-adaptive/2" if flux_shape else "conservative-adaptive/1",
        local_relative_tolerance=ADAPTIVE_SHAPE_TOLERANCE if flux_shape else ADAPTIVE_LOCAL_RELATIVE_TOLERANCE,
    )


def _route_network(  # noqa: C901 -- ordered source/control stack
    prepared: PreparedCatchment,
    sources: tuple[_Flow, ...],
    *,
    route: Callable[[_Flow, float, float], _Flow],
    combine: Callable[[_Flow, _Flow, str], _Flow],
    translate: Callable[[_Flow, int], _Flow] | None = None,
    route_storage: Callable[[Storage, _Flow, int], _Flow] | None = None,
    record_translation: Callable[[int, _Flow, _Flow], None] | None = None,
    route_transfer: Callable[[_Flow | None, Control, int], _Flow] | None = None,
    route_lateral: Callable[[_Flow, _LateralShare, int, bool], _Flow] | None = None,
) -> tuple[tuple[_Flow, ...], _Flow | None]:
    catchment = prepared.catchment
    coefficients = prepared.reach_coefficients
    exponents = prepared.reach_exponents or (prepared.m,) * len(coefficients)
    routed: _Flow | None = None
    stack: list[_Flow] = []
    outputs: list[_Flow] = []
    factor_index = 0
    source_index = 0
    for position, command in enumerate(catchment.controls, start=1):
        match command.code:
            case 1 | 2:
                if command.code == 2 and routed is None:
                    message = "Code 2 requires an existing running hydrograph."
                    raise RoutingDomainError(message)
                incoming = sources[source_index]
                if routed is not None:
                    incoming = combine(routed, incoming, "Source-addition discharge overflowed.")
                routed = incoming
                source_index += 1
            case 3:
                if routed is None:
                    message = "No running hydrograph to store."
                    raise RoutingDomainError(message)
                stack.append(routed)
                routed = None
            case 4:
                if routed is None or not stack:
                    message = "No stored hydrograph to join."
                    raise RoutingDomainError(message)
                previous = stack.pop()
                routed = combine(previous, routed, "Confluence discharge overflowed.")
            case 5:
                pass  # Shared reach routing below follows any source addition.
            case 7:
                if routed is None:
                    message = "No running hydrograph to print."
                    raise RoutingDomainError(message)
                outputs.append(routed)
            case 8 | 18:
                if routed is None or translate is None or command.translation_increments is None:
                    message = "Translation requires a running hydrograph and the engineering-v1 routing method."
                    raise RoutingDomainError(message)
                before = routed
                routed = translate(before, command.translation_increments)
                if command.code == 18:
                    if record_translation is None:
                        message = "Code 18 requires engineering-v1 translation diagnostic recording."
                        raise RoutingDomainError(message)
                    record_translation(position, before, routed)
            case 9 | 19:
                if not command.channel_io_reaches:
                    if route_transfer is None:
                        message = "Channel I/O requires engineering-v1 transfer routing."
                        raise RoutingDomainError(message)
                    routed = route_transfer(routed, command, position)
            case 6 | 16:
                if routed is None or route_storage is None or command.storage is None:
                    message = "Fixed storage requires a running hydrograph and the engineering-v1 routing method."
                    raise RoutingDomainError(message)
                routed = route_storage(command.storage, routed, position)
        if command.code in (1, 2, 5):
            if routed is None:
                message = "No running hydrograph to route."
                raise RoutingDomainError(message)
            share = prepared.lateral_plan[factor_index] if prepared.lateral_plan else None
            if share is not None:
                if route_lateral is None:
                    message = "Distributed channel I/O requires engineering-v1 transfer routing."
                    raise RoutingDomainError(message)
                routed = route_lateral(routed, share, factor_index + 1, False)
            routed = route(routed, coefficients[factor_index], exponents[factor_index])
            if share is not None and route_lateral is not None:
                routed = route_lateral(routed, share, factor_index + 1, True)
            factor_index += 1
    return tuple(outputs), routed
