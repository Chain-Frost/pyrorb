"""Bounded synthetic implementation comparisons, not native RORB observations."""

from __future__ import annotations

import math
import os
import re
import subprocess
import sys
from array import array
from pathlib import Path

import pytest

from pyrorb import reach_routing
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_batch import PreparedProjectEvent, ProjectEvent, prepare_project_events, run_project_events
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.reach_routing import ReachImplementationUnavailableError, RoutingDomainError, route_reach
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.single_storm import Catchment, Control, Losses, PreparedRainfallStorm, Storm, calculate_storm


def _require_compiled() -> None:
    pytest.importorskip("numba")
    try:
        reach_routing.validate_reach_implementation("numba")
    except ReachImplementationUnavailableError as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("exponent", [0.6, 0.8, 1.0, 1.25])
@pytest.mark.parametrize("coefficient", [0.0, 0.125, 1.5])
@pytest.mark.parametrize("recession_floor", [False, True])
def test_ordinary_kernel_full_ordinates(exponent: float, coefficient: float, recession_floor: bool) -> None:
    _require_compiled()
    inflow = (
        tuple(
            value for scale in (0.0, 1e-12, 1.0, 100.0) for value in (0.0, scale, 2 * scale, 3 * scale, scale, 0.0, 0.0)
        )
        + (0.0,) * 80
    )
    if exponent > 1.0 and coefficient > 0.0 and not recession_floor:
        # The tiny pulse becomes an unstable negative target in the strict method.
        with pytest.raises(RoutingDomainError, match="negative/non-finite"):
            route_reach(inflow, coefficient_k=coefficient, exponent_m=exponent, time_step_hours=0.1)
        with pytest.raises(RoutingDomainError, match="negative/non-finite"):
            route_reach(
                inflow, coefficient_k=coefficient, exponent_m=exponent, time_step_hours=0.1, implementation="numba"
            )
        return
    reference = route_reach(
        inflow, coefficient_k=coefficient, exponent_m=exponent, time_step_hours=0.1, recession_floor=recession_floor
    )
    actual = route_reach(
        inflow,
        coefficient_k=coefficient,
        exponent_m=exponent,
        time_step_hours=0.1,
        recession_floor=recession_floor,
        implementation="numba",
    )
    assert actual == reference


@pytest.mark.parametrize("case", ["negative_target", "overflow", "invalid_inflow", "disabled_exponent"])
def test_compiled_preserves_failures(case: str) -> None:
    _require_compiled()
    inflow, k, m, dt = {
        "negative_target": ((1.0, 0.0, 0.0), 1.0, 1.0, 10.0),
        "overflow": ((0.0, 1e200), 1.0, 2.0, 0.1),
        "invalid_inflow": ((0.0, 1.0, math.nan), 1.0, 0.8, 0.1),
        "disabled_exponent": ((1.0,), 1.0, 0.0, 0.1),
    }[case]
    with pytest.raises(RoutingDomainError) as reference:
        route_reach(inflow, coefficient_k=k, exponent_m=m, time_step_hours=dt)
    with pytest.raises(type(reference.value)) as actual:
        route_reach(inflow, coefficient_k=k, exponent_m=m, time_step_hours=dt, implementation="numba")
    if case == "overflow":
        # Compiled power can produce infinity rather than raise OverflowError;
        # both paths refuse the event with the identical numerical-error type.
        assert "overflowed" in str(actual.value) or "Non-finite" in str(actual.value)
    else:
        assert str(actual.value) == str(reference.value)


def test_compiled_recession_floor_is_explicit() -> None:
    _require_compiled()
    out = route_reach(
        (1.0, 0.0, 0.0),
        coefficient_k=1.0,
        exponent_m=1.0,
        time_step_hours=10.0,
        recession_floor=True,
        implementation="numba",
    )
    assert out == (1.0, 1.0 / 6.0, 0.0)


@pytest.mark.parametrize("exponent", [0.8, 1.0])
def test_branched_event_and_state_isolation(exponent: float) -> None:
    _require_compiled()
    catchment = Catchment(
        (Control(1, 2.0), Control(3), Control(1, 4.0), Control(4), Control(5, 3.0), Control(7)),
        (1.0, 3.0),
    )
    storm = Storm(0.1, 80, (40.0, 60.0), (5.0, 7.0))
    losses = Losses(0.5, 0.2)
    reference = calculate_storm(catchment, storm, losses=losses, kc=0.4, m=exponent)
    actual = calculate_storm(catchment, storm, losses=losses, kc=0.4, m=exponent, reach_implementation="numba")
    assert actual == reference
    dry = Storm(0.1, 80, (40.0, 60.0), (0.0, 0.0))
    dry_result = calculate_storm(catchment, dry, losses=losses, kc=0.4, m=exponent, reach_implementation="numba")
    assert dry_result.outlets_m3_s == ((0.0,) * 81,)
    assert (
        calculate_storm(catchment, storm, losses=losses, kc=0.4, m=exponent, reach_implementation="numba") == reference
    )


def _project(root: Path) -> Path:
    source = Path(__file__).parents[1] / "examples" / "synthetic-run.json"
    model = from_json(source.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    target = root / "project.json"
    write_project(
        target, Project("compiled", "explicit", EmbeddedRun(model), engine=EngineSelection.for_engine("python"))
    )
    return target


def test_project_selected_runtime_and_reports(tmp_path: Path) -> None:
    _require_compiled()
    project = _project(tmp_path)
    reference = run_engine_project(project)
    actual = run_engine_project(project, reach_implementation="numba")
    assert actual.status == reference.status == "computed_unvalidated"
    assert actual.hydrographs == reference.hydrographs
    assert actual.physical_time_hours == reference.physical_time_hours
    assert actual.python_diagnostics == reference.python_diagnostics
    assert actual.effective_selection == reference.effective_selection
    assert actual.implementation_revision == reference.implementation_revision
    assert actual.effective_inputs == {
        **reference.effective_inputs,
        **reach_routing.reach_implementation_identity("numba"),
    }
    assert "reach_implementation" not in reference.effective_inputs
    assert actual.effective_inputs["reach_numba_version"] != "unavailable"


def test_project_unavailable_runtime_never_substitutes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)

    def unavailable(_name: str, _package: str | None = None) -> None:
        raise ImportError

    monkeypatch.setattr(reach_routing, "import_module", unavailable)
    with pytest.raises(ReachImplementationUnavailableError):
        route_reach((0.0,), coefficient_k=0.0, exponent_m=1.0, time_step_hours=0.1, implementation="numba")
    rejected = run_engine_project(project, reach_implementation="numba")
    assert rejected.status == "unavailable_engine"
    assert rejected.hydrographs == ()
    assert rejected.effective_inputs["reach_implementation"] == "numba"
    assert run_engine_project(project).status == "computed_unvalidated"


@pytest.mark.parametrize(("engine", "profile"), [("python-cmd", "cmd-6.44"), ("python", "conservative-theta-64-v1")])
def test_reach_runtime_rejects_other_profiles(tmp_path: Path, engine: str, profile: str) -> None:
    rejected = run_engine_project(
        _project(tmp_path), selection=EngineSelection.for_engine(engine, profile), reach_implementation="numba"
    )
    assert rejected.status == "invalid_input"
    assert rejected.diagnostics[0].code == "unused_reach_implementation"
    assert not rejected.hydrographs


def test_translation_unsupported_by_compiled_selection() -> None:
    catchment = Catchment((Control(1, 2.0), Control(8, translation_increments=1), Control(7)), (1.0,))
    storm = Storm(0.1, 30, (100.0,), (5.0,))
    losses = Losses(0.0, 0.0)
    assert calculate_storm(catchment, storm, losses=losses, kc=1.0, m=1.0).outlets_m3_s
    with pytest.raises(RoutingDomainError, match="natural-reach controls"):
        calculate_storm(catchment, storm, losses=losses, kc=1.0, m=1.0, reach_implementation="numba")


def test_direct_rainfall_compiled_same_forcing() -> None:
    _require_compiled()
    catchment = Catchment((Control(1, 2.0), Control(7)), (1.0,))
    storm = PreparedRainfallStorm(0.1, 30, (5.0,), 1)
    losses = Losses(0.0, 0.0)
    reference = calculate_storm(catchment, storm, losses=losses, kc=1.0, m=1.0)
    assert calculate_storm(catchment, storm, losses=losses, kc=1.0, m=1.0, reach_implementation="numba") == reference


def test_batch_selected_runtime_and_unavailable_direct_rainfall(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    reference = run_project_events(project, (ProjectEvent("one"),)).outcomes[0]
    assert reference.status == "computed_unvalidated"
    if reach_routing.reach_implementation_identity("numba")["reach_numba_version"] != "unavailable":
        actual = run_project_events(project, (ProjectEvent("one"),), reach_implementation="numba").outcomes[0]
        assert actual.status == "computed_unvalidated"
        assert actual.hydrographs == reference.hydrographs
    assert reference.model_sha256 is not None
    direct = PreparedProjectEvent("direct", reference.model_sha256, "0" * 64, 30, 5, 1, (12.0, 8.0), 1.0, 0.1)
    assert run_project_events(project, (direct,)).succeeded

    def unavailable(_name: str, _package: str | None = None) -> None:
        raise ImportError

    monkeypatch.setattr(reach_routing, "import_module", unavailable)
    failed = run_project_events(project, (direct,), reach_implementation="numba").outcomes[0]
    assert failed.status == "unavailable_engine"
    assert failed.diagnostics[0].code == "reach_implementation_unavailable"
    assert not failed.hydrographs
    assert failed.effective_inputs["reach_implementation"] == "numba"


def test_batch_reach_runtime_identity_bound_per_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    calls: list[str] = []

    def version(distribution: str) -> str:
        calls.append(distribution)
        return f"test-{len(calls)}"

    def unavailable(_name: str, _package: str | None = None) -> None:
        raise ImportError

    monkeypatch.setattr(reach_routing, "version", version)
    monkeypatch.setattr(reach_routing, "import_module", unavailable)
    prepared = prepare_project_events(project, reach_implementation="numba")
    assert prepared.attributed.model_sha256 is not None
    direct = PreparedProjectEvent("direct", prepared.attributed.model_sha256, "0" * 64, 30, 5, 1, (12.0, 8.0), 1.0, 0.1)
    outcomes = (*prepared.iter_events((ProjectEvent("one"), direct)), *prepared.iter_events((ProjectEvent("two"),)))
    assert calls == ["numba", "numpy", "llvmlite"]
    for outcome in outcomes:
        assert outcome.status == "unavailable_engine"
        assert outcome.diagnostics[0].code == "reach_implementation_unavailable"
        assert not outcome.hydrographs
        assert outcome.effective_inputs["reach_numba_version"] == "test-1"
    second = prepare_project_events(project, reach_implementation="numba")
    assert calls == ["numba", "numpy", "llvmlite"] * 2
    assert second.attributed.effective_inputs["reach_numba_version"] == "test-4"


@pytest.mark.parametrize("step", [0.002, 0.08, 1.25])
@pytest.mark.parametrize("exponent", [0.55, 0.9, 1.0, 1.35])
@pytest.mark.parametrize("coefficient", [0.001, 0.4, 25.0])
def test_varied_wet_recurrence(step: float, exponent: float, coefficient: float) -> None:
    _require_compiled()
    for scale in (1e-9, 0.03, 17.0, 1e5):
        inflow = tuple(scale * ((7 * index + 3) % 23) / 22.0 for index in range(49))
        for recession_floor in (False, True):
            try:
                expected = route_reach(
                    inflow,
                    coefficient_k=coefficient,
                    exponent_m=exponent,
                    time_step_hours=step,
                    recession_floor=recession_floor,
                )
            except RoutingDomainError as exc:
                with pytest.raises(type(exc), match=f"^{re.escape(str(exc))}$"):
                    route_reach(
                        inflow,
                        coefficient_k=coefficient,
                        exponent_m=exponent,
                        time_step_hours=step,
                        recession_floor=recession_floor,
                        implementation="numba",
                    )
            else:
                assert (
                    route_reach(
                        inflow,
                        coefficient_k=coefficient,
                        exponent_m=exponent,
                        time_step_hours=step,
                        recession_floor=recession_floor,
                        implementation="numba",
                    )
                    == expected
                )


def test_reference_is_lazy_and_disabled_runtime_refuses() -> None:
    # A fresh subprocess is necessary: Numba binds DISABLE_JIT at import time.
    script = """
import sys
from pyrorb.reach_routing import ReachImplementationUnavailableError, route_reach

assert route_reach((0.0, 1.0), coefficient_k=1.0, exponent_m=1.0, time_step_hours=0.1)
assert "numba" not in sys.modules
try:
    route_reach(
        (0.0, 1.0), coefficient_k=1.0, exponent_m=1.0, time_step_hours=0.1, implementation="numba"
    )
except ReachImplementationUnavailableError:
    pass
else:
    raise AssertionError("Explicit disabled runtime did not refuse")
"""
    env = {**os.environ, "NUMBA_DISABLE_JIT": "1", "PYTHONPATH": str(Path(reach_routing.__file__).parents[1])}
    result = subprocess.run(  # noqa: S603 -- fixed interpreter and constant test script
        [sys.executable, "-c", script], env=env, check=False, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("coefficient", [0.0, 0.4])
@pytest.mark.parametrize("exponent", [0.8, 1.0])
def test_network_buffers_nested_stack_prints_and_unprinted_terminal(coefficient: float, exponent: float) -> None:
    _require_compiled()
    catchment = Catchment(
        (
            Control(1, 1.0),
            Control(7),
            Control(3),
            Control(1, 2.0),
            Control(3),
            Control(1, 3.0),
            Control(2, 2.0),
            Control(4),
            Control(4),
            Control(5, 4.0),
        ),
        (1.0, 3.0, 2.0, 1.0),
        unprinted_outlet_node=10,
    )
    storm = Storm(0.1, 80, (40.0, 60.0), (5.0, 7.0, 3.0, 2.0))
    losses = Losses(0.5, 0.2)
    reference = calculate_storm(catchment, storm, losses=losses, kc=coefficient, m=exponent)
    actual = calculate_storm(catchment, storm, losses=losses, kc=coefficient, m=exponent, reach_implementation="numba")
    assert actual == reference
    assert actual.outlets_m3_s[0] != actual.unprinted_outlet_m3_s


def test_network_buffer_validation_preserves_refusals() -> None:
    _require_compiled()
    from pyrorb._engineering_compiled import combine_arrays, route_array  # noqa: PLC0415 -- optional dependency

    with pytest.raises(RoutingDomainError, match="Inflow ordinate 2"):
        route_array(
            array("d", [1.0, 0.0, math.nan]),
            coefficient_k=0.0,
            exponent_m=1.0,
            time_step_hours=1.0,
            recession_floor=False,
        )
    with pytest.raises(reach_routing.RoutingNumericalError, match="Confluence"):
        combine_arrays(array("d", [1e308]), array("d", [1e308]), "Confluence discharge overflowed.")
    with pytest.raises(ValueError, match=r"zip\(\) argument 2 is shorter"):
        combine_arrays(array("d", [1e308, 0.0]), array("d", [1e308]), "Confluence discharge overflowed.")


def test_packed_ordinary_network_refines_without_changing_backend() -> None:
    _require_compiled()
    catchment = Catchment((Control(1, 1), Control(7)), (1.0,))
    storm = Storm(0.25, 16, (100.0,), (10.0,))
    expected = calculate_storm(catchment, storm, kc=0.01, m=0.8, losses=Losses(0, 0))
    compiled = calculate_storm(catchment, storm, kc=0.01, m=0.8, losses=Losses(0, 0), reach_implementation="numba")
    assert compiled == expected
    assert compiled.to_diagnostics()["routing_substeps"] == 16
    assert len(compiled.outlets_m3_s[0]) == storm.calculation_increments + 1
