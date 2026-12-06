"""Synthetic source and engine checks for the terminal dummy-gauge layout."""

from pathlib import Path

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.integration import parse_run_bytes
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.rorb_codec import FormatProblem, original_bytes, parse_catg
from pyrorb.rorb_model import from_json, to_json

SOURCE = """Synthetic connector and dummy gauges
C RORB_GE 6.49
C #FILE COMMENTS
C 1
C Recorded synthetic labels
C #SUB-AREA AREA COMMENTS
C 1
C Recorded source areas
C #IMPERVIOUS FRACTION COMMENTS
C 0
C #BACKGROUND IMAGE
C T F
C #NODES
C 6
C 1 0 0 1 1 0 6 Alpha 10.000000 0 0 0 1
C 10000000.000000
C 2 2 0 1 0 0 4 0.000000 0 72 0 0
C First gauge
C 3 0 1 1 1 0 4 Beta 20.000000 0 0 0 0
C 4 3 0 1 0 0 5 0.000000 0 0 0 0
C 5 4 0 1 0 1 0 0.000000 0 72 0 0
C Terminal gauge
C 6 1 0 1 0 0 2 0.000000 0 70 0 0
C C Upper
C #REACHES
C 5
C 1 1 6 0 1 0 2 0 1 0
C 0
C 0
C 2 6 2 0 1 0 3 0 1 0
C 1
C 0
C 3 2 4 0 5 0 0 0 1 0
C 2
C 0
C 4 3 4 0 1 0 4 0 1 0
C 0
C 1
C 5 4 5 0 1 0 5 0 1 0
C 3
C 0
C #STORAGES
C 0
C #INFLOW/OUTFLOW
C 0
C END RORB_GE
1
1,2,-99,Reach 1 node 1 Sub-area Alpha, Reach - Generate and route
7,Print
C Upper
5,3,-99,Reach 2 Reach - Route running hydrograph
7.2,Print
First gauge
3,Store
1,4,-99,Reach 4 node 3 Sub-area Beta, Reach - Generate and route
4,Add
5,5,-99,Reach 5 Reach - Route running hydrograph
7.2,Print
Terminal gauge
0
10.00000,20.00000,-99
0,-99,No impervious areas in system
"""


def test_ge649_connector_keeps_original_sites_and_routes(tmp_path: Path) -> None:
    raw = SOURCE.encode()
    parsed = parse_catg(raw)
    assert original_bytes(parsed) == raw
    assert from_json(to_json(parsed.model)) == parsed.model
    assert parsed.dialect == "rorb_ge_649"
    assert [r.length_km for r in parsed.model.reaches] == [2, 3, 4, 5]
    assert [point.label for point in parsed.model.print_locations] == ["C Upper", "First gauge", "Terminal gauge"]
    spans = {span.field: span.source_text for span in parsed.source_map}
    assert spans["graphical_connector_reach_id"] == "3"
    assert spans["print_2_graphical_node_id"] == "2"
    fixtures = Path(__file__).parent / "fixtures/rorb/cmd644-gauging/dummy-design"
    par = (fixtures / "model.par").read_bytes()
    storm = (fixtures / "event.stm").read_bytes().replace(b"40,50,65,-99", b"40,50,-99")
    model = parse_run_bytes(par, raw, storm).model
    assert model.interstation_boundaries == (3,)
    path = tmp_path / "model.json"
    write_project(path, Project("ge649-gauges", "legacy-rorb", EmbeddedRun(model)))
    result = run_engine_project(path)
    assert result.status == "computed_unvalidated"
    assert result.requested_print_ids == ("print_1", "print_2", "print_3")
    assert all(max(site.discharge_m3_s) > 0 for site in result.hydrographs)


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ("C 3 2 4 0 5 0 0 0", "C 3 2 4 0 5 0 0.1 0", "positive natural reaches"),
        ("C 10000000.000000\n", "", "Missing GE 6.49 node area comment"),
        ("C 1\nC Recorded source areas", "C 2\nC Recorded source areas", "count does not match"),
        ("C C Upper", "C Different label", "remaining graphical print node"),
        ("C 3 2 4 0 5 0 0 0 1 0", "C 3 2 4 0 5 0 0 0 2 0", "coordinate count"),
    ],
)
def test_ge649_source_requires_exact_graphical_binding(before: str, after: str, reason: str) -> None:
    with pytest.raises(FormatProblem, match=reason):
        parse_catg(SOURCE.replace(before, after).encode())
