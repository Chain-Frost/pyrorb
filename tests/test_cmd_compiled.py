"""Opt-in numerical equivalence checks using the existing CMD corpus and authored controls."""

from __future__ import annotations

import json
import math
import random
import runpy
import struct
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

import pytest

from pyrorb._cmd644.geometry import Geometry, ReachGeometry, compute_geometry
from pyrorb._cmd644.models import Control, Event, NumberInput
from pyrorb._cmd644.power import bounded_power
from pyrorb._cmd644.precision import UnsupportedNumericPath, store
from pyrorb._cmd644.preparation import Preparation, prepare
from pyrorb._cmd644.routing import NetworkResult, NetworkSites, route_network, route_reach
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.project_json import EmbeddedRun, LegacyRunFiles, Project, SourceFile, project_to_json
from pyrorb.rorb_model import RunModel

pytest.importorskip("numba")

from pyrorb._cmd644.compiled import (
    # Direct numerical-kernel equivalence requires the internal entry points.
    _normal,  # pyright: ignore[reportPrivateUsage]
    _power,  # pyright: ignore[reportPrivateUsage]
    _prepared_route_buffers,  # pyright: ignore[reportPrivateUsage]
    _route_buffers,  # pyright: ignore[reportPrivateUsage]
    compute_compiled,
    compute_compiled_sites,
    prepare_compiled,
    route_reach_compiled,
)

ROOT = Path(__file__).parents[1]


def _value_or_refusal(function: Callable[..., float], *operands: float) -> float | None:
    try:
        return function(*operands)
    except UnsupportedNumericPath:
        return None


def test_power_exact_on_wide_stored_domain() -> None:
    rng = random.Random(258)  # noqa: S311 -- reproducible numerical test, not cryptography
    for exponent in (0.0, 0.01, 0.2, 0.8, 1.0, 1.25, 2.0, 3.0, 7.0, 8.0, 25.0, 1e-30, 1e30):
        stored_exponent = store(exponent)
        for _ in range(200):
            base = struct.unpack("<f", struct.pack("<I", rng.randrange(0, 0x7F800000)))[0]
            assert _value_or_refusal(_power, base, stored_exponent) == _value_or_refusal(
                bounded_power, base, stored_exponent
            )


@pytest.mark.parametrize(
    "value",
    [
        0.0,
        math.ldexp(1.0, -126) - math.ldexp(1.0, -150),
        math.ldexp(1.0, -126) - math.ldexp(1.0, -151),
        math.ldexp(1.0, -126),
        math.ldexp(1.0, 128) - math.ldexp(1.0, 103),
        math.ldexp(1.0, 128) - math.ldexp(1.0, 104),
    ],
)
def test_normal_store_exact_at_boundaries(value: float) -> None:
    assert _value_or_refusal(_normal, value) == _value_or_refusal(store, value)


def test_iteration_limit_refusal_and_copy() -> None:
    incoming = (0.0, 1.0, 5.0, 7.0, 3.0, 0.0, 0.0, 0.0)
    geometry = ReachGeometry(1, 1.0, 1.0, 2.0, 7200.0)
    for route in (route_reach, route_reach_compiled):
        with pytest.raises(UnsupportedNumericPath):
            route(incoming, geometry, 1800.0, (1,), limit=1, hours=0.5)
        copied = route(incoming, ReachGeometry(2, 0.0, 0.0, 0.0, 0.0), 1800.0, (1,), hours=0.5)
        assert copied.q == incoming
        assert copied.s == (0.0,) * len(incoming)


@pytest.mark.parametrize("exponent", [0.8, 1.0])
def test_wet_reach_starts_in_equilibrium(exponent: float) -> None:
    incoming = (2.0, 5.0, 3.0, 0.0)
    geometry = ReachGeometry(1, 1.0, 1.0, 2.0, 7200.0)
    for route in (route_reach, route_reach_compiled):
        with pytest.raises(UnsupportedNumericPath, match="initial zero"):
            route(incoming, geometry, 900.0, (1,), exponent=exponent, hours=0.25)

    expected = route_reach(incoming, geometry, 900.0, (1,), exponent=exponent, hours=0.25, allow_wet_start=True)
    actual = route_reach_compiled(incoming, geometry, 900.0, (1,), exponent=exponent, hours=0.25, allow_wet_start=True)
    assert actual == replace(expected, states=(), steps=())
    assert actual.q[0] == incoming[0]
    assert actual.s[0] > 0.0


def test_multireach_full_state_and_loss_equivalence() -> None:
    namespace = runpy.run_path(str(ROOT / "repo-scripts" / "benchmark_cmd_compiled.py"))
    authored = cast("Callable[[], Event]", namespace["authored_event"])
    variant = cast("Callable[..., Event]", namespace["variant"])
    number = cast("Callable[[float], NumberInput]", namespace["number"])
    base = authored()
    geometry = compute_geometry(base)
    successes = failures = 0
    for i in range(12):
        event = variant(base, i, include_linear=True)
        expected_preparation = prepare(event)
        actual_preparation = prepare_compiled(event)
        assert actual_preparation == expected_preparation
        try:
            expected = route_network(event, geometry, expected_preparation)
        except UnsupportedNumericPath:
            failures += 1
            with pytest.raises(UnsupportedNumericPath) as full_failure:
                route_network(event, geometry, actual_preparation, compiled=True)
            with pytest.raises(UnsupportedNumericPath) as fused_failure:
                compute_compiled_sites(event, geometry)
            assert str(fused_failure.value) == str(full_failure.value)
        else:
            successes += 1
            actual = route_network(event, geometry, actual_preparation, compiled=True)
            _assert_network(expected, actual)
            _assert_fused_buffers(event, geometry, actual_preparation, actual)
    assert (successes, failures) == (11, 1)
    _assert_prepared_network_controls(base, number)


def _assert_prepared_network_controls(base: Event, number: Callable[[float], NumberInput]) -> None:
    """Exercise cache reuse, whole-incoming budgets, loss equality, dry gaps and code-11."""
    geometry = compute_geometry(base)
    previous = compute_compiled(base, geometry)
    dry_gap_events = tuple(
        replace(
            base,
            weights=tuple(number(x) for x in (1, 1, 0, 0, 4, 2)),
            depths=(number(16),) * base.source_count,
            il=number(il),
            cl=number(0.5),
            n=80,
        )
        for il in (3, 4, 5)
    )
    late_peak = replace(
        base,
        weights=tuple(number(x) for x in (1, 0, 0, 0, 9)),
        depths=(number(50),) * base.source_count,
        il=number(0),
        n=100,
    )
    tap = replace(
        base,
        controls=(Control(11, number(1.2)), Control(5, number(0)), Control(7, number(0))),
        areas=base.areas[:1],
        depths=base.depths[:1],
        impervious=base.impervious[:1],
        n=80,
    )
    cases = (
        *dry_gap_events,
        late_peak,
        tap,
        replace(base, kc=number(3.2), h=number(0.25), n=110),
        replace(base, m=number(1), n=len(base.weights)),
        replace(base, m=number(0), n=len(base.weights)),
    )
    for event in cases:
        event_geometry = compute_geometry(event)
        expected_preparation = prepare(event)
        expected = route_network(event, event_geometry, expected_preparation)
        actual_preparation, actual = compute_compiled(event, event_geometry)
        assert actual_preparation == expected_preparation
        assert len(actual.outlet) == event.n + 1
        _assert_network(expected, actual)
        _assert_fused_buffers(event, event_geometry, actual_preparation, actual)
        if event is dry_gap_events[1]:
            assert actual_preparation.crossings[0].equality_bins_before_crossing == (2, 3, 4)
            assert actual_preparation.crossings[0].bin_one_based == 5

    # The full linear tail is an existing numerical refusal; no stale event state may survive it.
    long_linear = replace(base, m=number(1))
    with pytest.raises(UnsupportedNumericPath):
        route_network(long_linear, geometry, prepare(long_linear))
    with pytest.raises(UnsupportedNumericPath):
        compute_compiled(long_linear, geometry)

    # A geometry with the same topology must bind actual coefficients, including signed-zero guards.
    bad_geometry = replace(
        geometry,
        reaches=(replace(geometry.reaches[0], coefficient=-0.0), *geometry.reaches[1:]),
    )
    with pytest.raises(UnsupportedNumericPath, match="negative zero"):
        compute_compiled(base, bad_geometry)

    # Subsequent successful execution and previously published immutable results must remain exact.
    assert compute_compiled(base, geometry) == previous
    assert previous[0] == prepare(base)
    _assert_network(route_network(base, geometry, previous[0]), previous[1])
    threaded_cases = (
        (base, geometry),
        (long_linear, geometry),
        *((event, compute_geometry(event)) for event in cases),
        (base, bad_geometry),
        (replace(base, impervious=(number(2),) * base.source_count), geometry),
        (replace(base, depths=(number(0),) * base.source_count), geometry),
        (base, geometry),
    )
    _assert_threaded_sites(threaded_cases)


def _assert_fused_buffers(event: Event, geometry: Geometry, preparation: Preparation, network: NetworkResult) -> None:
    """Compare every source/confluence/reach flow row and storage before projecting sites."""
    assert _prepared_route_buffers(event, geometry) == _route_buffers(event, geometry, preparation)
    sites = compute_compiled_sites(event, geometry)
    assert sites.source_count == len(preparation.hydrographs)
    assert sites.reach_count == len(network.reaches)
    assert sites.prints == network.prints
    assert sites.outlet == network.outlet
    if event.controls[0].code == 11:
        assert sites.first_source == preparation.hydrographs[0]
        assert sites.first_reach == network.reaches[0]
    else:
        assert sites.first_source is None
        assert sites.first_reach is None


def _site_outcome(case: tuple[Event, Geometry]) -> NetworkSites | str:
    try:
        return compute_compiled_sites(*case)
    except UnsupportedNumericPath as exc:
        return str(exc)


def _assert_threaded_sites(cases: tuple[tuple[Event, Geometry], ...]) -> None:
    """A refused event does not poison an unrelated event or earlier result."""
    expected = tuple(_site_outcome(case) for case in cases)
    assert sum(isinstance(outcome, str) for outcome in expected) == 3
    for workers in (2, 4):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            actual = tuple(pool.map(_site_outcome, cases))
        assert actual == expected
    assert _site_outcome(cases[0]) == expected[0] == expected[-1]


@pytest.mark.parametrize("exponent", [0.0, 1.0])
def test_positive_short_horizon_exponent_edges(exponent: float) -> None:
    namespace = runpy.run_path(str(ROOT / "repo-scripts" / "benchmark_cmd_compiled.py"))
    authored = cast("Callable[[], Event]", namespace["authored_event"])
    number = cast("Callable[[float], NumberInput]", namespace["number"])
    base = authored()
    event = replace(base, m=number(exponent), n=len(base.weights))
    geometry = compute_geometry(event)
    expected_preparation = prepare(event)
    actual_preparation = prepare_compiled(event)
    assert actual_preparation == expected_preparation
    expected = route_network(event, geometry, expected_preparation)
    actual = route_network(event, geometry, actual_preparation, compiled=True)
    assert any(value > 0 for value in expected.outlet)
    _assert_network(expected, actual)


def _assert_network(expected: NetworkResult, actual: NetworkResult) -> None:
    assert actual.prints == expected.prints
    assert actual.outlet == expected.outlet
    for reference, compiled in zip(expected.reaches, actual.reaches, strict=True):
        assert compiled == replace(reference, states=(), steps=())


def _scalars(q: tuple[float, ...], elapsed: tuple[str, ...]) -> tuple[float, str | None, Fraction, Fraction]:
    peak = max(q)
    peak_time = elapsed[q.index(peak)] if peak != 0 else None
    dt = Fraction(elapsed[1]) * 3600
    values = tuple(Fraction(value) for value in q)
    inclusive = dt * sum(values)
    trapezoid = dt * (values[0] / 2 + sum(values[1:-1]) + values[-1] / 2)
    return peak, peak_time, inclusive, trapezoid


def _assert_outcomes(expected: EngineOutcome, actual: EngineOutcome) -> None:
    assert actual.status == expected.status
    assert tuple(item.code for item in actual.diagnostics) == tuple(item.code for item in expected.diagnostics)
    assert actual.effective_selection == expected.effective_selection
    assert actual.project_sha256 == expected.project_sha256
    assert actual.model_sha256 == expected.model_sha256
    assert actual.requested_print_ids == expected.requested_print_ids
    assert actual.physical_time_hours == expected.physical_time_hours
    assert actual.hydrographs == expected.hydrographs
    assert actual.diagnostic_flows == expected.diagnostic_flows
    assert actual.effective_inputs["cmd_implementation"] == "numba"
    for reference, compiled in zip(expected.hydrographs, actual.hydrographs, strict=True):
        assert _scalars(compiled.discharge_m3_s, actual.physical_time_hours) == _scalars(
            reference.discharge_m3_s, expected.physical_time_hours
        )


@pytest.mark.regression
def test_existing_public_cmd_corpus(tmp_path: Path) -> None:
    namespace = runpy.run_path(str(ROOT / "repo-scripts" / "cmd_public_probe.py"))
    register_path = cast("Path", namespace["REGISTER"])
    typed_model = cast("Callable[[dict[str, Any]], RunModel]", namespace["_typed_model"])
    original_source = cast("Callable[[dict[str, Any], str], bytes]", namespace["_original_source"])
    register = json.loads(register_path.read_text(encoding="utf-8"))
    cases = [case for case in register["cases"] if "cmd-eligible" in case["sets"]]
    assert len(cases) == 50
    for case in cases:
        model = typed_model(case)
        project = Project(case["case_id"], "legacy-rorb", EmbeddedRun(model), engine=EngineSelection())
        path = tmp_path / f"{case['case_id']}.json"
        path.write_bytes(project_to_json(project).encode("utf-8"))
        expected = run_engine_project(path, detailed_cmd_diagnostics=False)
        actual = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
        assert expected.status == "computed_unvalidated", case["case_id"]
        _assert_outcomes(expected, actual)

    # Reuse the source-verified file-backed code-11 probe layout and all diagnostic taps.
    matches = [case for case in register["cases"] if case["case_id"] == "fig67-code11"]
    assert len(matches) == 1
    sources: list[SourceFile] = []
    for suffix in (".par", ".catg", ".stm"):
        path = tmp_path / f"code11{suffix}"
        path.write_bytes(original_source(matches[0], suffix))
        source = next(item for item in matches[0]["inputs"] if item["path"].endswith(suffix))
        sources.append(SourceFile(path.name, source["sha256"]))
    project = Project(
        "fig67-code11",
        "legacy-rorb",
        LegacyRunFiles(sources[0], sources[1], sources[2]),
        engine=EngineSelection.for_engine("python-cmd"),
    )
    path = tmp_path / "fig67-code11.json"
    path.write_bytes(project_to_json(project).encode("utf-8"))
    expected = run_engine_project(path, detailed_cmd_diagnostics=False)
    actual = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert expected.status == "computed_unvalidated"
    assert len(expected.diagnostic_flows) == 4
    _assert_outcomes(expected, actual)
