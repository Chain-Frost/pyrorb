"""Issue #140: content classification, PAR-led import, source bindings and relocatable edits."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Decimal, localcontext
from pathlib import Path
from types import ModuleType

import pytest
from ryan_hydrology.bom_ifd import parse_bom_ifd_csv

from pyrorb.arr_arf import PreparedARR2019ARF, legacy_datahub_coefficients
from pyrorb.arr_import import parse_arr_txt
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineOutcome, EngineSelection
from pyrorb.integration import prepare_model_gross_rainfall
from pyrorb.monte_carlo_effective import MC_ARR_DECIMAL_CONTEXT
from pyrorb.monte_carlo_plan import native_division_depth_bounds, native_ifd_from_bom, native_rainfall_divisions
from pyrorb.native_cmd import NativeConfiguration
from pyrorb.native_export import NativeCmdExportTarget, NativeExportError, export_cmd_package
from pyrorb.project_batch import PreparedProjectEvents, ProjectBatchReport, ProjectEvent, iter_project_events
from pyrorb.project_json import (
    LegacyRunFiles,
    LoadedProject,
    ProjectError,
    compare_project_files,
    import_rorb_project,
    load_project,
    main,
    save_project_as,
    write_project,
)
from pyrorb.rorb_codec import (
    FormatProblem,
    bind_stm,
    parse_catg,
    parse_cmd_par,
    serialize_catg,
    serialize_cmd_par,
    serialize_design_stm,
    serialize_direct_design_stm,
)
from pyrorb.rorb_inspect import inspect_file
from pyrorb.rorb_model import (
    CatchmentModel,
    ControlStep,
    DirectDepthStorm,
    LossValue,
    ParameterSet,
    PatternBasis,
    PrintLocation,
    Reach,
    RoutingValue,
    RunModel,
    StormModel,
    SubArea,
    from_json,
    to_json,
)
from pyrorb.rorb_par import inspect_par_bytes, read_par_file
from pyrorb.rorb_readers.parameter_reader import parse_saved_ensemble_settings
from pyrorb.rorb_readers.readers import read_rorb_bytes
from pyrorb.saved_ensemble import import_saved_ensemble, run_ensemble_project, run_saved_ensemble
from pyrorb.saved_ensemble import main as saved_ensemble_main

# Exercise the effective rainfall bounds before they are passed to the router.
from pyrorb.saved_monte_carlo import (
    _iter_saved_monte_carlo,  # pyright: ignore[reportPrivateUsage]
    _prepare_divisions,  # pyright: ignore[reportPrivateUsage]
    import_saved_monte_carlo,
    iter_monte_carlo_project,
    iter_saved_monte_carlo,
)
from pyrorb.saved_monte_carlo import main as saved_mc_main


def _inputs(
    root: Path,
    *,
    cat_reference: str = "catchment.catg",
    storm_reference: str = "storm.stm",
    cat_name: str = "catchment.catg",
    storm_name: str = "storm.stm",
) -> tuple[Path, Path, Path, RunModel]:
    root.mkdir(parents=True, exist_ok=True)
    params = ParameterSet(
        cat_reference,
        storm_reference,
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, Decimal(12), Decimal("0.8")),),
        (LossValue(1, 1, Decimal(20), Decimal(2)),),
    )
    catchment = CatchmentModel(
        "Synthetic model",
        (SubArea("area_1", Decimal(2), "A"),),
        (Reach("reach_1", Decimal(3), "Reach 1 Sub-area A"),),
        (
            ControlStep(1, "area_1", "reach_1", label="Reach 1 Sub-area A"),
            ControlStep(7, print_id="print_1", label="Outlet"),
        ),
        (PrintLocation("print_1", "Outlet"),),
    )
    storm = StormModel(
        "Synthetic storm",
        Decimal("0.5"),
        10,
        0,
        (Decimal(25), Decimal(75)),
        (Decimal(10),),
        ("area_1",),
    )
    run = RunModel(params, catchment, storm)
    par_path = root / "settings.par"
    cat_path = root / cat_name
    storm_path = root / storm_name
    cat_path.parent.mkdir(parents=True, exist_ok=True)
    storm_path.parent.mkdir(parents=True, exist_ok=True)
    par_path.write_bytes(serialize_cmd_par(params).replace(b"\n", b"\r\n"))
    cat_path.write_bytes(serialize_catg(catchment))
    storm_path.write_bytes(serialize_design_stm(storm))
    return par_path, cat_path, storm_path, run


def _import(
    target: Path,
    par: Path,
    *,
    catchment: Path | None = None,
    storm: Path | None = None,
    base_directory: Path | None = None,
) -> None:
    write_project(
        target,
        import_rorb_project(
            target,
            identifier="example",
            rainfall_profile="legacy-rorb",
            parameters=par,
            catchment=catchment,
            storm=storm,
            base_directory=base_directory,
        ),
    )


def test_par_bytes_recognise_cmd_and_inspect_without_following_references(tmp_path: Path) -> None:
    par, _, _, run = _inputs(tmp_path / "inputs")
    parsed = inspect_par_bytes(par.read_bytes())
    assert parsed.kind == "cmd_par"
    assert parsed.status == "parsed"
    assert parsed.parameters is not None
    assert parsed.parameters.catchment_reference == run.parameters.catchment_reference
    assert parsed.source.sha256 == hashlib.sha256(par.read_bytes()).hexdigest()
    assert read_par_file(par).source.path == par.absolute()


def test_direct_design_import_reopens_and_routes_with_selected_engine(tmp_path: Path) -> None:
    par, _, stm, model = _inputs(tmp_path / "inputs")
    direct = b"Uniform storm\r\nDESIGN\r\n0.5,10,1,1,0,-99\r\n0,4\r\nPluviograph 1\r\n32.0,0,16,16,-99\r\n"
    stm.write_bytes(direct)
    project = tmp_path / "direct.json"
    assert main(["import-rorb", "direct", "explicit", str(par), str(project), "--engine", "python"]) == 0
    loaded = load_project(project)
    storm = loaded.run.storm
    selection = EngineSelection.for_engine("python")
    assert loaded.project.engine == selection
    exported = to_json(loaded.run)
    assert loaded.run == loaded.original_run == from_json(exported)
    assert json.loads(exported)["units"]["interval_depth"] == "mm"
    assert "temporal_pattern" not in json.loads(exported)["units"]
    assert storm.pattern_basis == PatternBasis.DIRECT_INTERVAL_DEPTH
    assert storm.interval_depths_mm == (Decimal("32.0"), Decimal(0), Decimal(16), Decimal(16))
    assert storm.percentages == storm.depths_mm == ()
    assert (storm.start_increment, storm.calculation_increments, storm.timestep_hours) == (0, 10, Decimal("0.5"))
    assert prepare_model_gross_rainfall(loaded.run)[0] == ((32.0, 0.0, 16.0, 16.0),)
    assert isinstance(loaded.project.model_source, LegacyRunFiles)
    assert (project.parent / loaded.project.model_source.storm.path).read_bytes() == stm.read_bytes() == direct

    actual = run_engine_project(project)
    assert actual.stored_selection == actual.effective_selection == selection
    assert actual.selection_source == "project"
    assert actual.status == "computed_unvalidated"
    assert len(actual.physical_time_hours) == 11
    assert actual.physical_time_hours[-1] == "5.0"
    assert max(actual.hydrographs[0].discharge_m3_s) > 0

    weighted = replace(
        model.storm, percentages=(Decimal(50), Decimal(0), Decimal(25), Decimal(25)), depths_mm=(Decimal(64),)
    )
    stm.write_bytes(serialize_design_stm(weighted))
    weighted_path = tmp_path / "weighted.json"
    _import(weighted_path, par)
    assert load_project(weighted_path).run.storm == weighted
    expected = run_engine_project(weighted_path, selection=selection)
    assert actual.hydrographs == expected.hydrographs
    assert actual.physical_time_hours == expected.physical_time_hours

    compatible = EngineSelection.for_engine("python-cmd")
    cmd_direct = run_engine_project(project, selection=compatible)
    cmd_weighted = run_engine_project(weighted_path, selection=compatible)
    assert cmd_direct.status == "computed_unvalidated"
    assert cmd_direct.hydrographs == cmd_weighted.hydrographs
    assert cmd_direct.physical_time_hours == cmd_weighted.physical_time_hours
    native = run_engine_project(project, selection=EngineSelection.for_engine("rorb-cmd"))
    assert native.status == "unavailable_engine"
    assert native.diagnostics[0].code == "native_config_required"


def test_direct_design_import_refuses_trailing_records_before_staging(tmp_path: Path) -> None:
    par, _, stm, _ = _inputs(tmp_path / "inputs")
    stm.write_bytes(b"Uniform storm\nDESIGN\n0.5,4,1,1,0,-99\n0,1\nPluviograph 1\n4,-99\n9,-99\n")
    project = tmp_path / "refused.json"
    with pytest.raises(ProjectError, match="Trailing records after the direct DESIGN rainfall depths"):
        _import(project, par)
    assert not project.exists()
    assert not (tmp_path / "sources").exists()


def test_genuine_capture_layout_recognised_only_as_deferred_rorbwin() -> None:
    # Structural analogue of retained native GUI 6.52 saved-PAR captures:
    # 755 lines, ordered directory/CATG/STM and ARR header, trailing -999 tables.
    header = [
        r"C:\analysis\project",
        " 3",
        "",
        r"C:\analysis\project\catchment.catg",
        r"C:\analysis\project\storm.stm",
        "",
        "",
        "",
        " 3",
        "T",
        " 3",
        " 3",
        " 1",
        "  14   0  19   0   1 200   0      0.00",
        "ARR2016  SinglARR16",
        "    T    F",
        r"C:\PROGRAM FILES\RORBWIN\SampleData\IFD_Aust.map",
        "",
        r"C:\analysis\project",
        "   1  11   1   1  11  12  12   5   1   4   2   2   1   1 100",
    ]
    data = ("\n".join([*header, *(" -999.00 " for _ in range(735))]) + "\n").encode()
    parsed = inspect_par_bytes(data)
    assert parsed.kind == "rorbwin_saved_par"
    assert parsed.status == "unsupported"
    assert parsed.parameters is None
    assert parsed.diagnostics[0].code == "rorbwin_saved_par_deferred"
    for other in (b"", b"arbitrary PAR data\n", b"ARR2016\n", data[:70]):
        unknown = inspect_par_bytes(other)
        assert unknown.kind == "unknown_par"


def test_par_only_stages_and_reopens_without_original_source_tree(tmp_path: Path) -> None:
    par, cat, stm, run = _inputs(tmp_path / "original")
    root = tmp_path / "new project"
    root.mkdir()
    target = root / "hydrology.json"
    _import(target, par)
    loaded = load_project(target)
    assert loaded.run == run
    assert tuple(item.role for item in loaded.project.source_bindings) == ("parameters", "catchment", "storm")
    assert tuple(item.origin for item in loaded.project.source_bindings) == ("explicit", "embedded", "embedded")
    assert json.loads(target.read_text())["schema_version"] == 3
    assert isinstance(loaded.project.model_source, LegacyRunFiles)
    original = (par.read_bytes(), cat.read_bytes(), stm.read_bytes())
    for binding, raw in zip(loaded.project.source_bindings, original, strict=True):
        assert (root / binding.staged.path).read_bytes() == raw
        assert binding.staged.sha256 == hashlib.sha256(raw).hexdigest()
    shutil.rmtree(par.parent)
    assert load_project(target).run == run


def test_missing_reference_exposes_declared_token_and_override(tmp_path: Path) -> None:
    par, cat, _, run = _inputs(tmp_path / "legacy", cat_reference="obsolete.catg")
    target = tmp_path / "project.json"
    with pytest.raises(ProjectError, match=r"catchment.*obsolete.catg.*--catchment"):
        _import(target, par)
    assert not (tmp_path / "sources").exists()
    _import(target, par, catchment=cat)
    loaded = load_project(target)
    assert loaded.run == run
    binding = loaded.project.source_bindings[1]
    assert binding.origin == "override"
    assert binding.declared_reference == "obsolete.catg"
    assert binding.selected_reference == str(cat)
    assert binding.staged.path.startswith("sources/")


def test_spaced_quoted_and_windows_relative_path_tokens(tmp_path: Path) -> None:
    par, _, _, run = _inputs(
        tmp_path / "original",
        cat_reference=r'"nested\my catchment.catg"',
        cat_name="nested/my catchment.catg",
        storm_reference='"storm.stm"',
    )
    target = tmp_path / "project.json"
    _import(target, par)
    assert load_project(target).run == run


@pytest.mark.skipif(os.name == "nt", reason="Foreign-path diagnostic is POSIX-specific")
@pytest.mark.parametrize(
    "token",
    [
        r"C:\Work\catchment.catg",
        r"\\server\share\catchment.catg",
        r"C:relative.catg",
    ],
)
def test_foreign_drive_and_unc_do_not_fall_back_to_basename(tmp_path: Path, token: str) -> None:
    par, _, _, _ = _inputs(tmp_path / "input", cat_reference=token)
    target = tmp_path / "project.json"
    with pytest.raises(ProjectError, match=r"override|--catchment"):
        _import(target, par)
    assert not (tmp_path / "sources").exists()


def test_explicit_reference_base_does_not_use_cwd(tmp_path: Path) -> None:
    par, cat, _, _ = _inputs(tmp_path / "a", cat_reference="other/catchment.catg")
    supplied = tmp_path / "new base"
    (supplied / "other").mkdir(parents=True)
    (supplied / "other" / "catchment.catg").write_bytes(cat.read_bytes())
    (_, _, stm, _) = _inputs(supplied, cat_reference="other/catchment.catg")
    (supplied / "storm.stm").write_bytes(stm.read_bytes())
    target = tmp_path / "project.json"
    _import(target, par, base_directory=supplied)
    assert load_project(target).project.source_bindings[1].resolved_source == str(
        (supplied / "other/catchment.catg").absolute()
    )


def test_edit_save_relocate_reopen_retains_original_bytes_and_edited_settings(tmp_path: Path) -> None:
    par, _, _, run = _inputs(tmp_path / "origin")
    original_root = tmp_path / "project-a"
    relocated = tmp_path / "project-b"
    original_root.mkdir()
    relocated.mkdir()
    target = original_root / "project.json"
    _import(target, par)
    edited_routing = (replace(run.parameters.routing[0], kc=Decimal("27.125")),)
    edited = replace(run, parameters=replace(run.parameters, routing=edited_routing))
    output = relocated / "edited.json"
    save_project_as(target, output, effective_run=edited)
    shutil.rmtree(original_root)
    shutil.rmtree(par.parent)
    loaded = load_project(output)
    assert loaded.run == edited
    assert loaded.project.effective_run == edited
    assert loaded.project.source_bindings[1].origin == "embedded"
    assert loaded.project.engine.engine == "python-cmd"
    assert isinstance(loaded.project.model_source, LegacyRunFiles)
    pinned = loaded.project.model_source.parameters
    assert (relocated / pinned.path).read_bytes() == serialize_cmd_par(run.parameters).replace(b"\n", b"\r\n")


def test_cli_import_inspect_save_and_no_overwrite(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    par, cat, _, run = _inputs(tmp_path / "inputs", cat_reference="stale.catg")
    target = tmp_path / "first.json"
    assert main(["inspect-par", str(par)]) == 0
    assert json.loads(capsys.readouterr().out)["references"]["catchment"] == "stale.catg"
    assert (
        main(
            [
                "import-rorb",
                "case-one",
                "legacy-rorb",
                str(par),
                str(target),
                "--catchment",
                str(cat),
            ]
        )
        == 0
    )
    capsys.readouterr()
    edited = replace(run, parameters=replace(run.parameters, routing=(RoutingValue(1, Decimal(15), Decimal("0.8")),)))
    edited_file = tmp_path / "effective.json"
    edited_file.write_text(to_json(edited), encoding="utf-8")
    destination = tmp_path / "edited.json"
    assert main(["save-run", str(target), str(edited_file), str(destination)]) == 0
    assert load_project(destination).run == edited
    capsys.readouterr()
    assert main(["save-run", str(target), str(edited_file), str(destination)]) == 2


def test_import_fails_without_partial_sources_for_invalid_cat_and_occupied_target(tmp_path: Path) -> None:
    par, cat, _, _ = _inputs(tmp_path / "original")
    cat.write_bytes(b"OLD PLAIN CAT\n")
    target = tmp_path / "project.json"
    with pytest.raises(ProjectError, match="supported run"):
        _import(target, par)
    assert not (tmp_path / "sources").exists()
    cat.write_bytes(b"OLD PLAIN CAT\n")
    target.write_text("already here", encoding="utf-8")
    with pytest.raises(FileExistsError):
        _import(target, par)


def test_legacy_positional_cli_preserves_cwd_relative_input_bindings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    par, catg, stm, run = _inputs(tmp_path / "inputs")
    monkeypatch.chdir(tmp_path)
    # Deliberately use CWD-relative paths where the PAR lives one level below.
    args = [
        "import-rorb",
        "casedir",
        "legacy-rorb",
        "inputs/settings.par",
        "inputs/catchment.catg",
        "inputs/storm.stm",
        "result.json",
    ]
    assert main(args) == 0
    capsys.readouterr()
    project = load_project(tmp_path / "result.json")
    assert project.run == run
    assert project.project.source_bindings[1].resolved_source == str(catg)
    assert project.project.source_bindings[2].resolved_source == str(stm)
    assert project.project.source_bindings[1].origin == "override"
    assert project.project.source_bindings[2].origin == "override"
    assert not (par.parent / "inputs").exists()


@pytest.mark.parametrize("changed_role", ["catchment", "storm"])
def test_native_adapter_rejects_overlay_without_executing_stale_original_inputs(
    tmp_path: Path, changed_role: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    par, _, _, run = _inputs(tmp_path / "original")
    project_dir = tmp_path / "source-project"
    project_dir.mkdir()
    original_project = project_dir / "source.json"
    _import(original_project, par)
    if changed_role == "storm":
        effective = replace(run, storm=replace(run.storm, depths_mm=(Decimal(80),)))
    else:
        original_area = run.catchment.subareas[0]
        effective = replace(
            run,
            catchment=replace(
                run.catchment,
                subareas=(replace(original_area, area_km2=Decimal(4)),),
            ),
        )
    new_project = project_dir / "edited.json"
    save_project_as(original_project, new_project, effective_run=effective)

    executable = tmp_path / "native-stub.exe"
    executable.write_bytes(b"not an executable; no native launch permitted")
    config = NativeConfiguration(
        executable,
        "0" * 64,
        "6.44",
        "synthetic test banner",
        "cmd-6.44",
        tmp_path,
        (("print_1", "Hyd001"),),
    )

    def must_not_launch(*_args: object, **_kwargs: object) -> None:
        pytest.fail("No native execution for a model whose staged source differs from the effective model")

    monkeypatch.setattr("pyrorb.native_cmd.capture_cmd", must_not_launch)
    selected = EngineSelection.for_engine("rorb-cmd")
    result = run_engine_project(new_project, selection=selected, native_config=config)
    assert result.status == "unsupported_feature"
    assert result.diagnostics[0].code == "native_effective_source_mismatch"
    assert result.model_sha256 == hashlib.sha256(to_json(effective).encode("utf-8")).hexdigest()
    assert not list(tmp_path.glob("native-spec*"))


def test_shared_native_package_command_is_delegated(monkeypatch: pytest.MonkeyPatch) -> None:
    sample = ["example.json", "new-package", "--target", "cmd-6.44"]
    forwarded: list[str] = []

    def fake_cli(args: list[str] | None = None) -> int:
        forwarded.extend(args or [])
        return 0

    module = ModuleType("pyrorb.native_export")
    module.__dict__["main"] = fake_cli
    monkeypatch.setitem(sys.modules, "pyrorb.native_export", module)
    assert main(["export-native", *sample]) == 0
    assert forwarded == sample


def test_relocation_symlink_is_rejected_before_external_directory_creation(tmp_path: Path) -> None:
    par, _, _, _ = _inputs(tmp_path / "source")
    existing_root = tmp_path / "existing"
    existing_root.mkdir()
    source = existing_root / "hydrology.json"
    _import(source, par)

    destination_root = tmp_path / "destination"
    destination_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "untouched.txt"
    sentinel.write_text("unchanged", encoding="utf-8")
    link = destination_root / "sources"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlinks are unavailable on this filesystem")

    destination = destination_root / "edited.json"
    with pytest.raises(ProjectError, match="symlink"):
        save_project_as(source, destination)
    assert not destination.exists()
    assert tuple(outside.iterdir()) == (sentinel,)
    assert sentinel.read_text(encoding="utf-8") == "unchanged"


def _saved_design_bytes(
    cat_reference: str = "catchment.catg",
    storm_reference: str = "storm.stm",
    *,
    changes: dict[int, str] | None = None,
) -> bytes:
    """Authored synthetic analogue of the bounded saved-setting record layout."""
    records = [
        "synthetic working directory",
        "2",
        "",
        cat_reference,
        storm_reference,
        "",
        "",
        "",
        "3",
        "T",
        "3",
        "3",
        "1",
        "1 0 2 0 1 200 0 0.00",
        "ARR SinglARR87",
        "T F",
        "inactive.map",
        "",
        "synthetic output directory",
        "1 11 1 1 11 12 12 5 1 4 2 2 1 1 100",
        "12.345 0.800",
        "20.123 2.456",
        "0.000 0.000",
        "0.000 0.000",
        "0.000 0.000",
    ]
    for _ in range(98):
        records.extend(["0.000 0.800", *["0.000 0.000"] * 4])
    assert len(records) == 515
    records.extend(
        [
            " ".join(["1.00"] * 20),
            " ".join(["1.00"] * 20),
            "0.4000 0.1400 0.7000 -0.4800 0.0002 0.4000 0.4100 0.3000",
            "0.1000 0.1400 0.8790 0.0290 0.2330 1.2550",
            "0 0 0 0",
            "1",
            "0.0000E+00" * 4,
            "0.0000E+00" * 3,
            "0.0000E+00" * 2,
            "0.0000E+00" * 2,
            "50 20 10 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400",
            "T 5",
            " ".join(["100.00"] * 5),
            " ".join(["1.00"] * 30),
            "ARR2016",
            "",
            "",
            "1 1",
            " ".join(["0.0000"] * 9),
            "",
            "STANDARDAREA 1",
            " ".join(["1"] * 30),
            "1",
            "",
            "0 0 0 0 1 1 0 0 0 -999",
            "0",
            "0.00 0.00 0.00 0.00",
        ]
    )
    records.extend([" ".join(["100.00"] * 5)] * 29)
    records.extend([" ".join(["-999.00"] * 10)] * 183)
    records.append(" ".join(["0"] * 20))
    assert len(records) == 755
    for line, value in (changes or {}).items():
        records[line - 1] = value
    return ("\r\n".join(records) + "\r\n").encode("utf-8")


def _saved_ensemble_design_bytes(
    cat_reference: str = "catchment.catg",
    storm_reference: str = "storm.stm",
    *,
    kc: str = "12.345",
    initial: str = "20.123",
    continuing: str = "2.456",
    changes: dict[int, str] | None = None,
) -> bytes:
    """Synthetic populated-layout analogue, not a copy of private native rainfall data."""
    loss = f"{initial} {continuing}"
    records = {
        14: "12 12 21 21 1 200 0 0.00",
        15: "ARR2016 EnsARR16",
        21: f"{kc} 0.800",
        22: loss,
        531: "missing-depth.csv",
        532: "missing-data.txt",
        534: "0.1 0.2 0.3 0.4 0.0 0.5 0.6 0.001 -0.002",
        535: "missing-patterns.csv",
        573: "-999.00 0.25 -999.00 0.50 0.25 -999.00 1.00 1.00 3.00 -999.00",
        574: "3.00 -999.00 2.00 2.00 3.00 3.00 3.00 3.00 3.00 -999.00",
    }
    for line in range(23, 516):
        if (line - 21) % 5 != 0:
            records[line] = loss
    for line in (641, 653, 659, 671, 677, 683, 695, 707, 713, 719, 725, 731, 737, 743):
        records[line] = " ".join(("0.125",) * 10)
        records[line + 1] = " ".join(("0.25",) * 3 + ("-999.00",) * 7)
    records.update(changes or {})
    return _saved_design_bytes(cat_reference, storm_reference, changes=records)


def test_populated_saved_design_preserves_only_effective_settings() -> None:
    raw = _saved_ensemble_design_bytes(kc="12.34567890123456789")
    inspection = inspect_par_bytes(raw)
    assert inspection.kind == "rorbwin_saved_par"
    assert inspection.status == "parsed"
    assert inspection.parameters is not None
    assert inspection.parameters.routing[0].kc == Decimal("12.34567890123456789")
    document = read_rorb_bytes(raw)
    assert document.status == "partial"
    assert document.original_bytes == raw
    assert document.metadata["activity_scope"] == "supplied_storm_projection"
    assert document.metadata["arr2016_reference_record"] == 530
    assert document.section("effective_parameters").source_decimal(0, "first") == inspection.parameters.routing[0].kc
    references = document.section("reference_candidates")
    assert [row["active"] for row in references.rows] == [True, True, False, False, False, False]
    with pytest.raises(FormatProblem, match="RORBwin"):
        parse_cmd_par(raw)


@pytest.mark.parametrize(
    ("line", "value", "status"),
    [
        (2, "3", "unsupported"),
        (10, "F", "unsupported"),
        (14, "1 0 2 0 1 200 0 0.00", "unsupported"),
        (15, "ARR2016 MCARR16", "unsupported"),
        (23, "21.123 2.456", "unsupported"),
        (26, "5.000 0.800", "unsupported"),
        (527, "F 5", "unsupported"),
        (531, "", "unsupported"),
        (534, "0.1", "unsupported"),
        (534, "0.1 0.2 0.3 0.4 NaN 0.5 0.6 0.001 -0.002", "invalid"),
        (540, "1 0 0 0 1 1 0 0 0 -999", "unsupported"),
        (573, " ".join(("-999.00",) * 10), "unsupported"),
        (641, " ".join(("-999.00",) * 10), "unsupported"),
        (642, " ".join(("0.125",) * 10), "unsupported"),
        (650, " ".join(("0.125",) * 10), "unsupported"),
    ],
)
def test_populated_saved_design_refuses_uncharacterised_settings(line: int, value: str, status: str) -> None:
    raw = _saved_ensemble_design_bytes(changes={line: value})
    inspection = inspect_par_bytes(raw)
    assert inspection.status == status
    assert inspection.parameters is None
    document = read_rorb_bytes(raw)
    assert all(section.name != "effective_parameters" for section in document.sections)
    assert all(
        row["active"] is None
        for section in document.sections
        if section.name in {"reference_candidates", "parameter_candidates"}
        for row in section.rows
    )


def _saved_design_inputs(root: Path) -> tuple[Path, Path, Path]:
    par, cat, stm, run = _inputs(root)
    areas = tuple(SubArea(f"area_{i}", Decimal(i + 1), chr(64 + i)) for i in range(1, 6))
    reaches = tuple(
        Reach(f"reach_{i}", Decimal(i), f"Reach {i} Sub-area {area.label}") for i, area in enumerate(areas, 1)
    )
    controls = tuple(
        ControlStep(1, area.identifier, reach.identifier, label=reach.label)
        for area, reach in zip(areas, reaches, strict=True)
    )
    catchment = replace(
        run.catchment,
        subareas=areas,
        reaches=reaches,
        controls=(*controls, run.catchment.controls[-1]),
    )
    storm = replace(
        run.storm,
        calculation_increments=300,
        depths_mm=(Decimal(100),) * 5,
        subarea_ids=tuple(area.identifier for area in areas),
    )
    cat.write_bytes(serialize_catg(catchment))
    stm.write_bytes(serialize_design_stm(storm))
    par.write_bytes(_saved_design_bytes(r"Q:\obsolete\model.catg", r"Q:\obsolete\event.stm"))
    return par, cat, stm


def test_inspection_recognises_the_same_saved_par_dialect(tmp_path: Path) -> None:
    data = _saved_design_bytes()
    path = tmp_path / "saved.par"
    path.write_bytes(data)
    assert inspect_file(path) == inspect_par_bytes(data, source_path=path.absolute())


def test_saved_design_exact_settings_and_separate_cmd_boundary() -> None:
    data = _saved_design_bytes(changes={21: "12.34567890123456789 0.800", 22: "20.123456789123456789 2.456"})
    inspection = inspect_par_bytes(data)
    assert inspection.kind == "rorbwin_saved_par"
    assert inspection.status == "parsed"
    assert inspection.source.sha256 == hashlib.sha256(data).hexdigest()
    params = inspection.parameters
    assert params is not None
    assert params.routing[0].kc == Decimal("12.34567890123456789")
    assert params.losses[0].initial_loss_mm == Decimal("20.123456789123456789")
    assert params.losses[0].continuing == Decimal("2.456")
    assert params.lumped_kc
    assert params.num_isa == 1
    assert params.num_bursts == 1
    assert params.loss_model == 1
    assert next(field for field in inspection.fields if field.line == 21).raw == "12.34567890123456789 0.800"
    doc = read_rorb_bytes(data)
    assert doc.kind == "saved_settings"
    assert doc.original_bytes == data
    assert not doc.fully_interpreted
    assert doc.section("effective_parameters").source_decimal(0, "first") == params.routing[0].kc
    assert doc.section("reference_candidates").rows[2]["active"] is False
    with pytest.raises(FormatProblem, match="RORBwin"):
        parse_cmd_par(data)


@pytest.mark.parametrize(
    ("line", "value", "status"),
    [
        (2, "3", "unsupported"),
        (9, "2", "unsupported"),
        (10, "F", "unsupported"),
        (15, "ARR2016 EnsARR16", "unsupported"),
        (21, "0.000 0.800", "invalid"),
        (21, "1.000 NaN", "invalid"),
        (21, "1E-999999999999999999999 0.800", "invalid"),
        (22, "1.000 -0.100", "invalid"),
        (22, "1.000", "invalid"),
        (23, "1.000 0.000", "unsupported"),
        (527, "T 0", "unsupported"),
        (531, "unresolved.csv", "unsupported"),
        (540, "1 0 0 0 1 1 0 0 0 -999", "unsupported"),
        (754, "0.00", "unsupported"),
    ],
)
def test_saved_design_fails_closed_on_other_settings(line: int, value: str, status: str) -> None:
    inspection = inspect_par_bytes(_saved_design_bytes(changes={line: value}))
    assert inspection.status == status
    assert inspection.parameters is None


def test_saved_design_truncation_and_additional_records_are_not_admitted() -> None:
    data = _saved_design_bytes()
    for malformed in (data.rsplit(b"\r\n", 2)[0] + b"\r\n", data + b"unexpected\r\n"):
        inspection = inspect_par_bytes(malformed)
        assert inspection.status == "unsupported"
        assert inspection.parameters is None


@pytest.mark.parametrize("populated", [False, True])
def test_saved_design_import_execution_relocation_and_native_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, populated: bool
) -> None:
    par, cat, stm = _saved_design_inputs(tmp_path / "original")
    if populated:
        par.write_bytes(_saved_ensemble_design_bytes(r"Q:\obsolete\model.catg", r"Q:\obsolete\event.stm"))
    payloads = (par.read_bytes(), cat.read_bytes(), stm.read_bytes())
    root = tmp_path / "project"
    root.mkdir()
    target = root / "saved.json"
    _import(target, par, catchment=cat.absolute(), storm=stm.absolute())
    loaded = load_project(target)
    assert loaded.parameter_source_kind == "rorbwin_saved_par"
    assert loaded.run.parameters.routing[0].kc == Decimal("12.345")
    assert loaded.run.parameters.losses[0].initial_loss_mm == Decimal("20.123")
    # The stored generation horizon is 200. The active existing STM has 300.
    assert loaded.run.storm.calculation_increments == 300
    assert tuple(binding.origin for binding in loaded.project.source_bindings) == ("explicit", "override", "override")
    for binding, raw in zip(loaded.project.source_bindings, payloads, strict=True):
        assert (root / binding.staged.path).read_bytes() == raw
        assert binding.staged.sha256 == hashlib.sha256(raw).hexdigest()

    relocated_root = tmp_path / "relocated"
    relocated_root.mkdir()
    relocated = relocated_root / "saved.json"
    save_project_as(target, relocated)
    shutil.rmtree(par.parent)
    shutil.rmtree(root)
    reopened = load_project(relocated)
    assert reopened.run == loaded.run
    assert reopened.parameter_source_kind == "rorbwin_saved_par"
    outcome = run_engine_project(relocated, selection=EngineSelection.for_engine("python-cmd"))
    assert outcome.status == "computed_unvalidated"
    assert len(outcome.hydrographs[0].discharge_m3_s) == 301

    def must_not_launch(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Native CMD must refuse the unqualified saved-PAR conversion")

    monkeypatch.setattr("pyrorb.native_cmd.capture_cmd", must_not_launch)
    executable = tmp_path / "native-stub.exe"
    executable.write_bytes(b"no native launch permitted")
    config = NativeConfiguration(
        executable,
        "0" * 64,
        "6.44",
        "synthetic test banner",
        "cmd-6.44",
        tmp_path,
        (("print_1", "Hyd001"),),
    )
    refused = run_engine_project(relocated, selection=EngineSelection.for_engine("rorb-cmd"), native_config=config)
    assert refused.status == "unsupported_feature"
    assert refused.diagnostics[0].code == "native_saved_par_source"
    with pytest.raises(NativeExportError, match="RORBwin"):
        export_cmd_package(relocated, tmp_path / "native-package", target=NativeCmdExportTarget("cmd-6.44"))


def test_saved_design_refuses_unqualified_dependency_closure(tmp_path: Path) -> None:
    par, _, _, _ = _inputs(tmp_path / "original")
    par.write_bytes(_saved_design_bytes())
    target = tmp_path / "saved.json"
    with pytest.raises(ProjectError, match="five-subarea"):
        _import(target, par)
    assert not target.exists()
    assert not (tmp_path / "sources").exists()


def _saved_spatial_design_bytes(count: int, *, changes: dict[int, str] | None = None) -> bytes:
    defaults = " ".join(("100.00",) * count)
    factors = " ".join(("110.00", "90.00", *("100.00",) * (count - 2)))
    selectors = "2 7" if count == 9 else "3 8"
    records = {
        14: f"{selectors} 4 4 1 200 1 120.00",
        15: "ARR2016 EnsARR16",
        526: "100 50 10 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400",
        527: f"F {count}",
        528: factors,
        531: "inactive-depths.csv",
        532: "inactive-data.txt",
        533: "1 0",
        535: "inactive-patterns.csv",
        536: "STANDARDAREA 2",
        540: "1 0 1 1 1 1 0 0 0 -999",
    }
    for line in range(23, 516):
        if (line - 21) % 5:
            records[line] = "35.000 4.000"
    for line in range(543, 572):
        records[line] = factors if line <= (552 if count == 9 else 554) else defaults
    for line in (572, *range(575, 641 if count == 9 else 653, 6)):
        records[line] = " ".join(("1.25",) * 10)
        width = 1 if line == 572 and count == 9 else 3
        records[line + 1] = " ".join(("2.00",) * width + ("-999.00",) * (10 - width))
    records.update(changes or {})
    return _saved_design_bytes(changes=records)


def _intermediate_direct_catg(count: int) -> bytes:
    nodes = [f"C {i} {i} 0 1.000 1 0 {i + 1} S{i} 2.000000 0 0 0 0" for i in range(1, count + 1)]
    nodes.extend(
        (
            f"C {count + 1} {count + 1} 0 1.000 0 0 {count + 2} Junction 0.000000 0 70 0 0",
            "C Intermediate site",
            f"C {count + 2} {count + 2} 0 1.000 0 1 0 Outlet 0.000000 0 0 7 0",
        )
    )
    reaches = [f"C {i} R{i} {i} {i + 1} 0 1 0 2 0.1 1 0\nC {i + 0.5}\nC 0" for i in range(1, count + 2)]
    controls = [f"{1 if i == 1 else 2},2,-99,Reach {i} node {i} Sub-area S{i}, Reach R{i}" for i in range(1, count + 1)]
    return (
        "Synthetic spatial saved project\nC RORB_GE 6.52\nC #FILE COMMENTS\nC 0\n"
        "C #SUB-AREA AREA COMMENTS\nC 0\nC #IMPERVIOUS FRACTION COMMENTS\nC 0\nC #BACKGROUND IMAGE\nC T F\n"
        f"C #NODES\nC {count + 2}\n"
        + "\n".join(nodes)
        + f"\nC #REACHES\nC {count + 1}\n"
        + "\n".join(reaches)
        + "\nC #STORAGES\nC 0\nC #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n1\n"
        + "\n".join(controls)
        + f"\n7,PRINT\nIntermediate site\n5,2,-99,Reach {count + 1} Reach Final\n0\n"
        + "2.00000," * count
        + "\n-99\n0,-99,No impervious areas in system\n"
    ).encode()


@pytest.mark.parametrize("count", [9, 10])
def test_saved_spatial_design_uses_supplied_storm_and_original_print(tmp_path: Path, count: int) -> None:
    par = tmp_path / "model.par"
    par.write_bytes(_saved_spatial_design_bytes(count))
    cat = tmp_path / "catchment.catg"
    cat.write_bytes(_intermediate_direct_catg(count))
    stm = tmp_path / "storm.stm"
    stm.write_bytes(serialize_direct_design_stm(DirectDepthStorm("Test depths", Decimal(1), 40, (Decimal(45),))))
    target = tmp_path / "saved.json"
    _import(target, par)
    loaded = load_project(target)
    assert len(loaded.run.catchment.subareas) == count
    assert loaded.run.parameters.losses[0].initial_loss_mm == Decimal("20.123")
    assert loaded.run.storm.interval_depths_mm == (Decimal(45),)
    assert len(loaded.project.source_bindings) == 3
    result = run_engine_project(target, selection=EngineSelection.for_engine("python-cmd"))
    assert result.status == "computed_unvalidated"
    (hydrograph,) = result.hydrographs
    assert hydrograph.label == "Intermediate site"
    assert len(hydrograph.discharge_m3_s) == 41
    assert max(hydrograph.discharge_m3_s) > 0

    par.write_bytes(_saved_spatial_design_bytes(10 if count == 9 else 9))
    with pytest.raises(ProjectError, match="CATG subareas"):
        _import(tmp_path / "mismatched.json", par)


@pytest.mark.parametrize(("line", "value"), [(2, "3"), (14, "2 7 4 4 1 200 0 0.00"), (24, "1 2"), (573, "1")])
def test_saved_spatial_design_rejects_unqualified_controls(line: int, value: str) -> None:
    report = inspect_par_bytes(_saved_spatial_design_bytes(9, changes={line: value}))
    assert report.status == "unsupported"


def _saved_interstation_design_bytes(*, input_mode: str = "2") -> bytes:
    defaults = _saved_design_bytes().decode().splitlines()
    records = defaults[:526]
    spatial = " ".join(("100.00",) * 10)
    records.extend(
        [
            "T 11",
            spatial,
            "100.00",
            defaults[528],
            "ARR2016",
            "depths.csv",
            "data.txt",
            "1 0",
            "0.1 0.2 0.3 0.4 0.0 0.5 0.6 0.001 -0.002",
            "patterns.csv",
            "STANDARDAREA 1",
            defaults[536],
            "0",
            "",
            "1 0 0 1 1 1 0 0 0-999",
            "0.00 0.00 0.00 0.00",
        ]
    )
    records.extend([spatial, "100.00"] * 29)
    records.extend([" ".join(("-999.00",) * 10)] * 183)
    records.append(" ".join(("0",) * 20))
    for line in range(23, 516):
        if (line - 21) % 5:
            records[line - 1] = f"{'100.000':>10}{'NaN':>10}"
    for line, value in {
        2: input_mode,
        10: "F",
        14: "0 0 8 12 1 200 0 0.00",
        15: "ARR2016 MCARR16",
        26: "7.300 0.800",
        27: "18.000 3.400",
        31: "4.200 0.800",
        32: "26.000 2.100",
    }.items():
        records[line - 1] = value
    assert len(records) == 784
    return ("\r\n".join(records) + "\r\n").encode()


def test_saved_interstation_design_decodes_three_ordered_active_pairs() -> None:
    raw = _saved_interstation_design_bytes()
    result = inspect_par_bytes(raw)
    assert result.status == "parsed"
    settings = result.parameters
    assert settings is not None
    assert (settings.lumped_kc, settings.num_isa, settings.num_bursts) == (False, 3, 1)
    assert [(value.line, value.kc) for value in settings.routing] == [
        (21, Decimal("12.345")),
        (26, Decimal("7.300")),
        (31, Decimal("4.200")),
    ]
    assert [(value.line, value.initial_loss_mm) for value in settings.losses] == [
        (22, Decimal("20.123")),
        (27, Decimal("18.000")),
        (32, Decimal("26.000")),
    ]
    assert [value.line for value in result.fields if value.label.endswith("_pair")] == [21, 22, 26, 27, 31, 32]
    document = read_rorb_bytes(raw)
    assert document.original_bytes == raw
    assert len(document.section("effective_parameters").rows) == 6
    assert inspect_par_bytes(_saved_interstation_design_bytes(input_mode="3")).status == "unsupported"


def test_active_saved_monte_carlo_selectors_and_dependencies() -> None:
    raw = _saved_interstation_design_bytes(input_mode="3")
    doc = read_rorb_bytes(raw)
    assert doc.original_bytes == raw
    assert doc.status == "partial"
    assert doc.metadata["saved_mc_first_duration_row"] == 8
    assert doc.metadata["saved_mc_last_duration_row"] == 12
    assert doc.metadata["saved_mc_embedded_burst_filter"] is True
    assert [r["role"] for r in doc.section("reference_candidates").rows if r["active"]] == [
        "catchment",
        "design_depths",
        "data_hub",
        "temporal_patterns",
    ]
    assert any(issue.code == "saved_mc_draw_settings_unavailable" for issue in doc.diagnostics)
    invalid = read_rorb_bytes(raw.replace(b"0 0 8 12 1 200 0 0.00", b"0 0 12 8 1 200 0 0.00"))
    assert any(issue.code == "saved_mc_controls_unverified" for issue in invalid.diagnostics)
    assert not any(r["active"] for r in invalid.section("reference_candidates").rows)


def _saved_mc_inputs(tmp_path: Path) -> tuple[Path, bytes, tuple[int, ...]]:
    raw = _saved_design_bytes(
        changes={
            2: "3",
            14: "0 0 3 7 1 200 1 120.00",
            15: "ARR2016 MCARR16",
            527: "F 8",
            528: "95.00 105.00 100.00 100.00 100.00 100.00 100.00 100.00",
            531: "depth.csv",
            532: "data.txt",
            533: "1 0",
            534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
            535: "patterns.csv",
            536: "STANDARDAREA 2",
            540: "1 0 1 1 1 1 0 0 0 -999",
        },
    )
    par = tmp_path / "mc.par"
    par.write_bytes(raw)
    (tmp_path / "catchment.catg").write_bytes(_intermediate_direct_catg(8))
    data = (Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt").read_bytes()
    durations = (720, 1440, 2160, 2880, 4320)
    rows = "".join(f"{duration} ({duration / 60:.1f}),0.0 (0.000),5.0 (0.050),\n" for duration in durations)
    (tmp_path / "data.txt").write_bytes(data.replace(b"[PREBURST_META]", rows.encode() + b"[PREBURST_META]"))
    (tmp_path / "depth.csv").write_text(
        "IFD Design Rainfall Depth (mm)\nDuration,Duration in min,50%,1%\n"
        + "\n".join(
            f"{duration} min,{duration},{80 + 20 * i},{150 + 30 * i}"
            for i, duration in enumerate((360, 540, *durations))
        ),
        encoding="ascii",
    )
    pattern_lines = ["EventID,Duration,TimeStep,Region,Area,Increments"]
    for duration, step in zip(durations, (30, 60, 120, 120, 180), strict=True):
        weights = ",".join(["10"] * 10 + ["0"] * (duration // step - 10))
        pattern_lines.extend(
            f"{duration * 100 + i},{duration},{step},Synthetic Areal Region,100,{weights}" for i in range(1, 11)
        )
    (tmp_path / "patterns.csv").write_text("\n".join(pattern_lines), encoding="ascii")

    return par, raw, durations


def test_saved_monte_carlo_embedded_limits_use_each_division_edge(tmp_path: Path) -> None:
    par, _, _ = _saved_mc_inputs(tmp_path)
    plan, _, _, _ = next(_iter_saved_monte_carlo(par, seed=47, samples_per_division=1, division_count=2))
    ifd = parse_bom_ifd_csv((tmp_path / "depth.csv").read_bytes())
    hub = parse_arr_txt((tmp_path / "data.txt").read_bytes(), legacy_profile="arr2016")
    coefficients = legacy_datahub_coefficients(hub)
    area = Decimal(120)
    strata = native_rainfall_divisions(native_ifd_from_bom(ifd, 720), 2, 1, stored_percent_endpoints=True)

    with localcontext(MC_ARR_DECIMAL_CONTEXT):
        prepared = _prepare_divisions(plan, ifd, area, coefficients, 720, 30, filtering=True)
        burst_arf = PreparedARR2019ARF(area, 720, coefficients, MC_ARR_DECIMAL_CONTEXT)
        short_arf = PreparedARR2019ARF(area, 360, coefficients, MC_ARR_DECIMAL_CONTEXT)
        for row in strata:
            upper, lower = Decimal(str(row["aep_upper"])), Decimal(str(row["aep_lower"]))
            ((frequent, rare),) = native_division_depth_bounds(ifd, 360, ((upper, lower),))
            frequent_result = short_arf.calculate(upper * 100, allow_rare_aep_extension=True, division_boundary=True)
            rare_result = short_arf.calculate(
                max(lower * 100, Decimal("0.05")), allow_rare_aep_extension=True, division_boundary=True
            )
            burst_result = burst_arf.calculate(upper * 100, allow_rare_aep_extension=True, division_boundary=True)
            division = prepared[str(row["id"])]
            bounds = {bins: (left, right) for bins, left, right in division.limits}
            assert bounds[12] == (frequent * frequent_result.factor, rare * rare_result.factor)
            assert division.burst_factor == burst_result.factor


def test_saved_monte_carlo_routes_new_seeded_draws_from_original_resources(tmp_path: Path) -> None:
    par, raw, durations = _saved_mc_inputs(tmp_path)
    outcomes = tuple(iter_saved_monte_carlo(par, seed=47, samples_per_division=1, division_count=2))
    assert tuple(row.sample.duration_min for row in outcomes) == tuple(d for d in durations for _ in range(2))
    assert len({row.outcome.event_id for row in outcomes}) == 10
    assert {row.outcome.status for row in outcomes} == {"computed_unvalidated"}
    assert all(row.outcome.hydrographs for row in outcomes)
    assert any(row.preburst_mm > 0 for row in outcomes)
    assert all(row.effective_initial_loss_mm <= row.sample.storm_initial_loss_mm for row in outcomes)
    assert par.read_bytes() == raw


def _saved_mc_frequency_arguments(tmp_path: Path) -> tuple[list[str], tuple[int, ...]]:
    par, _, durations = _saved_mc_inputs(tmp_path)
    ifd = tmp_path / "depth.csv"
    header, columns, *rows = ifd.read_text(encoding="ascii").splitlines()
    ifd.write_text(
        "\n".join((header, f"{columns},1%", *(f"{row},{row.rsplit(',', 1)[-1]}" for row in rows))) + "\n",
        encoding="ascii",
    )
    return [
        str(par),
        "--seed",
        "47",
        "--samples-per-division",
        "1",
        "--divisions",
        "4",
        "--frequency-summary",
    ], durations


def test_saved_mc_frequency_summary_retains_formula_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args, durations = _saved_mc_frequency_arguments(tmp_path)
    source = tmp_path / "catchment.catg"
    raw = source.read_bytes()
    # GE 6.52 graphical transfer authoring has a separate admission gate.
    # Use the supported empty GE002 header with the same ordered controls.
    raw = (
        b"Synthetic saved formula project\nC RORB_GE 002\nC #NODES\nC 0\nC #REACHES\nC 0\n"
        b"C #STORAGES\nC 0\nC #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n" + raw.split(b"C END RORB_GE\n", 1)[1]
    )
    # A synthetic discharge-dependent code 9 inlet immediately before the
    # print; no change to the rainfall or saved sampling plan.
    raw = raw.replace(b"Reach Final\n0\n", b"Reach Final\n7\nOutlet\n0\n", 1)
    source.write_bytes(raw.replace(b"7,PRINT", b"9,1,0,1,0\nFormula inlet\n0.5,2,0.7,1,-99\n7,PRINT", 1))
    assert saved_mc_main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "computed_unvalidated"
    assert [item["duration_min"] for item in report["durations"]] == list(durations)
    (warning,) = report["model_warnings"]
    assert warning["code"] == "formula_transfer_timestep_sensitivity"
    assert warning["engine"] == "python-cmd"
    assert warning["control_indices_one_based"] == [9]
    assert all(item["draw_status_counts"] == {"computed_unvalidated": 4} for item in report["durations"])


def test_saved_mc_cli_frequency_preserves_repeated_rare_anchor_and_all_durations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args, durations = _saved_mc_frequency_arguments(tmp_path)
    assert saved_mc_main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert "model_warnings" not in report
    assert report["engine"] == "python-cmd"
    assert report["native_parity_status"] == "not_assessed"
    assert report["status"] == "computed_unvalidated"
    assert [item["duration_min"] for item in report["durations"]] == list(durations)
    for item in report["durations"]:
        assert item["draw_status_counts"] == {"computed_unvalidated": 4}
        assert item["repeated_terminal_ifd_label"] == "1%"
        assert item["sampling_policy"]["version"] == "3"
        assert len(item["sites"]) == 1
        [target] = item["sites"][0]["targets"]
        assert target["aep"] == 0.01
    [critical] = report["critical_durations"]
    assert critical["aep"] == 0.01
    assert set(critical["critical_durations_min"]) <= set(durations)
    assert critical["peak_m3_s"] == max(item["sites"][0]["targets"][0]["peak_m3_s"] for item in report["durations"])


def test_saved_mc_cli_compiled_frequency_matches_reference(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("numba")
    args, _ = _saved_mc_frequency_arguments(tmp_path)
    assert saved_mc_main(args) == 0
    reference = json.loads(capsys.readouterr().out)
    assert saved_mc_main([*args, "--cmd-implementation", "numba"]) == 0
    compiled = json.loads(capsys.readouterr().out)
    assert reference.pop("cmd_implementation") == "reference"
    assert reference.pop("compiler_runtime") == {}
    assert compiled.pop("cmd_implementation") == "numba"
    assert compiled.pop("compiler_runtime")["cmd_numba_version"] != "unavailable"
    assert compiled == reference


@pytest.mark.parametrize("code", [6, 16])
def test_saved_mc_frequency_respects_storage_print_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], code: int
) -> None:
    args, durations = _saved_mc_frequency_arguments(tmp_path)
    (tmp_path / "catchment.catg").write_text(
        "MC storage control\nC RORB_GE 002\nC #NODES\nC 0\nC #REACHES\nC 0\nC #STORAGES\nC 0\n"
        "C #INFLOW/OUTFLOW\nC 0\nC END RORB_GE\n1\n1,2,-99\n"
        + "2,2,-99\n" * 7
        + f"7\nBefore storage\n{code}\nBasin\n0,0,4,1,-99\n0,-99\n7\nAfter storage\n0\n"
        + "2," * 8
        + "-99\n0,-99\n",
        encoding="ascii",
    )
    assert saved_mc_main(args) == 0
    report = json.loads(capsys.readouterr().out)
    storage_sites = ("storage_1_outflow", "storage_1_inflow") if code == 16 else ()
    expected = ("print_1", *storage_sites, "print_2")
    assert [item["duration_min"] for item in report["durations"]] == list(durations)
    assert tuple(critical["print_id"] for critical in report["critical_durations"]) == expected
    for item in report["durations"]:
        sites = {site["print_id"]: site["targets"] for site in item["sites"]}
        assert tuple(sites) == expected
        if code == 16:
            assert sites["storage_1_outflow"] == sites["print_2"]
            assert sites["storage_1_inflow"] == sites["print_1"]
            assert sites["storage_1_outflow"] != sites["storage_1_inflow"]


def test_saved_mc_frequency_keeps_failed_duration_out_of_critical_selection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args, durations = _saved_mc_frequency_arguments(tmp_path)

    original = PreparedProjectEvents.iter_events
    failed = False

    def fail_one(engine: PreparedProjectEvents, events: Iterable[object]) -> Iterator[EngineOutcome]:
        nonlocal failed
        for outcome in original(engine, events):
            if not failed:
                failed = True
                yield replace(outcome, status="numerical_error", hydrographs=())
            else:
                yield outcome

    monkeypatch.setattr(PreparedProjectEvents, "iter_events", fail_one)
    assert saved_mc_main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "incomplete"
    assert report["critical_durations"] == []
    assert report["durations"][0]["duration_min"] == durations[0]
    assert report["durations"][0]["draw_status_counts"]["numerical_error"] == 1
    assert report["durations"][0]["sites"][0]["status"] == "incomplete"
    assert report["durations"][0]["sites"][0]["targets"] == []
    assert all(item["sites"][0]["status"] == "computed_unvalidated" for item in report["durations"][1:])


def test_saved_fit_selects_first_pair_over_retained_alternate_settings() -> None:
    spatial = " ".join(("100.00",) * 6)
    records = (
        _saved_design_bytes(
            changes={
                14: "0 0 3 7 1 200 0 0.00",
                15: "ARR2016 MCARR16",
                26: "41.000 0.800",
                27: "55.000 4.300",
                520: "3 1 3 0",
                527: "F 6",
                528: spatial,
                531: "depths.csv",
                532: "data.txt",
                533: "1 0",
                535: "patterns.csv",
                538: "0",
                540: "1 0 1 1 1 1 0 0 0 -999",
                **dict.fromkeys(range(543, 572), spatial),
            }
        )
        .decode()
        .splitlines()
    )
    records[525:525] = ["0.0000E+00" * 2] * 3
    raw = ("\r\n".join(records) + "\r\n").encode()
    result = inspect_par_bytes(raw)
    assert result.status == "parsed"
    model = result.parameters
    assert model is not None
    assert (model.lumped_kc, model.saved_spatial_subareas) == (True, 6)
    assert [item.kc for item in model.routing] == [Decimal("12.345")]
    assert [item.continuing for item in model.losses] == [Decimal("2.456")]
    document = read_rorb_bytes(raw)
    assert document.original_bytes == raw
    assert document.metadata["arr2016_reference_record"] == 533


@pytest.mark.parametrize("regional_losses", [False, True])
def test_export_saved_spatial_preburst_ensemble(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], regional_losses: bool
) -> None:
    par = tmp_path / "model.par"
    originals = _saved_spatial_design_bytes(
        9,
        changes={
            2: "3",
            11: "3",
            14: f"2 7 {'3' if regional_losses else '4'} 4 1 200 1 120.00",
            531: "ifd.csv",
            532: "data.txt",
            533: "1 1" if regional_losses else "1 0",
            534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
            535: "patterns.csv",
        },
    )
    par.write_bytes(originals)
    catg = _intermediate_direct_catg(9)
    (tmp_path / "catchment.catg").write_bytes(catg)
    source = (Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt").read_bytes()
    preburst_rows = b"720 (12.0),0.0 (0.000),5.0 (0.050),\n1440 (24.0),0.0 (0.000),5.0 (0.050),"
    data = source.replace(b"[PREBURST_META]", preburst_rows + b"\n[PREBURST_META]")
    data_hub = tmp_path / "data.txt"
    data_hub.write_bytes(
        data.replace(b"Losses (mm),21.0", b"Losses (mm),35.0").replace(b"Losses (mm/h),2.00", b"Losses (mm/h),4.0")
    )
    (tmp_path / "ifd.csv").write_text(
        "IFD Design Rainfall Depth (mm)\nDuration,Duration in min,63.20%,50%,20%,10%,5%,2%,1%\n"
        + "\n".join(
            f"{minute} min,{minute}," + ",".join((depth,) * 7)
            for minute, depth in ((360, "49"), (540, "75"), (720, "85"), (1440, "100"))
        ),
        encoding="ascii",
    )
    weights = ",".join(("34", "20", "10", "6", "5", "4", "3", "2", *("1",) * 16))
    burst_rows = [f"{i},1440,60,Synthetic Areal Region,100,{weights}" for i in range(1, 11)]
    if regional_losses:
        flattened = ",".join(("83", *("1",) * 17, *("0",) * 6))
        burst_rows.extend(f"{100 + i},720,30,Synthetic Areal Region,100,{flattened}" for i in range(1, 11))
    (tmp_path / "patterns.csv").write_text(
        "EventID,Duration,TimeStep,Region,Area,Increments\n" + "\n".join(burst_rows), encoding="ascii"
    )
    directory = tmp_path / "storms"
    assert saved_ensemble_main([str(par), str(directory), "--stm-only"]) == 0
    assert len(tuple(directory.glob("*.stm"))) == (120 if regional_losses else 60)
    model = parse_catg(catg).model
    dry_prefix = bind_stm((directory / "aep50pct-1440min-tp1.stm").read_bytes(), model).model
    assert dry_prefix.percentages[:21] == (Decimal(0),) * 21
    combined = bind_stm((directory / "aep1pct-1440min-tp1.stm").read_bytes(), model).model
    assert combined.preburst_bins == 21
    assert max(combined.percentages[:21]) > 0
    assert 2 < max(combined.percentages[21:]) < 34
    assert combined.depths_mm[0] > combined.depths_mm[2] > combined.depths_mm[1]
    if regional_losses:
        wet = bind_stm((directory / "aep1pct-720min-tp1.stm").read_bytes(), model).model
        assert wet.timestep_hours == Decimal("0.5")
        assert wet.pattern_basis == "relative_weights"
        assert wet.percentages[-24:] == (Decimal("5.56"),) * 24
        data_hub.write_bytes(data)
        with pytest.raises(SystemExit) as exc:
            saved_ensemble_main([str(par), str(tmp_path / "mismatched"), "--stm-only"])
        assert exc.value.code == 1
        assert "Saved regional loss pair differs" in capsys.readouterr().err
    assert par.read_bytes() == originals


def test_saved_distributed_spatial_ensemble_keeps_active_area_pairs() -> None:
    records = (
        _saved_spatial_design_bytes(
            10,
            changes={
                2: "3",
                10: "F",
                11: "3",
                14: "3 3 4 4 1 200 1 350.85",
                22: "16.000 1.500",
                520: "3 1 3 0",
                536: "STANDARDAREA 4",
            },
        )
        .decode()
        .splitlines()
    )
    for line in range(23, 516):
        if (line - 21) % 5:
            records[line - 1] = "0.000 0.000"
    records[25:27] = ["24.500 0.800", "21.000 2.000"]
    records[525:528] = [
        records[525],
        "F 26",
        records[527],
        " ".join(("95.00",) * 10),
        " ".join(("105.00",) * 6),
    ]
    records[521:521] = ["0.0000E+00" * 2] * 3
    spatial = records[530:533]
    defaults = [" ".join(("100.00",) * width) for width in (10, 10, 6)]
    records[547:576] = spatial * 10 + defaults * 19
    assert len(records) == 818

    settings = parse_saved_ensemble_settings(tuple(records))
    assert settings.additional_areas == ((Decimal("24.500"), Decimal("0.800"), Decimal(21), Decimal(2)),)
    assert settings.initial_loss_mm == Decimal(16)
    assert settings.standard_area_bin == "500"
    assert settings.subarea_count == 26
    assert settings.spatial_factors_percent[10:] == (Decimal(95),) * 10 + (Decimal(105),) * 6
    records[30] = "25.000 0.800"
    with pytest.raises(NotImplementedError, match="record 31"):
        parse_saved_ensemble_settings(tuple(records))


@pytest.mark.parametrize("compact", [False, True])
def test_saved_filtered_spatial_ensemble_uses_original_selectors_and_first_loss(compact: bool) -> None:
    count = 8 if compact else 9
    uniform = " ".join(("100.00",) * count)
    spatial = " ".join(("90.00", "110.00", *("100.00",) * (count - 2)))
    records = (
        _saved_design_bytes(
            changes={
                2: "3",
                14: "7 12 3 7 1 400 1 120.00" if compact else "7 12 19 19 1 200 0 0.00",
                15: "ARR2016 EnsARR16",
                526: "100 50 10 3.1900 2.2600 1.7100 1.4000 1.2000 1.0000 0.8500 0.6800 0.5300 0.3900 0.1400",
                527: f"F {count}",
                528: spatial,
                531: "depth.csv",
                532: "data.txt",
                533: "1 0",
                535: "patterns.csv",
                536: f"STANDARDAREA {2 if compact else 1}",
                537: " ".join(("4" if compact else "1",) * 30),
                540: f"1 0 1 1 1 1 0 0 0 {'1' if compact else '-999'}",
                **dict.fromkeys(range(543, 572), uniform),
                **dict.fromkeys(range(543, 553 if compact else 571), spatial),
                **({755: "0 0 0 0 0 0 1 0 1 0 1 1 1 1 0 0 0 0 0 0"} if compact else {}),
            }
        )
        .decode()
        .splitlines()
    )
    for line in range(23, 516):
        if (line - 21) % 5:
            records[line - 1] = "35.000 4.000" if compact else "       NaN       NaN"
    settings = parse_saved_ensemble_settings(tuple(records))
    assert settings.subarea_count == count
    assert settings.initial_loss_mm == Decimal("20.123")
    assert settings.continuing_loss_mm_h == Decimal("2.456")
    assert settings.additional_areas == ()
    assert (settings.first_duration_row, settings.last_duration_row) == ((3, 7) if compact else (19, 19))
    assert settings.spatial_factors_percent[:2] == (Decimal(90), Decimal(110))

    records[526] = "F 11"
    with pytest.raises(NotImplementedError, match="record 527"):
        parse_saved_ensemble_settings(tuple(records))


def test_saved_unfiltered_spatial_ensemble_uses_duration_rows_and_active_loss() -> None:
    defaults = " ".join(("100.00",) * 6)
    active = "110.00 90.00 100.00 100.00 100.00 100.00"
    records = (
        _saved_design_bytes(
            changes={
                2: "3",
                10: "F",
                14: "3 7 8 16 1 200 0 0.00",
                15: "ARR2016 EnsARR16",
                527: "F 6",
                528: active,
                531: "depth.csv",
                532: "data.txt",
                533: "1 0",
                535: "patterns.csv",
                540: "0 0 1 1 1 1 0 0 0-999",
                **dict.fromkeys(range(543, 572), defaults),
                550: active,
            },
        )
        .decode()
        .splitlines()
    )
    for line in range(23, 516):
        if line not in (26, 27) and (line - 21) % 5:
            records[line - 1] = f"{'20.000':>10}{'NaN':>10}"
    records[25:27] = ["25.000 0.800", "30.000 4.000"]
    del records[540]

    settings = parse_saved_ensemble_settings(tuple(records))
    assert settings.additional_areas == ()
    assert settings.initial_loss_mm == Decimal("20.123")
    assert settings.spatial_factors_by_duration[7][:2] == (Decimal(110), Decimal(90))
    assert settings.spatial_factors_by_duration[15] == (Decimal(100),) * 6


def test_saved_point_ensemble_applies_storm_area_override(tmp_path: Path) -> None:
    par = tmp_path / "point.par"
    uniform = " ".join(("100.00",) * 9)
    original = _saved_spatial_design_bytes(
        9,
        changes={
            2: "3",
            11: "3",
            14: "3 8 10 19 1 200 1 120.00",
            527: "T 9",
            528: uniform,
            531: "ifd.csv",
            532: "data.txt",
            534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
            535: "patterns.csv",
            540: "0 0 0 0 1 1 0 0 0 -999",
            **dict.fromkeys(range(543, 572), uniform),
        },
    )
    par.write_bytes(original)
    catg = _intermediate_direct_catg(9)
    (tmp_path / "catchment.catg").write_bytes(catg)
    source = Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt"
    (tmp_path / "data.txt").write_bytes(source.read_bytes())
    selections = (30, 45, 60, 90, 120, 180, 270, 360, 540, 720)
    labels = "2EY,63.20%,50%,20%,10%,5%,2%,1%,1 in 200"
    ifd = ["IFD Design Rainfall Depth (mm)", f"Duration,Duration in min,{labels}"]
    ifd.extend(f"{minutes} min,{minutes}," + ",".join(("100",) * 9) for minutes in (*range(1, 10), *selections))
    (tmp_path / "ifd.csv").write_text("\n".join(ifd), encoding="ascii")
    rows = ["EventID,Duration,TimeStep,Region,AEP,Increments"]
    for minutes in selections:
        weights = ",".join(("100", *("0",) * (minutes // 5 - 1)))
        for b, band in enumerate(("frequent", "intermediate", "rare")):
            rows.extend(
                f"{minutes * 100 + b * 10 + i},{minutes},5,Synthetic Point Region,{band},{weights}"
                for i in range(1, 11)
            )
    (tmp_path / "patterns.csv").write_text("\n".join(rows), encoding="ascii")
    directory = tmp_path / "stm"
    assert saved_ensemble_main([str(par), str(directory), "--stm-only"]) == 0
    assert len(tuple(directory.glob("*.stm"))) == 600
    model = parse_catg(catg).model
    storm = bind_stm((directory / "aep1pct-30min-tp21.stm").read_bytes(), model).model
    assert storm.timestep_hours == Decimal("0.08333")
    assert len(set(storm.depths_mm)) == 1
    # An 18 kmÂ² CATG with the same point depth and no saved override would
    # retain substantially more of the point rainfall at the shortest duration.
    assert storm.depths_mm[0] == Decimal("70.62")
    assert par.read_bytes() == original


def test_export_wrapped_spatial_ensemble_preserves_trailing_subareas(tmp_path: Path) -> None:
    base = (
        _saved_spatial_design_bytes(
            10,
            changes={
                2: "3",
                11: "3",
                14: "7 12 3 7 1 400 1 650.00",
                527: "F 11",
                531: "ifd.csv",
                532: "data.txt",
                534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
                535: "patterns.csv",
                536: "STANDARDAREA 4",
            },
        )
        .decode()
        .splitlines()
    )
    base.insert(528, "105.00")
    base[527] = " ".join(("91.57", *base[527].split()[1:]))
    spatial = [base[527], base[528]]
    defaults = [" ".join(("100.00",) * 10), "100.00"]
    base[543:572] = spatial * 10 + defaults * 19
    assert len(base) == 785
    par = tmp_path / "wrapped.par"
    par.write_text("\n".join(base), encoding="ascii")
    catg = _intermediate_direct_catg(19)
    (tmp_path / "catchment.catg").write_bytes(catg)
    source = (Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt").read_bytes()
    prefix_rows = (
        b"720 (12.0),0.0 (0.000),5.0 (0.050),\n1440 (24.0),0.0 (0.000),0.0 (0.000),\n"
        b"2160 (36.0),0.0 (0.000),0.0 (0.000),\n2880 (48.0),0.0 (0.000),0.0 (0.000),\n"
        b"4320 (72.0),0.0 (0.000),0.0 (0.000),\n"
    )
    (tmp_path / "data.txt").write_bytes(source.replace(b"[PREBURST_META]", prefix_rows + b"[PREBURST_META]"))
    durations = (360, 540, 720, 1440, 2160, 2880, 4320)
    labels = "12EY,6EY,4EY,3EY,2EY,63.20%,50%,20%,10%,5%,2%,1%"
    ifd = ["IFD Design Rainfall Depth (mm)", f"Duration,Duration in min,{labels}"]
    for duration, depth in zip(durations, (45, 65, 95, 125, 155, 190, 215), strict=True):
        depths = [str(depth)] * 12
        if duration == 2160:
            depths[7] = "130.03"
        ifd.append(f"{duration} min,{duration}," + ",".join(depths))
    (tmp_path / "ifd.csv").write_text("\n".join(ifd), encoding="ascii")
    pattern_rows = ["EventID,Duration,TimeStep,Region,Area,Increments"]
    for duration, step in zip(durations[2:], (30, 60, 120, 120, 180), strict=True):
        weights = ",".join((*("10",) * 10, *("0",) * (duration // step - 10)))
        pattern_rows.extend(
            f"{duration * 100 + ordinal},{duration},{step},Synthetic Areal Region,500,{weights}"
            for ordinal in range(1, 11)
        )
    (tmp_path / "patterns.csv").write_text("\n".join(pattern_rows), encoding="ascii")
    directory = tmp_path / "storms"
    assert saved_ensemble_main([str(par), str(directory), "--stm-only"]) == 0
    assert len(tuple(directory.glob("*.stm"))) == 300
    model = parse_catg(catg).model
    storm = bind_stm((directory / "aep1pct-720min-tp1.stm").read_bytes(), model).model
    assert (storm.timestep_hours, storm.preburst_bins, storm.calculation_increments) == (Decimal("0.5"), 48, 400)
    assert len(storm.depths_mm) == 19
    assert storm.depths_mm[10] > storm.depths_mm[11]
    assert len(set(storm.depths_mm[11:])) == 1
    near_midpoint = bind_stm((directory / "aep20pct-2160min-tp1.stm").read_bytes(), model).model
    assert near_midpoint.depths_mm[0] == Decimal("114.61")
    final = bind_stm((directory / "aep50pct-4320min-tp10.stm").read_bytes(), model).model
    assert final.timestep_hours == 3


def test_saved_long_point_ensemble_routes_captured_storms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    uniform = " ".join(("100.00",) * 10)
    records = (
        _saved_spatial_design_bytes(
            10,
            changes={
                2: "3",
                14: "7 12 10 25 1 400 1 60.00",
                527: "T 11",
                528: uniform,
                531: "ifd.csv",
                532: "data.txt",
                534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
                535: "patterns.csv",
                536: "STANDARDAREA 1",
                540: "1 0 0 1 0 1 0 0 0 -999",
                **dict.fromkeys((line for line in range(23, 516) if (line - 21) % 5), "NaN NaN"),
            },
        )
        .decode()
        .splitlines()
    )
    records.insert(528, "100.00")
    records[543:572] = [uniform, "100.00"] * 29
    par = tmp_path / "captured.par"
    original = "\n".join(records).encode("ascii")
    par.write_bytes(original)
    catg = _intermediate_direct_catg(11)
    (tmp_path / "catchment.catg").write_bytes(catg)
    source = Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt"
    (tmp_path / "data.txt").write_bytes(source.read_bytes())
    grids = (
        (30, 5, 0),
        (45, 5, 0),
        (60, 5, 171),
        (90, 5, 0),
        (120, 5, 324),
        (180, 15, 59),
        (270, 15, 0),
        (360, 15, 204),
        (540, 30, 102),
        (720, 30, 104),
        (1080, 30, 0),
        (1440, 60, 162),
        (1800, 60, 0),
        (2160, 120, 56),
        (2880, 120, 52),
        (4320, 180, 49),
    )
    labels = "12EY,6EY,4EY,3EY,2EY,63.20%,50%,20%,10%,5%,2%,1%"
    ifd = ["IFD Design Rainfall Depth (mm)", f"Duration,Duration in min,{labels}"]
    minutes = (1, 2, 3, 4, 5, 10, 15, 20, 25, *(grid[0] for grid in grids))
    ifd.extend(f"{duration} min,{duration}," + ",".join(("100",) * 12) for duration in minutes)
    (tmp_path / "ifd.csv").write_text("\n".join(ifd), encoding="ascii")

    storms = tmp_path / "captured"
    storms.mkdir()
    source_ids = tuple(item.identifier for item in parse_catg(catg).model.subareas)
    patterns = ["EventID,Duration,TimeStep,Region,AEP,Increments"]
    for duration, step, prefix in grids:
        burst = (Decimal(100), *((Decimal(0),) * (duration // step - 1)))
        captured = StormModel(
            "Captured test storm",
            (Decimal(step) / 60).quantize(Decimal("0.00001")),
            400,
            0,
            (*((Decimal(0),) * prefix), *burst),
            (Decimal(80),) * 11,
            source_ids,
        )
        payload = serialize_design_stm(captured)
        weights = ",".join(map(str, burst))
        for first, band, aeps in ((1, "frequent", (50, 20)), (11, "intermediate", (10, 5)), (21, "rare", (2, 1))):
            for ordinal in range(first, first + 10):
                patterns.append(f"{duration * 100 + ordinal},{duration},{step},Synthetic Point Region,{band},{weights}")
                for aep in aeps:
                    (storms / f"native_aep{aep}_du{duration}mintp{ordinal}.stm").write_bytes(payload)
    (tmp_path / "patterns.csv").write_text("\n".join(patterns), encoding="ascii")

    def run_sample(
        source: Path,
        events: Iterable[ProjectEvent],
        *,
        _loaded_project: LoadedProject,
        _detailed_cmd_diagnostics: bool,
    ) -> Iterator[EngineOutcome]:
        selected = tuple(events)
        assert len(selected) == 960
        assert selected[0].event_id == "aep50pct-30min-tp1"
        assert selected[-1].event_id == "aep1pct-4320min-tp30"
        assert not _detailed_cmd_diagnostics
        return iter_project_events(
            source, selected[:1], _loaded_project=_loaded_project, _detailed_cmd_diagnostics=False
        )

    archived = storms / "native_aep50_du1080mintp1.stm"
    title, mode, body = archived.read_bytes().split(b"\n", 2)
    native_comments = (
        "C  Storm area (km\xb2)   : 60.00\n"
        "C  Storm ARI (yr)     : 50%\n"
        "C  Storm duration     : 18 hour\n"
        "C  Temporal pattern   : ARR2016 pattern, 1 (point temporal patterns)\n"
        "C  Spatial pattern    : Uniform\n"
        "C  Burst depth (mm)   : 100.00\n"
        "C  ARF*BurDepth(mm)   : 80.00\n"
        "C  Pre-burst depth(mm): 0.00\n"
    ).encode("cp1252")
    native_storm = b"\n".join((title, mode, native_comments + body))
    archived.write_bytes(native_storm)

    monkeypatch.setattr("pyrorb.saved_ensemble.iter_project_events", run_sample)
    with pytest.raises(NotImplementedError, match="requires --captured-storms"):
        run_saved_ensemble(par)
    report = run_saved_ensemble(par, captured_storms=storms)
    assert report.succeeded
    assert not report.outcomes[0].raw_rainfall_excess
    assert len(dict(report.outcomes[0].source_file_hashes)["captured_storms"]) == 64
    assert par.read_bytes() == original

    for field, wrong_value, label in (
        (b"50%", b"20%", "AEP"),
        (b"18 hour", b"24 hour", "duration"),
        (b"ARR2016 pattern, 1", b"ARR2016 pattern, 2", "pattern"),
        (b"60.00", b"64.00", "storm area"),
        (b": Uniform", b": Spatial", "spatial pattern"),
        (b"100.00", b"101.00", "point rainfall depth"),
        (b": 0.00", b": 0.01", "pre-burst depth"),
        (b"80.00", b"81.00", "areal burst depth"),
    ):
        changed = b"\n".join((title, mode, native_comments.replace(field, wrong_value, 1) + body))
        archived.write_bytes(changed)
        with pytest.raises(ValueError, match=f"native {label} that differs from its saved event"):
            run_saved_ensemble(par, captured_storms=storms)
        assert archived.read_bytes() == changed
    archived.write_bytes(native_storm)

    (storms / "native_aep50_du30mintp1.stm").unlink()
    regenerated = run_saved_ensemble(par, captured_storms=storms)
    assert regenerated.succeeded
    assert regenerated.outcomes[0].hydrographs != report.outcomes[0].hydrographs
    assert regenerated.outcomes[0].source_file_hashes != report.outcomes[0].source_file_hashes

    (storms / "native_aep50_du1080mintp1.stm").unlink()
    with pytest.raises(ValueError, match="Missing captured DESIGN storm aep50pct-1080min-tp1"):
        run_saved_ensemble(par, captured_storms=storms)


def test_saved_filtered_point_ensemble_carries_preburst_depth_to_missing_duration(tmp_path: Path) -> None:
    records = (
        _saved_spatial_design_bytes(
            10,
            changes={
                2: "3",
                14: "3 8 4 6 1 200 1 64.50",
                527: "F 11",
                531: "depth.csv",
                532: "data.txt",
                534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
                535: "patterns.csv",
                536: "STANDARDAREA 1",
            },
        )
        .decode()
        .splitlines()
    )
    records.insert(528, "105.00")
    spatial = records[527:529]
    defaults = [" ".join(("100.00",) * 10), "100.00"]
    records[543:572] = spatial * 17 + defaults * 12
    par = tmp_path / "filtered-point.par"
    par.write_text("\n".join(records), encoding="ascii")
    catg = _intermediate_direct_catg(11)
    (tmp_path / "catchment.catg").write_bytes(catg)
    source = (Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt").read_bytes()
    median = (
        b"[PREBURST]\nmin (h)\\AEP(%),50,20,10,5,2,1,\n"
        b"360 (6.0)," + b"5.0 (0.050)," * 6 + b"\n" + b"720 (12.0)," + b"4.0 (0.040)," * 6 + b"\n"
    )
    preamble, _, tail = source.partition(b"[PREBURST]")
    (tmp_path / "data.txt").write_bytes(preamble + median + b"[PREBURST_META]" + tail.split(b"[PREBURST_META]", 1)[1])
    axes = (60, 120, 180, 360, 540, 720)
    labels = "2EY,63.20%,50%,20%,10%,5%,2%,1%"
    ifd = ["IFD Design Rainfall Depth (mm)", f"Duration,Duration in min,{labels}"]
    ifd.extend(
        f"{minutes} min,{minutes}," + ",".join((str(depth),) * 8)
        for minutes, depth in zip(axes, (70, 90, 100, 120, 150, 180), strict=True)
    )
    (tmp_path / "depth.csv").write_text("\n".join(ifd), encoding="ascii")
    patterns = ["EventID,Duration,TimeStep,Region,AEP,Increments"]
    for duration, step in ((360, 15), (540, 30), (720, 30)):
        bins = duration // step
        wet = {index * bins // 4 for index in range(4)}
        weights = ",".join("25" if index in wet else "0" for index in range(bins))
        for band_index, band in enumerate(("frequent", "intermediate", "rare")):
            patterns.extend(
                f"{duration * 100 + band_index * 10 + i},{duration},{step},Synthetic Point Region,{band},{weights}"
                for i in range(1, 11)
            )
    (tmp_path / "patterns.csv").write_text("\n".join(patterns), encoding="ascii")
    output = tmp_path / "storms"
    assert saved_ensemble_main([str(par), str(output), "--stm-only"]) == 0
    cat = parse_catg(catg).model
    lower, middle = (
        bind_stm((output / f"aep1pct-{duration}min-tp21.stm").read_bytes(), cat).model for duration in (360, 540)
    )
    assert (lower.preburst_bins, middle.preburst_bins) == (16, 8)
    lower_depth, middle_depth = (
        storm.depths_mm[0] * sum(storm.percentages[: storm.preburst_bins]) / sum(storm.percentages)
        for storm in (lower, middle)
    )
    assert abs(lower_depth - middle_depth) < Decimal("0.07")
    assert middle_depth > 1


def _ensemble_inputs(
    tmp_path: Path, *, point: bool, multiple: bool, large_layout: bool
) -> tuple[Path, bytes, tuple[int, ...], bytes]:
    probability_selectors = "7 16" if large_layout else "9 16" if multiple else "7 7"
    duration_selectors = "6 21" if point else "19 26"
    records = (
        _saved_design_bytes(
            changes={
                2: "3",
                11: "1",
                14: f"{probability_selectors} {duration_selectors} 1 200 0 0.00",
                15: "ARR2016 EnsARR16",
                527: "T 7",
                528: " ".join(("100.00",) * 7),
                531: "ifd.csv",
                532: "data.txt",
                533: "1 0",
                534: "0.06 0.300 0.100 0.320 0.00012 0.65 0.0 0.0 -0.0003",
                535: "increments.csv",
                540: "0 0 0 0 1 1 0 0 0-999",
                **dict.fromkeys(range(543, 572), " ".join(("100.00",) * 7)),
            }
        )
        .decode()
        .splitlines()
    )
    records.pop(540)
    if large_layout:
        records[526:529] = ["T 11", " ".join(("100.00",) * 10), "100.00", records[528]]
        records[542:571] = [" ".join(("100.00",) * 10), "100.00"] * 29
    for line in range(23, 516):
        if (line - 21) % 5:
            records[line - 1] = f"{'100.000':>10}{'NaN':>10}"
    par = tmp_path / "ensemble.par"
    original = ("\r\n".join(records) + "\r\n").encode()
    par.write_bytes(original)
    area = b"35.00000" if large_layout else b"18.00000"
    catg = (
        _intermediate_direct_catg(11 if large_layout else 7)
        .replace(b"2.000000", area + b"0")
        .replace(b"2.00000,", area + b",")
    )
    (tmp_path / "catchment.catg").write_bytes(catg)
    arr_source = Path(__file__).parent / "fixtures" / "arr" / "2016-era-synthetic.txt"
    (tmp_path / "data.txt").write_bytes(arr_source.read_bytes())
    durations = (
        (10, 15, 20, 25, 30, 45, 60, 90, 120, 180, 270, 360, 540, 720, 1080, 1440)
        if point
        else (720, 1080, 1440, 1800, 2160, 2880, 4320, 5760)
    )
    probabilities = "12EY,6EY,4EY,3EY,2EY,63.20%,50%"
    if multiple:
        probabilities += ",0.5EY,20%,0.2EY,10%,5%,2%,1%,1 in 200,1 in 500"
    ifd = ["IFD Design Rainfall Depth (mm)", f"Duration,Duration in min,{probabilities}"]
    ifd.extend(
        f"{n} min,{n}," + ",".join(("80",) * (16 if multiple else 7))
        for n in (*range(1, 6 if point else 19), *durations)
    )
    ifd_data = "\n".join(ifd).encode()
    (tmp_path / "ifd.csv").write_bytes(ifd_data)
    header = (
        "EventID,Duration,TimeStep,Region,AEP,Increments"
        if point
        else "EventID,Duration,TimeStep,Region,Area,Increments"
    )
    bin_id = "500" if large_layout else "100"
    pattern_fields = "Synthetic Point Region,frequent" if point else f"Synthetic Areal Region,{bin_id}"
    increments = [header]
    for duration in durations:
        if duration != 1800:
            step = (5 if duration <= 960 else 15) if point else 60
            weights = ",".join(("100", *("0",) * (duration // step - 1)))
            fields = (
                (pattern_fields, "Synthetic Point Region,intermediate", "Synthetic Point Region,rare")
                if multiple and point
                else (pattern_fields,)
            )
            for group, fields_text in enumerate(fields):
                increments.extend(
                    f"{duration * 100 + group * 10 + i},{duration},{step},{fields_text},{weights}" for i in range(10)
                )
    pattern_data = "\n".join(increments).encode()
    (tmp_path / "increments.csv").write_bytes(pattern_data)
    return par, original, durations, catg


@pytest.mark.parametrize(
    ("point", "multiple", "large_layout"),
    [(False, False, False), (True, False, False), (True, True, False), (False, True, True)],
)
def test_saved_ensemble_rejoins_resources_and_runs_saved_axis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, point: bool, multiple: bool, large_layout: bool
) -> None:
    par, original, durations, catg = _ensemble_inputs(
        tmp_path, point=point, multiple=multiple, large_layout=large_layout
    )
    if multiple:
        events: list[str] = []

        def capture_events(_project: Path, requests: Iterable[object], **_kwargs: object) -> ProjectBatchReport:
            events.extend(request.event_id for request in requests if isinstance(request, ProjectEvent))
            return ProjectBatchReport(())

        monkeypatch.setattr("pyrorb.saved_ensemble.run_project_events", capture_events)
        run_saved_ensemble(par)
        first_by_probability = {
            True: (
                "aep50pct-720min-tp1",
                "aep0p5ey-720min-tp1",
                "aep20pct-720min-tp1",
                "aep0p2ey-720min-tp1",
                "aep10pct-720min-tp1",
                "aep5pct-720min-tp1",
                "aep2pct-720min-tp1",
                "aep1pct-720min-tp1",
                "aep1in200-720min-tp1",
                "aep1in500-720min-tp1",
            ),
            False: (
                "aep20pct-10min-tp1",
                "aep0p2ey-10min-tp1",
                "aep10pct-10min-tp11",
                "aep5pct-10min-tp11",
                "aep2pct-10min-tp21",
                "aep1pct-10min-tp21",
                "aep1in200-10min-tp21",
                "aep1in500-10min-tp21",
            ),
        }[large_layout]
        per_probability = 70 if large_layout else 160
        assert len(events) == len(first_by_probability) * per_probability
        assert tuple(events[::per_probability]) == first_by_probability
        return
    output_directory = tmp_path / "stm"
    assert saved_ensemble_main([str(par), str(output_directory), "--stm-only"]) == 0
    storm_files = tuple(output_directory.glob("*.stm"))
    assert len(storm_files) == (160 if point else 70)
    first = output_directory / f"aep50pct-{durations[0]}min-tp1.stm"
    storm = bind_stm(first.read_bytes(), parse_catg(catg).model).model
    assert storm.timestep_hours == (Decimal("0.08333") if point else Decimal("1.00000"))
    assert storm.calculation_increments == 200
    assert storm.percentages[0] == 100
    assert len(set(storm.depths_mm)) == 1
    with pytest.raises(SystemExit) as exc:
        saved_ensemble_main([str(par), str(output_directory), "--stm-only"])
    assert exc.value.code == 1
    assert len(tuple(output_directory.glob("*.stm"))) == len(storm_files)

    result = run_saved_ensemble(par)
    assert result.succeeded
    assert len(result.outcomes) == (160 if point else 70)
    assert result.outcomes[0].event_id == f"aep50pct-{durations[0]}min-tp1"
    assert result.outcomes[-1].event_id == f"aep50pct-{durations[-1]}min-tp10"
    assert all(len(event.physical_time_hours) == 201 for event in result.outcomes)
    assert max(result.outcomes[0].hydrographs[0].discharge_m3_s) > 0
    assert par.read_bytes() == original


@pytest.mark.parametrize(
    ("kc", "initial", "continuing"),
    [("10.000", "20.000", "2.000"), ("12.000", "24.000", "5.000")],
    ids=["legacy-control", "persisted-tuple"],
)
def test_saved_design_public_combined_preburst_matches_cmd_parameters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kc: str, initial: str, continuing: str
) -> None:
    """Compare parameter-source projections on approved public inputs, not native RORBwin results."""
    objects = Path(__file__).absolute().parent / "fixtures" / "regression-v1" / "native-cmd" / "objects"
    catg = objects / "5ca232d0ac52719458b39582f28b2634012325329345816f3b4daf74140bba07.catg"
    stm = objects / "4371d9e952d3ba6ea9cd7b226c2f2b19a9998bce4186aab83cf61de91a9ccc3b.stm"
    assert hashlib.sha256(catg.read_bytes()).hexdigest() == catg.stem
    assert hashlib.sha256(stm.read_bytes()).hexdigest() == stm.stem
    params = ParameterSet(
        "catchment.catg",
        "storm.stm",
        True,
        3,
        1,
        1,
        1,
        (RoutingValue(1, Decimal(kc), Decimal("0.800")),),
        (LossValue(1, 1, Decimal(initial), Decimal(continuing)),),
    )
    saved_bytes = _saved_design_bytes(changes={21: f"{kc} 0.800", 22: f"{initial} {continuing}"})
    ensemble_bytes = _saved_ensemble_design_bytes(kc=kc, initial=initial, continuing=continuing)
    outcomes: dict[str, EngineOutcome] = {}
    for label, data, kind in (
        ("saved", saved_bytes, "rorbwin_saved_par"),
        ("ensemble", ensemble_bytes, "rorbwin_saved_par"),
        ("cmd", serialize_cmd_par(params), "cmd_par"),
    ):
        par = tmp_path / f"{label}.par"
        par.write_bytes(data)
        target = tmp_path / f"{label}.json"
        _import(target, par, catchment=catg, storm=stm)
        loaded = load_project(target)
        assert loaded.parameter_source_kind == kind
        assert loaded.run.parameters == params
        assert loaded.run.storm.calculation_increments == 300
        assert loaded.run.storm.pattern_basis == "combined_preburst_percent"
        assert tuple(binding.staged.sha256 for binding in loaded.project.source_bindings) == (
            hashlib.sha256(data).hexdigest(),
            catg.stem,
            stm.stem,
        )
        result = run_engine_project(target, selection=EngineSelection.for_engine("python-cmd"))
        assert result.status == "computed_unvalidated", result.diagnostics
        assert result.native_parity_status == "not_assessed"
        outcomes[label] = result

    saved = outcomes["saved"]
    cmd = outcomes["cmd"]
    assert saved.model_sha256 == cmd.model_sha256
    assert saved.hydrographs == cmd.hydrographs
    assert saved.physical_time_hours == cmd.physical_time_hours
    ensemble = outcomes["ensemble"]
    assert ensemble.model_sha256 == saved.model_sha256
    assert ensemble.hydrographs == saved.hydrographs
    assert ensemble.physical_time_hours == saved.physical_time_hours
    assert tuple(map(Decimal, saved.physical_time_hours)) == tuple(i * Decimal("0.5") for i in range(301))
    assert saved.requested_print_ids == ("print_1",)
    assert len(saved.hydrographs) == 1
    discharge = saved.hydrographs[0].discharge_m3_s
    assert len(discharge) == 301
    assert max(discharge) > 0

    # Full deterministic diagnostic receipt for source/installed-wheel comparison.
    # This is a new Python projection, never a saved native or scientific acceptance result.
    receipt = {
        "scope": "authored_saved_par_public_inputs",
        "parameter_tuple": [kc, "0.800", initial, continuing],
        "catg_sha256": catg.stem,
        "stm_sha256": stm.stem,
        "saved_par_sha256": hashlib.sha256(saved_bytes).hexdigest(),
        "ensemble_par_sha256": hashlib.sha256(ensemble_bytes).hexdigest(),
        "model_sha256": saved.model_sha256,
        "implementation_revision": saved.implementation_revision,
        "engine": saved.effective_selection.engine,
        "profile": saved.effective_selection.numerical_profile,
        "status": saved.status,
        "print_id": saved.hydrographs[0].print_id,
        "physical_time_hours": saved.physical_time_hours,
        "q_hex": [value.hex() for value in discharge],
    }
    with capsys.disabled():
        print("saved-par-public-projection: " + json.dumps(receipt, sort_keys=True))


def test_generated_ensemble_roundtrip_edit_and_relocate(tmp_path: Path) -> None:
    par, raw, _, _ = _ensemble_inputs(tmp_path, point=False, multiple=False, large_layout=False)
    direct = run_saved_ensemble(par)
    staged = tmp_path / "staged"
    assert saved_ensemble_main([str(par), str(staged), "--import-project"]) == 0
    source = staged / "project.json"
    original = load_project(source)
    assert original.project.generation is not None
    assert (staged / "original.par").read_bytes() == raw == par.read_bytes()
    with pytest.raises(FileExistsError):
        import_saved_ensemble(par, staged)
    par.unlink()
    replay = run_ensemble_project(source)
    assert len(replay.outcomes) == 70
    for before, after in zip(direct.outcomes, replay.outcomes, strict=True):
        assert replace(before, project_sha256=after.project_sha256) == after
    edited = staged / "edited.json"
    retained = original.project.generation.event_ids[:2]
    write_project(
        edited,
        replace(
            original.project, identifier="scenario", generation=replace(original.project.generation, event_ids=retained)
        ),
    )
    assert not compare_project_files(source, edited).configuration_equal
    location = tmp_path / "moved"
    location.mkdir()
    target = location / "scenario.json"
    params = original.run.parameters
    routing = (replace(params.routing[0], kc=Decimal("5.25")),)
    save_project_as(edited, target, effective_run=replace(original.run, parameters=replace(params, routing=routing)))
    shutil.rmtree(staged)
    updated = run_ensemble_project(target)
    assert updated.succeeded
    assert tuple(item.event_id for item in updated.outcomes) == retained
    assert updated.outcomes[0].hydrographs != direct.outcomes[0].hydrographs
    assert run_ensemble_project(target) == updated
    assert saved_ensemble_main([str(target), str(location / "results"), "--project"]) == 0
    bad = location / "bad.json"
    write_project(
        bad, replace(original.project, generation=replace(original.project.generation, event_ids=("Unknown",)))
    )
    with pytest.raises(ValueError, match="subset"):
        run_ensemble_project(bad)
    changed = location / "changed.json"
    save_project_as(
        target,
        changed,
        effective_run=replace(original.run, storm=replace(original.run.storm, calculation_increments=400)),
    )
    with pytest.raises(ProjectError, match="Only routing"):
        run_ensemble_project(changed)
    (location / "patterns.csv").unlink()
    with pytest.raises(ProjectError, match="Missing project source"):
        run_ensemble_project(target)


def test_generated_mc_project_roundtrip_and_seed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    par, raw, _ = _saved_mc_inputs(tmp_path)
    direct = tuple(iter_saved_monte_carlo(par, seed=47, samples_per_division=1, division_count=2))
    staged = tmp_path / "staged"
    assert (
        saved_mc_main(
            [
                str(par),
                "--seed",
                "47",
                "--divisions",
                "2",
                "--samples-per-division",
                "1",
                "--import-project",
                str(staged),
            ]
        )
        == 0
    )
    path = staged / "project.json"
    assert (staged / "original.par").read_bytes() == raw == par.read_bytes()
    par.unlink()
    rows = tuple(iter_monte_carlo_project(path))
    assert len(rows) == 10
    for before, after in zip(direct, rows, strict=True):
        assert replace(before, outcome=replace(before.outcome, project_sha256=after.outcome.project_sha256)) == after
    assert saved_mc_main([str(path), "--project"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 10
    project = load_project(path).project
    assert project.generation is not None
    edited = staged / "edited.json"
    write_project(edited, replace(project, generation=replace(project.generation, seed=48)))
    changed = tuple(iter_monte_carlo_project(edited))
    assert changed == tuple(iter_monte_carlo_project(edited))
    assert changed[0].sample != rows[0].sample
    assert changed[0].outcome.source_file_hashes == rows[0].outcome.source_file_hashes
    with pytest.raises(SystemExit) as exc:
        saved_mc_main([str(edited), "--project", "--seed", "123"])
    assert exc.value.code == 2
    with pytest.raises(ProjectError, match="Monte Carlo"):
        replace(project.generation, division_count=True)
    (staged / "ifd.csv").write_bytes(b"tampered")
    with pytest.raises(ProjectError, match="SHA-256 mismatch"):
        tuple(iter_monte_carlo_project(edited))


def test_generated_mc_summary_binds_routing_edits(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    par, _, _ = _saved_mc_inputs(tmp_path)
    original = import_saved_monte_carlo(par, tmp_path / "baseline", seed=47, samples_per_division=1, division_count=2)
    base = load_project(original)
    params = base.run.parameters
    routing = tuple(replace(row, kc=row.kc * Decimal("1.5")) for row in params.routing)
    changed = tmp_path / "edited" / "project.json"
    changed.parent.mkdir()
    save_project_as(original, changed, effective_run=replace(base.run, parameters=replace(params, routing=routing)))
    plans: list[list[str]] = []
    for path in (original, changed):
        result = saved_mc_main([str(path), "--project", "--frequency-summary"])
        summary = json.loads(capsys.readouterr().out)
        assert result == int(summary["status"] != "computed_unvalidated")
        assert summary["project_id"] == base.project.identifier
        assert summary["project_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        plans.append([row["plan_sha256"] for row in summary["durations"]])
    assert original.read_bytes() != changed.read_bytes()
    assert len(plans[0]) == 5
    assert plans[0] == plans[1]


def test_generated_mc_unresolved_dependency_and_failed_import(tmp_path: Path) -> None:
    par, _, _ = _saved_mc_inputs(tmp_path)
    staged = tmp_path / "staged"
    (tmp_path / "patterns.csv").unlink()
    with pytest.raises(ProjectError, match="Cannot read project source"):
        import_saved_monte_carlo(par, staged, seed=1, samples_per_division=1, division_count=2)
    assert not staged.exists()
    (tmp_path / "patterns.csv").write_bytes(b"invalid")
    with pytest.raises(ValueError, match=r"(?i)pattern|header|csv"):
        import_saved_monte_carlo(par, staged, seed=1, samples_per_division=1, division_count=2)
    assert not staged.exists()


def test_both_missing_references_report_search_paths_and_recover(tmp_path: Path) -> None:
    par, cat, stm, run = _inputs(tmp_path / "old", cat_reference="gone.catg", storm_reference="gone.stm")
    target = tmp_path / "model.json"
    base = tmp_path / "moved inputs"
    base.mkdir()
    with pytest.raises(ProjectError) as failure:
        _import(target, par, base_directory=base)
    for role, name in (("catchment", "gone.catg"), ("storm", "gone.stm")):
        assert repr(str(base / name)) in str(failure.value)
        assert f"--{role} FILE" in str(failure.value)
    assert not target.exists()
    assert not (tmp_path / "sources").exists()
    _import(target, par, catchment=cat, storm=stm)
    assert load_project(target).run == run


def test_relocated_reach_edit_matches_reimported_catg(tmp_path: Path) -> None:
    par, cat, _, run = _inputs(tmp_path / "inputs")
    source = tmp_path / "original.json"
    _import(source, par)
    original = cat.read_bytes()
    edited = replace(run.catchment, reaches=(replace(run.catchment.reaches[0], length_km=Decimal("4.125")),))
    moved = tmp_path / "relocated"
    moved.mkdir()
    target = moved / "edited.json"
    save_project_as(source, target, effective_run=replace(run, catchment=edited))
    exported = tmp_path / "edited.catg"
    exported.write_bytes(serialize_catg(edited, source=parse_catg(original)))
    restored = tmp_path / "restored.json"
    _import(restored, par, catchment=exported)
    assert cat.read_bytes() == original
    shutil.rmtree(par.parent)
    assert load_project(target).run == load_project(restored).run == replace(run, catchment=edited)
    left, right = run_engine_project(target), run_engine_project(restored)
    assert left.status == right.status == "computed_unvalidated"
    assert left.hydrographs == right.hydrographs
    assert left.physical_time_hours == right.physical_time_hours
