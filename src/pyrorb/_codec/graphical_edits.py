"""Update only the bound physical length in an existing RORB_GE drawing."""

from __future__ import annotations

import re
from decimal import Decimal

from ..rorb_model import CatchmentModel, Reach
from .annotations import ANNOTATED_REACH_LABEL
from .graphics import graphic_entity_rows, ordinary_645_edges, walk_graphical_prints
from .source import ParsedDocument, SourceSpan, parse_integer, parse_number


def _single_print_spans(parsed: ParsedDocument[CatchmentModel], lengths: dict[str, Decimal]) -> tuple[SourceSpan, ...]:
    """Prove a single outlet binding without treating a display name as a physical print label."""
    header, model = parsed.graphical_metadata, parsed.model
    if parsed.dialect != "rorb_ge_645" or len(model.print_locations) != 1:
        message = "Cannot edit a populated drawing without verified reach bindings"
        raise ValueError(message)
    nodes = {
        parse_integer(tokens[1], line): (line, tokens)
        for line, tokens in graphic_entity_rows(header, "#NODES", columns=13)
    }
    outlets = [node for node, (line, tokens) in nodes.items() if parse_integer(tokens[6], line) == 1]
    if len(outlets) != 1:
        message = "A single-print drawing requires one outlet"
        raise ValueError(message)
    (outlet,) = outlets
    points = {outlet: (nodes[outlet][0], model.print_locations[0].label)}
    edges = ordinary_645_edges(header, nodes, outlet, model, natural_only=False)
    for reach in model.reaches:
        annotation = ANNOTATED_REACH_LABEL.match(reach.label)
        if annotation and annotation[1] != edges[reach.identifier].identifier:
            message = "Reach annotation disagrees with the directed graphical binding"
            raise ValueError(message)
    if len({lengths.get(r.identifier, r.length_km) for r in model.reaches}) != len(edges):
        message = "Edited graphical lengths must retain unique single-print bindings"
        raise ValueError(message)
    return walk_graphical_prints(model, nodes, points, edges, outlet)


def _bound_lines(parsed: ParsedDocument[CatchmentModel], lengths: dict[str, Decimal]) -> dict[str, int]:
    suffix = "_graphical_reach_id"
    spans = parsed.source_map
    if parsed.dialect == "rorb_ge_645" and not any(s.field.endswith(suffix) for s in spans):
        spans = _single_print_spans(parsed, lengths)
    lines = {s.field.removesuffix(suffix): s.line for s in spans if s.field.endswith(suffix)}
    if set(lines) != {r.identifier for r in parsed.model.reaches} or len(set(lines.values())) != len(lines):
        message = "Each computational reach requires a unique graphical binding"
        raise ValueError(message)
    return lines


def _length_row(raw: str, line: int, reach: Reach, length: Decimal) -> str:
    fields = list(re.finditer(r"\S+", raw))
    old = fields[-4]
    if (
        parse_number(old.group(), line) != reach.length_km
        or parse_integer(fields[-6].group(), line) != reach.reach_type
        or (reach.slope_percent is not None and parse_number(fields[-3].group(), line) != reach.slope_percent)
    ):
        message = "Graphical length, type or slope disagrees with the computational reach"
        raise ValueError(message)
    # Native and PyRomb drawings reserve 15 columns ending at column 75.
    # Do not shift the slope, point count or comment fields in a fixed record.
    if length.adjusted() > 9 or Decimal(text := format(length, ".3f")) != length:
        message = "Graphical reach length must fit exactly in the 15-column, three-decimal field"
        raise ValueError(message)
    if old.end() == 75 and fields[-5].end() == 60:
        return raw[:60] + text.rjust(15) + raw[75:]
    return raw[: old.start()] + text + raw[old.end() :]


def graphical_length_edits(parsed: ParsedDocument[CatchmentModel], lengths: dict[str, Decimal]) -> dict[int, str]:
    """Map one-based lines to replacements, leaving coordinate continuations untouched."""
    header = parsed.graphical_metadata
    if not lengths or not header:
        return {}
    if parsed.dialect == "rorb_ge_002":
        if tuple(row.strip() for row in header[1:]) == ("C RORB_GE 002", "C END RORB_GE"):
            return {}
        # A populated GE 002 drawing is opaque to the canonical reader.
        if not graphic_entity_rows(header, "#REACHES", columns=11):
            return {}
        message = "Cannot edit populated GE 002 drawings without verified reach bindings"
        raise ValueError(message)
    lines = _bound_lines(parsed, lengths)
    edits: dict[int, str] = {}
    for reach in parsed.model.reaches:
        line = lines[reach.identifier]
        length = lengths.get(reach.identifier, reach.length_km)
        replacement = _length_row(header[line - 1], line, reach, length)
        if reach.identifier in lengths:
            edits[line] = replacement
    return edits
