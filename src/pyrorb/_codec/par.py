"""CMD V2 model conversion and serialisation using the existing parameter inspector."""

from __future__ import annotations

from pathlib import Path

from ..rorb_documents import RorbSource
from ..rorb_model import (
    LossValue,
    ParameterSet,
    RoutingValue,
)
from ..rorb_par import inspect_cmd_parameters
from .source import FormatProblem, ParsedDocument, SourceDocument, SourceSpan, problem


def parse_cmd_par(data: bytes) -> ParsedDocument[ParameterSet]:
    """Reuse S1's fixed-column CMD V2 inspector without accepting GUI .par."""
    source = SourceDocument.from_bytes(data)
    view = RorbSource(Path("<source.par>"), source.sha256, len(data), source.encoding, source.lines)
    inspection = inspect_cmd_parameters(view)
    if inspection.parameters is None:
        issue = inspection.diagnostics[0]
        raise FormatProblem(
            "unsupported" if inspection.status == "unsupported" else "invalid", issue.code, issue.message, issue.line
        )
    original = inspection.parameters
    try:
        model = ParameterSet(
            original.catchment_reference,
            original.storm_reference,
            original.lumped_kc,
            original.verbosity,
            original.loss_model,
            original.num_isa,
            original.num_bursts,
            tuple(RoutingValue(item.isa, item.kc, item.m) for item in original.routing),
            tuple(LossValue(item.isa, item.burst, item.initial_loss_mm, item.continuing) for item in original.losses),
        )
    except ValueError as exc:
        raise problem(str(exc)) from exc
    spans = tuple(SourceSpan(field.label.strip(), field.line, field.value) for field in inspection.fields)
    return ParsedDocument("cmd_v2", source, model, spans)


def serialize_cmd_par(model: ParameterSet) -> bytes:
    """Canonical CMD V2; all field labels have the documented fixed ten-column prefix."""
    model.__post_init__()
    if any("\t" in name or name != name.strip() for name in (model.catchment_reference, model.storm_reference)):
        message = "Canonical CMD references cannot contain tabs or surrounding spaces"
        raise ValueError(message)
    lines = [
        "# BEGIN",
        f"Cat file :{model.catchment_reference}",
        f"Stm file :{model.storm_reference}",
        f"Lumped kc:{'T' if model.lumped_kc else 'F'}",
        f"Verbosity:{model.verbosity}",
        f"Lossmodel:{model.loss_model}",
        f"Num ISA  :{model.num_isa}",
    ]
    lines.extend(f"ISA {item.isa:<5}:{item.kc},{item.m}" for item in model.routing)
    lines.append(f"Num burst:{model.num_bursts}")
    lines.extend(f"ISA {item.isa:<5}:{item.initial_loss_mm},{item.continuing}" for item in model.losses)
    return ("\n".join([*lines, "# END", ""])).encode("utf-8")
