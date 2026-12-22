"""Annotated RORB_GE editor drawings and mixed translated links."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Literal

from ..rorb_model import (
    MAX_TRANSLATION_INCREMENTS,
    CatchmentModel,
    ControlStep,
    PrintLocation,
    Reach,
    ReachType,
    SubArea,
)
from .graphics import (
    GraphicalReach,
    GraphicalStorage,
    GraphicalTransfer,
    annotated_source_area_span,
    ge645_print_span,
    graphic_entity_rows,
    graphical_connector_aliases,
    is_node_text,
    walk_graphical_prints,
)
from .source import GAUGING_CONTROLS, SourceSpan, parse_integer, parse_number, problem

ANNOTATED_REACH_LABEL = re.compile(r"Reach\s+([0-9]+)(?:\s+node\s+([0-9]+)\s+Sub-area\s+([^,\s]+),)?\s+Reach\s+")


def _validate_annotated_node(
    line: int,
    tokens: tuple[str, ...],
    count: int,
    *,
    background_645: bool,
    reference_652: bool,
    storage: bool,
    translation_645: bool,
    ge649: bool,
    gauging: bool,
    source_fi: bool,
) -> None:
    """Validate the bounded annotated node record and preserve raw excess metadata."""
    widths = (13, 14)
    if len(tokens) not in widths:
        message = "Uncharacterised annotated graphical node record"
        raise problem(message, line, unsupported=True)
    for token in tokens[2:5]:
        parse_number(token, line)
    source = parse_integer(tokens[5], line, maximum=1)
    end = parse_integer(tokens[6], line, maximum=1)
    downstream = parse_integer(tokens[7], line, maximum=count)
    area = parse_number(tokens[-5], line)
    fi = parse_number(tokens[-4], line)
    native_print = parse_integer(tokens[-3], line, maximum=999)
    excess = parse_integer(tokens[-2], line, maximum=999)
    # Some original F F non-source nodes retain a positive graphical area.
    # Only source-flagged nodes consume the ordered computational area table.
    # Preserve the non-source field as metadata; never add it to the runoff area.
    area_valid = area > 0 if source else area >= 0 if background_645 else area == 0
    area_comment = parse_integer(tokens[-1], line)
    fi_valid = 0 <= fi <= 1 if source_fi and source else fi == 0
    if not area_valid or not fi_valid or area_comment not in ((0, 1) if ge649 and source else (0,)):
        message = "Annotated graphical source area, impervious fraction or comment field is uncharacterised"
        raise problem(message, line, unsupported=True)
    terminal_flags = (72,) if ge649 else (0,) if translation_645 else (70, 71) if gauging else (70,)
    if (end == 1) != (downstream == 0) or (
        end == 1 and (source != 0 or ((background_645 or ge649) and native_print not in terminal_flags))
    ):
        message = "Annotated graphical profile requires a terminal non-source node and characterised print selection"
        raise problem(message, line, unsupported=True)
    allowed_excess = (0,) if background_645 or reference_652 or ge649 else (0, 1) if source else (0, 7) if end else (0,)
    unnamed_valid = source == 0 and excess == 0 if reference_652 or storage or ge649 else end == 1 and excess == 0
    if len(tokens) == 13 and not background_645 and not unnamed_valid:
        message = "Unnamed annotated node is outside the characterised layout"
        raise problem(message, line, unsupported=True)
    print_flags = (0, 70, 71, 72) if gauging else (0, 70, 72) if ge649 or (storage and not (source or end)) else (0, 70)
    if native_print not in print_flags or excess not in allowed_excess:
        message = "Uncharacterised annotated graphical ordinary print or excess flag"
        raise problem(message, line, unsupported=True)


_AnnotatedNodes = tuple[dict[int, tuple[int, tuple[str, ...]]], dict[int, tuple[int, str]], int, tuple[SourceSpan, ...]]
_EditorPrintLayout = Literal["actual", "dummy", "raw", "unprinted"]


def ge652_editor_print_layout(controls: list[ControlStep], points: list[PrintLocation]) -> _EditorPrintLayout | None:
    """Select the GE 6.52 T F populations evidenced by the editor saves."""
    codes = tuple(step.code for step in controls)
    if any(code not in (1, 2, 3, 4, 5, 7, "7.1", "7.2") for code in codes):
        return None
    prints = tuple(step.code for step in controls if step.print_id is not None)
    if codes[-1:] == ("7.1",) and prints == ("7.1", "7.1", "7.1"):
        return "actual"
    if codes[-1:] == (7,) and prints == ("7.2", "7.2", 7):
        return "dummy"
    if all(not point.label for point in points):
        if codes[-1:] == (7,) and prints == (7, 7):
            return "raw"
        if codes[-1:] in ((2,), (5,)) and prints == (7,):
            return "unprinted"
    return None


def annotated_gauging_layout(
    controls: list[ControlStep], *, background_645: bool, reference_652: bool, editor_layout: _EditorPrintLayout | None
) -> bool:
    """Recognise only the retained graphical gauging control populations.

    This is source admission. RunModel still checks the selected event's
    observed inputs, local ISA closure and supported numerical combinations.
    """
    codes = tuple(step.code for step in controls)
    prints = tuple(code for code in codes if code in (7, "7.1", "7.2"))
    if not any(code in GAUGING_CONTROLS for code in prints):
        return False
    if editor_layout in ("actual", "dummy"):
        return True
    shifts = tuple(step.translation_increments for step in controls if step.code == 8)
    if reference_652:
        valid = prints == ("7.1",) and codes[-1] == "7.1" and not shifts
    else:
        valid = (
            background_645
            and prints in ((7, "7.2", 7), ("7.1", "7.1", "7.1"))
            and codes[-1] == prints[-1]
            and shifts == (2,)
            and 18 not in codes
        )
    if not valid:
        message = "Uncharacterised annotated graphical gauging control layout"
        raise problem(message, unsupported=True)
    return True


def _bind_annotated_graphical_point(
    header: tuple[str, ...],
    points: dict[int, tuple[int, str]],
    spans: list[SourceSpan],
    node: int,
    line: int,
    tokens: tuple[str, ...],
    *,
    raw_excess: bool,
    storage: bool,
    allow_blank_terminal: bool,
    allow_blank_ordinary: bool,
) -> None:
    following = header[line].strip() if line < len(header) else ""
    unnamed_terminal = (raw_excess or allow_blank_terminal) and parse_integer(tokens[6], line) == 1 and following == "C"
    observed = parse_integer(tokens[-3], line) == 71
    attached = is_node_text(following.split())
    blank_ordinary = allow_blank_ordinary and tokens[-3] == "70" and following == "C"
    if (not storage and parse_integer(tokens[5], line) != 0) or not (
        attached or unnamed_terminal or observed or blank_ordinary
    ):
        message = "Annotated ordinary prints require an attached physical location on a non-source node"
        raise problem(message, line, unsupported=True)
    label = following[1:].strip() if attached else ""
    points[node] = (line, label)
    if not observed or attached:
        spans.append(SourceSpan("graphical_print_label", line + 1, label))


def annotated_graphical_nodes(
    header: tuple[str, ...],
    *,
    background_645: bool,
    reference_652: bool,
    storage: bool = False,
    blank_storage_outlet: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
    gauging: bool = False,
    transfers: bool = False,
    editor_layout: _EditorPrintLayout | None = None,
    source_fi: bool = False,
) -> _AnnotatedNodes:
    rows = graphic_entity_rows(header, "#NODES", columns=13, ge649=ge649)
    nodes: dict[int, tuple[int, tuple[str, ...]]] = {}
    points: dict[int, tuple[int, str]] = {}
    outlets: list[int] = []
    spans: list[SourceSpan] = []
    raw_sources = sum(tokens[5] == "1" and tokens[-2] == "1" for _, tokens in rows)
    raw_excess = not (background_645 or reference_652 or ge649) and raw_sources > 0
    for line, tokens in rows:
        _validate_annotated_node(
            line,
            tokens,
            len(rows),
            background_645=background_645,
            reference_652=reference_652,
            storage=storage,
            translation_645=translation_645,
            ge649=ge649,
            gauging=gauging,
            source_fi=source_fi,
        )
        node = parse_integer(tokens[1], line, minimum=1)
        nodes[node] = (line, tokens)
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
        if background_645 and parse_integer(tokens[5], line) == 0:
            spans.append(SourceSpan("graphical_non_source_area", line, tokens[-5]))
        if parse_integer(tokens[6], line) == 1:
            outlets.append(node)
            # No extra ordinary print is inferred from this graphical flag.
            spans.append(SourceSpan("graphical_excess_flag", line, tokens[-2]))
        if parse_integer(tokens[-3], line) in (70, 71, 72):
            _bind_annotated_graphical_point(
                header,
                points,
                spans,
                node,
                line,
                tokens,
                raw_excess=raw_excess,
                storage=storage,
                allow_blank_terminal=blank_storage_outlet or transfers,
                allow_blank_ordinary=editor_layout in ("raw", "unprinted"),
            )
    if len(outlets) != 1:
        message = "Annotated graphical profile requires exactly one physical terminal"
        raise problem(message, unsupported=True)
    outlet = outlets[0]
    _validate_annotated_print_selection(
        nodes,
        points,
        outlet,
        raw_sources=raw_sources,
        raw_excess=raw_excess,
        background_645=background_645,
        reference_652=reference_652,
        storage=storage,
        translation_645=translation_645,
        ge649=ge649,
        gauging=gauging,
        editor_layout=editor_layout,
        transfers=transfers,
    )
    return nodes, points, outlet, tuple(spans)


def _validate_annotated_print_selection(
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    points: dict[int, tuple[int, str]],
    outlet: int,
    *,
    raw_sources: int,
    raw_excess: bool,
    background_645: bool,
    reference_652: bool,
    storage: bool,
    translation_645: bool,
    ge649: bool,
    gauging: bool,
    editor_layout: _EditorPrintLayout | None,
    transfers: bool,
) -> None:
    terminal_printed = outlet in points
    line, terminal = nodes[outlet]
    if editor_layout is not None:
        expected_raw = 2 if editor_layout == "raw" else 0
        if raw_sources != expected_raw or terminal[-2] != "0" or terminal_printed != (editor_layout != "unprinted"):
            message = "Graphical outlet or source excess flags disagree with the GE 6.52 editor print layout"
            raise problem(message, line, unsupported=True)
    if gauging:
        names = tuple(label for node, (_, label) in points.items() if nodes[node][1][-3] != "71")
        if not terminal_printed or len(set(names)) != len(names):
            message = "Annotated gauging layout requires a terminal and distinct ordinary or dummy print names"
            raise problem(message, unsupported=True)
        return
    allows_one_or_two = background_645 or raw_excess or (reference_652 and terminal_printed) or transfers
    counts = (1, 2) if allows_one_or_two and not translation_645 else (2,) if terminal_printed else (1,)
    if not (background_645 or raw_excess or reference_652 or storage or ge649 or editor_layout or transfers) and (
        terminal[-2] != "7"
    ):
        message = "Uncharacterised annotated graphical ordinary print or excess flag"
        raise problem(message, line, unsupported=True)
    no_print = not points and terminal[-2] == "7" and not (background_645 or raw_excess or reference_652 or storage)
    distinct_names = editor_layout == "raw" or len({label for _, label in points.values()}) == len(points)
    if not distinct_names or (not no_print and (not points or (not (storage or ge649) and len(points) not in counts))):
        message = "Annotated graphical profile requires one outlet and distinct named ordinary prints"
        raise problem(message, unsupported=True)


def _annotated_graphical_reaches(
    header: tuple[str, ...],
    nodes: dict[int, tuple[int, tuple[str, ...]]],
    outlet: int,
    *,
    background_645: bool,
    reference_652: bool,
    storages: tuple[GraphicalStorage, ...] = (),
    allow_zero_terminal: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
) -> dict[int, tuple[GraphicalReach, Decimal]]:
    columns = 11 if background_645 or reference_652 or ge649 else 12
    coordinate_points_max = (
        199 if ge649 else 6 if translation_645 else 5 if reference_652 else 2 if background_645 else 1
    )
    rows = graphic_entity_rows(
        header, "#REACHES", columns=columns, coordinate_points_max=coordinate_points_max, ge649=ge649
    )
    end = next(index for index, line in enumerate(header) if line.strip() == "C #STORAGES")
    reaches: dict[int, tuple[GraphicalReach, Decimal]] = {}
    starts: set[int] = set()
    for index, (line, tokens) in enumerate(rows):
        if len(tokens) != columns:
            message = "Uncharacterised annotated graphical reach record"
            raise problem(message, line, unsupported=True)
        for token in tokens[-9:]:
            parse_number(token, line)
        start = parse_integer(tokens[-9], line, minimum=1, maximum=len(nodes))
        finish = parse_integer(tokens[-8], line, minimum=1, maximum=len(nodes))
        node_line, node_tokens = nodes[start]
        length = parse_number(tokens[-4], line)
        flags = tuple(parse_integer(tokens[offset], line) for offset in (-7, -6, -5, -1))
        point_count = parse_integer(tokens[-2], line)
        connector = ge649 and flags == (0, 5, 0, 0) and length == 0
        length_valid = length > 0 or (length == 0 and allow_zero_terminal and finish == outlet) or connector
        translation = translation_645 and flags == (2, 1, 0, 0)
        if (
            (flags != (0, 1, 0, 0) and not (translation or connector))
            or not 1 <= point_count <= coordinate_points_max
            or not length_valid
        ):
            message = "Annotated graphical profile requires positive natural reaches and characterised coordinates"
            raise problem(message, line, unsupported=True)
        if start == finish or start in starts or parse_integer(node_tokens[7], node_line) != finish:
            message = "Annotated graphical reach endpoints are inconsistent"
            raise problem(message, line, unsupported=True)
        stop = rows[index + 1][0] - 1 if index + 1 < len(rows) else end
        coordinates = [raw.split()[1:] for raw in header[line:stop] if raw.strip() not in ("", "C")]
        coordinate_widths = tuple(len(row) for row in coordinates)
        expected_widths = (point_count, point_count)
        if coordinate_widths != expected_widths:
            message = "Graphical reach coordinate count does not match its declared point count"
            raise problem(message, line, unsupported=True)
        starts.add(start)
        reaches[parse_integer(tokens[1], line)] = (
            GraphicalReach(tokens[1], line, start, finish, flags[0], connector),
            length,
        )
    excluded = {outlet}
    for storage in storages:
        _check_graphical_storage_endpoints(storage, nodes, outlet)
        excluded.add(storage.inlet)
    if starts != set(nodes) - excluded:
        message = "Annotated graphical profile requires one downstream reach per non-outlet node"
        raise problem(message, unsupported=True)
    return reaches


def _check_graphical_storage_endpoints(
    storage: GraphicalStorage, nodes: dict[int, tuple[int, tuple[str, ...]]], outlet: int
) -> None:
    inlet_node = nodes.get(storage.inlet)
    outlet_node = nodes.get(storage.outlet)
    if (
        inlet_node is None
        or outlet_node is None
        or outlet in (storage.inlet, storage.outlet)
        or inlet_node[1][5] != "0"
        or outlet_node[1][5] != "0"
        or parse_integer(inlet_node[1][7], inlet_node[0]) != storage.outlet
    ):
        message = "Graphical storage endpoints disagree with the declared downstream node"
        raise problem(message, storage.line, unsupported=True)


def _annotated_source_span(
    area: SubArea, edge: GraphicalReach, node: tuple[int, tuple[str, ...]], annotation: re.Match[str]
) -> SourceSpan:
    line, tokens = node
    if annotation[2] != tokens[1] or annotation[3] != tokens[8] or area.label != tokens[8]:
        message = "Source annotation does not identify the graphical reach start and area label"
        raise problem(message, edge.line, unsupported=True)
    return annotated_source_area_span(area, line, tokens)


def bind_annotated_graphics(  # noqa: C901 -- bind each source and reach before checking the ordered graph
    header: tuple[str, ...],
    model: CatchmentModel,
    node_binding: _AnnotatedNodes,
    *,
    background_645: bool,
    reference_652: bool,
    storages: dict[str, GraphicalStorage] | None = None,
    transfers: tuple[GraphicalTransfer, ...] = (),
    allow_zero_terminal: bool = False,
    translation_645: bool = False,
    ge649: bool = False,
    source_fi: bool = False,
) -> tuple[SourceSpan, ...]:
    """Bind the unchanged computation vector by explicit IDs, not drawing order or unique lengths."""
    nodes, points, outlet, node_spans = node_binding
    if transfers and (set(points) != {outlet} or any(tokens[-2] != "0" for _, tokens in nodes.values())):
        message = "GE 6.52 graphical transfers require one ordinary outlet print and no raw excess"
        raise problem(message, nodes[outlet][0], unsupported=True)
    if len(model.print_locations) != len(points):
        message = "Ordinary print count differs from the annotated graphical selection"
        raise problem(message, unsupported=True)
    graphics = _annotated_graphical_reaches(
        header,
        nodes,
        outlet,
        background_645=background_645,
        reference_652=reference_652,
        storages=tuple(storages.values()) if storages is not None else (),
        allow_zero_terminal=allow_zero_terminal,
        translation_645=translation_645,
        ge649=ge649,
    )
    translations = {edge.start: edge for edge, _ in graphics.values() if edge.translation_marker}
    graphics = {identifier: pair for identifier, pair in graphics.items() if not pair[0].translation_marker}
    lengths = {reach.identifier: reach.length_km for reach in model.reaches}
    areas = {area.identifier: area for area in model.subareas}
    edges: dict[str, GraphicalReach] = {}
    spans = list(node_spans)
    connectors = {key: edge for key, (edge, _) in graphics.items() if edge.connector}
    aliases = graphical_connector_aliases(connectors, nodes)
    for key, edge in connectors.items():
        spans.append(SourceSpan("graphical_connector_reach_id", edge.line, edge.identifier))
        del graphics[key]
    for step in model.controls:
        if step.reach_id is None:
            continue
        annotation = ANNOTATED_REACH_LABEL.match(step.label)
        if annotation is None:
            message = "Profile requires the observed explicit graphical reach annotation"
            raise problem(message, unsupported=True)
        candidate = graphics.pop(int(annotation[1]), None)
        if candidate is None or candidate[1] != lengths[step.reach_id]:
            message = "Reach annotation has no remaining exact graphical length match"
            raise problem(message, unsupported=True)
        edge = candidate[0]
        if step.subarea_id is not None:
            source_node = nodes[edge.start]
            area = areas[step.subarea_id]
            spans.append(_annotated_source_span(area, edge, source_node, annotation))
            if source_fi:
                line, tokens = source_node
                graphical_fi = parse_number(tokens[-4], line)
                if (
                    graphical_fi.as_tuple().exponent != -6
                    or area.impervious_fraction.as_tuple().exponent != -5
                    or abs(graphical_fi - area.impervious_fraction) > Decimal("0.0000055")
                ):
                    message = "Graphical and computational impervious fractions disagree at their written precision"
                    raise problem(message, line, unsupported=True)
                spans.append(SourceSpan(f"{area.identifier}_graphical_impervious_fraction", line, tokens[-4]))
            if not background_645 and source_node[1][-2] == "1":
                spans.append(SourceSpan(f"{step.subarea_id}_raw_excess_flag", source_node[0], "1"))
        elif annotation[2] is not None:
            message = "Route-only control must not declare a source node"
            raise problem(message, edge.line, unsupported=True)
        edges[step.reach_id] = edge
    if graphics:
        message = "Computation leaves an unused graphical reach"
        raise problem(message, unsupported=True)
    spans.extend(
        walk_graphical_prints(
            model,
            nodes,
            points,
            edges,
            outlet,
            code_one_starts_branch=True,
            storages=storages,
            transfers=transfers,
            translations=translations or None,
            aliases=aliases,
        )
    )
    return tuple(spans)


def _mixed_node_id(token: str, line: int) -> int:
    node = parse_integer(token, line)
    if token != str(node):
        message = "Mixed translated links require canonical graphical node identifiers"
        raise problem(message, line, unsupported=True)
    return node


def _mixed_translated_nodes(
    header: tuple[str, ...], area: SubArea, *, native: bool
) -> tuple[dict[int, tuple[int, tuple[str, ...]]], tuple[int, ...], tuple[SourceSpan, ...]]:
    rows = graphic_entity_rows(header, "#NODES", columns=14)
    if len(rows) != 5:
        message = "The mixed translated-link profile requires five graphical nodes"
        raise problem(message, unsupported=True)
    nodes: dict[int, tuple[int, tuple[str, ...]]] = {}
    sources: list[int] = []
    spans: list[SourceSpan] = []
    for line, tokens in rows:
        _validate_annotated_node(
            line,
            tokens,
            len(rows),
            background_645=False,
            reference_652=False,
            storage=False,
            translation_645=False,
            ge649=False,
            gauging=False,
            source_fi=False,
        )
        node = _mixed_node_id(tokens[1], line)
        nodes[node] = (line, tokens)
        spans.append(SourceSpan("graphical_node_id", line, tokens[1]))
        if tokens[5] == "1":
            sources.append(node)
    if len(sources) != 1 or area.impervious_fraction != 0:
        message = "Mixed translated links require one pervious graphical source"
        raise problem(message, unsupported=True)
    line, tokens = nodes[sources[0]]
    if native:
        spans.append(annotated_source_area_span(area, line, tokens))
    elif parse_number(tokens[-5], line) != area.area_km2:
        message = "Graphical translated-link source and computational area disagree"
        raise problem(message, line, unsupported=True)
    else:
        spans.append(SourceSpan(f"{area.identifier}_graphical_node_id", line, tokens[1]))
    order = [sources[0]]
    for _ in range(len(nodes) - 1):
        current_line, current_tokens = nodes[order[-1]]
        next_node = _mixed_node_id(current_tokens[7], current_line)
        if next_node == 0 or next_node in order:
            message = "Mixed translated links require a single directed path from source to outlet"
            raise problem(message, unsupported=True)
        order.append(next_node)
    terminal = nodes[order[-1]][1]
    if (
        any(nodes[node][1][-3:-1] != ("0", "0") for node in order[:-1])
        or terminal[-3:-1] != ("70", "0")
        or terminal[6:8] != ("1", "0")
    ):
        message = "Mixed translated links require only one ordinary outlet print and no raw excess"
        raise problem(message, unsupported=True)
    return nodes, tuple(order), tuple(spans)


def _mixed_translated_edges(header: tuple[str, ...], order: tuple[int, ...]) -> tuple[tuple[int, tuple[str, ...]], ...]:
    rows = graphic_entity_rows(header, "#REACHES", columns=12)
    if len(rows) != 4 or any(len(tokens) != 12 or tokens[-2:] != ("1", "0") for _, tokens in rows):
        message = "Mixed translated links require four reach rows with one coordinate per axis"
        raise problem(message, unsupported=True)
    by_start = {parse_integer(tokens[-9], line, minimum=1): (line, tokens) for line, tokens in rows}
    if by_start.keys() != set(order[:-1]):
        message = "Mixed translated reach starts do not match the directed graphical path"
        raise problem(message, unsupported=True)
    boundary = next(i for i, raw in enumerate(header) if raw.strip() == "C #STORAGES")
    stops = [line - 1 for line, _ in rows[1:]] + [boundary]
    for (line, _), stop in zip(rows, stops, strict=True):
        coordinates = [raw.split() for raw in header[line:stop] if raw.strip() not in ("", "C")]
        if [len(row) for row in coordinates] != [2, 2]:
            message = "Mixed translated reach requires a complete coordinate pair"
            raise problem(message, line, unsupported=True)
    return tuple(by_start[node] for node in order[:-1])


def _mixed_routed_span(
    reach: Reach,
    step: ControlStep,
    edge: tuple[int, tuple[str, ...]],
    source: tuple[int, tuple[str, ...]] | None,
) -> SourceSpan:
    line, tokens = edge
    type_matches = parse_integer(tokens[-6], line) == reach.reach_type
    slope = parse_number(tokens[-3], line)
    if (
        not type_matches
        or reach.length_km <= 0
        or parse_number(tokens[-4], line) != reach.length_km
        or slope != (reach.slope_percent or 0)
        or tokens[-7] != "0"
        or tokens[-5] != "0"
    ):
        message = "Graphical routed reach type, length, slope or flags disagree with the computation"
        raise problem(message, line, unsupported=True)
    if step.label:
        annotation = ANNOTATED_REACH_LABEL.match(step.label)
        expected = (tokens[1], None, None) if source is None else (tokens[1], source[1][1], source[1][8])
        if annotation is None or annotation.groups() != expected:
            message = "Mixed graphical reach annotation disagrees with its directed edge or source"
            raise problem(message, line, unsupported=True)
    return SourceSpan(f"{reach.identifier}_graphical_reach_id", line, tokens[1])


def _mixed_translation_spans(step: ControlStep, edge: tuple[int, tuple[str, ...]]) -> tuple[SourceSpan, ...]:
    line, tokens = edge
    shift = parse_integer(tokens[-7], line, minimum=-MAX_TRANSLATION_INCREMENTS, maximum=MAX_TRANSLATION_INCREMENTS)
    if (
        shift != -2
        or shift != step.translation_increments
        or tokens[-5] != ("1" if step.code == 18 else "0")
        or tokens[-6] != "2"
        or parse_number(tokens[-4], line) <= 0
        or parse_number(tokens[-3], line) <= 0
    ):
        message = "Translated graphical link disagrees with the signed shift, print flag or inactive reach layout"
        raise problem(message, line, unsupported=True)
    fields = (
        ("reach_id", tokens[1]),
        ("upstream_node_id", tokens[-9]),
        ("downstream_node_id", tokens[-8]),
        ("shift", tokens[-7]),
        ("inactive_reach_type", tokens[-6]),
        ("print_flag", tokens[-5]),
        ("inactive_length_km", tokens[-4]),
        ("inactive_slope_percent", tokens[-3]),
    )
    return tuple(SourceSpan(f"control_2_graphical_translation_{name}", line, value) for name, value in fields)


def bind_mixed_translated_link(
    header: tuple[str, ...], model: CatchmentModel, *, native: bool
) -> tuple[SourceSpan, ...]:
    codes = tuple(step.code for step in model.controls)
    if (
        codes not in ((1, 8, 5, 5, 7), (1, 18, 5, 5, 7))
        or tuple(reach.reach_type for reach in model.reaches) != (ReachType.NATURAL, ReachType.LINED, ReachType.DROWNED)
        or len(model.subareas) != 1
        or len(model.print_locations) != 1
        or tuple(bool(step.label) for step in model.controls[:4])
        != ((True, False, True, True) if native else (False,) * 4)
    ):
        message = "Uncharacterised GE mixed translated-link computation vector"
        raise problem(message, unsupported=True)
    nodes, order, node_spans = _mixed_translated_nodes(header, model.subareas[0], native=native)
    edges = _mixed_translated_edges(header, order)
    if tuple(parse_integer(tokens[-8], line) for line, tokens in edges) != order[1:]:
        message = "Mixed translated reach endpoints disagree with the directed graphical path"
        raise problem(message, unsupported=True)
    outlet = order[-1]
    line, tokens = nodes[outlet]
    following = header[line].strip()
    if following != "C":
        message = "Uncharacterised graphical outlet label record for a mixed translated link"
        raise problem(message, line, unsupported=True)
    label = "" if native else "Outlet"
    routed = tuple(
        _mixed_routed_span(reach, model.controls[index], edges[index], nodes[order[0]] if index == 0 else None)
        for reach, index in zip(model.reaches, (0, 2, 3), strict=True)
    )
    return (
        *node_spans,
        *routed,
        *_mixed_translation_spans(model.controls[1], edges[1]),
        ge645_print_span(outlet, model.print_locations[0], {outlet: (line, label)}, {outlet: (line, tokens)}),
    )
