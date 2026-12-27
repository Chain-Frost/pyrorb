"""Compare declared PMP rainfall exchange with the canonical STM and TUFLOW codecs."""

from __future__ import annotations

import csv
import io
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from pyrorb.rainfall_exchange import GrossRainfallUnits, PreparedGrossRainfall, prepare_gross_rainfall
from pyrorb.rorb_codec import parse_design_stm, parse_direct_design_stm, serialize_direct_design_stm
from pyrorb.rorb_model import DirectDepthStorm
from pyrorb.tuflow_rainfall import RainfallExportError, RainfallKind, build_prepared_tuflow_rainfall

_COLUMNS = ("B", "A")
_SECONDS = (0, 450, 900, 1350)
_DEPTHS_MM = ((Decimal(6), Decimal(0), Decimal(2)), (Decimal(3), Decimal(0), Decimal(1)))
_AREAS_KM2 = (Decimal(2), Decimal(3))
_CANONICAL = GrossRainfallUnits("mm", "km2", "s")
_REFERENCE = "PMP source receipt E-03"


def _prepare(
    *,
    units: GrossRainfallUnits | None = _CANONICAL,
    kind: RainfallKind = "gross",
    areas: tuple[Decimal, ...] = _AREAS_KM2,
    depths: tuple[tuple[Decimal, ...], ...] = _DEPTHS_MM,
    clock: tuple[Decimal | int, ...] = _SECONDS,
) -> PreparedGrossRainfall:
    return prepare_gross_rainfall(
        kind=kind,
        columns=_COLUMNS,
        interval_depths=depths,
        areas=areas,
        time_edges=clock,
        units=units,
        source_reference=_REFERENCE,
    )


def test_equivalent_declared_inputs_preserve_receipts_and_tuflow_mass() -> None:
    canonical = _prepare()
    metric = GrossRainfallUnits("centimetre", "hectare", "hour")
    hours = tuple(map(Decimal, ("0.000", "0.125", "0.250", "0.375")))
    centimetres = tuple(tuple(value.scaleb(-1) for value in series) for series in _DEPTHS_MM)
    hectares = (Decimal(200), Decimal(300))
    with localcontext() as ctx:
        ctx.prec = 1
        converted = _prepare(units=metric, areas=hectares, depths=centimetres, clock=hours)
    assert converted.source_units == metric
    assert converted.effective_units == _CANONICAL
    assert converted.source_reference == _REFERENCE
    assert converted.source_areas == hectares
    assert converted.source_depths == centimetres
    assert converted.source_time_edges == hours
    assert converted.areas_km2 == _AREAS_KM2
    assert converted.depths_mm == _DEPTHS_MM
    assert converted.time_edges_seconds == _SECONDS

    native = build_prepared_tuflow_rainfall(
        kind="gross", columns=_COLUMNS, depths_mm=_DEPTHS_MM, time_edges_seconds=_SECONDS
    )
    assert converted.tuflow_boundary.to_csv() == canonical.tuflow_boundary.to_csv() == native.to_csv()
    title = "PMP exchange"
    assert converted.design_stm(
        title=title, calculation_increments=8, model_subarea_order=_COLUMNS
    ) == canonical.design_stm(title=title, calculation_increments=8, model_subarea_order=_COLUMNS)
    table = list(csv.DictReader(io.StringIO(native.to_csv())))
    assert list(table[0]) == ["Time_hours", "B", "A"]
    assert tuple(Fraction(row["Time_hours"]) * 3600 for row in table) == (0, 450, 900, 1350, 1800)
    assert tuple((Decimal(row["B"]), Decimal(row["A"])) for row in table[1:4]) == tuple(zip(*_DEPTHS_MM, strict=True))
    # Independent SI reduction from the original hectares and emitted millimetres.
    b_volume = sum(Fraction(row["B"]) / 1000 for row in table) * 200 * 10_000
    a_volume = sum(Fraction(row["A"]) / 1000 for row in table) * 300 * 10_000
    assert a_volume + b_volume == converted.gross_volume_m3 == 28_000


def test_stm_round_trip_for_uniform_direct_depths() -> None:
    receipt = _prepare(depths=(_DEPTHS_MM[0], _DEPTHS_MM[0]))
    payload = receipt.design_stm(title="PMP test", calculation_increments=8, model_subarea_order=("A", "B"))
    canonical = DirectDepthStorm("PMP test", Decimal("0.125"), 8, _DEPTHS_MM[0])
    assert payload == serialize_direct_design_stm(canonical)
    assert parse_direct_design_stm(payload).model == canonical
    assert receipt.gross_volume_m3 == 40_000


def test_weighted_stm_round_trip_preserves_model_order_dry_bins_and_mass() -> None:
    # Five-minute steps recur in decimal hours. Separate the rainfall end from the longer routing horizon.
    receipt = _prepare(units=GrossRainfallUnits("mm", "km²", "min"), clock=(0, 5, 10, 15))
    assert receipt.time_edges_seconds == (0, 300, 600, 900)
    payload = receipt.design_stm(title="PMP test", calculation_increments=2000, model_subarea_order=("A", "B"))
    model = parse_design_stm(payload).model
    assert model.start_increment == 0
    assert len(model.percentages) == 3
    assert model.calculation_increments == 2000
    assert model.subarea_ids == ("area_1", "area_2")
    assert model.depths_mm == (Decimal(4), Decimal(8))
    assert abs(Fraction(model.timestep_hours) * 3600 * 2000 - 300 * 2000) <= Fraction(1, 1_000_000)
    assert abs(Fraction(float(model.timestep_hours)) * 3600 * 2000 - 300 * 2000) <= Fraction(1, 1_000_000)
    weights = tuple(map(Fraction, model.percentages))
    restored = tuple(tuple(Fraction(total) * weight / sum(weights) for weight in weights) for total in model.depths_mm)
    assert restored == (_DEPTHS_MM[1], _DEPTHS_MM[0])
    volume = sum(
        increment / 1000 * area
        for series, area in zip(restored, (3_000_000, 2_000_000), strict=True)
        for increment in series
    )
    assert volume == receipt.gross_volume_m3 == 28_000


@pytest.mark.parametrize(
    ("units", "reason"),
    [
        (None, "explicit depth, area and clock units"),
        (GrossRainfallUnits("", "ha", "second"), "interval depth unit"),
        (GrossRainfallUnits("mm/h", "km2", "s"), "interval depth unit"),
        (GrossRainfallUnits("mm", "", "s"), "physical area unit"),
        (GrossRainfallUnits("mm", "m", "s"), "physical area unit"),
        (GrossRainfallUnits("mm", "ha", ""), "elapsed clock unit"),
        (GrossRainfallUnits("mm", "ha", "mm"), "elapsed clock unit"),
    ],
)
def test_declared_units_must_be_present_and_compatible(units: GrossRainfallUnits | None, reason: str) -> None:
    with pytest.raises(RainfallExportError, match=reason):
        _prepare(units=units)


def test_reject_unsupported_domain_values_and_clocks() -> None:
    with pytest.raises(RainfallExportError, match="explicitly selected gross"):
        _prepare(kind="excess")
    with pytest.raises(RainfallExportError, match="positive physical area per column"):
        _prepare(areas=(Decimal(0), Decimal(1)))
    with pytest.raises(RainfallExportError, match="positive physical area per column"):
        _prepare(areas=(Decimal(1),))
    with pytest.raises(RainfallExportError, match="integer seconds"):
        _prepare(units=GrossRainfallUnits("mm", "ha", "h"), clock=(0, Decimal("0.083333333333333")))
    with pytest.raises(RainfallExportError, match="Nonuniform"):
        _prepare(clock=(0, 450, 900, 1200))
    with pytest.raises(RainfallExportError, match="nonnegative"):
        _prepare(depths=((Decimal(-1), Decimal(0), Decimal(2)), _DEPTHS_MM[1]))


def test_stm_refuses_unrepresentable_patterns_order_and_horizon() -> None:
    receipt = _prepare(depths=(_DEPTHS_MM[0], (Decimal(2), Decimal(1), Decimal(1))))
    with pytest.raises(RainfallExportError, match="common proportional"):
        receipt.design_stm(title="PMP test", calculation_increments=5, model_subarea_order=_COLUMNS)
    with pytest.raises(RainfallExportError, match="each prepared column"):
        receipt.design_stm(title="PMP test", calculation_increments=5, model_subarea_order=("A", "A"))
    with pytest.raises(RainfallExportError, match="horizon"):
        receipt.design_stm(title="PMP test", calculation_increments=2, model_subarea_order=_COLUMNS)
    # This step individually fits the precision bound. Repetition need not.
    sizable_tick = 9_999_999
    long_grid = _prepare(clock=tuple(sizable_tick * index for index in range(4)))
    with pytest.raises(RainfallExportError, match="one microsecond over the calculation horizon"):
        long_grid.design_stm(title="PMP test", calculation_increments=2000, model_subarea_order=_COLUMNS)
