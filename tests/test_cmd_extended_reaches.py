"""Wet ordinary CMD reaches and their CATG/project boundaries."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb._cmd644.geometry import compute_geometry
from pyrorb._cmd644.preparation import prepare
from pyrorb._cmd644.routing import route_network
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.cmd_engine import adapt_event
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.project_json import EmbeddedRun, LegacyRunFiles, Project, import_rorb_project, load_project, write_project
from pyrorb.reach_analysis import audit_reach_balance
from pyrorb.rorb_codec import CatgWriterLossError, RorbFormatError, original_bytes, parse_catg, serialize_catg
from pyrorb.rorb_model import ReachType, from_json, to_json

_GRAPHICS = (
    "Ordinary reach probe\nC RORB_GE 002\nC #NODES\nC 0\nC #REACHES\nC 0\n"
    "C #STORAGES\nC 0\nC #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n"
)
_PARAMETERS = (
    b"# BEGIN\nCat file :catchment.catg\nStm file :storm.stm\nLumped kc:T\nVerbosity:3\n"
    b"Lossmodel:1\nNum ISA  :1\nISA 1    :2.5,0.8\nNum burst:1\nISA 1    :0,0\n# END\n"
)
_STORM = b"Reach probe\nDESIGN\n0.25,68,1,1,1,-99\n0,4\nTemporal weights\n10,30,45,15,-99\n"
_MIXED = ("1,1,1.7,-99", "5,4,4.2,-99", "7", "Before junction", "2,2,2.1,0.15,-99", "5,3,2.4,0.1,-99")
_BOUNDS = (
    "1,2,0.6,0.01,-99",
    "5,2,1.1,0.05,-99",
    "5,2,1.2,5,-99",
    "5,2,1.3,10,-99",
    "5,3,0.7,0.01,-99",
    "5,3,1.1,0.05,-99",
    "5,3,1.2,5,-99",
    "5,3,1.3,10,-99",
)


def _catg(header: str, controls: tuple[str, ...], areas: str = "2.0") -> bytes:
    return (_GRAPHICS + "\n".join((header, *controls, "7", "Outlet", "0", areas + ",-99", "0,-99", ""))).encode()


def _project(tmp_path: Path, catg: bytes, depths: bytes = b"20,-99\n", *, linear: bool = False) -> Path:
    parameters = _PARAMETERS.replace(b"2.5,0.8", b"2.5,1") if linear else _PARAMETERS
    parsed = parse_run_bytes(parameters, catg, _STORM + depths)
    assert original_bytes(parsed.catchment) == catg
    assert from_json(to_json(parsed.model)) == parsed.model
    target = tmp_path / "event.json"
    write_project(target, Project("ordinary-reach-probe", "legacy-rorb", EmbeddedRun(parsed.model)))
    return target


@pytest.mark.parametrize(
    ("kind", "record", "length", "slope", "printed_delay", "printed_peak"),
    [
        (ReachType.UNLINED, "1,2.1,0.15,-99", "2.1", "0.15", 0.536, 8.132),
        (ReachType.LINED, "1,2.4,0.1,-99", "2.4", "0.1", 0.351, 10.69),
        (ReachType.DROWNED, "1,2.0,-99", "2.0", None, 0.0, 20.0),
    ],
)
def test_homogeneous_reach_headers(
    tmp_path: Path,
    kind: ReachType,
    record: str,
    length: str,
    slope: str | None,
    printed_delay: float,
    printed_peak: float,
) -> None:
    project = _project(tmp_path, _catg(str(int(kind)), (record,)))
    loaded = load_project(project)
    reach = loaded.run.catchment.reaches[0]
    assert reach.reach_type is kind
    assert reach.length_km == Decimal(length)
    assert reach.slope_percent == (None if slope is None else Decimal(slope))
    geometry = compute_geometry(adapt_event(loaded))
    assert geometry.mean_distance == pytest.approx(float(length))
    assert geometry.reaches[0].relative_delay == pytest.approx(printed_delay, abs=0.0005)
    assert geometry.reaches[0].coefficient == pytest.approx(2.5 * printed_delay, abs=0.00125)
    result = run_engine_project(project)
    assert result.status == "computed_unvalidated", result.diagnostics
    q = result.hydrographs[0].discharge_m3_s
    assert len(q) == 69
    assert max(q) == pytest.approx(printed_peak, rel=0.0005)


def test_mixed_network_preserves_source_type_slope_and_copy(tmp_path: Path) -> None:
    catg = _catg("0, Mixed", _MIXED, "2.0,3.0").replace(b"0.15,-99", b"0.150D0,-99, Unlined").replace(b"\n", b"\r\n")
    target = _project(tmp_path, catg, b"20,11,-99\n")
    parsed = parse_catg(catg)
    assert [(item.field, item.source_text) for item in parsed.source_map if "_slope_" in item.field] == [
        ("reach_3_slope_percent", "0.150D0"),
        ("reach_4_slope_percent", "0.1"),
    ]
    assert [item.reach_type for item in parsed.model.reaches] == [ReachType(i) for i in (1, 4, 2, 3)]
    with pytest.raises(CatgWriterLossError, match="extended-reach"):
        serialize_catg(parsed.model)
    event = adapt_event(load_project(target))
    geometry = compute_geometry(event)
    assert geometry.distances == pytest.approx((10.4, 4.5))
    assert geometry.mean_distance == pytest.approx(6.86)
    assert [item.relative_delay for item in geometry.reaches] == pytest.approx((0.248, 0, 0.164, 0.123), abs=0.0005)
    routed = route_network(event, geometry, prepare(event))
    drowned = routed.reaches[1]
    assert drowned.incoming == drowned.q == routed.prints[0].q
    assert max(drowned.q) > 0
    assert not any(drowned.s)
    assert max(routed.prints[1].q) > 0
    balance = audit_reach_balance(drowned.incoming, drowned.q, coefficient_k=0, exponent_m=0.8, time_step_hours=0.25)
    assert balance.closure_residual_m3 == balance.maximum_step_residual_m3 == 0
    engineering = run_engine_project(target, selection=EngineSelection.for_engine("python"))
    assert engineering.status == "computed_unvalidated", engineering.diagnostics
    for candidate, native in zip(engineering.hydrographs, routed.prints, strict=True):
        comparison = assess_cmd_deviation(candidate.discharge_m3_s, native.q, timestep_hours=0.25)
        assert comparison.peak_index_offset == 0
        assert comparison.max_absolute_ordinate_difference_pct_cmd_peak is not None
        assert comparison.max_absolute_ordinate_difference_pct_cmd_peak < 1.0


def test_fileback_project_retains_extended_catg_bytes(tmp_path: Path) -> None:
    catg = _catg("0", _MIXED, "2.0,3.0")
    params = tmp_path / "event.par"
    params.write_bytes(_PARAMETERS)
    (tmp_path / "catchment.catg").write_bytes(catg)
    (tmp_path / "storm.stm").write_bytes(_STORM + b"20,11,-99\n")
    target = tmp_path / "fileback.json"
    project = import_rorb_project(target, identifier="mixed", rainfall_profile="legacy-rorb", parameters=params)
    assert isinstance(project.model_source, LegacyRunFiles)
    assert (tmp_path / project.model_source.catchment.path).read_bytes() == catg
    write_project(target, project)
    loaded = load_project(target)
    assert loaded.run.catchment == parse_catg(catg).model
    assert (tmp_path / "catchment.catg").read_bytes() == catg
    outcome = run_engine_project(target)
    assert outcome.status == "computed_unvalidated", outcome.diagnostics
    assert outcome.control_order == (1, 5, 7, 2, 5, 7)
    assert outcome.requested_print_ids == ("print_1", "print_2")
    assert tuple(hydrograph.label for hydrograph in outcome.hydrographs) == ("Before junction", "Outlet")


def test_stored_slope_limits_do_not_change_physical_lengths(tmp_path: Path) -> None:
    target = _project(tmp_path, _catg("0", _BOUNDS))
    geometry = compute_geometry(adapt_event(load_project(target)))
    assert geometry.mean_distance == pytest.approx(8.5)
    assert [item.relative_delay for item in geometry.reaches] == pytest.approx(
        (0.050, 0.091, 0.031, 0.034, 0.041, 0.064, 0.007, 0.008), abs=0.0005
    )
    for first, second in ((0, 1), (2, 3), (4, 5), (6, 7)):
        a, b = geometry.reaches[first], geometry.reaches[second]
        assert a.relative_delay / a.length_km == pytest.approx(b.relative_delay / b.length_km, rel=2e-7)


@pytest.mark.parametrize(
    ("mode", "record"),
    [
        ("2", "1,1.2,-99"),
        ("3", "1,1.2,-0.01,-99"),
        ("4", "1,0.0,-99"),
        ("4", "1,1.2,0.15,-99"),
        ("0", "1,2,1.2,0.15,0"),
        ("0", "1,3,1.2,NaN,-99"),
        ("0", "1,5,1.2,-99"),
    ],
)
def test_invalid_extended_operands(mode: str, record: str) -> None:
    with pytest.raises(RorbFormatError) as error:
        parse_catg(_catg(mode, (record,)))
    assert error.value.status == "invalid"
    assert error.value.line == 13


@pytest.mark.parametrize("linear", [False, True])
def test_extended_reference_and_compiled_match_full_state(tmp_path: Path, *, linear: bool) -> None:
    pytest.importorskip("numba")
    from pyrorb._cmd644.compiled import compute_compiled, compute_compiled_sites  # noqa: PLC0415 -- optional lane

    target = _project(tmp_path, _catg("0", _MIXED, "2.0,3.0"), b"20,11,-99\n", linear=linear)
    event = adapt_event(load_project(target))
    geometry = compute_geometry(event)
    prepared = prepare(event)
    expected = route_network(event, geometry, prepared)
    actual_preparation, actual = compute_compiled(event, geometry)
    assert actual_preparation == prepared
    assert actual == replace(expected, reaches=tuple(replace(reach, states=(), steps=()) for reach in expected.reaches))
    sites = compute_compiled_sites(event, geometry)
    assert sites.prints == expected.prints
    assert sites.outlet == expected.outlet
    compiled = run_engine_project(target, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    reference = run_engine_project(target)
    assert compiled.status == reference.status == "computed_unvalidated", compiled.diagnostics
    assert compiled.hydrographs == reference.hydrographs
