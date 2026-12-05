"""Ordered source membership geometry and odd/even p53 weighted-distance rule."""

from dataclasses import dataclass
from fractions import Fraction
from math import sqrt

from ..rorb_model import ReachType
from .models import Control, Event, PrescribedIO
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


def _source_distances(event: Event) -> tuple[list[float], list[Control]]:
    """Compute C11-C13 geometry without changing the control evaluation order."""
    event.validate_code11_layout()
    distances = [0.0] * event.source_count
    active: set[int] | None = None if event.source_count else set()
    branches: list[set[int]] = []
    reach_controls: list[Control] = []
    source = 0
    for control in event.controls:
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
        elif control.reuse_io and control.io_type == 1 and active is None and not control.io_reaches:
            # A recovered branch carries flow without claiming rainfall source distance.
            active = set()
        if code in (1, 2, 5, 11, 12, 15):
            active = _active_sources(active)
            length = control.length.stored
            reach_controls.append(control)
            for index in sorted(active):
                distances[index] = store_rational(add53(fraction(distances[index]), fraction(length)))
    return distances, reach_controls


def _relative_delay(control: Control, inverse_mean: Fraction) -> float:
    """Apply Table 2-2 to the physical length ratio after accumulating distances."""
    kind = control.reach_type
    if kind == ReachType.DROWNED:
        return 0.0
    base = mul53(fraction(control.length.stored), inverse_mean)
    if kind == ReachType.NATURAL:
        return store_rational(base)
    if kind not in (ReachType.UNLINED, ReachType.LINED) or control.slope is None or control.slope.stored < 0:
        message = "Invalid CMD reach type or slope"
        raise UnsupportedNumericPath(message)
    slope = min(5.0, max(store(0.05), control.slope.stored))
    denominator = 3.0 * sqrt(sqrt(slope)) if kind == ReachType.UNLINED else 9.0 * sqrt(slope)
    return store_rational(div53(base, fraction(denominator)))


def compute_geometry(event: Event) -> Geometry:
    """Compute stored coefficients in the original arithmetic order."""
    distances, reach_controls = _source_distances(event)
    if not distances and not reach_controls:
        return Geometry((), 0.0, 0.0, 0.0, ())
    if not event.source_count:
        return _area_free_geometry(event, reach_controls)
    if not all(x > 0 for x in distances):
        message = "nonpositive source-to-outlet distance"
        raise UnsupportedNumericPath(message)
    area_total = 0.0
    for area in event.areas:
        area_total = store_rational(add53(fraction(area_total), fraction(area.stored)))
    if area_total <= 0:
        message = "nonpositive total area after store"
        raise UnsupportedNumericPath(message)
    even = event.source_count - (event.source_count % 2)
    weighted = Fraction()
    for index in range(even):
        weighted = add53(weighted, mul53(fraction(event.areas[index].stored), fraction(distances[index])))
    weighted_store = store_rational(weighted)
    if even < event.source_count:
        last_product = mul53(fraction(event.areas[-1].stored), fraction(distances[-1]))
        weighted_store = store_rational(add53(fraction(weighted_store), last_product))
    mean = store_rational(div53(fraction(weighted_store), fraction(area_total)))
    if mean <= 0:
        message = "nonpositive stored mean source distance"
        raise UnsupportedNumericPath(message)
    inverse = div53(Fraction(1), fraction(mean))
    return Geometry(
        tuple(distances), area_total, weighted_store, mean, _reach_coefficients(event, reach_controls, inverse)
    )


def _area_free_geometry(event: Event, reach_controls: list[Control]) -> Geometry:
    """R1 Eq. 2-4: kr is the length factor, not length divided by dav."""
    if (
        tuple(control.code for control in event.controls) != (9, 7, 5, 7)
        or event.controls[0].io_type != 1
        or not isinstance(event.controls[0].io_definition, PrescribedIO)
        or event.weights
        or event.depths
        or event.impervious
        or event.m.stored != 1
        or len(reach_controls) != 1
        or reach_controls[0].reach_type != ReachType.NATURAL
        or reach_controls[0].length.stored <= 0
    ):
        message = "Uncharacterised area-free CMD geometry"
        raise UnsupportedNumericPath(message)
    reaches = _reach_coefficients(event, reach_controls, Fraction(1))
    # There is no physical area-weighted mean; the zero is an internal absent sentinel.
    return Geometry((), 0.0, 0.0, 0.0, reaches)


def _reach_coefficients(event: Event, reach_controls: list[Control], inverse: Fraction) -> tuple[ReachGeometry, ...]:
    reaches: list[ReachGeometry] = []
    for reach_id, control in enumerate(reach_controls, 1):
        length = control.length.stored
        relative = _relative_delay(control, inverse)
        coefficient = store_rational(mul53(fraction(event.kc.stored), fraction(relative)))
        seconds = store_rational(mul53(fraction(coefficient), Fraction(3600)))
        geometry = ReachGeometry(reach_id, length, relative, coefficient, seconds, control.reach_type)
        if not geometry.copies_inflow and min(relative, coefficient, seconds) <= 0:
            message = f"reach {reach_id}: positive coefficient underflow"
            raise UnsupportedNumericPath(message)
        reaches.append(geometry)
    return tuple(reaches)


def _active_sources(active: set[int] | None) -> set[int]:
    if active is None:
        message = "geometry requires an active source branch"
        raise UnsupportedNumericPath(message)
    return active
