"""Full-factor reuse is confined to one explicitly declared ARR cell."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from decimal import Decimal, Inexact
from pathlib import Path

import pytest

from pyrorb.arr_arf import ARFResult, PreparedARR2019ARF
from pyrorb.arr_patterns import read_pattern_file
from pyrorb.monte_carlo_effective import (
    MC_ARR_DECIMAL_CONTEXT,
    EffectiveMCEvent,
    FixedARRCell,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    PreparedARRMaterialiser,
    preparation_model_sha256,
    write_effective_request,
)
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).parents[1] / "examples"


def _materialiser(cell: FixedARRCell | None = None) -> PreparedARRMaterialiser:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    return PreparedARRMaterialiser(
        model=model,
        pattern_set=read_pattern_file(EXAMPLES / "arr-design-synthetic-patterns.csv", kind="point"),
        bom_source_sha256=hashlib.sha256(b"authored-draw").hexdigest(),
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="none",
        fixed_cell=cell,
    )


def _draw(
    materialiser: PreparedARRMaterialiser,
    ordinal: int,
    aep: Decimal = Decimal(2),
    *,
    depth: Decimal = Decimal(20),
) -> EffectiveMCEvent:
    return materialiser.materialise(
        pattern_source_order=ordinal,
        sample_id=f"control-{ordinal}",
        scenario_id="control",
        stratum_id="h1",
        stratum_mass=Decimal(1),
        stratum_size=2,
        rainfall_aep_percent=aep,
        gross_depth_mm=depth,
        storm_initial_loss_mm=Decimal(6),
    )


def _header(materialiser: PreparedARRMaterialiser) -> MCRequestHeader:
    return MCRequestHeader(
        hashlib.sha256(b"authored-plan").hexdigest(),
        "authored-analytic/1",
        (),
        (MCPopulation("control", 60, Decimal(1), Decimal(0), Decimal(0)),),
        2,
        preparation_model_sha256(materialiser.model),
    )


def test_fixed_cell_reuses_one_factor_with_exact_request_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reference = _materialiser()
    candidate = replace(reference, fixed_cell=FixedARRCell(60, Decimal(2)))
    calculate = PreparedARR2019ARF.calculate
    calls: list[Decimal] = []

    def tracked(self: PreparedARR2019ARF, aep_percent: Decimal) -> ARFResult:
        calls.append(aep_percent)
        return calculate(self, aep_percent)

    monkeypatch.setattr(PreparedARR2019ARF, "calculate", tracked)
    baseline_path = tmp_path / "baseline.jsonl"
    candidate_path = tmp_path / "candidate.jsonl"
    write_effective_request(baseline_path, _header(reference), (_draw(reference, ordinal) for ordinal in (1, 2)))
    assert calls == [Decimal(2), Decimal(2)]
    calls.clear()
    write_effective_request(candidate_path, _header(candidate), (_draw(candidate, ordinal) for ordinal in (1, 2)))
    assert calls == [Decimal(2)]
    assert candidate_path.read_bytes() == baseline_path.read_bytes()
    # Replacing a bound materialiser constructs a fresh context/cache.
    _draw(replace(candidate), 1)
    assert calls == [Decimal(2), Decimal(2)]


@pytest.mark.parametrize(("ordinal", "aep"), [(2, Decimal("2.0")), (2, Decimal(3)), (11, Decimal(2))])
def test_fixed_cell_refuses_changed_draw_after_first_event(ordinal: int, aep: Decimal) -> None:
    candidate = _materialiser(FixedARRCell(60, Decimal(2)))
    first = _draw(candidate, 1)
    with pytest.raises(MCInputError, match="declared fixed ARR cell"):
        _draw(candidate, ordinal, aep)
    assert _draw(candidate, 1).digest() == first.digest()


def test_fixed_cell_context_change_refuses_before_cache_mutation() -> None:
    candidate = _materialiser(FixedARRCell(60, Decimal(2)))
    original_precision = MC_ARR_DECIMAL_CONTEXT.prec
    try:
        MC_ARR_DECIMAL_CONTEXT.prec = original_precision + 1
        with pytest.raises(MCInputError, match="arithmetic context changed"):
            _draw(candidate, 2)
    finally:
        MC_ARR_DECIMAL_CONTEXT.prec = original_precision
    assert _draw(candidate, 2).digest() == _draw(_materialiser(), 2).digest()


@pytest.mark.parametrize("sticky", [False, True])
def test_fixed_cell_context_traps_are_bound_but_sticky_flags_are_not(sticky: bool) -> None:
    candidate = _materialiser(FixedARRCell(60, Decimal(2)))
    context = MC_ARR_DECIMAL_CONTEXT
    original_trap = context.traps[Inexact]
    original_flag = context.flags[Inexact]
    try:
        context.flags[Inexact] = sticky
        first = _draw(candidate, 1)
        context.traps[Inexact] = not original_trap
        with pytest.raises(MCInputError, match="arithmetic context changed"):
            _draw(candidate, 2)
        context.traps[Inexact] = original_trap
        context.flags[Inexact] = not sticky
        assert _draw(candidate, 1).digest() == first.digest()
        assert context.flags[Inexact] is not sticky
    finally:
        context.traps[Inexact] = original_trap
        context.flags[Inexact] = original_flag


def test_fixed_cell_preserves_source_and_depth_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    candidate = _materialiser(FixedARRCell(60, Decimal(2)))
    calculate = PreparedARR2019ARF.calculate
    calls: list[Decimal] = []

    def tracked(self: PreparedARR2019ARF, aep_percent: Decimal) -> ARFResult:
        calls.append(aep_percent)
        return calculate(self, aep_percent)

    monkeypatch.setattr(PreparedARR2019ARF, "calculate", tracked)
    with pytest.raises(MCInputError, match="gross depth"):
        _draw(candidate, 1, depth=Decimal(-1))
    assert not calls
    _draw(candidate, 1)
    with pytest.raises(MCInputError, match="source ordinal"):
        _draw(candidate, 0)
    with pytest.raises(MCInputError, match="gross depth"):
        _draw(candidate, 2, depth=Decimal("NaN"))
    assert calls == [Decimal(2)]


def test_late_fixed_cell_refusal_cleans_new_file_but_never_clobbers(tmp_path: Path) -> None:
    candidate = _materialiser(FixedARRCell(60, Decimal(2)))
    request = tmp_path / "effective.jsonl"
    with pytest.raises(MCInputError, match="declared fixed ARR cell"):
        write_effective_request(
            request,
            _header(candidate),
            (_draw(candidate, ordinal, Decimal(ordinal + 1)) for ordinal in (1, 2)),
        )
    assert not request.exists()
    request.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        write_effective_request(request, _header(candidate), ())
    assert request.read_bytes() == b"existing"
