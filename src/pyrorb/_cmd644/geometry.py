"""Ordered source membership geometry and odd/even p53 weighted-distance rule."""

from dataclasses import dataclass
from fractions import Fraction
from math import sqrt

from ..rorb_model import ReachType
from .models import Control, Event, NumberInput, PrescribedIO
from .power import bounded_power
from .precision import UnsupportedNumericPath, add53, div53, fraction, mul53, store, store_rational


@dataclass(frozen=True, slots=True)
class ReachGeometry:
    """Coefficient values for a reach in original encounter order."""

    reach_id: int
    length_km: float
    relative_delay: float
    coefficient: float
    coefficient_seconds: float
    reach_type: ReachType = ReachType.NATURAL

    @property
    def copies_inflow(self) -> bool:
        """Ordinary drowned reach or the legacy terminal natural copy."""
        return self.reach_type == ReachType.DROWNED or self.length_km == 0.0


@dataclass(frozen=True, slots=True)
class Geometry:
    """Whole-event mean and reach coefficients from stored input geometry."""

    distances: tuple[float, ...]
    total_area: float
    weighted_total: float
    mean_distance: float
    reaches: tuple[ReachGeometry, ...]
    interstation_distances: tuple[float, ...] = ()
    interstation_means: tuple[float, ...] = ()


def _source_distances(event: Event) -> tuple[list[float], list[Control], list[float]]:
    """Compute C11-C13 geometry without changing the control evaluation order."""
    event.validate_code11_layout()
    distances = [0.0] * event.source_count
    active: set[int] | None = None
    branches: list[set[int]] = []
    reach_controls: list[Control] = []
    source = 0
    local_distances = [0.0] * event.source_count if event.interstation else []
    boundary_sources = {area.end_control: area.source_ids for area in event.interstation}
    for index, control in enumerate(event.controls):
        code = control.code
        if code in (2, 12) and active is None:
            message = "code-2 source needs an existing running hydrograph"
            raise UnsupportedNumericPath(message)
        if code in (1, 2, 11, 12):
            if active is None:
                active = set()
            active.add(source)
            source += 1
        elif code == 3:
            active = _active_sources(active)
            branches.append(active.copy())
            active = None
        elif code in (4, 14):
            active = _active_sources(active)
            active.update(branches.pop())
        elif (
            active is None
            and control.io_type == 1
            and not control.io_reaches
            and (control.reuse_io or (not event.source_count and isinstance(control.io_definition, PrescribedIO)))
        ):
            # A recovered branch carries flow without claiming rainfall source distance.
            active = set()
        if code in (1, 2, 5, 11, 12, 15):
            active = _active_sources(active)
            length = control.length.stored
            reach_controls.append(control)
            _accumulate_reach_distance(distances, active, length)
        for source_id in boundary_sources.get(index, ()):
            local_distances[source_id - 1] = distances[source_id - 1]
    return distances, reach_controls, local_distances


def _accumulate_reach_distance(distances: list[float], active: set[int], length: float) -> None:
    for index in sorted(active):
        distances[index] = store_rational(add53(fraction(distances[index]), fraction(length)))


def _reach_slope(control: Control) -> float:
    if control.slope is None or control.slope.stored < 0:
        message = "Invalid CMD reach type or slope"
        raise UnsupportedNumericPath(message)
    return min(5.0, max(store(0.05), control.slope.stored))


def _relative_delay(control: Control, inverse_mean: Fraction) -> float:
    """Apply Table 2-2 to the physical length ratio after accumulating distances."""
    kind = control.reach_type
    if kind == ReachType.DROWNED:
        return 0.0
    base = mul53(fraction(control.length.stored), inverse_mean)
    if kind == ReachType.NATURAL:
        return store_rational(base)
    if kind not in (ReachType.UNLINED, ReachType.LINED):
        message = "Invalid CMD reach type or slope"
        raise UnsupportedNumericPath(message)
    slope = _reach_slope(control)
    denominator = 3.0 * sqrt(sqrt(slope)) if kind == ReachType.UNLINED else 9.0 * sqrt(slope)
    return store_rational(div53(base, fraction(denominator)))


def _interstation_relative_delay(control: Control, inverse_mean: Fraction) -> float:
    """Store the effective reach length before normalising by whole-catchment mean."""
    kind = control.reach_type
    if kind == ReachType.DROWNED:
        return 0.0
    length = fraction(control.length.stored)
    if kind in (ReachType.UNLINED, ReachType.LINED):
        slope = _reach_slope(control)
        scale, divisor = (
            (store(1 / 3), bounded_power(slope, 0.25))
            if kind == ReachType.UNLINED
            else (store(1 / 9), store(sqrt(slope)))
        )
        length = fraction(store_rational(div53(mul53(length, fraction(scale)), fraction(divisor))))
    return store_rational(mul53(length, inverse_mean))


def _weighted_distance(areas: tuple[NumberInput, ...], distances: list[float]) -> tuple[float, float, float]:
    """Preserve the observed odd/even weighted accumulation at an area boundary."""
    if not all(x > 0 for x in distances):
        message = "nonpositive source-to-outlet distance"
        raise UnsupportedNumericPath(message)
    area_total = 0.0
    for area in areas:
        area_total = store_rational(add53(fraction(area_total), fraction(area.stored)))
    if area_total <= 0:
        message = "nonpositive total area after store"
        raise UnsupportedNumericPath(message)
    even = len(areas) - (len(areas) % 2)
    weighted = Fraction()
    for index in range(even):
        weighted = add53(weighted, mul53(fraction(areas[index].stored), fraction(distances[index])))
    weighted_store = store_rational(weighted)
    if even < len(areas):
        last_product = mul53(fraction(areas[-1].stored), fraction(distances[-1]))
        weighted_store = store_rational(add53(fraction(weighted_store), last_product))
    mean = store_rational(div53(fraction(weighted_store), fraction(area_total)))
    if mean <= 0:
        message = "nonpositive stored mean source distance"
        raise UnsupportedNumericPath(message)
    return area_total, weighted_store, mean


def _local_geometry(
    event: Event, distances: list[float], whole_mean: float
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    means: list[float] = []
    factors: list[float] = []
    for interstation in event.interstation:
        total = weighted = 0.0
        for source_id in interstation.source_ids:
            area, distance = event.areas[source_id - 1], distances[source_id - 1]
            if distance <= 0:
                message = "nonpositive local source-to-boundary distance"
                raise UnsupportedNumericPath(message)
            area_value = fraction(area.stored)
            total = store_rational(add53(fraction(total), area_value))
            weighted = store_rational(add53(fraction(weighted), mul53(area_value, fraction(distance))))
        if min(total, weighted) <= 0:
            message = "nonpositive stored interstation area or weighted distance"
            raise UnsupportedNumericPath(message)
        mean = div53(fraction(weighted), fraction(total))
        means.append(store_rational(mean))
        factors.append(store_rational(div53(fraction(whole_mean), mean)))
    return tuple(means), tuple(factors)


def compute_geometry(event: Event) -> Geometry:
    """Compute stored coefficients in the original arithmetic order."""
    distances, reach_controls, local = _source_distances(event)
    if not distances and not reach_controls:
        return Geometry((), 0.0, 0.0, 0.0, ())
    if not event.source_count:
        return _area_free_geometry(event, reach_controls)
    area_total, weighted_store, mean = _weighted_distance(event.areas, distances)
    local_means, local_factors = _local_geometry(event, local, mean)
    inverse = div53(Fraction(1), fraction(mean))
    return Geometry(
        tuple(distances),
        area_total,
        weighted_store,
        mean,
        _reach_coefficients(event, reach_controls, inverse, local_factors),
        tuple(local),
        local_means,
    )


def _area_free_geometry(event: Event, reach_controls: list[Control]) -> Geometry:
    """R1 Eq. 2-4: kr is the length factor, not length divided by dav."""
    if (
        event.controls[0].io_type != 1
        or not isinstance(event.controls[0].io_definition, PrescribedIO)
        or event.weights
        or event.depths
        or event.impervious
        or any(control.length.stored <= 0 for control in reach_controls)
    ):
        message = "Uncharacterised area-free CMD geometry"
        raise UnsupportedNumericPath(message)
    reaches = _reach_coefficients(event, reach_controls, Fraction(1))
    if event.m.stored == 1 and any(
        event.h.stored > 2 * reach.coefficient for reach in reaches if not reach.copies_inflow
    ):
        message = "Area-free linear reaches require dt <= 2 kc times relative delay"
        raise UnsupportedNumericPath(message)
    # There is no physical area-weighted mean; the zero is an internal absent sentinel.
    return Geometry((), 0.0, 0.0, 0.0, reaches)


def _reach_coefficients(
    event: Event, reach_controls: list[Control], inverse: Fraction, local_factors: tuple[float, ...] = ()
) -> tuple[ReachGeometry, ...]:
    reaches: list[ReachGeometry] = []
    for reach_id, control in enumerate(reach_controls, 1):
        length = control.length.stored
        relative, coefficient = _reach_routing_coefficient(event, control, reach_id, inverse, local_factors)
        seconds = store_rational(mul53(fraction(coefficient), Fraction(3600)))
        geometry = ReachGeometry(reach_id, length, relative, coefficient, seconds, control.reach_type)
        if not geometry.copies_inflow and min(relative, coefficient, seconds) <= 0:
            message = f"reach {reach_id}: positive coefficient underflow"
            raise UnsupportedNumericPath(message)
        reaches.append(geometry)
    return tuple(reaches)


def _reach_routing_coefficient(
    event: Event, control: Control, reach_id: int, inverse: Fraction, local_factors: tuple[float, ...]
) -> tuple[float, float]:
    if not event.interstation or event.lumped_interstation_routing:
        relative = _relative_delay(control, inverse)
        return relative, store_rational(mul53(fraction(event.kc.stored), fraction(relative)))
    index, area = next((index, area) for index, area in enumerate(event.interstation) if reach_id in area.reach_ids)
    relative = _interstation_relative_delay(control, inverse)
    scaled_kc = mul53(fraction(local_factors[index]), fraction(area.kc.stored))
    return relative, store_rational(mul53(scaled_kc, fraction(relative)))


def _active_sources(active: set[int] | None) -> set[int]:
    if active is None:
        message = "geometry requires an active source branch"
        raise UnsupportedNumericPath(message)
    return active
