"""Cross-event and cross-site selection uses named, complete populations."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb.calibration import Target, Trial
from pyrorb.calibration_study import score_study
from pyrorb.multi_site import Candidate, IsaTrial, Report, search
from pyrorb.project_json import import_rorb_project, load_project, save_project_as, write_project
from pyrorb.rorb_model import PatternBasis

_PAR = Path(__file__).parent / "fixtures/rorb/cmd644-gauging/dummy-design/model.par"


def _report(path: Path, event: str, il: int, *, reverse: bool) -> Report:
    upper = IsaTrial(1, "u", Trial(2, il, 1, 1))
    lower = IsaTrial(2, "d", Trial(8, 12, 4, 1))
    choices = (
        Candidate("base", (upper, lower)),
        Candidate("edited", (upper, replace(lower, trial=Trial(6, 12, 4, 1)))),
    )
    targets = (Target(event, "print_1", peak_m3_s=2), Target(event, "print_2", peak_m3_s=4))
    return search(path, targets[::-1] if reverse else targets, choices[::-1] if reverse else choices, budget=2)


def test_two_storm_two_gauge_study(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    write_project(path, import_rorb_project(path, identifier="one", rainfall_profile="legacy-rorb", parameters=_PAR))
    run = load_project(path).run
    other = tmp_path / "two.json"
    changed = replace(run.storm, depths_mm=tuple(v + Decimal(10) for v in run.storm.depths_mm))
    save_project_as(path, other, effective_run=replace(run, storm=changed))
    first = _report(path, "one", 2, reverse=False)
    second = _report(other, "two", 5, reverse=True)
    events = {"two": 3.0, "one": 1.0}
    sites = {"print_1": 2.0, "print_2": 1.0}

    def compare(row: Report) -> tuple[float | None, ...]:
        study = score_study((first, row), objective="peak_error_m3_s", event_weights=events, site_weights=sites)
        assert [s.candidate_id for s in study] == ["base", "edited"]
        return tuple(s.loss for s in study)

    a, b = first.results[0].scores
    d, c = second.results[1].scores
    residuals = [abs(t.peak_error_m3_s) for t in (a, b, c, d) if t.peak_error_m3_s is not None]
    u, v, w, x = residuals
    assert compare(second)[0] == pytest.approx((2 * u + v + 3 * (2 * w + x)) / 12)
    invalid = replace(second.results[1], scores=(), status="scoring_failed")
    losses = compare(replace(second, results=(second.results[0], invalid)))
    assert losses[0] is None
    assert losses[1] is not None
    with pytest.raises(ValueError, match="distinct"):
        compare(replace(second, storm_sha256=first.storm_sha256))
    with pytest.raises(ValueError, match="Missing storm forcing identity"):
        compare(replace(second, forcing_sha256=None))
    with pytest.raises(ValueError, match="Routing"):
        compare(
            replace(
                second,
                results=tuple(
                    replace(r, candidate=replace(r.candidate, candidate_id=key))
                    for r, key in zip(second.results, ("base", "edited"), strict=True)
                ),
            )
        )
    with pytest.raises(ValueError, match="candidate IDs"):
        compare(replace(second, results=second.results[:1]))
    with pytest.raises(ValueError, match="weights"):
        score_study((first, second), objective="peak_error_m3_s", event_weights=events, site_weights={"print_1": 1})

    def observed(report: Report) -> Report:
        targets = tuple(
            Target(t.event_id, t.print_id, hours=(0.0, 1.0), discharge_m3_s=(1.0, 2.0)) for t in report.targets
        )
        return replace(report, targets=targets)

    with pytest.raises(ValueError, match="Repeated observation"):
        score_study(
            (observed(first), observed(second)), objective="rmse_m3_s", event_weights=events, site_weights=sites
        )


def test_study_rejects_identical_effective_rainfall(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    write_project(path, import_rorb_project(path, identifier="one", rainfall_profile="legacy-rorb", parameters=_PAR))
    run = load_project(path).run
    other = tmp_path / "two.json"
    equivalent = replace(
        run.storm,
        pattern_basis=PatternBasis.RELATIVE_WEIGHTS,
        percentages=tuple(v / 10 for v in run.storm.percentages),
    )
    save_project_as(path, other, effective_run=replace(run, storm=equivalent))
    first = _report(path, "one", 2, reverse=False)
    second = _report(other, "two", 5, reverse=True)
    assert first.storm_sha256 != second.storm_sha256
    assert first.forcing_sha256 == second.forcing_sha256
    with pytest.raises(ValueError, match="distinct"):
        score_study(
            (first, second),
            objective="peak_error_m3_s",
            event_weights={"one": 1, "two": 1},
            site_weights={"print_1": 1, "print_2": 1},
        )
