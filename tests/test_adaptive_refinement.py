"""Physical and independent numerical checks for selective refinement at a confluence."""

import math
import runpy
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Protocol, cast

import pytest

from pyrorb.single_storm import Catchment, Control, PreparedCatchment, prepare_catchment

_DT = 0.5
_M = 0.8
_LEFT = (0.0, 8.0, 22.0, 7.0, 0.0, 0.0, 0.0, 0.0, 0.0, 5.0, 18.0, 6.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
_RIGHT = (0.0, 0.0, 0.0, 3.0, 15.0, 6.0, 0.0, 0.0, 0.0, 0.0, 0.0, 2.0, 12.0, 5.0, 0.0, 0.0, 0.0, 0.0)
_SMOOTH = (0.45, 0.8, 1.15)
_STIFF = (0.005, 0.8, 1.15)
_INTERVALS = len(_LEFT) - 1


class _Record(Protocol):
    q: list[float]
    volumes: list[float]
    storage: list[float]
    incoming: list[float]


class _Dop853Result(Protocol):
    success: bool
    y: list[list[float]]


_ReachRows = tuple[tuple[float, ...], ...]
_Reference = tuple[_ReachRows, _ReachRows, _ReachRows]


def _reference(
    left: tuple[float, ...],
    right: tuple[float, ...],
    ks: tuple[float, float, float],
    m: float,
    dt: float,
) -> _Reference:
    """Return reporting-grid flows, interval volumes and endpoint storage from a dry start."""
    scipy_integrate = pytest.importorskip("scipy.integrate")
    solve_ivp = cast("Callable[..., _Dop853Result]", scipy_integrate.solve_ivp)
    inverse_m = 1.0 / m

    def outflow(storage: float, k: float) -> float:
        return (max(storage, 0.0) / k) ** inverse_m

    def rhs(
        t: float, y: tuple[float, ...], left0: float, left1: float, right0: float, right1: float
    ) -> tuple[float, float, float, float, float, float]:
        q_left = outflow(y[0], ks[0])
        q_right = outflow(y[1], ks[1])
        q_outlet = outflow(y[2], ks[2])
        fraction = t / dt
        inflow_left = left0 + (left1 - left0) * fraction
        inflow_right = right0 + (right1 - right0) * fraction
        return inflow_left - q_left, inflow_right - q_right, q_left + q_right - q_outlet, q_left, q_right, q_outlet

    def integrate(rtol: float, atol: float, subdivisions: int) -> _Reference:
        # Use storage in discharge-hours. Restart the flux integrals at each
        # forcing breakpoint to obtain direct interval integrals without cancellation.
        states = [(0.0, 0.0, 0.0)]
        interval_volumes: list[tuple[float, ...]] = []
        for (left0, left1), (right0, right1) in zip(pairwise(left), pairwise(right), strict=True):
            solution = solve_ivp(
                rhs,
                (0.0, dt),
                (*states[-1], 0.0, 0.0, 0.0),
                args=(left0, left1, right0, right1),
                method="DOP853",
                rtol=rtol,
                atol=atol,
                max_step=dt / subdivisions,
            )
            assert solution.success
            states.append((float(solution.y[0][-1]), float(solution.y[1][-1]), float(solution.y[2][-1])))
            interval_volumes.append(tuple(3600.0 * float(series[-1]) for series in solution.y[3:]))
        storage = tuple(zip(*states, strict=True))
        return (
            tuple(tuple(outflow(s, k) for s in reach) for k, reach in zip(ks, storage, strict=True)),
            tuple(zip(*interval_volumes, strict=True)),
            tuple(tuple(3600.0 * s for s in reach) for reach in storage),
        )

    coarse = integrate(1e-10, 1e-12, 16)
    fine = integrate(1e-12, 1e-14, 32)
    for coarse_rows, fine_rows in zip(coarse, fine, strict=True):
        for coarse_row, fine_row in zip(coarse_rows, fine_rows, strict=True):
            assert coarse_row == pytest.approx(fine_row, rel=1e-9, abs=1e-7)
    return fine


def _benchmark() -> dict[str, object]:
    script = Path(__file__).resolve().parents[1] / "repo-scripts" / "benchmark_adaptive_routing.py"
    return runpy.run_path(str(script))


def _prepared(ks: tuple[float, float, float]) -> PreparedCatchment:
    controls = (Control(1, ks[0]), Control(3), Control(1, ks[1]), Control(4), Control(5, ks[2]), Control(7))
    kc = (ks[0] + ks[1]) / 2 + ks[2]
    prepared = prepare_catchment(Catchment(controls, (1.0, 1.0)), kc=kc, m=_M)
    assert prepared.reach_coefficients == pytest.approx(ks, rel=1e-15)
    return prepared


def test_schedule_detects_opposite_changes_at_constant_total_inflow() -> None:
    schedule = cast("Callable[[PreparedCatchment, _ReachRows, float], tuple[int, ...]]", _benchmark()["_schedule"])
    prepared = _prepared(_STIFF)
    sources = ((20.0, 0.0, 0.0, 0.0, 0.0), (0.0, 20.0, 20.0, 20.0, 20.0))
    steady = ((20.0,) * 5, (0.0,) * 5)
    assert tuple(map(sum, zip(*sources, strict=True))) == (20.0,) * 5
    assert schedule(prepared, steady, _DT) == (1,) * 4
    assert schedule(prepared, sources, _DT)[0] == 4


def _run_cases(ks: tuple[float, float, float]) -> tuple[tuple[int, ...], list[_Record], list[_Record], list[_Record]]:
    pytest.importorskip("numba")
    namespace = _benchmark()
    schedule = cast("Callable[[PreparedCatchment, _ReachRows, float], tuple[int, ...]]", namespace["_schedule"])
    run_grid = cast(
        "Callable[[PreparedCatchment, _ReachRows, float, tuple[int, ...]], list[_Record]]", namespace["_run_grid"]
    )
    prepared = _prepared(ks)
    sources = (_LEFT, _RIGHT)
    blocks = schedule(prepared, sources, _DT)
    return (
        blocks,
        run_grid(prepared, sources, _DT, (1,) * _INTERVALS),
        run_grid(prepared, sources, _DT, blocks),
        run_grid(prepared, sources, _DT, (4,) * _INTERVALS),
    )


@pytest.mark.parametrize("ks", [_SMOOTH, _STIFF], ids=["smooth", "stiff-tributary"])
def test_confluence_refinement_conserves_actual_flux_on_reporting_grid(ks: tuple[float, float, float]) -> None:
    blocks, coarse, selected, fine = _run_cases(ks)
    assert len(blocks) == _INTERVALS
    if ks == _STIFF:
        assert blocks[0] == 4
        assert set(blocks) == {1, 4}
    else:
        assert blocks == (1,) * _INTERVALS
        assert selected == coarse
    expected_sources = tuple(tuple(1800 * _DT * (a + b) for a, b in pairwise(q)) for q in (_LEFT, _RIGHT))
    for records in (coarse, selected, fine):
        left, right, outlet = records
        assert left.incoming == pytest.approx(expected_sources[0], rel=1e-12, abs=1e-8)
        assert right.incoming == pytest.approx(expected_sources[1], rel=1e-12, abs=1e-8)
        joined = tuple(a + b for a, b in zip(left.volumes, right.volumes, strict=True))
        assert outlet.incoming == pytest.approx(joined, rel=1e-12, abs=1e-8)
        for record in records:
            assert len(record.q) == len(record.storage) == _INTERVALS + 1
            assert len(record.incoming) == len(record.volumes) == _INTERVALS
            assert record.q[0] == record.storage[0] == 0.0
            assert min(record.q) >= 0.0
            assert min(record.storage) >= 0.0
            assert min(record.volumes) >= 0.0
            for (old, new), incoming, outgoing in zip(
                pairwise(record.storage), record.incoming, record.volumes, strict=True
            ):
                change = new - old
                # Use the same gross-volume scale as ConservativeReachBalance.
                scale = max(abs(change), incoming, outgoing, 1e-12)
                assert abs(change - (incoming - outgoing)) <= 1e-9 * scale
        source = math.fsum(v for row in expected_sources for v in row)
        assert math.fsum(outlet.volumes) + math.fsum(r.storage[-1] for r in records) == pytest.approx(source, rel=1e-9)
        assert outlet.q.index(max(outlet.q[:9])) == 3
        assert outlet.q.index(max(outlet.q[9:])) == 11
        assert outlet.q[-2] > outlet.q[-1] > 1.5
        assert outlet.volumes[-1] > 3000


@pytest.mark.parametrize("ks", [_SMOOTH, _STIFF], ids=["smooth", "stiff-tributary"])
def test_confluence_refinement_against_independent_storage_ode(ks: tuple[float, float, float]) -> None:
    q, volumes, storage = _reference(_LEFT, _RIGHT, ks, _M, _DT)
    _, coarse, selected, fine = _run_cases(ks)
    for records in (selected, fine):
        for record, expected_q, expected_volumes, expected_storage in zip(records, q, volumes, storage, strict=True):
            assert record.q == pytest.approx(expected_q, rel=0.0, abs=0.002)
            assert record.volumes == pytest.approx(expected_volumes, rel=0.0, abs=2.5)
            assert record.storage == pytest.approx(expected_storage, rel=0.0, abs=1.5)
            assert record.q.index(max(record.q)) == expected_q.index(max(expected_q))
    if ks == _STIFF:
        coarse_error = max(abs(a - b) for a, b in zip(coarse[0].q, q[0], strict=True))
        selected_error = max(abs(a - b) for a, b in zip(selected[0].q, q[0], strict=True))
        assert coarse_error > 0.1
        assert selected_error < coarse_error / 100
        coarse_volume_error = max(abs(a - b) for a, b in zip(coarse[-1].volumes, volumes[-1], strict=True))
        selected_volume_error = max(abs(a - b) for a, b in zip(selected[-1].volumes, volumes[-1], strict=True))
        assert selected_volume_error < coarse_volume_error / 2
