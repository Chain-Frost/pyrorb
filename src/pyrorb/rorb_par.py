"""Separate read-only CMD and bounded RORBwin saved-parameter inspection."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

from .rorb_documents import (
    Diagnostic,
    Inspection,
    LossParameter,
    ParameterModel,
    RorbSource,
    RoutingParameter,
    SourceField,
    decimal_number,
    positive_integer,
)
from .rorb_readers.parameter_reader import (
    parse_supplied_design_settings,
    read_saved_settings,
    recognises_rorbwin_saved_par,
    resembles_saved_settings,
    resembles_supplied_design,
    resembles_supplied_ensemble_design,
    resembles_supplied_fit,
    resembles_supplied_interstation_design,
)
from .rorb_readers.reader_types import RorbDocument


@dataclass(slots=True)
class _Cursor:
    source: RorbSource
    position: int = 1
    record_line: int = 1
    fields: tuple[SourceField, ...] = ()

    def take(self, label: str) -> SourceField:
        self.record_line = self.position + 1
        if self.position >= len(self.source.lines) - 1:
            message = f"Missing {label} record at line {self.position + 1}"
            raise ValueError(message)
        line = self.source.lines[self.position]
        self.position += 1
        if len(line) < 11 or line[:10].strip().casefold() != label.casefold():
            message = f"Expected {label!r} field at line {self.record_line}, columns 1-10"
            raise ValueError(message)
        field = SourceField(self.record_line, line[:10], line[10:].strip(), line)
        self.fields = (*self.fields, field)
        if not field.value:
            message = f"Empty {label} value at line {self.record_line}"
            raise ValueError(message)
        return field

    def isa(self, expected: int) -> SourceField:
        self.record_line = self.position + 1
        if self.position >= len(self.source.lines) - 1:
            message = f"Missing ISA {expected} record at line {self.position + 1}"
            raise ValueError(message)
        prefix = self.source.lines[self.position][:10].strip()
        match = re.fullmatch(r"ISA\s+(\d+)\s*:", prefix, flags=re.IGNORECASE)
        if match is None or int(match[1]) != expected:
            message = f"Expected ISA {expected} at line {self.position + 1}; found {prefix!r}"
            raise ValueError(message)
        return self.take(self.source.lines[self.position][:10].strip())


def _pair(field: SourceField) -> tuple[Decimal, Decimal]:
    values = field.value.split(",")
    if len(values) != 2:
        message = f"Expected exactly two comma-separated values at line {field.line}"
        raise ValueError(message)
    return decimal_number(values[0].strip()), decimal_number(values[1].strip())


def _parse(cursor: _Cursor) -> ParameterModel:
    catchment = cursor.take("Cat file :").value
    storm = cursor.take("Stm file :").value
    flag = cursor.take("Lumped kc:").value.upper()
    if flag not in {"T", "F"}:
        message = "Lumped kc flag must be T or F"
        raise ValueError(message)
    lumped = flag == "T"
    verbosity = positive_integer(cursor.take("Verbosity:").value)
    if verbosity not in (1, 2, 3):
        message = "Verbosity must be 1, 2 or 3"
        raise ValueError(message)
    loss_model = positive_integer(cursor.take("Lossmodel:").value)
    if loss_model not in (1, 2):
        message = f"Unsupported loss-model flag {loss_model}"
        raise NotImplementedError(message)
    isa_count = positive_integer(cursor.take("Num ISA  :").value)
    routing: list[RoutingParameter] = []
    for index in range(1, (1 if lumped else isa_count) + 1):
        field = cursor.isa(index)
        kc, m = _pair(field)
        if kc <= 0 or m <= 0:
            message = f"kc and m must be positive at line {field.line}"
            raise ValueError(message)
        routing.append(RoutingParameter(index, kc, m, field.line))
    bursts = positive_integer(cursor.take("Num burst:").value)
    if bursts != 1:
        message = "Only a single burst is characterised; subsequent record ordering is unknown"
        raise NotImplementedError(message)
    losses: list[LossParameter] = []
    for index in range(1, isa_count + 1):
        field = cursor.isa(index)
        initial, continuing = _pair(field)
        if initial < 0 or continuing < 0:
            message = f"Loss values must be nonnegative at line {field.line}"
            raise ValueError(message)
        losses.append(LossParameter(index, 1, initial, continuing, field.line))
    if cursor.position != len(cursor.source.lines) - 1:
        cursor.record_line = cursor.position + 1
        message = "Additional parameter records are not characterised"
        raise NotImplementedError(message)
    recognised_loss: Literal[1, 2] = 1 if loss_model == 1 else 2
    return ParameterModel(
        catchment, storm, lumped, verbosity, recognised_loss, isa_count, bursts, tuple(routing), tuple(losses)
    )


def inspect_par_bytes(data: bytes, *, source_path: Path | None = None) -> Inspection:
    """Classify PAR bytes without touching the filesystem or following references."""
    try:
        text = data.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        text = data.decode("cp1252")
        encoding = "cp1252"
    source = RorbSource(
        source_path if source_path is not None else Path("<memory.par>"),
        hashlib.sha256(data).hexdigest(),
        len(data),
        encoding,
        tuple(text.splitlines()),
    )
    if (
        resembles_supplied_design(source.lines)
        or resembles_supplied_ensemble_design(source.lines)
        or resembles_supplied_interstation_design(source.lines)
        or resembles_supplied_fit(source.lines)
    ):
        return _inspect_saved_design(source)
    return inspect_cmd_parameters(source)


def _inspect_saved_design(source: RorbSource) -> Inspection:
    """Project a proved saved scenario, never through the CMD record parser."""
    try:
        saved = parse_supplied_design_settings(source.lines)
    except NotImplementedError as exc:
        return _inspect_saved_candidates(source, Diagnostic("saved_design_unsupported", str(exc), "unsupported"))
    except ValueError as exc:
        return Inspection(
            "rorbwin_saved_par",
            "invalid",
            source,
            (Diagnostic("saved_design_invalid", str(exc), "error"),),
        )
    area_values = ((saved.kc, saved.m, saved.initial_loss_mm, saved.continuing_loss_mm_h), *saved.additional_areas)
    routing = tuple(RoutingParameter(i, kc, m, 16 + 5 * i) for i, (kc, m, _, _) in enumerate(area_values, 1))
    losses = tuple(LossParameter(i, 1, il, cl, 17 + 5 * i) for i, (_, _, il, cl) in enumerate(area_values, 1))
    fields = tuple(
        SourceField(line, label, source.lines[line - 1].strip(), source.lines[line - 1])
        for line, label in (
            (2, "input_mode"),
            (4, "catchment_reference"),
            (5, "storm_reference"),
            (9, "output_detail"),
            (10, "lumped_kc"),
            (15, "stored_mode_marker"),
            *(
                record
                for route, loss in zip(routing, losses, strict=True)
                for record in ((route.line, "routing_pair"), (loss.line, "loss_pair"))
            ),
        )
    )
    parameters = ParameterModel(
        saved.catchment_reference,
        saved.storm_reference,
        not saved.additional_areas,
        3,
        1,
        len(area_values),
        1,
        routing,
        losses,
        saved_spatial_subareas=saved.spatial_subarea_count,
    )
    return Inspection(
        "rorbwin_saved_par",
        "parsed",
        source,
        (
            Diagnostic(
                "saved_design_bounded",
                "Bounded supplied DESIGN settings only; CATG/STM closure and engine support are separate gates.",
                "warning",
            ),
        ),
        fields,
        parameters=parameters,
    )


def read_par_file(path: Path) -> Inspection:
    """One explicit filesystem adapter; inspect-only, no reference traversal."""
    return inspect_par_bytes(path.read_bytes(), source_path=path.absolute())


def _inspect_saved_candidates(source: RorbSource, diagnostic: Diagnostic) -> Inspection:
    """Expose parsed records even when the selected native scenario is unverified."""
    if not resembles_saved_settings(source.lines):
        return Inspection("rorbwin_saved_par", "unsupported", source, (diagnostic,))
    document = RorbDocument(source.path, "saved_settings", source.encoding, source.sha256, source.lines)
    read_saved_settings(document)
    fields: list[SourceField] = []
    for section in document.sections:
        if section.name == "parameter_candidates":
            continue
        if section.name == "saved_selectors":
            raw = source.lines[13]
            fields.append(SourceField(14, "saved_selectors", raw.strip(), raw))
            continue
        for row in section.rows:
            line = int(str(row["line"]))
            raw = source.lines[line - 1]
            label = row.get("field") or row.get("role") or row.get("record") or section.name
            fields.append(SourceField(line, str(label), raw.strip(), raw))
    errors = tuple(
        Diagnostic(issue.code, issue.message, "error", issue.line)
        for issue in document.diagnostics
        if issue.severity == "error"
    )
    if errors:
        return Inspection("rorbwin_saved_par", "invalid", source, errors, tuple(fields))
    return Inspection("rorbwin_saved_par", "unsupported", source, (diagnostic,), tuple(fields))


def inspect_cmd_parameters(source: RorbSource) -> Inspection:
    """Only the documented CMD V2 signature is accepted; GUI .par is not CMD."""
    lines = source.lines
    if not lines or lines[0] != "# BEGIN":
        if recognises_rorbwin_saved_par(lines):
            return _inspect_saved_candidates(
                source,
                Diagnostic(
                    "rorbwin_saved_par_deferred",
                    "Recognised RORBwin saved PAR. The saved selector and effective run settings are unverified.",
                    "unsupported",
                ),
            )
        return Inspection(
            "unknown_par",
            "unsupported",
            source,
            (
                Diagnostic(
                    "unknown_par_dialect",
                    "Unrecognised PAR content (not a documented CMD # BEGIN file or a "
                    "characterised RORBwin saved-PAR signature)",
                    "unsupported",
                ),
            ),
        )
    if lines[-1] != "# END" or lines.count("# BEGIN") != 1 or lines.count("# END") != 1:
        return Inspection(
            "cmd_par",
            "invalid",
            source,
            (Diagnostic("cmd_boundary", "Expected one column-1 # BEGIN / # END pair", "error"),),
        )
    cursor = _Cursor(source)
    try:
        model = _parse(cursor)
    except NotImplementedError as exc:
        return Inspection(
            "cmd_par",
            "unsupported",
            source,
            (Diagnostic("cmd_variant", str(exc), "unsupported", cursor.record_line),),
            cursor.fields,
        )
    except ValueError as exc:
        return Inspection(
            "cmd_par",
            "invalid",
            source,
            (Diagnostic("cmd_record", str(exc), "error", cursor.record_line),),
            cursor.fields,
        )
    notes = [Diagnostic("engine_unverified", "Parsed settings are not proof of executable compatibility", "warning")]
    if model.loss_model == 2:
        notes.append(
            Diagnostic("loss_2_unverified", "IL/runoff-coefficient semantics need native verification", "warning")
        )
    return Inspection("cmd_par", "parsed", source, tuple(notes), cursor.fields, parameters=model)
