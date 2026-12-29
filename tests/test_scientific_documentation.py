"""Check parameter and return documentation on selected import-safe calculations."""

from collections.abc import Callable
from importlib import import_module
from typing import TypedDict

import pytest


class Validation(TypedDict):
    errors: list[tuple[str, str]]


# numpydoc 1.11 has no type stubs. Only consume the validation error pairs.
validate: Callable[[str], Validation] = import_module("numpydoc.validate").validate

CHECKS = {"PR01", "PR02", "PR03", "RT03"}


@pytest.mark.parametrize(
    "name",
    [
        "pyrorb.arr_losses.calculate_burst_only_excess",
        "pyrorb.arr_storm.storm_from_bom",
        "pyrorb.calibration.grid",
        "pyrorb.calibration.physical_volume_m3",
        "pyrorb.reach_routing.storage_volume",
        "pyrorb.single_storm.rainfall_excess",
    ],
)
def test_calculation_docstring(name: str) -> None:
    errors = validate(name)["errors"]
    assert not [item for item in errors if item[0] in CHECKS]
