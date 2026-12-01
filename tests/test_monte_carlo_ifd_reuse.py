"""Exact-contract controls for plan-local prepared IFD source anchors (#265)."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, Inexact, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

import pytest

import pyrorb.monte_carlo_plan as sampler
from pyrorb.monte_carlo_plan import (
    SamplePlan,
    SamplePlanError,
    interpolate_ifd_depth,
    iter_plan_samples,
    iter_validated_samples,
    read_sample_plan,
    write_sample_plan,
)


def _spec() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy": {"id": "monte-carlo-statistics", "version": "1", "status": "reviewed"},
        "scenario_id": "ifd-control",
        "duration_min": 60,
        "sources": {"ifd": "a" * 64, "temporal_patterns": "b" * 64},
        "rng": {"algorithm": "hmac-sha256-53-v1", "derivation": "canonical-json-domain-separated-v1", "root_seed": 7},
        "within_stratum": "uniform_aep_mass_v1",
        "strata": [
            {"id": "first", "aep_lower": "0.1", "aep_upper": "0.2", "probability_mass": "0.1", "count": 8},
            {"id": "second", "aep_lower": "0.2", "aep_upper": "0.5", "probability_mass": "0.3", "count": 8},
        ],
        "ifd": {
            "source_id": "source labels",
            "interpolation": "z_linear_depth_v1",
            "points": [
                {"aep": "0.10", "depth_mm": "100.00"},
                {"aep": "0.20", "depth_mm": "80.000"},
                {"aep": "0.50", "depth_mm": "0.00"},
            ],
        },
        "tp_bins": [
            {
                "id": "control",
                "aep_lower": "0.1",
                "aep_upper": "0.5",
                "choices": [{"event_id": "0001", "source_order": 1, "probability": "1"}],
            }
        ],
        "loss": {"mode": "fixed_storm_il", "storm_il_mm": "2"},
        "fixed_parameters": [{"name": "kc", "value": "1", "unit": "model"}],
        "arf_policy": "catchment-wide-once-after-sampling-by-event-owner",
        "preburst_policy": "storm-IL-before-one-time-preburst-adjustment-by-event-owner",
        "joint_policy": "conditional-tp-on-aep__independent-storm-il-v1",
    }


def test_prepared_coordinates_are_only_calculated_at_admission_and_for_actual_draws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = sampler._normal_z  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001 - count the numerical calls
    calls: list[Decimal] = []

    def observed(p: Decimal) -> Decimal:
        calls.append(p)
        return original(p)

    monkeypatch.setattr(sampler, "_normal_z", observed)
    plan = SamplePlan.create(_spec())
    assert calls == [Decimal("0.1"), Decimal("0.2"), Decimal("0.5")]
    assert plan.prepared_ifd is not None
    assert len(plan.prepared_ifd.brackets) == 2
    calls.clear()
    assert str(interpolate_ifd_depth(plan, Decimal("0.2"))) == "80.000"
    assert not calls
    samples = list(iter_plan_samples(plan))
    assert calls == [sample.aep_fraction for sample in samples]
    assert len({sample.sample_id for sample in samples}) == 16
    calls.clear()
    assert list(iter_validated_samples(plan, reversed(samples))) == list(reversed(samples))
    assert calls == [sample.aep_fraction for sample in reversed(samples)]


@pytest.mark.parametrize("initial_inexact", [False, True])
@pytest.mark.parametrize("initial_invalid", [False, True])
def test_prepared_and_scalar_exact_bytes_and_context(
    tmp_path: Path, initial_inexact: bool, initial_invalid: bool
) -> None:
    plan = SamplePlan.create(_spec())
    # Dataclass replacement and direct construction do not inherit derived state.
    scalar = replace(plan)
    assert scalar.prepared_ifd is None
    assert scalar == plan
    with localcontext() as ctx:
        ctx.prec = 5
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = True
        ctx.clear_flags()
        ctx.flags[Inexact] = initial_inexact
        ctx.flags[InvalidOperation] = initial_invalid
        # Compare signal values, not the platform-dependent SignalDict equality.
        flags = dict(ctx.flags)
        for p in ("0.10", "0.11", "0.11", "0.199999999999", "0.20", "0.42", "0.50"):
            expected = interpolate_ifd_depth(scalar, Decimal(p))
            assert interpolate_ifd_depth(plan, Decimal(p)).as_tuple() == expected.as_tuple()
        assert dict(ctx.flags) == flags
        candidate_paths = write_sample_plan(tmp_path / "prepared", plan)
        scalar_paths = write_sample_plan(tmp_path / "scalar", scalar)
        assert [path.read_bytes() for path in candidate_paths] == [path.read_bytes() for path in scalar_paths]
    assert read_sample_plan(candidate_paths[0]).prepared_ifd == plan.prepared_ifd
    with pytest.raises(SamplePlanError, match="already exists"):
        write_sample_plan(tmp_path / "prepared", plan)


def test_changed_source_duration_and_detached_spec_do_not_reuse_anchors() -> None:
    plan = SamplePlan.create(_spec())
    changed = plan.spec()
    # Use a separately authored configuration; plan.spec() is detached from its identity.
    spec = _spec()
    spec["sources"]["ifd"] = "c" * 64
    spec["duration_min"] = 120
    spec["ifd"]["points"][1]["depth_mm"] = "90.0"
    changed.clear()
    other = SamplePlan.create(spec)
    assert plan.prepared_ifd is not other.prepared_ifd
    assert plan.plan_id != other.plan_id
    assert str(interpolate_ifd_depth(plan, Decimal("0.2"))) == "80.000"
    assert str(interpolate_ifd_depth(other, Decimal("0.2"))) == "90.0"
    assert next(iter_plan_samples(plan)).sample_id != next(iter_plan_samples(other)).sample_id


def test_degenerate_coordinate_bracket_refusal_is_not_eager_or_cached() -> None:
    spec = _spec()
    spec["ifd"]["points"].insert(2, {"aep": "0.20000000000000000002", "depth_mm": "79.0"})
    plan = SamplePlan.create(spec)
    scalar = replace(plan)
    assert str(interpolate_ifd_depth(plan, Decimal("0.20"))) == "80.000"
    for candidate in (plan, scalar):
        with pytest.raises(InvalidOperation):
            interpolate_ifd_depth(candidate, Decimal("0.20000000000000000001"))
        with pytest.raises(SamplePlanError, match="no extrapolation"):
            interpolate_ifd_depth(candidate, Decimal("0.51"))
        assert str(interpolate_ifd_depth(candidate, Decimal("0.20000000000000000002"))) == "79.0"


def test_warmed_validation_still_refuses_identity_depth_duplicate_and_incomplete() -> None:
    plan = SamplePlan.create(_spec())
    rows = list(iter_plan_samples(plan))
    last = rows[-1]
    failures = (
        (replace(last, sample_id="wrong", gross_ifd_depth_mm=Decimal(0)), "provenance, identity"),
        (replace(last, gross_ifd_depth_mm=Decimal(0)), "source-interpolated depth changed"),
        (rows[0], "Duplicate or out-of-allocation"),
    )
    for invalid, message in failures:
        stream = iter_validated_samples(plan, (*rows[:-1], invalid))
        assert [next(stream) for _ in rows[:-1]] == rows[:-1]
        with pytest.raises(SamplePlanError, match=message):
            next(stream)
    with pytest.raises(SamplePlanError, match="Incomplete sample ledger"):
        list(iter_validated_samples(plan, rows[:-1]))
    assert list(iter_validated_samples(plan, rows)) == rows


def test_malformed_direct_plan_preserves_scalar_admission_and_failure_order() -> None:
    plan = SamplePlan.create(_spec())
    spec = _spec()
    spec["ifd"]["points"][-1]["depth_mm"] = "not a decimal"
    with pytest.raises(SamplePlanError, match=r"ifd\.depth_mm must be a valid decimal"):
        SamplePlan.create(spec)
    direct = SamplePlan(json.dumps(spec), plan.population_id, plan.plan_id)
    with pytest.raises(SamplePlanError, match="IFD depth must be a valid decimal"):
        interpolate_ifd_depth(direct, Decimal("0.1"))
    assert str(interpolate_ifd_depth(plan, Decimal("0.1"))) == "100.00"


def test_full_128_anchor_table_is_bounded_and_matches_scalar() -> None:
    spec = _spec()
    spec["ifd"]["points"] = [
        {"aep": str(Decimal("0.100") + Decimal("0.004") * index), "depth_mm": str(128 - index)} for index in range(128)
    ]
    plan = SamplePlan.create(spec)
    assert plan.prepared_ifd is not None
    assert len(plan.prepared_ifd.anchors) == 128
    assert len(plan.prepared_ifd.brackets) == 127
    scalar = replace(plan)
    assert [row.to_dict() for row in iter_plan_samples(plan)] == [row.to_dict() for row in iter_plan_samples(scalar)]


def test_failed_draw_after_warmup_cleans_plan_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = SamplePlan.create(_spec())
    original = sampler._normal_z  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001 - inject a late numerical refusal
    calls = 0

    def refuse_second(p: Decimal) -> Decimal:
        nonlocal calls
        calls += 1
        if calls == 2:
            message = "Injected late interpolation refusal"
            raise SamplePlanError(message)
        return original(p)

    monkeypatch.setattr(sampler, "_normal_z", refuse_second)
    prefix = tmp_path / "late-refusal"
    with pytest.raises(SamplePlanError, match="Injected late interpolation refusal"):
        write_sample_plan(prefix, plan)
    assert calls == 2
    assert not prefix.with_suffix(".plan.json").exists()
    assert not prefix.with_suffix(".samples.jsonl").exists()
    paths = write_sample_plan(prefix, plan)
    before = [path.read_bytes() for path in paths]
    with pytest.raises(SamplePlanError, match="already exists"):
        write_sample_plan(prefix, plan)
    assert [path.read_bytes() for path in paths] == before
