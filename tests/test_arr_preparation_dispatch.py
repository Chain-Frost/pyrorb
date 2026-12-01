"""Shared authoritative ARF dispatch and the prospective typed preparation result."""

from __future__ import annotations

from decimal import Context, Decimal, localcontext

import pytest

from pyrorb.arr_arf import PreparedARR2019ARF, arr2019_arf_branch, published_coefficients
from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_float64 import Float64Pattern
from pyrorb.arr_preparation import PreparedFloat64ARF, computed_decimal, prepare_float64_result

REGION = "South-West Western Australia"


@pytest.mark.parametrize(
    ("area", "duration", "branch"),
    [
        ("1", 60, "unity"),
        ("10", 720, "short"),
        ("10", 721, "interpolate"),
        ("10", 1440, "long"),
        ("9.99", 1440, "long"),
    ],
)
def test_shared_branch_and_independent_factor(area: str, duration: int, branch: str) -> None:
    original_area = Decimal(area)
    coefficients = published_coefficients(REGION)
    assert arr2019_arf_branch(original_area, duration) == branch
    candidate = PreparedFloat64ARF(original_area, duration, coefficients)
    reference = PreparedARR2019ARF(original_area, duration, coefficients, Context(prec=80))
    for aep in (Decimal(1), Decimal(2), Decimal(50)):
        assert abs(Decimal(candidate.calculate(aep)) - reference.calculate(aep).factor) <= Decimal("1e-11")


@pytest.mark.parametrize(
    ("area", "duration", "aep"),
    [
        ("1000.00000000000000001", 720, "2"),
        ("10", 29, "2"),
        ("10", 60, "0.99999999999999999999"),
        ("10", 60, "50.00000000000000000001"),
    ],
)
def test_exact_domain_refusal_precedes_float_conversion(area: str, duration: int, aep: str) -> None:
    with pytest.raises(ARRFormatError):
        PreparedFloat64ARF(Decimal(area), duration, published_coefficients(REGION)).calculate(Decimal(aep))


def test_typed_gross_result_keeps_original_source_tokens() -> None:
    depth = Decimal("0.005")
    tokens = (Decimal("10.00"), Decimal("90.00"))
    result = prepare_float64_result(Float64Pattern.from_admitted(tokens), depth, 1.0)
    assert result.preparation_profile == "float64/1"
    assert result.total_mm == 0.005000000000000001
    assert computed_decimal(result.total_mm) != depth
    assert tuple(str(value) for value in tokens) == ("10.00", "90.00")
    assert result.preburst_increments_mm == ()
    with localcontext(Context(prec=5)):
        assert float(computed_decimal(result.total_mm)) == result.total_mm
