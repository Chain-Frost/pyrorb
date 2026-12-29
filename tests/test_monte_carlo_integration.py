"""Integrated S7 #146 → #149 → #147 CLI contract on authored public source bytes.

This exercises the real B/C implementations on the staged integration branch.
Incomplete rainfall tails are retained: successful routing is not a
full-domain flood-frequency estimate or RORBwin native parity.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Decimal, localcontext
from pathlib import Path
from shutil import copytree
from statistics import NormalDist
from threading import Event
from typing import Any, BinaryIO, Never, cast

import pytest
from ryan_hydrology.bom_ifd import read_bom_ifd_csv

from pyrorb import _mc_extension, _mc_run, arr_design_batch, native_cmd
from pyrorb import monte_carlo_execution as mc_execution
from pyrorb.arr_arf import (
    CMD_DIVISION_ARF_POLICY,
    EXTENDED_MC_ARF_POLICY,
    PreparedARR2019ARF,
    calculate_arr2019_arf,
    published_coefficients,
)
from pyrorb.arr_data import ARRFormatError
from pyrorb.arr_result_summary import read_deterministic_results
from pyrorb.engine_types import (
    CONSERVATIVE_ADAPTIVE_PROFILE,
    CONSERVATIVE_THETA_PROFILE,
    EngineHydrograph,
    EngineSelection,
)
from pyrorb.integration import canonical_run_bytes
from pyrorb.monte_carlo_bridge import prepare_saved_sample_plan
from pyrorb.monte_carlo_effective import (
    MC_ARR_DECIMAL_CONTEXT,
    EffectiveMCEvent,
    MCInputError,
    MCRequestHeader,
    iter_effective_events,
    validate_effective_request,
)
from pyrorb.monte_carlo_execution import MCRunError, execute_mc_request, extend_mc_execution, main
from pyrorb.monte_carlo_frequency_bridge import write_mc_frequency
from pyrorb.monte_carlo_native_frequency import NativeFrequencyMetadata
from pyrorb.monte_carlo_plan import (
    SamplePlan,
    SamplePlanError,
    ifd_from_bom,
    interpolate_ifd_depth,
    read_sample_plan,
    read_sample_records,
    write_sample_plan,
)
from pyrorb.monte_carlo_representative import write_mc_representative
from pyrorb.project_batch import PreparedProjectEvent, ProjectEvent, prepare_project_events, run_project_events
from pyrorb.project_json import (
    EmbeddedRun,
    LegacyRunFiles,
    LoadedProject,
    Project,
    SourceFile,
    load_project,
    write_project,
)
from pyrorb.reach_routing import ReachImplementationUnavailableError, RoutingNumericalError
from pyrorb.rorb_model import (
    ChannelIOFormula,
    ControlStep,
    PrescribedHydrograph,
    PrintLocation,
    Reach,
    RunModel,
    from_json,
)

EXAMPLES = Path(__file__).parents[1] / "examples"


def _fixture(root: Path) -> tuple[Path, Path, Path, Path]:
    project = root / "project.json"
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    write_project(project, Project("integrated_mc", "explicit", EmbeddedRun(model)))
    ifd = root / "ifd.csv"
    patterns = root / "patterns.csv"
    ifd.write_bytes((EXAMPLES / "arr-design-synthetic-ifd.csv").read_bytes())
    patterns.write_bytes((EXAMPLES / "arr-design-synthetic-patterns.csv").read_bytes())
    spec: dict[str, object] = {
        "schema_version": 1,
        "policy": {"id": "monte-carlo-statistics", "version": "1", "status": "reviewed"},
        "scenario_id": "synthetic",
        "duration_min": 60,
        "sources": {
            "ifd": hashlib.sha256(ifd.read_bytes()).hexdigest(),
            "temporal_patterns": hashlib.sha256(patterns.read_bytes()).hexdigest(),
        },
        "rng": {
            "algorithm": "hmac-sha256-53-v1",
            "derivation": "canonical-json-domain-separated-v1",
            "root_seed": 42,
        },
        "within_stratum": "uniform_aep_mass_v1",
        "strata": [
            {"id": "h1", "aep_lower": "0.01", "aep_upper": "0.02", "probability_mass": "0.01", "count": 2},
        ],
        "ifd": ifd_from_bom(read_bom_ifd_csv(ifd), 60),
        "tp_bins": [
            {
                "id": "rare",
                "aep_lower": "0.01",
                "aep_upper": "0.02",
                "choices": [
                    {"event_id": "0001", "source_order": 1, "probability": "0.5"},
                    {"event_id": "0002", "source_order": 2, "probability": "0.5"},
                ],
            },
        ],
        "loss": {"mode": "fixed_storm_il", "storm_il_mm": "1"},
        "fixed_parameters": [
            {"name": "kc", "value": "0.5", "unit": "RORB_coefficient"},
            {"name": "m", "value": "1", "unit": "dimensionless"},
            {"name": "continuing", "value": "0.1", "unit": "mm/h"},
        ],
        "arf_policy": "catchment-wide-once-after-sampling-by-event-owner",
        "preburst_policy": "storm-IL-before-one-time-preburst-adjustment-by-event-owner",
        "joint_policy": "conditional-tp-on-aep__independent-storm-il-v1",
    }
    config = root / "spec.json"
    config.write_text(json.dumps(spec) + "\n", encoding="utf-8")
    return project, config, ifd, patterns


def test_preparation_rejects_source_symlink_ancestor_escape(tmp_path: Path) -> None:
    inside = tmp_path / "inside"
    inside.mkdir()
    project, config, ifd, patterns = _fixture(inside)
    assert main(["plan", str(config), str(inside / "study")]) == 0
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "patterns.csv").write_bytes(patterns.read_bytes())
    alias = inside / "alias"
    try:
        alias.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation unavailable on this filesystem")

    request = inside / "out.jsonl"
    with pytest.raises(MCInputError, match="outside effective-request directory"):
        prepare_saved_sample_plan(
            project,
            inside / "study.plan.json",
            inside / "study.samples.jsonl",
            request,
            ifd_path=ifd,
            patterns_path=alias / "patterns.csv",
            arf_region="South-West Western Australia",
            dry_tail_min=120,
        )
    assert not request.exists()


def test_saved_plan_rejects_wrong_source_aep_category(tmp_path: Path) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    original = patterns.read_bytes()
    assert b"SyntheticPoint,rare," in original
    edited = original.replace(b"SyntheticPoint,rare,", b"SyntheticPoint,frequent,", 2)
    patterns.write_bytes(edited)
    spec = json.loads(config.read_text(encoding="utf-8"))
    spec["sources"]["temporal_patterns"] = hashlib.sha256(edited).hexdigest()
    config.write_text(json.dumps(spec) + "\n", encoding="utf-8")

    prefix = tmp_path / "mismatched"
    assert main(["plan", str(config), str(prefix)]) == 0
    request = tmp_path / "bad-effective.jsonl"
    with pytest.raises(MCInputError, match="source AEP category"):
        prepare_saved_sample_plan(
            project,
            tmp_path / "mismatched.plan.json",
            tmp_path / "mismatched.samples.jsonl",
            request,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region="South-West Western Australia",
            dry_tail_min=120,
        )
    assert not request.exists()


def test_saved_b_to_e_request_is_decimal_context_independent(tmp_path: Path) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    prefix = tmp_path / "context-study"
    assert main(["plan", str(config), str(prefix)]) == 0
    outputs: list[bytes] = []
    for precision in (12, 28, 80):
        request = tmp_path / f"context-{precision}.jsonl"
        with localcontext() as ctx:
            ctx.prec = precision
            prepare_saved_sample_plan(
                project,
                prefix.with_suffix(".plan.json"),
                prefix.with_suffix(".samples.jsonl"),
                request,
                ifd_path=ifd,
                patterns_path=patterns,
                arf_region="South-West Western Australia",
                dry_tail_min=120,
            )
        outputs.append(request.read_bytes())
    assert outputs[0] == outputs[1] == outputs[2]


@pytest.mark.parametrize("selected", [False, True])
def test_saved_plan_preserves_pattern_reader_context_and_selected_exact_sum(tmp_path: Path, selected: bool) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    original = patterns.read_bytes()
    edited = (
        original.replace(b"rare,10,90\n", b"rare,50.01,50.00\n").replace(b"rare,20,80\n", b"rare,50.01,50.00\n")
        if selected
        else original.replace(b"rare,30,70\n", b"rare,50.01,50.00\n")
    )
    assert edited != original
    patterns.write_bytes(edited)
    spec = json.loads(config.read_text(encoding="utf-8"))
    spec["sources"]["temporal_patterns"] = hashlib.sha256(edited).hexdigest()
    config.write_text(json.dumps(spec) + "\n", encoding="utf-8")
    prefix = tmp_path / "reader-context"
    assert main(["plan", str(config), str(prefix)]) == 0

    def prepare(request: Path) -> None:
        prepare_saved_sample_plan(
            project,
            prefix.with_suffix(".plan.json"),
            prefix.with_suffix(".samples.jsonl"),
            request,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region="South-West Western Australia",
            dry_tail_min=120,
        )

    rejected = tmp_path / "reader-rejected.jsonl"
    with localcontext() as context:
        context.prec = 28
        with pytest.raises(ARRFormatError, match="percentages do not sum"):
            prepare(rejected)
    assert not rejected.exists()
    request = tmp_path / "reader-low-precision.jsonl"
    with localcontext() as context:
        context.prec = 3
        if selected:
            with pytest.raises(MCInputError, match="exact original 100%"):
                prepare(request)
            assert not request.exists()
        else:
            prepare(request)
            assert len(tuple(iter_effective_events(request))) == 2


@pytest.mark.parametrize("model_change", ["routing_kc", "catchment_area"])
def test_changed_model_cannot_execute_saved_b_draws(tmp_path: Path, model_change: str) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    prefix = tmp_path / "model-identity"
    assert main(["plan", str(config), str(prefix)]) == 0
    request = tmp_path / "model-effective.jsonl"
    prepare_saved_sample_plan(
        project,
        prefix.with_suffix(".plan.json"),
        prefix.with_suffix(".samples.jsonl"),
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    source = load_project(project)
    model = source.run
    if model_change == "routing_kc":
        params = replace(model.parameters, routing=(replace(model.parameters.routing[0], kc=Decimal(5)),))
        changed = replace(model, parameters=params)
    else:
        areas = model.catchment.subareas
        changed_areas = (replace(areas[0], area_km2=areas[0].area_km2 + 1), *areas[1:])
        changed = replace(model, catchment=replace(model.catchment, subareas=changed_areas))
    project.unlink()
    write_project(project, replace(source.project, model_source=EmbeddedRun(changed)))
    ledger = tmp_path / "rejected.jsonl"
    with pytest.raises(MCRunError, match="prepared for a different source model"):
        execute_mc_request(project, request, ledger)
    assert not ledger.exists()


def test_routes_validated_model_snapshot_when_project_changes_at_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    prefix = tmp_path / "snapshot"
    assert main(["plan", str(config), str(prefix)]) == 0
    request = tmp_path / "snapshot-effective.jsonl"
    prepare_saved_sample_plan(
        project,
        prefix.with_suffix(".plan.json"),
        prefix.with_suffix(".samples.jsonl"),
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    baseline = tmp_path / "snapshot-baseline.jsonl"
    assert execute_mc_request(project, request, baseline).complete

    original_new_ledger = _mc_run.new_ledger

    def mutate_after_identity_check(path: Path, header: dict[str, object]) -> str:
        previous = original_new_ledger(path, header)
        loaded = load_project(project)
        params = loaded.run.parameters
        modified = replace(loaded.run, parameters=replace(params, routing=(replace(params.routing[0], kc=Decimal(5)),)))
        project.unlink()
        write_project(project, replace(loaded.project, model_source=EmbeddedRun(modified)))
        return previous

    raced = tmp_path / "snapshot-raced.jsonl"
    with monkeypatch.context() as patch:
        patch.setattr(_mc_run, "new_ledger", mutate_after_identity_check)
        assert execute_mc_request(project, request, raced).complete
    # Every routed event came from the originally validated source snapshot,
    # not the changed project file reopened by the common event runner.
    assert raced.read_bytes() == baseline.read_bytes()
    with pytest.raises(MCRunError, match="prepared for a different source model"):
        execute_mc_request(project, request, tmp_path / "snapshot-new-run.jsonl")


def test_real_b_to_e_to_c_cli_and_representative_replay(tmp_path: Path) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    prefix = tmp_path / "study"
    request = tmp_path / "effective.jsonl"
    ledger = tmp_path / "computed.jsonl"
    report = tmp_path / "frequency"
    assert main(["plan", str(config), str(prefix)]) == 0
    assert (
        main(
            [
                "prepare",
                str(project),
                str(tmp_path / "study.plan.json"),
                str(tmp_path / "study.samples.jsonl"),
                str(request),
                "--ifd",
                str(ifd),
                "--patterns",
                str(patterns),
                "--arf-region",
                "South-West Western Australia",
                "--dry-tail-min",
                "120",
            ]
        )
        == 0
    )
    header, _ = validate_effective_request(request)
    assert header.event_count == 2
    assert header.strata[0].planned_samples == 2
    assert header.populations[0].rare_unmodelled_mass == Decimal("0.01")
    assert header.populations[0].frequent_unmodelled_mass == Decimal("0.98")
    events = tuple(iter_effective_events(request))
    assert len(events) == 2
    assert all(item.tp_aep_band == "rare" and item.tp_bin_id == "rare" for item in events)
    assert all(item.event.event_id.startswith("mc-") for item in events)

    assert main(["run", str(project), str(request), str(ledger), "--engine", "python-cmd"]) == 0
    assert main(["run", str(project), str(request), str(ledger), "--resume"]) == 0
    for event in events:
        direct = run_project_events(project, (event.event,)).outcomes[0]
        assert direct.status == "computed_unvalidated"
    assert (
        main(
            [
                "frequency",
                str(project),
                str(request),
                str(ledger),
                str(report),
                "--aep",
                "0.01",
                "--confidence-level",
                "0.9",
                "--relative-aep-screen",
                "0.1",
            ]
        )
        == 2
    )
    body = json.loads((tmp_path / "frequency.json").read_text(encoding="utf-8"))
    assert body["point_results_complete"] is False
    assert body["native_rorbwin_interval_warning"] == "not_assessed"
    assert cast("dict[str, object]", body["scientific_sampling_policy"])["confidence_level"] == 0.9
    assert cast("dict[str, object]", body["scientific_sampling_policy"])["relative_aep_screen"] == 0.1
    scopes = cast("list[dict[str, object]]", body["frequency_scopes"])
    assert len(scopes) == 1
    assert scopes[0]["physical_site_id"] == "print_1"
    targets = cast("list[dict[str, object]]", scopes[0]["targets"])
    assert targets[0]["status"] == "incomplete"
    assert targets[0]["peak_m3_s"] is None
    assert targets[0]["aep_1_in_y"] == 100
    assert targets[0]["row_number"] == 1
    assert targets[0]["native_interval_warning"] == "not_assessed"
    assert targets[0]["interval_probability_audit"] is None
    assert cast("dict[str, object]", targets[0]["scientific_sampling_diagnostic"])["status"] == "not_assessed"
    assert "AEP(1inY)" in (tmp_path / "frequency.txt").read_text(encoding="utf-8")
    assert "N/A" in (tmp_path / "frequency.txt").read_text(encoding="utf-8")
    assert (tmp_path / "frequency.csv").is_file()
    first = events[0]
    assert main(["replay", str(project), str(request), str(ledger), first.sample_id, str(tmp_path / "selected")]) == 0
    replayed = json.loads((tmp_path / "selected.json").read_text(encoding="utf-8"))
    outcomes = cast("list[dict[str, object]]", replayed["outcomes"])
    assert outcomes[0]["event_id"] == first.event.event_id


@pytest.fixture
def extended_case(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    project, config, ifd, patterns = _fixture(tmp_path)
    assert main(["plan", str(config), str(tmp_path / "initial")]) == 0
    old_plan_path = tmp_path / "initial.plan.json"
    old_samples_path = tmp_path / "initial.samples.jsonl"
    old_request = tmp_path / "original-effective.jsonl"
    old_ledger = tmp_path / "original-ledger.jsonl"
    prepare_saved_sample_plan(
        project,
        old_plan_path,
        old_samples_path,
        old_request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    assert execute_mc_request(project, old_request, old_ledger).complete

    old_plan = read_sample_plan(old_plan_path)
    new_plan = old_plan.extend({"h1": 4})
    assert new_plan.parent_plan_id == old_plan.plan_id
    new_plan_path, new_samples_path = write_sample_plan(tmp_path / "extended", new_plan)
    new_request = tmp_path / "extended-effective.jsonl"
    prepare_saved_sample_plan(
        project,
        new_plan_path,
        new_samples_path,
        new_request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    return project, old_request, old_ledger, new_request


def test_extended_plan_reuses_identical_computations_with_new_stratum_weights(
    tmp_path: Path, extended_case: tuple[Path, Path, Path, Path]
) -> None:
    project, old_request, old_ledger, new_request = extended_case
    assert (
        main(
            ["extend", str(project), str(old_request), str(old_ledger), str(new_request), str(tmp_path / "reuse.jsonl")]
        )
        == 0
    )
    reused = (tmp_path / "reuse.jsonl").read_bytes()
    assert len(reused.splitlines()) == 5
    old_samples = tuple(iter_effective_events(old_request))
    new_samples = tuple(iter_effective_events(new_request))
    assert [s.sample_id for s in old_samples] == [s.sample_id for s in new_samples[:2]]
    assert all(s.probability_weight == Decimal("0.0025") for s in new_samples)
    assert all(s.probability_weight == Decimal("0.005") for s in old_samples)
    assert execute_mc_request(project, new_request, tmp_path / "fresh.jsonl").complete
    assert reused == (tmp_path / "fresh.jsonl").read_bytes()
    assert (tmp_path / "original-ledger.jsonl").is_file()

    with pytest.raises(MCRunError, match="parent"):
        extend_mc_execution(project, old_request, old_ledger, old_request, tmp_path / "not-an-extension.jsonl")
    assert not (tmp_path / "not-an-extension.jsonl").exists()


@pytest.mark.parametrize(("batch_size", "expected_syncs"), [(1, 5), (3, 3), (4, 2), (16, 2)])
def test_extension_checkpoint_batching(
    tmp_path: Path,
    extended_case: tuple[Path, Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    batch_size: int,
    expected_syncs: int,
) -> None:
    project, old_request, old_ledger, new_request = extended_case
    original = old_ledger.read_bytes()
    output = tmp_path / "extension.jsonl"
    sync = os.fsync
    calls = 0

    def counted_sync(fd: int) -> None:
        nonlocal calls
        calls += 1
        sync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", counted_sync)
        assert (
            main(
                [
                    "extend",
                    str(project),
                    str(old_request),
                    str(old_ledger),
                    str(new_request),
                    str(output),
                    "--checkpoint-batch-size",
                    str(batch_size),
                ]
            )
            == 0
        )
    assert calls == expected_syncs
    assert old_ledger.read_bytes() == original
    fresh = tmp_path / "fresh.jsonl"
    assert execute_mc_request(project, new_request, fresh).complete
    assert output.read_bytes() == fresh.read_bytes()


def test_extension_failure_retains_resumable_prefix(
    tmp_path: Path, extended_case: tuple[Path, Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    project, _, old_ledger, new_request = extended_case
    output = tmp_path / "partial.jsonl"
    original = old_ledger.read_bytes()
    with pytest.raises(MCRunError, match="positive integers"):
        extend_mc_execution(*extended_case, output, checkpoint_batch_size=0)
    assert not output.exists()
    seal = _mc_extension.append_ledger_batch
    calls = 0

    def interrupted(stream: BinaryIO, records: list[dict[str, object]], previous: str) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            message = "interrupted extension"
            raise OSError(message)
        return seal(stream, records, previous)

    with monkeypatch.context() as patch:
        patch.setattr(_mc_extension, "append_ledger_batch", interrupted)
        with pytest.raises(OSError, match="interrupted extension"):
            extend_mc_execution(*extended_case, output, checkpoint_batch_size=2)
    assert len(output.read_bytes().splitlines()) == 3
    assert old_ledger.read_bytes() == original
    assert execute_mc_request(project, new_request, output, resume=True).complete
    fresh = tmp_path / "fresh.jsonl"
    assert execute_mc_request(project, new_request, fresh).complete
    assert output.read_bytes() == fresh.read_bytes()


@pytest.mark.parametrize("basis", ["as_exported_depth", "ratio_x_areal_reduced_design_depth"])
def test_fixed_cell_preburst_cli_replay_and_frequency_boundary(tmp_path: Path, basis: str) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    loss_source = tmp_path / "authored-loss.json"
    loss = {
        "mode": "empirical_scaled_storm_il",
        "source_id": "synthetic-CDF",
        "median_storm_il_mm": "2",
        "cdf_quantiles": [
            {"nonexceedance": "0", "ratio_to_median": "0"},
            {"nonexceedance": "1", "ratio_to_median": "2"},
        ],
    }
    loss_source.write_text(json.dumps(loss), encoding="utf-8")
    spec_data = json.loads(spec.read_bytes())
    spec_data["loss"] = loss
    spec_data["sources"]["initial_loss"] = hashlib.sha256(loss_source.read_bytes()).hexdigest()
    spec.write_text(json.dumps(spec_data), encoding="utf-8")
    assert main(["plan", str(spec), str(tmp_path / "study")]) == 0
    source = tmp_path / "2016-era-synthetic.txt"
    source.write_bytes((EXAMPLES.parent / "tests" / "fixtures" / "arr" / source.name).read_bytes())
    config = tmp_path / "pb.json"
    config_data = json.loads((EXAMPLES / "mc-preburst-config.json").read_text(encoding="utf-8"))
    config_data["loss"]["depth_basis"] = basis
    config.write_text(json.dumps(config_data), encoding="utf-8")
    request = tmp_path / "complete.jsonl"
    args = [
        "prepare",
        str(project),
        str(tmp_path / "study.plan.json"),
        str(tmp_path / "study.samples.jsonl"),
        str(request),
        "--ifd",
        str(ifd),
        "--patterns",
        str(patterns),
        "--arf-region",
        "South-West Western Australia",
        "--loss-source",
        str(loss_source),
        "--preburst-config",
        str(config),
    ]
    assert main(args) == 0
    header, _ = validate_effective_request(request)
    assert {source.name, config.name} <= {item.path for item in header.source_files}
    saved = [json.loads(line) for line in (tmp_path / "study.samples.jsonl").read_bytes().splitlines()]
    assert len({sample["storm_initial_loss_mm"] for sample in saved}) == 2
    for event, sample in zip(iter_effective_events(request), saved, strict=True):
        assert event.event.storm
        assert event.event.losses
        burst_weights = (10, 90) if event.original_tp_id == "0001" else (20, 80)
        burst_depth = sum((event.gross_depth_mm * pct / 100 * event.arf_factor for pct in burst_weights), Decimal(0))
        expected = Decimal(7) if basis == "as_exported_depth" else Decimal("1.020") * burst_depth
        assert event.preburst_depth_mm == expected
        assert event.sample_id == sample["sample_id"]
        assert event.probability_weight == Decimal(sample["event_probability_weight"])
        with localcontext() as context:
            context.prec = 60
            assert event.storm_initial_loss_mm == Decimal(sample["storm_il_ratio_to_median"]) * 2
        assert Decimal(str(event.event.losses["initial_loss_mm"])) == Decimal(sample["storm_initial_loss_mm"])
        assert event.event.storm["preburst_bins"] == 2
    replay = tmp_path / "same.jsonl"
    args[4] = str(replay)
    assert main(args) == 0
    assert replay.read_bytes() == request.read_bytes()
    output = tmp_path / "annual"
    assert main(["frequency", str(project), str(request), str(tmp_path / "unused"), str(output), "--aep", "0.01"]) == 2
    assert not list(tmp_path.glob("annual.*"))
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(MCInputError, match="source"):
        validate_effective_request(request)


def test_explicit_mc_preburst_clamp_and_refusal(tmp_path: Path) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    assert main(["plan", str(spec), str(tmp_path / "study")]) == 0
    source = tmp_path / "arr.txt"
    source.write_bytes((EXAMPLES.parent / "tests" / "fixtures" / "arr" / "2016-era-synthetic.txt").read_bytes())
    config = tmp_path / "pb.json"
    request = tmp_path / "reduced.jsonl"
    args = [
        "prepare",
        str(project),
        str(tmp_path / "study.plan.json"),
        str(tmp_path / "study.samples.jsonl"),
        str(request),
        "--ifd",
        str(ifd),
        "--patterns",
        str(patterns),
        "--arf-region",
        "South-West Western Australia",
        "--preburst-config",
        str(config),
    ]
    loss = {"mode": "legacy_source_depth_burst_only", "arr_txt": source.name, "excess_policy": "reject"}
    config.write_text(json.dumps({"table_aep_percent": "1", "loss": loss}), encoding="utf-8")
    assert main(args) == 2
    assert not request.exists()
    loss["excess_policy"] = "clamp_burst_il_to_zero"
    config.write_text(json.dumps({"table_aep_percent": "1", "loss": loss}), encoding="utf-8")
    assert main(args) == 0
    events = tuple(iter_effective_events(request))
    assert len(events) == 2
    for event in events:
        assert event.loss_policy == "subtract_clamp"
        assert event.event.losses
        assert Decimal(str(event.event.losses["initial_loss_mm"])) == 0
        assert event.event.storm
        assert "preburst_bins" not in event.event.storm


def test_actual_mc_representative_reports_and_replay(tmp_path: Path) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    spec = json.loads(config.read_text(encoding="utf-8"))
    spec["strata"][0]["count"] = 6
    config.write_text(json.dumps(spec), encoding="utf-8")
    assert main(["plan", str(config), str(tmp_path / "study")]) == 0
    plan_path = tmp_path / "study.plan.json"
    samples_path = tmp_path / "study.samples.jsonl"
    request = tmp_path / "effective.jsonl"
    ledger = tmp_path / "computed.jsonl"
    prepare_saved_sample_plan(
        project,
        plan_path,
        samples_path,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    assert execute_mc_request(project, request, ledger).complete
    inputs = {path: path.read_bytes() for path in (plan_path, samples_path, request, ledger)}
    samples = {sample.sample_id: sample for sample in read_sample_records(samples_path, read_sample_plan(plan_path))}
    assert len({sample.tp_event_id for sample in samples.values()}) < len(samples)
    events = {event.sample_id: event for event in iter_effective_events(request)}
    destination = tmp_path / "representatives"
    receipt = write_mc_representative(
        project, plan_path, samples_path, request, ledger, destination, site_id="print_1", adopt="upper"
    )
    index = json.loads((destination / "export-index.json").read_bytes())
    assert index["annual_flood_quantile"] is False
    assert index["native_selection"] == "not_assessed"
    assert index["adopted_sample_id"] == receipt.bracket.upper.sample_id
    # Independent hand-ranked complete scalar ledger, not the reporting selector.
    rows = [json.loads(line) for line in ledger.read_bytes().splitlines()[1:]]
    peaks = sorted(row["sites"][0]["peak_m3_s"] for row in rows)
    assert receipt.bracket.median_peak_m3_s == peaks[2]
    assert receipt.bracket.upper.realised_peak_m3_s == peaks[3]
    assert len(index["members"]) == len({receipt.bracket.lower.sample_id, receipt.bracket.upper.sample_id})
    for member in index["members"]:
        sample = samples[member["sample_id"]]
        event = events[sample.sample_id]
        assert member["arr_event_id"] == sample.tp_event_id
        label = {"0001": "TP01", "0002": "TP02"}[sample.tp_event_id]
        assert member["tp_label"] == label
        assert member["tp_source_sha256"] == hashlib.sha256(patterns.read_bytes()).hexdigest()
        assert sample.sample_id in member["plot_legend"]
        assert label in member["plot_legend"]
        assert label in member["actual_out"]
        assert label in member["gross_rainfall_csv"]
        original = run_project_events(project, (event.event,)).outcomes[0]
        with (destination / member["hydrograph_csv"]).open(encoding="utf-8", newline="") as stream:
            hydrograph = list(csv.DictReader(stream))
        assert tuple(row["Time_hours"] for row in hydrograph) == original.physical_time_hours
        assert tuple(float(row["Discharge_m3_s"]) for row in hydrograph) == original.hydrographs[0].discharge_m3_s
        with (destination / member["batch_csv"]).open(encoding="utf-8", newline="") as stream:
            batch_rows = list(csv.DictReader(stream))
        assert all(row["tp_label"] == label and row["sample_id"] == sample.sample_id for row in batch_rows)
        assert label in (destination / member["actual_out"]).read_text(encoding="utf-8")
        assert label in (destination / member["gross_rainfall_csv"]).read_text(encoding="utf-8").splitlines()[0]
    assert all(path.read_bytes() == before for path, before in inputs.items())
    with pytest.raises(MCInputError, match="already exists"):
        write_mc_representative(
            project, plan_path, samples_path, request, ledger, destination, site_id="print_1", adopt="lower"
        )
    prefix = tmp_path / "partial.jsonl"
    prefix.write_bytes(b"".join(ledger.read_bytes().splitlines(keepends=True)[:-1]))
    refused = tmp_path / "refused"
    with pytest.raises(ValueError, match="complete allocated population"):
        write_mc_representative(
            project, plan_path, samples_path, request, prefix, refused, site_id="print_1", adopt="lower"
        )
    assert not refused.exists()
    with pytest.raises(ValueError, match="output site is absent"):
        write_mc_representative(
            project, plan_path, samples_path, request, ledger, refused, site_id="unknown", adopt="lower"
        )
    assert not refused.exists()
    spec["scenario_id"] = "incompatible"
    config.write_text(json.dumps(spec), encoding="utf-8")
    assert main(["plan", str(config), str(tmp_path / "other")]) == 0
    with pytest.raises(MCInputError, match="original saved sample plan/population"):
        write_mc_representative(
            project,
            tmp_path / "other.plan.json",
            tmp_path / "other.samples.jsonl",
            request,
            ledger,
            refused,
            site_id="print_1",
            adopt="lower",
        )
    assert not refused.exists()
    # The ordinary source and installed-wheel lanes already execute this test.
    # Capture their exact output inventories, with no numeric normalisation.
    receipt_path = os.environ.get("PYRORB_MC_REPRESENTATIVE_RECEIPT")
    if receipt_path is not None:
        hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in receipt.paths}
        assert set(hashes) == {path.name for path in destination.iterdir()}
        with Path(receipt_path).open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(hashes, sort_keys=True, indent=2) + "\n")


def test_public_engineering_campaign_publication_and_relocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = tmp_path / "sources"
    copytree(EXAMPLES, sources)
    before = {path.name: path.read_bytes() for path in sources.iterdir() if path.is_file()}
    archive = tmp_path / "_archive"
    archive.mkdir()
    sentinel = archive / "prior-result.json"
    sentinel.write_bytes(b"original archived result")
    campaign = tmp_path / "campaign"
    loss_cases = tmp_path / "loss-cases.json"
    loss_cases.write_text(
        json.dumps(
            [
                {"case_id": "IL1_CL0p1", "initial_loss_mm": "1", "continuing_loss_mm_h": "0.1"},
                {"case_id": "IL3_CL0p2", "initial_loss_mm": "3", "continuing_loss_mm_h": "0.2"},
                {"case_id": "repeat", "initial_loss_mm": "1", "continuing_loss_mm_h": "0.1"},
            ]
        ),
        encoding="utf-8",
    )
    command = [
        sys.executable,
        str(EXAMPLES / "engineering_campaign.py"),
        "--sources",
        str(sources),
        "--output",
        str(campaign),
        "--loss-cases",
        str(loss_cases),
    ]
    # Fixed interpreter and public recipe; all arguments are local paths.
    completed = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False)  # noqa: S603
    assert completed.returncode == 0, completed.stdout + completed.stderr
    root = campaign / "RORB"
    assert not (campaign / ".staging").exists()
    assert {path.name for path in root.iterdir() if path.is_dir()} == {
        "gis",
        "_archive",
        "Ensembles",
        "CCNear",
        "CCFar",
        "MonteCarlo",
    }
    index: dict[str, Any] = json.loads((root / "publication-index.json").read_bytes())
    assert (index["engine"], index["numerical_profile"]) == ("python-cmd", "cmd-6.44")
    assert [row["scenario_id"] for row in index["scenarios"]] == ["base", "near", "far"]
    assert all(row["result_kind"] == "deterministic_design" for row in index["scenarios"])
    assert all(row["scenario_id"] == "base" for row in index["mc_cases"])
    assert [row["case_id"] for row in index["mc_cases"]] == ["IL1_CL0p1", "IL3_CL0p2", "repeat"]
    assert len({row["population_id"] for row in index["mc_cases"]}) == 3
    assert len({row["draw_population_id"] for row in index["mc_cases"]}) == 1
    assert all(row["common_draws_across_cases"] and row["execution_complete"] for row in index["mc_cases"])
    _check_paired_campaign(root, index["mc_cases"])
    hashes = index["file_sha256"]
    assert set(hashes) == {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "publication-index.json"
    }
    assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == value for name, value in hashes.items())
    original_index = (root / "publication-index.json").read_bytes()
    # A second invocation must not overwrite or modify the completed campaign.
    collision = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False)  # noqa: S603
    assert collision.returncode != 0
    assert (root / "publication-index.json").read_bytes() == original_index
    assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == value for name, value in hashes.items())
    assert before == {path.name: path.read_bytes() for path in sources.iterdir() if path.is_file()}
    assert sentinel.read_bytes() == b"original archived result"

    relocated = campaign.rename(tmp_path / "relocated") / "RORB"

    def no_routing(*_args: object, **_kwargs: object) -> None:
        msg = "Persisted-only report invoked routing"
        raise AssertionError(msg)

    monkeypatch.setattr(_mc_extension, "iter_project_events", no_routing)
    monkeypatch.setattr(_mc_run, "run_project_events", no_routing)
    monkeypatch.setattr(arr_design_batch, "run_project_events", no_routing)
    _check_relocated_campaign(relocated, index, tmp_path)
    assert (relocated / "publication-index.json").read_bytes() == original_index
    assert all(hashlib.sha256((relocated / name).read_bytes()).hexdigest() == value for name, value in hashes.items())


def _check_paired_campaign(root: Path, cases: list[dict[str, Any]]) -> None:
    draws: list[list[tuple[object, ...]]] = []
    peaks: list[list[object]] = []
    effective: list[list[tuple[object, ...]]] = []
    event_ids: set[str] = set()
    for case in cases:
        folder = (root / case["summary"]).parent
        plan = read_sample_plan(folder / "study.plan.json")
        samples = read_sample_records(folder / "study.samples.jsonl", plan)
        draws.append(
            [
                (
                    plan.draw_sample_id(sample.stratum_id, sample.index),
                    sample.aep_fraction,
                    sample.gross_ifd_depth_mm,
                    sample.tp_event_id,
                    sample.tp_source_order,
                    sample.tp_uniform,
                    sample.event_probability_weight,
                )
                for sample in samples
            ]
        )
        events = tuple(iter_effective_events(folder / "effective.jsonl"))
        effective.append(
            [
                (event.rainfall_aep_percent, event.gross_depth_mm, event.arf_factor, event.event.storm)
                for event in events
            ]
        )
        for event in events:
            assert event.event.event_id not in event_ids
            event_ids.add(event.event.event_id)
        peaks.append(
            [
                row["sites"]
                for row in mc_execution.iter_verified_mc_results(
                    folder / "project.json", folder / "effective.jsonl", folder / "computed.jsonl"
                )
            ]
        )
    assert draws[0] == draws[1] == draws[2]
    assert effective[0] == effective[1] == effective[2]
    assert peaks[0] == peaks[2]
    assert peaks[0] != peaks[1]
    _check_identical_case_hydrographs(root, cases[0], cases[2])


def _check_identical_case_hydrographs(root: Path, first: dict[str, Any], repeat: dict[str, Any]) -> None:
    a = (root / first["summary"]).parent
    b = (root / repeat["summary"]).parent
    for left, right in zip(
        iter_effective_events(a / "effective.jsonl"), iter_effective_events(b / "effective.jsonl"), strict=True
    ):
        original = mc_execution.replay_mc_event(
            a / "project.json", a / "effective.jsonl", a / "computed.jsonl", left.sample_id, None
        )
        identical = mc_execution.replay_mc_event(
            b / "project.json", b / "effective.jsonl", b / "computed.jsonl", right.sample_id, None
        )
        assert original.succeeded
        assert identical.succeeded
        assert original.outcomes[0].hydrographs == identical.outcomes[0].hydrographs
        assert original.outcomes[0].physical_time_hours == identical.outcomes[0].physical_time_hours


def _check_relocated_campaign(root: Path, index: dict[str, Any], tmp_path: Path) -> None:
    for scenario in index["scenarios"]:
        folder = (root / scenario["summary"]).parent
        summary = read_deterministic_results(folder / "design.effective.json", folder / "design.json")
        assert json.loads(summary.to_json()) == json.loads((root / scenario["summary"]).read_bytes())
    for case in index["mc_cases"]:
        folder = (root / case["summary"]).parent
        events = tuple(iter_effective_events(folder / "effective.jsonl"))
        assert len(events) == 6
        assert all(event.storm_initial_loss_mm == Decimal(case["fixed_storm_il_mm"]) for event in events)
        assert all(
            event.event.losses is not None
            and Decimal(cast("str", event.event.losses["initial_loss_mm"])) == Decimal(case["fixed_storm_il_mm"])
            and Decimal(cast("str", event.event.losses["continuing"])) == Decimal(case["continuing_loss_mm_per_hour"])
            for event in events
        )
        report = write_mc_frequency(
            folder / "project.json",
            folder / "effective.jsonl",
            folder / "computed.jsonl",
            tmp_path / case["case_id"],
            target_aeps=(0.01, 0.02),
            read_rows=mc_execution.iter_verified_mc_results,
        )
        assert not report.point_results_complete
        old = json.loads((root / case["summary"]).read_bytes())
        new = json.loads(report.paths[0].read_bytes())
        for name in ("source_effective_request", "source_ledger"):
            assert old.pop(name) != new.pop(name)
        assert old == new
        scope = new["frequency_scopes"][0]
        assert scope["coverage"]["valid_mass"] == pytest.approx(0.01)
        assert scope["coverage"]["tails"]["lower_rainfall_mass"] == pytest.approx(0.98)
        assert scope["coverage"]["tails"]["upper_rainfall_mass"] == pytest.approx(0.01)
        assert all(target["peak_m3_s"] is None and target["status"] == "incomplete" for target in scope["targets"])
        representative = json.loads((root / case["representatives"]).read_bytes())
        assert representative["annual_flood_quantile"] is False
        assert representative["adopted_sample_id"] in {event.sample_id for event in events}
    with (root / "MonteCarlo" / "case-summary.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6
    assert [row["case_id"] for row in rows] == ["IL1_CL0p1"] * 2 + ["IL3_CL0p2"] * 2 + ["repeat"] * 2
    assert {row["aep_percent"] for row in rows} == {"1.0", "2.0"}
    assert all(row["quantile_status"] == "incomplete" and row["peak_m3_s"] == "" for row in rows)
    assert all(row["sampling_status"] == "not_assessed" for row in rows)


def test_public_engineering_campaign_retains_failed_stage_without_publication(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    copytree(EXAMPLES, sources)
    invalid = sources / "synthetic-run.json"
    invalid.write_bytes(b"not a model")
    campaign = tmp_path / "campaign"
    # Fixed interpreter and synthetic invalid source; arguments are local paths.
    completed = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(EXAMPLES / "engineering_campaign.py"),
            "--sources",
            str(sources),
            "--output",
            str(campaign),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode != 0
    assert (campaign / ".staging").is_dir()
    assert not (campaign / "RORB").exists()
    assert invalid.read_bytes() == b"not a model"


def _extended_rainfall_spec(root: Path) -> tuple[Path, dict[str, Any], Path, Path]:
    project, config, ifd, patterns = _fixture(root)
    ifd.write_bytes(
        b"All Design Rainfall Depth (mm)\nDuration,Duration in min,4EY,50%,1%,1 in 2000\n1 hour,60,3,6,12,40\n"
    )
    patterns.write_bytes(
        b"EventID,Duration,TimeStep,Region,AEP,Increments\n"
        b"0001,60,30,SyntheticPoint,rare,10,90\n"
        b"0002,60,30,SyntheticPoint,intermediate,40,60\n"
        b"0003,60,30,SyntheticPoint,frequent,60,40\n"
    )
    spec: dict[str, Any] = json.loads(config.read_bytes())
    spec["policy"] = {
        "id": EXTENDED_MC_ARF_POLICY.rsplit("/", 1)[0],
        "version": "1",
        "status": "provisional",
    }
    spec["arf_policy"] = EXTENDED_MC_ARF_POLICY
    spec["sources"]["ifd"] = hashlib.sha256(ifd.read_bytes()).hexdigest()
    spec["sources"]["temporal_patterns"] = hashlib.sha256(patterns.read_bytes()).hexdigest()
    spec["ifd"] = ifd_from_bom(read_bom_ifd_csv(ifd), 60, extended_probabilities=True)
    spec["strata"] = [
        {"id": "rare-tail", "aep_lower": "0.0005", "aep_upper": "0.01", "probability_mass": "0.0095", "count": 1},
        {"id": "interior", "aep_lower": "0.01", "aep_upper": "0.5", "probability_mass": "0.49", "count": 1},
        {"id": "frequent-tail", "aep_lower": "0.5", "aep_upper": "0.98", "probability_mass": "0.48", "count": 1},
    ]
    spec["tp_bins"] = [
        {
            "id": band,
            "aep_lower": lower,
            "aep_upper": upper,
            "choices": [{"event_id": f"{order:04}", "source_order": order, "probability": "1"}],
        }
        for order, (band, lower, upper) in enumerate(
            (("rare", "0.0005", "0.032"), ("intermediate", "0.032", "0.144"), ("frequent", "0.144", "0.98")),
            start=1,
        )
    ]
    return project, spec, ifd, patterns


@pytest.mark.parametrize("engine", ["python-cmd", "python"])
def test_extended_rainfall_policy_routes_rare_and_frequent_events(tmp_path: Path, engine: str) -> None:
    project, spec, ifd, patterns = _extended_rainfall_spec(tmp_path)
    plan = SamplePlan.create(spec)
    plan_path, samples_path = write_sample_plan(tmp_path / "wide", plan)
    request = tmp_path / "wide-effective.jsonl"
    ledger = tmp_path / "wide-computed.jsonl"
    selection = EngineSelection.for_engine(engine)
    region = "South-West Western Australia"
    prepare_saved_sample_plan(
        project,
        plan_path,
        samples_path,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region=region,
        dry_tail_min=120,
        selection=selection,
    )
    header, _ = validate_effective_request(request)
    assert header.policy_id == EXTENDED_MC_ARF_POLICY
    assert header.populations[0].rare_unmodelled_mass == Decimal("0.0005")
    assert header.populations[0].frequent_unmodelled_mass == Decimal("0.02")
    assert header.populations[0].modelled_mass == Decimal("0.9795")
    events = tuple(iter_effective_events(request))
    assert len(events) == 3
    assert 0 < events[0].rainfall_aep_percent < 1
    assert 50 < events[-1].rainfall_aep_percent < 98
    assert events[-1].tp_aep_band == "frequent"
    assert all(event.extended_arf for event in events)
    for event in events:
        with localcontext(MC_ARR_DECIMAL_CONTEXT):
            expected = calculate_arr2019_arf(
                catchment_area_km2=Decimal(2),
                duration_min=60,
                aep_percent=min(event.rainfall_aep_percent, Decimal(50)),
                coefficients=published_coefficients(region),
                allow_rare_aep_extension=True,
            ).factor
        assert float(event.arf_factor) == pytest.approx(float(expected))
        assert event.to_dict()["arf_policy"] == EXTENDED_MC_ARF_POLICY
        assert event.preburst_depth_mm == 0
    assert execute_mc_request(project, request, ledger, selection=selection).complete
    assert execute_mc_request(project, request, ledger, selection=selection, resume=True).complete
    rows = tuple(mc_execution.iter_verified_mc_results(project, request, ledger, selection=selection))
    assert len(rows) == 3
    result = write_mc_frequency(
        project,
        request,
        ledger,
        tmp_path / "wide-frequency",
        target_aeps=(0.01, 0.20, 0.50),
        selection=selection,
        read_rows=mc_execution.iter_verified_mc_results,
    )
    assert not result.point_results_complete


def test_extended_rainfall_requires_explicit_policy_and_eligible_tail_patterns(tmp_path: Path) -> None:
    project, spec, ifd, patterns = _extended_rainfall_spec(tmp_path)
    spec["tp_bins"][-1]["id"] = "wrong"
    with pytest.raises(SamplePlanError, match="frequent TP bin"):
        SamplePlan.create(spec)
    spec["tp_bins"][-1]["id"] = "frequent"
    spec["policy"] = {"id": "monte-carlo-statistics", "version": "1", "status": "provisional"}
    with pytest.raises(SamplePlanError, match="matching distinct"):
        SamplePlan.create(spec)
    spec["arf_policy"] = "catchment-wide-once-after-sampling-by-event-owner"
    plan_path, samples_path = write_sample_plan(tmp_path / "wide-no-arf", SamplePlan.create(spec))
    request = tmp_path / "refused.jsonl"
    with pytest.raises(MCInputError, match="explicit extended ARF"):
        prepare_saved_sample_plan(
            project,
            plan_path,
            samples_path,
            request,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region="South-West Western Australia",
            dry_tail_min=120,
        )
    assert not request.exists()


def test_cmd_division_arf_native_cell_and_engine_selection(tmp_path: Path) -> None:
    region = "South-West Western Australia"
    arf = PreparedARR2019ARF(Decimal(158), 1440, published_coefficients(region), MC_ARR_DECIMAL_CONTEXT)
    boundary = Decimal("98.16843611112658")
    factor = arf.calculate(boundary, division_boundary=True, allow_rare_aep_extension=True).factor
    assert float(factor) == pytest.approx(0.95511623, abs=1e-8)
    assert [(factor * depth).quantize(Decimal(".1")) for depth in (Decimal(100), Decimal("100.1"))] == [
        Decimal("95.5"),
        Decimal("95.6"),
    ]
    assert (factor * Decimal("37.2")).quantize(Decimal(".01")) == Decimal("35.53")
    project, spec, ifd, patterns = _extended_rainfall_spec(tmp_path)
    spec["policy"]["id"] = CMD_DIVISION_ARF_POLICY.rsplit("/", 1)[0]
    spec["arf_policy"] = CMD_DIVISION_ARF_POLICY
    # Include a non-collinear interior source anchor to distinguish division interpolation.
    ifd.write_bytes(ifd.read_bytes().replace(b"4EY,50%", b"4EY,63.2%,50%").replace(b"60,3,6", b"60,3,3.1,6"))
    spec["sources"]["ifd"] = hashlib.sha256(ifd.read_bytes()).hexdigest()
    spec["ifd"] = ifd_from_bom(read_bom_ifd_csv(ifd), 60, extended_probabilities=True)
    spec["strata"][-1]["count"] = 3
    plan_path, samples_path = write_sample_plan(tmp_path / "division", SamplePlan.create(spec))
    request = tmp_path / "request.jsonl"

    def prepare(engine: str, output: Path = request) -> None:
        prepare_saved_sample_plan(
            project,
            plan_path,
            samples_path,
            output,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region=region,
            dry_tail_min=120,
            selection=EngineSelection.for_engine(engine),
        )

    with pytest.raises(MCInputError, match="requires a CMD engine"):
        prepare("python")
    prepare("python-cmd")
    native_request = tmp_path / "native-request.jsonl"
    prepare("rorb-cmd", native_request)
    assert native_request.read_bytes() == request.read_bytes()
    with pytest.raises(MCRunError, match="requires a native configuration"):
        execute_mc_request(
            project, native_request, tmp_path / "native-ledger.jsonl", selection=EngineSelection.for_engine("rorb-cmd")
        )
    assert validate_effective_request(request)[0].policy_id == CMD_DIVISION_ARF_POLICY
    events = list(iter_effective_events(request))[-3:]
    assert {e.division_aep_percent for e in events} == {Decimal(98)}
    assert len({e.rainfall_aep_percent for e in events}) == 3
    assert len({e.arf_factor for e in events}) == 1
    plan = SamplePlan.create(spec)
    depth_at_98 = float(interpolate_ifd_depth(plan, Decimal("0.98")))
    normal = NormalDist()
    for event in events:
        p = event.rainfall_aep_percent / 100
        fraction = normal.inv_cdf(1 - float(p)) / normal.inv_cdf(0.02)
        assert float(event.gross_depth_mm) == pytest.approx(6 + fraction * (depth_at_98 - 6))
        assert event.gross_depth_mm != interpolate_ifd_depth(plan, p)
    assert execute_mc_request(
        project, request, tmp_path / "ledger.jsonl", selection=EngineSelection.for_engine("python-cmd")
    ).complete

    lines = request.read_bytes().splitlines()
    last = json.loads(lines[-1])
    last["division_aep_percent"] = "99"
    lines[-1] = json.dumps(last).encode()
    request.write_bytes(b"\n".join(lines) + b"\n")
    with pytest.raises(MCInputError, match="differs from the declared allocation"):
        validate_effective_request(request)


def test_cmd_division_saved_draws_route_written_native_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedded, spec, ifd, patterns = _extended_rainfall_spec(tmp_path)
    model = load_project(embedded).run
    sources: list[SourceFile] = []
    for name, data in zip(("model.par", "model.catg", "model.stm"), canonical_run_bytes(model), strict=True):
        (tmp_path / name).write_bytes(data)
        sources.append(SourceFile(name, hashlib.sha256(data).hexdigest()))
    project = tmp_path / "native.json"
    selected = EngineSelection.for_engine("rorb-cmd")
    write_project(project, Project("native_mc", "legacy-rorb", LegacyRunFiles(*sources), engine=selected))
    spec["policy"]["id"] = CMD_DIVISION_ARF_POLICY.rsplit("/", 1)[0]
    spec["arf_policy"] = CMD_DIVISION_ARF_POLICY
    plan, samples = write_sample_plan(tmp_path / "division", SamplePlan.create(spec))
    request = tmp_path / "effective.jsonl"
    prepare_saved_sample_plan(
        project,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    draws = list(iter_effective_events(request))
    captured: list[tuple[Decimal, ...]] = []

    def observe(
        loaded: LoadedProject, config: native_cmd.NativeConfiguration, _path: Path
    ) -> native_cmd.NativeObservation:
        captured.append(loaded.run.storm.depths_mm)
        return native_cmd.NativeObservation(
            (EngineHydrograph("print_1", "Print A", (1.2,), "Hyd001"),),
            ("0.5",),
            ("1",),
            ("0.5",),
            config.executable_sha256,
            "6.44",
            "0" * 64,
            "synthetic-capture",
        )

    monkeypatch.setattr(native_cmd, "run_native_cmd", observe)
    config = native_cmd.NativeConfiguration(
        ifd,
        hashlib.sha256(ifd.read_bytes()).hexdigest(),
        "6.44",
        "synthetic banner",
        "cmd-6.44",
        tmp_path / "captures",
        (("print_1", "Hyd001"),),
    )
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger, native_config=config).complete
    assert len(captured) == len(draws)
    for depths, draw in zip(captured, draws, strict=True):
        assert draw.event.storm is not None
        assert depths == tuple(map(Decimal, cast("list[str]", draw.event.storm["depths_mm"])))
    rows = list(mc_execution.iter_verified_mc_results(project, request, ledger, native_config=config))
    for row in rows:
        evidence = cast("dict[str, str]", row["native_evidence"])
        assert hashlib.sha256(Path(evidence["package_manifest"]).read_bytes()).hexdigest() == evidence["package_sha256"]
    assert execute_mc_request(project, request, ledger, native_config=config, resume=True).complete
    assert len(captured) == len(draws)
    assert mc_execution.replay_mc_event(
        project, request, ledger, draws[-1].sample_id, None, native_config=config
    ).succeeded
    assert captured[-1] == captured[-2]
    with pytest.raises(MCRunError, match="different plan/policy/source/engine"):
        execute_mc_request(
            project, request, ledger, native_config=replace(config, observed_banner="changed"), resume=True
        )


@pytest.mark.parametrize(("engine", "workers"), [("python-cmd", 2), ("python", 1)])
def test_simulate_matches_saved_workflow_without_intermediate_files(
    tmp_path: Path, engine: str, workers: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    selection = EngineSelection.for_engine(engine)
    initial = set(tmp_path.iterdir())
    targets = (0.01, 0.02)
    computed: list[dict[str, object]] = []
    frequency = mc_execution.frequency_from_rows

    def capture(
        header: MCRequestHeader,
        sites: tuple[str, ...],
        rows: Iterator[dict[str, object]],
        aeps: tuple[float, ...],
        *,
        native_metadata: NativeFrequencyMetadata | None = None,
        selection: EngineSelection | None = None,
    ) -> tuple[dict[str, object], str, bool]:
        computed.extend(rows)
        return frequency(header, sites, iter(computed), aeps, native_metadata=native_metadata, selection=selection)

    monkeypatch.setattr(_mc_run, "frequency_from_rows", capture)
    direct = mc_execution.simulate_mc(
        project,
        spec,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        target_aeps=targets,
        selection=selection,
        workers=workers,
        chunk_size=1,
    )
    assert set(tmp_path.iterdir()) == initial
    assert cast("dict[str, object]", direct["preparation"])["schema_version"] == (5 if engine == "python" else 3)
    monkeypatch.setattr(_mc_run, "frequency_from_rows", frequency)
    assert direct["status_counts"] == {"computed_unvalidated": 2}
    plan, samples = mc_execution.create_saved_sample_plan(spec, tmp_path / "saved")
    request = tmp_path / "effective.jsonl"
    prepare_saved_sample_plan(
        project,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        selection=selection,
    )
    ledger = tmp_path / "ledger.jsonl"
    assert execute_mc_request(project, request, ledger, selection=selection).complete
    saved_rows = list(mc_execution.iter_verified_mc_results(project, request, ledger, selection=selection))
    for actual, saved in zip(computed, saved_rows, strict=True):
        assert all(actual[key] == saved[key] for key in ("sample_id", "effective_event_sha256", "sites", "status"))
    write_mc_frequency(
        project,
        request,
        ledger,
        tmp_path / "saved-frequency",
        target_aeps=targets,
        selection=selection,
        read_rows=mc_execution.iter_verified_mc_results,
    )
    expected = json.loads((tmp_path / "saved-frequency.json").read_bytes())
    assert direct["frequency_scopes"] == expected["frequency_scopes"]
    retained = tmp_path / "debug.jsonl"
    repeated = mc_execution.simulate_mc(
        project,
        spec,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        target_aeps=targets,
        selection=selection,
        retain_request=retained,
        chunk_size=1,
    )
    assert repeated == direct
    assert retained.read_bytes() == request.read_bytes()
    with pytest.raises(FileExistsError):
        mc_execution.simulate_mc(
            project,
            spec,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region="South-West Western Australia",
            target_aeps=targets,
            selection=selection,
            retain_request=retained,
        )
    assert retained.read_bytes() == request.read_bytes()


def test_streamed_storm_writer_overlaps_routing_and_propagates_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    routed = Event()
    original = mc_execution.write_effective_request
    event_for_routing = EffectiveMCEvent.project_event

    def blocked_write(path: Path, header: MCRequestHeader, records: Iterable[EffectiveMCEvent]) -> None:
        assert routed.wait(5), "routing waited for the optional writer"
        original(path, header, records)

    def observe_route(event: EffectiveMCEvent) -> ProjectEvent | PreparedProjectEvent:
        routed.set()
        return event_for_routing(event)

    monkeypatch.setattr(_mc_run, "write_effective_request", blocked_write)
    monkeypatch.setattr(EffectiveMCEvent, "project_event", observe_route)
    retained = tmp_path / "debug.jsonl"

    def run() -> None:
        mc_execution.simulate_mc(
            project,
            spec,
            ifd_path=ifd,
            patterns_path=patterns,
            arf_region="South-West Western Australia",
            target_aeps=(0.02,),
            retain_request=retained,
            chunk_size=64,
        )

    run()
    assert retained.is_file()

    def failed_write(*_args: object, **_kwargs: object) -> None:
        message = "injected writer failure"
        raise OSError(message)

    monkeypatch.setattr(_mc_run, "write_effective_request", failed_write)
    with pytest.raises(OSError, match="injected writer failure"):
        run()


def test_paired_plan_cli_and_saved_worker_resume(tmp_path: Path) -> None:
    project, config, ifd, patterns = _fixture(tmp_path)
    cases = tmp_path / "cases.json"
    cases.write_text(
        json.dumps(
            [
                {"case_id": "first", "initial_loss_mm": "1", "continuing_loss_mm_h": "0.1"},
                {"case_id": "second", "initial_loss_mm": "3", "continuing_loss_mm_h": "0.1"},
            ]
        ),
        encoding="utf-8",
    )
    directory = tmp_path / "plans"
    assert main(["plan", str(config), str(directory), "--loss-cases", str(cases)]) == 0
    index: list[dict[str, str]] = json.loads((directory / "index.json").read_text(encoding="utf-8"))
    assert [row["case_id"] for row in index] == ["first", "second"]
    assert index[0]["draw_population_id"] == index[1]["draw_population_id"]
    assert index[0]["population_id"] != index[1]["population_id"]
    assert main(["plan", str(config), str(directory), "--loss-cases", str(cases)]) == 2
    _check_reordered_case_plans(config, cases, directory, index, tmp_path)
    request = tmp_path / "effective.jsonl"
    plan = directory / index[0]["plan"]
    samples = directory / index[0]["samples"]
    prepare_saved_sample_plan(
        project,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    reordered_request = tmp_path / "reordered-effective.jsonl"
    prepare_saved_sample_plan(
        project,
        tmp_path / "reordered" / plan.name,
        tmp_path / "reordered" / samples.name,
        reordered_request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    assert reordered_request.read_bytes() == request.read_bytes()
    serial, parallel = tmp_path / "serial.jsonl", tmp_path / "parallel.jsonl"
    assert execute_mc_request(project, request, serial, workers=1, chunk_size=1).complete
    assert execute_mc_request(project, reordered_request, parallel, workers=2, chunk_size=2).complete
    assert parallel.read_bytes() == serial.read_bytes()
    lines = serial.read_bytes().splitlines(keepends=True)
    parallel.write_bytes(b"".join(lines[:2]))
    partial = write_mc_frequency(
        project,
        request,
        parallel,
        tmp_path / "partial",
        target_aeps=(0.01,),
        read_rows=mc_execution.iter_verified_mc_results,
    )
    assert not partial.point_results_complete
    report = json.loads(partial.paths[0].read_bytes())
    assert report["frequency_scopes"][0]["coverage"]["missing_mass"] == pytest.approx(0.005)
    assert execute_mc_request(project, request, parallel, resume=True, workers=2, chunk_size=1).complete
    assert parallel.read_bytes() == serial.read_bytes()
    sample_id = next(iter_effective_events(request)).sample_id
    assert mc_execution.replay_mc_event(project, request, parallel, sample_id, None).succeeded


def _check_reordered_case_plans(
    config: Path, cases: Path, directory: Path, index: list[dict[str, str]], root: Path
) -> None:
    records: list[dict[str, str]] = json.loads(cases.read_text(encoding="utf-8"))
    records = [records[1], {"case_id": "added", "initial_loss_mm": "20", "continuing_loss_mm_h": "2.5"}, records[0]]
    cases.write_text(json.dumps(records), encoding="utf-8")
    reordered = root / "reordered"
    assert main(["plan", str(config), str(reordered), "--loss-cases", str(cases)]) == 0
    second_index: list[dict[str, str]] = json.loads((reordered / "index.json").read_bytes())
    assert [row["case_id"] for row in second_index] == ["second", "added", "first"]
    assert [second_index[2], second_index[0]] == index
    for row in index:
        for key in ("plan", "samples"):
            assert (directory / row[key]).read_bytes() == (reordered / row[key]).read_bytes()


def test_compiled_batch_routes_identical_generated_mc_schema5_events(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, spec, ifd, patterns = _fixture(tmp_path)
    selection = EngineSelection.for_engine("python")
    plan, samples = mc_execution.create_saved_sample_plan(spec, tmp_path / "saved")
    request = tmp_path / "effective.jsonl"
    prepare_saved_sample_plan(
        project,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        selection=selection,
    )
    request_bytes = request.read_bytes()
    events = tuple(record.project_event() for record in iter_effective_events(request))
    assert all(isinstance(event, PreparedProjectEvent) for event in events)
    reference = run_project_events(project, events, selection=selection)
    candidate = run_project_events(project, events, selection=selection, reach_implementation="numba")
    assert reference.succeeded
    assert candidate.succeeded
    assert len(candidate.outcomes) == len(events) == 2
    for expected, actual in zip(reference.outcomes, candidate.outcomes, strict=True):
        assert actual.event_id == expected.event_id
        assert actual.model_sha256 == expected.model_sha256
        assert actual.physical_time_hours == expected.physical_time_hours
        assert actual.hydrographs == expected.hydrographs
        assert actual.python_diagnostics == expected.python_diagnostics
        assert actual.effective_inputs["reach_implementation"] == "numba"
    assert request.read_bytes() == request_bytes


def _engineering_mc_fixture(root: Path) -> tuple[Path, Path, Path, Path, Path, Path, Path]:
    project, spec, ifd, patterns = _fixture(root)
    loaded = load_project(project)
    catchment = replace(
        loaded.run.catchment,
        controls=(
            *loaded.run.catchment.controls,
            ControlStep(5, reach_id="reach_2"),
            ControlStep(7, print_id="print_2"),
        ),
        reaches=(*loaded.run.catchment.reaches, Reach("reach_2", Decimal(2))),
        print_locations=(*loaded.run.catchment.print_locations, PrintLocation("print_2")),
    )
    model = replace(
        loaded.run,
        catchment=catchment,
        parameters=replace(
            loaded.run.parameters, routing=(replace(loaded.run.parameters.routing[0], m=Decimal("0.8")),)
        ),
    )
    selected_project = root / "engineering-project.json"
    write_project(
        selected_project,
        replace(loaded.project, model_source=EmbeddedRun(model), engine=EngineSelection.for_engine("python")),
    )
    config = json.loads(spec.read_text(encoding="utf-8"))
    config["fixed_parameters"][1]["value"] = "0.8"
    spec.write_text(json.dumps(config), encoding="utf-8")
    plan, samples = mc_execution.create_saved_sample_plan(spec, root / "engineering-plan")
    request = root / "engineering-request.jsonl"
    header = prepare_saved_sample_plan(
        selected_project,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    assert header.schema_version == 5
    return selected_project, spec, ifd, patterns, plan, samples, request


def test_engineering_mc_compiled_ledger_replay_and_process_order(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, _, _, _, _, _, request = _engineering_mc_fixture(tmp_path)
    request_bytes = request.read_bytes()
    reference, serial, parallel = (tmp_path / name for name in ("reference.jsonl", "serial.jsonl", "parallel.jsonl"))
    assert execute_mc_request(project, request, reference).complete
    assert execute_mc_request(project, request, serial, reach_implementation="numba").complete
    assert execute_mc_request(
        project, request, parallel, workers=2, chunk_size=1, reach_implementation="numba"
    ).complete
    assert parallel.read_bytes() == serial.read_bytes()
    original = serial.read_bytes()
    header = json.loads(original.splitlines()[0])
    reference_header = json.loads(reference.read_bytes().splitlines()[0])
    runtime = mc_execution.mc_reach_runtime_identity("numba")
    assert header == {**reference_header, "reach_runtime": runtime}
    assert header["schema_version"] == mc_execution.ENGINEERING_LEDGER_VERSION == 4
    assert runtime["reach_implementation"] == "numba"
    assert set(runtime) == {
        "reach_implementation",
        "reach_numba_version",
        "reach_numpy_version",
        "reach_llvmlite_version",
        "python",
        "platform",
        "machine",
    }
    assert "unavailable" not in runtime.values()
    expected = list(mc_execution.iter_verified_mc_results(project, request, reference))
    actual = list(mc_execution.iter_verified_mc_results(project, request, serial, reach_implementation="numba"))
    assert len(actual) == len(expected) == 2
    for left, right in zip(expected, actual, strict=True):
        # The chain binds each header; all other fields, including site peaks/times,
        # effective event/model IDs, weights and ordered original TP are invariant.
        assert {k: v for k, v in left.items() if k not in ("record_sha256", "previous_record_sha256")} == {
            k: v for k, v in right.items() if k not in ("record_sha256", "previous_record_sha256")
        }
        assert right["requested_print_ids"] == ["print_1", "print_2"]
        sample_id = cast("str", right["sample_id"])
        ref = mc_execution.replay_mc_event(project, request, reference, sample_id, None).outcomes[0]
        compiled = mc_execution.replay_mc_event(
            project, request, serial, sample_id, None, reach_implementation="numba"
        ).outcomes[0]
        assert compiled.hydrographs == ref.hydrographs
        assert compiled.physical_time_hours == ref.physical_time_hours
        assert compiled.python_diagnostics == ref.python_diagnostics
        assert compiled.effective_inputs["reach_implementation"] == "numba"
    parallel.write_bytes(b"".join(original.splitlines(keepends=True)[:2]))
    assert execute_mc_request(
        project, request, parallel, workers=2, chunk_size=1, resume=True, reach_implementation="numba"
    ).complete
    assert parallel.read_bytes() == original
    assert main(["inspect", str(project), str(request), str(serial), "--reach-implementation", "numba"]) == 0
    assert main(["inspect", str(project), str(request), str(serial)]) == 2
    # The authored stratum covers only 0.01 probability mass, so the existing
    # annual frequency CLI conservatively reports incompleteness for both.
    for ledger, name, extra in (
        (reference, "ref-frequency", []),
        (serial, "frequency", ["--reach-implementation", "numba"]),
    ):
        assert (
            main(["frequency", str(project), str(request), str(ledger), str(tmp_path / name), "--aep", "0.01", *extra])
            == 2
        )
    ref_frequency = json.loads((tmp_path / "ref-frequency.json").read_bytes())
    numba_frequency = json.loads((tmp_path / "frequency.json").read_bytes())
    assert ref_frequency["frequency_scopes"] == numba_frequency["frequency_scopes"]
    assert request.read_bytes() == request_bytes


def test_engineering_mc_compiled_runtime_refusals(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numba")
    project, _, _, _, _, _, request = _engineering_mc_fixture(tmp_path)
    ledger = tmp_path / "compiled.jsonl"
    assert execute_mc_request(project, request, ledger, reach_implementation="numba").complete
    original = ledger.read_bytes()
    with pytest.raises(MCRunError, match="different"):
        execute_mc_request(project, request, ledger, resume=True)
    with pytest.raises(MCRunError, match="different"):
        tuple(mc_execution.iter_verified_mc_results(project, request, ledger))
    sample_id = next(iter_effective_events(request)).sample_id
    with pytest.raises(MCRunError, match="different"):
        mc_execution.replay_mc_event(project, request, ledger, sample_id, None)
    with pytest.raises(MCRunError, match="requires process workers"):
        execute_mc_request(
            project, request, tmp_path / "thread.jsonl", reach_implementation="numba", worker_mode="thread"
        )
    for selection in (
        EngineSelection.for_engine("python-cmd"),
        EngineSelection.for_engine("rorb-cmd"),
        EngineSelection.for_engine("python", "conservative-theta-64-v1"),
    ):
        with pytest.raises(MCRunError, match="requires python/engineering-v1"):
            execute_mc_request(
                project, request, tmp_path / "wrong.jsonl", selection=selection, reach_implementation="numba"
            )
    assert not (tmp_path / "wrong.jsonl").exists()
    assert not (tmp_path / "thread.jsonl").exists()
    runtime = mc_execution.mc_reach_runtime_identity("numba")

    def changed(_impl: object) -> dict[str, str]:
        return {**runtime, "reach_numba_version": "changed"}

    def missing(_impl: object) -> dict[str, str]:
        return {**runtime, "reach_numba_version": "unavailable"}

    with monkeypatch.context() as patch:
        patch.setattr(
            "pyrorb._mc_ledger.reach_implementation_identity",
            changed,
        )
        with pytest.raises(MCRunError, match="different"):
            execute_mc_request(project, request, ledger, resume=True, reach_implementation="numba")
    with monkeypatch.context() as patch:
        patch.setattr(
            "pyrorb._mc_ledger.reach_implementation_identity",
            missing,
        )
        with pytest.raises(MCRunError, match="requires installed"):
            execute_mc_request(project, request, tmp_path / "absent.jsonl", reach_implementation="numba")
    assert not (tmp_path / "absent.jsonl").exists()
    assert ledger.read_bytes() == original


def test_engineering_mc_compiled_simulate_extend_and_representative(tmp_path: Path) -> None:
    pytest.importorskip("numba")
    project, spec, ifd, patterns, plan, samples, request = _engineering_mc_fixture(tmp_path)
    retained = tmp_path / "retained.jsonl"
    actual = mc_execution.simulate_mc(
        project,
        spec,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        target_aeps=(0.01,),
        reach_implementation="numba",
        retain_request=retained,
        workers=2,
        chunk_size=1,
    )
    expected = mc_execution.simulate_mc(
        project,
        spec,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
        target_aeps=(0.01,),
    )
    assert actual == {**expected, "reach_runtime": mc_execution.mc_reach_runtime_identity("numba")}
    assert retained.read_bytes() == request.read_bytes()
    ledger = tmp_path / "compiled.jsonl"
    assert main(["run", str(project), str(request), str(ledger), "--reach-implementation", "numba"]) == 0
    report = write_mc_representative(
        project,
        plan,
        samples,
        request,
        ledger,
        tmp_path / "representative",
        site_id="print_1",
        adopt="upper",
        reach_implementation="numba",
    )
    assert report.paths
    new_plan, new_samples = write_sample_plan(tmp_path / "extended", read_sample_plan(plan).extend({"h1": 4}))
    new_request = tmp_path / "new-request.jsonl"
    prepare_saved_sample_plan(
        project,
        new_plan,
        new_samples,
        new_request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    new_ledger, fresh = tmp_path / "extended.jsonl", tmp_path / "fresh.jsonl"
    with pytest.raises(MCRunError, match="different"):
        extend_mc_execution(project, request, ledger, new_request, new_ledger)
    assert extend_mc_execution(
        project, request, ledger, new_request, new_ledger, reach_implementation="numba", checkpoint_batch_size=2
    ).complete
    assert execute_mc_request(project, new_request, fresh, reach_implementation="numba").complete
    assert new_ledger.read_bytes() == fresh.read_bytes()


def test_engineering_mc_compiled_failure_is_not_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numba")
    project, _, _, _, _, _, request = _engineering_mc_fixture(tmp_path)

    def disabled(_impl: object) -> Never:
        message = "injected disabled JIT"
        raise ReachImplementationUnavailableError(message)

    with monkeypatch.context() as patch:
        patch.setattr("pyrorb._mc_ledger.validate_reach_implementation", disabled)
        with pytest.raises(MCRunError, match="runtime is unavailable"):
            execute_mc_request(project, request, tmp_path / "disabled.jsonl", reach_implementation="numba")
    assert not (tmp_path / "disabled.jsonl").exists()

    def fail(*_args: object, **_kwargs: object) -> Never:
        message = "injected compiled numerical failure"
        raise RoutingNumericalError(message)

    with monkeypatch.context() as patch:
        # Ordinary compiled networks now use the binary64 array adapter.
        patch.setattr("pyrorb._engineering_compiled.route_array", fail)
        ledger = tmp_path / "failed.jsonl"
        result = execute_mc_request(project, request, ledger, reach_implementation="numba")
        assert not result.complete
        assert result.status_counts == {"numerical_error": 2}
        rows = list(mc_execution.iter_verified_mc_results(project, request, ledger, reach_implementation="numba"))
        assert len(rows) == 2
        assert all(row["sites"] == [] and row["status"] == "numerical_error" for row in rows)
        assert [row["sample_id"] for row in rows] == [item.sample_id for item in iter_effective_events(request)]
        with pytest.raises(MCRunError, match="successfully checkpointed"):
            mc_execution.replay_mc_event(
                project, request, ledger, cast("str", rows[0]["sample_id"]), None, reach_implementation="numba"
            )


def test_generated_transfer_mc_binding_and_replay(tmp_path: Path) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    loaded = load_project(project)
    run = loaded.run
    first, last = run.catchment.controls
    inlet = PrescribedHydrograph("Fixed inlet", 1, tuple(map(Decimal, ("0", "3", "1", "0"))))
    model = replace(
        run,
        storm=replace(run.storm, prescribed_hydrographs=(inlet,)),
        catchment=replace(run.catchment, controls=(first, ControlStep(19, channel_io_type=1), last)),
    )
    source = tmp_path / "inlet.json"
    selection = EngineSelection.for_engine("python")
    write_project(source, replace(loaded.project, model_source=EmbeddedRun(model), engine=selection))
    plan, samples = mc_execution.create_saved_sample_plan(spec, tmp_path / "saved-transfer")
    request = tmp_path / "effective-transfer.jsonl"
    prepare_saved_sample_plan(
        source,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    snapshot = request.read_bytes()
    events = tuple(iter_effective_events(request))
    event = events[0].project_event()
    assert isinstance(event, PreparedProjectEvent)
    serial, parallel = tmp_path / "serial.jsonl", tmp_path / "parallel.jsonl"
    assert execute_mc_request(source, request, serial).complete
    assert execute_mc_request(source, request, parallel, workers=2, chunk_size=1).complete
    assert serial.read_bytes() == parallel.read_bytes()
    replay = mc_execution.replay_mc_event(source, request, serial, events[0].sample_id, None).outcomes[0]
    assert replay.model_sha256 == event.effective_model_sha256
    assert request.read_bytes() == snapshot
    cohort = (
        event,
        replace(event, event_id="wrong-clock", timestep_min=15),
        replace(event, event_id="truncated", calculation_increments=3),
        replace(event, event_id="wrong-model", source_model_sha256="0" * 64),
        replace(event, event_id="repeat"),
    )
    batch = prepare_project_events(source, allow_generated_transfer_batch=True)
    outcomes = tuple(batch.iter_events(cohort))
    binding = batch.transfer_source
    assert binding is not None
    assert next(batch.iter_events((event,))).hydrographs == replay.hydrographs
    assert batch.transfer_source is binding
    assert [outcome.status for outcome in outcomes] == [
        "computed_unvalidated",
        "invalid_input",
        "invalid_input",
        "invalid_input",
        "computed_unvalidated",
    ]
    assert [outcome.diagnostics[0].code for outcome in outcomes[1:4]] == [
        "prescribed_transfer_grid",
        "prescribed_transfer_grid",
        "prepared_source",
    ]
    assert replay.hydrographs == outcomes[0].hydrographs == outcomes[-1].hydrographs
    assert replay.diagnostic_flows == outcomes[0].diagnostic_flows == outcomes[-1].diagnostic_flows
    assert any(flow.flow_m3_s == (0, 0, 3, 1, 0, 0, 0) for flow in replay.diagnostic_flows)

    for profile in (CONSERVATIVE_THETA_PROFILE, CONSERVATIVE_ADAPTIVE_PROFILE):
        candidate = run_project_events(
            source,
            (event,),
            selection=EngineSelection.for_engine("python", profile),
            allow_generated_transfer_batch=True,
        ).outcomes[0]
        assert candidate.status == "computed_unvalidated", candidate.diagnostics
        assert candidate.physical_time_hours == replay.physical_time_hours
        assert any(flow.flow_m3_s == (0, 0, 3, 1, 0, 0, 0) for flow in candidate.diagnostic_flows)
    supplied = run_project_events(source, (ProjectEvent("wrong-kind"),), allow_generated_transfer_batch=True)
    assert supplied.outcomes[0].status == "unsupported_feature"

    changed = replace(model, storm=replace(model.storm, timestep_hours=Decimal("0.49999999999999999")))
    wrong = tmp_path / "rounded.json"
    write_project(wrong, replace(loaded.project, model_source=EmbeddedRun(changed), engine=selection))
    invalid_request = tmp_path / "rounded.jsonl"
    prepare_saved_sample_plan(
        wrong,
        plan,
        samples,
        invalid_request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    failed = execute_mc_request(wrong, invalid_request, tmp_path / "refused.jsonl")
    assert not failed.complete
    assert failed.status_counts == {"invalid_input": 2}


@pytest.mark.parametrize("engine", ["python", "python-cmd"])
def test_formula_transfer_mc_warning_is_model_level_without_changing_sample_rows(tmp_path: Path, engine: str) -> None:
    project, spec, ifd, patterns = _fixture(tmp_path)
    loaded = load_project(project)
    run = loaded.run
    first, last = run.catchment.controls
    formula = ChannelIOFormula(*(Decimal(value) for value in ("0.1", "2", "0.2", "1")))
    model = replace(
        run,
        catchment=replace(
            run.catchment,
            controls=(
                first,
                ControlStep(19, label="Formula inlet", channel_io_type=1, channel_io_formula=formula),
                last,
            ),
        ),
    )
    source = tmp_path / "formula.json"
    selection = EngineSelection.for_engine(engine)
    write_project(source, replace(loaded.project, model_source=EmbeddedRun(model), engine=selection))
    plan, samples = mc_execution.create_saved_sample_plan(spec, tmp_path / "formula-plan")
    request = tmp_path / "formula-request.jsonl"
    prepare_saved_sample_plan(
        source,
        plan,
        samples,
        request,
        ifd_path=ifd,
        patterns_path=patterns,
        arf_region="South-West Western Australia",
        dry_tail_min=120,
    )
    ledger = tmp_path / "formula-ledger.jsonl"
    summary = execute_mc_request(source, request, ledger)
    assert summary.complete
    (warning,) = summary.model_warnings
    assert warning["code"] == "formula_transfer_timestep_sensitivity"
    assert warning["control_indices_one_based"] == [2]
    assert summary.to_text().count("formula_transfer_timestep_sensitivity") == 1
    records = tuple(json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines())
    assert records[0]["model_warnings"] == [warning]
    assert len(records) == 3
    assert all(not row["diagnostics"] and "warnings" not in row for row in records[1:])
    assert all(row["status"] == "computed_unvalidated" for row in records[1:])
    assert execute_mc_request(source, request, ledger, resume=True) == summary
    prefix = tmp_path / "formula-frequency"
    frequency = write_mc_frequency(
        source, request, ledger, prefix, target_aeps=(0.015,), read_rows=mc_execution.iter_verified_mc_results
    )
    assert not frequency.point_results_complete  # Sparse planned AEP support remains unqualified.
    assert json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8"))["model_warnings"] == [warning]
    assert prefix.with_suffix(".txt").read_text(encoding="utf-8").count("formula_transfer_timestep_sensitivity") == 1
