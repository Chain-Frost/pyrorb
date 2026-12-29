"""Exercise Ryan Hydrology storm adapters without external data."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from ryan_hydrology.functions.hydrology.nested_storms import DepthAnchor, RainfallCurve, generate_storm

from pyrorb.arr_result_summary import DeterministicSummary
from pyrorb.ryan_hydrology import build_gross_boundary, review_pyrorb_summary


def _cell(duration: int, peak: float) -> dict[str, Any]:
    members = [
        {
            "event_id": f"event-{duration}-{tp}",
            "site_id": "print_1",
            "site_label": "Outlet",
            "metric_status": "complete",
            "ensemble_order": tp,
            "declared_timestep_hours": 0.5,
            "declared_sample_count": 5,
            "peak_m3_s": peak,
        }
        for tp in range(1, 11)
    ]
    return {
        "site_id": "print_1",
        "aep_label": "1%",
        "duration_min": duration,
        "expected_member_count": 10,
        "completed_member_count": 10,
        "complete_comparable_population": True,
        "members": members,
        "diagnostic_peak_ranking": [dict(row) for row in members],
    }


def _summary(second_peak: float = 10.0) -> DeterministicSummary:
    return DeterministicSummary(
        {
            "critical_durations": [{"site_id": "print_1", "aep_label": "1%", "comparable_across_durations": True}],
            "cell_sites": [_cell(60, 10.0), _cell(120, second_peak)],
        }
    )


def test_pyrorb_review_preserves_critical_ties_and_member_ids() -> None:
    summary = _summary()
    before = summary.to_json()
    result = review_pyrorb_summary(summary, site_id="print_1", aep_label="1%", durations_min=[60, 120])
    assert result.critical_durations_min == (60, 120)
    assert len(result.omissions) == 20
    assert result.ranked[0].representative.run_id == "event-60-6"
    assert summary.to_json() == before
    with pytest.raises(ValueError, match="missing duration"):
        review_pyrorb_summary(summary, site_id="print_1", aep_label="1%", durations_min=[60, 120, 180])
    with pytest.raises(ValueError, match="comparable"):
        review_pyrorb_summary(summary, site_id="print_1", aep_label="2%", durations_min=[60, 120])


def test_pyrorb_review_requires_comparable_horizons_and_completed_members() -> None:
    summary = _summary(12)
    assert review_pyrorb_summary(
        summary, site_id="print_1", aep_label="1%", durations_min=[60, 120]
    ).critical_durations_min == (120,)
    for member in summary.data["cell_sites"][1]["members"]:
        member["declared_sample_count"] = 6
    with pytest.raises(ValueError, match="comparable"):
        review_pyrorb_summary(summary, site_id="print_1", aep_label="1%", durations_min=[60, 120])
    summary = _summary()
    summary.data["cell_sites"][0]["members"][0]["metric_status"] = "incomplete_output"
    with pytest.raises(ValueError, match="Incomplete"):
        review_pyrorb_summary(summary, site_id="print_1", aep_label="1%", durations_min=[60, 120])


def test_gross_stepped_boundary(tmp_path: Path) -> None:
    curve = RainfallCurve("1%", "synthetic", (DepthAnchor(1, 4), DepthAnchor(2, 6), DepthAnchor(4, 8)))
    front = generate_storm(curve, 4, loading="FL")
    back = generate_storm(curve, 4, loading="BL")
    boundary = build_gross_boundary({"Front": front, "Back": back})
    assert boundary.time_edges_seconds == (0, 60, 120, 180, 240)
    assert boundary.totals_mm == (Decimal(8), Decimal(8))
    assert boundary.trailing_zero_added
    assert boundary.rows[0].depths_mm == boundary.rows[-1].depths_mm == (Decimal(0), Decimal(0))
    assert boundary.rows[1].depths_mm == (Decimal(4), Decimal(1))
    path = tmp_path / "gross.csv"
    boundary.write_csv(path)
    assert path.read_text(encoding="utf-8").splitlines()[0] == "Time_hours,Front,Back"
    with pytest.raises(FileExistsError):
        boundary.write_csv(path)
    with pytest.raises(ValueError, match="same timestep"):
        build_gross_boundary({"A": front, "B": replace(back, timestep_min=2)})
    with pytest.raises(ValueError, match="same timestep"):
        build_gross_boundary({"A": front, "B": generate_storm(curve, 2)})


def test_gross_boundary_reconciles_burst_clock_and_protects_headers() -> None:
    curve = RainfallCurve("1%", "synthetic", (DepthAnchor(1, 4), DepthAnchor(2, 6), DepthAnchor(4, 8)))
    storm = generate_storm(curve, 4)
    for name in ("=1+2", "+sum(A1)", "-2", "@input"):
        with pytest.raises(ValueError, match="unsafe"):
            build_gross_boundary({name: storm})
    for invalid in (
        replace(storm, duration_min=15),
        replace(storm, preburst_intervals=-1, duration_min=5),
        replace(storm, preburst_intervals=1),
        replace(storm, timestep_min=True),
        replace(storm, preburst_intervals=False),
    ):
        with pytest.raises(ValueError, match="Inconsistent"):
            build_gross_boundary({"A": storm, "B": invalid})
    complete = replace(storm, gross_mm=(2.0, *storm.gross_mm), preburst_intervals=1, preburst_mm=2.0)
    boundary = build_gross_boundary({"A": complete})
    assert boundary.time_edges_seconds[-1] == 300
    assert boundary.totals_mm == (Decimal(10),)
