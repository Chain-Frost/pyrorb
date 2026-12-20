"""Synthetic external FFA diagnostics for issue #434."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pyrorb.arr_design_batch import run_design_batch, write_design_outputs
from pyrorb.ffa_comparison import compare_design, compare_mc, read_annual_estimates
from pyrorb.monte_carlo_frequency import (
    CurvePopulation,
    FrequencyCurve,
    FrequencyScope,
    PeakRecord,
    StratumWeight,
    UnmodelledTails,
    build_frequency_curve,
)
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json

EXAMPLES = Path(__file__).parents[1] / "examples"
REFERENCE = EXAMPLES / "ffa-synthetic.csv"


def _curve(
    peak: float,
    *,
    site: str = "print_1",
    scenario: str = "baseline",
    policy: str = "monte-carlo-statistics",
    tail: float = 0,
) -> FrequencyCurve:
    scope = FrequencyScope("common-plan", policy, "1", scenario, 60, site)
    mass = 1 - tail
    plan = CurvePopulation(scope, (StratumWeight("bin", mass, 1),), UnmodelledTails(upper_rainfall_mass=tail))
    draw = PeakRecord(scope, "bin", "common-draw", mass, "valid", peak, "event", "input")
    return build_frequency_curve(plan, [draw])


def test_loss_cases_keep_separate_signed_results_and_uncertainty() -> None:
    cases = {"base": _curve(10), "high loss": _curve(4, scenario="higher_il")}
    a, b, missing, c, d, _ = compare_mc(REFERENCE, cases)
    assert [a.case_id, c.case_id] == list(cases)
    assert a.scope is not None
    assert c.scope is not None
    assert (a.scope.scenario_id, c.scope.scenario_id) == ("baseline", "higher_il")
    assert (a.reference.aep, b.reference.aep) == (0.01, 0.02)
    assert (a.reference.lower_m3_s, a.reference.upper_m3_s, a.reference.interval) == (6, 12, "90% pointwise credible")
    assert (a.difference_m3_s, a.difference_percent) == (2, 25)
    assert (c.difference_m3_s, c.difference_percent) == (-4, -50)
    assert d.difference_percent == -20
    assert missing.model_m3_s == 10
    assert missing.difference_m3_s is missing.difference_percent is None
    assert a.annual_applicability == "not_assessed"
    assert a.estimate is not None
    assert a.estimate.scientific_sampling_diagnostic is not None


def test_zero_reference_zero_flow_and_conditional_sensitivity(tmp_path: Path) -> None:
    ref = tmp_path / "zero.csv"
    ref.write_text(REFERENCE.read_text(encoding="utf-8").replace(",5,,,", ",0,,,"), encoding="utf-8")
    a, b, _ = compare_mc(ref, {"zero": _curve(0)})
    assert a.difference_percent == -100
    assert b.difference_m3_s == 0
    assert b.difference_percent is None
    cond = compare_mc(ref, {"cell": _curve(9, policy="conditional-fixed-preburst")})[0]
    assert cond.basis == "conditional_mc"
    assert cond.model_m3_s == 9
    assert cond.difference_m3_s is cond.difference_percent is None


def test_incomplete_mass_retains_only_bounds() -> None:
    row = compare_mc(REFERENCE, {"unresolved": _curve(8, tail=0.25)})[0]
    assert row.status == "incomplete"
    assert row.unresolved_mass == 0.25
    assert row.model_m3_s is row.difference_m3_s is row.difference_percent is None
    assert row.estimate is not None
    assert row.estimate.lower_bound_m3_s == 8
    assert row.estimate.upper_bound_m3_s is None


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("m3/s", "L/s"),
        ("annual_flood_aep_fraction", "nonexceedance"),
        ("0.01", "1"),
        ("0.02", "0.010"),
        ("0.02", "0"),
        (",5,,,", ",nan,,,"),
        (",5,,,", ",1e-999,,,"),
        (",6,12,", ",13,12,"),
        (",6,12,", ",6,,"),
        ("0.02,5", "0.02,-1"),
        ("0.02,5", "0.02,1e999"),
        ("peak", "stage"),
    ],
)
def test_invalid_reference(tmp_path: Path, old: str, new: str) -> None:
    ref = tmp_path / "invalid.csv"
    ref.write_text(REFERENCE.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match=r".+"):
        read_annual_estimates(ref)


def test_reject_mismatched_site_unknown_policy_and_empty_cases() -> None:
    with pytest.raises(ValueError, match="site"):
        compare_mc(REFERENCE, {"wrong site": _curve(8, site="wrong")})
    with pytest.raises(ValueError, match="policy"):
        compare_mc(REFERENCE, {"unqualified": _curve(8, policy="unknown")})
    with pytest.raises(ValueError, match="Select"):
        compare_mc(REFERENCE, {})


def test_persisted_design_medians_require_matching_site_and_aep(tmp_path: Path) -> None:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    project = tmp_path / "project.json"
    write_project(project, Project("synthetic", "explicit", EmbeddedRun(model)))
    options = json.loads((EXAMPLES / "arr-design-config.json").read_text(encoding="utf-8"))
    options["project"] = str(project)
    for field in ("bom_ifd", "temporal_patterns"):
        options[field] = str(EXAMPLES / options[field])
    config = tmp_path / "config.json"
    config.write_text(json.dumps(options), encoding="utf-8")
    effective, _, routed, *_ = write_design_outputs(tmp_path / "design", run_design_batch(config))
    cases = {"IL6": (effective, routed)}
    rows = compare_design(REFERENCE, cases)
    assert [row.duration_min for row in rows] == [60, 60, 60, 120, 120, 120]
    assert [row.status for row in rows] == ["complete", "complete", "absent"] * 2
    assert rows[0].basis == "design_median"
    assert rows[0].model_m3_s is not None
    assert rows[0].difference_m3_s == rows[0].model_m3_s - 8
    assert rows[2].model_m3_s is rows[2].difference_m3_s is None
    other = tmp_path / "other.csv"
    other.write_text(REFERENCE.read_text(encoding="utf-8").replace("print_1", "unknown"), encoding="utf-8")
    with pytest.raises(ValueError, match="site"):
        compare_design(other, cases)
    results = json.loads(routed.read_text(encoding="utf-8"))
    outcome = results["outcomes"][0]
    outcome["physical_time_hours"].pop()
    outcome["hydrographs"][0]["discharge_m3_s"].pop()
    routed.write_text(json.dumps(results), encoding="utf-8")
    first = compare_design(REFERENCE, cases)[0]
    assert first.status == "incomplete"
    assert first.model_m3_s is first.difference_m3_s is None
    document = json.loads(effective.read_text(encoding="utf-8"))
    document["cells"][0]["aep_percent"] = "2"
    effective.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="conflicts"):
        compare_design(REFERENCE, cases)
