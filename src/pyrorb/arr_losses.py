"""ARR2016-era preburst and loss preparation with explicit, non-interchangeable policies.

No RORBwin preburst-pattern inference, RORB rainfall-excess parity, or routing.
Only caller-selected, versioned legacy Data Hub records are accepted.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Literal

from ryan_hydrology.bom_ifd import BoMIFD

from pyrorb.arr_arf import AreaAdjustedHyetograph
from pyrorb.arr_data import ARRDocument, ARRFormatError
from pyrorb.arr_storm import RawHyetograph

LossMethod = Literal["burst_only_reduced_il", "explicit_preburst"]
ExcessPreburstPolicy = Literal["reject", "clamp_burst_il_to_zero"]
LOSS_POLICY_VERSION = "arr2019-legacy-loss-v2"
PreburstDepthBasis = Literal["as_exported_depth", "ratio_x_areal_reduced_design_depth", "ratio_x_first_ifd_point_depth"]
MAX_EXPLICIT_PREBURST_STEPS = 512


@dataclass(frozen=True, slots=True)
class PreburstLossSelection:
    """Store an exact legacy Data Hub loss and preburst selection.

    Attributes
    ----------
    preburst_depth_mm : Decimal
        Preburst depth in mm applied under the selected depth basis.
    source_preburst_depth_mm : Decimal
        Archived preburst depth in mm as exported.
    preburst_ratio : Decimal
        Dimensionless source ratio available for explicit depth derivation.
    rainfall_basis_total_mm : Decimal or None
        Rainfall depth in mm multiplied by the source ratio, if applicable.
    storm_initial_loss_mm : Decimal
        Initial loss (IL) in mm for a complete storm.
    continuing_loss_mm_per_hour : Decimal
        Continuing loss (CL) rate in mm/h.
    burst_initial_loss_mm : Decimal or None
        Reduced initial loss in mm for a burst-only calculation. Explicit
        preburst selections retain the storm IL and leave this field unset.
    preburst_above_storm_il_mm : Decimal
        Positive part of preburst depth minus storm IL, in mm.
    """

    source_sha256: str
    source_profile: str
    requested_latitude: Decimal
    requested_longitude: Decimal
    duration_min: int
    aep_percent: Decimal
    preburst_percentile: int
    preburst_depth_mm: Decimal
    source_preburst_depth_mm: Decimal
    preburst_ratio: Decimal
    depth_basis: PreburstDepthBasis
    rainfall_basis_total_mm: Decimal | None
    storm_initial_loss_mm: Decimal
    continuing_loss_mm_per_hour: Decimal
    method: LossMethod
    excess_policy: ExcessPreburstPolicy
    burst_initial_loss_mm: Decimal | None
    preburst_above_storm_il_mm: Decimal
    source_preburst_tag: str
    source_preburst_metadata: tuple[tuple[str, str], ...]
    source_loss_metadata: tuple[tuple[str, str], ...]
    operations: tuple[str, ...]
    policy_version: str = LOSS_POLICY_VERSION
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"

    def __post_init__(self) -> None:
        """Validate loss policy, source provenance and selection arithmetic."""
        if self.policy_version != LOSS_POLICY_VERSION:
            msg = "Unsupported ARR loss policy version"
            raise ARRFormatError(msg)
        numbers = (
            self.aep_percent,
            self.preburst_depth_mm,
            self.source_preburst_depth_mm,
            self.preburst_ratio,
            self.storm_initial_loss_mm,
            self.continuing_loss_mm_per_hour,
            self.preburst_above_storm_il_mm,
        )
        if not all(value.is_finite() and value >= 0 for value in numbers):
            msg = "Nonfinite or negative selected loss/preburst values"
            raise ARRFormatError(msg)
        if not (-90 <= self.requested_latitude <= 90 and -180 <= self.requested_longitude <= 180):
            msg = "ARR loss source coordinates must be within WGS84 bounds"
            raise ARRFormatError(msg)
        if not 0 < self.aep_percent <= 100 or self.duration_min <= 0:
            msg = "ARR loss selection requires valid duration and AEP"
            raise ARRFormatError(msg)
        if not self.source_sha256 or not self.source_profile or not self.operations:
            msg = "ARR loss selection requires source and method provenance"
            raise ARRFormatError(msg)
        _validate_preburst_depth_basis(self)
        _validate_selected_preburst_arithmetic(self)
        if self.burst_initial_loss_mm is not None and (
            not self.burst_initial_loss_mm.is_finite() or self.burst_initial_loss_mm < 0
        ):
            msg = "Invalid computed burst initial loss"
            raise ARRFormatError(msg)
        if (self.method == "explicit_preburst") != (self.burst_initial_loss_mm is None):
            msg = "Explicit preburst retains storm IL; burst-only requires burst IL"
            raise ARRFormatError(msg)


def _validate_selected_preburst_arithmetic(selection: PreburstLossSelection) -> None:
    """Reject forged/repeated preburst and burst IL arithmetic at construction."""
    if selection.preburst_percentile not in {10, 25, 50, 75, 90}:
        msg = "Unsupported legacy preburst percentile"
        raise ARRFormatError(msg)
    if selection.preburst_above_storm_il_mm != max(
        Decimal(0), selection.preburst_depth_mm - selection.storm_initial_loss_mm
    ):
        msg = "Selected preburst excess must equal preburst minus storm IL once"
        raise ARRFormatError(msg)
    if selection.burst_initial_loss_mm is not None and selection.burst_initial_loss_mm != max(
        Decimal(0), selection.storm_initial_loss_mm - selection.preburst_depth_mm
    ):
        msg = "Selected burst initial loss must equal storm IL minus preburst once"
        raise ARRFormatError(msg)


def _validate_preburst_depth_basis(selection: PreburstLossSelection) -> None:
    """Keep original and ratio-derived event depth provenance distinct."""
    if selection.depth_basis not in {
        "as_exported_depth",
        "ratio_x_areal_reduced_design_depth",
        "ratio_x_first_ifd_point_depth",
    }:
        msg = "Unsupported preburst depth basis"
        raise ARRFormatError(msg)
    if (selection.depth_basis == "as_exported_depth") != (selection.rainfall_basis_total_mm is None):
        msg = "Ratio-derived preburst must retain its rainfall depth basis"
        raise ARRFormatError(msg)
    if selection.rainfall_basis_total_mm is not None and (
        not selection.rainfall_basis_total_mm.is_finite() or selection.rainfall_basis_total_mm < 0
    ):
        msg = "Invalid preburst rainfall depth basis"
        raise ARRFormatError(msg)
    if selection.rainfall_basis_total_mm is not None and (
        selection.preburst_depth_mm != selection.preburst_ratio * selection.rainfall_basis_total_mm
    ):
        msg = "Ratio-derived preburst depth must equal ratio times its recorded rainfall basis"
        raise ARRFormatError(msg)


def _validate_loss_method(method: LossMethod, excess_policy: ExcessPreburstPolicy) -> None:
    """Explicitly distinguish method policy from the original Data Hub source."""
    if method not in {"burst_only_reduced_il", "explicit_preburst"}:
        msg = "Unrecognised preburst loss method"
        raise ARRFormatError(msg)
    if excess_policy not in {"reject", "clamp_burst_il_to_zero"}:
        msg = "Unrecognised excess-preburst policy"
        raise ARRFormatError(msg)


def select_legacy_preburst_loss(
    document: ARRDocument,
    *,
    duration_min: int,
    aep_percent: Decimal,
    percentile: Literal[10, 25, 50, 75, 90] = 50,
    method: LossMethod = "burst_only_reduced_il",
    excess_policy: ExcessPreburstPolicy = "reject",
) -> PreburstLossSelection:
    """Select exact legacy Data Hub loss and preburst cells.

    Parameters
    ----------
    document : ARRDocument
        Legacy Data Hub text export parsed with the ``arr2016_txt`` profile.
    duration_min : int
        Exact design duration in positive whole minutes.
    aep_percent : Decimal
        Exact annual exceedance probability in percent, for example 1 for 1% AEP.
    percentile : {10, 25, 50, 75, 90}, optional
        Declared preburst depth and ratio percentile. Defaults to 50.
    method : {"burst_only_reduced_il", "explicit_preburst"}, optional
        Use reduced burst IL or retain storm IL for later temporal distribution.
    excess_policy : {"reject", "clamp_burst_il_to_zero"}, optional
        Action when preburst depth exceeds storm IL in the burst-only method.
        The default rejects the selection.

    Returns
    -------
    PreburstLossSelection
        Exact loss and preburst values with source provenance, policy and any
        calculated burst initial loss in mm.

    Raises
    ------
    ARRFormatError
        If the profile, event or policy is invalid, or the required loss
        values and exact preburst table and cell are unavailable. Also raised
        when the selected burst-only policy rejects preburst above storm IL.

    Notes
    -----
    Burst IL is max(0, storm IL minus source preburst depth), in mm. An
    explicit clamp sets the burst IL to zero and records the excess preburst
    depth separately. It does not convert the excess into rainfall or runoff.
    For explicit preburst, the source storm IL is retained for the complete
    storm. No source cells are interpolated.

    References
    ----------
    .. [1] Australian Rainfall and Runoff, Book 5, version 4.2, section 3.3.2.
           https://www.arr-software.org/pdfs/ARR_190514_Book5_V4.2.pdf
    """
    if document.source.compatibility_profile != "arr2016_txt":
        msg = "Only an explicit legacy ARR2016 TXT profile supports this loss selection"
        raise ARRFormatError(msg)
    _validate_loss_method(method, excess_policy)
    if isinstance(duration_min, bool) or duration_min <= 0:
        msg = "Loss event duration must be whole positive minutes"
        raise ARRFormatError(msg)
    if not aep_percent.is_finite() or not 0 < aep_percent <= 100:
        msg = "Loss event AEP must be an explicit percentage"
        raise ARRFormatError(msg)
    losses = document.legacy_losses
    if losses is None or losses.initial_loss_mm is None or losses.continuing_loss_mm_per_hour is None:
        msg = "Legacy storm initial and continuing loss are both required; -50 means missing"
        raise ARRFormatError(msg)
    tables = [item for item in document.legacy_preburst if item.percentile == percentile]
    if len(tables) != 1:
        msg = "Exactly one requested legacy preburst percentile table is required"
        raise ARRFormatError(msg)
    table = tables[0]
    try:
        row = table.durations_min.index(duration_min)
        col = table.aep_percent.index(aep_percent)
    except ValueError as exc:
        msg = "Requested legacy preburst duration/AEP missing; no interpolation"
        raise ARRFormatError(msg) from exc
    depth = table.depths_mm[row][col]
    ratio = table.ratios[row][col]
    exceeded = max(Decimal(0), depth - losses.initial_loss_mm)
    steps = [
        "EXACT_LEGACY_PREBURST_DEPTH_AND_RATIO_AS_EXPORTED",
        "STORM_LOSSES_FROM_SAME_LEGACY_DATAHUB_SOURCE",
        f"EXPLICIT_PREBURST_PERCENTILE_{percentile}",
    ]
    burst_il: Decimal | None = None
    if method == "burst_only_reduced_il":
        if exceeded > 0 and excess_policy == "reject":
            msg = "Preburst exceeds storm IL; explicitly review residual-preburst/clamp policy"
            raise ARRFormatError(msg)
        burst_il = max(Decimal(0), losses.initial_loss_mm - depth)
        steps.append("BURST_IL_STORM_IL_MINUS_PREBURST_DEPTH")
        if exceeded:
            steps.append("PREBURST_EXCEEDS_IL_CLAMPED_EXPLICITLY_NO_EXCESS_STORM_RAINFALL")
        steps.append("BURST_ONLY_NOT_RORBWIN_PREBURST_METHOD")
    else:
        steps.append("EXPLICIT_PREBURST_REQUIRED_NO_AUTO_TEMPORAL_PROFILE")
        steps.append("ORIGINAL_STORM_IL_RETAINED_NOT_BURST_IL")
    return PreburstLossSelection(
        source_sha256=document.source.sha256,
        source_profile=document.source.compatibility_profile,
        requested_latitude=document.location.latitude,
        requested_longitude=document.location.longitude,
        duration_min=duration_min,
        aep_percent=aep_percent,
        preburst_percentile=percentile,
        preburst_depth_mm=depth,
        source_preburst_depth_mm=depth,
        preburst_ratio=ratio,
        depth_basis="as_exported_depth",
        rainfall_basis_total_mm=None,
        storm_initial_loss_mm=losses.initial_loss_mm,
        continuing_loss_mm_per_hour=losses.continuing_loss_mm_per_hour,
        method=method,
        excess_policy=excess_policy,
        burst_initial_loss_mm=burst_il,
        preburst_above_storm_il_mm=exceeded,
        source_preburst_tag=table.source_tag,
        source_preburst_metadata=table.metadata,
        source_loss_metadata=losses.metadata,
        operations=tuple(steps),
    )


def _require_areal_event(value: object) -> AreaAdjustedHyetograph:
    """Validate a dynamic API boundary without weakening typed call signatures."""
    if not isinstance(value, AreaAdjustedHyetograph):
        msg = "Ratio-to-rainfall mode requires a once-ARF-adjusted BoM event"
        raise ARRFormatError(msg)
    return value


def derive_preburst_from_areal_rainfall(
    selection: PreburstLossSelection,
    event: AreaAdjustedHyetograph,
) -> PreburstLossSelection:
    """Derive preburst depth from the source ratio and areal burst depth.

    Parameters
    ----------
    selection : PreburstLossSelection
        Legacy Data Hub selection still using the as-exported preburst depth.
    event : AreaAdjustedHyetograph
        BoM design rainfall matching the selection's duration and AEP, with
        traceable once-only areal reduction.

    Returns
    -------
    PreburstLossSelection
        Updated applied preburst depth in mm, retaining the original source
        depth, rainfall basis and loss policy.

    Raises
    ------
    ARRFormatError
        If the event and selection disagree, the ARF record is missing, the
        ratio was already applied or the burst-only policy rejects the excess.

    Notes
    -----
    The dimensionless source preburst ratio multiplies the already reduced
    areal burst depth in mm. Apply no further ARF to the preburst. This
    RORBwin 6.52-oriented arithmetic remains a hypothesis pending comparison.
    See `docs/ARR_S6_P3_PREBURST_LOSSES.md` for its scope.
    """
    event = _require_areal_event(event)
    if selection.depth_basis != "as_exported_depth":
        msg = "Preburst rainfall ratio was already applied; double application prohibited"
        raise ARRFormatError(msg)
    _event_inputs(event, selection)
    if "ARF_APPLIED_ONCE_TO_GROSS_BOM_RAINFALL" not in event.operations:
        msg = "Areal rainfall must have a traceable once-only ARF operation"
        raise ARRFormatError(msg)
    depth = selection.preburst_ratio * event.total_mm
    exceeds = max(Decimal(0), depth - selection.storm_initial_loss_mm)
    if selection.method == "burst_only_reduced_il" and exceeds and selection.excess_policy == "reject":
        msg = "Ratio-derived preburst exceeds storm IL; select an explicit reviewed excess policy"
        raise ARRFormatError(msg)
    burst_il = (
        max(Decimal(0), selection.storm_initial_loss_mm - depth)
        if selection.method == "burst_only_reduced_il"
        else None
    )
    return replace(
        selection,
        preburst_depth_mm=depth,
        depth_basis="ratio_x_areal_reduced_design_depth",
        rainfall_basis_total_mm=event.total_mm,
        burst_initial_loss_mm=burst_il,
        preburst_above_storm_il_mm=exceeds,
        operations=(
            *selection.operations,
            "OVERRIDE_SOURCE_PREBURST_DEPTH_WITH_EXPLICIT_RATIO_TIMES_AREAL_DEPTH",
            "SOURCE_PREBURST_DEPTH_RETAINED_SEPARATELY",
            "DESIGN_ARF_ALREADY_APPLIED_ONCE_NO_ARF_ON_PREBURST",
            "RORBWIN_V6_52_METHOD_HYPOTHESIS_NOT_NUMERICALLY_ACCEPTED",
        ),
    )


@dataclass(frozen=True, slots=True)
class SourcePointAgreement:
    """Record exact requested WGS84 point agreement and source hashes.

    The agreement binds the referenced BoM export to the same requested
    point as the legacy Data Hub selection. It does not establish grid-cell
    identity, catchment area or catchment boundaries.
    """

    bom_sha256: str
    datahub_sha256: str
    requested_latitude: Decimal
    requested_longitude: Decimal
    method: Literal["exact_requested_wgs84_point"] = "exact_requested_wgs84_point"


def verify_legacy_bom_source_point(
    bom: BoMIFD,
    selection: PreburstLossSelection,
    event: RawHyetograph | AreaAdjustedHyetograph,
) -> SourcePointAgreement:
    """Verify the original BoM event source and exact legacy Data Hub point.

    Parameters
    ----------
    bom : BoMIFD
        Parsed BoM export with original byte hash and requested WGS84 point.
    selection : PreburstLossSelection
        Legacy loss selection containing the Data Hub requested point.
    event : RawHyetograph or AreaAdjustedHyetograph
        Gross event or areal event referencing its original gross source.

    Returns
    -------
    SourcePointAgreement
        Matching requested latitude and longitude in decimal degrees and the
        two source hashes.

    Raises
    ------
    ARRFormatError
        If the event's original hash differs from the BoM export, the BoM
        requested point is missing or its coordinates differ from the selection.

    Notes
    -----
    Exact coordinate agreement leaves spatially varying IFDs and catchment
    geometry to separate reviewed methods.
    """
    original = event.gross if isinstance(event, AreaAdjustedHyetograph) else event
    return verify_legacy_bom_source_identity(bom, selection, original.source_sha256)


def verify_legacy_bom_source_identity(
    bom: BoMIFD, selection: PreburstLossSelection, rainfall_source_sha256: str
) -> SourcePointAgreement:
    """Verify a BoM source hash and requested point without rebuilding rainfall.

    Parameters
    ----------
    bom : BoMIFD
        Parsed BoM export with original byte hash and requested WGS84 point.
    selection : PreburstLossSelection
        Legacy loss selection containing the Data Hub requested point.
    rainfall_source_sha256 : str
        Source byte SHA-256 retained by the computational rainfall record.

    Returns
    -------
    SourcePointAgreement
        Matching requested latitude and longitude in decimal degrees and the
        two source hashes.

    Raises
    ------
    ARRFormatError
        If the rainfall hash differs from the BoM export, its requested point
        is missing or its coordinates differ from the selection.
    """
    if bom.sha256 != rainfall_source_sha256:
        msg = "Rainfall event does not originate from the supplied BoM source bytes"
        raise ARRFormatError(msg)
    if bom.latitude is None or bom.longitude is None:
        msg = "BoM requested WGS84 coordinates are missing"
        raise ARRFormatError(msg)
    if (bom.latitude, bom.longitude) != (selection.requested_latitude, selection.requested_longitude):
        msg = "BoM and ARR Data Hub requested points differ; no implicit spatial matching"
        raise ARRFormatError(msg)
    return SourcePointAgreement(
        bom_sha256=bom.sha256,
        datahub_sha256=selection.source_sha256,
        requested_latitude=selection.requested_latitude,
        requested_longitude=selection.requested_longitude,
    )


@dataclass(frozen=True, slots=True)
class ExplicitPreburstRainfall:
    """Store gross preburst and burst intervals on a shared time grid.

    Attributes
    ----------
    preburst_percentages : tuple of Decimal
        Caller-declared temporal profile percentages in interval order.
    preburst_increments_mm : tuple of Decimal
        Gross preburst interval depths in mm, including dry intervals.
    combined_gross_increments_mm : tuple of Decimal
        Gross preburst depths followed by the original burst depths in mm.
    preburst_end_times_min : tuple of int
        End times in minutes relative to the design burst start, ending at 0.
    combined_end_times_min : tuple of int
        End times paired with every combined rainfall depth, including the
        preburst intervals and the positive design burst interval ends.
    combined_gross_total_mm : Decimal
        Sum of both portions in mm.
    """

    source: RawHyetograph | AreaAdjustedHyetograph
    loss_selection: PreburstLossSelection
    preburst_percentages: tuple[Decimal, ...]
    preburst_increments_mm: tuple[Decimal, ...]
    combined_gross_increments_mm: tuple[Decimal, ...]
    preburst_end_times_min: tuple[int, ...]
    combined_end_times_min: tuple[int, ...]
    combined_gross_total_mm: Decimal
    operations: tuple[str, ...]
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"


def _event_inputs(
    event: RawHyetograph | AreaAdjustedHyetograph, selection: PreburstLossSelection
) -> tuple[tuple[Decimal, ...], int]:
    gross = event.gross if isinstance(event, AreaAdjustedHyetograph) else event
    if gross.duration_min != selection.duration_min:
        msg = "Loss/preburst event duration does not match rainfall duration"
        raise ARRFormatError(msg)
    try:
        aep_label = gross.probability_label.strip()
        if not aep_label.endswith("%"):
            msg = "Loss/preburst AEP requires a percentage, not EY/ARI/one-in-N"
            raise ARRFormatError(msg)
        aep = Decimal(aep_label[:-1])
    except InvalidOperation as exc:
        msg = "Unparseable rainfall AEP for loss selection"
        raise ARRFormatError(msg) from exc
    if not aep.is_finite() or aep != selection.aep_percent:
        msg = "Loss/preburst AEP does not match rainfall AEP"
        raise ARRFormatError(msg)
    if gross.source_label != "BoM 2016 IFD (raw gross rainfall)":
        msg = "Legacy loss method requires unmodified BoM IFD source rainfall"
        raise ARRFormatError(msg)
    increments = event.increments_mm
    if gross.timestep_min <= 0 or gross.duration_min % gross.timestep_min != 0:
        msg = "Invalid rainfall timestep for loss preparation"
        raise ARRFormatError(msg)
    if len(increments) != gross.duration_min // gross.timestep_min:
        msg = "Rainfall timestep/increment mismatch"
        raise ARRFormatError(msg)
    if any(not value.is_finite() or value < 0 for value in increments):
        msg = "Invalid rainfall depth for loss preparation"
        raise ARRFormatError(msg)
    if sum(increments, Decimal(0)) != event.total_mm:
        msg = "Rainfall totals disagree with source increments"
        raise ARRFormatError(msg)
    return increments, gross.timestep_min


def explicit_preburst_increments(
    depth_mm: Decimal, percentages: tuple[Decimal, ...], declared_profile_id: str
) -> tuple[Decimal, ...]:
    """Distribute a gross preburst depth over a declared temporal profile.

    Parameters
    ----------
    depth_mm : Decimal
        Finite nonnegative preburst depth in mm.
    percentages : tuple of Decimal
        One to 512 finite percentages in interval order, summing to exactly
        100. A zero represents a dry interval.
    declared_profile_id : str
        Nonblank caller-supplied identifier for the temporal profile source.

    Returns
    -------
    tuple of Decimal
        Gross depths in mm, with the same length and ordering as the profile.

    Raises
    ------
    ARRFormatError
        If the depth, profile identifier or percentages are invalid.

    Examples
    --------
    For a design burst starting at time zero and 10-minute steps, the two
    returned bins end at minutes -10 and 0 when prepended to the burst.
    The first depth covers the interval from minute -20 to -10.

    >>> from decimal import Decimal
    >>> from pyrorb.arr_losses import explicit_preburst_increments
    >>> p = (Decimal(25), Decimal(75))
    >>> explicit_preburst_increments(Decimal(8), p, "synthetic-profile")
    (Decimal('2'), Decimal('6'))
    """
    if not depth_mm.is_finite() or depth_mm < 0:
        msg = "Preburst depth must be finite and nonnegative"
        raise ARRFormatError(msg)
    if not declared_profile_id.strip():
        msg = "An explicit preburst temporal-profile source ID is required"
        raise ARRFormatError(msg)
    if not 1 <= len(percentages) <= MAX_EXPLICIT_PREBURST_STEPS:
        msg = "Explicit preburst increment count is empty or excessive"
        raise ARRFormatError(msg)
    if any(not value.is_finite() or not 0 <= value <= 100 for value in percentages):
        msg = "Invalid explicit preburst increment percentage"
        raise ARRFormatError(msg)
    if sum(percentages, Decimal(0)) != 100:
        msg = "Explicit preburst percentages must total exactly 100; no rescaling"
        raise ARRFormatError(msg)
    return tuple(depth_mm * value / 100 for value in percentages)


def combined_storm_weights(
    burst_mm: Decimal, burst_percent: tuple[Decimal, ...], prefix_mm: tuple[Decimal, ...]
) -> tuple[Decimal, ...]:
    """Express preburst and burst weights on the design-burst depth basis.

    Parameters
    ----------
    burst_mm : Decimal
        Positive gross design burst depth in mm.
    burst_percent : tuple of Decimal
        Original design burst weights in percent, in interval order.
    prefix_mm : tuple of Decimal
        Gross preburst depths in mm, in interval order from earliest to latest.

    Returns
    -------
    tuple of Decimal
        Preburst depths expressed as percentages of the design burst depth,
        followed by the original burst weights. The length is the sum of both
        input sequence lengths.

    Raises
    ------
    ARRFormatError
        If the design burst depth is zero or negative.

    Notes
    -----
    Each preburst weight is 100 times its interval depth divided by burst
    depth. With positive preburst depth and normalized burst weights, the
    combined sum exceeds 100. This representation preserves the burst basis.
    """
    if burst_mm <= 0:
        msg = "A combined preburst storm requires a positive design-burst depth"
        raise ARRFormatError(msg)
    return (*(value * 100 / burst_mm for value in prefix_mm), *burst_percent)


def prepend_explicit_preburst(
    event: RawHyetograph | AreaAdjustedHyetograph,
    selection: PreburstLossSelection,
    *,
    percentages: tuple[Decimal, ...],
    declared_profile_id: str,
) -> ExplicitPreburstRainfall:
    """Prepend a declared gross preburst series to a design burst.

    Parameters
    ----------
    event : RawHyetograph or AreaAdjustedHyetograph
        BoM-sourced design burst with interval depths in mm and matching
        duration and percentage AEP.
    selection : PreburstLossSelection
        Explicit-preburst policy with preburst depth and original storm IL in mm.
    percentages : tuple of Decimal
        Caller-selected temporal profile in percent, totaling exactly 100.
        Each interval has the same timestep as the source design burst.
    declared_profile_id : str
        Nonblank caller-supplied identifier for the temporal profile source.

    Returns
    -------
    ExplicitPreburstRainfall
        Gross intervals in mm and corresponding end times in minutes from
        the burst start. The last preburst interval ends at time 0, and the
        first burst interval ends one timestep later.

    Raises
    ------
    ARRFormatError
        If the selection is burst-only, the event is incompatible or the
        supplied profile fails validation.

    Notes
    -----
    The length of the declared profile determines the preburst duration.
    This routine does not select a RORBwin default pattern, evaluate losses
    or route runoff.
    """
    if selection.method != "explicit_preburst":
        msg = "Prepending preburst requires explicit_preburst policy"
        raise ARRFormatError(msg)
    increments, timestep_min = _event_inputs(event, selection)
    preburst = explicit_preburst_increments(selection.preburst_depth_mm, percentages, declared_profile_id)
    preburst_end_times = tuple(range(-timestep_min * (len(percentages) - 1), 1, timestep_min))
    burst_end_times = tuple(range(timestep_min, (len(increments) + 1) * timestep_min, timestep_min))
    return ExplicitPreburstRainfall(
        source=event,
        loss_selection=selection,
        preburst_percentages=percentages,
        preburst_increments_mm=preburst,
        combined_gross_increments_mm=(*preburst, *increments),
        preburst_end_times_min=preburst_end_times,
        combined_end_times_min=(*preburst_end_times, *burst_end_times),
        combined_gross_total_mm=sum(preburst, Decimal(0)) + sum(increments, Decimal(0)),
        operations=(
            *selection.operations,
            f"CALLER_PROVIDED_PREBURST_PROFILE_{declared_profile_id}",
            "PREBURST_TIMESTEPS_END_AT_DESIGN_BURST_START",
            "NO_RORBWIN_PREBURST_PROFILE_PARITY_CLAIM",
        ),
    )


@dataclass(frozen=True, slots=True)
class ExperimentalExcessRainfall:
    """Store experimental burst rainfall excess and loss accounting.

    Attributes
    ----------
    excess_increments_mm : tuple of Decimal
        Excess depths in mm aligned one-to-one with the original burst bins.
    applied_initial_loss_mm : Decimal
        Initial loss actually consumed during the burst, in mm.
    applied_continuing_loss_mm : Decimal
        Continuing loss actually consumed during the burst, in mm.
    rainfall_total_mm : Decimal
        Sum of gross rainfall depths in mm before applying losses.
    excess_total_mm : Decimal
        Sum of the excess depths in mm. The balance is accounted for by
        applied initial and continuing losses, subject to arithmetic precision.
    hydrological_acceptance : {"not_assessed"}
        Assessment status for the experimental sequential loss rule.
    """

    source: RawHyetograph | AreaAdjustedHyetograph
    selection: PreburstLossSelection
    excess_increments_mm: tuple[Decimal, ...]
    applied_initial_loss_mm: Decimal
    applied_continuing_loss_mm: Decimal
    rainfall_total_mm: Decimal
    excess_total_mm: Decimal
    operations: tuple[str, ...]
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"


def calculate_burst_only_excess(
    event: RawHyetograph | AreaAdjustedHyetograph, selection: PreburstLossSelection
) -> ExperimentalExcessRainfall:
    """Apply the experimental sequential initial and continuing loss rule.

    Parameters
    ----------
    event : RawHyetograph or AreaAdjustedHyetograph
        BoM-sourced design burst with gross rainfall depths in mm and an
        interval timestep in minutes. Duration and percentage AEP must match
        the selection.
    selection : PreburstLossSelection
        Burst-only selection with reduced initial loss in mm and continuing
        loss rate in mm/h.

    Returns
    -------
    ExperimentalExcessRainfall
        One excess depth in mm per input interval, in original order, along
        with the gross, applied loss and excess totals in mm.

    Raises
    ------
    ARRFormatError
        If the policy, source event, loss parameters or rainfall bins fail
        compatibility or validity checks.

    Notes
    -----
    The rule assumes a constant rain rate within each wet interval. Initial
    loss consumes the leading portion. The continuing loss capacity for
    the remaining portion equals its duration in hours times the continuing
    loss rate, capped at available depth. Dry bins consume neither loss.

    For gross depths of 8 and 4 mm in two 30-minute intervals starting at
    time 0, with 4 mm remaining initial loss and 4 mm/h continuing loss,
    the first bin ends at minute 30. It consumes 4 mm initial loss and 1 mm
    continuing loss, leaving 3 mm. The second bin ends at minute 60 and
    consumes 2 mm continuing loss, leaving 2 mm. Both series contain two
    intervals. RORBwin within-timestep equivalence remains unverified.
    """
    if selection.method != "burst_only_reduced_il" or selection.burst_initial_loss_mm is None:
        msg = "Burst-only IL/CL calculation cannot consume explicit-preburst input"
        raise ARRFormatError(msg)
    increments, timestep_min = _event_inputs(event, selection)
    excess, total_initial, total_continuing = _sequential_il_cl(
        increments,
        initial_loss_mm=selection.burst_initial_loss_mm,
        continuing_loss_mm_per_hour=selection.continuing_loss_mm_per_hour,
        timestep_min=timestep_min,
    )
    return ExperimentalExcessRainfall(
        source=event,
        selection=selection,
        excess_increments_mm=excess,
        applied_initial_loss_mm=total_initial,
        applied_continuing_loss_mm=total_continuing,
        rainfall_total_mm=sum(increments, Decimal(0)),
        excess_total_mm=sum(excess, Decimal(0)),
        operations=(
            *selection.operations,
            "SEQUENTIAL_IL_THEN_CL_WITHIN_STEP_CONSTANT_RAIN_RATE",
            "NO_RORBWIN_LOSS_ENGINE_OR_RUNOFF_PARITY",
        ),
    )


def _sequential_il_cl(
    increments: tuple[Decimal, ...],
    *,
    initial_loss_mm: Decimal,
    continuing_loss_mm_per_hour: Decimal,
    timestep_min: int,
) -> tuple[tuple[Decimal, ...], Decimal, Decimal]:
    """Experimental IL/CL accounting, independent of source format and event selection."""
    if any(not n.is_finite() or n < 0 for n in (initial_loss_mm, continuing_loss_mm_per_hour)):
        msg = "Experimental IL/CL must be finite and nonnegative"
        raise ARRFormatError(msg)
    if timestep_min <= 0 or not increments or any(not n.is_finite() or n < 0 for n in increments):
        msg = "Experimental rainfall increments and timestep must be valid"
        raise ARRFormatError(msg)
    initial_remaining = initial_loss_mm
    continuing_capacity = continuing_loss_mm_per_hour * Decimal(timestep_min) / 60
    total_initial = Decimal(0)
    total_continuing = Decimal(0)
    excess: list[Decimal] = []
    for rainfall in increments:
        initially_lost = min(initial_remaining, rainfall)
        initial_remaining -= initially_lost
        total_initial += initially_lost
        after_initial = rainfall - initially_lost
        available_fraction = Decimal(0) if rainfall == 0 else after_initial / rainfall
        continuing_lost = min(after_initial, continuing_capacity * available_fraction)
        total_continuing += continuing_lost
        excess.append(after_initial - continuing_lost)
    return tuple(excess), total_initial, total_continuing


@dataclass(frozen=True, slots=True)
class ExperimentalCompleteStormExcess:
    """Store experimental loss accounting for both portions of a complete storm.

    Attributes
    ----------
    end_times_min : tuple of int
        Interval end times in minutes relative to the design burst start.
    excess_increments_mm : tuple of Decimal
        Excess depths in mm aligned with the combined gross intervals.
    applied_initial_loss_mm : Decimal
        Storm initial loss actually consumed, in mm.
    applied_continuing_loss_mm : Decimal
        Continuing loss actually consumed, in mm.
    rainfall_total_mm : Decimal
        Combined gross rainfall depth in mm.
    excess_total_mm : Decimal
        Combined excess rainfall depth in mm.
    preburst_excess_total_mm : Decimal
        Excess depth summed over preburst bins, in mm.
    burst_excess_total_mm : Decimal
        Excess depth summed over design burst bins, in mm.
    """

    source: ExplicitPreburstRainfall
    end_times_min: tuple[int, ...]
    excess_increments_mm: tuple[Decimal, ...]
    applied_initial_loss_mm: Decimal
    applied_continuing_loss_mm: Decimal
    rainfall_total_mm: Decimal
    excess_total_mm: Decimal
    preburst_excess_total_mm: Decimal
    burst_excess_total_mm: Decimal
    operations: tuple[str, ...]
    hydrological_acceptance: Literal["not_assessed"] = "not_assessed"


def calculate_complete_storm_excess(storm: ExplicitPreburstRainfall) -> ExperimentalCompleteStormExcess:
    """Apply experimental sequential losses to a complete synthetic storm.

    Parameters
    ----------
    storm : ExplicitPreburstRainfall
        Combined gross rainfall bins in mm with an explicit preburst selection
        supplying storm initial loss in mm and continuing loss in mm/h.

    Returns
    -------
    ExperimentalCompleteStormExcess
        Excess depths in mm and end times in minutes on the combined grid,
        plus applied losses and separate preburst and burst excess totals.

    Raises
    ------
    ARRFormatError
        If the selection uses reduced burst loss, the source event is
        incompatible or the combined rainfall grid or totals are invalid.

    Notes
    -----
    The initial loss budget starts at the first preburst interval and
    carries through the design burst without a reset. The sequential
    within-step rule is the same as for `calculate_burst_only_excess`.
    RORBwin numerical equivalence remains unverified.

    References
    ----------
    .. [1] Australian Rainfall and Runoff, Book 5, version 4.2, section 3.3.2,
           for the distinction between storm and burst initial loss.
           https://www.arr-software.org/pdfs/ARR_190514_Book5_V4.2.pdf
    """
    selection = storm.loss_selection
    if selection.method != "explicit_preburst" or selection.burst_initial_loss_mm is not None:
        msg = "Complete-storm loss requires unmodified storm IL and explicit-preburst method"
        raise ARRFormatError(msg)
    _, timestep_min = _event_inputs(storm.source, selection)
    increments = storm.combined_gross_increments_mm
    if (
        not storm.preburst_increments_mm
        or len(increments) != len(storm.combined_end_times_min)
        or len(increments) != len(storm.preburst_increments_mm) + len(storm.source.increments_mm)
    ):
        msg = "Inconsistent explicit preburst and burst timestep grid"
        raise ARRFormatError(msg)
    if sum(increments, Decimal(0)) != storm.combined_gross_total_mm:
        msg = "Complete-storm rainfall totals disagree"
        raise ARRFormatError(msg)
    excess, initial, continuing = _sequential_il_cl(
        increments,
        initial_loss_mm=selection.storm_initial_loss_mm,
        continuing_loss_mm_per_hour=selection.continuing_loss_mm_per_hour,
        timestep_min=timestep_min,
    )
    pre_count = len(storm.preburst_increments_mm)
    preburst_excess = sum(excess[:pre_count], Decimal(0))
    burst_excess = sum(excess[pre_count:], Decimal(0))
    return ExperimentalCompleteStormExcess(
        source=storm,
        end_times_min=storm.combined_end_times_min,
        excess_increments_mm=excess,
        applied_initial_loss_mm=initial,
        applied_continuing_loss_mm=continuing,
        rainfall_total_mm=sum(increments, Decimal(0)),
        excess_total_mm=sum(excess, Decimal(0)),
        preburst_excess_total_mm=preburst_excess,
        burst_excess_total_mm=burst_excess,
        operations=(
            *storm.operations,
            "STORM_IL_APPLIED_FROM_FIRST_PREBURST_INCREMENT",
            "SEQUENTIAL_IL_THEN_CL_WITHIN_STEP_CONSTANT_RAIN_RATE",
            "NO_RORBWIN_NUMERICAL_PARITY",
        ),
    )
