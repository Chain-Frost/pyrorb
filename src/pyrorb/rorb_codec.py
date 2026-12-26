"""Evidence-limited RORB_CMD, RORB_GE and DESIGN parse/serialise boundaries.

Parse functions are pure and preserve original source bytes. Canonical emitters
operate only on validated typed models and never promise native compatibility.
"""

from __future__ import annotations

from pathlib import Path

from ._codec.catg import CatgWriterLossError, parse_catg, render_catg_with_graphics, serialize_catg
from ._codec.computational import S2Payload, to_s2_payload
from ._codec.par import parse_cmd_par, serialize_cmd_par
from ._codec.source import (
    Dialect,
    FormatProblem,
    ParsedDocument,
    RorbFormatError,
    SourceDocument,
    SourceSpan,
    Status,
    T,
    original_bytes,
)
from ._codec.source import problem as _problem
from ._codec.stm import (
    bind_stm,
    parse_design_stm,
    parse_direct_design_stm,
    parse_stm,
    serialize_design_stm,
    serialize_direct_design_stm,
)
from ._output import write_new_file
from .rorb_documents import RorbSource, decimal_number
from .rorb_model import (
    MAX_FIXED_OUTLETS,
    MAX_TRANSLATION_INCREMENTS,
    CatchmentModel,
    ChannelIOFormula,
    ChannelIOTable,
    ControlCode,
    ControlStep,
    DirectDepthStorm,
    FractionalControlCode,
    FreeWeir,
    InitialStorageElevation,
    LossValue,
    ObservedHydrograph,
    ParameterSet,
    PatternBasis,
    PipeOutlet,
    PrescribedHydrograph,
    PrintLocation,
    Reach,
    ReachMode,
    ReachType,
    RoutingValue,
    RunModel,
    Storage,
    StorageElevationFormula,
    StorageElevationTable,
    StormModel,
    SubArea,
    VolumeDrawdown,
    matches_filtered_dry_burst,
)
from .rorb_par import inspect_cmd_parameters

# Keep domain types and inspectors previously importable from this module.
__all__ = [
    "MAX_FIXED_OUTLETS",
    "MAX_TRANSLATION_INCREMENTS",
    "CatchmentModel",
    "CatgWriterLossError",
    "ChannelIOFormula",
    "ChannelIOTable",
    "ControlCode",
    "ControlStep",
    "Dialect",
    "DirectDepthStorm",
    "FormatProblem",
    "FractionalControlCode",
    "FreeWeir",
    "InitialStorageElevation",
    "LossValue",
    "ObservedHydrograph",
    "ParameterSet",
    "ParsedDocument",
    "PatternBasis",
    "PipeOutlet",
    "PrescribedHydrograph",
    "PrintLocation",
    "Reach",
    "ReachMode",
    "ReachType",
    "RorbFormatError",
    "RorbSource",
    "RoutingValue",
    "RunModel",
    "S2Payload",
    "SourceDocument",
    "SourceSpan",
    "Status",
    "Storage",
    "StorageElevationFormula",
    "StorageElevationTable",
    "StormModel",
    "SubArea",
    "T",
    "VolumeDrawdown",
    "bind_stm",
    "decimal_number",
    "inspect_cmd_parameters",
    "matches_filtered_dry_burst",
    "original_bytes",
    "parse_bytes",
    "parse_catg",
    "parse_cmd_par",
    "parse_design_stm",
    "parse_direct_design_stm",
    "parse_stm",
    "read_file",
    "render_catg_with_graphics",
    "serialize_catg",
    "serialize_cmd_par",
    "serialize_design_stm",
    "serialize_direct_design_stm",
    "to_s2_payload",
    "write_new",
]


def is_graphical_cat(data: bytes) -> bool:
    """Identify a graphical .cat source while excluding legacy computational CAT files."""
    return b"C RORB_GE " in data[:1024]


def parse_bytes(
    data: bytes, suffix: str
) -> (
    ParsedDocument[ParameterSet]
    | ParsedDocument[CatchmentModel]
    | ParsedDocument[StormModel]
    | ParsedDocument[DirectDepthStorm]
):
    """Content parser; suffix is only a declared dialect selection."""
    extension = suffix.lower().lstrip(".")
    if extension == "par":
        return parse_cmd_par(data)
    if extension == "catg" or (extension == "cat" and is_graphical_cat(data)):
        return parse_catg(data)
    if extension == "stm":
        return parse_stm(data)
    message = f"Uncharacterised RORB input dialect: {extension}"
    raise _problem(message, unsupported=True)


def read_file(
    path: Path,
) -> (
    ParsedDocument[ParameterSet]
    | ParsedDocument[CatchmentModel]
    | ParsedDocument[StormModel]
    | ParsedDocument[DirectDepthStorm]
):
    """Opt-in, read-only filesystem adapter. References in a .par are never followed."""
    return parse_bytes(path.read_bytes(), path.suffix)


def write_new(path: Path, data: bytes) -> None:
    """No-clobber explicit output adapter. Never follows source references."""
    write_new_file(path, data)
