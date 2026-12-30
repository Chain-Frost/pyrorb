"""Adaptive JIT comparisons with the reference implementation, independent of CMD."""

from pathlib import Path

import pytest

from pyrorb import reach_routing
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE, EngineSelection
from pyrorb.project_batch import PreparedProjectEvent, run_project_events
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.reach_routing import (
    AdaptiveFlow,
    FluxSegment,
    ReachImplementationUnavailableError,
    RoutingNumericalError,
    adaptive_interval_volumes,
    adaptive_source_flow,
    combine_adaptive_flows,
    route_adaptive_reach,
)
from pyrorb.rorb_model import RunModel, from_json


def _project(root: Path, profile: str = CONSERVATIVE_ADAPTIVE_PROFILE) -> Path:
    model = from_json((Path(__file__).parents[1] / "examples/synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    target = root / "adaptive.json"
    selected = EngineSelection.for_engine("python", profile)
    write_project(target, Project("adaptive", "explicit", EmbeddedRun(model), engine=selected))
    return target


def test_missing_runtime_refuses_even_for_identity_reaches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(name: str, _package: str | None = None) -> None:
        assert name == "._adaptive_compiled"
        raise ImportError

    monkeypatch.setattr(reach_routing, "import_module", unavailable)
    with pytest.raises(ReachImplementationUnavailableError):
        route_adaptive_reach(
            adaptive_source_flow((1.0,)), coefficient_k=0.0, exponent_m=1.0, time_step_hours=1.0, implementation="numba"
        )
    project = _project(tmp_path)
    rejected = run_engine_project(project, reach_implementation="numba")
    assert rejected.status == "unavailable_engine"
    assert rejected.diagnostics[0].code == "reach_implementation_unavailable"
    assert not rejected.hydrographs
    assert rejected.effective_inputs["reach_implementation"] == "numba"
    assert run_engine_project(project).status == "computed_unvalidated"


def test_missing_join_runtime_refuses_before_any_reach(monkeypatch: pytest.MonkeyPatch) -> None:
    def available_except_join(name: str, _package: str | None = None) -> None:
        if name == "._adaptive_join_compiled":
            raise ImportError

    monkeypatch.setattr(reach_routing, "import_module", available_except_join)
    with pytest.raises(ReachImplementationUnavailableError):
        route_adaptive_reach(
            adaptive_source_flow((1.0,)), coefficient_k=0.0, exponent_m=1.0, time_step_hours=1.0, implementation="numba"
        )


@pytest.mark.parametrize("m", [0.8, 1.0])
def test_branched_flux_grids_and_work_match(m: float) -> None:
    pytest.importorskip("numba")
    source = adaptive_source_flow((0.0, 100.0, 0.0, 0.0) + (0.0,) * 40)
    branches: list[AdaptiveFlow] = []
    for k in (0.022088353, 1.5, 0.3):
        incoming = combine_adaptive_flows(branches[0], branches[1], "overflow") if len(branches) == 2 else source
        reference, steps = route_adaptive_reach(incoming, coefficient_k=k, exponent_m=m, time_step_hours=1.0)
        actual, work = route_adaptive_reach(
            incoming, coefficient_k=k, exponent_m=m, time_step_hours=1.0, implementation="numba"
        )
        assert work == steps
        assert actual == reference
        assert adaptive_interval_volumes(actual, 1.0) == adaptive_interval_volumes(reference, 1.0)
        branches.append(actual)
    assert tuple(map(len, branches[0].intervals)) != tuple(map(len, branches[1].intervals))


@pytest.mark.parametrize(
    ("k", "forcing"), [(0.017852892168531302, 1.4831032552612413e-283), (0.0044632230421328255, 3.809349442385165e-259)]
)
def test_vanishing_dry_tail_flux(k: float, forcing: float) -> None:
    pytest.importorskip("numba")
    source = AdaptiveFlow((0.0, forcing), ((FluxSegment(64, forcing, forcing),),))
    reference = route_adaptive_reach(source, coefficient_k=k, exponent_m=0.8, time_step_hours=0.0078125)
    assert reference[1].precision_steps > 0
    assert (
        route_adaptive_reach(source, coefficient_k=k, exponent_m=0.8, time_step_hours=0.0078125, implementation="numba")
        == reference
    )


def test_compiled_overflow_is_a_numerical_refusal() -> None:
    pytest.importorskip("numba")
    source = adaptive_source_flow((0.0, 1e200))
    with pytest.raises(RoutingNumericalError) as expected:
        route_adaptive_reach(source, coefficient_k=1.0, exponent_m=2.0, time_step_hours=1.0)
    # Native float power can return infinity instead of raising OverflowError.
    with pytest.raises(type(expected.value), match=r"overflowed|non-finite"):
        route_adaptive_reach(
            source,
            coefficient_k=1.0,
            exponent_m=2.0,
            time_step_hours=1.0,
            implementation="numba",
        )


@pytest.mark.parametrize("profile", [CONSERVATIVE_ADAPTIVE_PROFILE, CONSERVATIVE_ADAPTIVE_V2_PROFILE])
def test_project_and_prepared_rainfall_preserve_clock_flux_and_identity(tmp_path: Path, profile: str) -> None:
    pytest.importorskip("numba")
    project = _project(tmp_path, profile)
    reference = run_engine_project(project)
    assert reference.model_sha256 is not None
    direct = PreparedProjectEvent("direct", reference.model_sha256, "0" * 64, 30, 5, 1, (12.0, 8.0), 1.0, 0.1)
    for expected, actual in (
        (reference, run_engine_project(project, reach_implementation="numba")),
        (
            run_project_events(project, (direct,)).outcomes[0],
            run_project_events(project, (direct,), reach_implementation="numba").outcomes[0],
        ),
    ):
        assert actual.status == expected.status == "computed_unvalidated"
        assert actual.physical_time_hours == expected.physical_time_hours
        assert actual.hydrographs == expected.hydrographs
        assert actual.python_diagnostics == expected.python_diagnostics
        assert actual.effective_selection == expected.effective_selection
        assert actual.effective_inputs == {
            **expected.effective_inputs,
            **reach_routing.reach_implementation_identity("numba"),
        }
