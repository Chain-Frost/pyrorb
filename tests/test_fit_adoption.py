"""End-to-end replay from the two-station CMD layouts, with synthetic edits."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.fit_adoption import AdoptedProjects, AdoptedSite, adopt_fit_projects
from pyrorb.project_batch import ProjectEvent, resolve_effective_model, run_project_events
from pyrorb.project_json import (
    EmbeddedRun,
    Project,
    ProjectError,
    import_rorb_project,
    load_project,
    save_project_as,
    write_project,
)
from pyrorb.rorb_model import LossValue, RunModel, from_json

DATA = Path(__file__).parent / "fixtures/rorb/cmd644-gauging"
SITES = (
    AdoptedSite("print_1", "Upper observation", "Dummy Gauge", LossValue(1, 1, Decimal(4), Decimal("1.5"))),
    AdoptedSite("print_2", "Lower observation", "Outlet", LossValue(2, 1, Decimal(9), Decimal(3))),
)


def _project(root: Path, case: str) -> Path:
    directory = root / case
    directory.mkdir()
    path = directory / "original.json"
    project = import_rorb_project(
        path, identifier=case, rainfall_profile="legacy-rorb", parameters=DATA / case / "model.par"
    )
    write_project(path, project)
    return path


@pytest.fixture
def events(tmp_path: Path) -> AdoptedProjects:
    fit = _project(tmp_path, "observe-two-stations-fit")
    test = _project(tmp_path, "observe-two-stations-test")
    design = _project(tmp_path, "dummy-design")
    # The retained FIT and TEST have identical observations. Author a genuinely
    # different synthetic validation event in the typed overlay only.
    run = load_project(test).run
    upper, lower = run.storm.observations
    storm = replace(
        run.storm,
        title="Validation",
        depths_mm=(Decimal(45), Decimal(48), Decimal(70)),
        observed_hydrograph=replace(upper, discharge_m3_s=tuple(2 * q for q in upper.discharge_m3_s)),
        additional_observed_hydrographs=(replace(lower, discharge_m3_s=tuple(2 * q for q in lower.discharge_m3_s)),),
    )
    first, second = run.parameters.losses
    parameters = replace(run.parameters, losses=(replace(first, initial_loss_mm=Decimal(3)), second))
    validation = test.with_name("validation.json")
    save_project_as(test, validation, effective_run=replace(run, storm=storm, parameters=parameters))
    selected = fit.with_name("selected.json")
    run = load_project(fit).run
    a, b = run.parameters.routing
    parameters = replace(run.parameters, routing=(replace(a, kc=Decimal(3)), replace(b, m=Decimal("0.8"))))
    save_project_as(fit, selected, effective_run=replace(run, parameters=parameters))
    run = load_project(design).run
    template = design.with_name("template.json")
    storm = replace(run.storm, title="Design", depths_mm=(Decimal(90), Decimal(110), Decimal(125)))
    save_project_as(design, template, effective_run=replace(run, storm=storm))
    return AdoptedProjects(selected, validation, template)


def test_adopt_replay(tmp_path: Path, events: AdoptedProjects) -> None:
    output = tmp_path / "adopted"
    sources = (events.fit, events.test, events.design)
    before = tuple(load_project(path) for path in sources)
    paths = adopt_fit_projects(*sources, output, sites=SITES)
    assert tuple(load_project(path) for path in sources) == before
    assert load_project(paths.test).run.parameters.losses == before[1].run.parameters.losses
    assert load_project(paths.design).run.parameters.losses == tuple(site.design_loss for site in SITES)
    moved = output.rename(tmp_path / "portable")
    for original, path in zip(before, (paths.fit, paths.test, paths.design), strict=True):
        replay = moved / path.relative_to(output)
        loaded = load_project(replay)
        assert loaded.project.engine == original.project.engine
        assert loaded.file_hashes == original.file_hashes
        assert loaded.original_run == original.original_run
        assert loaded.run.storm == original.run.storm
        assert loaded.run.parameters.routing == before[0].run.parameters.routing
        result = run_engine_project(replay)
        assert result.status == "computed_unvalidated", result.diagnostics
        expected = (
            ("print_1", "print_2")
            if path == paths.design
            else ("print_1", "print_1_actual", "print_2", "print_2_actual")
        )
        assert tuple(graph.print_id for graph in result.hydrographs) == expected
        assert len(result.physical_time_hours) == 21
        assert all(len(graph.discharge_m3_s) == 21 and max(graph.discharge_m3_s) > 0 for graph in result.hydrographs)
        assert result.python_diagnostics is not None
        upper, lower = cast("tuple[dict[str, object], ...]", result.python_diagnostics["interstation_areas"])
        assert (upper["source_ids"], lower["source_ids"]) == (("area_1", "area_2"), ("area_3",))
        assert (upper["kc"], lower["m"]) == ("3", "0.8")
        losses = (upper["continuing_loss_mm_h_stored"], lower["continuing_loss_mm_h_stored"])
        if path == paths.design:
            assert losses == (1.5, 3.0)
        else:
            expected_cl = (25.446154, 27.142857) if path == paths.fit else (18.6, 21.52381)
            assert losses == pytest.approx(expected_cl)
            for obs, graph in zip(loaded.run.storm.observations, result.hydrographs[1::2], strict=True):
                actual = (0.0,) * obs.start_increment + tuple(float(q) for q in obs.discharge_m3_s)
                assert graph.discharge_m3_s == actual[:21]
        assert run_engine_project(replay) == result
    with pytest.raises(FileExistsError):
        adopt_fit_projects(*sources, moved, sites=SITES)


def test_refuse_duplicate_test_or_wrong_mode(tmp_path: Path, events: AdoptedProjects) -> None:
    out = tmp_path / "refuse"
    with pytest.raises(ProjectError, match="Independent TEST"):
        adopt_fit_projects(events.fit, events.test.with_name("original.json"), events.design, out, sites=SITES)
    with pytest.raises(ProjectError, match="TEST"):
        adopt_fit_projects(events.fit, events.design, events.design, out, sites=SITES)
    assert not out.exists()


@pytest.mark.parametrize("field", ["observation_label", "design_label", "print_id"])
def test_refuse_wrong_station(tmp_path: Path, events: AdoptedProjects, field: str) -> None:
    wrong = replace(SITES[0], **{field: "other"})
    out = tmp_path / "refuse"
    with pytest.raises(ProjectError, match=r"observations|graph|print"):
        adopt_fit_projects(events.fit, events.test, events.design, out, sites=(wrong, SITES[1]))
    assert not out.exists()


def test_refuse_engine_substitution(tmp_path: Path, events: AdoptedProjects) -> None:
    other = tmp_path / "other.json"
    save_project_as(events.fit, other)
    path = tmp_path / "different.json"
    write_project(path, replace(load_project(other).project, engine=EngineSelection.for_engine("python")))
    with pytest.raises(ProjectError, match="python-cmd"):
        adopt_fit_projects(path, events.test, events.design, tmp_path / "refuse", sites=SITES)


def test_missing_observation_invalidates_two_station_test(events: AdoptedProjects) -> None:
    run = load_project(events.test).run
    with pytest.raises(ValueError, match=r"ISA/burst counts|ordered 7\.1"):
        replace(run, storm=replace(run.storm, additional_observed_hydrographs=()))


def test_refuse_changed_design_reach(tmp_path: Path, events: AdoptedProjects) -> None:
    run = load_project(events.design).run
    first, *others = run.catchment.reaches
    changed = replace(run.catchment, reaches=(replace(first, length_km=Decimal(6)), *others))
    path = events.design.with_name("other-reach.json")
    save_project_as(events.design, path, effective_run=replace(run, catchment=changed))
    with pytest.raises(ProjectError, match="graph"):
        adopt_fit_projects(events.fit, events.test, path, tmp_path / "refuse", sites=SITES)


def test_explicit_lumped_trial_replayed_on_independent_design(tmp_path: Path) -> None:
    model = from_json((Path(__file__).parents[1] / "examples/synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    design = tmp_path / "independent.json"
    adopted = tmp_path / "selected.json"
    target = replace(model, storm=replace(model.storm, depths_mm=(Decimal(75),)))
    write_project(design, Project("independent", "explicit", EmbeddedRun(target)))
    event = ProjectEvent(
        "selected",
        routing={"kc": "0.8", "m": "1"},
        losses={"initial_loss_mm": "2", "continuing_loss_mm_h": "0.3"},
    )
    (outcome,) = run_project_events(design, (event,)).outcomes
    assert outcome.status == "computed_unvalidated"
    resolved = resolve_effective_model(load_project(design).run, event)
    save_project_as(design, adopted, effective_run=resolved.run)
    assert load_project(adopted).run.storm == target.storm
    result = run_engine_project(adopted)
    assert result.status == outcome.status
    assert result.model_sha256 == outcome.model_sha256
    assert result.hydrographs == outcome.hydrographs
    assert result.physical_time_hours == outcome.physical_time_hours
