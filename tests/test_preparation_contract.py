"""Explicit arithmetic selection without changing the historical MC wire contract."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from pyrorb.arr_patterns import read_pattern_file
from pyrorb.monte_carlo_bridge import prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import (
    EffectiveMCEvent,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    encode_jsonl_line,
    materialise_arr_sample,
    preparation_model_sha256,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.preparation_profile import (
    DECIMAL_PREPARATION,
    FLOAT64_PREPARATION,
    PreparationProfile,
    PreparationProfileError,
    parse_preparation_profile,
    preparation_provenance,
)
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).parents[1] / "examples"


def _event(profile: PreparationProfile = DECIMAL_PREPARATION) -> tuple[RunModel, EffectiveMCEvent]:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    event = materialise_arr_sample(
        model=model,
        pattern_set=read_pattern_file(EXAMPLES / "arr-design-synthetic-patterns.csv", kind="point"),
        pattern_source_order=1,
        sample_id="control-1",
        scenario_id="control",
        stratum_id="h1",
        stratum_mass=Decimal(1),
        stratum_size=1,
        rainfall_aep_percent=Decimal(2),
        gross_depth_mm=Decimal(20),
        bom_source_sha256=hashlib.sha256(b"authored-draw").hexdigest(),
        arf_region="South-West Western Australia",
        storm_initial_loss_mm=Decimal(6),
        preburst_depth_mm=Decimal(0),
        preburst_policy="none",
        dry_tail_min=120,
        preparation_profile=profile,
    )
    return model, event


def _header(model: RunModel) -> MCRequestHeader:
    return MCRequestHeader(
        hashlib.sha256(b"authored-plan").hexdigest(),
        "authored-analytic/1",
        (),
        (MCPopulation("control", 60, Decimal(1), Decimal(0), Decimal(0)),),
        1,
        preparation_model_sha256(model),
    )


def test_historical_wire_and_digests_remain_implicit_decimal(tmp_path: Path) -> None:
    model, event = _event()
    _, explicit = _event(DECIMAL_PREPARATION)
    header = _header(model)
    explicit_header = replace(header, preparation_profile=DECIMAL_PREPARATION)
    assert event.preparation_profile == header.preparation_profile == DECIMAL_PREPARATION
    assert header.to_dict()["schema_version"] == 3
    assert "preparation_profile" not in header.to_dict()
    assert "preparation_profile" not in event.to_dict()
    assert encode_jsonl_line(header.to_dict()) == encode_jsonl_line(explicit_header.to_dict())
    assert event.digest() == explicit.digest()
    assert event.computation_digest() == explicit.computation_digest()
    path = tmp_path / "request.jsonl"
    write_effective_request(path, header, (event,))
    raw = path.read_bytes()
    assert raw == encode_jsonl_line(header.to_dict()) + encode_jsonl_line(event.to_dict())
    assert validate_effective_request(path) == (header, hashlib.sha256(raw).hexdigest())


@pytest.mark.parametrize("profile", [None, "decimal-28/2", "float64/2", ""])
def test_unknown_profile_refuses_without_fallback(profile: object) -> None:
    with pytest.raises(PreparationProfileError, match="Unknown rainfall preparation"):
        parse_preparation_profile(profile)
    with pytest.raises(MCInputError, match="Unknown rainfall preparation"):
        _event(cast("PreparationProfile", profile))


def test_recognised_candidate_is_not_admitted(tmp_path: Path) -> None:
    model, event = _event()
    assert parse_preparation_profile(FLOAT64_PREPARATION) == FLOAT64_PREPARATION
    assert preparation_provenance(FLOAT64_PREPARATION)["numerical_intent"] == "independent_engineering_candidate"
    with pytest.raises(MCInputError, match="recognised but not admitted"):
        replace(_header(model), preparation_profile=FLOAT64_PREPARATION)
    with pytest.raises(MCInputError, match="recognised but not admitted"):
        replace(event, preparation_profile=FLOAT64_PREPARATION)
    with pytest.raises(MCInputError, match="recognised but not admitted"):
        _event(FLOAT64_PREPARATION)
    request = tmp_path / "must-not-exist.jsonl"
    missing = tmp_path / "missing"
    with pytest.raises(MCInputError, match="recognised but not admitted"):
        prepare_saved_sample_plan(
            missing,
            missing,
            missing,
            request,
            ifd_path=missing,
            patterns_path=missing,
            arf_region="South-West Western Australia",
            dry_tail_min=120,
            preparation_profile=FLOAT64_PREPARATION,
        )
    assert not request.exists()


@pytest.mark.parametrize("extra", [{"schema_version": 4}, {"preparation_profile": "float64/1"}])
def test_unadmitted_wire_format_refuses(tmp_path: Path, extra: dict[str, object]) -> None:
    model, event = _event()
    path = tmp_path / "unadmitted.jsonl"
    header = _header(model).to_dict()
    header.update(extra)
    path.write_bytes(encode_jsonl_line(header) + encode_jsonl_line(event.to_dict()))
    with pytest.raises(MCInputError):
        validate_effective_request(path)
