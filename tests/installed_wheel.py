"""Installed-only checks run explicitly in the isolated Windows quality step."""

import hashlib
import importlib.util
import json
import os
from importlib.resources import files
from pathlib import Path
from typing import cast

import pytest
from ryan_hydrology.bom_ifd import parse_bom_ifd_csv

import pyrorb
from pyrorb.arr_arf import calculate_arr2019_arf
from pyrorb.arr_import import parse_arr_json
from pyrorb.arr_losses import select_legacy_preburst_loss
from pyrorb.arr_patterns import parse_pattern_zip
from pyrorb.arr_storm import storm_from_bom
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import CAPABILITIES, EngineSelection
from pyrorb.engineering_batch import ExplicitEvent, run_explicit_batch
from pyrorb.native_cmd import NativeConfiguration
from pyrorb.project_batch import ProjectEvent, run_project_events
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.single_storm import Catchment, Control, Losses, Storm, prepare_catchment


@pytest.fixture(scope="module")
def installed_project() -> Path:
    """Leave the project for the following CLI checks in this same scratch directory."""
    root = Path(os.environ["PYRORB_WHEEL_TARGET"]).resolve(strict=True)
    package = Path(pyrorb.__file__).resolve(strict=True)
    assert package.is_relative_to(root)
    assert (package.parent / "py.typed").is_file()
    assert importlib.util.find_spec("runoff_routing") is None
    model = from_json(Path(os.environ["RUNOFF_ENGINE_EXAMPLE"]).read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    project = Path("wheel-engine-smoke.json")
    write_project(project, Project("wheel_smoke", "explicit", EmbeddedRun(model)))
    return project


def test_public_imports_and_selections() -> None:
    assert all(
        callable(symbol)
        for symbol in (
            parse_bom_ifd_csv,
            parse_pattern_zip,
            storm_from_bom,
            parse_arr_json,
            calculate_arr2019_arf,
            select_legacy_preburst_loss,
            NativeConfiguration,
        )
    )
    assert EngineSelection() == EngineSelection.for_engine("python-cmd")
    assert EngineSelection.for_engine("python").numerical_profile == "engineering-v1"
    assert [item.engine for item in CAPABILITIES] == ["python", "python-cmd", "rorb-cmd"]


@pytest.mark.parametrize(
    ("capability_id", "module", "function", "axis"),
    [
        ("rorb.select_engine", "pyrorb.engine_types", "EngineSelection", "source_reference"),
        ("rorb.calculate_storm", "pyrorb.single_storm", "calculate_storm", "numerical_regression"),
        ("rorb.read_rorb_file", "pyrorb.rorb_readers.readers", "read_rorb_file", "numerical_regression"),
        ("rorb.inspect_catg", "pyrorb.catg_network", "inspect_network", "source_reference"),
        ("rorb.rainfall_excess", "pyrorb.single_storm", "rainfall_excess", "numerical_regression"),
        ("rorb.monte_carlo_workflow", "pyrorb.monte_carlo_execution", "main", "numerical_regression"),
    ],
)
def test_capability_example(capability_id: str, module: str, function: str, axis: str) -> None:
    manifest = files("pyrorb").joinpath("capabilities.json").read_text(encoding="utf-8")
    entries = cast("list[dict[str, object]]", json.loads(manifest))
    (entry,) = (entry for entry in entries if entry["id"] == capability_id)
    assert entry["module"] == module
    assert entry["function"] == function
    assert entry["requires"] == []
    assert entry["native"] is False
    claims = cast("dict[str, dict[str, object]]", entry["qualification"])
    assert "native_comparison" not in claims
    assert claims[axis]["status"] == "supported"
    assert claims[axis]["scope"]
    assert claims[axis]["references"]
    example = entry["example"]
    assert isinstance(example, str)
    exec(compile(example, "pyrorb/capabilities.json", "exec"), {})  # noqa: S102 -- run our packaged example in tests only


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_engine_dispatch_and_provenance(installed_project: Path, engine: str) -> None:
    wheel = Path(os.environ["RUNOFF_ENGINE_WHEEL"])
    selection = None if engine == "python-cmd" else EngineSelection.for_engine(engine)
    result = run_engine_project(installed_project, selection=selection, wheel_artifact=wheel)
    assert result.effective_selection.engine == engine
    assert result.status == "computed_unvalidated"
    assert len(result.hydrographs) == 1
    assert len(result.hydrographs[0].discharge_m3_s) == 6
    assert result.verified_wheel_sha256 == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert result.implementation_revision
    assert result.implementation_revision.startswith("package-code-v1-sha256:")


def test_project_batch(installed_project: Path) -> None:
    selection = EngineSelection.for_engine("python-cmd")
    events = (
        ProjectEvent("original"),
        ProjectEvent("variant", storm={"depths_mm": ["22.0"]}),
        ProjectEvent("original"),
    )
    batch = run_project_events(installed_project, events, selection=selection)
    assert [item.status for item in batch.outcomes] == ["computed_unvalidated", "computed_unvalidated", "invalid_input"]
    assert batch.outcomes[0].hydrographs == run_engine_project(installed_project, selection=selection).hydrographs
    assert batch.to_json()
    assert batch.to_csv()
    assert batch.to_text()


def test_engineering_batch() -> None:
    prepared = prepare_catchment(Catchment((Control(1, 3), Control(7)), (1.0,)), kc=0.5, m=1.0)
    event = ExplicitEvent("wheel-one", Storm(0.1, 8, (100.0,), (3.6,)), Losses(0.0, 0.0))
    (outcome,) = run_explicit_batch(prepared, (event,))
    assert outcome.status == "computed_unvalidated"
    assert outcome.result is not None
    assert len(outcome.result.outlets_m3_s[0]) == 9
