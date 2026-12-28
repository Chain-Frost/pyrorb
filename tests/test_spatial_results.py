"""A saved software run is the only source of spatial results."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from pyrorb.engine_execution import run_engine_project, write_engine_result
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.integration import canonical_run_bytes
from pyrorb.project_json import EmbeddedRun, Project, import_rorb_project, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.spatial_results import SpatialBinding, project_spatial_results

_EXAMPLE = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
_NAMES = ("catchment.par", "catchment.catg", "design.stm")
_OUTLET = SpatialBinding("confluences", "Outlet-01", "print_1")


def _model() -> RunModel:
    model = from_json(_EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    return model


def _project(tmp_path: Path, data: tuple[bytes, ...]) -> Path:
    for name, raw in zip(_NAMES, data, strict=True):
        (tmp_path / name).write_bytes(raw)
    project = tmp_path / "project.json"
    import_rorb_project(
        project,
        identifier="spatial_test",
        rainfall_profile="legacy-rorb",
        parameters=tmp_path / _NAMES[0],
        catchment=tmp_path / _NAMES[1],
        storm=tmp_path / _NAMES[2],
        write_manifest=True,
    )
    return project


def _save(project: Path, selection: EngineSelection | None = None) -> tuple[Path, EngineOutcome]:
    result = project.with_name("result.json")
    outcome = run_engine_project(project, selection=selection)
    assert outcome.calculation_status == "computed_unvalidated", outcome.diagnostics
    write_engine_result(result, outcome)
    return result, outcome


@pytest.fixture
def saved(tmp_path: Path) -> tuple[Path, Path, EngineOutcome]:
    par, catg, storm = canonical_run_bytes(_model())
    project = _project(tmp_path, (par, catg.replace(b"\n", b"\r\n"), storm))
    return project, *_save(project)


def test_projection_binds_exact_bytes_and_print_ids(saved: tuple[Path, Path, EngineOutcome]) -> None:
    project, result, outcome = saved
    catg = project.parent / _NAMES[1]
    result_bytes = result.read_bytes()
    output = project_spatial_results(project, result, (_OUTLET, SpatialBinding("reaches", "Outlet-01", "print_1")))
    graph = outcome.hydrographs[0]
    peak = max(graph.discharge_m3_s)
    index = graph.discharge_m3_s.index(peak)
    assert output["schema"] == "pyrorb.spatial.v1"
    assert output["model_sha256"] == hashlib.sha256(catg.read_bytes()).hexdigest()
    assert output["provenance"]["effective_model_sha256"] == outcome.model_sha256
    assert output["provenance"]["result_sha256"] == hashlib.sha256(result_bytes).hexdigest()
    assert output["provenance"]["project_sha256"] == outcome.project_sha256
    assert output["provenance"]["implementation_revision"] == outcome.implementation_revision
    assert output["project_id"] == output["event_id"] == "spatial_test"
    assert output["rows"] == [
        {
            "role": role,
            "feature_id": "Outlet-01",
            "series_id": "print_1",
            "peak_m3s": peak,
            "peak_time_hours": float(outcome.physical_time_hours[index]),
        }
        for role in ("confluences", "reaches")
    ]
    assert output["effective_inputs"] == outcome.effective_inputs
    assert output["warnings"] == []
    assert output["status"] == "computed_unvalidated"
    assert json.loads(json.dumps(output, allow_nan=False)) == output
    assert result.read_bytes() == result_bytes


def test_dry_event_has_zero_peak_and_no_time(tmp_path: Path) -> None:
    model = _model()
    dry = replace(model, storm=replace(model.storm, depths_mm=(Decimal(0),)))
    project = _project(tmp_path, canonical_run_bytes(dry))
    result, _ = _save(project, EngineSelection.for_engine("python"))
    output = project_spatial_results(project, result, (_OUTLET,))
    row = output["rows"][0]
    assert row["peak_m3s"] == 0
    assert row["peak_time_hours"] is None
    assert output["stored_selection"] == {"engine": "python-cmd", "numerical_profile": "cmd-6.44"}
    assert output["effective_selection"] == {"engine": "python", "numerical_profile": "engineering-v1"}
    assert output["selection_source"] == "api_override"


def test_first_peak_uses_first_tied_sample(saved: tuple[Path, Path, EngineOutcome]) -> None:
    project, result, outcome = saved
    graph = replace(outcome.hydrographs[0], discharge_m3_s=(0, 1, 2, 2, 1, 0))
    result.write_text(replace(outcome, hydrographs=(graph,)).to_json(), encoding="utf-8")
    (row,) = project_spatial_results(project, result, (_OUTLET,))["rows"]
    assert row["peak_m3s"] == 2
    assert row["peak_time_hours"] == 1


def test_saved_formula_warning_is_preserved(tmp_path: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "cmd-channel-io-formula.json"
    cases = cast("dict[str, dict[str, dict[str, str]]]", json.loads(fixture.read_text(encoding="utf-8")))
    sources = cases["formula"]["inputs"]
    project = _project(
        tmp_path, tuple(sources[name].encode("ascii") for name in ("run.par", "catchment.catg", "storm.stm"))
    )
    result, outcome = _save(project)
    output = project_spatial_results(project, result, (_OUTLET,))
    (warning,) = output["warnings"]
    assert warning == outcome.warnings[0].to_dict()
    assert warning["code"] == "formula_transfer_timestep_sensitivity"


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("format", "batch", "single-project"),
        ("status", "incomplete_output", "successful"),
        ("calculation_status", "incomplete_output", "successful"),
        ("event_id", "another", "event_id"),
        ("source_file_hashes", [], "source_file_hashes"),
        ("model_sha256", "0" * 64, "model_sha256"),
        ("project_sha256", "0" * 64, "project_sha256"),
        ("control_order", [True, 7], "control order"),
        ("effective_inputs", {"num_isa": True}, "effective input"),
        ("physical_time_hours", ["0.0", "1.0"], "complete project horizon"),
        ("hydrographs", [], "missing requested computed"),
    ],
)
def test_inconsistent_result_is_refused(
    saved: tuple[Path, Path, EngineOutcome], field: str, value: object, error: str
) -> None:
    project, result, outcome = saved
    report = outcome.to_dict()
    report[field] = value
    result.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        project_spatial_results(project, result, (_OUTLET,))


@pytest.mark.parametrize(
    ("token", "message"),
    [
        ("true", "finite nonnegative"),
        ("-0.1", "finite nonnegative"),
        ("1e999", "finite float range"),
        ("NaN", "Nonstandard JSON constant"),
    ],
)
def test_invalid_json_or_discharge_is_refused(
    saved: tuple[Path, Path, EngineOutcome], token: str, message: str
) -> None:
    project, result, outcome = saved
    graph = '"discharge_m3_s": [\n        0.0'
    raw = outcome.to_json()
    assert graph in raw
    result.write_text(raw.replace(graph, f'"discharge_m3_s": [\n        {token}', 1), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        project_spatial_results(project, result, (_OUTLET,))


def test_ambiguous_bindings_or_label_in_place_of_print_id_are_refused(saved: tuple[Path, Path, EngineOutcome]) -> None:
    project, result, outcome = saved
    with pytest.raises(ValueError, match="Duplicate GIS feature binding"):
        project_spatial_results(project, result, (_OUTLET, _OUTLET))
    label = outcome.hydrographs[0].label
    with pytest.raises(ValueError, match="Unknown computed print ID"):
        project_spatial_results(project, result, (replace(_OUTLET, series_id=label),))
    with pytest.raises(ValueError, match="at least one explicit"):
        project_spatial_results(project, result, ())
    result.write_text(replace(outcome, hydrographs=outcome.hydrographs * 2).to_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate hydrograph ID"):
        project_spatial_results(project, result, (_OUTLET,))


def test_duplicate_nested_result_keys_are_refused(saved: tuple[Path, Path, EngineOutcome]) -> None:
    project, result, outcome = saved
    result.write_text(
        outcome.to_json().replace('"print_id":', '"print_id": "invented", "print_id":', 1), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        project_spatial_results(project, result, (_OUTLET,))


def test_edited_or_changed_catchment_is_refused(saved: tuple[Path, Path, EngineOutcome]) -> None:
    project, result, _ = saved
    loaded = load_project(project)
    changed = replace(loaded.run, catchment=replace(loaded.run.catchment, title="Effective edit"))
    modified_project = project.with_name("edited.json")
    write_project(modified_project, replace(loaded.project, effective_run=changed))
    with pytest.raises(ValueError, match="Effective catchment differs"):
        project_spatial_results(modified_project, result, (_OUTLET,))
    embedded_project = project.with_name("embedded.json")
    write_project(embedded_project, Project("embedded", "explicit", EmbeddedRun(loaded.run)))
    with pytest.raises(ValueError, match="CATG-backed project"):
        project_spatial_results(embedded_project, result, (_OUTLET,))
    source = loaded.project.source_bindings[1].staged
    staged_catg = project.parent / source.path
    staged_catg.write_bytes(staged_catg.read_bytes().replace(b"\r\n", b"\n"))
    with pytest.raises(ValueError, match="Source SHA-256 mismatch"):
        project_spatial_results(project, result, (_OUTLET,))
