"""Inputs-only RORB project export checks using admitted synthetic model and rain inputs."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import replace
from decimal import Decimal, localcontext
from pathlib import Path, PureWindowsPath
from typing import cast

import pytest

from examples.standard_rorb_project import build_standard_project
from pyrorb import cmd_engine, engine_execution, integration, native_cmd
from pyrorb.native_export import (
    NativeCmdExportTarget,
    NativeExportError,
    NativeExportEvent,
    NativeProjectAsset,
    NativeProjectMember,
    NativeProjectRainfall,
    NativeProjectRun,
    export_standard_cmd_project,
    prepare_standard_cmd_event,
)
from pyrorb.project_json import ProjectError, SourceFile, import_rorb_project, write_project
from pyrorb.rorb_codec import (
    parse_catg,
    parse_cmd_par,
    parse_design_stm,
    serialize_catg,
    serialize_cmd_par,
    serialize_design_stm,
)
from pyrorb.rorb_model import RunModel, from_json, to_json

EXAMPLES = Path(__file__).parents[1] / "examples"
TARGET = NativeCmdExportTarget("cmd-6.44")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prohibit_routing(*_args: object, **_kwargs: object) -> None:
    pytest.fail("An inputs-only package must never launch an engine")


@pytest.fixture
def synthetic_input(tmp_path: Path) -> tuple[Path, NativeProjectRun]:
    model = from_json((EXAMPLES / "synthetic-run.json").read_text(encoding="utf-8"))
    assert isinstance(model, RunModel)
    par = tmp_path / "design.par"
    catg = tmp_path / "catchment.catg"
    storm = tmp_path / "design.stm"
    par.write_bytes(serialize_cmd_par(model.parameters))
    catg.write_bytes(serialize_catg(model.catchment))
    storm.write_bytes(serialize_design_stm(model.storm))
    project = tmp_path / "project.json"
    write_project(
        project,
        import_rorb_project(
            project,
            identifier="synthetic",
            rainfall_profile="legacy-rorb",
            parameters=par,
            catchment=catg,
            storm=storm,
        ),
    )
    event = NativeExportEvent("synthetic-ensemble-1pct-60min-TP01", model)
    member = NativeProjectMember(event, Decimal("0.01"), 60, 1, "0001", Decimal(1), Decimal(1), Decimal(0))
    rainfall = NativeProjectRainfall("bom-ifd-2016", "Synthetic control with ARF one", "point", "Synthetic")
    return project, NativeProjectRun("design", "ensemble", rainfall, (member,), selection_rule="Median member peaks")


def test_three_approach_example_relocates_without_routing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_execution, "run_engine_project", _prohibit_routing)
    monkeypatch.setattr(cmd_engine, "run_cmd_model", _prohibit_routing)
    monkeypatch.setattr(integration, "run_model", _prohibit_routing)
    monkeypatch.setattr(native_cmd, "run_native_cmd", _prohibit_routing)
    destination = tmp_path / "New RORB"
    receipt = build_standard_project(destination)
    relocated = tmp_path / "Relocated RORB"
    destination.rename(relocated)
    project_manifest = relocated / "manifest.json"
    assert receipt.manifest_sha256 == _sha(project_manifest)
    manifest = json.loads(project_manifest.read_bytes())
    assert manifest["native_execution"] == "not_run"
    assert manifest["numerical_equivalence"] == "not_assessed"
    assert manifest["rorbwin_saved_monte_carlo_par"] == "unsupported_writer"
    assert manifest["source_project"]["stored_engine"] == "python-cmd"
    assert [run["folder"] for run in manifest["runs"]] == [
        "Ensembles/design",
        "EnsemblesCC/2050-SSP2-4.5/design",
        "MonteCarlo/2050-SSP2-4.5/draws",
    ]
    assert len(manifest["assets"]) == 4
    for source in manifest["assets"]:
        assert _sha(relocated / source["path"]) == source["sha256"]

    for run in manifest["runs"]:
        run_directory = relocated / run["folder"]
        assert not tuple((run_directory / "Results").iterdir())
        assert len(tuple(run_directory.glob("*.catg"))) == 1
        assert run["catchment_source_bytes_equal"]
        cat = run["catchment"]
        assert _sha(relocated / cat["path"]) == cat["sha256"]
        register = run["input_register"]
        assert _sha(relocated / register["path"]) == register["sha256"]
        members = json.loads((relocated / register["path"]).read_bytes())["members"]
        monte_carlo = run["approach"] == "conditional_monte_carlo"
        assert [member["tp_alias"] for member in members] == (["TP01", "TP01"] if monte_carlo else ["TP01", "TP02"])
        if monte_carlo:
            assert [member["original_sample_id"] for member in members] == ["sample-01", "sample-02"]
            assert {member["loss_case_id"] for member in members} == {"empirical"}
            assert len({member["storm"]["path"] for member in members}) == 1
            assert [member["effective_initial_loss_mm"] for member in members] == ["0", "1"]
        for member in members:
            par = parse_cmd_par((relocated / member["parameters"]["path"]).read_bytes()).model
            storm_path = run_directory.joinpath(*PureWindowsPath(par.storm_reference).parts)
            assert storm_path == relocated / member["storm"]["path"]
            assert _sha(storm_path) == member["storm"]["sha256"]
            model = RunModel(
                par,
                parse_catg((run_directory / par.catchment_reference).read_bytes()).model,
                parse_design_stm(storm_path.read_bytes()).model,
            )
            assert hashlib.sha256(to_json(model).encode()).hexdigest() == member["effective_model_sha256"]
            assert model.storm.depths_mm == (Decimal(12) if run["approach"] == "ensemble" else Decimal("13.2"),)

    assert not list(relocated.rglob("*.out"))
    assert len(list(relocated.rglob("*.csv"))) == 3


def test_prepare_two_selected_draws_in_isolated_operator_scratch(tmp_path: Path) -> None:
    package = build_standard_project(tmp_path / "RORB").destination
    relocated = package.rename(tmp_path / "Relocated RORB")
    manifest = json.loads((relocated / "manifest.json").read_bytes())
    run = next(item for item in manifest["runs"] if item["approach"] == "conditional_monte_carlo")
    register = json.loads((relocated / run["input_register"]["path"]).read_bytes())
    originals = {path: _sha(path) for path in relocated.rglob("*") if path.is_file()}
    for member in register["members"]:
        target = tmp_path / member["original_sample_id"]
        prepared = prepare_standard_cmd_event(
            relocated / member["parameters"]["path"],
            target,
            parameter_sha256=member["parameters"]["sha256"],
            catchment_sha256=run["catchment"]["sha256"],
            storm_sha256=member["storm"]["sha256"],
        )
        assert prepared.parent == target
        assert len([file for file in target.rglob("*") if file.is_file()]) == 3
        assert _sha(prepared) == member["parameters"]["sha256"]
        (target / "native-result.out").write_text("Operator scratch only", encoding="utf-8")

    first = register["members"][0]
    with pytest.raises(NativeExportError, match="failed SHA-256"):
        prepare_standard_cmd_event(
            relocated / first["parameters"]["path"],
            tmp_path / "mismatch",
            parameter_sha256=first["parameters"]["sha256"],
            catchment_sha256=run["catchment"]["sha256"],
            storm_sha256="0" * 64,
        )
    assert not (tmp_path / "mismatch").exists()
    assert all(_sha(path) == digest for path, digest in originals.items())


def test_only_pinned_inputs_are_published_and_source_hashes_are_preserved(
    tmp_path: Path, synthetic_input: tuple[Path, NativeProjectRun]
) -> None:
    project, run = synthetic_input
    result = tmp_path / "previous.out"
    result.write_bytes(b"Original model result")
    result_csv = tmp_path / "previous.csv"
    result_csv.write_bytes(b"time_hours,peak_m3_s\n1,2\n")
    ifd = tmp_path / "source.csv"
    shutil.copyfile(EXAMPLES / "arr-design-synthetic-ifd.csv", ifd)
    asset = NativeProjectAsset("bom_ifd", SourceFile(ifd.name, _sha(ifd)), "Synthetic BoM IFD source")
    originals = {path: _sha(path) for path in tmp_path.rglob("*") if path.is_file()}
    destination = tmp_path / "RORB"
    export_standard_cmd_project(project, destination, target=TARGET, runs=(run,), assets=(asset,))
    assert _sha(destination / "Data/IFD/source.csv") == originals[ifd]
    assert not list(destination.rglob("previous*"))
    assert all(_sha(path) == digest for path, digest in originals.items())
    with pytest.raises(FileExistsError, match="already exists"):
        export_standard_cmd_project(project, destination, target=TARGET, runs=(run,))
    assert _sha(destination / "Data/IFD/source.csv") == originals[ifd]

    unknown = NativeProjectAsset("result", SourceFile(result.name, _sha(result)), "A result must be rejected")
    with pytest.raises(NativeExportError, match="Unrecognised source-input role"):
        export_standard_cmd_project(project, tmp_path / "wrong", target=TARGET, runs=(run,), assets=(unknown,))
    named_ifd = replace(asset, source=SourceFile(result_csv.name, _sha(result_csv)))
    with pytest.raises(ValueError, match="header"):
        export_standard_cmd_project(project, tmp_path / "wrong", target=TARGET, runs=(run,), assets=(named_ifd,))
    ifd.write_bytes(b"Changed after source admission")
    with pytest.raises(NativeExportError, match="failed SHA-256"):
        export_standard_cmd_project(project, tmp_path / "wrong", target=TARGET, runs=(run,), assets=(asset,))
    assert not (tmp_path / "wrong").exists()
    assert not list(tmp_path.glob(".native-cmd-stage-*"))


def test_refuse_mixed_approaches_and_windows_path_collisions(
    tmp_path: Path, synthetic_input: tuple[Path, NativeProjectRun]
) -> None:
    project, run = synthetic_input
    destination = tmp_path / "RORB"
    with pytest.raises(ProjectError, match="Unsafe project-relative path"):
        export_standard_cmd_project(project, destination, target=TARGET, runs=(replace(run, run_id="NUL"),))
    with pytest.raises(NativeExportError, match="case-insensitive"):
        export_standard_cmd_project(project, destination, target=TARGET, runs=(run, replace(run, run_id="DESIGN")))
    with pytest.raises(NativeExportError, match="Invalid run approach"):
        export_standard_cmd_project(
            project,
            destination,
            target=TARGET,
            runs=(replace(run, rainfall=replace(run.rainfall, baseline="current_2030")),),
        )
    with pytest.raises(NativeExportError, match="RORBwin saved Monte Carlo PAR"):
        export_standard_cmd_project(
            project, destination, target=TARGET, runs=(replace(run, approach="conditional_monte_carlo"),)
        )
    with pytest.raises(NativeExportError, match="required for conditional Monte Carlo"):
        export_standard_cmd_project(
            project,
            destination,
            target=TARGET,
            runs=(replace(run, approach="conditional_monte_carlo", scenario_id="base", selection_rule=None),),
        )
    assert not destination.exists()


def test_conditional_replay_rejects_sampled_rainfall_depth(
    tmp_path: Path, synthetic_input: tuple[Path, NativeProjectRun]
) -> None:
    project, run = synthetic_input
    first = replace(run.members[0], loss_case_id="loss-A", sample_id="original-1")
    original_storm = first.event.run.storm
    changed = replace(first.event.run, storm=replace(original_storm, depths_mm=(Decimal(21),)))
    second = replace(first, event=NativeExportEvent("member-B", changed), sample_id="original-2")
    replay = replace(
        run,
        approach="conditional_monte_carlo",
        scenario_id="base",
        members=(first, second),
        selection_rule=None,
    )
    with pytest.raises(NativeExportError, match="share design rainfall"):
        export_standard_cmd_project(project, tmp_path / "wrong", target=TARGET, runs=(replay,))


@pytest.mark.parametrize("value", [True, Decimal("1.5"), 0])
def test_native_project_member_requires_positive_integer_ordinals(
    synthetic_input: tuple[Path, NativeProjectRun], value: object
) -> None:
    _, run = synthetic_input
    for field in ("duration_min", "tp_number"):
        with pytest.raises(NativeExportError, match="require a duration, TP ordinal"):
            replace(run.members[0], **{field: cast("int", value)})


def test_native_project_member_checks_loss_and_duration_without_decimal_rounding(
    synthetic_input: tuple[Path, NativeProjectRun],
) -> None:
    _, run = synthetic_input
    member = run.members[0]
    model = member.event.run
    storm = replace(model.storm, timestep_hours=Decimal("0.25"), percentages=(Decimal(25),) * 4)
    loss = replace(model.parameters.losses[0], initial_loss_mm=Decimal("1.131"))
    event = replace(member.event, run=replace(model, storm=storm, parameters=replace(model.parameters, losses=(loss,))))
    with localcontext() as context:
        context.prec = 1
        effective = replace(
            member, event=event, storm_initial_loss_mm=Decimal("1.255"), preburst_deduction_mm=Decimal("0.124")
        )
    assert effective.event.run.parameters.losses[0].initial_loss_mm == Decimal("1.131")


def test_native_project_member_refuses_double_counted_preburst(
    synthetic_input: tuple[Path, NativeProjectRun],
) -> None:
    _, run = synthetic_input
    member = run.members[0]
    model = member.event.run
    storm = replace(
        model.storm,
        percentages=(Decimal(10), *model.storm.percentages),
        pattern_basis="combined_preburst_percent",
        preburst_bins=1,
    )
    event = replace(member.event, run=replace(model, storm=storm))
    with pytest.raises(NativeExportError, match="double count preburst"):
        replace(member, event=event, storm_initial_loss_mm=Decimal(2), preburst_deduction_mm=Decimal(1))


@pytest.mark.parametrize("conflict", ["arr_id", "increments", "ordinal"])
def test_native_project_member_refuses_conflicting_tp_aliases_across_draw_cases(
    tmp_path: Path, synthetic_input: tuple[Path, NativeProjectRun], conflict: str
) -> None:
    project, run = synthetic_input
    first = replace(run.members[0], loss_case_id="loss-A", sample_id="sample-01")
    model = first.event.run
    if conflict == "increments":
        model = replace(model, storm=replace(model.storm, percentages=(Decimal(70), Decimal(30))))
    second = replace(
        first,
        event=NativeExportEvent("second", model),
        loss_case_id="loss-B",
        arr_tp_id="0002" if conflict == "arr_id" else first.arr_tp_id,
        tp_number=2 if conflict == "ordinal" else first.tp_number,
    )
    replay = replace(
        run,
        approach="conditional_monte_carlo",
        scenario_id="base",
        members=(first, second),
        selection_rule=None,
    )
    with pytest.raises(NativeExportError, match="TP aliases must uniquely bind"):
        export_standard_cmd_project(project, tmp_path / "wrong", target=TARGET, runs=(replay,))


@pytest.mark.parametrize(
    ("second_prefix", "second_total", "accepted"),
    [(20, 22, False), (20, 24, True), (0, 20, True)],
)
def test_conditional_replay_compares_burst_depth_before_preserving_preburst(
    tmp_path: Path,
    synthetic_input: tuple[Path, NativeProjectRun],
    second_prefix: int,
    second_total: int,
    accepted: bool,
) -> None:
    project, run = synthetic_input
    member = run.members[0]
    template = member.event.run

    def draw(event_id: str, prefix: int, total: int) -> NativeProjectMember:
        storm = replace(template.storm, depths_mm=(Decimal(total),))
        if prefix:
            storm = replace(
                storm,
                percentages=(Decimal(prefix), *storm.percentages),
                pattern_basis="combined_preburst_percent",
                preburst_bins=1,
            )
        return replace(
            member,
            event=NativeExportEvent(event_id, replace(template, storm=storm)),
            loss_case_id="loss-A",
            sample_id=event_id,
        )

    first = draw("sample-first", 10, 22)
    second = draw("sample-second", second_prefix, second_total)
    replay = replace(
        run,
        approach="conditional_monte_carlo",
        scenario_id="base",
        members=(first, second),
        selection_rule=None,
    )
    destination = tmp_path / "RORB"
    if not accepted:
        with pytest.raises(NativeExportError, match="share design rainfall"):
            export_standard_cmd_project(project, destination, target=TARGET, runs=(replay,))
        assert not destination.exists()
        return

    export_standard_cmd_project(project, destination, target=TARGET, runs=(replay,))
    manifest = json.loads((destination / "manifest.json").read_bytes())
    register = json.loads((destination / manifest["runs"][0]["input_register"]["path"]).read_bytes())
    for member_output, original in zip(register["members"], (first, second), strict=True):
        stm = parse_design_stm((destination / member_output["storm"]["path"]).read_bytes()).model
        assert stm == original.event.run.storm
