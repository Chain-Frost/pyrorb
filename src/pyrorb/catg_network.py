"""Read-only drawing and operation views of a canonical CATG inspection."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from math import isfinite
from pathlib import Path
from typing import Any

from ._codec.graphics import graphic_entity_rows
from ._codec.source import RorbFormatError, parse_integer, parse_number, problem
from .rorb_documents import Diagnostic, Inspection
from .rorb_inspect import inspect_file
from .rorb_model import CatchmentModel

_Record = dict[str, Any]


def _number(value: Decimal, line: int | None = None) -> float:
    result = float(value)
    if not isfinite(result) or (result == 0 and value):
        message = "Value outside the plotting range"
        raise problem(message, line, unsupported=True)
    return result


def _coordinate(token: str, line: int) -> float:
    return _number(parse_number(token, line), line)


def _marker(lines: tuple[str, ...], marker: str) -> int:
    for index, line in enumerate(lines):
        if line.strip() == marker:
            return index
    message = f"Missing drawing boundary {marker}"
    raise problem(message, unsupported=True)


def _nodes(header: tuple[str, ...], *, legacy: bool, ge649: bool) -> list[_Record]:
    # Older 002 drawings omit the trailing area-comment field.
    rows = graphic_entity_rows(header, "#NODES", columns=12 if legacy else 13, ge649=ge649)
    suffix = 4 if legacy and any(len(row) == 12 for _, row in rows) else 5
    return [
        {
            "id": f"N{index}",
            "label": " ".join(tokens[8:-suffix]),
            "x": _coordinate(tokens[2], line),
            "y": _coordinate(tokens[3], line),
            "source": bool(parse_integer(tokens[5], line, maximum=1)),
            "outlet": bool(parse_integer(tokens[6], line, maximum=1)),
            "line": line,
        }
        for index, (line, tokens) in enumerate(rows, 1)
    ]


def _points(header: tuple[str, ...], line: int, stop: int, count: int) -> list[list[float]]:
    axes = [
        [_coordinate(token, row) for token in text.split()[1:]]
        for row, text in enumerate(header[line:stop], line + 1)
        if text.strip() not in ("C", "")
    ]
    if not axes and not count:
        return []
    if len(axes) != 2 or any(len(axis) != count for axis in axes):
        message = "Unrecognised drawing coordinate vectors"
        raise problem(message, line, unsupported=True)
    return [[x, y] for x, y in zip(*axes, strict=True)]


def _reaches(header: tuple[str, ...], node_count: int, *, ge649: bool) -> list[_Record]:
    rows = graphic_entity_rows(header, "#REACHES", columns=11, coordinate_points_max=6, ge649=ge649)
    end = _marker(header, "C #STORAGES")
    reaches: list[_Record] = []
    for index, (line, tokens) in enumerate(rows, 1):
        stop = rows[index][0] - 1 if index < len(rows) else end
        start, finish = (parse_integer(t, line, minimum=1, maximum=node_count) for t in tokens[-9:-7])
        translated = parse_number(tokens[-7], line) != 0
        kind = parse_integer(tokens[-6], line, minimum=1, maximum=5)
        reaches.append(
            {
                "id": f"R{index}",
                "label": " ".join(tokens[2:-9]),
                "upstream": f"N{start}",
                "downstream": f"N{finish}",
                "reach_type": 0 if translated else kind,
                "length_km": None if translated else _coordinate(tokens[-4], line),
                "slope_percent": _coordinate(tokens[-3], line) if kind in (2, 3) and not translated else None,
                "points": _points(header, line, stop, parse_integer(tokens[-2], line)),
                "line": line,
            }
        )
    return reaches


def _bound(fields: dict[str, str], key: str, prefix: str = "N") -> str | None:
    return prefix + str(int(Decimal(fields[key]))) if key in fields else None


def _operations(
    model: CatchmentModel, lines: list[int], fields: dict[str, str], distributed: dict[str, list[str]]
) -> list[_Record]:
    """Trace validated controls in their original order, independently of the drawing."""
    stack: list[str] = []
    stored: dict[int, str] = {}
    running: str | None = None
    operations: list[_Record] = []
    for index, (step, line) in enumerate(zip(model.controls, lines, strict=True), 1):
        identifier = f"op{index}"
        inputs = [] if running is None else [running]
        if step.code in (4, 14):
            inputs.append(stack.pop())
        if step.reuse_channel_io:
            inputs.append(stored[step.channel_io_id])
        elif step.channel_io_id:
            stored[step.channel_io_id] = identifier
        if step.code == 3:
            stack.append(identifier)
            running = None
        elif running is not None or not step.channel_io_reaches:
            running = identifier
        key = f"control_{index}_graphical"
        operations.append(
            {
                "id": identifier,
                "code": str(step.code),
                "line": line,
                "inputs": inputs,
                "stack_depth": len(stack),
                "label": step.label,
                "subarea_id": step.subarea_id,
                "routing_id": step.reach_id,
                "reach_id": _bound(fields, f"{step.reach_id}_graphical_reach_id", "R")
                or _bound(fields, f"{key}_translation_reach_id", "R"),
                "storage_id": step.storage_id,
                "location_id": step.print_id,
                "node_id": _bound(fields, f"{step.print_id}_graphical_node_id")
                or _bound(fields, f"{key}_transfer_node_id"),
                "translation_increments": step.translation_increments,
                "transfer_id": fields.get(f"{key}_transfer_id"),
                "transfer_label": fields.get(f"{key}_transfer_label"),
                "transfer_reach_ids": distributed.get(f"{key}_transfer_reach_id", []),
                "channel_io_type": step.channel_io_type,
                "channel_io_id": step.channel_io_id,
                "channel_io_reaches": step.channel_io_reaches,
                "reuse_channel_io": step.reuse_channel_io,
            }
        )
    return operations


def _computation(inspection: Inspection, model: CatchmentModel) -> _Record:
    fields: dict[str, str] = {}
    distributed: dict[str, list[str]] = {}
    for field in inspection.fields:
        if field.label.endswith("_graphical_transfer_reach_id"):
            distributed.setdefault(field.label, []).append(f"R{int(Decimal(field.value))}")
        elif "_graphical_" in field.label:
            fields[field.label] = field.value
    lines = [field.line for field in inspection.fields if field.label == "control"]
    return {
        "title": model.title,
        "operations": _operations(model, lines, fields, distributed),
        "subareas": [
            {
                "id": area.identifier,
                "label": area.label,
                "area_km2": _number(area.area_km2),
                "impervious_fraction": _number(area.impervious_fraction),
                "node_id": _bound(fields, f"{area.identifier}_graphical_node_id"),
            }
            for area in model.subareas
        ],
        "routing_reaches": [
            {
                "id": reach.identifier,
                "label": reach.label,
                "length_km": _number(reach.length_km),
                "reach_type": int(reach.reach_type),
                "slope_percent": None if reach.slope_percent is None else _number(reach.slope_percent),
            }
            for reach in model.reaches
        ],
        "storages": [
            {
                "id": item.identifier,
                "kind": item.kind,
                "weir_count": int(item.weir is not None) + len(item.additional_weirs),
                "pipe_groups": int(item.pipe is not None) + len(item.additional_pipes),
                "upstream": _bound(fields, f"{item.identifier}_graphical_inlet_node_id"),
                "downstream": _bound(fields, f"{item.identifier}_graphical_outlet_node_id"),
            }
            for item in model.storages
        ],
        "locations": [{"id": item.identifier, "label": item.label} for item in model.print_locations],
    }


def inspect_network(path: Path) -> dict[str, Any]:
    """Return a JSON-compatible catg-network/1 view. No routing, mutation or native launch.

    Drawing coordinates use editor space. Only explicit canonical source bindings
    join the two views. Null bindings must never be inferred from row order.
    """
    if path.suffix.lower() != ".catg":
        message = "Network inspection requires a .catg path"
        raise ValueError(message)
    inspection = inspect_file(path)
    diagnostics = [asdict(item) for item in inspection.diagnostics]
    result: _Record = {
        "schema": "catg-network/1",
        "status": inspection.status,
        "kind": inspection.kind,
        "sha256": inspection.source.sha256,
        "diagnostics": diagnostics,
        "nodes": [],
        "reaches": [],
        "operations": [],
        "subareas": [],
        "routing_reaches": [],
        "storages": [],
        "locations": [],
    }
    if inspection.catchment is None:
        return result
    try:
        result.update(_computation(inspection, inspection.catchment))
        lines = inspection.source.lines
        end = _marker(lines, "C END RORB_GE")
        header = lines[: end + 1]
        if not any(line.strip() == "C #NODES" for line in header):
            return result
        ge649 = inspection.kind == "rorb_ge_649"
        nodes = _nodes(header, legacy=inspection.kind == "rorb_ge_002", ge649=ge649)
        reaches = _reaches(header, len(nodes), ge649=ge649)
    except RorbFormatError as exc:
        diagnostics.append(asdict(Diagnostic("network_unavailable", str(exc), "unsupported", exc.line)))
        result["status"] = "partial"
        return result
    if reaches and not any(field.label.endswith("_graphical_reach_id") for field in inspection.fields):
        diagnostics.append(
            asdict(Diagnostic("unbound_drawing", "Graphical reaches are independent of routing order", "warning"))
        )
        source_count = sum(node["source"] for node in nodes)
        routed_count = sum(edge["reach_type"] in (1, 2, 3, 4) for edge in reaches)
        if (source_count, routed_count) != (len(inspection.catchment.subareas), len(inspection.catchment.reaches)):
            message = (
                f"Drawing contains {source_count} sources and {routed_count} ordinary reaches. "
                f"Controls reference {len(inspection.catchment.subareas)} sources and "
                f"{len(inspection.catchment.reaches)} ordinary reaches."
            )
            diagnostics.append(asdict(Diagnostic("drawing_count_mismatch", message, "warning")))
    result.update(nodes=nodes, reaches=reaches)
    return result
