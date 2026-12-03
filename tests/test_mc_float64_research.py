"""Versioned float64 comparison requests do not admit a production MC ledger."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

import pyrorb.monte_carlo_effective as mc_effective
from pyrorb.arr_design_batch import PreburstProfile
from pyrorb.arr_import import read_arr_file
from pyrorb.arr_losses import select_legacy_preburst_loss
from pyrorb.arr_patterns import read_pattern_file
from pyrorb.engine_provenance import identify_implementation
from pyrorb.engine_types import CONSERVATIVE_THETA_PROFILE, EngineSelection
from pyrorb.monte_carlo_effective import (
    CONDITIONAL_PREBURST_POLICY,
    EffectiveMCEvent,
    MCAllocation,
    MCInputError,
    MCPopulation,
    MCRequestHeader,
    PreparedARRMaterialiser,
    build_mc_tuflow_rainfall,
    encode_jsonl_line,
    iter_effective_events,
    read_header,
    validate_effective_request,
    write_effective_request,
)
from pyrorb.monte_carlo_execution import MCRunError, execute_mc_request, iter_verified_mc_results, replay_mc_event
from pyrorb.monte_carlo_frequency_bridge import write_mc_frequency
from pyrorb.preparation_profile import DECIMAL_PREPARATION, FLOAT64_PREPARATION
from pyrorb.project_json import EmbeddedRun, Project, SourceFile, load_project, write_project
from pyrorb.rorb_model import RunModel, from_json
from pyrorb.single_storm import PreparedRainfallStorm

ROOT = Path(__file__).parents[1]


def _setup(
    directory: Path, *, complete: bool = False, ratio: bool = False
) -> tuple[PreparedARRMaterialiser, MCRequestHeader, Path]:
    examples = ROOT / "examples"
    model = from_json((examples / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    source = directory / "patterns.csv"
    source.write_bytes((examples / "arr-design-synthetic-patterns.csv").read_bytes())
    bom = directory / "ifd.csv"
    bom.write_bytes((examples / "arr-design-synthetic-ifd.csv").read_bytes())
    patterns = read_pattern_file(source, kind="point")
    sources = [
        SourceFile(source.name, patterns.source_sha256),
        SourceFile(bom.name, hashlib.sha256(bom.read_bytes()).hexdigest()),
    ]
    selection = None
    timing = None
    if complete:
        arr = directory / "arr.txt"
        arr.write_bytes((ROOT / "tests/fixtures/arr/2016-era-synthetic.txt").read_bytes())
        selection = select_legacy_preburst_loss(
            read_arr_file(arr, legacy_profile="arr2016"),
            duration_min=60,
            aep_percent=Decimal(1),
            method="explicit_preburst",
        )
        timing = PreburstProfile("wet-then-gap", 30, (Decimal(100), Decimal(0)))
        sources.append(SourceFile(arr.name, selection.source_sha256))
    materialiser = PreparedARRMaterialiser(
        model=model,
        pattern_set=patterns,
        bom_source_sha256=sources[1].sha256,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        preburst_depth_mm=Decimal(0),
        preburst_policy="complete_storm" if complete else "none",
        preburst_selection=selection,
        preburst_ratio_basis=ratio,
        preburst_profile=timing,
        preparation_profile=FLOAT64_PREPARATION,
        allow_research=True,
    )
    context = materialiser.float64_context
    assert context is not None
    header = MCRequestHeader(
        hashlib.sha256(b"research-plan").hexdigest(),
        CONDITIONAL_PREBURST_POLICY if complete else "authored-analytic/1",
        tuple(sources),
        (MCPopulation("control", 60, Decimal(1), Decimal(0), Decimal(0)),),
        2,
        context.model_sha256,
        preparation_profile=FLOAT64_PREPARATION,
        float64_context=context,
    )
    project = directory / "project.json"
    write_project(project, Project("research", "explicit", EmbeddedRun(model)))
    return materialiser, header, project


def _draw(materialiser: PreparedARRMaterialiser, ordinal: int) -> EffectiveMCEvent:
    return materialiser.materialise(
        pattern_source_order=ordinal,
        sample_id=f"draw-{ordinal}",
        scenario_id="control",
        stratum_id="h1",
        stratum_mass=Decimal(1),
        stratum_size=2,
        rainfall_aep_percent=Decimal("2.00"),
        gross_depth_mm=Decimal("20.000"),
        storm_initial_loss_mm=Decimal("6.000"),
        tp_bin_id="rare",
    )


@pytest.mark.parametrize(("complete", "ratio"), [(False, False), (True, False), (True, True)])
def test_research_roundtrip_and_default_refusal(tmp_path: Path, complete: bool, ratio: bool) -> None:
    materialiser, header, project = _setup(tmp_path, complete=complete, ratio=ratio)
    events = tuple(_draw(materialiser, ordinal) for ordinal in (1, 2))
    decimal = replace(materialiser, preparation_profile=DECIMAL_PREPARATION, allow_research=False)
    request = tmp_path / "candidate.jsonl"
    with pytest.raises(MCInputError, match="not admitted"):
        write_effective_request(request, header, events)
    assert not request.exists()
    write_effective_request(request, header, events, allow_research=True)
    assert header.to_dict()["schema_version"] == 4
    context = cast("dict[str, object]", header.to_dict()["preparation_context"])
    assert context["implementation_revision"] == identify_implementation().revision
    decoded, digest = validate_effective_request(request, allow_research=True)
    assert decoded == header
    assert digest == hashlib.sha256(request.read_bytes()).hexdigest()
    persisted = tuple(iter_effective_events(request, allow_research=True))
    for actual, expected in zip(persisted, events, strict=True):
        original = _draw(decimal, actual.original_tp_order)
        assert actual.to_dict() == expected.to_dict()
        assert actual.prepared_float64 == expected.prepared_float64
        assert actual.computation_digest() != original.computation_digest()
        assert actual.sample_id == original.sample_id
        assert actual.probability_weight == original.probability_weight
        assert str(actual.rainfall_aep_percent) == "2.00"
        assert str(actual.gross_depth_mm) == "20.000"
        assert actual.event.losses == original.event.losses
        assert actual.prepared_float64 is not None
        direct = actual.research_engineering_event()
        assert direct == expected.research_engineering_event()
        assert isinstance(direct.storm, PreparedRainfallStorm)
        assert direct.storm.rainfall_mm == (
            *actual.prepared_float64.preburst_increments_mm,
            *actual.prepared_float64.areal_burst_increments_mm,
        )
        assert direct.losses.initial_mm == float(actual.storm_initial_loss_mm)
        with pytest.raises(MCInputError, match="requires reconstructed float64"):
            original.research_engineering_event()
    with pytest.raises(MCInputError, match="not admitted"):
        read_header(request)
    with pytest.raises(MCInputError, match="not admitted"):
        tuple(iter_effective_events(request))
    with pytest.raises(MCInputError, match="not admitted"):
        build_mc_tuflow_rainfall(events[0])
    ledger = tmp_path / "results.jsonl"
    with pytest.raises(MCInputError, match="not admitted"):
        execute_mc_request(project, request, ledger)
    assert not ledger.exists()
    ledger.write_bytes(b"existing ledger")
    with pytest.raises(MCInputError, match="not admitted"):
        execute_mc_request(project, request, ledger, resume=True)
    with pytest.raises(MCInputError, match="not admitted"):
        replay_mc_event(project, request, ledger, events[0].sample_id, None)
    assert ledger.read_bytes() == b"existing ledger"


@pytest.mark.parametrize(
    "field",
    ["arf_factor", "preparation_profile", "preparation_context_sha256", "original_tp_order"],
)
def test_research_record_identity_or_arithmetic_tampering(tmp_path: Path, field: str) -> None:
    materialiser, header, _ = _setup(tmp_path)
    first, second = (_draw(materialiser, ordinal) for ordinal in (1, 2))
    row = first.to_dict()
    changes: dict[str, object] = {
        "arf_factor": "0",
        "preparation_profile": DECIMAL_PREPARATION,
        "preparation_context_sha256": "0" * 64,
        "original_tp_order": 2,
    }
    row[field] = changes[field]
    path = tmp_path / "tampered.jsonl"
    path.write_bytes(encode_jsonl_line(header.to_dict()) + encode_jsonl_line(row) + encode_jsonl_line(second.to_dict()))
    with pytest.raises(MCInputError):
        validate_effective_request(path, allow_research=True)


@pytest.mark.parametrize(
    ("field", "value"), [("runtime", ["different runtime"]), ("implementation_revision", "different code")]
)
def test_research_header_runtime_and_source_changes_refuse(tmp_path: Path, field: str, value: object) -> None:
    materialiser, header, _ = _setup(tmp_path)
    rows = tuple(_draw(materialiser, ordinal) for ordinal in (1, 2))
    path = tmp_path / "request.jsonl"
    data = header.to_dict()
    context = cast("dict[str, object]", data["preparation_context"])
    context[field] = value
    path.write_bytes(encode_jsonl_line(data) + b"".join(encode_jsonl_line(row.to_dict()) for row in rows))
    with pytest.raises(MCInputError, match="runtime identity mismatch"):
        validate_effective_request(path, allow_research=True)
    path.unlink()
    write_effective_request(path, header, rows, allow_research=True)
    source = tmp_path / "patterns.csv"
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(MCInputError, match="source is missing, modified"):
        validate_effective_request(path, allow_research=True)


@pytest.mark.parametrize("failure", ["duplicate", "missing", "exhaustion", "allocation"])
def test_research_late_failure_removes_only_new_request(tmp_path: Path, failure: str) -> None:
    materialiser, header, _ = _setup(tmp_path)
    first, second = (_draw(materialiser, ordinal) for ordinal in (1, 2))
    path = tmp_path / "new.jsonl"
    if failure == "duplicate":
        rows = (first, first)
    elif failure == "missing":
        rows = (first,)
    elif failure == "allocation":
        rows = (first, replace(second, stratum_size=1, probability_weight=Decimal(1)))
    else:
        rows = (first, second)

    def records() -> Iterator[EffectiveMCEvent]:
        yield from rows
        if failure == "exhaustion":
            message = "Final saved sample check failed"
            raise MCInputError(message)

    with pytest.raises(MCInputError):
        write_effective_request(path, header, records(), allow_research=True)
    assert not path.exists()
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        write_effective_request(path, header, rows, allow_research=True)
    assert path.read_bytes() == b"existing"


def test_float64_materialisation_does_not_construct_decimal_arf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    materialiser, _, _ = _setup(tmp_path)

    def reject_decimal(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Float64 preparation constructed Decimal ARF terms")

    monkeypatch.setattr(mc_effective, "PreparedARR2019ARF", reject_decimal)
    assert _draw(materialiser, 1).prepared_float64 is not None
    assert _draw(materialiser, 2).prepared_float64 is not None


@pytest.mark.parametrize("field", ["depth_token", "profile_clock", "prefix_token"])
def test_cached_complete_storm_refuses_changed_source_tokens(tmp_path: Path, field: str) -> None:
    materialiser, header, _ = _setup(tmp_path, complete=True)
    first, second = (_draw(materialiser, ordinal) for ordinal in (1, 2))
    row = second.to_dict()
    cell = cast("dict[str, object]", row["preburst_cell"])
    if field == "depth_token":
        cell["exported_mm"] = str(cell["exported_mm"]) + "0"
    elif field == "profile_clock":
        cast("dict[str, object]", cell["profile"])["timestep_min"] = True
    else:
        event = cast("dict[str, object]", row["event"])
        storm = cast("dict[str, object]", event["storm"])
        cast("list[object]", storm["percentages"])[0] = "0"
    path = tmp_path / "tampered-cell.jsonl"
    path.write_bytes(encode_jsonl_line(header.to_dict()) + encode_jsonl_line(first.to_dict()) + encode_jsonl_line(row))
    with pytest.raises(MCInputError):
        validate_effective_request(path, allow_research=True)


@pytest.mark.parametrize(
    ("complete", "ratio", "profile", "stored_selection"),
    [
        (False, False, "engineering-v1", False),
        (True, False, "engineering-v1", False),
        (True, True, "engineering-v1", False),
        (False, False, CONSERVATIVE_THETA_PROFILE, False),
        (False, False, CONSERVATIVE_THETA_PROFILE, True),
    ],
)
def test_production_engineering_request_checkpoint_and_replay(
    tmp_path: Path, complete: bool, ratio: bool, profile: str, stored_selection: bool
) -> None:
    research, header, project = _setup(tmp_path, complete=complete, ratio=ratio)
    materialiser = replace(research, allow_research=False, production_engineering=True)
    context = materialiser.float64_context
    assert context is not None
    production = replace(
        header,
        float64_context=context,
        strata=(MCAllocation("control", 60, "h1", Decimal(1), 2),) if not complete else header.strata,
    )
    request = tmp_path / "production.jsonl"
    events = tuple(_draw(materialiser, ordinal) for ordinal in (1, 2))
    write_effective_request(request, production, events)
    assert read_header(request) == production
    assert production.to_dict()["schema_version"] == 5
    assert all("direct_rainfall_mm" in item.to_dict() for item in events)
    ledger = tmp_path / "production-ledger.jsonl"
    with pytest.raises(MCRunError, match="Direct float64 MC requires python"):
        execute_mc_request(project, request, ledger)
    assert not ledger.exists()
    selected = EngineSelection.for_engine("python", profile)
    if stored_selection:
        stored = tmp_path / "stored-project.json"
        write_project(stored, replace(load_project(project).project, engine=selected))
        project = stored
    override = None if stored_selection else selected
    result = execute_mc_request(project, request, ledger, selection=override)
    assert result.complete
    before = ledger.read_bytes()
    assert execute_mc_request(project, request, ledger, selection=override, resume=True) == result
    assert ledger.read_bytes() == before
    if profile == CONSERVATIVE_THETA_PROFILE:
        with pytest.raises(MCRunError):
            execute_mc_request(project, request, ledger, selection=EngineSelection.for_engine("python"), resume=True)
        assert ledger.read_bytes() == before
    rows = tuple(iter_verified_mc_results(project, request, ledger, selection=override))
    assert [row["sample_id"] for row in rows] == [item.sample_id for item in events]
    if not complete:
        frequency = write_mc_frequency(
            project,
            request,
            ledger,
            tmp_path / "frequency",
            target_aeps=(0.5,),
            selection=override,
            read_rows=iter_verified_mc_results,
        )
        metadata = cast("dict[str, object]", json.loads(frequency.paths[0].read_text(encoding="utf-8")))
        assert metadata["engine"] == "python"
        assert metadata["numerical_profile"] == profile
        assert ledger.read_bytes() == before
    for event in events:
        report = replay_mc_event(project, request, ledger, event.sample_id, None, selection=override)
        assert report.succeeded
        assert report.outcomes[0].effective_inputs["preparation_profile"] == "float64/1"
        if profile == CONSERVATIVE_THETA_PROFILE:
            assert report.outcomes[0].effective_selection == selected
            assert report.outcomes[0].effective_inputs["routing_substeps"] == 64
            diagnostics = report.outcomes[0].python_diagnostics
            assert diagnostics is not None
            assert diagnostics["routing_method"] == "conservative-theta/1"
        exported = build_mc_tuflow_rainfall(event)
        assert event.prepared_float64 is not None
        expected = (*event.prepared_float64.preburst_increments_mm, *event.prepared_float64.areal_burst_increments_mm)
        assert exported.totals_mm == (sum((Decimal(repr(value)) for value in expected), Decimal(0)),)
    row = events[1].to_dict()
    cast("list[str]", row["direct_rainfall_mm"])[0] = "123.0"
    bad = tmp_path / "changed-bins.jsonl"
    bad.write_bytes(
        encode_jsonl_line(production.to_dict()) + encode_jsonl_line(events[0].to_dict()) + encode_jsonl_line(row)
    )
    with pytest.raises(MCInputError):
        validate_effective_request(bad)
