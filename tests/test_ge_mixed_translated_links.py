"""Bounded GE translated-link source and independent wet CMD regressions."""

from csv import DictReader
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from pyrorb._cmd644.geometry import compute_geometry
from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.cmd_engine import adapt_event
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.integration import parse_run_bytes
from pyrorb.project_json import EmbeddedRun, Project, load_project, write_project
from pyrorb.rorb_codec import RorbFormatError, original_bytes, parse_catg
from pyrorb.rorb_model import from_json, to_json

_FIXTURES = Path(__file__).parent / "fixtures" / "rorb" / "ge-mixed-translated-links"


@pytest.mark.parametrize(
    ("name", "code", "label", "digest"),
    [
        ("code8.catg", 8, "Outlet", "17b633269935bd9f86bdeebbcbc3aeed5ded1563bcbb6e0e882a61073d4af233"),
        ("code18.catg", 18, "Outlet", "a9e028a9392d48c81ca72ce142c34ff433be7fa8c555444ead5db31fee9101d2"),
        ("code8-native.catg", 8, "", "4ccd095b7a1191f99ba4269926c2c5f63efeab603ebff1cb149808f986d4e803"),
        ("code18-native.catg", 18, "", "0eb2481413e067417d7d99952db931f59cb2d2954c3799b7f9fa7b949a6ae5f4"),
    ],
)
def test_mixed_ge_translation_replaces_routing(name: str, code: int, label: str, digest: str) -> None:
    data = (_FIXTURES / name).read_bytes()
    assert sha256(data).hexdigest() == digest
    parsed = parse_catg(data)
    assert original_bytes(parsed) == data
    model = parsed.model
    assert from_json(to_json(model)) == model
    assert tuple(step.code for step in model.controls) == (1, code, 5, 5, 7)
    assert model.controls[1].translation_increments == -2
    assert model.controls[1].reach_id is None
    assert tuple(reach.length_km for reach in model.reaches) == (Decimal("1.7"), Decimal("2.4"), Decimal("4.2"))
    assert [point.label for point in model.print_locations] == [label]
    fields = {span.field: span.source_text for span in parsed.source_map}
    translation = {
        key.removeprefix("control_2_graphical_translation_"): value
        for key, value in fields.items()
        if key.startswith("control_2_graphical_translation_")
    }
    assert translation == {
        "reach_id": "2",
        "upstream_node_id": "2",
        "downstream_node_id": "3",
        "shift": "-2",
        "inactive_reach_type": "2",
        "print_flag": str(int(code == 18)),
        "inactive_length_km": "2.100",
        "inactive_slope_percent": "0.150",
    }
    assert fields["reach_2_graphical_reach_id"] == "3"
    assert fields["print_1_graphical_node_id"] == "5"


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        (b"C      1          2.500", b"C    1.0          2.500", "canonical graphical node"),
        (b"     2 A", b"   2.0 A", "canonical graphical node"),
        (b"18, -2,  -99", b"18, -3,  -99", "signed shift"),
        (b"-2 2 1", b"-2 2 0", "signed shift"),
        (b"2     3             -2", b"2     4             -2", "endpoints disagree"),
        (b"5, 3, 2.400, .100", b"5, 3, 2.400, .150", "slope or flags disagree"),
        (
            b"Reach 3                           Reach R3",
            b"Reach 2                           Reach R3",
            "annotation disagrees",
        ),
        (b"C  T  F", b"C  F  F", "background-image flags"),
    ],
)
def test_mixed_ge_translation_rejects_contradictions(before: bytes, after: bytes, message: str) -> None:
    data = (_FIXTURES / "code18-native.catg").read_bytes()
    assert before in data
    with pytest.raises(RorbFormatError, match=message):
        parse_catg(data.replace(before, after, 1))


def _mixed_cmd_project(tmp_path: Path, *, outside_profile: bool = False) -> Path:
    parameters = (_FIXTURES / "reference.par").read_bytes()
    catg = (_FIXTURES / "catchment.catg").read_bytes()
    storm = (_FIXTURES / "storm.stm").read_bytes()
    assert sha256(parameters).hexdigest() == "d662508a8a80c220c6621c562eb1016e8eac6c6ac7c33117ff98b8c3e029452c"
    assert sha256(catg).hexdigest() == "e3f79214c8f62324843427e067f92601fdbecb93c11c2f78f3a481e6d98eb17a"
    assert sha256(storm).hexdigest() == "c0df83141d8b9c1f591441e2b01c05e4a54e5c75d724672ba91ac3e584579701"
    if outside_profile:
        assert b"18,-2,-99" in catg
        catg = catg.replace(b"18,-2,-99", b"18,-3,-99", 1)
    parsed = parse_run_bytes(parameters, catg, storm)
    assert original_bytes(parsed.catchment) == catg
    path = tmp_path / "event.json"
    write_project(path, Project("romb1-mixed-cmd", "legacy-rorb", EmbeddedRun(parsed.model)))
    return path


def test_wet_mixed_cmd_translation_matches_all_native_columns(tmp_path: Path) -> None:
    project = _mixed_cmd_project(tmp_path)
    output = run_engine_project(project)
    assert output.status == "computed_unvalidated", output.diagnostics
    assert [series.print_id for series in output.hydrographs] == ["print_1", "print_2", "print_3"]
    assert [series.series_id for series in output.diagnostic_flows] == [
        "code18:5:translation_after_flow",
        "code18:5:translation_before_flow",
    ]
    before, after, outlet = (series.discharge_m3_s for series in output.hydrographs)
    diagnostic_after, diagnostic_before = (series.flow_m3_s for series in output.diagnostic_flows)
    assert diagnostic_after == after == (*before[2:], 0.0, 0.0)
    assert diagnostic_before == before

    reference = _FIXTURES / "mixed-cmd.csv"
    assert (
        sha256(reference.read_bytes()).hexdigest() == "254ed09c0b22d17438cdeafdd17aec186cc415462f8b3c7040194efdc232dc84"
    )
    with reference.open(encoding="ascii", newline="") as stream:
        rows = tuple(DictReader(stream))
    assert len(rows) == 69
    assert tuple(Decimal(time) for time in output.physical_time_hours) == tuple(
        Decimal(row["elapsed_hours"]) for row in rows
    )
    assert tuple(Decimal(row["native_table_hours"]) for row in rows) == tuple(
        Decimal(row["elapsed_hours"]) + Decimal("0.25") for row in rows
    )
    assert tuple(int(row["native_inc"]) for row in rows) == tuple(range(1, 70))
    sites = (before, diagnostic_after, diagnostic_before, after, outlet)
    for i, (site, peak_time) in enumerate(zip(sites, (1.5, 1.0, 1.5, 1.0, 1.0), strict=True), start=1):
        tokens = tuple(row[f"Hyd{i:03d}"] for row in rows)
        assert tuple(format(value, ".4f") for value in site) == tokens
        comparison = assess_cmd_deviation(site, tuple(map(float, tokens)), timestep_hours=0.25)
        assert comparison.peak_index_offset == 0
        assert site.index(max(site)) * 0.25 == peak_time
        assert format(max(site), ".2f") == ("11.99" if i == 5 else "13.65")
        assert format(sum(site) * 900, ".2E") == "4.00E+04"

    model = load_project(project)
    assert tuple(reach.length_km for reach in model.run.catchment.reaches) == (
        Decimal("1.7"),
        Decimal("2.1"),
        Decimal("2.4"),
        Decimal("4.2"),
    )
    geometry = compute_geometry(adapt_event(model))
    assert format(geometry.mean_distance, ".2f") == "10.40"
    assert tuple(format(reach.relative_delay, ".3f") for reach in geometry.reaches) == (
        "0.163",
        "0.108",
        "0.081",
        "0.000",
    )
    compiled = run_engine_project(project, cmd_implementation="numba", detailed_cmd_diagnostics=False)
    assert compiled.status == "unsupported_feature"
    assert compiled.diagnostics[0].code == "cmd_compiled_translation"


def test_cmd_translation_outside_the_wet_mixed_profile_is_refused(tmp_path: Path) -> None:
    output = run_engine_project(_mixed_cmd_project(tmp_path, outside_profile=True))
    assert output.status == "unsupported_feature"
    assert output.diagnostics[0].code == "cmd_translation_reach_type"


def test_engineering_translation_preserves_mixed_typed_reach_print_identities(tmp_path: Path) -> None:
    # Reuse the #436 native-qualified CMD model; compare a separate engineering run.
    project = _mixed_cmd_project(tmp_path)
    reference = run_engine_project(project)
    selected = EngineSelection.for_engine("python")
    result = run_engine_project(project, selection=selected)
    assert reference.status == result.status == "computed_unvalidated"
    assert result.effective_selection == selected
    assert result.native_raw_time_tokens == result.native_raw_increment_tokens == ()
    assert result.native_clock_convention is None
    assert result.native_parity_status == "not_assessed"
    assert tuple(map(Decimal, result.physical_time_hours)) == tuple(map(Decimal, reference.physical_time_hours))
    assert tuple(flow.print_id for flow in result.hydrographs) == tuple(flow.print_id for flow in reference.hydrographs)
    assert tuple(flow.series_id for flow in result.diagnostic_flows) == tuple(
        flow.series_id for flow in reference.diagnostic_flows
    )
    before, after, outlet = (series.discharge_m3_s for series in result.hydrographs)
    diagnostic_after, diagnostic_before = (series.flow_m3_s for series in result.diagnostic_flows)
    assert diagnostic_after == after == (*before[2:], 0.0, 0.0)
    assert diagnostic_before == before
    assert outlet != after
    for predicted, cmd in zip(result.hydrographs, reference.hydrographs, strict=True):
        comparison = assess_cmd_deviation(predicted.discharge_m3_s, cmd.discharge_m3_s, timestep_hours=0.25)
        assert comparison.sample_count == 69
        assert comparison.peak_index_offset == 0
    for predicted, cmd in zip(result.diagnostic_flows, reference.diagnostic_flows, strict=True):
        comparison = assess_cmd_deviation(predicted.flow_m3_s, cmd.flow_m3_s, timestep_hours=0.25)
        assert comparison.sample_count == 69
        assert comparison.peak_index_offset == 0
