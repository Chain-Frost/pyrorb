"""#149: stream/checkpoint/replay explicit MC samples without drawing or new solvers."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import time
import tracemalloc
from collections.abc import Callable, Iterator
from dataclasses import asdict, replace
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Decimal, Inexact, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Never, cast

import pytest

from pyrorb import _mc_run
from pyrorb import monte_carlo_effective as mc_effective
from pyrorb import monte_carlo_execution as mc_execution
from pyrorb._cmd644.native_diagnostics import TargetOperands
from pyrorb.arr_patterns import PatternSet, parse_pattern_csv, read_pattern_file
from pyrorb.cmd_engine import CmdImplementation
from pyrorb.engine_provenance import identify_implementation
from pyrorb.engine_types import EngineSelection
from pyrorb.monte_carlo_effective import (
    EffectiveMCEvent,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    encode_jsonl_line,
    is_contained_mc_source,
    iter_effective_events,
    materialise_arr_sample,
    preparation_model_sha256,
    read_header,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.monte_carlo_execution import (
    MCRunError,
    MCRunTimings,
    execute_mc_request,
    iter_verified_mc_results,
    main,
    replay_mc_event,
    summarise_ledger,
)
from pyrorb.monte_carlo_frequency_bridge import frequency_from_rows
from pyrorb.monte_carlo_native_frequency import (
    NATIVE_FREQUENCY_POLICY,
    NativeFrequencyAnchor,
    NativeFrequencyDivision,
    NativeFrequencyMetadata,
)
from pyrorb.project_batch import ProjectEvent, run_project_events
from pyrorb.project_json import EmbeddedRun, Project, SourceFile, write_project
from pyrorb.rorb_model import RunModel, from_json

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples"
SOURCE_PATTERNS = EXAMPLES / "arr-design-synthetic-patterns.csv"
MODEL = EXAMPLES / "synthetic-run.json"
CMD = EngineSelection.for_engine("python-cmd")


def _source_model() -> RunModel:
    model = from_json(MODEL.read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    return model


def _input(
    directory: Path,
    *,
    count: int = 2,
    bad: bool = False,
    extension: bool = False,
    b_ids: bool = False,
) -> tuple[Path, Path, list[EffectiveMCEvent]]:
    model = _source_model()
    project = directory / "project.json"
    write_project(project, Project("mc_synthetic", "explicit", EmbeddedRun(model), engine=CMD))
    source = directory / "patterns.csv"
    source.write_bytes(SOURCE_PATTERNS.read_bytes())
    patterns = read_pattern_file(source, kind="point")
    events: list[EffectiveMCEvent] = []
    for index in range(count):
        item = materialise_arr_sample(
            model=model,
            pattern_set=patterns,
            pattern_source_order=1 + index % 2,
            sample_id=f"mc:0123456789abcdef:h1:{index:08d}" if b_ids else f"sample-{index + 1}",
            scenario_id="base",
            stratum_id="h1",
            stratum_mass=Decimal(1),
            stratum_size=count,
            rainfall_aep_percent=Decimal(2),
            gross_depth_mm=Decimal(20 + index),
            bom_source_sha256=hashlib.sha256(b"synthetic_B_sampled_IFD").hexdigest(),
            arf_region="South-West Western Australia",
            storm_initial_loss_mm=Decimal(6),
            preburst_depth_mm=Decimal(1),
            preburst_policy="subtract_reject",
            dry_tail_min=120,
        )
        events.append(item)
    if bad:
        record = events[0]
        assert record.event.storm is not None
        assert record.event.losses is not None
        events[0] = replace(
            record,
            event=ProjectEvent(
                record.sample_id,
                storm={**record.event.storm, "start_increment": 100},
                losses=record.event.losses,
            ),
        )
    header = MCRequestHeader(
        plan_sha256=hashlib.sha256(b"extended" if extension else b"initial").hexdigest(),
        policy_id="monte-carlo-statistics/1" if b_ids else "authored_control_v1",
        source_files=(SourceFile("patterns.csv", hashlib.sha256(source.read_bytes()).hexdigest()),),
        populations=(MCPopulation("base", 60, Decimal(1)),),
        event_count=count,
        preparation_model_sha256=preparation_model_sha256(model),
    )
    request = directory / "effective.jsonl"
    write_effective_request(request, header, events)
    return project, request, events


def test_streaming_request_failure_preserves_original_and_allows_retry(tmp_path: Path) -> None:
    _, request, events = _input(tmp_path)
    header = read_header(request)
    output = tmp_path / "copy.jsonl"

    def interrupted() -> Iterator[EffectiveMCEvent]:
        yield events[0]
        message = "event source interrupted"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="source interrupted"):
        write_effective_request(output, header, interrupted())
    assert not output.exists()
    write_effective_request(output, header, iter(events))
    assert request.read_bytes() == output.read_bytes()


def test_request_rollback_preserves_replacement_during_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, request, events = _input(tmp_path)
    output = tmp_path / "copy.jsonl"
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"unrelated")

    def failed_verification(path: Path, *, allow_research: bool) -> Never:
        assert not allow_research
        assert path.read_bytes() == request.read_bytes()
        replacement.replace(path)
        message = "verification interrupted"
        raise RuntimeError(message)

    monkeypatch.setattr(mc_effective, "validate_effective_request", failed_verification)
    with pytest.raises(RuntimeError, match="verification interrupted"):
        write_effective_request(output, read_header(request), events)
    assert output.read_bytes() == b"unrelated"


def _rows(ledger: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]


def test_native_frequency_verified_checkpoint_and_in_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, original, events = _input(tmp_path, count=6)
    ifd = tmp_path / "bound-ifd.csv"
    ifd.write_text("Duration,1.2%,1.6%,2.5%\n60,12,11,10\n", encoding="utf-8")
    ifd_source = SourceFile(ifd.name, hashlib.sha256(ifd.read_bytes()).hexdigest())
    divisions = (
        NativeFrequencyDivision("frequent", 0.03, 0.02),
        NativeFrequencyDivision("middle", 0.02, 0.015),
        NativeFrequencyDivision("rare", 0.015, 0.01),
    )
    allocations = tuple(
        MCAllocation("base", 60, division.stratum_id, Decimal(mass), 2)
        for division, mass in zip(divisions, (".01", ".005", ".005"), strict=True)
    )
    base = read_header(original)
    header = replace(
        base,
        source_files=(*base.source_files, ifd_source),
        populations=(MCPopulation("base", 60, Decimal(".02"), Decimal(".01"), Decimal(".97")),),
        strata=allocations,
    )
    model = _source_model()
    patterns = read_pattern_file(tmp_path / "patterns.csv", kind="point")
    prepared = [
        materialise_arr_sample(
            model=model,
            pattern_set=patterns,
            pattern_source_order=event.original_tp_order,
            sample_id=event.sample_id,
            scenario_id="base",
            stratum_id=cell.stratum_id,
            stratum_size=2,
            stratum_mass=cell.probability_mass,
            rainfall_aep_percent=Decimal(("2.5", "1.75", "1.25")[index // 2]),
            gross_depth_mm=event.gross_depth_mm,
            bom_source_sha256=ifd_source.sha256,
            arf_region="South-West Western Australia",
            storm_initial_loss_mm=event.storm_initial_loss_mm,
            preburst_depth_mm=Decimal(0),
            preburst_policy="none",
            dry_tail_min=120,
        )
        for index, event in enumerate(events)
        for cell in (allocations[index // 2],)
    ]
    metadata = NativeFrequencyMetadata(
        header.plan_sha256,
        header.sample_population_id,
        "base",
        60,
        "print_1",
        ifd_source.sha256,
        2,
        tuple(NativeFrequencyAnchor(label, aep) for label, aep in (("1.2%", 0.012), ("1.6%", 0.016), ("2.5%", 0.025))),
        divisions,
    )
    metadata_path = tmp_path / "native.json"
    metadata_path.write_bytes(encode_jsonl_line({"result_policy_id": NATIVE_FREQUENCY_POLICY, **asdict(metadata)}))
    request, ledger, prefix = (tmp_path / name for name in ("native.jsonl", "ledger.jsonl", "native-frequency"))
    write_effective_request(request, header, prepared)
    assert execute_mc_request(project, request, ledger).complete
    request_before, ledger_before = request.read_bytes(), ledger.read_bytes()
    args = [
        "frequency",
        str(project),
        str(request),
        str(ledger),
        str(prefix),
        "--native-frequency-metadata",
        str(metadata_path),
    ]
    assert main(args) == 0
    assert main(args) == 2
    assert main([*args, "--aep", ".016"]) == 2
    report = cast("dict[str, object]", json.loads(prefix.with_suffix(".json").read_bytes()))
    assert report["result_policy_id"] == NATIVE_FREQUENCY_POLICY
    assert report["ifd_anchor_binding"] == "caller_supplied"
    assert report["target_aeps_fractions"] == [0.016]
    assert len(prefix.with_suffix(".csv").read_text().splitlines()) == 10
    assert "Annual flood-frequency applicability is unassessed." in prefix.with_suffix(".txt").read_text()
    assert request.read_bytes() == request_before
    assert ledger.read_bytes() == ledger_before

    # Exercise real in-memory routing and both adapters without requiring a
    # separate native sampler. The authored request supplies the same rows.
    def unused_spec(_path: Path) -> dict[str, object]:
        return {}

    def authored_stream(*_args: object, **_kwargs: object) -> tuple[MCRequestHeader, Iterator[EffectiveMCEvent]]:
        return header, iter(prepared)

    monkeypatch.setattr(_mc_run, "read_plan_spec", unused_spec)
    monkeypatch.setattr(_mc_run, "prepare_mc_stream", authored_stream)
    direct = mc_execution.simulate_mc(
        project,
        original,
        ifd_path=ifd,
        patterns_path=tmp_path / "patterns.csv",
        arf_region="South-West Western Australia",
        native_metadata=metadata,
    )
    assert json.loads(json.dumps(direct["frequency_scopes"])) == report["frequency_scopes"]
    rows = list(iter_verified_mc_results(project, request, ledger))
    weighted, _, _ = frequency_from_rows(header, ("print_1",), iter(rows), (0.016,))
    native_scope = cast("list[dict[str, object]]", report["frequency_scopes"])[0]
    weighted_scope = cast("list[dict[str, object]]", weighted["frequency_scopes"])[0]
    comparison = cast("dict[str, object]", native_scope["same_ledger_weighted_comparison"])
    assert comparison["coverage"] == json.loads(json.dumps(weighted_scope["coverage"]))
    assert cast("list[dict[str, object]]", comparison["targets"])[0]["status"] == "incomplete"

    partial = tmp_path / "partial.jsonl"
    partial.write_bytes(b"".join(ledger_before.splitlines(keepends=True)[:-1]))
    bad_prefix = tmp_path / "partial-frequency"
    assert main([*args[:3], str(partial), str(bad_prefix), *args[5:]]) == 2
    assert list(tmp_path.glob("partial-frequency.*")) == []
    with pytest.raises(MCInputError, match="original request source"):
        frequency_from_rows(header, ("print_1",), iter(rows), native_metadata=replace(metadata, ifd_sha256="f" * 64))
    with pytest.raises(MCInputError, match="unique sample/event IDs"):
        frequency_from_rows(header, ("print_1",), iter([*rows, rows[0]]), native_metadata=metadata)
    with pytest.raises(MCInputError, match="outside its declared native frequency division"):
        frequency_from_rows(
            header,
            ("print_1",),
            iter([{**rows[0], "rainfall_aep_percent": "1.25"}, *rows[1:]]),
            native_metadata=metadata,
        )


def test_header_rejects_undeclared_zero_count_population_allocation() -> None:
    valid = MCRequestHeader(
        plan_sha256=hashlib.sha256(b"allocation-scope").hexdigest(),
        policy_id="authored_control_v1",
        source_files=(),
        populations=(MCPopulation("base", 60, Decimal("0.75")),),
        event_count=2,
        preparation_model_sha256=hashlib.sha256(b"model").hexdigest(),
        strata=(
            MCAllocation("base", 60, "h1", Decimal("0.5"), 2),
            MCAllocation("base", 60, "h2", Decimal("0.25"), 0),
        ),
    )
    assert valid.strata[1].planned_samples == 0

    with pytest.raises(MCInputError, match="undeclared scenario/duration"):
        replace(
            valid,
            strata=(
                MCAllocation("base", 60, "h1", Decimal("0.5"), 2),
                MCAllocation("other", 60, "h2", Decimal("0.25"), 0),
            ),
        )


def test_effective_request_rejects_symlinked_parent_source_escape(tmp_path: Path) -> None:
    inside = tmp_path / "inside"
    inside.mkdir()
    _, request, events = _input(inside, count=1)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "patterns.csv").write_bytes((inside / "patterns.csv").read_bytes())
    alias = inside / "alias"
    try:
        alias.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation unavailable on this filesystem")

    assert not is_contained_mc_source(alias / "patterns.csv", inside)
    original_header = read_header(request)
    new_source = SourceFile("alias/patterns.csv", hashlib.sha256((outside / "patterns.csv").read_bytes()).hexdigest())
    forged_header = replace(original_header, source_files=(new_source,))
    attempted = inside / "forged.jsonl"
    with pytest.raises(MCInputError, match="outside request directory"):
        write_effective_request(attempted, forged_header, events)
    assert not attempted.exists()

    original = request.read_bytes().splitlines(keepends=True)
    request.write_bytes(encode_jsonl_line(forged_header.to_dict()) + b"".join(original[1:]))
    with pytest.raises(MCInputError, match="outside request directory"):
        validate_effective_request(request)


def test_areal_mc_pattern_must_match_arr2019_size_bin() -> None:
    model = _source_model()
    original = model.catchment.subareas
    initial_area = sum((item.area_km2 for item in original), Decimal(0))
    first = replace(original[0], area_km2=original[0].area_km2 + Decimal(1000) - initial_area)
    model = replace(model, catchment=replace(model.catchment, subareas=(first, *original[1:])))

    def areal_source(bin_label: str, aep_band: str = "rare") -> PatternSet:
        header = "EventID,Duration,TimeStep,Region,Area,AEP,Increments"
        row = f"A1,60,30,SyntheticPoint,{bin_label},{aep_band},10,90"
        contents = f"{header}\n{row}\n"
        return parse_pattern_csv(contents.encode("utf-8"), kind="areal")

    def materialise(patterns: PatternSet) -> EffectiveMCEvent:
        return materialise_arr_sample(
            model=model,
            pattern_set=patterns,
            pattern_source_order=1,
            tp_bin_id="rare",
            sample_id="areal-review",
            scenario_id="base",
            stratum_id="h1",
            stratum_mass=Decimal(1),
            stratum_size=1,
            rainfall_aep_percent=Decimal(2),
            gross_depth_mm=Decimal(20),
            bom_source_sha256=hashlib.sha256(b"synthetic_bom").hexdigest(),
            arf_region="South-West Western Australia",
            storm_initial_loss_mm=Decimal(1),
            preburst_depth_mm=Decimal(0),
            preburst_policy="none",
            dry_tail_min=60,
        )

    with pytest.raises(MCInputError, match="areal temporal-pattern area bin"):
        materialise(areal_source("100"))
    accepted = materialise(areal_source("1000"))
    assert accepted.tp_area_bin == "1000"
    assert accepted.tp_aep_band == "rare"
    with pytest.raises(MCInputError, match="source AEP category"):
        materialise(areal_source("1000", "frequent"))


def test_materialise_once_and_replay_matches_existing_event_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, request, events = _input(tmp_path)
    _, digest = validate_effective_request(request)
    assert len(digest) == 64
    sample = events[0]
    assert sample.event.storm is not None
    assert sample.event.losses is not None
    with localcontext() as ctx:
        ctx.prec = 28
        expected_areal_depth = sum(
            (
                sample.gross_depth_mm * Decimal(value) / 100 * sample.arf_factor
                for value in cast("list[str]", sample.event.storm["percentages"])
            ),
            Decimal(0),
        )
    assert sample.event.storm["depths_mm"] == [str(expected_areal_depth)]
    assert sample.event.losses["initial_loss_mm"] == "5"
    direct = run_project_events(project, (sample.event,), selection=CMD).outcomes[0]
    assert direct.python_diagnostics is not None
    assert direct.python_diagnostics["reaches"]

    def unexpected_diagnostics(_operands: TargetOperands) -> Never:
        message = "Compact MC must not expand per-step reporting diagnostics"
        raise AssertionError(message)

    ledger = tmp_path / "ledger.jsonl"
    with monkeypatch.context() as compact:
        compact.setattr("pyrorb.cmd_engine.target_diagnostic", unexpected_diagnostics)
        report = execute_mc_request(project, request, ledger)
    assert report.complete
    site_records = cast("list[dict[str, object]]", _rows(ledger)[1]["sites"])
    assert site_records[0]["peak_m3_s"] == max(direct.hydrographs[0].discharge_m3_s)
    assert _rows(ledger)[1]["tp_source_kind"] == "point"
    assert _rows(ledger)[1]["tp_aep_band"] == "rare"
    assert _rows(ledger)[1]["original_tp_id"] == "0001"
    prefix = tmp_path / "selected"
    replayed = replay_mc_event(project, request, ledger, sample.sample_id, prefix, selection=CMD)
    assert replayed.outcomes[0].model_sha256 == direct.model_sha256
    assert replayed.outcomes[0].hydrographs == direct.hydrographs
    assert replayed.outcomes[0].physical_time_hours == direct.physical_time_hours
    assert replayed.outcomes[0].python_diagnostics == direct.python_diagnostics
    assert (tmp_path / "selected.json").is_file()
    assert (tmp_path / "selected.csv").is_file()
    assert (tmp_path / "selected.txt").is_file()


def test_effective_materialisation_is_independent_of_decimal_context(tmp_path: Path) -> None:
    model = _source_model()
    source = tmp_path / "patterns.csv"
    source.write_bytes(SOURCE_PATTERNS.read_bytes())
    patterns = read_pattern_file(source, kind="point")
    requests: list[dict[str, object]] = []
    # Include directed rounding and traps: setting prec alone is insufficient.
    scenarios = (
        (12, ROUND_HALF_EVEN, False),
        (28, ROUND_DOWN, False),
        (80, ROUND_UP, False),
        (12, ROUND_DOWN, True),
        (80, ROUND_UP, True),
    )
    for precision, rounding, trap_inexact in scenarios:
        with localcontext() as ctx:
            ctx.prec = precision
            ctx.rounding = rounding
            ctx.traps[Inexact] = trap_inexact
            event = materialise_arr_sample(
                model=model,
                pattern_set=patterns,
                pattern_source_order=1,
                sample_id="sample-context",
                scenario_id="base",
                stratum_id="h1",
                stratum_mass=Decimal("0.123456789012345678901234567890"),
                stratum_size=3,
                rainfall_aep_percent=Decimal("2.12345678901234567890123456789"),
                gross_depth_mm=Decimal("20.12345678901234567890123456789012345"),
                bom_source_sha256=hashlib.sha256(b"synthetic_B_sampled_IFD").hexdigest(),
                arf_region="South-West Western Australia",
                storm_initial_loss_mm=Decimal("6.12345678901234567890"),
                preburst_depth_mm=Decimal("1.11111111111111111111"),
                preburst_policy="subtract_reject",
                dry_tail_min=120,
            )
            requests.append(event.to_dict())
    assert all(request == requests[0] for request in requests[1:])


def test_saved_effective_request_validation_is_independent_of_rounding_and_traps(tmp_path: Path) -> None:
    _project, request, _events = _input(tmp_path, count=3, b_ids=True)
    expected, digest = validate_effective_request(request)
    for rounding in (ROUND_DOWN, ROUND_UP):
        with localcontext() as ctx:
            ctx.prec = 12
            ctx.rounding = rounding
            ctx.traps[Inexact] = True
            checked, current_digest = validate_effective_request(request)
        assert checked == expected
        assert current_digest == digest


def test_probability_mass_accounting_ignores_callers_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 8
        ctx.rounding = ROUND_UP
        ctx.traps[Inexact] = True
        with pytest.raises(MCInputError, match="probability mass must equal one"):
            MCPopulation("base", 60, Decimal("0.5"), Decimal("0.25"), Decimal("0.250000000000000000000000000001"))
        header = MCRequestHeader(
            plan_sha256=hashlib.sha256(b"high-precision-plan").hexdigest(),
            policy_id="authored_control_v1",
            source_files=(),
            populations=(MCPopulation("base", 60, Decimal("0.123456789012345678901234567890")),),
            event_count=2,
            preparation_model_sha256=hashlib.sha256(b"analytic-only-model").hexdigest(),
            strata=(
                MCAllocation("base", 60, "h1", Decimal("0.061728394506172839450617283945"), 1),
                MCAllocation("base", 60, "h2", Decimal("0.061728394506172839450617283945"), 1),
            ),
        )
        assert header.event_count == 2


def test_b_plan_colon_sample_id_is_preserved_and_engine_id_is_stable(tmp_path: Path) -> None:
    project, request, events = _input(tmp_path, b_ids=True)
    sample = events[0]
    assert sample.sample_id.startswith("mc:")
    assert sample.event.event_id == "mc-" + hashlib.sha256(sample.sample_id.encode("utf-8")).hexdigest()
    assert sample.event.event_id != sample.sample_id
    ledger = tmp_path / "b-ledger.jsonl"
    summary = execute_mc_request(project, request, ledger)
    assert summary.complete
    rows = _rows(ledger)
    assert rows[0]["policy_id"] == "monte-carlo-statistics/1"
    assert rows[1]["sample_id"] == sample.sample_id
    assert rows[1]["event_id"] == sample.event.event_id
    replay = replay_mc_event(project, request, ledger, sample.sample_id, tmp_path / "b-replay")
    assert replay.outcomes[0].event_id == sample.event.event_id


def test_resume_exact_prefix_without_rerouting_or_weight_change(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path, count=3)
    ledger = tmp_path / "ledger.jsonl"
    original = execute_mc_request(project, request, ledger)
    assert original.complete
    original_lines = ledger.read_bytes().splitlines(keepends=True)
    ledger.write_bytes(b"".join(original_lines[:2]))
    resumed = execute_mc_request(project, request, ledger, resume=True)
    assert resumed.complete
    assert ledger.read_bytes() == b"".join(original_lines)
    with pytest.raises(MCRunError, match="already exists"):
        execute_mc_request(project, request, ledger)
    assert summarise_ledger(ledger, request, _rows(ledger)[0]).complete


def test_parallel_mc_exact_order_and_partial_tail_recovery(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project, request, _ = _input(tmp_path, count=5, b_ids=True)
    serial = tmp_path / "serial.jsonl"
    parallel = tmp_path / "parallel.jsonl"
    serial_metrics = MCRunTimings()
    metrics = MCRunTimings()
    serial_summary = execute_mc_request(
        project, request, serial, workers=1, chunk_size=2, checkpoint_batch_size=1, timings=serial_metrics
    )
    parallel_summary = execute_mc_request(
        project, request, parallel, workers=2, chunk_size=2, checkpoint_batch_size=3, timings=metrics
    )
    assert serial_summary.complete
    assert parallel_summary.complete
    assert serial_summary == summarise_ledger(serial, request, _rows(serial)[0])
    assert parallel_summary == summarise_ledger(parallel, request, _rows(parallel)[0])
    with capsys.disabled():
        print(
            f"MC258 5-event synthetic smoke: serial={serial_metrics}; spawn2={metrics}; "
            f"ledger_bytes={parallel.stat().st_size}",
            flush=True,
        )
    original = serial.read_bytes()
    assert parallel.read_bytes() == original
    assert metrics.worker_routing_seconds > 0
    assert metrics.checkpoint_seconds > 0
    assert metrics.validation_seconds > 0
    assert metrics.aggregation_seconds > 0
    lines = original.splitlines(keepends=True)
    parallel.write_bytes(b"".join(lines[:3]) + lines[3][: len(lines[3]) // 2])
    resumed = execute_mc_request(
        project, request, parallel, resume=True, workers=2, chunk_size=1, recover_partial_tail=True
    )
    assert resumed.complete
    assert parallel.read_bytes() == original
    replay = replay_mc_event(project, request, parallel, "mc:0123456789abcdef:h1:00000003", tmp_path / "replay")
    assert replay.succeeded


def test_dispatch_binds_consumed_request_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "changed-dispatch.jsonl"
    original = request.read_bytes()
    lines = original.splitlines(keepends=True)
    # Change only whitespace during dispatch; restore the exact original after
    # exhausting the stream. A final file hash alone cannot detect this.
    changed = lines[0] + lines[1][:-1] + b" \n" + b"".join(lines[2:])

    def changed_stream(
        path: Path,
        *,
        update_digest: Callable[[bytes], None] | None = None,
        expected_header: MCRequestHeader | None = None,
    ) -> Iterator[EffectiveMCEvent]:
        path.write_bytes(changed)
        try:
            yield from iter_effective_events(path, update_digest=update_digest, expected_header=expected_header)
        finally:
            path.write_bytes(original)

    monkeypatch.setattr("pyrorb._mc_run.iter_effective_events", changed_stream)
    with pytest.raises(MCRunError, match="request changed during execution"):
        execute_mc_request(project, request, ledger)
    assert request.read_bytes() == original


def test_fresh_summary_detects_persisted_ledger_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "changed-ledger.jsonl"
    original_sha = hashlib.sha256

    def corrupted_ledger_digest(path: Path) -> str:
        if path == ledger:
            path.write_bytes(path.read_bytes() + b"\n")
        return original_sha(path.read_bytes()).hexdigest()

    monkeypatch.setattr("pyrorb._mc_run.sha256_file", corrupted_ledger_digest)
    with pytest.raises(MCRunError, match="persisted ledger differs"):
        execute_mc_request(project, request, ledger)


def test_authored_mc_benchmark_frequency_smoke(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = importlib.util.spec_from_file_location(
        "benchmark_mc_execution", ROOT / "repo-scripts" / "benchmark_mc_execution.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    reader_calls = 0

    def counted_reader(
        project_path: Path,
        request_path: Path,
        ledger_path: Path,
        *,
        selection: EngineSelection | None = None,
        wheel_artifact: Path | None = None,
        cmd_implementation: CmdImplementation = "reference",
    ) -> Iterator[dict[str, object]]:
        nonlocal reader_calls
        reader_calls += 1
        return iter_verified_mc_results(
            project_path,
            request_path,
            ledger_path,
            selection=selection,
            wheel_artifact=wheel_artifact,
            cmd_implementation=cmd_implementation,
        )

    monkeypatch.setattr(module, "iter_verified_mc_results", counted_reader)
    output = tmp_path / "authored-benchmark"
    args = ["--output", str(output), "--events", "4", "--workers", "1", "2", "--chunk-size", "2", "--compare-serial"]
    assert module.main(args) == 0
    receipt = json.loads((output / "benchmark.json").read_text(encoding="utf-8"))
    assert len(receipt["runs"]) == 3
    assert reader_calls == 3  # One verified pass per configuration, not per site.
    assert receipt["inclusive_ordinates"] == 201
    for run in receipt["runs"]:
        assert run["events"] == 4
        assert run["status_counts"] == {"computed_unvalidated": 4}
        assert run["zero_peak_events"] == 1
        assert run["positive_peak_events"] == 3
        assert run["frequency_scopes"] == 2
        assert run["frequency_point_results_complete"] is True
    with capsys.disabled():
        print(f"MC258 authored 17-reach stage receipt: {json.dumps(receipt, sort_keys=True)}", flush=True)
    rows = _rows(output / "w2-sync256.jsonl")
    assert all(len(cast("list[object]", row["sites"])) == 2 for row in rows[1:])
    assert receipt["routed"] is True
    assert receipt["event_count"] == 4
    assert receipt["project_sha256"] == hashlib.sha256((output / "project.json").read_bytes()).hexdigest()
    frozen = tmp_path / "authored-inputs"
    assert module.main(["--output", str(frozen), "--events", "4", "--prepare-only", "--scalar-preparation"]) == 0
    freeze_receipt = json.loads((frozen / "benchmark.json").read_bytes())
    assert freeze_receipt["routed"] is False
    assert freeze_receipt["runs"] == []
    assert freeze_receipt["request_sha256"] == receipt["request_sha256"]
    assert freeze_receipt["project_sha256"] == receipt["project_sha256"]
    assert freeze_receipt["patterns_sha256"] == receipt["patterns_sha256"]
    assert freeze_receipt["preparation_mode"] == "scalar"
    assert receipt["preparation_mode"] == "prepared"
    assert (frozen / "effective.jsonl").read_bytes() == (output / "effective.jsonl").read_bytes()


def test_frozen_authored_hash_mismatch_refuses_before_routing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "benchmark_mc_execution", ROOT / "repo-scripts" / "benchmark_mc_execution.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest = json.loads((ROOT / "repo-scripts" / "mc265-baseline.json").read_bytes())
    manifest["generated_input_hashes"]["authored"]["4"] = "0" * 64
    wrong_manifest = tmp_path / "wrong-manifest.json"
    wrong_manifest.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(module, "BASELINE_MANIFEST", wrong_manifest)
    output = tmp_path / "refused"
    with pytest.raises(ValueError, match="Frozen benchmark input differs"):
        module.main(["--output", str(output), "--events", "4", "--workers", "1"])
    assert not list(output.glob("w*-sync*.jsonl"))
    assert not (output / "benchmark.json").exists()


def test_frozen_saved_plan_preparation_cohort(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = importlib.util.spec_from_file_location(
        "benchmark_mc_execution", ROOT / "repo-scripts" / "benchmark_mc_execution.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    reports: list[dict[str, object]] = []
    for name in ("baseline", "repeat"):
        output = tmp_path / name
        assert module.main(["--output", str(output), "--saved-plan-cohort"]) == 0
        report = cast("dict[str, object]", json.loads((output / "benchmark.json").read_bytes()))
        assert report["routed"] is False
        assert report["purpose"] == "saved_plan_preparation_cohort_not_routed_or_annual_frequency"
        variants = cast("list[dict[str, object]]", report["variants"])
        assert [variant["variant"] for variant in variants] == [
            "none",
            "as_exported_depth",
            "ratio_x_areal_reduced_design_depth",
        ]
        assert [variant["positive_preburst_events"] for variant in variants] == [0, 256, 256]
        for variant in variants:
            assert variant["events"] == 256
            assert variant["distinct_tp_source_orders"] == 2
            assert cast("int", variant["distinct_rainfall_aeps"]) > 1
            assert cast("int", variant["distinct_storm_initial_losses"]) > 1
        reports.append(report)
    assert reports[0]["files"] == reports[1]["files"]
    with pytest.raises(FileExistsError):
        module.main(["--output", str(tmp_path / "baseline"), "--saved-plan-cohort"])
    with capsys.disabled():
        print(f"MC265 frozen saved-plan input hashes: {json.dumps(reports[0]['files'], sort_keys=True)}", flush=True)


def test_parallel_mc_failure_records_match_serial(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path, count=3, bad=True)
    serial = tmp_path / "serial.jsonl"
    parallel = tmp_path / "parallel.jsonl"
    first = execute_mc_request(project, request, serial)
    second = execute_mc_request(project, request, parallel, workers=2, chunk_size=1, checkpoint_batch_size=2)
    assert first == second
    assert not second.complete
    assert second.recorded == 3
    assert serial.read_bytes() == parallel.read_bytes()


def test_recovery_refuses_corrupt_complete_row(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    lines = ledger.read_bytes().splitlines(keepends=True)
    broken = lines[0] + lines[1].replace(b"computed_unvalidated", b"invalid_input") + lines[2][:-5]
    ledger.write_bytes(broken)
    with pytest.raises(MCRunError, match="checksum/chain"):
        execute_mc_request(project, request, ledger, resume=True, recover_partial_tail=True)
    assert ledger.read_bytes() == broken


@pytest.mark.parametrize(("workers", "chunk_size", "checkpoint_batch_size"), [(0, 1, 1), (1, 0, 1), (1, 1, 0)])
def test_mc_invalid_execution_sizes(tmp_path: Path, workers: int, chunk_size: int, checkpoint_batch_size: int) -> None:
    ledger = tmp_path / "ledger.jsonl"
    with pytest.raises(MCRunError, match="positive integers"):
        execute_mc_request(
            tmp_path / "missing.json",
            tmp_path / "missing.jsonl",
            ledger,
            workers=workers,
            chunk_size=chunk_size,
            checkpoint_batch_size=checkpoint_batch_size,
        )
    assert not ledger.exists()


def test_changed_request_or_engine_rejected_even_with_same_sample_id(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    data = request.read_bytes()
    request.write_bytes(data.replace(b'"policy_id":"authored_control_v1"', b'"policy_id":"modified_control_v1"'))
    with pytest.raises(MCRunError, match="different plan/policy/source/engine/code"):
        execute_mc_request(project, request, ledger, resume=True)
    request.write_bytes(data)
    with pytest.raises(MCRunError, match="only CMD engines using"):
        execute_mc_request(project, request, tmp_path / "python.jsonl", selection=EngineSelection.for_engine("python"))
    assert not (tmp_path / "python.jsonl").exists()


def test_checkpoint_refuses_changed_package_code_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    original = ledger.read_bytes()
    identity = identify_implementation()
    # Manufactured identity mismatch; do not modify or impersonate any historical ledger.
    digest = hashlib.sha256(identity.revision.encode("utf-8")).hexdigest()
    other = replace(identity, revision=f"package-code-v1-sha256:{digest}")
    assert other.revision != identity.revision
    monkeypatch.setattr("pyrorb._mc_ledger.identify_implementation", lambda: other)
    with pytest.raises(MCRunError, match="different plan/policy/source/engine/code revision"):
        execute_mc_request(project, request, ledger, resume=True)
    assert ledger.read_bytes() == original


def test_positive_weight_failure_never_disappears_or_becomes_zero(tmp_path: Path) -> None:
    project, request, events = _input(tmp_path, bad=True)
    ledger = tmp_path / "failures.jsonl"
    summary = execute_mc_request(project, request, ledger)
    assert not summary.complete
    rows = _rows(ledger)
    assert len(rows) == 3
    assert rows[1]["sample_id"] == events[0].sample_id
    assert rows[1]["probability_weight"] == "0.5"
    assert rows[1]["status"] != "computed_unvalidated"
    assert rows[1]["sites"] == []
    assert rows[2]["status"] == "computed_unvalidated"
    assert main(["inspect", str(project), str(request), str(ledger)]) == 2
    with pytest.raises(MCRunError, match="successfully checkpointed"):
        replay_mc_event(project, request, ledger, events[0].sample_id, tmp_path / "invalid")


def test_duplicate_samples_missing_strata_and_double_transform_rejected(tmp_path: Path) -> None:
    project, request, events = _input(tmp_path)
    del project
    raw = request.read_bytes()
    assert events[0].event.storm is not None
    assert events[0].event.losses is not None
    modified = ProjectEvent(
        events[0].sample_id,
        storm={**events[0].event.storm, "depths_mm": [str(events[0].gross_depth_mm)]},
        losses=events[0].event.losses,
    )
    with pytest.raises(MCInputError, match="ARF exactly once"):
        replace(events[0], event=modified)
    parts = raw.splitlines(keepends=True)
    request.write_bytes(parts[0] + parts[1] + parts[1])
    with pytest.raises(MCInputError, match="Duplicate sample"):
        validate_effective_request(request)
    request.write_bytes(parts[0] + parts[1])
    with pytest.raises(MCInputError, match="event count differs"):
        validate_effective_request(request)


def test_adopted_v1_does_not_silently_accept_experimental_preburst_clamp(tmp_path: Path) -> None:
    _, request, events = _input(tmp_path, count=1, b_ids=True)
    header = read_header(request)
    experimental = replace(events[0], loss_policy="subtract_clamp")
    output = tmp_path / "unreviewed-clamp.jsonl"
    with pytest.raises(MCInputError, match="Experimental preburst clamp"):
        write_effective_request(output, header, (experimental,))
    assert not output.exists()


def test_truncated_checkpoint_rejected_and_unfinished_not_complete(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    parts = ledger.read_bytes().splitlines(keepends=True)
    ledger.write_bytes(parts[0] + parts[1])
    assert not summarise_ledger(ledger, request, _rows(ledger)[0]).complete
    ledger.write_bytes(parts[0] + parts[1] + parts[2][:-1])
    with pytest.raises(MCInputError, match="end with newline"):
        execute_mc_request(project, request, ledger, resume=True)


def test_ledger_numerical_corruption_fails_hash_chain_and_external_receipt(tmp_path: Path) -> None:
    project, request, events = _input(tmp_path)
    ledger = tmp_path / "tamper.jsonl"
    receipt = execute_mc_request(project, request, ledger)
    assert receipt.complete
    assert receipt.ledger_sha256 == hashlib.sha256(ledger.read_bytes()).hexdigest()
    assert summarise_ledger(ledger, request, _rows(ledger)[0], expected_ledger_sha256=receipt.ledger_sha256).complete

    rows = _rows(ledger)
    sites = cast("list[dict[str, object]]", rows[1]["sites"])
    sites[0]["peak_m3_s"] = 999999.0
    ledger.write_text(
        "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )
    with pytest.raises(MCRunError, match="checksum/chain mismatch"):
        execute_mc_request(project, request, ledger, resume=True)
    with pytest.raises(MCRunError, match="checksum/chain mismatch"):
        replay_mc_event(project, request, ledger, events[0].sample_id, tmp_path / "no-false-replay")
    assert not (tmp_path / "no-false-replay.json").exists()

    # A checksum chain is not a signature; a separately pinned complete-file
    # SHA-256 still detects a malicious rehash of the modified numerical row.
    previous = hashlib.sha256(
        (json.dumps(rows[0], sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    ).hexdigest()
    for row in rows[1:]:
        row["previous_record_sha256"] = previous
        row.pop("record_sha256")
        previous = hashlib.sha256(
            (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        ).hexdigest()
        row["record_sha256"] = previous
    ledger.write_text(
        "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )
    with pytest.raises(MCRunError, match="independently pinned"):
        summarise_ledger(ledger, request, _rows(ledger)[0], expected_ledger_sha256=receipt.ledger_sha256)


def test_zero_rainfall_is_valid_zero_peak_not_missing(tmp_path: Path) -> None:
    project, _request, events = _input(tmp_path)
    rainless = events[0]
    assert rainless.event.storm is not None
    assert rainless.event.losses is not None
    zero = replace(
        rainless,
        gross_depth_mm=Decimal(0),
        event=ProjectEvent(
            rainless.event.event_id,
            storm={**rainless.event.storm, "depths_mm": ["0"]},
            losses=rainless.event.losses,
        ),
    )
    header = MCRequestHeader(
        plan_sha256=hashlib.sha256(b"zero").hexdigest(),
        policy_id="authored_control_v1",
        source_files=(
            SourceFile("patterns.csv", hashlib.sha256((tmp_path / "patterns.csv").read_bytes()).hexdigest()),
        ),
        populations=(MCPopulation("base", 60, Decimal(1)),),
        event_count=1,
        preparation_model_sha256=preparation_model_sha256(_source_model()),
    )
    zero_request = tmp_path / "zero-effective.jsonl"
    # Preserve complete allocation after removing the second sample.
    zero = replace(zero, stratum_size=1, probability_weight=Decimal(1))
    write_effective_request(zero_request, header, (zero,))
    ledger = tmp_path / "zero-ledger.jsonl"
    summary = execute_mc_request(project, zero_request, ledger)
    assert summary.complete
    assert summary.zero_peak_events == 1
    sites = cast("list[dict[str, object]]", _rows(ledger)[1]["sites"])
    assert sites[0]["peak_m3_s"] == 0


def test_engine_selection_and_simple_cli(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path, count=1)
    ledger = tmp_path / "cli.jsonl"
    assert main(["validate", str(request)]) == 0
    assert main(["run", str(project), str(request), str(ledger), "--engine", "python-cmd"]) == 0
    assert main(["run", str(project), str(request), str(ledger)]) == 2
    assert main(["run", str(project), str(request), str(ledger), "--resume"]) == 0
    assert main(["replay", str(project), str(request), str(ledger), "sample-1", str(tmp_path / "cli-replay")]) == 0


def test_bounded_64_event_streaming_memory_receipt(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project, request, _events = _input(tmp_path, count=64)
    ledger = tmp_path / "bounded-ledger.jsonl"
    tracemalloc.start()
    started = time.perf_counter()
    try:
        outcome = execute_mc_request(project, request, ledger)
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    with capsys.disabled():
        print(
            f"MC149 bounded 64-event receipt: elapsed_s={elapsed:.6f}, "
            f"python_traced_peak_bytes={peak}, ledger_bytes={ledger.stat().st_size}",
            flush=True,
        )
    assert outcome.complete
    assert len(_rows(ledger)) == 65
    assert peak < 64 * 1024 * 1024
    assert ledger.stat().st_size < 512 * 1024


def test_conditional_research_uses_verified_ledger(tmp_path: Path) -> None:
    """Use two authored deterministic events, not the stochastic sampler or a physical model."""
    project, template, events = _input(tmp_path)
    request = tmp_path / "conditional-request.jsonl"
    header = replace(
        read_header(template),
        policy_id="monte-carlo-statistics/1",
        populations=(MCPopulation("base", 60, Decimal("0.49"), Decimal("0.01"), Decimal("0.50")),),
        strata=(MCAllocation("base", 60, "h1", Decimal("0.49"), 2),),
    )
    write_effective_request(
        request,
        header,
        (replace(event, stratum_mass=Decimal("0.49"), probability_weight=Decimal("0.245")) for event in events),
    )
    ledger = tmp_path / "conditional-ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    spec = importlib.util.spec_from_file_location(
        "mc_conditional_research", ROOT / "repo-scripts" / "mc_conditional_research.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    records = _rows(ledger)[1:]
    first = cast("list[dict[str, object]]", records[0]["sites"])[0]
    site_id = cast("str", first["print_id"])
    peaks = [
        Fraction(cast("int | float", cast("list[dict[str, object]]", row["sites"])[0]["peak_m3_s"])) for row in records
    ]
    project_pin = module.Artifact(project, hashlib.sha256(project.read_bytes()).hexdigest())
    request_pin = module.Artifact(request, hashlib.sha256(request.read_bytes()).hexdigest())
    ledger_bytes = ledger.read_bytes()
    ledger_pin = module.Artifact(ledger, hashlib.sha256(ledger_bytes).hexdigest())
    curve = module.read_verified_cohort(project_pin, request_pin, ledger_pin, site_id=site_id)
    assert curve.quantile(Fraction(1, 100)) == (max(peaks), max(peaks))
    assert curve.unknown_mass == 0
    prefix = tmp_path / "conditional-prefix.jsonl"
    prefix.write_bytes(b"".join(ledger_bytes.splitlines(keepends=True)[:2]))
    prefix_pin = module.Artifact(prefix, hashlib.sha256(prefix.read_bytes()).hexdigest())
    partial = module.read_verified_cohort(project_pin, request_pin, prefix_pin, site_id=site_id)
    assert partial.unknown_mass == Fraction(49, 200)
    assert partial.quantile(Fraction(1, 100)) == (peaks[0], None)
    with pytest.raises(ValueError, match="digest mismatch"):
        module.read_verified_cohort(project_pin, request_pin, module.Artifact(ledger, "0" * 64), site_id=site_id)
    assert ledger.read_bytes() == ledger_bytes


@pytest.mark.parametrize("workers", [1, 2])
def test_mc_required_print_window(tmp_path: Path, workers: int) -> None:
    project, request, events = _input(tmp_path)
    storm = events[0].event.storm
    assert storm is not None
    expected = tuple(
        Decimal(str(storm["timestep_hours"])) * index
        for index in range(cast("int", storm["calculation_increments"]) + 1)
    )
    ledger = tmp_path / "window.jsonl"
    assert execute_mc_request(
        project, request, ledger, workers=workers, chunk_size=1, required_print_window=expected
    ).complete
    invalid = tmp_path / "wrong-window.jsonl"
    with pytest.raises(MCRunError, match="producer print/window mismatch"):
        execute_mc_request(
            project, request, invalid, workers=workers, chunk_size=1, required_print_window=expected[:-1]
        )
    assert len(_rows(invalid)) == 1


def test_conditional_compiled_paired_window(tmp_path: Path) -> None:
    """Exercise actual compiled and reference ledgers with the existing authored two-site benchmark model."""
    pytest.importorskip("numba")
    benchmark_spec = importlib.util.spec_from_file_location(
        "benchmark_mc_execution", ROOT / "repo-scripts" / "benchmark_mc_execution.py"
    )
    assert benchmark_spec is not None
    assert benchmark_spec.loader is not None
    benchmark = importlib.util.module_from_spec(benchmark_spec)
    benchmark_spec.loader.exec_module(benchmark)
    project, template = benchmark._prepare(tmp_path, 4)  # noqa: SLF001 - reuse existing authored fixture
    events = list(iter_effective_events(template))
    request = tmp_path / "conditional.jsonl"
    header = replace(
        read_header(template),
        policy_id="monte-carlo-statistics/1",
        populations=(MCPopulation("benchmark", 1440, Decimal("0.49"), Decimal("0.01"), Decimal("0.50")),),
        strata=(MCAllocation("benchmark", 1440, "h1", Decimal("0.49"), 4),),
    )
    write_effective_request(
        request,
        header,
        (replace(event, stratum_mass=Decimal("0.49"), probability_weight=Decimal("0.1225")) for event in events),
    )
    wheel_env = os.environ.get("RUNOFF_ENGINE_WHEEL")
    wheel = Path(wheel_env) if wheel_env else None
    required = tuple(Decimal(index) for index in range(201))
    reference = tmp_path / "reference.jsonl"
    compiled = tmp_path / "compiled.jsonl"
    assert execute_mc_request(
        project, request, reference, wheel_artifact=wheel, required_print_window=required
    ).complete
    assert execute_mc_request(
        project,
        request,
        compiled,
        wheel_artifact=wheel,
        cmd_implementation="numba",
        workers=2,
        chunk_size=1,
        required_print_window=required,
    ).complete
    spec = importlib.util.spec_from_file_location(
        "mc_conditional_research", ROOT / "repo-scripts" / "mc_conditional_research.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def pin(path: Path) -> object:
        return module.Artifact(path, hashlib.sha256(path.read_bytes()).hexdigest())

    project_pin, request_pin = pin(project), pin(request)
    reference_pin, compiled_pin = pin(reference), pin(compiled)
    wheel_pin = None if wheel is None else pin(wheel)
    for site in ("upstream", "outlet"):
        ref_curve = module.read_verified_cohort(project_pin, request_pin, reference_pin, site_id=site, wheel=wheel_pin)
        curve = module.read_verified_cohort(
            project_pin, request_pin, compiled_pin, site_id=site, wheel=wheel_pin, cmd_implementation="numba"
        )
        assert curve == ref_curve
        assert curve.unknown_mass == 0
        with pytest.raises(MCRunError, match="different"):
            module.read_verified_cohort(project_pin, request_pin, compiled_pin, site_id=site, wheel=wheel_pin)
        with pytest.raises(MCRunError, match="different"):
            module.read_verified_cohort(
                project_pin, request_pin, reference_pin, site_id=site, wheel=wheel_pin, cmd_implementation="numba"
            )
    original = compiled.read_bytes()
    prefix = tmp_path / "prefix.jsonl"
    prefix.write_bytes(b"".join(original.splitlines(keepends=True)[:2]))
    partial = module.read_verified_cohort(
        project_pin, request_pin, pin(prefix), site_id="outlet", wheel=wheel_pin, cmd_implementation="numba"
    )
    assert partial.unknown_mass == Fraction(147, 400)
    # The source checkout commit is an external pin; use an authored identity for this test.
    source_commit = "a" * 40 if wheel_pin is None else None
    pair = module.read_verified_pair(
        project_pin,
        request_pin,
        compiled_pin,
        site_ids=("upstream", "outlet"),
        wheel=wheel_pin,
        cmd_implementation="numba",
        source_commit=source_commit,
    )
    assert pair.scope.cmd_implementation == "numba"
    assert pair.scope.source_commit == source_commit
    assert pair.scope.wheel_sha256 == (None if wheel is None else hashlib.sha256(wheel.read_bytes()).hexdigest())
    assert all(curve.unknown_mass == 0 for curve in pair.curves)
    if wheel_pin is None:
        assert pair.scope.implementation_revision == _rows(compiled)[0]["implementation_revision"]
        assert dict(pair.scope.cmd_runtime) == _rows(compiled)[0]["cmd_runtime"]
    changed = tmp_path / "wrong-runtime.jsonl"
    altered_header = _rows(compiled)[0]
    runtime = cast("dict[str, str]", altered_header["cmd_runtime"])
    runtime["cmd_numba_version"] = "wrong-version"
    changed.write_bytes(encode_jsonl_line(altered_header) + b"".join(original.splitlines(keepends=True)[1:]))
    with pytest.raises(MCRunError, match="different"):
        module.read_verified_cohort(
            project_pin, request_pin, pin(changed), site_id="outlet", wheel=wheel_pin, cmd_implementation="numba"
        )
    assert compiled.read_bytes() == original

    # A failed producer must retain the original planned mass at both sites.
    bad_request = tmp_path / "conditional-failed.jsonl"
    bad_event = events[-1]
    storm = bad_event.event.storm
    assert storm is not None
    bad_event = replace(bad_event, event=replace(bad_event.event, storm={**storm, "start_increment": 1000}))
    write_effective_request(
        bad_request,
        header,
        (
            replace(event, stratum_mass=Decimal("0.49"), probability_weight=Decimal("0.1225"))
            for event in (*events[:-1], bad_event)
        ),
    )
    failed = tmp_path / "failed.jsonl"
    summary = execute_mc_request(
        project,
        bad_request,
        failed,
        wheel_artifact=wheel,
        cmd_implementation="numba",
        required_print_window=required,
    )
    assert not summary.complete
    assert summary.recorded == 4
    for site in ("upstream", "outlet"):
        curve = module.read_verified_cohort(
            project_pin, pin(bad_request), pin(failed), site_id=site, wheel=wheel_pin, cmd_implementation="numba"
        )
        assert curve.unknown_mass == Fraction(49, 400)
        assert curve.status_counts["valid"] == 3


def test_reference_mc_header_rejects_compiled_resume(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path)
    ledger = tmp_path / "reference.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    original = ledger.read_bytes()
    assert "cmd_runtime" not in _rows(ledger)[0]
    with pytest.raises(MCRunError, match=r"different|Compiled CMD requires"):
        execute_mc_request(project, request, ledger, resume=True, cmd_implementation="numba")
    assert ledger.read_bytes() == original


def test_compiled_mc_serial_spawn_resume_and_frequency(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, request, events = _input(tmp_path, count=3)
    allocated_request = tmp_path / "allocated.jsonl"
    write_effective_request(
        allocated_request,
        replace(read_header(request), strata=(MCAllocation("base", 60, "h1", Decimal(1), 3),)),
        events,
    )
    reference = tmp_path / "reference.jsonl"
    serial = tmp_path / "compiled-serial.jsonl"
    parallel = tmp_path / "compiled-parallel.jsonl"
    assert execute_mc_request(project, allocated_request, reference).complete
    assert execute_mc_request(project, allocated_request, serial, cmd_implementation="numba").complete
    assert execute_mc_request(
        project, allocated_request, parallel, workers=2, chunk_size=1, cmd_implementation="numba"
    ).complete
    original = serial.read_bytes()
    assert parallel.read_bytes() == original
    threaded = tmp_path / "compiled-threaded.jsonl"
    assert execute_mc_request(
        project,
        allocated_request,
        threaded,
        workers=2,
        chunk_size=1,
        cmd_implementation="numba",
        worker_mode="thread",
    ).complete
    assert threaded.read_bytes() == original
    runtime = cast("dict[str, str]", _rows(serial)[0]["cmd_runtime"])
    assert runtime["cmd_implementation"] == "numba"
    assert all(
        runtime[name] != "unavailable" for name in ("cmd_numba_version", "cmd_numpy_version", "cmd_llvmlite_version")
    )
    assert [row["sites"] for row in _rows(reference)[1:]] == [row["sites"] for row in _rows(serial)[1:]]
    with pytest.raises(MCRunError, match="different"):
        execute_mc_request(project, allocated_request, parallel, resume=True)
    lines = original.splitlines(keepends=True)
    parallel.write_bytes(b"".join(lines[:2]))
    assert execute_mc_request(
        project, allocated_request, parallel, resume=True, workers=2, cmd_implementation="numba", worker_mode="thread"
    ).complete
    assert parallel.read_bytes() == original
    replay = replay_mc_event(
        project, allocated_request, parallel, "sample-1", tmp_path / "compiled-replay", cmd_implementation="numba"
    )
    assert replay.succeeded
    assert replay.outcomes[0].effective_inputs["cmd_implementation"] == "numba"
    assert main(["inspect", str(project), str(allocated_request), str(parallel), "--cmd-implementation", "numba"]) == 0
    assert (
        main(
            [
                "frequency",
                str(project),
                str(allocated_request),
                str(parallel),
                str(tmp_path / "frequency"),
                "--cmd-implementation",
                "numba",
                "--aep",
                "0.1",
            ]
        )
        == 0
    )


def test_threaded_compiled_preserves_failure_order_and_resume(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, request, events = _input(tmp_path, count=5, bad=True)
    last = events[-1]
    assert last.event.storm is not None
    last = replace(last, event=replace(last.event, storm={**last.event.storm, "calculation_increments": 12}))
    mixed = tmp_path / "mixed.jsonl"
    write_effective_request(mixed, read_header(request), (events[1], events[0], *events[2:-1], last))
    serial = tmp_path / "serial.jsonl"
    threaded = tmp_path / "threaded.jsonl"
    with localcontext() as context:
        context.prec = 24
        context.rounding = ROUND_DOWN
        expected = execute_mc_request(project, mixed, serial, cmd_implementation="numba")
        actual = execute_mc_request(
            project,
            mixed,
            threaded,
            workers=2,
            chunk_size=2,
            checkpoint_batch_size=1,
            cmd_implementation="numba",
            worker_mode="thread",
        )
        assert actual == expected
        assert actual.recorded == 5
        assert actual.status_counts == {"computed_unvalidated": 4, "invalid_input": 1}
        original = serial.read_bytes()
        assert threaded.read_bytes() == original
        assert [row["status"] for row in _rows(threaded)[1:3]] == ["computed_unvalidated", "invalid_input"]
        lines = original.splitlines(keepends=True)
        threaded.write_bytes(b"".join(lines[:3]) + lines[3][:10])
        resumed = execute_mc_request(
            project,
            mixed,
            threaded,
            resume=True,
            recover_partial_tail=True,
            workers=3,
            chunk_size=1,
            checkpoint_batch_size=2,
            cmd_implementation="numba",
            worker_mode="thread",
        )
        assert resumed == expected
    assert threaded.read_bytes() == original


def test_threaded_compiled_worker_initialisation_failure_is_resumable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("numba")
    project, request, _ = _input(tmp_path, count=3)
    ledger = tmp_path / "threaded.jsonl"

    def fail_worker(*_args: object, **_kwargs: object) -> Never:
        message = "Injected worker initialisation failure"
        raise MCRunError(message)

    with monkeypatch.context() as patch:
        patch.setattr("pyrorb._mc_workers._prepare_mc_worker", fail_worker)
        with pytest.raises(MCRunError, match="worker terminated"):
            execute_mc_request(project, request, ledger, workers=2, cmd_implementation="numba", worker_mode="thread")
    assert len(_rows(ledger)) == 1  # Only the verified header is durable.
    assert execute_mc_request(
        project, request, ledger, resume=True, workers=2, cmd_implementation="numba", worker_mode="thread"
    ).complete
    expected = tmp_path / "serial.jsonl"
    assert execute_mc_request(project, request, expected, cmd_implementation="numba").complete
    assert ledger.read_bytes() == expected.read_bytes()


def test_thread_mode_requires_explicit_compiled_implementation(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    with pytest.raises(MCRunError, match="require explicit compiled"):
        execute_mc_request(tmp_path / "missing.json", tmp_path / "missing.jsonl", ledger, worker_mode="thread")
    assert not ledger.exists()


def test_verified_frequency_prefix_checks_entire_request(tmp_path: Path) -> None:
    project, request, _ = _input(tmp_path, count=3)
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger).complete
    original = ledger.read_bytes().splitlines(keepends=True)
    ledger.write_bytes(b"".join(original[:2]))
    assert len(list(iter_verified_mc_results(project, request, ledger))) == 1

    # Even with no committed rows, a newly hash-bound but incomplete
    # request must fail the full planned allocation check.
    request.write_bytes(b"".join(request.read_bytes().splitlines(keepends=True)[:-1]))
    header = _rows(ledger)[0]
    header["request_sha256"] = hashlib.sha256(request.read_bytes()).hexdigest()
    ledger.write_bytes(encode_jsonl_line(header))
    with pytest.raises(MCInputError, match="event count"):
        list(iter_verified_mc_results(project, request, ledger))
