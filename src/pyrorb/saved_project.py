"""Pin generated-mode inputs to a relocatable JSON project without translating PAR selectors."""

from __future__ import annotations

import hashlib
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, TypedDict

from .par_project_import import resolve_par_reference_path
from .project_json import (
    AssetRole,
    EmbeddedRun,
    ExternalAsset,
    LoadedProject,
    ProjectError,
    SavedGeneration,
    SourceFile,
    load_project,
    read_bounded_source_bytes,
    write_project,
)
from .rorb_codec import SourceDocument
from .rorb_readers.parameter_reader import parse_saved_ensemble_settings, parse_saved_monte_carlo_settings

_ASSETS: tuple[tuple[str, AssetRole, str], ...] = (
    ("parameters", "reference", "original.par"),
    ("catchment", "reference", "catchment.catg"),
    ("ifd", "rainfall", "ifd.csv"),
    ("data_hub", "rainfall", "data.txt"),
    ("patterns", "temporal-pattern", "patterns.csv"),
)
GenerationMode = Literal["ensemble", "monte_carlo"]


class SavedDependencies(TypedDict):
    catchment: Path
    ifd: Path
    data_hub: Path
    patterns: Path


def read_saved_dependency(par: Path, reference: str, override: Path | None, role: str) -> bytes:
    """Read an active saved reference or its explicit relocation override."""
    path = (
        override.absolute()
        if override is not None
        else resolve_par_reference_path(reference, role=role, base=par.parent, override_flag=f"--{role}")
    )
    return read_bounded_source_bytes(path)


@dataclass(frozen=True, slots=True)
class GeneratedSources:
    directory: Path
    assets: tuple[ExternalAsset, ...]

    @property
    def parameters(self) -> Path:
        return self.directory / self.assets[0].source.path

    @property
    def dependencies(self) -> SavedDependencies:
        cat, ifd, hub, patterns = (self.directory / asset.source.path for asset in self.assets[1:])
        return SavedDependencies(catchment=cat, ifd=ifd, data_hub=hub, patterns=patterns)

    def save(self, baseline: LoadedProject, generation: SavedGeneration) -> Path:
        """Persist only after the existing saved workflow has validated every input."""
        _check_hashes(baseline, self.assets)
        project = replace(baseline.project, assets=self.assets, generation=generation)
        destination = self.directory / "project.json"
        write_project(destination, project)
        return destination


def _check_hashes(baseline: LoadedProject, assets: tuple[ExternalAsset, ...]) -> None:
    if baseline.file_hashes != tuple((item.identifier, item.source.sha256) for item in assets):
        message = "Generated source hash does not match the bytes used for preparation"
        raise ProjectError(message)


@contextmanager
def stage_generation(
    parameters: Path,
    directory: Path,
    mode: GenerationMode,
    *,
    catchment: Path | None,
    ifd: Path | None,
    data_hub: Path | None,
    patterns: Path | None,
) -> Generator[GeneratedSources, None, None]:
    """Stage only the five active assets. Never guess paths for inactive entries."""
    raw = read_bounded_source_bytes(parameters)
    lines = SourceDocument.from_bytes(raw).lines
    settings = parse_saved_ensemble_settings(lines) if mode == "ensemble" else parse_saved_monte_carlo_settings(lines)
    if mode == "ensemble" and getattr(settings, "captured_storms_required", False):
        message = "Captured-storm ensembles cannot be imported as generated scenarios"
        raise NotImplementedError(message)
    data = (
        raw,
        read_saved_dependency(parameters, settings.catchment_reference, catchment, "catchment"),
        read_saved_dependency(parameters, settings.ifd_reference, ifd, "ifd"),
        read_saved_dependency(parameters, settings.data_hub_reference, data_hub, "data-hub"),
        read_saved_dependency(parameters, settings.pattern_reference, patterns, "patterns"),
    )
    assets = tuple(
        ExternalAsset(key, role, "saved-arr2016", SourceFile(name, hashlib.sha256(content).hexdigest()))
        for (key, role, name), content in zip(_ASSETS, data, strict=True)
    )
    created: list[Path] = []
    directory.mkdir()
    try:
        for asset, content in zip(assets, data, strict=True):
            path = directory / asset.source.path
            with path.open("xb") as stream:
                created.append(path)
                stream.write(content)
        yield GeneratedSources(directory, assets)
    except (OSError, ValueError, NotImplementedError):
        for path in created:
            path.unlink(missing_ok=True)
        if not any(directory.iterdir()):
            directory.rmdir()
        raise


def reopen_generation(path: Path, mode: GenerationMode) -> tuple[LoadedProject, SavedGeneration, GeneratedSources]:
    loaded = load_project(path)
    generation = loaded.project.generation
    assets = loaded.project.assets
    if (
        generation is None
        or generation.mode != mode
        or tuple((item.identifier, item.role, item.data_profile) for item in assets)
        != tuple((key, role, "saved-arr2016") for key, role, _ in _ASSETS)
    ):
        message = f"Expected a saved {mode} project with all five active assets in source order"
        raise ProjectError(message)
    return loaded, generation, GeneratedSources(path.absolute().parent, assets)


def apply_generated_edits(baseline: LoadedProject, edited: LoadedProject) -> LoadedProject:
    """Allow only the canonical routing and loss rows to change in the seed model."""
    _check_hashes(baseline, edited.project.assets)
    parameters = edited.run.parameters
    allowed = replace(baseline.run.parameters, routing=parameters.routing, losses=parameters.losses)
    if replace(baseline.run, parameters=allowed) != edited.run:
        message = "Only routing and loss rows may be edited in a generated project's embedded model"
        raise ProjectError(message)
    if (
        edited.project.generation is not None
        and edited.project.generation.mode == "monte_carlo"
        and len({(row.initial_loss_mm, row.continuing) for row in allowed.losses}) != 1
    ):
        message = "Saved Monte Carlo requires shared loss settings across all ISAs"
        raise ProjectError(message)
    # The saved loader has now consumed the verified rainfall assets. Keep its
    # role hashes and dialect, with the complete edited JSON as project identity.
    effective = replace(baseline.project, identifier=edited.project.identifier, model_source=EmbeddedRun(edited.run))
    return replace(baseline, project=effective, run=edited.run, original_json_bytes=edited.original_json_bytes)
