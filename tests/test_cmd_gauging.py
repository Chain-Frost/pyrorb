"""Bounded original CMD comparison from a synthetic, source-bound gauge."""

from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from pyrorb.cmd_deviation import assess_cmd_deviation
from pyrorb.engine_execution import run_engine_project
from pyrorb.integration import parse_run_bytes
from pyrorb.project_json import EmbeddedRun, Project, write_project
from pyrorb.regression_metrics import token_interval
from pyrorb.rorb_codec import RorbFormatError, parse_design_stm, serialize_design_stm
from pyrorb.rorb_documents import RorbSource
from pyrorb.rorb_out import checked_canonical_report, inspect_output
from pyrorb.rorb_readers.output_reader import bind_output_site_columns

OBSERVED = Path(__file__).parent / "fixtures/rorb/cmd644-gauging/observed-design"


def test_observed_design_source_and_native_comparison(tmp_path: Path) -> None:
    run = parse_run_bytes(*((OBSERVED / name).read_bytes() for name in ("model.par", "model.catg", "event.stm"))).model
    assert tuple(step.code for step in run.catchment.controls) == (1, 2, "7.1")
    assert parse_design_stm(serialize_design_stm(run.storm)).model == run.storm
    observed = run.storm.observed_hydrograph
    assert observed is not None
    assert (observed.label, observed.start_increment, observed.finish_increment) == ("Observed Outlet", 2, 22)
    assert observed.discharge_m3_s[-2:] == (Decimal(1), Decimal(0))

    project = tmp_path / "project.json"
    write_project(project, Project("gauge", "explicit", EmbeddedRun(run)))
    outcome = run_engine_project(project)
    assert outcome.status == "computed_unvalidated"
    assert tuple(graph.print_id for graph in outcome.hydrographs) == ("print_1", "print_1_actual")
    assert outcome.hydrographs[1].discharge_m3_s[:5] == (0, 0, 0, 1, 3)

    source = RorbSource.read(OBSERVED / "native.out")
    document = checked_canonical_report(source)
    columns = bind_output_site_columns(document)
    assert tuple(site.description for site in columns) == (
        "Gauging station at: Observed Outlet - Calculated",
        "Gauging station at: Observed Outlet - Actual",
    )
    report = inspect_output(source).hydrographs
    assert report is not None
    assert report.columns == ("Hyd001", "Hyd002")
    assert len(report.rows) == len(outcome.physical_time_hours) == 21
    for row, hour in zip(report.rows, outcome.physical_time_hours, strict=True):
        assert row.time_hours - Decimal(hour) == Decimal("0.5")
    scalars = document.section("reported_scalars")
    assert scalars.valid
    for index, graph in enumerate(outcome.hydrographs):
        values = tuple(float(row.values[index]) for row in report.rows)
        for value, row in zip(graph.discharge_m3_s, report.rows, strict=True):
            lower, upper = token_interval(str(row.values[index]))
            assert lower <= Fraction(value) <= upper
        deviation = assess_cmd_deviation(graph.discharge_m3_s, values, timestep_hours=0.5)
        assert deviation.peak_index_offset == 0
        calculated = (
            ("Peak discharge", Fraction(max(graph.discharge_m3_s))),
            ("Time to peak", Fraction(deviation.python_peak_index, 2)),
            ("Volume", 1800 * sum(map(Fraction, graph.discharge_m3_s))),
        )
        for family, value in calculated:
            matches = [row for row in scalars.rows if row["family"] == family and row["ordinal"] == index + 1]
            assert len(matches) == 1
            lower, upper = token_interval(str(matches[0]["token"]))
            assert lower <= value <= upper


@pytest.mark.parametrize("mode", [b"FIT", b"TEST"])
def test_observed_design_parser_refuses_other_modes(mode: bytes) -> None:
    storm = (OBSERVED / "event.stm").read_bytes()
    with pytest.raises(RorbFormatError, match="explicit DESIGN") as failure:
        parse_design_stm(storm.replace(b"DESIGN", mode))
    assert failure.value.status == "unsupported"


def test_observed_design_rejects_truncated_ordinates() -> None:
    storm = (OBSERVED / "event.stm").read_bytes()
    with pytest.raises(RorbFormatError, match="inclusive start/finish"):
        parse_design_stm(storm.replace(b"2,22,-99", b"2,23,-99"))
