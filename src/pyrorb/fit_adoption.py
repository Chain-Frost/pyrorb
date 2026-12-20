"""Transfer an explicitly selected FIT project's routing to TEST and DESIGN."""

from dataclasses import dataclass, replace
from pathlib import Path

from .engine_types import EngineSelection
from .project_json import LoadedProject, ProjectError, load_project, save_project_as
from .rorb_model import ControlCode, LossValue, PatternBasis, RunModel, edit_run_model


@dataclass(frozen=True, slots=True)
class AdoptedSite:
    """One physical print in downstream ISA order, with a fresh DESIGN loss."""

    print_id: str
    observation_label: str
    design_label: str
    design_loss: LossValue


@dataclass(frozen=True, slots=True)
class AdoptedProjects:
    """Portable project paths for run_engine_project or project_json run."""

    fit: Path
    test: Path
    design: Path


def _load_event(path: Path, mode: str) -> LoadedProject:
    loaded = load_project(path)
    run = loaded.run
    if (
        loaded.project.engine != EngineSelection("python-cmd", "cmd-6.44")
        or loaded.project.rainfall_profile != "legacy-rorb"
        or run.storm.mode != mode
        or run.storm.pattern_basis != PatternBasis.PERCENT_OF_DEPTH
        or run.parameters.num_isa != 2
        or run.parameters.lumped_kc
        or run.parameters.loss_model != 1
    ):
        message = f"Expected a legacy-rorb two-ISA percent-depth {mode} project using python-cmd/cmd-6.44"
        raise ProjectError(message)
    return loaded


def _check_observations(fit: RunModel, test: RunModel, sites: tuple[AdoptedSite, ...]) -> None:
    if fit.catchment != test.catchment:
        message = "TEST must retain the FIT catchment and physical print identities"
        raise ProjectError(message)
    for run in (fit, test):
        if tuple(item.label for item in run.storm.observations) != tuple(site.observation_label for site in sites):
            message = "FIT and TEST require matching ordered station observations"
            raise ProjectError(message)
    if any(
        left.discharge_m3_s == right.discharge_m3_s
        for left, right in zip(fit.storm.observations, test.storm.observations, strict=True)
    ):
        message = "Independent TEST observations are required at each station"
        raise ProjectError(message)


def _check_transition(fit: RunModel, design: RunModel, sites: tuple[AdoptedSite, ...]) -> None:
    # Compare the entire typed graph after allowing exactly the witnessed print edits.
    controls = fit.catchment.controls
    if tuple(step.code for step in controls) != (1, 2, "7.1", 2, 5, "7.1"):
        message = "Only the two-station serial FIT layout is characterised"
        raise ProjectError(message)
    if tuple(site.print_id for site in sites) != (controls[2].print_id, controls[5].print_id):
        message = "Bind both physical print identifiers in ISA order"
        raise ProjectError(message)
    points = fit.catchment.print_locations
    if tuple(point.identifier for point in points) != tuple(site.print_id for site in sites):
        message = "FIT print order differs from gauge order"
        raise ProjectError(message)
    expected = replace(
        fit.catchment,
        controls=(
            *controls[:2],
            replace(controls[2], code="7.2"),
            *controls[3:5],
            replace(controls[5], code=ControlCode.PRINT),
        ),
        print_locations=tuple(
            replace(point, label=site.design_label) for point, site in zip(points, sites, strict=True)
        ),
    )
    if design.catchment != expected or design.storm.observations:
        message = "DESIGN must match the FIT graph with only the bound dummy gauge and outlet print edits"
        raise ProjectError(message)


def _save_event(source: Path, loaded: LoadedProject, destination: Path, effective: RunModel) -> Path:
    destination.mkdir()
    path = destination / "project.json"
    saved = save_project_as(source, path, effective_run=effective)
    if saved.engine != loaded.project.engine or load_project(path).run != effective or load_project(source) != loaded:
        message = "Project changed during adoption"
        raise ProjectError(message)
    return path


def adopt_fit_projects(
    selected_fit: Path, test: Path, design: Path, destination: Path, *, sites: tuple[AdoptedSite, ...]
) -> AdoptedProjects:
    """Adopt the selected FIT run's effective kc/m, preserving event-specific loss roles.

    Supply a separate TEST project and an independently authored dummy/outlet DESIGN
    template. FIT and TEST retain their own observed volume balance. The DESIGN
    template supplies rainfall and geometry only. All three projects are saved in
    a fresh directory. No solver runs and no native files are rewritten.
    """
    fitted = _load_event(selected_fit, "FIT")
    validation = _load_event(test, "TEST")
    template = _load_event(design, "DESIGN")
    _check_transition(fitted.run, template.run, sites)
    _check_observations(fitted.run, validation.run, sites)
    routing = fitted.run.parameters.routing
    test_run = edit_run_model(validation.run, parameters=replace(validation.run.parameters, routing=routing))
    design_run = edit_run_model(
        template.run,
        parameters=replace(template.run.parameters, routing=routing, losses=tuple(site.design_loss for site in sites)),
    )
    destination.mkdir()
    return AdoptedProjects(
        _save_event(selected_fit, fitted, destination / "fit", fitted.run),
        _save_event(test, validation, destination / "test", test_run),
        _save_event(design, template, destination / "design", design_run),
    )
