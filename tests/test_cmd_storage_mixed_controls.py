"""Independent wet CMD cases for combined storage and ordered controls."""

import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import TypedDict, cast

import pytest

from pyrorb.cmd_engine import CmdImplementation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.parity_metrics import assess_printed_parity
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.regression_metrics import token_interval
from pyrorb.rorb_model import from_json, to_json

_PAR = b"""# BEGIN
Cat file :model.catg
Stm file :event.stm
Lumped kc:T
Verbosity:3
Lossmodel:1
Num ISA  :1
ISA 1    :1,0.8
Num burst:1
ISA 1    :0,0
# END
"""


class NativeControlCase(TypedDict):
    catchment: str
    storm: str
    report_sha256: str
    native_clock: list[str]
    series: dict[str, str]
    scalars: dict[str, tuple[str, str, str]]


_CASES = cast(
    "dict[str, NativeControlCase]",
    json.loads((Path(__file__).parent / "fixtures/cmd-storage-mixed-controls.json").read_text(encoding="utf-8")),
)


@pytest.mark.parametrize("case", tuple(_CASES))
@pytest.mark.parametrize("implementation", ["reference", "numba"])
def test_native_storage_mixed_controls(tmp_path: Path, case: str, implementation: CmdImplementation) -> None:
    if implementation == "numba":
        pytest.importorskip("numba")
    native = _CASES[case]
    model = parse_run_bytes(_PAR, native["catchment"].encode(), native["storm"].encode()).model
    assert from_json(to_json(model)) == model
    project = tmp_path / "mixed.json"
    write_project(project, Project(case, "explicit", EmbeddedRun(model)))
    output = run_engine_project(project, cmd_implementation=implementation, detailed_cmd_diagnostics=False)
    assert output.status == "computed_unvalidated", output.diagnostics
    if implementation == "numba":
        reference = run_engine_project(project, detailed_cmd_diagnostics=False)
        assert output.hydrographs == reference.hydrographs
        assert output.diagnostic_flows == reference.diagnostic_flows
        assert output.python_diagnostics is not None
        assert reference.python_diagnostics is not None
        for key in ("fixed_storage", "fixed_storages"):
            assert output.python_diagnostics.get(key) == reference.python_diagnostics.get(key)
    assert tuple(map(Decimal, output.physical_time_hours)) == tuple(
        Decimal(raw) - Decimal("0.25") for raw in native["native_clock"]
    )
    actual = {flow.print_id: flow.discharge_m3_s for flow in output.hydrographs}
    actual.update((flow.series_id, flow.flow_m3_s) for flow in output.diagnostic_flows)
    assert actual.keys() == native["series"].keys()
    for name, expected in native["series"].items():
        comparison = assess_printed_parity(actual[name], expected.split(), dt_hours=0.25)
        assert comparison.within_print_budget, (name, comparison)
        assert comparison.predicted_peak_index == comparison.native_peak_index
        peak, elapsed, volume = native["scalars"][name]
        assert Decimal(actual[name].index(max(actual[name]))) / 4 == Decimal(elapsed)
        for value, token in zip((max(actual[name]), 900 * sum(actual[name])), (peak, volume), strict=True):
            lower, upper = token_interval(token)
            assert lower <= Fraction(value) <= upper
        assert abs(comparison.predicted_integral_m3 - comparison.native_integral_m3) <= (
            comparison.integral_rounding_bound_m3
        )


@pytest.mark.parametrize(
    "shifts",
    ["18,0,-99", "18,17,-99", "18,-4,-99\n18,2,-99", "18,2,-99\n18,4,-99", "8,2,-99"],
)
@pytest.mark.parametrize("implementation", ["reference", "numba"])
def test_explicit_distributed_storage_still_refuses_unqualified_shifts(
    tmp_path: Path, shifts: str, implementation: CmdImplementation
) -> None:
    native = _CASES["explicit-storage-formula-backward"]
    catchment = native["catchment"].replace("18,-2,-99", shifts).encode()
    model = parse_run_bytes(_PAR, catchment, native["storm"].encode()).model
    project = tmp_path / "forward-shift.json"
    write_project(project, Project("forward-shift", "explicit", EmbeddedRun(model)))

    output = run_engine_project(project, cmd_implementation=implementation, detailed_cmd_diagnostics=False)

    assert output.status == "unsupported_feature"
    assert output.diagnostics[0].code == "cmd_channel_io_combination"


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("storage-extended-shift", "fixed, tabulated free-weir storage"),
        ("storage-backward", "fixed, tabulated free-weir storage"),
        ("explicit-storage-formula-forward-backward", "fixed, tabulated free-weir storage"),
    ],
)
def test_engineering_translation_does_not_admit_unimplemented_mixed_controls(
    tmp_path: Path, case: str, reason: str
) -> None:
    native = _CASES[case]
    model = parse_run_bytes(_PAR, native["catchment"].encode(), native["storm"].encode()).model
    project = tmp_path / "mixed.json"
    selected = EngineSelection.for_engine("python")
    write_project(project, Project(case, "explicit", EmbeddedRun(model), engine=selected))
    output = run_engine_project(project)
    assert output.effective_selection == selected
    assert output.status == "unsupported_feature"
    assert output.diagnostics[0].code == "unsupported_s2_profile"
    assert reason in output.diagnostics[0].message
    assert output.hydrographs == output.diagnostic_flows == ()
