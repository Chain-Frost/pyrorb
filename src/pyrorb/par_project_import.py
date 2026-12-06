"""PAR-led, byte-preserving source discovery and explicit path selection.

Source location is a one-time import decision. Saved projects refer only to
staged hash-pinned files, never old source trees or guessed drive mappings.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Literal

from .engine_types import EngineSelection
from .rorb_codec import Dialect, FormatProblem, bind_stm, parse_catg, parse_cmd_par
from .rorb_model import LossValue, ParameterSet, RoutingValue, RunModel
from .rorb_par import inspect_par_bytes

if TYPE_CHECKING:
    from .project_json import Project, RainfallProfile

ParameterSourceKind = Literal["cmd_par", "rorbwin_saved_par"]
InputRole = Literal["parameters", "catchment", "storm"]
InputOrigin = Literal["explicit", "embedded", "override"]
SelectedSource = tuple[InputRole, str, str, InputOrigin, Path, bytes]


def resolve_par_reference_path(token: str, *, role: str, base: Path, override_flag: str) -> Path:
    """Resolve a token deliberately, without foreign drive mapping or CWD search."""
    from .project_json import ProjectError  # noqa: PLC0415 -- import boundary avoids cycle

    value = token.strip()
    if len(value) >= 2 and value[0] in {"'", '"'} and value[-1] == value[0]:
        value = value[1:-1]
    elif value.startswith(("'", '"')) or value.endswith(("'", '"')):
        message = f"Unbalanced quotes in {role} reference {token!r}; use {override_flag}"
        raise ProjectError(message)
    if not value or any(ord(char) < 32 for char in value):
        message = f"Invalid {role} reference {token!r}; use {override_flag}"
        raise ProjectError(message)
    windows = PureWindowsPath(value)
    if windows.drive:
        if os.name != "nt":
            message = (
                f"{role} reference {token!r} is an unresolved foreign Windows drive/UNC path; "
                f"use {override_flag} with a local file"
            )
            raise ProjectError(message)
        if not windows.is_absolute():
            message = f"Drive-relative {role} reference {token!r} is ambiguous; use {override_flag}"
            raise ProjectError(message)
    elif value.startswith("\\") and os.name != "nt":
        message = f"Windows-rooted {role} reference {token!r} is ambiguous; use {override_flag}"
        raise ProjectError(message)
    local = Path(value if os.name == "nt" else value.replace("\\", "/"))
    return local.absolute() if local.is_absolute() else (base / local).absolute()


def _selected_input(
    role: Literal["catchment", "storm"], declared: str, explicit: Path | None, base: Path
) -> SelectedSource:
    from .project_json import ProjectError, read_bounded_source_bytes  # noqa: PLC0415 -- filesystem adapter boundary

    selected = str(explicit) if explicit is not None else declared
    origin: InputOrigin = "override" if explicit is not None else "embedded"
    flag = f"--{role}"
    path = resolve_par_reference_path(selected, role=role, base=base, override_flag=flag)
    if not path.is_file():
        message = (
            f"Missing {role} input: declared {declared!r}, selected {selected!r}. "
            f"Provide {flag} FILE to override the PAR reference."
        )
        raise ProjectError(message)
    try:
        contents = read_bounded_source_bytes(path)
    except ProjectError as exc:
        message = f"Cannot read {role} input: declared {declared!r}, selected {selected!r}; use {flag} FILE: {exc}"
        raise ProjectError(message) from exc
    suffixes = (".catg", ".cat") if role == "catchment" else (".stm",)
    if path.suffix.lower() not in suffixes:
        message = f"Unsupported {role} input type {path.suffix!r}: {selected!r}; use {flag} FILE"
        raise ProjectError(message)
    return role, declared, selected, origin, path, contents


def _create_staged_directory(root: Path, destination: Path) -> Path:
    from .project_json import ProjectError  # noqa: PLC0415 -- filesystem adapter boundary

    staged_dir = root / "sources" / destination.stem
    if staged_dir.parent.is_symlink() or staged_dir.exists() or staged_dir.is_symlink():
        message = f"Unsafe or occupied staged source directory: {staged_dir}"
        raise ProjectError(message)
    staged_dir.mkdir(parents=True)
    if not staged_dir.resolve(strict=True).is_relative_to(root.resolve(strict=True)):
        message = f"Staged source directory escapes project destination: {staged_dir}"
        staged_dir.rmdir()
        raise ProjectError(message)
    return staged_dir


def _stage_selected(
    root: Path,
    destination: Path,
    selected: list[SelectedSource],
    *,
    identifier: str,
    rainfall_profile: RainfallProfile,
    engine: EngineSelection,
) -> Project:
    from .project_json import (  # noqa: PLC0415 -- typed project model is the shared project boundary
        LegacyRunFiles,
        Project,
        SourceBinding,
        SourceFile,
        validate_portable_source_path,
    )

    records: list[tuple[SelectedSource, SourceFile]] = []
    for source in selected:
        role, _, _, _, path, raw = source
        suffix = ".par" if role == "parameters" else path.suffix.lower()
        relative = f"sources/{destination.stem}/{role}{suffix}"
        validate_portable_source_path(relative)
        pinned = SourceFile(relative, hashlib.sha256(raw).hexdigest())
        records.append((source, pinned))

    model_sources = LegacyRunFiles(records[0][1], records[1][1], records[2][1])
    bindings = tuple(
        SourceBinding(role, declared, selected_name, origin, str(path), pinned)
        for (role, declared, selected_name, origin, path, _), pinned in records
    )
    project = Project(identifier, rainfall_profile, model_sources, engine=engine, source_bindings=bindings)
    stage_dir = _create_staged_directory(root, destination)
    try:
        for source, pinned in records:
            with (root / pinned.path).open("xb") as output:
                output.write(source[-1])
    except OSError:
        for _, pinned in records:
            (root / pinned.path).unlink(missing_ok=True)
        stage_dir.rmdir()
        raise
    return project


def read_project_parameters(
    data: bytes, *, source_path: Path | None = None
) -> tuple[ParameterSet, ParameterSourceKind, int | None]:
    """Resolve the supported PAR dialect to the common typed parameter model."""
    from .project_json import ProjectError  # noqa: PLC0415 -- filesystem adapter boundary

    inspection = inspect_par_bytes(data, source_path=source_path)
    original = inspection.parameters
    if inspection.status != "parsed" or original is None:
        diagnostic = inspection.diagnostics[0]
        message = f"Cannot import parameters: {inspection.kind} ({diagnostic.code}): {diagnostic.message}"
        raise ProjectError(message)
    try:
        if inspection.kind == "cmd_par":
            return parse_cmd_par(data).model, "cmd_par", None
        if inspection.kind == "rorbwin_saved_par":
            return (
                ParameterSet(
                    original.catchment_reference,
                    original.storm_reference,
                    original.lumped_kc,
                    original.verbosity,
                    original.loss_model,
                    original.num_isa,
                    original.num_bursts,
                    tuple(RoutingValue(item.isa, item.kc, item.m) for item in original.routing),
                    tuple(
                        LossValue(item.isa, item.burst, item.initial_loss_mm, item.continuing)
                        for item in original.losses
                    ),
                ),
                "rorbwin_saved_par",
                original.saved_spatial_subareas,
            )
    except (FormatProblem, TypeError, ValueError) as exc:
        message = f"Cannot import supported {inspection.kind}: {exc}"
        raise ProjectError(message) from exc
    message = f"Unsupported project parameter dialect: {inspection.kind}"
    raise ProjectError(message)


def bind_project_inputs_with_dialect(
    parameters: ParameterSet,
    source_kind: ParameterSourceKind,
    catchment_data: bytes,
    storm_data: bytes,
    *,
    saved_spatial_subareas: int | None = None,
) -> tuple[RunModel, Dialect]:
    """Bind immutable inputs and retain their catchment wire dialect for engine admission."""
    catchment = parse_catg(catchment_data)
    storm = bind_stm(storm_data, catchment.model).model
    if source_kind == "rorbwin_saved_par":
        if not parameters.lumped_kc and (
            len(catchment.model.subareas) != 11 or not storm.interval_depths_mm or len(storm.observations) != 3
        ):
            message = "Saved interstation DESIGN requires 11 CATG subareas and three observed series in the direct STM"
            raise ValueError(message)
        if parameters.lumped_kc and saved_spatial_subareas is None and len(catchment.model.subareas) != 5:
            message = "Saved RORBwin supplied DESIGN profile requires the characterised five-subarea catchment"
            raise ValueError(message)
        if saved_spatial_subareas == 6 and (
            len(catchment.model.subareas) != 6 or not storm.interval_depths_mm or storm.mode != "FIT"
        ):
            message = "Saved direct FIT requires six CATG subareas and its observed FIT STM"
            raise ValueError(message)
        if saved_spatial_subareas in (9, 10) and (
            len(catchment.model.subareas) != saved_spatial_subareas
            or catchment.model.unprinted_outlet_node is None
            or len(catchment.model.print_locations) != 1
            or not storm.interval_depths_mm
            or bool(storm.observations)
            or storm.mode != "DESIGN"
        ):
            message = (
                f"Saved spatial DESIGN requires {saved_spatial_subareas} CATG subareas, one intermediate print, "
                "an unprinted outlet and a supplied direct-depth DESIGN STM"
            )
            raise ValueError(message)
    return RunModel(parameters, catchment.model, storm), catchment.dialect


def import_from_par(
    target: Path,
    *,
    identifier: str,
    rainfall_profile: RainfallProfile,
    parameters: Path,
    catchment: Path | None,
    storm: Path | None,
    base_directory: Path | None,
    engine: EngineSelection | None = None,
) -> Project:
    """Inspect PAR, choose its complete input closure, then stage exact bytes."""
    from .project_json import (  # noqa: PLC0415 -- entrypoint defines project model
        ProjectError,
        read_bounded_source_bytes,
    )

    destination = target.absolute()
    root = destination.parent
    if not root.is_dir():
        message = f"Project destination directory does not exist: {root}"
        raise ProjectError(message)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    par_path = parameters.absolute()
    par_data = read_bounded_source_bytes(par_path)
    params, source_kind, saved_spatial_subareas = read_project_parameters(par_data, source_path=par_path)

    base = par_path.parent if base_directory is None else base_directory.absolute()
    if not base.is_dir():
        message = f"PAR reference base directory does not exist: {base}"
        raise ProjectError(message)
    selected: list[SelectedSource] = [
        ("parameters", str(parameters), str(parameters), "explicit", par_path, par_data),
        _selected_input("catchment", params.catchment_reference, catchment, base),
        _selected_input("storm", params.storm_reference, storm, base),
    ]
    try:
        bind_project_inputs_with_dialect(
            params, source_kind, selected[1][-1], selected[2][-1], saved_spatial_subareas=saved_spatial_subareas
        )
    except (FormatProblem, TypeError, ValueError) as exc:
        message = f"Selected PAR/CATG/STM inputs cannot form a supported run: {exc}"
        raise ProjectError(message) from exc
    return _stage_selected(
        root,
        destination,
        selected,
        identifier=identifier,
        rainfall_profile=rainfall_profile,
        engine=EngineSelection() if engine is None else engine,
    )
