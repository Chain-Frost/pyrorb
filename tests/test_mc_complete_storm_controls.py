"""Independent MC controls for full-bin losses, routing continuity and checkpoint identity."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext
from functools import partial
from pathlib import Path
from typing import cast

import pytest

from pyrorb.arr_design_batch import PreburstProfile
from pyrorb.arr_import import read_arr_file
from pyrorb.arr_losses import select_legacy_preburst_loss
from pyrorb.arr_patterns import read_pattern_file
from pyrorb.engine_types import EngineSelection
from pyrorb.monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    EffectiveMCEvent,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    PreparedARRMaterialiser,
    build_mc_tuflow_rainfall,
    materialise_arr_sample,
    preparation_model_sha256,
    read_header,
    summarise_preburst_clamp,
    write_effective_request,
)
from pyrorb.monte_carlo_execution import MCRunError, execute_mc_request, replay_mc_event
from pyrorb.project_batch import run_project_events
from pyrorb.project_json import EmbeddedRun, Project, SourceFile, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json

ROOT = Path(__file__).parents[1]
CMD = EngineSelection.for_engine("python-cmd")


def _population(
    directory: Path, *, preburst: int = 7, clamp: bool = False
) -> tuple[Path, Path, tuple[EffectiveMCEvent, ...]]:
    examples = ROOT / "examples"
    base = from_json((examples / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(base, RunModel)
    area = replace(base.catchment.subareas[0], area_km2=Decimal(1))
    loss = replace(base.parameters.losses[0], continuing=Decimal(2))
    model = replace(
        base, catchment=replace(base.catchment, subareas=(area,)), parameters=replace(base.parameters, losses=(loss,))
    )
    project = directory / "project.json"
    write_project(project, Project("controls", "explicit", EmbeddedRun(model)))
    source = directory / "arr.txt"
    source.write_bytes(
        (ROOT / "tests/fixtures/arr/2016-era-synthetic.txt")
        .read_bytes()
        .replace(b"7.00 (1.020)", f"{preburst}.00 (1.020)".encode())
    )
    selection = select_legacy_preburst_loss(
        read_arr_file(source, legacy_profile="arr2016"),
        duration_min=60,
        aep_percent=Decimal(1),
        method="explicit_preburst",
    )
    patterns = read_pattern_file(examples / "arr-design-synthetic-patterns.csv", kind="point")
    events = tuple(
        materialise_arr_sample(
            model=model,
            pattern_set=patterns,
            pattern_source_order=1,
            sample_id=f"sample-{il}",
            scenario_id="control",
            stratum_id="h1",
            stratum_mass=Decimal("0.3"),
            stratum_size=3,
            rainfall_aep_percent=Decimal(1),
            gross_depth_mm=Decimal(12),
            bom_source_sha256=hashlib.sha256(b"fixed-12-mm").hexdigest(),
            arf_region="South-West Western Australia",
            storm_initial_loss_mm=Decimal(il),
            preburst_depth_mm=Decimal(0),
            preburst_policy="subtract_clamp" if clamp else "complete_storm",
            preburst_selection=selection,
            preburst_profile=None if clamp else PreburstProfile("wet-then-gap", 30, (Decimal(100), Decimal(0))),
            dry_tail_min=120,
        )
        for il in (9, 7, 3)
    )
    request = directory / "effective.jsonl"
    header = MCRequestHeader(
        hashlib.sha256(b"control").hexdigest(),
        CONDITIONAL_PREBURST_POLICY,
        (SourceFile(source.name, selection.source_sha256),),
        (MCPopulation("control", 60, Decimal("0.3")),),
        len(events),
        preparation_model_sha256(model),
    )
    write_effective_request(request, header, events)
    return project, request, events


def test_complete_storm_mc_hand_derived_full_bin_loss_and_storage(tmp_path: Path) -> None:
    project, _, events = _population(tmp_path)
    # Gross inputs are [7, 0, 1.2, 10.8] mm. CL removes up to 1 mm each wet, post-IL bin.
    for event, expected in zip(events, ((0, 0, 0, 9), (0, 0, 0.2, 9.8), (3, 0, 0.2, 9.8)), strict=True):
        assert event.probability_weight == Decimal("0.1")
        boundary = build_mc_tuflow_rainfall(event)
        assert boundary.time_edges_seconds == (0, 1800, 3600, 5400, 7200)
        assert float(boundary.totals_mm[0]) == pytest.approx(19)
        outcome = run_project_events(project, (event.event,), selection=CMD).outcomes[0]
        assert outcome.python_diagnostics is not None
        actual = cast("tuple[tuple[float, ...], ...]", outcome.python_diagnostics["source_rainfall_excess_mm_stored"])[
            0
        ]
        assert actual == pytest.approx(expected, abs=1e-6, rel=0)
        assert tuple(map(Decimal, outcome.physical_time_hours)) == tuple(Decimal(i) / 2 for i in range(9))
        if event.storm_initial_loss_mm == 3:
            # With zero rainfall throughout the second half-hour, positive outlet Q there records retained storage.
            assert outcome.hydrographs[0].discharge_m3_s[2] > 0


def test_complete_storm_mc_zero_preburst_and_horizon_refusal(tmp_path: Path) -> None:
    project, _, events = _population(tmp_path, preburst=0)
    event = events[-1]
    storm = event.event.storm
    assert storm is not None
    assert storm.get("preburst_bins", 0) == 0
    assert build_mc_tuflow_rainfall(event).time_edges_seconds == (0, 1800, 3600)
    assert Decimal(run_project_events(project, (event.event,), selection=CMD).outcomes[0].physical_time_hours[-1]) == 3
    with pytest.raises(MCInputError, match="zero start"):
        build_mc_tuflow_rainfall(replace(event, event=replace(event.event, storm={**storm, "start_increment": 1})))
    with pytest.raises(MCInputError, match="horizon"):
        replace(event, event=replace(event.event, storm={**storm, "calculation_increments": 1}))


def test_complete_storm_mc_serial_parallel_compiled_replay(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, request, events = _population(tmp_path)
    serial = tmp_path / "serial.jsonl"
    parallel = tmp_path / "parallel.jsonl"
    compiled = tmp_path / "compiled.jsonl"
    assert execute_mc_request(project, request, serial, selection=CMD).complete
    assert execute_mc_request(project, request, parallel, selection=CMD, workers=2, chunk_size=1).complete
    assert serial.read_bytes() == parallel.read_bytes()
    assert execute_mc_request(
        project, request, compiled, selection=CMD, cmd_implementation="numba", workers=2, chunk_size=1
    ).complete
    for event in events:
        reference = replay_mc_event(
            project, request, serial, event.sample_id, tmp_path / f"ref-{event.sample_id}", selection=CMD
        )
        accelerated = replay_mc_event(
            project,
            request,
            compiled,
            event.sample_id,
            tmp_path / f"fast-{event.sample_id}",
            selection=CMD,
            cmd_implementation="numba",
        )
        assert accelerated.outcomes[0].hydrographs == reference.outcomes[0].hydrographs
        assert accelerated.outcomes[0].physical_time_hours == reference.outcomes[0].physical_time_hours
    reordered = tmp_path / "reordered.jsonl"
    write_effective_request(reordered, read_header(request), reversed(events))
    original_serial = serial.read_bytes()
    with pytest.raises(MCRunError, match=r"identity|header|checkpoint"):
        execute_mc_request(project, reordered, serial, selection=CMD, resume=True)
    assert serial.read_bytes() == original_serial
    original = compiled.read_bytes()
    with pytest.raises(MCRunError, match=r"identity|header|checkpoint"):
        execute_mc_request(project, request, compiled, selection=CMD, resume=True)
    assert compiled.read_bytes() == original


def test_clamp_reports_all_trials_and_refuses_changed_population(tmp_path: Path) -> None:
    project, request, events = _population(tmp_path, clamp=True)
    ledger = tmp_path / "clamped.jsonl"
    assert execute_mc_request(project, request, ledger, selection=CMD).complete
    summary = summarise_preburst_clamp(request)
    assert json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])["clamp_summary"] == summary
    assert (summary["trials"], summary["affected_count"]) == (3, 1)
    assert Decimal(str(summary["maximum_omitted_depth_mm"])) == Decimal(str(summary["total_omitted_depth_mm"])) == 4
    assert [sample.clamp_diagnostics()["floored"] for sample in events] == [False, False, True]
    assert [Decimal(str(sample.clamp_diagnostics()["omitted_depth_above_storm_il_mm"])) for sample in events] == [
        0,
        0,
        4,
    ]
    cell = events[-1].preburst_cell
    assert cell is not None
    mixed = tmp_path / "mixed.jsonl"
    with pytest.raises(MCInputError, match=r"fixed|policy|cell"):
        write_effective_request(
            mixed, read_header(request), (*events[:-1], replace(events[-1], preburst_cell=replace(cell, percentile=75)))
        )
    assert not mixed.exists()
    lines = request.read_bytes().splitlines(keepends=True)
    request.write_bytes(b"".join([*lines[:-1], lines[1]]))
    with pytest.raises(MCInputError, match="Duplicate"):
        summarise_preburst_clamp(request)


@pytest.mark.parametrize(("preburst", "ratio_basis"), [(0, False), (7, False), (7, True)])
def test_prepared_complete_storm_matches_scalar_request_bytes(tmp_path: Path, preburst: int, ratio_basis: bool) -> None:
    project, reference_request, _ = _population(tmp_path, preburst=preburst)
    model = load_project(project).run
    patterns = read_pattern_file(ROOT / "examples/arr-design-synthetic-patterns.csv", kind="point")
    selection = select_legacy_preburst_loss(
        read_arr_file(tmp_path / "arr.txt", legacy_profile="arr2016"),
        duration_min=60,
        aep_percent=Decimal(1),
        method="explicit_preburst",
    )
    profile = PreburstProfile("wet-then-gap", 30, (Decimal(100), Decimal(0)))
    source_sha = hashlib.sha256(b"fixed-12-mm").hexdigest()
    prepared = PreparedARRMaterialiser(
        model=model,
        pattern_set=patterns,
        bom_source_sha256=source_sha,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="complete_storm",
        preburst_selection=selection,
        preburst_ratio_basis=ratio_basis,
        preburst_profile=profile,
    )
    scalar = partial(
        materialise_arr_sample,
        model=model,
        pattern_set=patterns,
        bom_source_sha256=source_sha,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="complete_storm",
        preburst_selection=selection,
        preburst_ratio_basis=ratio_basis,
        preburst_profile=profile,
    )

    def records(materialise: Callable[..., EffectiveMCEvent]) -> Iterator[EffectiveMCEvent]:
        losses = ("14", "12.24", "3") if ratio_basis else ("9", str(preburst), "3")
        for index, il in enumerate(losses):
            ordinal = 1 if index != 1 else 2
            yield materialise(
                pattern_source_order=ordinal,
                expected_original_tp_id=f"{ordinal:04d}",
                tp_bin_id="rare",
                sample_id=f"prepared-{index}",
                scenario_id="control",
                stratum_id="h1",
                stratum_mass=Decimal("0.3"),
                stratum_size=3,
                rainfall_aep_percent=Decimal(1) + Decimal(index) / 2,
                gross_depth_mm=Decimal(10 + index * 2),
                storm_initial_loss_mm=Decimal(il),
            )

    header = read_header(reference_request)
    expected = tuple(records(scalar))
    scalar_request = tmp_path / "scalar.jsonl"
    write_effective_request(scalar_request, header, expected)
    prepared_request = tmp_path / "prepared.jsonl"
    with localcontext() as ctx:
        ctx.prec = 12
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = True
        actual = tuple(records(prepared.materialise))
        write_effective_request(prepared_request, header, actual)
    assert prepared_request.read_bytes() == scalar_request.read_bytes()
    for event in actual:
        assert event.event.losses is not None
        assert Decimal(str(event.event.losses["initial_loss_mm"])) == event.storm_initial_loss_mm
        assert event.event.storm is not None
        prefix = 2 if event.preburst_depth_mm else 0
        assert event.event.storm["calculation_increments"] == 6 + prefix
        if prefix:
            percentages = event.event.storm["percentages"]
            assert isinstance(percentages, list)
            assert Decimal(str(cast("list[object]", percentages)[1])) == 0
