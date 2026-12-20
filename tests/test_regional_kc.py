"""Independent analytical checks on retained synthetic whole and gauged projects."""

import math
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection
from pyrorb.project_json import LoadedProject, import_rorb_project, load_project, save_project_as, write_project
from pyrorb.regional_kc import KcMethod, adopt_regional_kc, estimate_regional_kc

_CASES = Path(__file__).parent / "fixtures/rorb/cmd644-gauging"


def _project(tmp_path: Path, case: str) -> Path:
    original = tmp_path / "original.json"
    imported = import_rorb_project(
        original, identifier="example", rainfall_profile="legacy-rorb", parameters=_CASES / case / "model.par"
    )
    write_project(original, imported)
    run = load_project(original).run
    # Both retained fixture PARs have m=1. Make a separate explicit m=0.8 project.
    rows = tuple(replace(row, m=Decimal("0.8")) for row in run.parameters.routing)
    working = tmp_path / "working.json"
    save_project_as(original, working, effective_run=replace(run, parameters=replace(run.parameters, routing=rows)))
    return working


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        (KcMethod.RORB_GENERAL, 2.2 * math.sqrt(10)),
        (KcMethod.YARRA_MARIBYRNONG, 1.19 * 10**0.56),
        (KcMethod.VICTORIA, 1.25 * 6.6),
        (KcMethod.PILBARA, 0.59 * 6.6),
    ],
)
def test_whole_catchment(tmp_path: Path, method: KcMethod, expected: float) -> None:
    loaded = load_project(_project(tmp_path, "observed-design"))
    receipt = estimate_regional_kc(loaded, method=method)
    (row,) = receipt.estimates
    # Two paths of 8 and 6 km weighted by areas of 3 and 7 km².
    assert row.descriptor_value == pytest.approx(10 if receipt.equation.descriptor == "area_km2" else 6.6)
    assert row.candidate_kc == pytest.approx(expected)
    assert row.original_kc == 3
    assert loaded.run.parameters.routing[0].kc == 3


@pytest.mark.parametrize(
    ("method", "descriptors", "estimates"),
    [
        (KcMethod.RORB_GENERAL, (8, 7), (2.2 * math.sqrt(8), 2.2 * math.sqrt(7))),
        (KcMethod.PILBARA, ((3 * 5 + 5 * 3) / 8, 10), (0.59 * 3.75, 5.9)),
    ],
)
def test_local_adoption(
    tmp_path: Path, method: KcMethod, descriptors: tuple[float, ...], estimates: tuple[float, ...]
) -> None:
    working = _project(tmp_path, "dummy-design")
    before = load_project(working)
    receipt = estimate_regional_kc(before, method=method)
    assert tuple(r.isa for r in receipt.estimates) == (1, 2)
    assert tuple(r.descriptor_value for r in receipt.estimates) == pytest.approx(descriptors)
    assert tuple(r.candidate_kc for r in receipt.estimates) == pytest.approx(estimates)
    assert tuple(i for r in receipt.estimates for i in r.subarea_ids) == before.run.storm.subarea_ids
    edited = adopt_regional_kc(before, receipt)
    adopted = tmp_path / "adopted.json"
    save_project_as(working, adopted, effective_run=edited)
    after = load_project(adopted)
    assert after.run == edited
    assert after.original_run == before.original_run
    assert after.project.source_bindings == before.project.source_bindings
    assert after.project.engine == before.project.engine
    assert after.file_hashes == before.file_hashes
    assert load_project(working) == before
    assert replace(edited.parameters, routing=before.run.parameters.routing) == before.run.parameters
    assert edited.catchment == before.run.catchment
    assert edited.storm == before.run.storm
    assert tuple(float(r.kc) for r in edited.parameters.routing) == pytest.approx(estimates)
    assert tuple(r.m for r in edited.parameters.routing) == (Decimal("0.8"),) * 2
    assert run_engine_project(adopted).status == "computed_unvalidated"
    with pytest.raises(FileExistsError):
        save_project_as(working, adopted, effective_run=edited)


def test_invalid_and_stale_candidates(tmp_path: Path) -> None:
    loaded = load_project(_project(tmp_path, "dummy-design"))
    original = load_project(tmp_path / "original.json")
    with pytest.raises(ValueError, match=r"m=0\.8"):
        estimate_regional_kc(original, method=KcMethod.RORB_GENERAL)
    receipt = estimate_regional_kc(loaded, method=KcMethod.RORB_GENERAL)
    with pytest.raises(ValueError, match="modified"):
        adopt_regional_kc(loaded, replace(receipt, estimates=receipt.estimates[::-1]))
    changed = replace(loaded, run=adopt_regional_kc(loaded, receipt))
    with pytest.raises(ValueError, match="different effective run"):
        adopt_regional_kc(changed, receipt)
    alternate = replace(loaded, project=replace(loaded.project, engine=EngineSelection.for_engine("python")))
    with pytest.raises(ValueError, match="python-cmd"):
        estimate_regional_kc(alternate, method=KcMethod.PILBARA)


def test_unrepresentable_area(tmp_path: Path) -> None:
    loaded = load_project(_project(tmp_path, "observed-design"))
    catchment = loaded.run.catchment
    first, last = catchment.subareas
    huge = replace(catchment, subareas=(replace(first, area_km2=Decimal("1e400")), last))
    model: LoadedProject = replace(loaded, run=replace(loaded.run, catchment=huge))
    with pytest.raises(ValueError, match="finite positive"):
        estimate_regional_kc(model, method=KcMethod.RORB_GENERAL)
