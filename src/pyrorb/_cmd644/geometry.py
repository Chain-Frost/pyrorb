"""Ordered source membership geometry and odd/even p53 weighted-distance rule."""

from dataclasses import dataclass
from fractions import Fraction

from .models import Event, NumberInput
from .precision import UnsupportedNumericPath, add53, div53, fraction, mul53, store_rational


@dataclass(frozen=True, slots=True)
class ReachGeometry:
    """Coefficient values for a reach in original encounter order."""

    reach_id: int
    length_km: float
    relative_delay: float
    coefficient: float
    coefficient_seconds: float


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


def _source_distances(event: Event) -> tuple[list[float], list[float], list[float]]:
    """Compute C11-C13 geometry without changing the control evaluation order."""
    event.validate_code11_layout()
    distances = [0.0] * event.source_count
    active: set[int] | None = None
    branches: list[set[int]] = []
    reach_lengths: list[float] = []
    source = 0
    upstream_distances: list[float] = []
    for control in event.controls:
        code = control.code
        if code == 2 and active is None:
            message = "code-2 source needs an existing running hydrograph"
            raise UnsupportedNumericPath(message)
        if code in (1, 2, 11):
            if active is None:
                active = set()
            active.add(source)
            source += 1
        elif code == 3:
            active = _active_sources(active)
            branches.append(active.copy())
            active = None
        elif code == 4:
            active = _active_sources(active)
            active.update(branches.pop())
        if code == 7 and event.downstream is not None and not upstream_distances:
            upstream_distances = distances[: event.downstream.upstream_source_count]
        if code in (1, 2, 5, 11):
            active = _active_sources(active)
            length = control.length.stored
            reach_lengths.append(length)
            for index in sorted(active):
                distances[index] = store_rational(add53(fraction(distances[index]), fraction(length)))
    return distances, reach_lengths, upstream_distances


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
    event: Event, upstream: list[float], distances: list[float]
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Resolve local distances in native encounter order for the serial two-area profile."""
    downstream = event.downstream
    if downstream is None:
        return (), ()
    first_count = downstream.upstream_source_count
    local = [*upstream, *distances[first_count:]]
    first = _weighted_distance(event.areas[:first_count], upstream)[2]
    second = _weighted_distance(event.areas[first_count:], local[first_count:])[2]
    return tuple(local), (first, second)


def compute_geometry(event: Event) -> Geometry:
    """Compute stored coefficients in the original arithmetic order."""
    distances, reach_lengths, upstream = _source_distances(event)
    area_total, weighted_store, mean = _weighted_distance(event.areas, distances)
    local_distances, local_means = _local_geometry(event, upstream, distances)
    inverse = div53(Fraction(1), fraction(mean))
    reaches: list[ReachGeometry] = []
    for reach_id, length in enumerate(reach_lengths, 1):
        relative = store_rational(mul53(fraction(length), inverse))
        local_relative, kc = _local_reach_coefficient_inputs(event, reach_id, length, relative, local_means)
        coefficient = store_rational(mul53(fraction(kc), fraction(local_relative)))
        seconds = store_rational(mul53(fraction(coefficient), Fraction(3600)))
        if length == 0.0:
            if relative != 0.0 or coefficient != 0.0 or seconds != 0.0:
                message = f"reach {reach_id}: zero-length coefficient mismatch"
                raise UnsupportedNumericPath(message)
        elif min(relative, coefficient, seconds) <= 0:
            message = f"reach {reach_id}: positive coefficient underflow"
            raise UnsupportedNumericPath(message)
        reaches.append(ReachGeometry(reach_id, length, relative, coefficient, seconds))
    return Geometry(tuple(distances), area_total, weighted_store, mean, tuple(reaches), local_distances, local_means)


def _local_reach_coefficient_inputs(
    event: Event, reach_id: int, length: float, relative: float, local_means: tuple[float, ...]
) -> tuple[float, float]:
    downstream = event.downstream
    if downstream is None:
        return relative, event.kc.stored
    area = int(reach_id > downstream.upstream_reach_count)
    local_relative = store_rational(div53(fraction(length), fraction(local_means[area])))
    return local_relative, downstream.kc.stored if area else event.kc.stored


def _active_sources(active: set[int] | None) -> set[int]:
    if active is None:
        message = "geometry requires an active source branch"
        raise UnsupportedNumericPath(message)
    return active
