"""Deterministic S6 input-population and #119 dispatch contracts (synthetic only)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal, Inexact, getcontext, localcontext
from itertools import pairwise
from pathlib import Path
from shutil import copyfile
from typing import Any, cast

import pytest
from ryan_hydrology.bom_ifd import BoMIFD, BoMProbability

from pyrorb import arr_design_batch
from pyrorb.arr_arf import ARFCoefficients, ARFResult, calculate_arr2019_arf, published_coefficients
from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_design_batch import (
    DesignBatchResult,
    DesignConfig,
    DesignConfigError,
    build_design_tuflow_rainfall,
    read_design_config,
    run_design_batch,
    write_design_outputs,
)
from pyrorb.arr_import import read_arr_file
from pyrorb.arr_losses import select_legacy_preburst_loss
from pyrorb.arr_patterns import Pattern, PatternSet, read_pattern_file
from pyrorb.arr_result_summary import (
    CriticalRanking,
    EngineeringCriticalRanking,
    EngineeringRepresentative,
    EngineeringStatistic,
    PeakStatistic,
    RepresentativePolicy,
    ResultSummaryError,
    read_deterministic_results,
    select_engineering_design,
    summarize_deterministic_results,
    write_summary,
)
from pyrorb.arr_selection import TemporalPatternSelection
from pyrorb.arr_storm import RawHyetograph
from pyrorb.engine_types import EngineDiagnostic, EngineDiagnosticFlow, EngineSelection
from pyrorb.monte_carlo_effective import MCPreburstCell, PreparedARRMaterialiser
from pyrorb.project_batch import PreparedProjectEvent, load_event_request, run_project_events
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.result_plots import critical_hydrograph, duration_boxplots
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.rorbwin_preburst import select_rorbwin_preburst_pattern

EXAMPLES = Path(__file__).parents[1] / "examples"
IFD = EXAMPLES / "arr-design-synthetic-ifd.csv"
PATTERNS = EXAMPLES / "arr-design-synthetic-patterns.csv"
MODEL = EXAMPLES / "synthetic-run.json"
LEGACY = Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt"


def _audit(result: DesignBatchResult) -> dict[str, Any]:
    """Test-only nested JSON manifest view; preserve typed model interfaces."""
    return cast("dict[str, Any]", result.effective)


def _project(directory: Path) -> Path:
    run = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    path = directory / "project.json"
    write_project(path, Project("arr_design_synthetic", "explicit", EmbeddedRun(run)))
    return path


def _config(directory: Path, *, ifd: Path = IFD, patterns: Path = PATTERNS) -> tuple[Path, dict[str, object]]:
    project = _project(directory)
    data: dict[str, object] = {
        "format": "python-runoff-routing-arr2019-design",
        "schema_version": 1,
        "project": str(project),
        "bom_ifd": str(ifd),
        "temporal_patterns": str(patterns),
        "pattern_kind": "point",
        "temporal_region": "SyntheticPoint",
        "arf_region": "South-West Western Australia",
        "catchment_area_km2": "2",
        "durations_min": [60, 120],
        "aep_labels": ["1%", "2%"],
        "dry_tail_min": 120,
        "engine": "python-cmd",
        "numerical_profile": "cmd-6.44",
        "loss": {"mode": "project_il_cl"},
    }
    path = directory / "design.json"
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")
    return path, data


def _write_config(path: Path, data: dict[str, object]) -> None:
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")


def _complete_config(
    directory: Path,
    *,
    preburst_mm: str = "7.00",
    initial_loss_mm: str = "3",
    continuing_loss_mm_h: str = "2",
) -> tuple[Path, dict[str, object]]:
    """One synthetic cell, unity ARF and deliberately distinct project/source IL."""
    config, data = _config(directory)
    run = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    catchment = replace(run.catchment, subareas=(replace(run.catchment.subareas[0], area_km2=Decimal(1)),))
    losses = replace(
        run.parameters.losses[0],
        initial_loss_mm=Decimal(initial_loss_mm),
        continuing=Decimal(continuing_loss_mm_h),
    )
    parameters = replace(run.parameters, losses=(losses,))
    project = directory / "unit-area.json"
    write_project(
        project, Project("unit_area", "explicit", EmbeddedRun(replace(run, catchment=catchment, parameters=parameters)))
    )
    source = directory / "legacy.txt"
    source.write_text(
        LEGACY.read_text(encoding="utf-8").replace(
            "60 (1.0),2.0 (0.010),7.00 (1.020),",
            f"60 (1.0),2.0 (0.010),{preburst_mm} (1.020),",
            1,
        ),
        encoding="utf-8",
    )
    data.update(project=str(project), catchment_area_km2="1", durations_min=[60], aep_labels=["1%"])
    # Omitted mode and percentile exercise the user-facing defaults. The
    # prefix's dry bin deliberately tests loss-state continuity before burst.
    data["loss"] = {
        "arr_txt": str(source),
        "depth_basis": "as_exported_depth",
        "preburst_profile": {"id": "synthetic-wet-dry-prefix", "timestep_min": 30, "percentages": ["100", "0"]},
    }
    _write_config(config, data)
    return config, data


def test_complete_storm_defaults_to_median_and_keeps_project_storm_losses(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    omitted = run_design_batch(config)
    assert omitted.succeeded
    member = _audit(omitted)["members"][0]
    loss = member["loss"]
    assert loss["method"] == "legacy_complete_storm"
    assert loss["preburst_percentile"] == 50
    assert loss["preburst_percentile_defaulted"] is True
    assert loss["storm_loss_source"] == "project"
    assert Decimal(loss["storm_initial_loss_mm"]) == 3
    assert Decimal(loss["source_storm_initial_loss_mm"]) == 21
    assert loss["burst_initial_loss_mm"] is None
    assert loss["excess_policy"] == "retained_in_complete_storm"
    assert loss["preburst_excess_handling"] == "retained_in_complete_storm"
    assert member["effective_losses"] == {"initial_loss_mm": "3", "continuing": "2"}
    assert member["engine_loss_application"] == "once_by_selected_engine"
    assert _audit(omitted)["method_profile"] == "arr2019-bom-published-arf-complete-storm-v1"
    options = cast("dict[str, object]", data["loss"])
    options.update(mode="legacy_complete_storm", percentile=50, storm_loss_source="project")
    _write_config(config, data)
    explicit = run_design_batch(config)
    assert explicit.succeeded
    assert _audit(explicit)["members"][0]["loss"]["preburst_percentile_defaulted"] is False
    assert omitted.event_request["events"] == explicit.event_request["events"]
    assert [item.hydrographs for item in omitted.routed.outcomes] == [
        item.hydrographs for item in explicit.routed.outcomes
    ]


def test_complete_storm_percentile_override_selects_distinct_source_depth(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    options = cast("dict[str, object]", data["loss"])
    source = Path(str(options["arr_txt"]))
    text = source.read_text(encoding="utf-8")
    old = "[PREBURST75]\nmin (h)\\AEP(%),50,1,\n60 (1.0),8.0 (0.010),7.00 (1.020),"
    assert text.count(old) == 1
    source.write_text(text.replace(old, old.replace("7.00 (1.020)", "9.00 (1.020)")), encoding="utf-8")
    options["percentile"] = 75
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["loss"]["preburst_percentile"] == 75
    assert member["loss"]["preburst_percentile_defaulted"] is False
    assert Decimal(member["loss"]["preburst_applied_depth_mm"]) == 9
    assert Decimal(member["loss"]["storm_initial_loss_mm"]) == 3
    assert abs(Decimal(member["prepared_gross_total_mm"]) - Decimal(21)) <= Decimal("1e-24")


@pytest.mark.parametrize(
    ("preburst", "initial", "expected_prefix"),
    [("2", "3", 0.0), ("3", "3", 0.0), ("7", "3", 4.0)],
)
def test_complete_storm_retains_preburst_below_equal_and_above_il(
    tmp_path: Path, preburst: str, initial: str, expected_prefix: float
) -> None:
    config, _ = _complete_config(tmp_path, preburst_mm=preburst, initial_loss_mm=initial, continuing_loss_mm_h="0")
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert Decimal(member["effective_losses"]["initial_loss_mm"]) == Decimal(initial)
    assert member["preburst_bins"] == 2
    diagnostics = result.routed.outcomes[0].python_diagnostics
    assert diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", diagnostics["source_rainfall_excess_mm_stored"])[0]
    # Single-precision CMD storage is separate from exact Decimal preparation.
    assert excess[:2] == pytest.approx((expected_prefix, 0.0), abs=1e-6, rel=0)
    assert sum(excess) == pytest.approx(float(Decimal(preburst) + 12 - Decimal(initial)), abs=2e-6, rel=0)


def test_complete_storm_zero_preburst_adds_no_artificial_prefix(tmp_path: Path) -> None:
    config, _ = _complete_config(tmp_path, preburst_mm="0")
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["preburst_bins"] == 0
    assert member["burst_start_seconds"] == 0
    assert member["time_edges_seconds"] == [0, 1800, 3600]
    assert member["rainfall_end_seconds"] == 3600
    assert member["calculation_end_seconds"] == 10800
    assert tuple(map(Decimal, member["prepared_gross_increments_mm"])) == (Decimal("1.2"), Decimal("10.8"))
    assert member["effective_storm"].get("preburst_bins", 0) == 0


def test_complete_storm_nonzero_cl_keeps_loss_state_and_shared_tuflow_rainfall(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    intended = (Decimal(7), Decimal(0), Decimal("1.2"), Decimal("10.8"))
    prepared = tuple(map(Decimal, member["prepared_gross_increments_mm"]))
    assert tuple(map(Decimal, member["intended_gross_increments_mm"])) == intended
    differences = tuple(map(Decimal, member["prepared_minus_intended_increments_mm"]))
    assert differences == tuple(actual - target for actual, target in zip(prepared, intended, strict=True))
    assert all(abs(difference) <= Decimal("1e-24") for difference in differences)
    with localcontext() as context:
        context.prec = 80
        exact_prepared_total = sum(prepared, Decimal(0))
    assert Decimal(member["prepared_gross_total_mm"]) == exact_prepared_total
    assert member["preburst_bins"] == 2
    assert member["burst_start_seconds"] == 3600
    assert member["rainfall_end_seconds"] == 7200
    assert member["calculation_end_seconds"] == 14400
    assert member["time_edges_seconds"] == [0, 1800, 3600, 5400, 7200]
    assert member["effective_storm"]["calculation_increments"] == 8

    diagnostics = result.routed.outcomes[0].python_diagnostics
    assert diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", diagnostics["source_rainfall_excess_mm_stored"])[0]
    # Hand calculation under the selected CMD full-bin CL rule: 7 - 3 - 1;
    # dry bin; 1.2 - 1; 10.8 - 1. No loss reset or fractional-CL helper.
    assert excess == pytest.approx((3.0, 0.0, 0.2, 9.8), abs=1e-6, rel=0)
    assert sum(excess) == pytest.approx(13.0, abs=2e-6, rel=0)

    # The public bridge consumes the accepted prepared event, even if original
    # sources are no longer available. It must not reread or regenerate it.
    Path(str(cast("dict[str, object]", data["loss"])["arr_txt"])).unlink()
    config.unlink()
    boundary = build_design_tuflow_rainfall(result, member["event_id"])
    assert boundary.kind == "gross"
    assert boundary.columns == (member["event_id"],)
    assert boundary.time_edges_seconds == tuple(member["time_edges_seconds"])
    assert boundary.totals_mm == (exact_prepared_total,)
    rows = list(csv.DictReader(io.StringIO(boundary.to_csv())))
    assert tuple(Decimal(row[member["event_id"]]) for row in rows) == (Decimal(0), *prepared, Decimal(0))
    assert tuple(Decimal(row["Time_hours"]) for row in rows) == tuple(
        map(Decimal, ("0", "0.5", "1", "1.5", "2", "2.5"))
    )
    assert _audit(result)["generated_input_reference_status"] == "not_assessed"
    assert _audit(result)["routed_native_reference_status"] == "not_assessed"


def test_complete_storm_arr_losses_require_explicit_source_selection(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    cast("dict[str, object]", data["loss"])["storm_loss_source"] = "arr"
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["loss"]["storm_loss_source"] == "arr"
    assert Decimal(member["effective_losses"]["initial_loss_mm"]) == 21
    assert Decimal(member["effective_losses"]["continuing"]) == 2
    diagnostics = result.routed.outcomes[0].python_diagnostics
    assert diagnostics is not None
    assert all(
        value == 0
        for value in cast("tuple[tuple[float, ...], ...]", diagnostics["source_rainfall_excess_mm_stored"])[0]
    )


def test_complete_storm_ratio_depth_is_applied_once_without_il_subtraction(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    cast("dict[str, object]", data["loss"])["depth_basis"] = "ratio_x_areal_reduced_design_depth"
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    loss = member["loss"]
    assert Decimal(loss["preburst_source_depth_mm"]) == 7
    assert Decimal(loss["preburst_applied_depth_mm"]) == Decimal("12.24")
    assert Decimal(loss["rainfall_basis_total_mm"]) == 12
    assert Decimal(loss["storm_initial_loss_mm"]) == 3
    assert loss["burst_initial_loss_mm"] is None
    assert abs(Decimal(member["prepared_gross_total_mm"]) - Decimal("24.24")) <= Decimal("1e-24")


def test_complete_storm_replay_and_readable_provenance(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    result = run_design_batch(config)
    paths = write_design_outputs(tmp_path / "complete", result)
    assert result.succeeded
    assert len(paths) == 6
    request = load_event_request(tmp_path / "complete.events.json")
    replay = run_project_events(Path(str(data["project"])), request, selection=EngineSelection.for_engine("python-cmd"))
    assert replay.succeeded
    assert [(a.event_id, a.model_sha256, a.hydrographs, a.physical_time_hours) for a in replay.outcomes] == [
        (a.event_id, a.model_sha256, a.hydrographs, a.physical_time_hours) for a in result.routed.outcomes
    ]
    summary = read_deterministic_results(tmp_path / "complete.effective.json", tmp_path / "complete.json")
    assert summary.data["method_profile"] == "arr2019-bom-published-arf-complete-storm-v1"
    assert summary.data["source_files"] == _audit(result)["source_files"]
    with (tmp_path / "complete.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows
    assert {row["design_method"] for row in rows} == {"legacy_complete_storm"}
    assert {row["design_preburst_percentile"] for row in rows} == {"50"}
    assert {row["design_storm_loss_source"] for row in rows} == {"project"}
    assert {row["design_storm_initial_loss_mm"] for row in rows} == {"3"}
    assert {row["design_preburst_excess_handling"] for row in rows} == {"retained_in_complete_storm"}
    assert {row["design_burst_initial_loss_mm"] for row in rows} == {""}
    assert {row["design_preburst_profile_id"] for row in rows} == {"synthetic-wet-dry-prefix"}
    assert {row["design_source_profile"] for row in rows} == {"arr2016_txt"}
    assert {row["design_source_preburst_version"] for row in rows} == {"2018_v1"}
    assert {row["design_source_loss_version"] for row in rows} == {"2016_v1"}
    assert {Decimal(row["design_preburst_source_depth_mm"]) for row in rows} == {Decimal(7)}
    assert {Decimal(row["design_preburst_ratio"]) for row in rows} == {Decimal("1.020")}
    source = Path(str(cast("dict[str, object]", data["loss"])["arr_txt"]))
    assert {row["design_source_sha256"] for row in rows} == {hashlib.sha256(source.read_bytes()).hexdigest()}
    assert all(row["design_policy_version"] for row in rows)
    for suffix in ("csv", "txt", "summary.txt"):
        report = (tmp_path / f"complete.{suffix}").read_text(encoding="utf-8")
        assert "legacy_complete_storm" in report
        assert "50" in report
        assert "retained_in_complete_storm" in report


@pytest.mark.parametrize("missing", ["arr_txt", "depth_basis", "preburst_profile"])
def test_complete_storm_requires_source_basis_and_deliberate_profile(tmp_path: Path, missing: str) -> None:
    config, data = _complete_config(tmp_path)
    del cast("dict[str, object]", data["loss"])[missing]
    _write_config(config, data)
    with pytest.raises(DesignConfigError):
        read_design_config(config)


@pytest.mark.parametrize("percentages", [[], ["50", "49"], ["-1", "101"], ["100", *(["0"] * 512)]])
def test_complete_storm_profile_rejects_invalid_mass_or_size(tmp_path: Path, percentages: list[str]) -> None:
    config, data = _complete_config(tmp_path)
    profile = cast("dict[str, object]", cast("dict[str, object]", data["loss"])["preburst_profile"])
    profile["percentages"] = percentages
    _write_config(config, data)
    with pytest.raises(DesignConfigError):
        read_design_config(config)


@pytest.mark.parametrize("policy", ["reject", "clamp_burst_il_to_zero"])
def test_complete_storm_refuses_burst_only_excess_policy(tmp_path: Path, policy: str) -> None:
    config, data = _complete_config(tmp_path)
    cast("dict[str, object]", data["loss"])["excess_policy"] = policy
    _write_config(config, data)
    with pytest.raises(DesignConfigError):
        read_design_config(config)


def test_complete_storm_profile_timestep_must_match_burst(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    profile = cast("dict[str, object]", cast("dict[str, object]", data["loss"])["preburst_profile"])
    profile["timestep_min"] = 15
    _write_config(config, data)
    result = run_design_batch(config)
    assert not result.succeeded
    assert _audit(result)["prepared_population"] == 0
    assert "timestep" in _audit(result)["cells"][0]["error"].lower()
    assert not result.routed.outcomes


def test_complete_storm_preserves_written_profile_restriction(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    data["rainfall_preparation"] = "published_arf_stm_2dp"
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="without preburst adjustment"):
        read_design_config(config)


@pytest.mark.parametrize("mode", ["legacy_source_depth_burst_only", "legacy_ratio_areal_burst_only"])
def test_legacy_preburst_modes_default_percentile_without_changing_explicit_mode(tmp_path: Path, mode: str) -> None:
    config, data = _config(tmp_path)
    data.update(durations_min=[60], aep_labels=["1%"])
    data["loss"] = {"mode": mode, "arr_txt": str(LEGACY), "excess_policy": "reject"}
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["loss"]["method"] == mode
    assert member["loss"]["preburst_percentile"] == 50
    assert member["loss"]["preburst_percentile_defaulted"] is True
    assert member["preburst_bins"] == 0
    assert member["effective_losses"]["initial_loss_mm"] == member["loss"]["burst_initial_loss_mm"]


@pytest.mark.parametrize(
    ("gross", "total", "increments", "difference"),
    [
        ("12.034", "12.03", ["1.203", "10.827"], "-0.004"),
        ("12.035", "12.04", ["1.204", "10.836"], "0.005"),
        ("12.045", "12.04", ["1.204", "10.836"], "-0.005"),
    ],
)
def test_written_depth_profile_keeps_published_rainfall_and_prepared_input_distinct(
    tmp_path: Path, gross: str, total: str, increments: list[str], difference: str
) -> None:
    source = tmp_path / "source.csv"
    source.write_text(IFD.read_text().replace("1 hour,60,12,10", f"1 hour,60,{gross},10"), encoding="utf-8")
    config, data = _config(tmp_path, ifd=source)
    run = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    # One square kilometre makes published ARF exactly one: the expected depth
    # and increments below are hand-calculable independent of ARF evaluation.
    catchment = replace(run.catchment, subareas=(replace(run.catchment.subareas[0], area_km2=Decimal(1)),))
    project = tmp_path / "unit-area.json"
    write_project(project, Project("unit_area", "explicit", EmbeddedRun(replace(run, catchment=catchment))))
    data.update(project=str(project), catchment_area_km2="1", durations_min=[60], aep_labels=["1%"])
    _write_config(config, data)
    published = run_design_batch(config)
    assert Decimal(_audit(published)["members"][0]["areal_total_mm"]) == Decimal(gross)
    data["rainfall_preparation"] = "published_arf_stm_2dp"
    _write_config(config, data)
    prepared = run_design_batch(config)
    assert prepared.succeeded
    member = _audit(prepared)["members"][0]
    assert Decimal(member["published_areal_total_mm"]) == Decimal(gross)
    assert member["areal_total_mm"] == total
    assert member["areal_increments_mm"] == increments
    assert Decimal(member["prepared_depth_minus_published_mm"]) == Decimal(difference)
    assert member["raw_pattern_percent"] == ["10", "90"]
    assert member["effective_storm"]["depths_mm"] == [total]
    assert member["native_arf_arithmetic_parity"] == "not_assessed"
    assert _audit(prepared)["method_profile"] == "arr2019-bom-published-arf-stm-2dp-burst-only-v1"
    assert _audit(prepared)["routed_native_reference_status"] == "not_assessed"
    write_design_outputs(tmp_path / "prepared", prepared)
    summary = read_deterministic_results(tmp_path / "prepared.effective.json", tmp_path / "prepared.json")
    assert summary.data["method_profile"] == _audit(prepared)["method_profile"]
    assert summary.data["source_files"] == _audit(prepared)["source_files"]


def test_written_depth_profile_does_not_silently_round_high_precision_patterns(tmp_path: Path) -> None:
    patterns = tmp_path / "patterns.csv"
    patterns.write_text(PATTERNS.read_text().replace("rare,10,90", "rare,10.001,89.999"), encoding="utf-8")
    config, data = _config(tmp_path, patterns=patterns)
    data.update(rainfall_preparation="published_arf_stm_2dp", durations_min=[60], aep_labels=["1%"])
    _write_config(config, data)
    result = run_design_batch(config)
    assert not result.succeeded
    assert _audit(result)["prepared_population"] == 0
    assert "0.01% resolution" in _audit(result)["cells"][0]["error"]


def test_unknown_rainfall_preparation_is_rejected(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["rainfall_preparation"] = "native-identical"
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="Unknown rainfall_preparation"):
        read_design_config(config)


def test_native_written_design_requires_explicit_native_configuration(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data.update(engine="rorb-cmd", rainfall_preparation="published_arf_stm_2dp")
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="explicit native configuration"):
        run_design_batch(config)


def test_written_profile_does_not_admit_unqualified_preburst_conventions(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["rainfall_preparation"] = "published_arf_stm_2dp"
    data["loss"] = {
        "mode": "legacy_source_depth_burst_only",
        "arr_txt": str(LEGACY),
        "percentile": 50,
        "excess_policy": "reject",
    }
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="without preburst adjustment"):
        read_design_config(config)


def test_padded_bom_metadata_is_admitted_to_design_batch(tmp_path: Path) -> None:
    """Synthetic padded preamble must survive preparation without changing depth data."""
    raw = IFD.read_bytes()
    newline = b"\r\n" if b"\r\n" in raw else b"\n"
    for record in (
        b"Issued:,15 November 2026",
        b"Location Label:,SYNTHETIC EXAMPLE ONLY",
        b"Requested coordinate:,Latitude,-30.00500,Longitude,150.100",
        b"Nearest grid cell:,Latitude,30.00500 (S),Longitude,150.100 (E)",
    ):
        assert raw.count(record + newline) == 1
        raw = raw.replace(record + newline, record + b",," + newline, 1)

    source = tmp_path / "padded-ifd.csv"
    source.write_bytes(raw)
    config, data = _config(tmp_path, ifd=source)
    data["durations_min"] = [60]
    data["aep_labels"] = ["1%"]
    _write_config(config, data)

    result = run_design_batch(config)
    assert result.succeeded
    assert _audit(result)["expected_population"] == 10
    assert _audit(result)["prepared_population"] == 10
    assert _audit(result)["source_files"]["bom_ifd"]["sha256"] == hashlib.sha256(raw).hexdigest()
    members = cast("list[dict[str, object]]", _audit(result)["members"])
    assert len(members) == 10
    assert all(Decimal(str(item["raw_gross_total_mm"])) == Decimal(12) for item in members)
    assert all(item["execution_status"] == "computed_unvalidated" for item in members)
    assert source.read_bytes() == raw


def test_complete_duration_aep_tp_population_replays_through_common_api(tmp_path: Path) -> None:
    config, _ = _config(tmp_path)
    result = run_design_batch(config)
    assert result.succeeded
    assert _audit(result)["expected_population"] == 40
    assert _audit(result)["prepared_population"] == 40
    assert _audit(result)["input_population_complete"] is True
    assert all(item.status == "computed_unvalidated" for item in result.routed.outcomes)
    records = cast("list[dict[str, object]]", _audit(result)["members"])
    assert [record["original_tp_id"] for record in records[:10]] == [f"{value:04d}" for value in range(1, 11)]
    assert [record["source_order"] for record in records[:10]] == list(range(1, 11))
    assert [record["ensemble_order"] for record in records[:10]] == list(range(1, 11))
    assert [record["tp_label"] for record in records[:10]] == [f"TP{i:02d}" for i in range(1, 11)]
    assert [record["original_tp_id"] for record in records[20:30]] == [f"{value:04d}" for value in range(101, 111)]
    assert [item["status"] for item in _audit(result)["cells"]] == ["ready"] * 4
    assert len({outcome.event_id for outcome in result.routed.outcomes}) == 40
    assert _audit(result)["source_files"]["design_config"]["sha256"] == hashlib.sha256(config.read_bytes()).hexdigest()
    assert _audit(result)["generated_input_reference_status"] == "not_assessed"
    assert _audit(result)["critical_duration_rule"] == "not_selected_unverified"
    assert _audit(result)["representative_event_rule"] == "not_selected_unverified"

    sources = _audit(result)["source_files"]
    assert sources["bom_ifd"]["sha256"] == hashlib.sha256(IFD.read_bytes()).hexdigest()
    assert sources["temporal_patterns"]["sha256"] == hashlib.sha256(PATTERNS.read_bytes()).hexdigest()
    assert sources["temporal_patterns"]["members"][0]["sha256"] == hashlib.sha256(PATTERNS.read_bytes()).hexdigest()
    assert all(record["effective_losses"] is None for record in records)
    for record in records:
        assert Decimal(str(record["raw_gross_total_mm"])) == sum(
            (Decimal(value) for value in cast("list[str]", record["raw_gross_increments_mm"])), Decimal(0)
        )
        assert Decimal(str(record["areal_total_mm"])) == sum(
            (Decimal(value) for value in cast("list[str]", record["areal_increments_mm"])), Decimal(0)
        )
        assert record["arf_factor"] is not None
        storm = cast("dict[str, object]", record["effective_storm"])
        assert storm["depths_mm"] == [record["areal_total_mm"]]
        assert record["execution_status"] == "computed_unvalidated"
    paths = write_design_outputs(tmp_path / "design-results", result)
    assert len(paths) == 6
    request = load_event_request(tmp_path / "design-results.events.json")
    replay = run_project_events(tmp_path / "project.json", request, selection=EngineSelection.for_engine("python-cmd"))
    assert replay.succeeded
    assert [(a.event_id, a.model_sha256, a.hydrographs, a.physical_time_hours) for a in replay.outcomes] == [
        (a.event_id, a.model_sha256, a.hydrographs, a.physical_time_hours) for a in result.routed.outcomes
    ]
    assert json.loads((tmp_path / "design-results.json").read_text())["requested_event_count"] == 40
    assert "Computed: 40" in (tmp_path / "design-results.txt").read_text()
    assert "Input: 40/40" in (tmp_path / "design-results.summary.txt").read_text()
    before = tuple(path.read_bytes() for path in paths)
    with pytest.raises(DesignConfigError, match="already exist"):
        write_design_outputs(tmp_path / "design-results", result)
    assert before == tuple(path.read_bytes() for path in paths)


def test_design_csv_extends_project_rows_without_reparsing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _ = _config(tmp_path)
    result = run_design_batch(config)
    first, second = result.routed.outcomes[:2]
    flow = EngineDiagnosticFlow("diagnostic", "rainfall_excess_flow", 1, "area", None, (0.0, 0.25))
    diagnostic = replace(first, diagnostic_flows=(flow,))
    failure = replace(
        second, status="invalid_input", diagnostics=(EngineDiagnostic("test", 'quoted, "line"\nnext'),), hydrographs=()
    )
    report = replace(result.routed, outcomes=(diagnostic, failure))
    standard = list(csv.reader(io.StringIO(report.to_csv())))

    def unexpected_csv(*_args: object) -> str:
        pytest.fail("ARR must consume rows directly")

    monkeypatch.setattr(type(report), "to_csv", unexpected_csv)
    write_design_outputs(tmp_path / "mixed", replace(result, routed=report))
    with (tmp_path / "mixed.csv").open(encoding="utf-8", newline="") as stream:
        extended = list(csv.reader(stream))
    width = len(standard[0])
    assert [row[:width] for row in extended] == standard
    assert extended[-3][width] == extended[-2][width] == "TP01"
    assert extended[-1][width] == "TP02"


def test_missing_tenth_tp_is_incomplete_without_substitution(tmp_path: Path) -> None:
    source = tmp_path / "missing.csv"
    rows = PATTERNS.read_text(encoding="utf-8").splitlines()
    source.write_text("\n".join(line for line in rows if not line.startswith("0110,")) + "\n")
    config, _ = _config(tmp_path, patterns=source)
    result = run_design_batch(config)
    assert not result.succeeded
    assert _audit(result)["expected_population"] == 40
    assert _audit(result)["prepared_population"] == 20
    assert [cell["status"] for cell in _audit(result)["cells"]] == ["ready", "ready", "input_error", "input_error"]
    assert all(cell["expected_count"] == 10 for cell in _audit(result)["cells"])
    assert all(cell["ready_count"] == 0 for cell in _audit(result)["cells"][2:])
    assert _audit(result)["cells"][2]["unqualified_source_candidate_ids"] == [
        f"{value:04d}" for value in range(101, 110)
    ]
    assert _audit(result)["cells"][2]["unqualified_source_candidate_count"] == 9
    assert len(result.routed.outcomes) == 20
    assert all(outcome.status == "computed_unvalidated" for outcome in result.routed.outcomes)
    assert _audit(result)["status"] == "incomplete"
    write_design_outputs(tmp_path / "incomplete", result)
    assert "FAILED 120 min" in (tmp_path / "incomplete.summary.txt").read_text()
    assert (tmp_path / "incomplete.events.json").exists()


def test_source_label_does_not_convert_ey_to_aep(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["aep_labels"] = ["0.5EY"]
    _write_config(config, data)
    result = run_design_batch(config)
    assert not result.succeeded
    assert _audit(result)["expected_population"] == 20
    assert _audit(result)["prepared_population"] == 0
    assert len(result.routed.outcomes) == 0
    assert all(cell["status"] == "input_error" for cell in _audit(result)["cells"])
    assert all("not present" in cell["error"] for cell in _audit(result)["cells"])


@pytest.mark.parametrize(
    ("mode", "expected_source_il"),
    [
        ("legacy_source_depth_burst_only", "14.00"),
        ("legacy_ratio_areal_burst_only", None),
    ],
)
def test_legacy_burst_only_losses_applied_by_engine_once(
    tmp_path: Path, mode: str, expected_source_il: str | None
) -> None:
    config, data = _config(tmp_path)
    data["aep_labels"] = ["1%"]
    data["durations_min"] = [60]
    data["loss"] = {"mode": mode, "arr_txt": str(LEGACY), "percentile": 50, "excess_policy": "reject"}
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    assert len(result.routed.outcomes) == 10
    for record in _audit(result)["members"]:
        applied = record["loss"]
        assert applied["preburst_source_depth_mm"] == "7.00"
        assert applied["storm_initial_loss_mm"] == "21.0"
        assert applied["continuing_loss_mm_per_hour"] == "2.00"
        if expected_source_il is not None:
            assert applied["burst_initial_loss_mm"] == expected_source_il
            assert applied["preburst_depth_basis"] == "as_exported_depth"
        else:
            assert applied["preburst_depth_basis"] == "ratio_x_areal_reduced_design_depth"
            assert applied["rainfall_basis_total_mm"] == record["areal_total_mm"]
        assert record["effective_losses"]["initial_loss_mm"] == applied["burst_initial_loss_mm"]
        assert record["engine_loss_application"] == "once_by_selected_engine"
    assert _audit(result)["source_files"]["legacy_arr"]["sha256"] == hashlib.sha256(LEGACY.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("ratio", "should_succeed"),
    [("1.020", True), ("3.000", False)],
)
def test_ratio_excess_policy_checks_applied_depth_not_source_depth(
    tmp_path: Path, ratio: str, should_succeed: bool
) -> None:
    """Source preburst > storm IL is not itself a ratio-method failure."""
    source = tmp_path / "source-with-high-exported-depth.txt"
    fixture = LEGACY.read_text(encoding="utf-8")
    original = "60 (1.0),2.0 (0.010),7.00 (1.020),"
    assert fixture.count(original) == 1
    source.write_text(fixture.replace(original, f"60 (1.0),2.0 (0.010),30.00 ({ratio}),"), encoding="utf-8")
    config, data = _config(tmp_path)
    data["aep_labels"] = ["1%"]
    data["durations_min"] = [60]
    data["loss"] = {
        "mode": "legacy_ratio_areal_burst_only",
        "arr_txt": str(source),
        "percentile": 50,
        "excess_policy": "reject",
    }
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded is should_succeed
    if should_succeed:
        assert len(result.routed.outcomes) == 10
        for record in _audit(result)["members"]:
            loss = record["loss"]
            assert loss["preburst_source_depth_mm"] == "30.00"
            assert Decimal(loss["preburst_applied_depth_mm"]) < Decimal(21)
            assert loss["preburst_depth_basis"] == "ratio_x_areal_reduced_design_depth"
            assert "BURST_IL_FROM_SELECTED_RATIO_DEPTH_ONCE" in loss["operations"]
            assert "PREBURST_EXCEEDS_IL_CLAMPED_EXPLICITLY_NO_EXCESS_STORM_RAINFALL" not in loss["operations"]
            assert record["execution_status"] == "computed_unvalidated"
    else:
        assert _audit(result)["input_population_complete"] is False
        assert _audit(result)["cells"][0]["status"] == "input_error"
        assert "Ratio-derived preburst exceeds storm IL" in _audit(result)["cells"][0]["error"]
        assert len(result.routed.outcomes) == 0


def test_exported_source_depth_over_il_still_rejects_source_depth_method(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    source = tmp_path / "excess-source.txt"
    source.write_text(
        LEGACY.read_text(encoding="utf-8").replace(
            "60 (1.0),2.0 (0.010),7.00 (1.020),",
            "60 (1.0),2.0 (0.010),30.00 (1.020),",
        ),
        encoding="utf-8",
    )
    data["aep_labels"] = ["1%"]
    data["durations_min"] = [60]
    data["loss"] = {
        "mode": "legacy_source_depth_burst_only",
        "arr_txt": str(source),
        "percentile": 50,
        "excess_policy": "reject",
    }
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded is False
    assert "Preburst exceeds storm IL" in _audit(result)["cells"][0]["error"]


def test_unsafe_or_unsupported_config_rejected_before_execution(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["engine"] = "rorb-cmd"
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="native rorb-cmd"):
        read_design_config(config)
    data["engine"] = "python-cmd"
    data["durations_min"] = [60, 60]
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="Duplicate duration"):
        read_design_config(config)
    data["durations_min"] = [60]
    data["catchment_area_km2"] = "3"
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="sum of project subareas"):
        run_design_batch(config)


def test_missing_arf_or_time_grid_is_explicit_failure(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["dry_tail_min"] = 50
    _write_config(config, data)
    result = run_design_batch(config)
    assert not result.succeeded
    assert _audit(result)["prepared_population"] == 0
    assert all(cell["status"] == "input_error" for cell in _audit(result)["cells"])
    assert all("dry tail" in cell["error"] for cell in _audit(result)["cells"])


@pytest.mark.parametrize("version", [1, 2])
def test_shared_design_clock_and_member_identity(tmp_path: Path, version: int) -> None:
    config, data = _config(tmp_path)
    data.update(durations_min=[60], aep_labels=["1%"])
    if version == 2:
        data.update(schema_version=2, engine="python", numerical_profile="engineering-v1")
    _write_config(config, data)
    # Two 30-minute increments plus exactly the configured two-hour dry tail.
    result = run_design_batch(config, calculation_horizon_min=180)
    assert result.succeeded
    accepted = _audit(result)["members"]
    assert len(accepted) == 10
    for index, member in enumerate(accepted, start=1):
        assert member["event_id"] == f"arr-d60-a01-tp{index:02d}"
        assert member["original_tp_id"] == f"{index:04d}"
        assert member["tp_label"] == f"TP{index:02d}"
        assert member["time_edges_seconds"] == [0, 1800, 3600]
        assert member["rainfall_end_seconds"] == 3600
        assert member["calculation_end_seconds"] == 10800
    # A short tail, an off-grid endpoint and a tail longer than seven days all fail.
    for horizon in (150, 181, 10170):
        refused = run_design_batch(config, calculation_horizon_min=horizon)
        assert not refused.succeeded
        assert not refused.routed.outcomes
        for rejected, original in zip(_audit(refused)["members"], accepted, strict=True):
            assert rejected["event_id"] is None
            assert rejected["status"] == "input_error"
            for key in ("original_tp_id", "source_order", "ensemble_order", "tp_label", "tp_source_sha256"):
                assert rejected[key] == original[key]


def test_common_horizon_and_nonmonotonic_source_labels(tmp_path: Path) -> None:
    lines = PATTERNS.read_text(encoding="utf-8").splitlines()
    patterns = tmp_path / "nonmonotonic.csv"
    patterns.write_text("\n".join([lines[0], *reversed(lines[1:11]), *lines[11:]]) + "\n", encoding="utf-8")
    config, _ = _config(tmp_path, patterns=patterns)
    result = run_design_batch(config, calculation_horizon_min=300)
    assert result.succeeded
    records = _audit(result)["members"]
    assert [record["original_tp_id"] for record in records[:10]] == [f"{i:04d}" for i in range(10, 0, -1)]
    for start in range(0, 40, 10):
        assert [record["tp_label"] for record in records[start : start + 10]] == [f"TP{i:02d}" for i in range(1, 11)]
    assert all(record["calculation_end_seconds"] == 18000 for record in records)
    assert all(record["tp_source_sha256"] == hashlib.sha256(patterns.read_bytes()).hexdigest() for record in records)


@pytest.mark.parametrize("change", ["swap", "shorten", "rescale"])
def test_inconsistent_persisted_results_cannot_select_a_critical_duration(tmp_path: Path, change: str) -> None:
    config, _ = _config(tmp_path)
    result = run_design_batch(config, calculation_horizon_min=300)
    effective = _audit(result)
    routed = json.loads(result.routed.to_json())
    baseline = summarize_deterministic_results(effective, routed, engineering_representative="upper_middle")
    assert all(row["critical_durations_min"] == [60] for row in baseline.data["engineering_selection"])
    outcomes = routed["outcomes"]
    if change == "swap":
        # Exchange the 60 and 120 minute series without moving the event-bound volume records.
        for left, right in zip(outcomes[:20], outcomes[20:], strict=True):
            left["hydrographs"], right["hydrographs"] = right["hydrographs"], left["hydrographs"]
        reason = "invalid_physical_volume"
    else:
        # The altered routed clocks and volumes agree internally and still cover the longest burst.
        step, count = (0.5, 4) if change == "shorten" else (0.25, 10)
        for outcome, volume in zip(outcomes, routed["volumes"], strict=True):
            assert outcome["event_id"] == volume["event_id"]
            outcome["effective_inputs"].update(timestep_hours=str(step), calculation_increments=count)
            outcome["physical_time_hours"] = [str(i * step) for i in range(count + 1)]
            graph = outcome["hydrographs"][0]
            q = graph["discharge_m3_s"] = graph["discharge_m3_s"][: count + 1]
            volume["physical_trapezoidal_volume_m3"] = 1800 * step * math.fsum(a + b for a, b in pairwise(q))
        reason = "prepared_horizon_mismatch"

    report = summarize_deterministic_results(effective, routed, engineering_representative="upper_middle")
    assert not report.data["software_population_complete"]
    assert report.data["cell_sites"][0]["members"][0]["metric_reason"] == reason
    assert all(row["status"] == "ineligible_population" for row in report.data["engineering_selection"])
    assert all(row["adopted_event_id"] is None for row in report.data["engineering_selection"])


def _mixed_grid_patterns(path: Path) -> Path:
    """Author a separate synthetic control with 15- and 30-minute TP steps."""
    lines = PATTERNS.read_text(encoding="utf-8").splitlines()
    rows = [lines[0]]
    for line in lines[1:]:
        fields = line.split(",")
        if fields[1] == "60":
            fields[2] = "15"
            fields[5:] = [str(Decimal(weight) / 2) for weight in fields[5:] for _ in range(2)]
        rows.append(",".join(fields))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("mixed_grids", [False, True])
@pytest.mark.parametrize(
    ("peaks", "duration_offset", "status", "critical", "median_peak", "lower", "upper"),
    [
        ((9, 2, 10, 5, 6, 1, 8, 4, 3, 7), 10, "selected_engineering_only", [120], 15.5, ["TP04"], ["TP05"]),
        (
            (9, 2, 10, 5, 5, 1, 8, 4, 3, 7),
            10,
            "tied_representative_candidates",
            [120],
            15,
            ["TP04", "TP05"],
            ["TP04", "TP05"],
        ),
        ((9, 2, 10, 5, 6, 1, 8, 4, 3, 7), 0, "tied_critical_durations", [60, 120], 5.5, ["TP04"], ["TP05"]),
        (
            (0,) * 10,
            0,
            "no_positive_median",
            [],
            0,
            [f"TP{i:02d}" for i in range(1, 11)],
            [f"TP{i:02d}" for i in range(1, 11)],
        ),
    ],
)
def test_engineering_median_brackets_do_not_relabel_by_rank(
    tmp_path: Path,
    peaks: tuple[int, ...],
    duration_offset: int,
    status: str,
    critical: list[int],
    median_peak: float,
    lower: list[str],
    upper: list[str],
    mixed_grids: bool,
) -> None:
    patterns = _mixed_grid_patterns(tmp_path / "mixed.csv") if mixed_grids else PATTERNS
    config, _ = _config(tmp_path, patterns=patterns)
    result = run_design_batch(config, calculation_horizon_min=300)
    assert result.succeeded
    effective = _audit(result)
    routed: dict[str, Any] = json.loads(result.routed.to_json())
    by_id = {row["event_id"]: row for row in effective["members"]}
    # Deliberately distinguish source ordinal from peak rank in an analytical reporting control.
    for outcome in routed["outcomes"]:
        member = by_id[outcome["event_id"]]
        ordinal = cast("int", member["ensemble_order"])
        peak = peaks[ordinal - 1] + (duration_offset if member["duration_min"] == 120 else 0)
        for graph in outcome["hydrographs"]:
            graph["discharge_m3_s"] = [peak] * len(outcome["physical_time_hours"])
        for volume in routed["volumes"]:
            if volume["event_id"] == outcome["event_id"]:
                volume["physical_trapezoidal_volume_m3"] = peak * 18000
    report = summarize_deterministic_results(effective, routed, engineering_representative="lower_middle")
    assert all(row["comparable_across_durations"] is not mixed_grids for row in report.data["critical_durations"])
    assert all(row["selected_duration_min"] is None for row in report.data["critical_durations"])
    for row in report.data["engineering_selection"]:
        assert row["status"] == status
        assert row["critical_durations_min"] == critical
        assert row["critical_median_peak_m3_s"] == median_peak
        cell = row["duration_populations"][1]
        assert [member["tp_label"] for member in cell["lower_middle"]] == lower
        assert [member["tp_label"] for member in cell["upper_middle"]] == upper
        expected_event_id = cell["lower_middle"][0]["event_id"] if status == "selected_engineering_only" else None
        assert row["adopted_event_id"] == expected_event_id
        assert row["native_selection_status"] == "unverified"
    upper_report = summarize_deterministic_results(effective, routed, engineering_representative="upper_middle")
    for row in upper_report.data["engineering_selection"]:
        if status == "selected_engineering_only":
            assert row["adopted_event_id"] == row["duration_populations"][1]["upper_middle"][0]["event_id"]
        else:
            assert row["adopted_event_id"] is None


def _design_peak_control(
    tmp_path: Path, duration_peaks: dict[int, tuple[float, ...]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    config, _ = _config(tmp_path)
    result = run_design_batch(config, calculation_horizon_min=300)
    effective = _audit(result)
    routed: dict[str, Any] = json.loads(result.routed.to_json())
    members = {row["event_id"]: row for row in effective["members"]}
    volumes = {row["event_id"]: row for row in routed["volumes"]}
    for outcome in routed["outcomes"]:
        event_id = outcome["event_id"]
        member = members[event_id]
        ordinal = cast("int", member["ensemble_order"])
        peak = duration_peaks[member["duration_min"]][ordinal - 1]
        outcome["hydrographs"][0]["discharge_m3_s"] = [peak] * len(outcome["physical_time_hours"])
        volumes[event_id]["physical_trapezoidal_volume_m3"] = peak * 18000
    return effective, routed


def test_independent_engineering_statistic_representative_and_ranking(tmp_path: Path) -> None:
    effective, routed = _design_peak_control(
        tmp_path,
        {
            60: (11, 2, 100, 4, 10, 0, 13, 1, 3, 12),
            120: (10, 2, 11, 6, 7, 0, 9, 1, 6, 8),
        },
    )
    diagnostic = summarize_deterministic_results(effective, routed)
    assert "engineering_selection" not in diagnostic.data
    statistics: dict[EngineeringStatistic, tuple[float, float]] = {
        "mean": (15.6, 6),
        "median": (7, 6.5),
        "median_lower": (4, 6),
        "median_upper": (10, 7),
    }
    policies: tuple[EngineeringRepresentative, ...] = (
        "none",
        "nearest_lower",
        "nearest_upper",
        "at_or_below",
        "at_or_above",
        "lower_middle",
        "upper_middle",
    )
    expected_representatives = {
        "mean": ((None, None), (13, 6), (13, 6), (13, 6), (100, 6), (4, 6), (10, 7)),
        "median": ((None, None), (4, 6), (10, 7), (4, 6), (10, 7), (4, 6), (10, 7)),
        "median_lower": ((None, None), (4, 6), (4, 6), (4, 6), (4, 6), (4, 6), (10, 7)),
        "median_upper": ((None, None), (10, 7), (10, 7), (10, 7), (10, 7), (4, 6), (10, 7)),
    }
    for statistic, values in statistics.items():
        for policy, representative_peaks in zip(policies, expected_representatives[statistic], strict=True):
            rankings: tuple[EngineeringCriticalRanking, ...] = (
                ("statistic",) if policy == "none" else ("statistic", "representative")
            )
            for ranking in rankings:
                expected_ranking = values if ranking == "statistic" else representative_peaks
                maximum = max(peak for peak in expected_ranking if peak is not None)
                critical = (60, 120)[expected_ranking.index(maximum)]
                record = select_engineering_design(
                    diagnostic, statistic=statistic, representative=policy, critical_ranking=ranking
                )[0]
                populations = record["duration_populations"]
                assert tuple(row["statistic_peak_m3_s"] for row in populations) == values
                assert tuple(row["representative_peak_m3_s"] for row in populations) == representative_peaks
                assert tuple(row["critical_ranking_peak_m3_s"] for row in populations) == expected_ranking
                assert record["critical_durations_min"] == [critical]
                assert record["critical_ranking_peak_m3_s"] == maximum
                assert record["native_selection_status"] == "unverified"
                candidates = populations[expected_ranking.index(maximum)]["representative_candidates"]
                if len(candidates) == 1:
                    assert record["status"] == "selected_engineering_only"
                    assert record["adopted_event_id"] == candidates[0]["event_id"]
                else:
                    assert record["adopted_event_id"] is None
                    assert record["status"] == (
                        "tied_representative_candidates" if candidates else "selected_duration_only"
                    )
                    assert [candidate["tp_label"] for candidate in candidates] in ([], ["TP04", "TP09"])
    with pytest.raises(ResultSummaryError, match="requires a representative policy"):
        select_engineering_design(diagnostic, representative="none", critical_ranking="representative")


def test_reference_peaks_reverse_critical_duration_with_representative_ranking(tmp_path: Path) -> None:
    effective, routed = _design_peak_control(tmp_path, {60: (0, 1, 2, 3, 4, 8, 9, 10, 11, 32), 120: (5,) * 10})
    diagnostic = summarize_deterministic_results(effective, routed)
    expected: dict[EngineeringStatistic, float] = {"mean": 8, "median": 6, "median_lower": 4, "median_upper": 8}
    for statistic, value in expected.items():
        selections = select_engineering_design(diagnostic, statistic=statistic)
        assert all(row["duration_populations"][0]["statistic_peak_m3_s"] == value for row in selections)
    by_statistic = select_engineering_design(diagnostic, statistic="median", representative="nearest_lower")[0]
    by_representative = select_engineering_design(
        diagnostic,
        statistic=PeakStatistic.MEDIAN,
        representative=RepresentativePolicy.NEAREST_LOWER,
        critical_ranking=CriticalRanking.REPRESENTATIVE,
    )[0]
    assert by_statistic["critical_durations_min"] == [60]
    assert by_statistic["adopted_tp_label"] == "TP05"
    assert by_representative["critical_durations_min"] == [120]
    assert by_representative["status"] == "tied_representative_candidates"
    assert by_representative["adopted_event_id"] is None
    assert len(by_representative["duration_populations"][1]["representative_candidates"]) == 10


def test_representative_nearest_uses_rounded_median_as_tie(tmp_path: Path) -> None:
    effective, routed = _design_peak_control(
        tmp_path, {60: (0.0, 0.1, 0.2, 1.0, 1.1, 1.2, 1.3, 2.0, 3.0, 4.0), 120: (0.0,) * 10}
    )
    diagnostic = summarize_deterministic_results(effective, routed)
    lower = select_engineering_design(diagnostic, representative="nearest_lower")
    upper = select_engineering_design(diagnostic, representative="nearest_upper")
    assert all(row["adopted_tp_label"] == "TP05" for row in lower)
    assert all(row["adopted_tp_label"] == "TP06" for row in upper)


def test_public_design_recipe_and_relocated_input_identity(tmp_path: Path) -> None:
    output = tmp_path / "workflow"
    process = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(EXAMPLES / "deterministic_design_workflow.py"),
            str(output),
            "--initial-loss-mm",
            "3",
            "--continuing-loss-mm-per-hour",
            "2",
            "--representative",
            "upper_middle",
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    effective: dict[str, Any] = json.loads((output / "design.effective.json").read_text(encoding="utf-8"))
    routed: dict[str, Any] = json.loads((output / "design.json").read_text(encoding="utf-8"))
    exports: list[dict[str, Any]] = json.loads((output / "export-index.json").read_text(encoding="utf-8"))
    assert effective["expected_population"] == effective["prepared_population"] == 20
    assert routed["completed_event_count"] == 20
    assert effective["selection"]["preburst_percentile"] == 50
    assert effective["selection"]["storm_loss_source"] == "project"
    assert len(exports) == 2
    assert sum(row["adopted"] for row in exports) == 1
    adopted = next(row for row in exports if row["adopted"])
    assert f"adopted TP={adopted['tp_label']}; event ID={adopted['event_id']}" in process.stdout
    members = {row["event_id"]: row for row in effective["members"]}
    outcomes = {row["event_id"]: row for row in routed["outcomes"]}
    for export in exports:
        event_id = export["event_id"]
        member = members[event_id]
        outcome = outcomes[event_id]
        label = member["tp_label"]
        assert export["tp_label"] == label == export["plot_legend"]
        assert label in export["hydrograph_csv"]
        assert label in export["gross_rainfall_csv"]
        assert export["tp_source_sha256"] == member["tp_source_sha256"]
        assert Decimal(member["loss"]["storm_initial_loss_mm"]) == Decimal(3)
        assert Decimal(member["loss"]["continuing_loss_mm_per_hour"]) == Decimal(2)
        assert member["engine_loss_application"] == "once_by_selected_engine"
        assert member["calculation_end_seconds"] == 18000
        graph = next(graph for graph in outcome["hydrographs"] if graph["print_id"] == export["site_id"])
        with (output / export["hydrograph_csv"]).open(encoding="utf-8") as handle:
            hydrograph = list(csv.DictReader(handle))
        assert [row["Time_hours"] for row in hydrograph] == outcome["physical_time_hours"]
        assert [float(row["Discharge_m3_s"]) for row in hydrograph] == graph["discharge_m3_s"]
        with (output / export["gross_rainfall_csv"]).open(encoding="utf-8") as handle:
            rain = list(csv.DictReader(handle))
        depths = [Decimal(value) for value in member["prepared_gross_increments_mm"]]
        assert [Decimal(row[label]) for row in rain[1 : 1 + len(depths)]] == depths
        assert [Decimal(row["Time_hours"]) * 3600 for row in rain[: len(depths) + 1]] == member["time_edges_seconds"]
    relocated = output.rename(tmp_path / "relocated")
    rerun = run_design_batch(relocated / "design-config.json", calculation_horizon_min=300)
    assert rerun.succeeded
    assert [
        (row["event_id"], row["tp_label"], row["original_tp_id"], row["tp_source_sha256"])
        for row in _audit(rerun)["members"]
    ] == [
        (row["event_id"], row["tp_label"], row["original_tp_id"], row["tp_source_sha256"])
        for row in effective["members"]
    ]


def _write_mixed_grid_receipt(output: Path, routed: dict[str, Any], exports: list[dict[str, Any]]) -> None:
    """Compare actual report and full routed arrays from source and installed wheel."""
    receipt = os.environ.get("PYRORB_DESIGN_GRID_RECEIPT")
    if receipt is None:
        return
    files = ["summary.analysis.csv", "summary.analysis.txt", "export-index.json"]
    files.extend(export[key] for export in exports for key in ("hydrograph_csv", "gross_rainfall_csv"))
    report: dict[str, Any] = json.loads((output / "summary.analysis.json").read_text(encoding="utf-8"))
    # Original source locators depend on the temporary directory. Do not
    # compare those locators or environment provenance as numerical results.
    payload = {
        "engineering_selection": report["engineering_selection"],
        "critical_durations": report["critical_durations"],
        "outcomes": [
            {key: outcome[key] for key in ("event_id", "status", "physical_time_hours", "hydrographs")}
            for outcome in routed["outcomes"]
        ],
        "volumes": routed["volumes"],
        "files": {name: hashlib.sha256((output / name).read_bytes()).hexdigest() for name in files},
    }
    with Path(receipt).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n")


def test_public_mixed_grid_design_recipe(tmp_path: Path) -> None:
    # Use the existing recipe, with separate synthetic sources beside the copy.
    # The explicit fixed-step preburst profile is not changed or resampled.
    sources = tmp_path / "sources"
    sources.mkdir()
    script = sources / "deterministic_design_workflow.py"
    for name in (script.name, MODEL.name, IFD.name, "arr-complete-storm-config.json"):
        copyfile(EXAMPLES / name, sources / name)
    _mixed_grid_patterns(sources / PATTERNS.name)
    output = tmp_path / "workflow"
    process = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(script),
            str(output),
            "--initial-loss-mm",
            "3",
            "--continuing-loss-mm-per-hour",
            "2",
            "--representative",
            "upper_middle",
            "--loss-mode",
            "project_il_cl",
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    report: dict[str, Any] = json.loads((output / "summary.analysis.json").read_text(encoding="utf-8"))
    routed: dict[str, Any] = json.loads((output / "design.json").read_text(encoding="utf-8"))
    exports: list[dict[str, Any]] = json.loads((output / "export-index.json").read_text(encoding="utf-8"))
    assert all(not row["comparable_across_durations"] for row in report["critical_durations"])
    assert all(row["selected_duration_min"] is None for row in report["critical_durations"])
    outcomes = {row["event_id"]: row for row in routed["outcomes"]}
    assert len(outcomes) == routed["completed_event_count"] == 20
    assert {len(row["physical_time_hours"]) for row in outcomes.values()} == {11, 21}
    assert all(Decimal(row["physical_time_hours"][-1]) == 5 for row in outcomes.values())
    selection = report["engineering_selection"]
    assert all(row["status"] == "selected_engineering_only" for row in selection)
    assert len(exports) == 2
    adopted = next(row for row in exports if row["adopted"])
    assert adopted["event_id"] == selection[0]["adopted_event_id"]
    for export in exports:
        outcome = outcomes[export["event_id"]]
        graph = next(graph for graph in outcome["hydrographs"] if graph["print_id"] == export["site_id"])
        with (output / export["hydrograph_csv"]).open(encoding="utf-8") as handle:
            hydrograph = list(csv.DictReader(handle))
        assert [row["Time_hours"] for row in hydrograph] == outcome["physical_time_hours"]
        assert [float(row["Discharge_m3_s"]) for row in hydrograph] == graph["discharge_m3_s"]
        assert (output / export["gross_rainfall_csv"]).is_file()
    _write_mixed_grid_receipt(output, routed, exports)


def _recifd_config(directory: Path) -> tuple[Path, dict[str, Any]]:
    project = _project(directory)
    ifd = directory / "recifd.json"
    patterns = directory / "patterns.csv"
    ifd.write_bytes((LEGACY.parent / "2026v1-minimal.json").read_bytes())
    patterns.write_bytes(PATTERNS.read_bytes())
    data: dict[str, Any] = {
        "format": "python-runoff-routing-arr2026-explicit-design",
        "schema_version": 1,
        "project": project.name,
        "recifd": {
            "path": ifd.name,
            "sha256": hashlib.sha256(ifd.read_bytes()).hexdigest(),
            "dataset_name": "Default Current (2030) Baseline",
            "baseline": "current_2030",
            "depth_basis": "point_depth_as_exported_mm",
            "climate_policy": "AS_EXPORTED_NO_FURTHER_UPLIFT",
            "arf_policy": "published_book2_once",
            "applicability_reference": "authored synthetic point rainfall and equation control",
        },
        "temporal_patterns": patterns.name,
        "pattern_kind": "point",
        "temporal_region": "SyntheticPoint",
        "tp_cell": {
            "sha256": hashlib.sha256(patterns.read_bytes()).hexdigest(),
            "area_bin": None,
            "aep_band": "rare",
            "event_ids": [f"{number:04d}" for number in range(1, 11)],
            "applicability_reference": "authored synthetic explicitly declared cohort",
        },
        "arf_region": "South-West Western Australia",
        "catchment_area_km2": "2",
        "durations_min": [60],
        "aep_labels": ["1% AEP"],
        "dry_tail_min": 120,
        "engine": "python-cmd",
        "numerical_profile": "cmd-6.44",
        "loss": {
            "mode": "project_il_cl",
            "basis": "adopted_burst_no_preburst",
            "applicability_reference": "authored synthetic adopted burst losses",
        },
    }
    config = directory / "design-config.json"
    _write_config(config, data)
    return config, data


def _recifd_receipt(directory: Path, paths: tuple[Path, ...]) -> None:
    receipt = os.environ.get("PYRORB_RECIFD_RECEIPT")
    if receipt is None:
        return
    hashes: dict[str, str] = {}
    for path in paths:
        contents = path.read_bytes()
        if path.name in ("design.effective.json", "design.analysis.json"):
            # Only the known absolute locators differ across isolated runs.
            obj: dict[str, Any] = json.loads(contents)
            sources = obj["source_files"]
            for key, name in (
                ("design_config", "design-config.json"),
                ("project", "project.json"),
                ("recifd", "recifd.json"),
                ("temporal_patterns", "patterns.csv"),
            ):
                assert sources[key]["path"] == str(directory / name)
                sources[key]["path"] = name
            member = sources["temporal_patterns"]["members"][0]
            assert member["locator"] == str(directory / "patterns.csv")
            member["locator"] = "patterns.csv"
            contents = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
        hashes[path.name] = hashlib.sha256(contents).hexdigest()
    with Path(receipt).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(hashes, sort_keys=True, indent=2) + "\n")


def test_explicit_recifd_single_cell_reports_and_replay(tmp_path: Path) -> None:
    config, data = _recifd_config(tmp_path)
    result = run_design_batch(config, calculation_horizon_min=180)
    assert result.succeeded
    effective = _audit(result)
    assert effective["format"] == "python-runoff-routing-arr2026-effective-events"
    assert effective["expected_population"] == effective["prepared_population"] == 10
    assert effective["source_files"]["recifd"]["baseline"] == "current_2030"
    assert effective["source_files"]["recifd"]["sha256"] == data["recifd"]["sha256"]
    assert "PointTP" in effective["source_files"]["recifd"]["unprocessed_layers"]
    assert effective["source_files"]["recifd"]["climate_policy"] == "AS_EXPORTED_NO_FURTHER_UPLIFT"
    assert "bom_ifd" not in effective["source_files"]
    factor = calculate_arr2019_arf(
        catchment_area_km2=Decimal(2),
        duration_min=60,
        aep_percent=Decimal(1),
        coefficients=published_coefficients("South-West Western Australia"),
    ).factor
    paths = write_design_outputs(tmp_path / "design", result)
    for number, record in enumerate(effective["members"], start=1):
        assert record["tp_label"] == f"TP{number:02d}"
        assert record["original_tp_id"] == f"{number:04d}"
        assert Decimal(record["raw_gross_total_mm"]) == 70
        assert Decimal(record["arf_factor"]) == factor
        assert Decimal(record["source_ifd_depth_mm"]) == 70
        assert Decimal(record["areal_total_mm"]) == sum(
            (Decimal(value) * factor for value in record["raw_gross_increments_mm"]), Decimal(0)
        )
        assert record["loss"]["loss_basis"] == "adopted_burst"
        assert record["loss"]["preburst_applied_depth_mm"] == "0"
        assert record["effective_losses"] is None
        assert record["calculation_end_seconds"] == 10800
        rainfall = build_design_tuflow_rainfall(result, record["event_id"], use_tp_label=True)
        assert rainfall.columns == (record["tp_label"],)
        assert rainfall.time_edges_seconds == (0, 1800, 3600)
        assert rainfall.totals_mm == (Decimal(record["prepared_gross_total_mm"]),)
        export = tmp_path / f"{record['tp_label']}-gross.csv"
        rainfall.write_csv(export)
        paths = (*paths, export)
    replay = run_project_events(
        tmp_path / "project.json",
        load_event_request(tmp_path / "design.events.json"),
        selection=EngineSelection.for_engine("python-cmd"),
    )
    assert replay.outcomes == result.routed.outcomes
    summary = read_deterministic_results(
        tmp_path / "design.effective.json",
        tmp_path / "design.json",
        engineering_representative="upper_middle",
    )
    assert summary.data["format"] == "python-runoff-routing-arr2026-result-summary"
    assert summary.data["software_population_complete"]
    assert summary.data["native_reference_profile_candidate"] is None
    assert summary.data["selection_qualification"] == "unverified"
    assert summary.data["recifd_source_admission"] == effective["selection"]["recifd_source_admission"]
    paths = (*paths, *write_summary(tmp_path / "design", summary))
    _recifd_receipt(tmp_path, paths)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("baseline", "historical_1961_1990"),
        ("sha256", "a" * 64),
        ("climate_policy", "additional_uplift"),
        ("depth_basis", "already_areal"),
        ("arf_policy", "apply_twice"),
        ("applicability_reference", ""),
    ],
)
def test_recifd_requires_matching_baseline_and_source_admission(tmp_path: Path, field: str, value: str) -> None:
    path, data = _recifd_config(tmp_path)
    data["recifd"][field] = value
    _write_config(path, data)
    with pytest.raises(DesignConfigError):
        run_design_batch(path)


def test_recifd_uses_explicit_cell_not_legacy_bin_or_subset(tmp_path: Path) -> None:
    path, data = _recifd_config(tmp_path)
    # Different source frequency label: accepted only through its explicitly
    # declared cell, never mapped from the AEP by the ARR2019 selector.
    patterns = tmp_path / "patterns.csv"
    patterns.write_bytes(patterns.read_bytes().replace(b",rare,", b",intermediate,"))
    data["tp_cell"]["sha256"] = hashlib.sha256(patterns.read_bytes()).hexdigest()
    data["tp_cell"]["aep_band"] = "intermediate"
    _write_config(path, data)
    accepted = run_design_batch(path)
    assert accepted.succeeded
    assert _audit(accepted)["members"][0]["tp_aep_band"] == "intermediate"
    data["tp_cell"]["event_ids"].reverse()
    _write_config(path, data)
    rejected = run_design_batch(path)
    assert not rejected.succeeded
    assert _audit(rejected)["prepared_population"] == 0


def test_recifd_missing_areal_members_never_fall_back_to_point(tmp_path: Path) -> None:
    path, data = _recifd_config(tmp_path)
    patterns = tmp_path / "patterns.csv"
    patterns.write_bytes(
        b"EventID,Duration,TimeStep,Region,Area,AEP,Increments\n0001,60,30,SyntheticPoint,100,rare,10,90\n"
    )
    data["pattern_kind"] = "areal"
    data["tp_cell"]["area_bin"] = "100"
    data["tp_cell"]["sha256"] = hashlib.sha256(patterns.read_bytes()).hexdigest()
    _write_config(path, data)
    rejected = run_design_batch(path)
    assert not rejected.succeeded
    assert _audit(rejected)["cells"][0]["expected_count"] == 10
    assert _audit(rejected)["prepared_population"] == 0


def test_recifd_requires_explicit_burst_loss_and_exact_percent_label(tmp_path: Path) -> None:
    path, data = _recifd_config(tmp_path)
    data["aep_labels"] = ["1 in 100"]
    _write_config(path, data)
    with pytest.raises(DesignConfigError, match="exact percentage label"):
        run_design_batch(path)
    data["aep_labels"] = ["1% AEP"]
    data["loss"] = {"mode": "legacy_complete_storm"}
    _write_config(path, data)
    with pytest.raises(DesignConfigError, match="adopted burst"):
        run_design_batch(path)


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("source_files", "recifd"), None),
        (("selection", "recifd_source_admission"), None),
        (("selection", "recifd_source_admission", "declared_source_order_event_ids"), [f"other{i}" for i in range(10)]),
        (("selection", "recifd_source_admission", "ifd_source_sha256"), "a" * 64),
        (("source_files", "recifd", "baseline"), "native"),
        (("source_files", "recifd", "point_depth_applicability_reference"), ""),
        (("selection", "recifd_source_admission", "loss_basis"), "storm_il"),
        (("cells", 0, "selection_policy"), "ARR2019_BOOK2_5_9_REGIONAL_V1"),
        (("members", 0, "ifd_source_sha256"), "b" * 64),
        (("members", 0, "tp_source_sha256"), "c" * 64),
        (("members", 0, "tp_area_bin"), "100"),
    ],
)
def test_recifd_summary_rejects_unbound_admission(
    tmp_path: Path, path: tuple[str | int, ...], replacement: object
) -> None:
    config, _ = _recifd_config(tmp_path)
    result = run_design_batch(config)
    assert result.succeeded
    effective: dict[str, Any] = json.loads(json.dumps(result.effective))
    parent: Any = effective
    for key in path[:-1]:
        parent = parent[key]
    if replacement is None:
        del parent[path[-1]]
    else:
        parent[path[-1]] = replacement
    with pytest.raises(ResultSummaryError, match="RecIFD"):
        summarize_deterministic_results(
            effective, json.loads(result.routed.to_json()), engineering_representative="upper_middle"
        )


def test_recifd_failed_cell_remains_reportable_but_not_selectable(tmp_path: Path) -> None:
    config, data = _recifd_config(tmp_path)
    data["tp_cell"]["event_ids"].reverse()
    _write_config(config, data)
    result = run_design_batch(config)
    assert not result.succeeded
    summary = summarize_deterministic_results(
        _audit(result), json.loads(result.routed.to_json()), engineering_representative="upper_middle"
    )
    assert not summary.data["software_population_complete"]
    assert summary.data["engineering_selection"][0]["status"] == "ineligible_population"


def _track_cell_arf(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, Decimal]]:
    calls: list[tuple[int, Decimal]] = []

    def tracked(
        *,
        catchment_area_km2: Decimal,
        duration_min: int,
        aep_percent: Decimal,
        coefficients: ARFCoefficients | None = None,
    ) -> ARFResult:
        calls.append((duration_min, aep_percent))
        return calculate_arr2019_arf(
            catchment_area_km2=catchment_area_km2,
            duration_min=duration_min,
            aep_percent=aep_percent,
            coefficients=coefficients,
        )

    monkeypatch.setattr(arr_design_batch, "calculate_arr2019_arf", tracked)
    return calls


def _uncached_cell_arf(config: DesignConfig, selection: TemporalPatternSelection) -> Callable[[], ARFResult]:
    """Test oracle: the original per-member evaluation at the original call site."""

    def evaluate() -> ARFResult:
        return arr_design_batch.calculate_arr2019_arf(
            catchment_area_km2=config.catchment_area_km2,
            duration_min=selection.duration_min,
            aep_percent=selection.aep_percent,
            coefficients=published_coefficients(config.arf_region),
        )

    return evaluate


def _fixed_cell_test_config(tmp_path: Path, mode: str) -> Path:
    if mode == "recifd":
        path, _ = _recifd_config(tmp_path)
    elif mode == "complete":
        path, _ = _complete_config(tmp_path)
    else:
        path, data = _config(tmp_path)
        if mode == "written":
            data.update(durations_min=[60], aep_labels=["1%"], rainfall_preparation="published_arf_stm_2dp")
            _write_config(path, data)
    return path


@pytest.mark.parametrize(("mode", "cells"), [("bom", 4), ("recifd", 1), ("written", 1), ("complete", 1)])
def test_fixed_design_cell_reuses_factor_with_exact_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, cells: int
) -> None:
    config = _fixed_cell_test_config(tmp_path, mode)
    calls = _track_cell_arf(monkeypatch)
    candidate = run_design_batch(config)
    assert candidate.succeeded
    assert len(calls) == cells
    assert len(set(calls)) == cells
    candidate_paths = write_design_outputs(tmp_path / "cached", candidate)
    calls.clear()
    monkeypatch.setattr(arr_design_batch, "_cell_arf_evaluator", _uncached_cell_arf)
    reference = run_design_batch(config)
    assert reference.succeeded
    assert len(calls) == cells * 10
    assert len(set(calls)) == cells
    reference_paths = write_design_outputs(tmp_path / "scalar", reference)
    candidate_bytes = tuple(path.read_bytes() for path in candidate_paths)
    reference_bytes = tuple(path.read_bytes() for path in reference_paths)
    assert candidate_bytes == reference_bytes
    assert candidate.effective == reference.effective
    assert candidate.event_request == reference.event_request
    for record in _audit(candidate)["members"]:
        event_id = record["event_id"]
        candidate_rainfall = build_design_tuflow_rainfall(candidate, event_id)
        reference_rainfall = build_design_tuflow_rainfall(reference, event_id)
        assert candidate_rainfall.to_csv() == reference_rainfall.to_csv()


@pytest.mark.parametrize("bad_member", [1, 6])
def test_fixed_design_cell_retains_gross_refusal_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_member: int
) -> None:
    config, data = _config(tmp_path)
    data.update(durations_min=[60], aep_labels=["1%"])
    _write_config(config, data)
    calls = _track_cell_arf(monkeypatch)
    original = arr_design_batch.storm_from_bom
    visited: list[str] = []

    def guarded(
        source: BoMIFD,
        probability: BoMProbability,
        pattern_set: PatternSet,
        pattern: Pattern,
        *,
        convert_intensity: bool = False,
    ) -> RawHyetograph:
        visited.append(pattern.event_id)
        if len(visited) == bad_member:
            message = "Synthetic invalid gross rainfall"
            raise ARRFormatError(message)
        return original(source, probability, pattern_set, pattern, convert_intensity=convert_intensity)

    monkeypatch.setattr(arr_design_batch, "storm_from_bom", guarded)
    rejected = run_design_batch(config)
    assert not rejected.succeeded
    assert not rejected.routed.outcomes
    assert len(visited) == bad_member
    assert len(calls) == (0 if bad_member == 1 else 1)
    assert _audit(rejected)["cells"][0]["error"] == "Synthetic invalid gross rainfall"
    visited.clear()
    calls.clear()
    monkeypatch.setattr(arr_design_batch, "_cell_arf_evaluator", _uncached_cell_arf)
    reference = run_design_batch(config)
    assert rejected.effective == reference.effective
    assert rejected.event_request == reference.event_request
    assert len(visited) == bad_member
    assert len(calls) == bad_member - 1


@pytest.mark.parametrize("change", ["precision", "sticky", "trap"])
def test_fixed_design_cell_retains_decimal_context_behaviour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    config, data = _config(tmp_path)
    data.update(durations_min=[60], aep_labels=["1%"])
    _write_config(config, data)
    calls = _track_cell_arf(monkeypatch)
    original = arr_design_batch.storm_from_bom
    visited = 0

    def changing(
        source: BoMIFD,
        probability: BoMProbability,
        pattern_set: PatternSet,
        pattern: Pattern,
        *,
        convert_intensity: bool = False,
    ) -> RawHyetograph:
        nonlocal visited
        visited += 1
        gross = original(source, probability, pattern_set, pattern, convert_intensity=convert_intensity)
        if visited == 2:
            context = getcontext()
            if change == "precision":
                context.prec -= 1
            elif change == "sticky":
                context.clear_flags()
            else:
                context.traps[Inexact] = True
        return gross

    monkeypatch.setattr(arr_design_batch, "storm_from_bom", changing)
    with localcontext() as candidate_context:
        candidate = run_design_batch(config)
        candidate_flags = dict(candidate_context.flags)
    assert len(calls) == 2
    visited = 0
    calls.clear()
    monkeypatch.setattr(arr_design_batch, "_cell_arf_evaluator", _uncached_cell_arf)
    with localcontext() as reference_context:
        reference = run_design_batch(config)
        reference_flags = dict(reference_context.flags)
    assert candidate.effective == reference.effective
    assert candidate.event_request == reference.event_request
    assert candidate.routed.to_json() == reference.routed.to_json()
    assert candidate_flags == reference_flags


def test_engineering_float64_design_version_replay_and_cmd_refusal(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data.update(
        schema_version=2,
        engine="python",
        numerical_profile="engineering-v1",
        durations_min=[60],
        aep_labels=["1%"],
    )
    _write_config(config, data)
    direct = run_design_batch(config)
    assert direct.succeeded
    assert direct.event_request["schema_version"] == 2
    assert _audit(direct)["selection"]["preparation_profile"] == "float64/1"
    request = tmp_path / "direct-events.json"
    request.write_text(json.dumps(direct.event_request), encoding="utf-8")
    events = load_event_request(request)
    assert all(isinstance(event, PreparedProjectEvent) for event in events)
    project = Path(str(data["project"]))
    engineering = EngineSelection.for_engine("python")
    replay = run_project_events(project, events, selection=engineering)
    assert replay == direct.routed
    summary = summarize_deterministic_results(direct.effective, json.loads(direct.routed.to_json()))
    assert summary.data["engine"] == "python"
    assert summary.data["software_population_complete"]
    assert summary.data["preparation_profile"] == "float64/1"
    wrong = run_project_events(project, events)
    assert not wrong.succeeded
    assert all(outcome.status == "unsupported_feature" for outcome in wrong.outcomes)
    first = events[0]
    assert isinstance(first, PreparedProjectEvent)
    mismatch = replace(first, source_model_sha256="0" * 64)
    failed = run_project_events(project, (mismatch,), selection=engineering)
    assert failed.outcomes[0].status == "invalid_input"
    exported = build_design_tuflow_rainfall(direct, first.event_id)
    assert exported.totals_mm == (sum((Decimal(repr(value)) for value in first.rainfall_mm), Decimal(0)),)
    data["schema_version"] = 1
    _write_config(config, data)
    previous = run_design_batch(config)
    assert previous.succeeded
    assert previous.event_request["schema_version"] == 1
    for old, new in zip(previous.routed.outcomes, direct.routed.outcomes, strict=True):
        assert old.physical_time_hours == new.physical_time_hours
        assert len(old.hydrographs) == len(new.hydrographs)
        for old_graph, new_graph in zip(old.hydrographs, new.hydrographs, strict=True):
            assert new_graph.discharge_m3_s == pytest.approx(old_graph.discharge_m3_s, rel=1e-5, abs=1e-8)


def test_engineering_float64_design_rejects_unqualified_contracts(tmp_path: Path) -> None:
    config, data = _config(tmp_path)
    data["schema_version"] = 2
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="requires python"):
        run_design_batch(config)
    data.update(engine="python", numerical_profile="engineering-v1", rainfall_preparation="published_arf_stm_2dp")
    _write_config(config, data)
    with pytest.raises(DesignConfigError, match="requires float64/1"):
        run_design_batch(config)


@pytest.mark.parametrize(
    ("preburst_mm", "basis", "expected_depth", "expected_prefix"),
    [
        ("2", "as_exported_depth", 2.0, 0.0),
        ("3", "as_exported_depth", 3.0, 0.0),
        ("7", "as_exported_depth", 7.0, 3.0),
        ("7", "ratio_x_areal_reduced_design_depth", 12.24, 8.24),
    ],
)
def test_engineering_float64_complete_storm(
    tmp_path: Path, preburst_mm: str, basis: str, expected_depth: float, expected_prefix: float
) -> None:
    config, data = _complete_config(tmp_path, preburst_mm=preburst_mm)
    cast("dict[str, object]", data["loss"])["depth_basis"] = basis
    data.update(schema_version=2, engine="python", numerical_profile="engineering-v1")
    _write_config(config, data)
    direct = run_design_batch(config)
    assert direct.succeeded
    member = _audit(direct)["members"][0]
    assert member["loss"]["preburst_percentile"] == 50
    assert member["loss"]["preburst_percentile_defaulted"] is True
    assert float(member["loss"]["preburst_applied_depth_mm"]) == pytest.approx(expected_depth)
    assert member["loss"]["burst_initial_loss_mm"] is None
    assert member["preburst_bins"] == 2
    assert member["burst_start_seconds"] == 3600
    assert member["time_edges_seconds"] == [0, 1800, 3600, 5400, 7200]
    assert member["calculation_end_seconds"] == 14400
    assert tuple(map(float, member["prepared_gross_increments_mm"])) == pytest.approx((expected_depth, 0.0, 1.2, 10.8))
    request = tmp_path / "complete-direct.events.json"
    request.write_text(json.dumps(direct.event_request), encoding="utf-8")
    events = load_event_request(request)
    first = events[0]
    assert isinstance(first, PreparedProjectEvent)
    assert first.initial_loss_mm == 3.0
    assert first.continuing_loss_mm_h == 2.0
    assert first.rainfall_mm == tuple(map(float, member["prepared_gross_increments_mm"]))
    assert first.calculation_increments == 8
    replay = run_project_events(Path(str(data["project"])), events, selection=EngineSelection.for_engine("python"))
    assert replay == direct.routed
    summary = summarize_deterministic_results(direct.effective, json.loads(direct.routed.to_json()))
    assert summary.data["software_population_complete"]
    assert summary.data["preparation_profile"] == "float64/1"
    boundary = build_design_tuflow_rainfall(direct, first.event_id)
    assert boundary.time_edges_seconds == (0, 1800, 3600, 5400, 7200)
    assert tuple(row.depths_mm[0] for row in boundary.rows[1:5]) == tuple(
        Decimal(repr(value)) for value in first.rainfall_mm
    )

    # Compare all hydrographs with the independently represented existing path.
    data["schema_version"] = 1
    _write_config(config, data)
    represented = run_design_batch(config)
    assert represented.succeeded
    for old, new in zip(represented.routed.outcomes, direct.routed.outcomes, strict=True):
        assert new.physical_time_hours == old.physical_time_hours
        assert len(new.hydrographs) == len(old.hydrographs)
        for old_graph, new_graph in zip(old.hydrographs, new.hydrographs, strict=True):
            assert new_graph.discharge_m3_s == pytest.approx(old_graph.discharge_m3_s, rel=1e-5, abs=1e-8)
    # Independent full-bin CL calculation for this one-km2, one-reach control.
    outcome = direct.routed.outcomes[0]
    diagnostics = outcome.python_diagnostics
    assert diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", diagnostics["rainfall_excess_mm"])[0]
    expected_first_burst = 0.0 if expected_depth < 3 else 0.2
    assert excess == pytest.approx((expected_prefix, 0.0, expected_first_burst, 9.8), abs=1e-12)
    discharge = outcome.hydrographs[0].discharge_m3_s
    volume = math.fsum((left + right) * 900 for left, right in pairwise(discharge))
    route_factor = cast("tuple[float, ...]", diagnostics["route_factors"])[0]
    terminal_storage = 3600 * 0.5 * route_factor * discharge[-1]
    assert volume + terminal_storage == pytest.approx(math.fsum(excess) * 1000, rel=1e-9, abs=1e-7)


def test_engineering_float64_complete_storm_grid_and_horizon(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path)
    data.update(schema_version=2, engine="python", numerical_profile="engineering-v1")
    _write_config(config, data)
    result = run_design_batch(config, calculation_horizon_min=270)
    assert result.succeeded
    assert _audit(result)["members"][0]["calculation_end_seconds"] == 16200
    assert not run_design_batch(config, calculation_horizon_min=180).succeeded
    profile = cast("dict[str, object]", cast("dict[str, object]", data["loss"])["preburst_profile"])
    profile["timestep_min"] = 60
    _write_config(config, data)
    refused = run_design_batch(config)
    assert not refused.succeeded
    assert _audit(refused)["prepared_population"] == 0
    assert "no resampling" in _audit(refused)["cells"][0]["error"]


def test_engineering_float64_complete_storm_source_losses(tmp_path: Path) -> None:
    config, data = _complete_config(tmp_path, preburst_mm="24")
    data.update(schema_version=2, engine="python", numerical_profile="engineering-v1")
    cast("dict[str, object]", data["loss"])["storm_loss_source"] = "arr"
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["loss"]["storm_loss_source"] == "arr"
    assert member["effective_storm"]["initial_loss_mm"] == "21.0"
    assert member["effective_storm"]["continuing_loss_mm_h"] == "2.0"
    diagnostics = result.routed.outcomes[0].python_diagnostics
    assert diagnostics is not None
    excess = cast("tuple[tuple[float, ...], ...]", diagnostics["rainfall_excess_mm"])[0]
    assert excess == pytest.approx((2.0, 0.0, 0.2, 9.8), abs=1e-12)


@pytest.mark.parametrize(
    ("duration", "area", "burst", "repeat", "prefix", "written_total"),
    [
        (360, "74.9", "76.8940833006486866", 4, "0.10 0.16 0.13 0.97", "81.05"),
        (720, "74.9", "98.17476138059546498", 2, "0.07 0.14 0.45 0.16 1.89", "103.48"),
        (720, "75", "98.1708587739631942", 2, "0.07 0.14 0.45 0.16 1.89", "103.47"),
        (720, "75.1", "98.1669599731406298", 6, "0.11 0.10 0.05 0.21 0.06 0.11 0.12 0.15", "103.47"),
        (1440, "100", "121.85", 3, "0.13 0.24 0.24 0.23 0.47 0.17 0.32", "128.43"),
    ],
)
def test_rorbwin_default_written_anchor(
    duration: int, area: str, burst: str, repeat: int, prefix: str, written_total: str
) -> None:
    selected = select_rorbwin_preburst_pattern(duration, Decimal(area), "inland")
    burst_weights = (Decimal("4.16"),) * 23 + (Decimal("4.32"),)
    effective_pb, weights, depth = selected.written_storm(duration, Decimal(burst), Decimal("0.054"), burst_weights)
    expected = tuple(Decimal(token) for token in prefix.split() for _ in range(repeat))
    assert depth == Decimal(written_total)
    assert selected.steps == len(expected)
    assert weights == (*expected, *burst_weights)
    assert effective_pb == depth * sum(expected) / sum(weights)


def test_native_default_refuses_unestablished_rows_and_grids() -> None:
    with pytest.raises(ARRFormatError, match="coastal-720"):
        select_rorbwin_preburst_pattern(720, Decimal("75.1"), "coastal")
    with pytest.raises(ARRFormatError, match="jordan-270"):
        select_rorbwin_preburst_pattern(270, Decimal(75), "inland")
    selected = select_rorbwin_preburst_pattern(720, Decimal(75), "coastal")
    assert selected.row_id == "jordan-720"
    with pytest.raises(ARRFormatError, match="grid"):
        selected.written_storm(720, Decimal(60), Decimal("0.054"), (Decimal(10),) * 10)
    assert selected.written_storm(720, Decimal("61.104"), Decimal(0), (Decimal(0),) * 23 + (Decimal(100),)) == (
        Decimal(0),
        (Decimal(0),) * 23 + (Decimal(100),),
        Decimal("61.10"),
    )


def test_rorbwin_first_ifd_column_policy_matches_written_storms(tmp_path: Path) -> None:
    ifd = tmp_path / "ifd.csv"
    ifd.write_text(
        IFD.read_text(encoding="utf-8").split("Duration,Duration in min,")[0]
        + "Duration,Duration in min,20%,3%\n12 hour,720,62.80,88.10\n",
        encoding="utf-8",
    )
    arr = tmp_path / "arr.txt"
    arr.write_text(
        LEGACY.read_text(encoding="utf-8")
        .replace("AEP(%),50,1,", "AEP(%),20,1,")
        .replace("120 (2.0),0.1 (0.001),1.0 (0.200),", "720 (12.0),0.75 (0.012),1.0 (0.200),"),
        encoding="utf-8",
    )
    patterns = tmp_path / "patterns.csv"
    burst = ",".join(["4.16"] * 23 + ["4.32"])
    patterns.write_text(
        "EventID,Duration,TimeStep,Region,Area,Increments\n"
        + "".join(f"{index:04},720,30,SyntheticAreal,100,{burst}\n" for index in range(1, 11)),
        encoding="utf-8",
    )
    config, data = _config(tmp_path, ifd=ifd, patterns=patterns)
    run = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(run, RunModel)
    catchment = replace(run.catchment, subareas=(replace(run.catchment.subareas[0], area_km2=Decimal("75.10")),))
    project = tmp_path / "first-column.json"
    write_project(project, Project("first_ifd_column", "explicit", EmbeddedRun(replace(run, catchment=catchment))))
    loss = {
        "mode": "legacy_complete_storm",
        "arr_txt": str(arr),
        "rorbwin_default_zone": "inland",
        "depth_basis": "ratio_x_areal_reduced_design_depth",
        "preburst_aep_policy": "rorbwin-652-first-ifd-column/1",
    }
    data.update(
        project=str(project),
        pattern_kind="areal",
        temporal_region="SyntheticAreal",
        catchment_area_km2="75.10",
        durations_min=[720],
        aep_labels=["3%", "20%"],
        loss=loss,
    )
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded, result.effective
    assert _audit(result)["selection"]["preburst_aep_policy"] == loss["preburst_aep_policy"]
    members = {row["aep_label"]: row for row in _audit(result)["members"] if row["ensemble_order"] == 1}
    for aep, written_total, basis, prefix in (
        ("20%", "59.99", "ratio_x_areal_reduced_design_depth", "0.03 0.02 0.01 0.05 0.01 0.02 0.03 0.03"),
        ("3%", "82.92", "ratio_x_first_ifd_point_depth", "0.02 0.02 0.01 0.04 0.01 0.02 0.02 0.03"),
    ):
        member = members[aep]
        assert member["loss"]["preburst_depth_basis"] == basis
        assert member["loss"]["preburst_ratio_aep_percent"] == "20"
        assert member["effective_storm"]["depths_mm"] == [written_total]
        assert member["effective_storm"]["percentages"] == [
            *(token for token in prefix.split() for _ in range(6)),
            *burst.split(","),
        ]
    assert members["3%"]["loss"]["rainfall_basis_total_mm"] == "62.80"
    assert Decimal(members["3%"]["rorbwin_default_preburst"]["nominal_preburst_depth_mm"]) == Decimal("0.7536")
    with pytest.raises(DesignConfigError, match="deterministic design policy"):
        arr_design_batch.read_arr_loss_config(config, loss)
    # The requested policy must survive even if no member can be prepared.
    data["dry_tail_min"] = 1
    _write_config(config, data)
    failed = run_design_batch(config)
    assert not failed.succeeded
    assert _audit(failed)["prepared_population"] == 0
    assert all(cell["status"] == "input_error" for cell in _audit(failed)["cells"])
    write_design_outputs(tmp_path / "failed-first-column", failed)
    effective = json.loads((tmp_path / "failed-first-column.effective.json").read_text(encoding="utf-8"))
    assert effective["selection"]["preburst_aep_policy"] == loss["preburst_aep_policy"]

    data["dry_tail_min"] = 120
    del loss["preburst_aep_policy"]
    _write_config(config, data)
    unchanged = run_design_batch(config)
    assert not unchanged.succeeded
    assert "preburst_aep_policy" not in _audit(unchanged)["selection"]
    unchanged_members = _audit(unchanged)["members"]
    assert unchanged_members[0]["aep_label"] == "3%"
    assert unchanged_members[0]["status"] == "input_error"
    assert unchanged_members[1]["effective_storm"] == members["20%"]["effective_storm"]


def test_automatic_default_deterministic_and_mc_use_same_written_storm(tmp_path: Path) -> None:
    patterns = tmp_path / "patterns.csv"
    weights = ",".join(["4.16"] * 23 + ["4.32"])
    patterns.write_text(
        "EventID,Duration,TimeStep,Region,AEP,Increments\n"
        + "".join(f"{index:04},360,15,SyntheticPoint,rare,{weights}\n" for index in range(1, 11)),
        encoding="utf-8",
    )
    ifd = tmp_path / "ifd.csv"
    ifd.write_text(
        IFD.read_text(encoding="utf-8").replace("1 hour,60,", "6 hour,360,").replace("2 hour,120,", "12 hour,720,"),
        encoding="utf-8",
    )
    config, data = _config(tmp_path, ifd=ifd, patterns=patterns)
    arr = tmp_path / "arr.txt"
    arr.write_text(
        LEGACY.read_text(encoding="utf-8").replace("60 (1.0),", "360 (6.0),").replace("1.020", "0.054"),
        encoding="utf-8",
    )
    model = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    catchment = replace(model.catchment, subareas=(replace(model.catchment.subareas[0], area_km2=Decimal(1)),))
    initial_loss = Decimal("0.65")
    losses = replace(model.parameters.losses[0], initial_loss_mm=initial_loss)
    model = replace(model, catchment=catchment, parameters=replace(model.parameters, losses=(losses,)))
    project = tmp_path / "native-pb-project.json"
    write_project(project, Project("native_pb", "explicit", EmbeddedRun(model)))
    data.update(
        project=str(project),
        catchment_area_km2="1",
        durations_min=[360],
        aep_labels=["1%"],
        loss={
            "mode": "legacy_complete_storm",
            "arr_txt": str(arr),
            "rorbwin_default_zone": "inland",
            "depth_basis": "ratio_x_areal_reduced_design_depth",
        },
    )
    _write_config(config, data)
    result = run_design_batch(config)
    assert result.succeeded
    member = _audit(result)["members"][0]
    assert member["loss"]["preburst_percentile"] == 50
    expected = member["rorbwin_default_preburst"]
    assert expected["row"] == "jordan-360"
    # Unity ARF; the written 5.44% prefix and 12.65 mm combined
    # depth put the represented preburst above IL, unlike the nominal depth.
    nominal = Decimal("0.648")
    represented = Decimal("12.65") * Decimal("5.44") / Decimal("105.44")
    assert nominal < initial_loss < represented
    assert Decimal(expected["nominal_preburst_depth_mm"]) == nominal
    assert Decimal(expected["written_effective_preburst_depth_mm"]) == represented
    assert Decimal(member["loss"]["preburst_applied_depth_mm"]) == represented
    assert Decimal(member["loss"]["preburst_above_storm_il_mm"]) == represented - initial_loss
    assert Decimal(member["effective_losses"]["initial_loss_mm"]) == initial_loss
    assert member["loss"]["burst_initial_loss_mm"] is None
    write_design_outputs(tmp_path / "native-pb", result)
    with (tmp_path / "native-pb.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows
    assert {Decimal(row["design_preburst_applied_depth_mm"]) for row in rows} == {represented}
    assert f"PB={represented} mm" in (tmp_path / "native-pb.txt").read_text(encoding="utf-8")

    selected = select_legacy_preburst_loss(
        read_arr_file(arr, legacy_profile="arr2016"),
        duration_min=360,
        aep_percent=Decimal(1),
        method="explicit_preburst",
    )
    materialiser = PreparedARRMaterialiser(
        model=model,
        pattern_set=read_pattern_file(patterns, kind="point"),
        bom_source_sha256=hashlib.sha256(ifd.read_bytes()).hexdigest(),
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="complete_storm",
        preburst_selection=selected,
        preburst_ratio_basis=True,
        rorbwin_default_zone="inland",
    )
    mc = materialiser.materialise(
        pattern_source_order=1,
        sample_id="s1",
        scenario_id="test",
        stratum_id="test",
        stratum_mass=Decimal("0.5"),
        stratum_size=1,
        rainfall_aep_percent=Decimal(1),
        gross_depth_mm=Decimal(12),
        storm_initial_loss_mm=initial_loss,
    )
    assert mc.preburst_depth_mm == represented
    assert mc.preburst_cell is not None
    assert MCPreburstCell.from_dict(mc.preburst_cell.to_dict()) == mc.preburst_cell
    assert mc.event.storm is not None
    assert mc.event.storm["preburst_bins"] == 16
    assert mc.event.losses is not None
    assert Decimal(str(mc.event.losses["initial_loss_mm"])) == initial_loss
    assert mc.original_tp_order == 1
    assert mc.probability_weight == Decimal("0.5")
    assert (
        mc.event.storm["percentages"]
        == cast("dict[str, Any]", result.event_request)["events"][0]["storm"]["percentages"]
    )


@pytest.mark.parametrize(
    ("duration", "burst_bins", "repeat", "expected"),
    [
        (60, 12, 3, "0.18 0.20 0.05 0.02 0.02 0.03 0.05 0.16 0.39 0.71"),
        (120, 24, 6, "0.06 0.01 0.12 0.03 0.02 0.10 0.55"),
        (180, 12, 1, "0.02 0.03 0.19 0.19 0.14 0.66 0.12 0.05 0.12 0.36 1.04 2.47"),
        (540, 18, 2, "0.19 0.32 0.25 1.94"),
        (2160, 36, 2, "0.19 0.37 0.54 0.12 0.20 0.27 0.34 0.34 0.33"),
        (2160, 18, 1, "0.39 0.73 1.07 0.25 0.40 0.55 0.68 0.67 0.66"),
        (2160, 12, 1, "0.75 1.44 0.45 0.75 1.02 1.00"),
        (2880, 24, 1, "0.11 0.70 1.09 1.86 1.63"),
        (4320, 24, 1, "0.60 4.80"),
    ],
)
def test_rorbwin_default_preview(duration: int, burst_bins: int, repeat: int, expected: str) -> None:
    selected = select_rorbwin_preburst_pattern(duration, Decimal("75.1"), "inland")
    burst = (Decimal(0),) * (burst_bins - 1) + (Decimal(100),)
    _, weights, _ = selected.written_storm(duration, Decimal(100), Decimal("0.054"), burst)
    assert weights[:-burst_bins] == tuple(Decimal(token) for token in expected.split() for _ in range(repeat))
    assert selected.steps_for_burst_bins(duration, burst_bins) == len(weights) - burst_bins


def test_rorbwin_default_rejects_incomplete_prefix_grid() -> None:
    selected = select_rorbwin_preburst_pattern(2160, Decimal("75.1"), "inland")
    burst = (Decimal(0),) * 8 + (Decimal(100),)
    with pytest.raises(ARRFormatError, match=r"No admitted .* grid"):
        selected.written_storm(2160, Decimal(100), Decimal("0.054"), burst)


def test_plot_engineering_selection_and_full_duration_members(tmp_path: Path) -> None:
    effective, routed = _design_peak_control(tmp_path, {60: tuple(range(10)), 120: tuple(range(10, 20))})
    summary = summarize_deterministic_results(effective, routed)
    first = summary.data["cell_sites"][0]
    site, aep = first["site_id"], first["aep_label"]
    boxes = duration_boxplots(summary, site, aep)
    assert boxes.series[1].y == tuple(range(10, 20))
    assert boxes.series[0].members == tuple(m["event_id"] for m in first["members"])
    selected = critical_hydrograph(effective, routed, site, aep, representative="upper_middle")
    assert set(selected.series[0].y) == {15}
    assert "120 min" in selected.title
    with pytest.raises(ValueError, match="No unique"):
        critical_hydrograph(effective, routed, site, aep, representative="none")
    first["complete_comparable_population"] = False
    with pytest.raises(ValueError, match="Incomplete"):
        duration_boxplots(summary, site, aep)


def test_compiled_replays_generated_uniform_direct_request(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    config, data = _config(tmp_path)
    data.update(
        schema_version=2, engine="python", numerical_profile="engineering-v1", durations_min=[60], aep_labels=["1%"]
    )
    _write_config(config, data)
    direct = run_design_batch(config)
    assert direct.succeeded
    request = tmp_path / "direct-events.json"
    request.write_text(json.dumps(direct.event_request), encoding="utf-8")
    events = load_event_request(request)
    project = Path(str(data["project"]))
    selection = EngineSelection.for_engine("python")
    compiled = run_project_events(project, events, selection=selection, reach_implementation="numba")
    assert compiled.succeeded
    for reference, candidate in zip(direct.routed.outcomes, compiled.outcomes, strict=True):
        assert candidate.event_id == reference.event_id
        assert candidate.model_sha256 == reference.model_sha256
        assert candidate.physical_time_hours == reference.physical_time_hours
        assert candidate.hydrographs == reference.hydrographs
        assert candidate.python_diagnostics == reference.python_diagnostics
        assert candidate.effective_inputs["reach_implementation"] == "numba"
        assert candidate.effective_inputs["reach_numba_version"] != "unavailable"
        assert "reach_implementation" not in reference.effective_inputs
    assert load_event_request(request) == events


def test_shared_midpoint_selection_retains_rounded_ties_and_source_events(tmp_path: Path) -> None:
    adjacent = math.nextafter(1.0, 2.0)
    effective, routed = _design_peak_control(tmp_path, {60: (0.1, 0.2) * 5, 120: (1.0, adjacent) * 5})
    diagnostic = summarize_deterministic_results(effective, routed)
    cases: tuple[tuple[EngineeringStatistic, EngineeringRepresentative, tuple[float, float]], ...] = (
        ("mean", "nearest_upper", (0.1, adjacent)),
        ("mean", "nearest_lower", (0.1, adjacent)),
        ("median", "nearest_upper", (0.2, 1.0)),
    )
    for statistic, rule, expected in cases:
        record = select_engineering_design(
            diagnostic, statistic=statistic, representative=rule, critical_ranking="representative"
        )[0]
        assert record["adopted_event_id"] is None
        for row, peak in zip(record["duration_populations"], expected, strict=True):
            assert row["critical_ranking_peak_m3_s"] == row["representative_peak_m3_s"] == peak
            assert len(row["representative_candidates"]) == 5
