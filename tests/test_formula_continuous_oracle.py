"""Independent continuous-storage oracle for the retained ENG6 formula witness.

The frozen reference uses a direct storage-state ODE, not a PyRORB routing
kernel, and is replayed at two solver tolerances (see the fixture provenance).
These tests are dependency-free beyond the ordinary test environment and
do not claim native acceptance. See docs/work/2026-12-27-eng8-formula-divergence.md.

To regenerate independently for research, use SciPy 1.17.0 and the recorded
inputs in eng8-formula-continuous-oracle.json. Start state (S1, S2, W, O) at
zero in hour*m³/s, then integrate separately over each consecutive 0.25 h
source interval, always carrying the final state into the next interval.
For elapsed local time t, use I=left+(right-left)*t/0.25, flows
q_i=(max(S_i,0)/k_i)**(1/m), w=min(q1,0.5+2*max(q1-2,0)), and the RHS
(I-q1,q1-w-q2,w,q2). At every interval boundary (including time zero), store
(q1-w,w,q2,q1). The final integrated state times 3600 gives physical volumes.
Use solve_ivp with method="DOP853", max_step=0.25/32, rtol=1e-12, atol=1e-14;
repeat with rtol=1e-11, atol=1e-13, and verify the recorded replay error.
This process uses no production routing code or native executables.
Run the dependency-free regression with pytest tests/test_formula_continuous_oracle.py.
"""

import json
import math
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb._transfer_flux import FormulaFlux, fixed_exchange, partition_exchange
from pyrorb.integration import RunResult, parse_run_bytes, prepare_run_model, run_conservative_model
from pyrorb.reach_routing import adaptive_interval_volumes, adaptive_source_flow, linear_source_flow
from pyrorb.rorb_model import RunModel
from pyrorb.single_storm import ConservativeStormResult, PreparedCatchment


class _Provenance(TypedDict):
    sha256: dict[str, str]
    report_sha256: str


class _Source(TypedDict):
    timestep_hours: float
    reach_k_hours: list[float]
    exponent: float
    samples_m3_s: list[float]
    input_m3: float


class _Oracle(TypedDict):
    provenance: _Provenance
    source: _Source
    samples_m3_s: list[list[float]]
    final_state_m3: list[float]


class _NativeCase(TypedDict):
    inputs: dict[str, str]
    sha256: dict[str, str]
    report_sha256: str
    rows: list[str]


_FIXTURES = Path(__file__).parent / "fixtures"


def _load_oracle() -> _Oracle:
    return cast("_Oracle", json.loads((_FIXTURES / "eng8-formula-continuous-oracle.json").read_text(encoding="utf-8")))


def _load_native() -> _NativeCase:
    return cast(
        "dict[str, _NativeCase]", json.loads((_FIXTURES / "cmd-channel-io-formula.json").read_text(encoding="utf-8"))
    )["formula"]


@pytest.fixture
def formula_model() -> tuple[RunModel, PreparedCatchment, _Oracle]:
    oracle = _load_oracle()
    native = _load_native()
    assert oracle["provenance"]["report_sha256"] == native["report_sha256"]
    assert oracle["provenance"]["sha256"] == native["sha256"]
    names = ("run.par", "catchment.catg", "storm.stm")
    inputs = tuple(native["inputs"][name].encode("ascii") for name in names)
    for name, data in zip(names, inputs, strict=True):
        assert sha256(data).hexdigest() == native["sha256"][name]
    model = parse_run_bytes(inputs[0], inputs[1], inputs[2]).model
    prepared = prepare_run_model(model)
    assert prepared.reach_coefficients == pytest.approx(oracle["source"]["reach_k_hours"], rel=1e-14)
    assert prepared.m == oracle["source"]["exponent"]
    return model, prepared, oracle


def _errors(result: RunResult, oracle: _Oracle) -> tuple[float, ...]:
    numerical = result.numerical
    assert isinstance(numerical, ConservativeStormResult)
    assert numerical.dt_hours == oracle["source"]["timestep_hours"]
    assert numerical.source_hydrographs_m3_s[0] == pytest.approx(oracle["source"]["samples_m3_s"], abs=1e-12, rel=0)
    assert len(numerical.channel_transfers) == len(result.prints) == 1
    transfer = numerical.channel_transfers[0]
    assert not transfer.inflow_to_channel
    assert transfer.control_index_one_based == 2
    actual = (transfer.downstream, transfer.transfer, result.prints[0].discharge_m3_s, transfer.upstream)
    for q, w, d in zip(transfer.upstream, transfer.transfer, transfer.downstream, strict=True):
        assert w == pytest.approx(min(q, 0.5 + 2 * max(q - 2, 0)), abs=1e-12, rel=0)
        assert q == pytest.approx(w + d, abs=1e-12, rel=0)
    return tuple(
        max(abs(a - b) for a, b in zip(row, reference, strict=True))
        for row, reference in zip(actual, oracle["samples_m3_s"], strict=True)
    )


def _physical_errors(result: RunResult, oracle: _Oracle) -> tuple[float, ...]:
    numerical = result.numerical
    assert isinstance(numerical, ConservativeStormResult)
    assert len(numerical.reach_balances) == 2
    assert len(numerical.channel_transfer_balances) == len(numerical.outlet_interval_volumes_m3) == 1
    exchange = numerical.channel_transfer_balances[0]
    assert exchange.external_sign == -1
    first, second = numerical.reach_balances
    incoming = math.fsum(first.inflow_volume_m3)
    upstream = math.fsum(exchange.upstream_volume_m3)
    downstream = math.fsum(exchange.downstream_volume_m3)
    withdrawal = math.fsum(exchange.transfer_volume_m3)
    terminal = math.fsum(numerical.outlet_interval_volumes_m3[0])
    s1, s2 = first.storage_m3[-1], second.storage_m3[-1]
    assert first.storage_m3[0] == second.storage_m3[0] == 0
    # Physical flux integrals, not trapezoids over reported diagnostic samples.
    assert incoming == pytest.approx(oracle["source"]["input_m3"], abs=1e-8, rel=0)
    assert incoming == pytest.approx(upstream + s1, abs=1e-5, rel=0)
    assert upstream == pytest.approx(downstream + withdrawal, abs=1e-8, rel=0)
    assert downstream == pytest.approx(terminal + s2, abs=1e-5, rel=0)
    assert incoming == pytest.approx(withdrawal + terminal + s1 + s2, abs=1e-5, rel=0)
    return tuple(abs(a - b) for a, b in zip((s1, s2, withdrawal, terminal), oracle["final_state_m3"], strict=True))


def test_fixed_formula_converges_to_independent_continuous_oracle(
    formula_model: tuple[RunModel, PreparedCatchment, _Oracle],
) -> None:
    model, prepared, oracle = formula_model
    prior: tuple[float, ...] | None = None
    for substeps in (4, 16, 64, 256):
        result = run_conservative_model(model, routing_substeps=substeps, prepared=prepared)
        errors = _errors(result, oracle)
        if prior is not None:
            # This piecewise-smooth two-reach study exhibits second-order refinement.
            # Allow substantial room for root solving near the clipped breakpoints.
            assert all(current < previous / 4 for current, previous in zip(errors, prior, strict=True))
        prior = errors
        physical = _physical_errors(result, oracle)
        if substeps == 64:
            assert errors == pytest.approx((0, 0, 0, 0), abs=0.0011)
            assert errors[0] < 0.0001
            assert errors[2] < 0.00001
            assert physical == pytest.approx((0, 0, 0, 0), abs=0.03)
        if substeps == 256:
            assert errors == pytest.approx((0, 0, 0, 0), abs=0.00006)
            assert errors[0] < 0.000006
            assert errors[2] < 0.000001
            assert physical == pytest.approx((0, 0, 0, 0), abs=0.005)


def test_adaptive_formula_matches_continuous_oracle_with_physical_balance(
    formula_model: tuple[RunModel, PreparedCatchment, _Oracle],
) -> None:
    model, prepared, oracle = formula_model
    result = run_conservative_model(model, routing_substeps=None, prepared=prepared, adaptive=True)
    errors = _errors(result, oracle)
    assert all(value < bound for value, bound in zip(errors, (0.025, 0.12, 0.003, 0.12), strict=True))
    physical = _physical_errors(result, oracle)
    assert all(value < bound for value, bound in zip(physical, (1.5, 1.5, 3.0, 0.3), strict=True))


def test_formula_oracle_and_native_print_observation_are_distinct_references() -> None:
    oracle = _load_oracle()
    native = _load_native()
    # Compare only the three observed series; upstream was not printed.
    # Native time indices are offset by one reporting step (not a clock shift).
    records = [row.split() for row in native["rows"]]
    dt = oracle["source"]["timestep_hours"]
    assert [float(row[1]) - dt for row in records] == [index * dt for index in range(len(records))]
    native_series = tuple(tuple(float(row[i]) for row in records) for i in (2, 3, 4))
    differences = tuple(
        max(abs(a - b) for a, b in zip(reference, observed, strict=True)) / max(observed)
        for reference, observed in zip(oracle["samples_m3_s"][:3], native_series, strict=True)
    )
    # An observation-vs-oracle discrepancy, not a required production discrepancy.
    assert all(abs(delta - expected) < 0.01 for delta, expected in zip(differences, (0.28, 0.14, 0.22), strict=True))


def test_formula_recession_crossings_redistribute_downstream_volume() -> None:
    law = FormulaFlux(0.5, 2, 2, 1)
    q = (8.0, 3.0, 1.0)
    residual = (0.0, 0.5, 0.5)
    withdrawals = (8.0, 2.5, 0.5)
    # R(q)=max(0,min(q-.5,3.5-q)). On the first interval R is zero
    # until q=3.5; on the next it peaks at 1.5 when q=2. Areas of
    # triangles/trapezia in q-space, divided by |dq| and multiplied by 900 s.
    expected = (22.5, 900.0)
    sampled_trapezoids = (225.0, 450.0)
    _, adaptive = partition_exchange(
        adaptive_source_flow(q), law, inflow=False, transfer_samples=withdrawals, downstream_samples=residual
    )
    _, fixed = fixed_exchange(linear_source_flow(q, substeps=1, retain_flux=True), law, inflow=False)
    assert adaptive.samples_m3_s == fixed.samples_m3_s == residual
    assert adaptive_interval_volumes(adaptive, 0.25) == pytest.approx(expected, abs=1e-10, rel=0)
    assert tuple(900 * mean for mean in fixed.interval_means_m3_s) == pytest.approx(expected, abs=1e-10, rel=0)
    assert tuple(450 * (a + b) for a, b in pairwise(residual)) == sampled_trapezoids


def test_compiled_adaptive_formula_matches_reference_exactly(
    formula_model: tuple[RunModel, PreparedCatchment, _Oracle],
) -> None:
    pytest.importorskip("numba")
    model, prepared, _ = formula_model
    reference = run_conservative_model(model, routing_substeps=None, prepared=prepared, adaptive=True)
    compiled = run_conservative_model(
        model, routing_substeps=None, prepared=prepared, adaptive=True, reach_implementation="numba"
    )
    # Include all sampled and physical-volume diagnostics, not just print output.
    assert compiled == reference
