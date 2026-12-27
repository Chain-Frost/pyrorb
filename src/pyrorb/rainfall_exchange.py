"""Explicit units at the prepared gross rainfall exchange boundary."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from fractions import Fraction

from ._rainfall_units import RainfallExportError, prepared_decimal, seconds_to_hours
from .rorb_codec import serialize_design_stm, serialize_direct_design_stm
from .rorb_model import DirectDepthStorm, StormModel
from .tuflow_rainfall import PreparedRainfallBoundary, RainfallKind, build_prepared_tuflow_rainfall

_DEPTH_SCALE = {
    "mm": 0,
    "millimetre": 0,
    "millimeter": 0,
    "cm": 1,
    "centimetre": 1,
    "centimeter": 1,
    "m": 3,
    "metre": 3,
    "meter": 3,
}
_AREA_SCALE = {
    "km2": 0,
    "km²": 0,
    "km^2": 0,
    "km**2": 0,
    "square kilometre": 0,
    "square kilometer": 0,
    "ha": -2,
    "hectare": -2,
    "m2": -6,
    "m²": -6,
    "m^2": -6,
    "m**2": -6,
    "square metre": -6,
    "square meter": -6,
}
_TIME_FACTOR = {"s": 1, "second": 1, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600}
_DECIMAL_RORB_HORIZON_LIMIT_SECONDS = Fraction(1, 1_000_000)


@dataclass(frozen=True, slots=True)
class GrossRainfallUnits:
    """Explicit labels for interval depth, physical column area and elapsed time."""

    depth: str
    area: str
    time: str


_CANONICAL_UNITS = GrossRainfallUnits("mm", "km2", "s")


@dataclass(frozen=True, slots=True)
class PreparedGrossRainfall:
    """Original source claims and their canonical, ordered gross rainfall representation."""

    source_reference: str
    source_units: GrossRainfallUnits
    source_depths: tuple[tuple[Decimal, ...], ...]
    source_areas: tuple[Decimal, ...]
    source_time_edges: tuple[int | Decimal, ...]
    depths_mm: tuple[tuple[Decimal, ...], ...]
    areas_km2: tuple[Decimal, ...]
    tuflow_boundary: PreparedRainfallBoundary

    @property
    def effective_units(self) -> GrossRainfallUnits:
        """Units of the canonical physical inputs before export formatting."""
        return _CANONICAL_UNITS

    @property
    def time_edges_seconds(self) -> tuple[int, ...]:
        """Return the exact elapsed clock, excluding any writer-only dry tail."""
        return self.tuflow_boundary.time_edges_seconds

    @property
    def gross_volume_m3(self) -> Fraction:
        """Compute exact gross precipitation volume across the supplied column areas."""
        return sum(
            (
                Fraction(area) * Fraction(depth) * 1000
                for area, depth in zip(self.areas_km2, self.tuflow_boundary.totals_mm, strict=True)
            ),
            start=Fraction(),
        )

    def design_stm(self, *, title: str, calculation_increments: int, model_subarea_order: Sequence[str]) -> bytes:
        """Encode gross rainfall on the declared CATG order using the canonical DESIGN codecs."""
        if (
            type(calculation_increments) is not int
            or not len(self.time_edges_seconds) - 1 <= calculation_increments <= 2000
        ):
            msg = (
                "The RORB calculation horizon must cover all physical rainfall intervals and be at most 2000 increments"
            )
            raise RainfallExportError(msg)
        columns = self.tuflow_boundary.columns
        order = tuple(model_subarea_order)
        if isinstance(model_subarea_order, str) or len(order) != len(columns) or set(order) != set(columns):
            msg = "RORB subarea order must identify each prepared column exactly once"
            raise RainfallExportError(msg)
        step_seconds = self.time_edges_seconds[1]
        hours = seconds_to_hours(step_seconds)
        # STM encodes one repeated decimal-hour step, unlike absolute TUFLOW edges.
        expected = step_seconds * calculation_increments
        if any(
            abs(step * 3600 * calculation_increments - expected) > _DECIMAL_RORB_HORIZON_LIMIT_SECONDS
            for step in (Fraction(hours), Fraction(float(hours)))
        ):
            msg = "RORB decimal-hour timestep exceeds one microsecond over the calculation horizon"
            raise RainfallExportError(msg)
        if all(values == self.depths_mm[0] for values in self.depths_mm):
            model = DirectDepthStorm(title, hours, calculation_increments, self.depths_mm[0])
            return serialize_direct_design_stm(model)
        by_column = dict(zip(columns, zip(self.depths_mm, self.tuflow_boundary.totals_mm, strict=True), strict=True))
        series, totals = zip(*(by_column[column] for column in order), strict=True)
        weights = _common_weights(series, totals)
        return serialize_design_stm(
            StormModel(
                title,
                hours,
                calculation_increments,
                0,
                weights,
                totals,
                tuple(f"area_{index}" for index in range(1, len(order) + 1)),
                pattern_basis="relative_weights",
            )
        )


def _common_weights(series: tuple[tuple[Decimal, ...], ...], totals: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
    """Select an exact shared pattern without changing the submitted hyetographs."""
    reference = max(range(len(totals)), key=totals.__getitem__)
    weights = series[reference]
    weight_total = Fraction(totals[reference])
    if any(
        Fraction(depth) * weight_total != Fraction(weight) * Fraction(total)
        for increments, total in zip(series, totals, strict=True)
        for depth, weight in zip(increments, weights, strict=True)
    ):
        msg = "RORB weighted DESIGN requires a common proportional gross rainfall pattern"
        raise RainfallExportError(msg)
    return weights


def _scale(unit: object, scales: dict[str, int], quantity: str) -> int:
    if not isinstance(unit, str) or unit not in scales:
        msg = f"Expected an explicit compatible {quantity} unit, received {unit!r}"
        raise RainfallExportError(msg)
    return scales[unit]


def _scaled(value: Decimal, exponent: int) -> Decimal:
    # The canonical prepared writer's bounded decimal domain fits this exact shift.
    amount = prepared_decimal(value)
    return prepared_decimal(amount.scaleb(exponent)) if exponent else amount


def _time_seconds(edge: int | Decimal, factor: int) -> int:
    if type(edge) is int:
        return edge * factor
    if factor != 1 and isinstance(edge, Decimal):
        seconds = Fraction(prepared_decimal(edge)) * factor
        if seconds.denominator == 1:
            return seconds.numerator
    msg = "Prepared rainfall edges must be exact integer seconds after unit conversion"
    raise RainfallExportError(msg)


def prepare_gross_rainfall(
    *,
    kind: RainfallKind,
    columns: Sequence[str],
    interval_depths: Sequence[Sequence[Decimal]],
    areas: Sequence[Decimal],
    time_edges: Sequence[int | Decimal],
    units: GrossRainfallUnits | None,
    source_reference: str | None,
) -> PreparedGrossRainfall:
    """Validate declared inputs and preserve their original spelling and values.

    Each column contains a series of gross interval depths and one physical
    area. Rate, excess, cumulative rainfall and undocumented clocks are outside
    this contract. The caller supplies the source reference and model mapping.
    """
    if kind != "gross":
        msg = "Prepared rainfall exchange requires explicitly selected gross rainfall"
        raise RainfallExportError(msg)
    if not isinstance(units, GrossRainfallUnits):
        msg = "Prepared rainfall exchange requires explicit depth, area and clock units"
        raise RainfallExportError(msg)
    if not isinstance(source_reference, str) or not source_reference.strip():
        msg = "Prepared rainfall exchange requires a nonblank source reference"
        raise RainfallExportError(msg)
    depth_scale = _scale(units.depth, _DEPTH_SCALE, "interval depth")
    area_scale = _scale(units.area, _AREA_SCALE, "physical area")
    time_factor = _scale(units.time, _TIME_FACTOR, "elapsed clock")
    source_depths = tuple(tuple(series) for series in interval_depths)
    source_areas = tuple(areas)
    source_edges = tuple(time_edges)
    edges = tuple(_time_seconds(edge, time_factor) for edge in source_edges)
    with localcontext(Context(prec=100)):
        depths_mm = tuple(tuple(_scaled(depth, depth_scale) for depth in series) for series in source_depths)
        areas_km2 = tuple(_scaled(area, area_scale) for area in source_areas)
    tuflow_boundary = build_prepared_tuflow_rainfall(
        kind=kind, columns=columns, time_edges_seconds=edges, depths_mm=depths_mm
    )
    if len(areas_km2) != len(tuflow_boundary.columns) or any(area <= 0 for area in areas_km2):
        msg = "Prepared rainfall requires one positive physical area per column"
        raise RainfallExportError(msg)
    return PreparedGrossRainfall(
        source_reference, units, source_depths, source_areas, source_edges, depths_mm, areas_km2, tuflow_boundary
    )
