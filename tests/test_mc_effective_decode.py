"""Exact controls for bounded record-local effective-event validation reuse."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Context, Decimal, Inexact, Rounded, localcontext
from pathlib import Path
from typing import Literal, cast

import pytest

from pyrorb.arr_design_batch import PreburstProfile
from pyrorb.monte_carlo_effective import (
    EffectiveMCEvent,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCPreburstCell,
    MCRequestHeader,
    encode_jsonl_line,
    iter_effective_events,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.project_batch import ProjectEvent
from pyrorb.rorbwin_preburst import select_rorbwin_preburst_pattern

_WEIGHTS = ("0", "-0.00", "10", "10.00", "20", "20", "0E-2", "40")
_GROSS = Decimal(99999999999999999999999999999)
_ARF = Decimal("0.9999999999999999999999999999")


def _record(
    tokens: tuple[str, ...] = _WEIGHTS,
    *,
    sample_id: str = "sample-1",
    count: int = 1,
    gross: Decimal = _GROSS,
    arf: Decimal = _ARF,
    cell: MCPreburstCell | None = None,
) -> EffectiveMCEvent:
    # Independent scalar operation order; no production validation/cache helper.
    weights = tuple(Decimal(token) for token in tokens)
    duration = len(tokens) * 60
    with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
        total = sum(((gross * weight / 100) * arf for weight in weights), Decimal(0))
        depth, prepared = Decimal(0), weights
        if cell is not None:
            depth, prepared, total = cell.prepare(duration, total, weights)
    bins = len(prepared) - len(tokens)
    percentages = [str(value) for value in prepared[:bins]]
    percentages.extend(tokens)
    storm: dict[str, object] = {
        "percentages": percentages,
        "depths_mm": [str(total)] * 11,
        "timestep_hours": "1",
        "calculation_increments": len(prepared) + 2,
    }
    if bins:
        storm.update(preburst_bins=bins, pattern_basis="combined_preburst_percent")
    with localcontext(Context(prec=60, rounding=ROUND_HALF_EVEN)):
        probability = Decimal(1) / count
    return EffectiveMCEvent(
        sample_id=sample_id,
        scenario_id="base",
        duration_min=duration,
        stratum_id="h1",
        stratum_mass=Decimal(1),
        stratum_size=count,
        probability_weight=probability,
        original_tp_id="0001",
        original_tp_order=1,
        rainfall_aep_percent=Decimal(2),
        gross_depth_mm=gross,
        arf_factor=arf,
        storm_initial_loss_mm=Decimal(6),
        preburst_depth_mm=depth,
        loss_policy="complete_storm" if cell is not None else "none",
        event=ProjectEvent(sample_id, storm=storm, losses={"initial_loss_mm": "6", "continuing": "0.1"}),
        tp_source_kind="point",
        tp_aep_band="rare",
        tp_region="SyntheticPoint",
        preburst_cell=cell,
    )


@pytest.mark.parametrize("rounding", [ROUND_DOWN, ROUND_UP, ROUND_HALF_EVEN])
@pytest.mark.parametrize("precision", [3, 17, 60])
@pytest.mark.parametrize("prior_flags", [False, True])
def test_repeated_tokens_preserve_scalar_decimal_order_and_context(
    rounding: Literal["ROUND_DOWN", "ROUND_UP", "ROUND_HALF_EVEN"], precision: int, prior_flags: bool
) -> None:
    with localcontext() as context:
        context.prec = precision
        context.rounding = rounding
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        # Decimal flags are sticky and localcontext() inherits them.
        context.clear_flags()
        context.flags[Inexact] = prior_flags
        context.flags[Rounded] = prior_flags
        flags_before = context.flags.copy()
        record = _record()
        assert record.event.storm is not None
        assert record.event.storm["percentages"] == list(_WEIGHTS)
        # At Decimal-28, direct gross*ARF produces a DIFFERENT depth.
        assert record.event.storm["depths_mm"] == ["1.000000000000000000000000000E+29"] * 11
        assert record.digest() == hashlib.sha256(encode_jsonl_line(record.to_dict())).hexdigest()
        assert context.flags == flags_before


@pytest.mark.parametrize("ratio_basis", [False, True])
def test_long_complete_storm_retains_prefix_and_burst_tokens(ratio_basis: bool) -> None:
    cell = MCPreburstCell(
        "a" * 64,
        Decimal(1),
        50,
        Decimal(7),
        Decimal("0.25"),
        ratio_basis,
        PreburstProfile("wet-gap", 60, (Decimal(100), Decimal(0))),
    )
    record = _record(gross=Decimal("12.34567890123456789012345678"), arf=Decimal("0.91"), cell=cell)
    assert record.event.storm is not None
    assert record.event.storm["preburst_bins"] == 2
    assert record.preburst_depth_mm > 0
    tokens = cast("list[str]", record.event.storm["percentages"])
    assert tokens[2:] == list(_WEIGHTS)
    with pytest.raises(MCInputError, match="prefix length differs"):
        replace(record, event=replace(record.event, storm={**record.event.storm, "preburst_bins": 1}))
    with pytest.raises(MCInputError, match="Prepared preburst differs"):
        replace(record, preburst_depth_mm=Decimal(99))


def test_rorbwin_effective_record_uses_its_burst_grid() -> None:
    cell = MCPreburstCell(
        "a" * 64,
        Decimal(1),
        50,
        Decimal("5.4"),
        Decimal("0.054"),
        True,
        None,
        select_rorbwin_preburst_pattern(2160, Decimal("75.1"), "inland"),
    )
    record = _record(("0",) * 35 + ("100",), gross=Decimal(100), arf=Decimal(1), cell=cell)
    assert record.event.storm is not None
    assert record.event.storm["preburst_bins"] == 18
    source_weights = ("0.19", "0.37", "0.54", "0.12", "0.20", "0.27", "0.34", "0.34", "0.33")
    prefix = [value for value in source_weights for _ in range(2)]
    assert record.event.storm["percentages"] == [*prefix, *(["0"] * 35), "100"]
    assert record.event.losses == {"initial_loss_mm": "6", "continuing": "0.1"}


@pytest.mark.parametrize(
    ("field", "values", "message"),
    [
        ("percentages", [*_WEIGHTS[:-1], "NaN"], "pattern percentage must be finite"),
        ("percentages", [*_WEIGHTS[:-1], 40], "pattern percentage must be an exact decimal string"),
        ("percentages", [*_WEIGHTS[:-1], "39"], "must total exactly 100"),
        ("percentages", [*_WEIGHTS[:-2], "invalid", "invalid"], "Invalid pattern percentage decimal"),
        ("depths_mm", ["0", "invalid", "0"], "gross rainfall multiplied by ARF exactly once"),
        ("depths_mm", ["invalid", "0", "invalid"], "Invalid areal rainfall decimal"),
    ],
)
def test_repeated_tokens_do_not_mask_first_refusal(field: str, values: list[object], message: str) -> None:
    record = _record()
    assert record.event.storm is not None
    with pytest.raises(MCInputError, match=message):
        replace(record, event=replace(record.event, storm={**record.event.storm, field: values}))


class _ControlText(str):
    __slots__ = ()

    def __iter__(self) -> Iterator[str]:
        # Keep the historical scalar iteration behaviour for unusual public API inputs.
        return iter(("\x01",))


def test_plain_text_and_subclass_control_character_validation() -> None:
    record = _record()
    with pytest.raises(MCInputError, match="scenario_id cannot contain control characters"):
        replace(record, scenario_id="base\x1fcase")
    with pytest.raises(MCInputError, match="scenario_id cannot contain control characters"):
        replace(record, scenario_id=_ControlText("base"))
    with pytest.raises(MCInputError, match="original TP source identifier"):
        replace(record, original_tp_id=_ControlText("0001"))
    assert replace(record, scenario_id="région:中").scenario_id == "région:中"


def test_stream_reuse_never_aliases_event_lists_or_skips_late_validation(tmp_path: Path) -> None:
    records = (_record(count=2), _record(sample_id="sample-2", count=2))
    header = MCRequestHeader(
        plan_sha256="a" * 64,
        policy_id="authored_control_v1",
        source_files=(),
        populations=(MCPopulation("base", 480, Decimal(1)),),
        event_count=2,
        preparation_model_sha256="b" * 64,
        strata=(MCAllocation("base", 480, "h1", Decimal(1), 2),),
    )
    request = tmp_path / "request.jsonl"
    write_effective_request(request, header, records)
    original = request.read_bytes()
    assert validate_effective_request(request) == (header, hashlib.sha256(original).hexdigest())
    with closing(iter_effective_events(request)) as events:
        first = next(events)
        assert first.event.storm is not None
        cast("list[str]", first.event.storm["percentages"])[0] = "malformed"
        second = next(events)
        assert second.to_dict() == records[1].to_dict()
        assert not tuple(events)
    assert request.read_bytes() == original
    lines = original.splitlines(keepends=True)
    request.write_bytes(lines[0] + lines[1] + lines[1])
    with pytest.raises(MCInputError, match="Duplicate sample ID"):
        validate_effective_request(request)
    request.write_bytes(lines[0] + lines[1])
    with pytest.raises(MCInputError, match="event count"):
        validate_effective_request(request)


@pytest.mark.parametrize("tokens", [("50", "50.00"), ("1", "2", "3", "4", "5", "6", "7", "72"), _WEIGHTS])
def test_short_distinct_and_repeated_patterns_with_zero_depth(tokens: tuple[str, ...]) -> None:
    record = _record(tokens, gross=Decimal("-0.00"))
    assert record.event.storm is not None
    assert record.event.storm["percentages"] == list(tokens)
    depths = cast("list[str]", record.event.storm["depths_mm"])
    assert all(Decimal(value) == 0 for value in depths)


class _ReversedPattern(list[str]):
    def __iter__(self) -> Iterator[str]:
        return reversed(self)


def test_direct_list_subclass_retains_original_iteration_order() -> None:
    record = _record()
    assert record.event.storm is not None
    # This is not a plain JSON list; the scalar path must consume its iterator.
    values = _ReversedPattern(reversed(_WEIGHTS))
    changed = replace(record, event=replace(record.event, storm={**record.event.storm, "percentages": values}))
    assert changed.digest() == record.digest()
