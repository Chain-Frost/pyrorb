"""Shared decoder contracts across design, sampling and bounded result inspection."""

import pytest

from pyrorb._json import decode_json
from pyrorb.arr_design_batch import DesignConfigError
from pyrorb.arr_result_summary import ResultSummaryError
from pyrorb.monte_carlo_effective import MCInputError
from pyrorb.monte_carlo_plan import SamplePlanError


@pytest.mark.parametrize("error", [DesignConfigError, ResultSummaryError, SamplePlanError, MCInputError])
@pytest.mark.parametrize("text", ['{"nested":[{"a":1,"a":2}]}', "[NaN]", "[Infinity]", "[-Infinity]"])
def test_strict_json(text: str, error: type[ValueError]) -> None:
    with pytest.raises(error) as caught:
        decode_json(text, error)
    assert type(caught.value) is error


def test_bounded_message() -> None:
    with pytest.raises(ValueError, match=r"^Duplicate result JSON key$"):
        decode_json('{"secret":1,"secret":2}', ValueError, "Duplicate result JSON key")
