"""Code-8/18 fixed-horizon translation through imported CATG and project dispatch."""

from __future__ import annotations

import csv
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from typing import TYPE_CHECKING

import pytest

from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.project_batch import ProjectEvent, run_project_events
from pyrorb.project_json import EmbeddedRun, LegacyRunFiles, Project, SourceFile, write_project
from pyrorb.regression_metrics import token_interval
from pyrorb.rorb_codec import CatgWriterLossError, FormatProblem, original_bytes, parse_catg, serialize_catg
from pyrorb.rorb_model import ControlStep, from_json, to_json

if TYPE_CHECKING:
    from pathlib import Path

PAR = b"""# BEGIN
Cat file :model.catg
Stm file :storm.stm
Lumped kc:T
Verbosity:3
Lossmodel:1
Num ISA  :1
ISA 1    :0.5,1
Num burst:1
ISA 1    :0,0
# END
"""
CATG = b"""Translation control
C RORB_GE 002
C #NODES
C 0
C #REACHES
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,1,-99,Sub-area A
7
Upstream
{controls}
7
Downstream
0
{areas},-99
0,-99
"""
STM = b"""Translation storm
DESIGN
0.5,6,1,1,1,-99
0,4
Temporal pattern (% of depth)
10,20,30,40,-99
25,-99
"""

# The peak and both tails are independently identifiable in the observed CMD series.
UPSTREAM = ("0.0000", "0.4630", "1.5432", "2.8292", "4.1838", "3.2465", "1.0822")


def _catg(controls: bytes, areas: bytes = b"1") -> bytes:
    return CATG.replace(b"{controls}", controls).replace(b"{areas}", areas).replace(b"\n", b"\r\n")


def _project(path: Path, controls: bytes, *, areas: bytes = b"1", stm: bytes = STM, par: bytes = PAR) -> Path:
    model = parse_run_bytes(par, _catg(controls, areas), stm).model
    assert from_json(to_json(model)) == model
    write_project(path, Project("translation", "explicit", EmbeddedRun(model)))
    return path


def _assert_printed(values: tuple[float, ...], tokens: tuple[str, ...]) -> None:
    for q, token in zip(values, tokens, strict=True):
        lo, hi = token_interval(token)
        assert lo <= Fraction(q) <= hi


@pytest.mark.parametrize(
    ("shift", "origins"),
    [
        (2, (0, 0, 0, 1, 2, 3, 4)),
        (-2, (2, 3, 4, 5, 6, 0, 0)),
        (0, (0, 1, 2, 3, 4, 5, 6)),
        (3, (0, 0, 0, 0, 1, 2, 3)),
        (-3, (3, 4, 5, 6, 0, 0, 0)),
        (4, (0, 0, 0, 3, 0, 1, 2)),
        (-4, (4, 5, 6, 3, 0, 0, 0)),
        (5, (0, 0, 2, 3, 4, 0, 1)),
        (-5, (5, 6, 2, 3, 4, 0, 0)),
        (6, (0, 1, 2, 3, 4, 5, 0)),
        (-6, (6, 1, 2, 3, 4, 5, 0)),
        (7, (0, 1, 2, 3, 4, 5, 6)),
        (-7, (0, 1, 2, 3, 4, 5, 6)),
        (20, (0, 1, 2, 3, 4, 5, 6)),
        (-20, (0, 1, 2, 3, 4, 5, 6)),
    ],
)
def test_fixed_horizon_translation(tmp_path: Path, shift: int, origins: tuple[int, ...]) -> None:
    path = _project(tmp_path / "model.json", f"18,{shift},-99".encode())
    outcome = run_engine_project(path, detailed_cmd_diagnostics=False)
    assert outcome.status == "computed_unvalidated"
    assert outcome.control_order == (1, 7, 18, 7)
    assert tuple(h.print_id for h in outcome.hydrographs) == ("print_1", "print_2")
    assert tuple(map(float, outcome.physical_time_hours)) == tuple(i * 0.5 for i in range(7))
    before, after = (h.discharge_m3_s for h in outcome.hydrographs)
    _assert_printed(before, UPSTREAM)
    assert after == tuple(before[i] for i in origins)
    assert tuple((flow.series_id, flow.flow_m3_s) for flow in outcome.diagnostic_flows) == (
        ("code18:3:translation_after_flow", after),
        ("code18:3:translation_before_flow", before),
    )

    selected = EngineSelection.for_engine("python")
    engineering = run_engine_project(path, selection=selected)
    ordinary = run_engine_project(_project(tmp_path / "ordinary.json", f"8,{shift},-99".encode()), selection=selected)
    assert engineering.status == ordinary.status == "computed_unvalidated"
    assert engineering.effective_selection == selected
    assert engineering.hydrographs == ordinary.hydrographs
    assert ordinary.diagnostic_flows == ()
    assert engineering.physical_time_hours == ordinary.physical_time_hours
    assert tuple(map(float, engineering.physical_time_hours)) == tuple(i * 0.5 for i in range(7))
    engineering_before, engineering_after = (h.discharge_m3_s for h in engineering.hydrographs)
    assert engineering_after == tuple(engineering_before[i] for i in origins)
    assert tuple((flow.series_id, flow.flow_m3_s) for flow in engineering.diagnostic_flows) == (
        ("code18:3:translation_after_flow", engineering_after),
        ("code18:3:translation_before_flow", engineering_before),
    )
    assert all(flow.control_index_one_based == 3 for flow in engineering.diagnostic_flows)
    assert all(flow.reach_id is None and flow.subarea_id is None for flow in engineering.diagnostic_flows)


@pytest.mark.parametrize(
    ("controls", "areas", "stm", "par", "expected"),
    [
        (
            b"18,2,-99\n5,1,-99",
            b"1",
            STM,
            PAR,
            ("0.0000", "0.0000", "0.0000", "0.3472", "1.3889", "2.7778", "4.1667"),
        ),
        (
            b"18,-2,-99\n5,1,-99",
            b"1",
            STM,
            PAR,
            ("2.0833", "2.7778", "4.1667", "3.8194", "1.3889", "0.0000", "0.0000"),
        ),
        (
            b"18,-4,-99\n5,1,-99",
            b"1",
            STM,
            PAR.replace(b"0.5,1", b"0.5,0.8"),
            ("5.1430", "3.3191", "0.7315", "2.0208", "1.8415", "0.0000", "0.0000"),
        ),
        (
            b"18,-2,-99\n1,1,-99,Sub-area B",
            b"1,2",
            STM.replace(b"25,-99", b"25,13,-99"),
            PAR,
            ("1.7778", "2.8978", "5.3724", "7.0197", "6.9486", "3.9508", "0.7902"),
        ),
    ],
)
def test_translation_before_later_reach_or_source(
    tmp_path: Path, controls: bytes, areas: bytes, stm: bytes, par: bytes, expected: tuple[str, ...]
) -> None:
    path = _project(tmp_path / "model.json", controls, areas=areas, stm=stm, par=par)
    outcome = run_engine_project(path)
    assert outcome.status == "computed_unvalidated"
    assert outcome.python_diagnostics is not None
    assert outcome.python_diagnostics["ordered_reach_ids"] == ("reach_1", "reach_2")
    translated, upstream = (flow.flow_m3_s for flow in outcome.diagnostic_flows)
    assert upstream == outcome.hydrographs[0].discharge_m3_s
    routed = outcome.hydrographs[1].discharge_m3_s
    assert routed != translated
    _assert_printed(routed, expected)
    if controls.startswith(b"18,-"):
        assert routed[0] == translated[0] > 0


@pytest.mark.parametrize("engine", ["python", "python-cmd"])
def test_diagnostic_order_and_horizon_volume_in_exports(tmp_path: Path, engine: str) -> None:
    model = parse_run_bytes(PAR, _catg(b"8,1,-99\n18,-2,-99\n18,1,-99"), STM).model
    path = tmp_path / "model.json"
    write_project(
        path, Project("translation", "explicit", EmbeddedRun(model), engine=EngineSelection.for_engine(engine))
    )
    batch = run_project_events(path, (ProjectEvent("one"),))
    (outcome,) = batch.outcomes
    original, terminal = (h.discharge_m3_s for h in outcome.hydrographs)
    assert terminal == (*original[:-1], 0.0)
    after1, before1, after2, before2 = (item.flow_m3_s for item in outcome.diagnostic_flows)
    assert before1 == (0.0, *original[:-1])
    assert after1 == (*original[1:-1], 0.0, 0.0)
    assert before2 == after1
    assert after2 == terminal
    assert tuple(x.control_index_one_based for x in outcome.diagnostic_flows) == (4, 4, 5, 5)
    assert all(x.reach_id is None and x.subarea_id is None for x in outcome.diagnostic_flows)

    # An advance can move a wet ordinate to elapsed time zero, where its
    # physical trapezoid weight differs from the native inclusive sum weight.
    change = assess_cmd_deviation(after1, before1, timestep_hours=0.5)
    assert change.peak_index_offset == -2
    assert sum(after1) == sum(before1)
    assert change.volume_difference_m3 == pytest.approx(900 * (before1[-1] - after1[0]))
    rows = tuple(csv.DictReader(StringIO(batch.to_csv())))
    for series in outcome.diagnostic_flows:
        selected = [row for row in rows if series.series_id in row.values()]
        assert len(selected) == 7
        assert all(not row["print_id"] and not row["native_inclusive_reported_volume_m3"] for row in selected)
        assert series.series_id in batch.to_json()
        assert series.series_id in batch.to_text()


@pytest.mark.parametrize("shift", [0, 2, -2])
def test_code8_only_emits_ordinary_prints(tmp_path: Path, shift: int) -> None:
    path = _project(tmp_path / "eight.json", f"8,{shift},-99".encode())
    diagnostic = _project(tmp_path / "eighteen.json", f"18,{shift},-99".encode())
    outcome = run_engine_project(path)
    assert outcome.status == "computed_unvalidated"
    assert outcome.diagnostic_flows == ()
    assert outcome.hydrographs == run_engine_project(diagnostic).hydrographs


@pytest.mark.parametrize("record", [b"18,-2.0,-99,Translation", b"18\n-2\n-99,Translation", b"18,-2,\n-99,Translation"])
def test_translation_grammar_has_separate_source_operand_and_preserves_bytes(record: bytes) -> None:
    source = _catg(record)
    parsed = parse_catg(source)
    control = parsed.model.controls[2]
    assert control == ControlStep(18, label="Translation", translation_increments=-2)
    assert original_bytes(parsed, current_model=parsed.model) == source
    (span,) = (span for span in parsed.source_map if span.field == "translation_increments")
    assert span.source_text in ("-2", "-2.0")
    with pytest.raises(CatgWriterLossError, match="Edited translation CATG"):
        serialize_catg(parsed.model)
    with pytest.raises(ValueError, match="cannot represent edits"):
        original_bytes(
            parsed,
            current_model=replace(
                parsed.model,
                controls=(
                    *parsed.model.controls[:2],
                    replace(control, translation_increments=2),
                    parsed.model.controls[3],
                ),
            ),
        )


@pytest.mark.parametrize("record", [b"8,-1.5,-99", b"8,2,0", b"8,2", b"18,NaN,-99", b"18,16777217,-99"])
def test_malformed_translation_rejected(record: bytes) -> None:
    with pytest.raises(FormatProblem):
        parse_catg(_catg(record))


def test_translation_requires_active_branch_and_reference_backend(tmp_path: Path) -> None:
    with pytest.raises(FormatProblem, match="running hydrograph"):
        parse_catg(_catg(b"3\n8,2,-99"))
    with pytest.raises(ValueError, match="cannot reference"):
        ControlStep(8, reach_id="reach_1", translation_increments=-2)
    path = _project(tmp_path / "model.json", b"18,-2,-99")
    conservative = run_engine_project(path, selection=EngineSelection.for_engine("python", "conservative-theta-64-v1"))
    assert conservative.status == "unsupported_feature"
    assert conservative.diagnostic_flows == ()
    assert conservative.hydrographs == ()
    engineering_compiled = run_engine_project(
        path, selection=EngineSelection.for_engine("python"), reach_implementation="numba"
    )
    assert engineering_compiled.status == "unsupported_feature"
    assert engineering_compiled.effective_inputs["reach_implementation"] == "numba"
    assert engineering_compiled.diagnostic_flows == engineering_compiled.hydrographs == ()
    assert "ordinary natural-reach" in engineering_compiled.diagnostics[0].message
    compiled = run_engine_project(path, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert compiled.status == "unsupported_feature"
    assert compiled.diagnostics[0].code == "cmd_compiled_translation"


def test_file_backed_translation_preserves_hashes_and_source_bytes(tmp_path: Path) -> None:
    sources = (PAR, _catg(b"18,-2,-99"), STM)
    names = ("model.par", "model.catg", "storm.stm")
    for name, source in zip(names, sources, strict=True):
        (tmp_path / name).write_bytes(source)
    parameters, catchment, storm = (
        SourceFile(name, sha256(source).hexdigest()) for name, source in zip(names, sources, strict=True)
    )
    project = tmp_path / "legacy.json"
    write_project(project, Project("translation", "legacy-rorb", LegacyRunFiles(parameters, catchment, storm)))
    result = run_engine_project(project)
    assert result.status == "computed_unvalidated"
    assert dict(result.source_file_hashes)[catchment.path] == catchment.sha256
    assert result.hydrographs[1].discharge_m3_s == result.diagnostic_flows[0].flow_m3_s
    assert tuple((tmp_path / name).read_bytes() for name in names) == sources


def test_translation_with_unqualified_extended_reach_is_explicitly_refused(tmp_path: Path) -> None:
    source = _catg(b"18,-2,-99").replace(b"\r\n1\r\n1,1,-99", b"\r\n4\r\n1,1,-99")
    model = parse_run_bytes(PAR, source, STM).model
    assert from_json(to_json(model)) == model
    target = tmp_path / "mixed.json"
    write_project(target, Project("translation-extended-reach", "explicit", EmbeddedRun(model)))
    result = run_engine_project(target)
    assert result.status == "unsupported_feature"
    assert result.diagnostics[0].code == "cmd_translation_reach_type"
