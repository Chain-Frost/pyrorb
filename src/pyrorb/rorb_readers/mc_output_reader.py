"""Bounded source-preserving RORBWin 6.52 MC printed-report grammar (#232).

Printed observations do not establish physical units/sites, effective events,
probability convention, sampling weights or a native frequency method.
"""

import re
from itertools import pairwise
from typing import Never

from .reader_types import Record, RorbDocument, Section, Value, exact_number, integer, number
from .result_readers import report_metadata

_NUMERIC = re.compile(r"\d+(?:\.\d+)?\Z")
_MARKERS = (
    r"Results for Storm Duration of (\d+(?:\.\d+)?) hour",
    r"Rorb model check run completed OK:",
    r"Monte-Carlo sampling undertaken using\s+(\d+) runs over each rainfall interval,",
    r"Label\s+Description",
    r"Div\s+Run\s+AEP\s+Depth\s+TPat\s+I\.L\.\s+IL_F\s+LR_F\s+Peak\s+(\d+)",
    r">>> Distributional check on temporal patterns",
    r">>> Exceedance frequency percentiles check on losses \(prior to factoring\)",
    r">>> Frequency distributional check on losses \(prior to factoring\)",
    r">>> Analysis of flow results",
    re.escape(
        "Peak flows for selected AEPs (* indicates value unreliable, ie bounded by interval contributions to AEP > 20% total)"
    ),
    r"Elapsed Run Time \(hh:mm:ss\) = (\d{2}:[0-5]\d:[0-5]\d)",
)
_CRITICAL_DURATION_HEADER = "Summary of Runs for Critical Duration Analysis"
_CRITICAL_PEAK = re.compile(r"Peak\s+(\d+):\s+(.+)")
_DURATION_PROBABILITY_COLUMNS = ("duration_hours", "ordinal", "coordinate", "peak_ordinal", "peak")
_EVENT_COLUMNS = ("Div", "Run", "AEP", "Depth", "TPat", "I.L.", "IL_F", "LR_F", "Peak")
_LEGEND = (
    "Div Number of discretised rainfall interval",
    "Run Number of run within given rainfall interval",
    "ARI ARI of stochastic rainfall depth",
    "Depth Depth (mm) of stochastic design rainfall burst",
    "TPat Rank of temporal pattern selected from *_mc.pat file for given duration",
    "I.L. Stochastic factor applied to initial loss parameter",
    "IL_F ARI-dependent deterministic factors applied to initial loss parameter",
    "LR_F ARI-dependent deterministic factors applied to loss rate parameter",
)


class _MCReportError(ValueError):
    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(message)
        self.line = line


def _fail(message: str, line: int | None = None) -> Never:
    raise _MCReportError(message, line)


def _one(doc: RorbDocument, pattern: str) -> tuple[int, re.Match[str]]:
    matches = [(i, match) for i, line in enumerate(doc.lines) if (match := re.fullmatch(pattern, line.strip()))]
    if len(matches) != 1:
        _fail("Missing, repeated or unadmitted MC boundary/header.", matches[0][0] + 1 if matches else None)
    return matches[0]


def _body(doc: RorbDocument, start: int, end: int) -> list[tuple[int, str]]:
    return [(i + 1, doc.lines[i].strip()) for i in range(start + 1, end) if doc.lines[i].strip()]


def _numeric(token: str, line: int, *, ordinal: bool = False) -> Value:
    if len(token) > 128 or _NUMERIC.fullmatch(token) is None:
        _fail("Unadmitted/nonfinite MC numeric spelling.", line)
    try:
        return integer(token, 1) if ordinal else number(token)
    except ValueError as exc:
        message = "Invalid/nonfinite MC numeric value."
        raise _MCReportError(message, line) from exc


def _append(section: Section, line: int, tokens: list[str], *, ordinals: tuple[str, ...] = ()) -> None:
    if len(tokens) != len(section.columns):
        _fail("MC table row has the wrong number of columns.", line)
    row: Record = {"line": line}
    for column, token in zip(section.columns, tokens, strict=True):
        row[column] = _numeric(token, line, ordinal=column in ordinals)
    section.rows.append(row)
    section.source_tokens.append(dict(zip(section.columns, tokens, strict=True)))


def _table(doc: RorbDocument, name: str, columns: tuple[str, ...]) -> Section:
    section = Section(name, list(columns), completeness="complete")
    doc.sections.append(section)
    return section


def _head(rows: list[tuple[int, str]], expected: list[str]) -> list[tuple[int, str]]:
    if len(rows) < len(expected) or [" ".join(text.split()) for _, text in rows[: len(expected)]] != expected:
        _fail("Missing or changed MC table column labels.", rows[0][0] if rows else None)
    return rows[len(expected) :]


def _preamble(doc: RorbDocument, duration_index: int, duration: str) -> None:
    patterns = (
        r"RORBWin Monte-Carlo Run Summary",
        r"\*+",
        r"Program version 6\.52 \(last updated .+\)",
        r"Copyright Monash University and Hydrology and Risk Consulting",
        r"Date run:\s+.+",
        r"Catchment file\s*:\s+.+",
        r"Rainfall location:\s+.+",
        r"Spatial pattern\s*:\s+.+",
        r"Areal Red\. Fact\.\s*:\s+.+",
        r"Loss factors\s*:\s+.+",
        r"Temporal pattern\s*:\s+Areal temporal patterns Monte-Carlo sampled from .+ based on\s+\d+ km² sample",
        r"Duration\(hr\)\s+(\d+(?:\.\d+)?)",
        r"Num avail\s+10",
        r"Parameters:\s+kc\s*=\s*\S+\s+m\s*=\s*\S+",
        r"Loss parameters\s+Initial loss \(mm\)\s+Cont\. loss \(mm/h\)",
        r"\S+\s+\S+",
    )
    rows = _body(doc, -1, duration_index)
    if len(rows) != len(patterns):
        _fail("Unadmitted MC preamble/extra records.")
    for (line, text), pattern in zip(rows, patterns, strict=True):
        if re.fullmatch(pattern, text) is None:
            _fail("Changed/unadmitted MC preamble field.", line)
    displayed_duration = rows[11][1].split()[-1]
    if exact_number(displayed_duration) != exact_number(duration):
        _fail("Conflicting MC displayed durations.", rows[11][0])


def _context(doc: RorbDocument, markers: list[tuple[int, re.Match[str]]]) -> tuple[str, int, int, str]:
    duration = markers[0][1][1]
    if _numeric(duration, markers[0][0] + 1) == 0:
        _fail("MC duration must be positive.", markers[0][0] + 1)
    runs = integer(markers[2][1][1], 1)
    allocation = _body(doc, markers[2][0], markers[3][0])
    if len(allocation) != 1:
        _fail("Unsupported MC allocation declaration.", markers[2][0] + 1)
    match = re.fullmatch(r"where the rainfall distribution is discretised into\s+(\d+) intervals\.", allocation[0][1])
    if match is None:
        _fail("Missing MC division declaration.", allocation[0][0])
    divisions = integer(match[1], 1)
    peak = markers[4][1][1]
    legend = _body(doc, markers[3][0], markers[4][0])
    if len(legend) != 10 or re.fullmatch(r"-+\s+-+", legend[0][1]) is None:
        _fail("Unsupported MC legend structure.", markers[3][0] + 1)
    if tuple(" ".join(text.split()) for _, text in legend[1:9]) != _LEGEND:
        _fail("Changed MC field meaning/units in legend.", markers[3][0] + 1)
    output = re.fullmatch(r"Peak\s+(\d+)\s+(.+)", legend[-1][1])
    if output is None or output[1] != peak:
        _fail("Ambiguous MC report-local output identity.", legend[-1][0])
    outputs = _table(doc, "mc_outputs", ("ordinal",))
    _append(outputs, legend[-1][0], [peak], ordinals=("ordinal",))
    outputs.rows[0]["description"] = output[2]
    doc.metadata.update(
        mc_duration_hours_token=duration,
        mc_runs_per_division=runs,
        mc_divisions=divisions,
        mc_peak_ordinal=peak,
    )
    return duration, runs, divisions, peak


def _checks(doc: RorbDocument, start: int, end: int) -> None:
    rows = _body(doc, start, end)
    patterns = (
        r"No\. of time increments in run\s*=\s*(\d+)",
        r"Simulation time increment \(hrs\)\s*=\s*(\d+(?:\.\d+)?)",
        r"Number of incs in rainfall burst\s*=\s*(\d+)",
        r"Number of sub- & intrstn-areas\s*=\s*(\d+)\s+(\d+)",
        r"Number of hydrographs to track\s*=\s*(1)",
    )
    if len(rows) != len(patterns):
        _fail("Unsupported MC model-check display.", start + 1)
    section = _table(doc, "mc_model_check", ())
    for (line, text), pattern in zip(rows, patterns, strict=True):
        match = re.fullmatch(pattern, text)
        if match is None:
            _fail("Unsupported MC model-check field or multiple peak layout.", line)
        tokens = match.groups()
        for token in tokens:
            _numeric(token, line)
        section.rows.append({"line": line, "label": text.split("=", 1)[0].strip()})
        section.source_tokens.append({str(i): token for i, token in enumerate(tokens)})


def _events(doc: RorbDocument, start: int, end: int, runs: int, divisions: int) -> None:
    section = _table(doc, "mc_events", _EVENT_COLUMNS)
    seen: set[tuple[int, int]] = set()
    for line, text in _body(doc, start, end):
        _append(section, line, text.split(), ordinals=("Div", "Run", "TPat"))
        division, run = int(str(section.rows[-1]["Div"])), int(str(section.rows[-1]["Run"]))
        if (division, run) in seen or division > divisions or run > runs:
            _fail("Duplicate or out-of-allocation MC event identity.", line)
        seen.add((division, run))
    # Count + unique bounded positive indices proves a full grid without constructing a huge declared grid.
    if len(seen) != runs * divisions:
        _fail("Missing/truncated MC event allocation.", start + 1)


def _tp_diagnostic(doc: RorbDocument, start: int, end: int) -> None:
    rows = _body(doc, start, end)
    if (
        len(rows) != 2
        or re.fullmatch(r"Pattern#:\s+.+", rows[0][1]) is None
        or re.fullmatch(r"Freq%\s*:\s+.+", rows[1][1]) is None
    ):
        _fail("Malformed MC temporal-pattern diagnostic.", start + 1)
    patterns = rows[0][1].split(":", 1)[1].split()
    if ":" not in rows[1][1]:
        _fail("Missing MC TP frequency boundary.", rows[1][0])
    frequencies = rows[1][1].split(":", 1)[1].split()
    if len(patterns) != 10 or len(frequencies) != len(patterns):
        _fail("Unadmitted MC pattern diagnostic width.", rows[0][0])
    section = _table(doc, "mc_tp_diagnostic", ("TPat", "frequency_percent"))
    for pattern, frequency in zip(patterns, frequencies, strict=True):
        _append(section, rows[1][0], [pattern, frequency], ordinals=("TPat",))
        section.rows[-1]["pattern_line"] = rows[0][0]
    _percentages(section, ("frequency_percent",))
    if [row["TPat"] for row in section.rows] != list(range(1, 11)):
        _fail("Ambiguous MC pattern ranks.", rows[0][0])
    for event in doc.section("mc_events").rows:
        if int(str(event["TPat"])) > 10:
            _fail("MC event rank outside printed diagnostic scope.", int(str(event["line"])))


def _percentages(section: Section, columns: tuple[str, ...]) -> None:
    for i, row in enumerate(section.rows):
        for column in columns:
            if not 0 <= section.source_decimal(i, column) <= 100:
                _fail("MC diagnostic percentage outside [0,100].", int(str(row["line"])))


def _loss_diagnostics(doc: RorbDocument, markers: list[tuple[int, re.Match[str]]]) -> None:
    rows = _head(_body(doc, markers[6][0], markers[7][0]), ["Percentile Initial Loss"])
    section = _table(doc, "mc_loss_percentiles", ("percentile", "value"))
    for line, text in rows:
        _append(section, line, text.split())
    if [integer(tokens["percentile"]) for tokens in section.source_tokens] != list(range(0, 101, 5)):
        _fail("Unadmitted/truncated MC percentile grid.", markers[6][0] + 1)
    rows = _head(
        _body(doc, markers[7][0], markers[8][0]),
        ["Upper Limit Init Loss Upper Limit Init Loss", "(Lin intvl) Freq(%) (Log intvl) Freq(%)"],
    )
    if len(rows) != 11:
        _fail("Truncated MC loss histogram or totals.", markers[7][0] + 1)
    histogram = _table(doc, "mc_loss_histogram", ("linear_limit", "linear_percent", "log_limit", "log_percent"))
    for line, text in rows[:-1]:
        _append(histogram, line, text.split())
    _percentages(histogram, ("linear_percent", "log_percent"))
    totals = _table(doc, "mc_loss_histogram_totals", ("linear_percent", "log_percent"))
    _append(totals, rows[-1][0], rows[-1][1].split())
    _percentages(totals, ("linear_percent", "log_percent"))


def _flow_summary(doc: RorbDocument, markers: list[tuple[int, re.Match[str]]], peak: str) -> None:
    rows = _head(_body(doc, markers[8][0], markers[9][0]), ["Peak Min Value Max value Description"])
    if len(rows) != 1:
        _fail("Unadmitted multiple/missing MC peak extrema.", markers[8][0] + 1)
    tokens = rows[0][1].split(maxsplit=3)
    if len(tokens) != 4 or tokens[0] != peak:
        _fail("Ambiguous MC extrema output identity.", rows[0][0])
    extrema = _table(doc, "mc_flow_extrema", ("ordinal", "minimum", "maximum"))
    _append(extrema, rows[0][0], tokens[:3], ordinals=("ordinal",))
    extrema.rows[0]["description"] = tokens[3]
    if extrema.source_decimal(0, "minimum") > extrema.source_decimal(0, "maximum"):
        _fail("Reversed MC displayed extrema.", rows[0][0])
    rows = _head(_body(doc, markers[9][0], markers[10][0]), [f"No. AEP(1inY) Peak {peak}"])
    # Authentic 6.52 reports may omit endpoint targets (#324).
    # Row count and the mandatory footer do not prove target completeness.
    if len(rows) not in (10, 13, 16):
        _fail("Truncated/unadmitted MC selected-probability summary.", markers[9][0] + 1)
    summary = _table(doc, "mc_probability_summary", ("ordinal", "coordinate", "Peak"))
    for line, text in rows:
        tokens = text.split()
        flagged = bool(tokens and tokens[-1].endswith("*"))
        raw_peak = tokens[-1] if tokens else ""
        if flagged:
            tokens[-1] = raw_peak[:-1]
        _append(summary, line, tokens, ordinals=("ordinal",))
        summary.rows[-1]["unreliable"] = flagged
        summary.source_tokens[-1]["peak_with_marker"] = raw_peak
    if [row["ordinal"] for row in summary.rows] != list(range(1, len(rows) + 1)):
        _fail("Duplicate/out-of-order MC summary ordinals.", markers[9][0] + 1)
    coordinates = [summary.source_decimal(i, "coordinate") for i in range(len(rows))]
    if coordinates[0] < 1 or any(left >= right for left, right in pairwise(coordinates)):
        _fail("Invalid or non-increasing MC summary probability coordinates.", markers[9][0] + 1)
    if len(rows) != 16:
        summary.completeness = "unverified"
        doc.issue(
            "mc_summary_target_coverage_unverified",
            "Observed summary rows retained; completeness of the requested target set is not established.",
            markers[9][0] + 1,
        )


def _read_structure(doc: RorbDocument) -> None:
    markers = [_one(doc, pattern) for pattern in _MARKERS]
    indices = [line for line, _ in markers]
    if indices != sorted(set(indices)):
        _fail("MC sections are repeated, reordered or overlap.")
    _preamble(doc, indices[0], markers[0][1][1])
    underline = _body(doc, indices[0], indices[1])
    if len(underline) != 1 or re.fullmatch(r"~+", underline[0][1]) is None:
        _fail("Unadmitted MC duration block.", indices[0] + 1)
    if any(line.strip() for line in doc.lines[indices[-1] + 1 :]):
        _fail("Unadmitted trailing MC records.", indices[-1] + 2)
    duration, runs, divisions, peak = _context(doc, markers)
    doc.metadata["mc_elapsed_token"] = markers[-1][1][1]
    _checks(doc, indices[1], indices[2])
    _events(doc, indices[4], indices[5], runs, divisions)
    _tp_diagnostic(doc, indices[5], indices[6])
    _loss_diagnostics(doc, markers)
    _flow_summary(doc, markers, peak)
    doc.metadata["mc_duration_hours_token"] = duration


def _duration_columns(header: str, line: int) -> tuple[str, ...]:
    base = _EVENT_COLUMNS[:5]
    fields = header.split()
    if fields[5:7] == ["%Filt", "FType"]:
        base += ("%Filt", "FType")
    base += ("Pb", *_EVENT_COLUMNS[5:8])
    suffix = fields[len(base) :]
    peaks = tuple(f"Peak {i:02}" for i in range(1, len(suffix) // 2 + 1))
    if tuple(fields[: len(base)]) != base or not peaks or " ".join(suffix) != " ".join(peaks):
        _fail("Unsupported MC duration event column labels.", line)
    return base + peaks


def _duration_events(
    rows: list[tuple[int, str]], events: Section, warnings: Section, duration: str, runs: int, divisions: int
) -> None:
    count = 0
    duration_hours = number(duration)
    columns = events.columns[1:]
    for line, text in rows:
        if text.startswith("Routing calcs. not converging, time inc."):
            warnings.rows.append({"line": line, "duration_hours": duration_hours, "message": text})
            warnings.source_tokens.append({"duration_hours": duration, "message": text})
            continue
        tokens = text.split()
        if len(tokens) != len(columns):
            _fail("MC duration event has the wrong number of columns.", line)
        expected = (count // runs + 1, count % runs + 1)
        if (integer(tokens[0], 1), integer(tokens[1], 1)) != expected or expected[0] > divisions:
            _fail("Out-of-order or out-of-allocation MC duration event identity.", line)
        row: Record = {"line": line, "duration_hours": duration_hours}
        for column, token in zip(columns, tokens, strict=True):
            if column == "FType":
                if token not in ("N", "Y", "U"):
                    _fail("Unsupported MC embedded-burst filter type.", line)
                row[column] = token
            else:
                row[column] = _numeric(token, line, ordinal=column in ("Div", "Run", "TPat"))
        events.rows.append(row)
        events.source_tokens.append(dict(zip(events.columns, (duration, *tokens), strict=True)))
        count += 1
    if count != runs * divisions:
        _fail("Missing/truncated MC duration event allocation.", rows[-1][0] if rows else None)


def _duration_allocation(rows: list[tuple[int, str]]) -> tuple[int, int]:
    patterns = (_MARKERS[2], r"where the rainfall distribution is discretised into\s+(\d+) intervals\.")
    counts: list[int] = []
    for pattern in patterns:
        values = [match[1] for _, text in rows if (match := re.fullmatch(pattern, text))]
        if len(values) != 1:
            _fail("Missing or repeated MC duration allocation.")
        counts.append(integer(values[0], 1))
    return counts[0], counts[1]


def _duration_outputs(rows: list[tuple[int, str]], outputs: Section, duration: str, peaks: tuple[str, ...]) -> None:
    actual: list[str] = []
    for line, text in rows:
        if (match := re.fullmatch(r"Peak\s+(\d+)\s+(.+)", text)) is None:
            continue
        ordinal, description = match.groups()
        actual.append(f"Peak {ordinal}")
        outputs.rows.append(
            {
                "line": line,
                "duration_hours": number(duration),
                "ordinal": integer(ordinal, 1),
                "description": description,
            }
        )
        outputs.source_tokens.append({"duration_hours": duration, "ordinal": ordinal, "description": description})
    if tuple(actual) != peaks:
        _fail("Ambiguous MC duration output identity.")


def _duration_probability_table(body: list[tuple[int, str]], duration: str, peaks: tuple[str, ...]) -> Section | None:
    markers = [index for index, (_, text) in enumerate(body) if re.fullmatch(_MARKERS[9], text)]
    if not markers:
        return None
    if len(markers) != 1:
        _fail("Repeated MC duration probability summary.", body[markers[1]][0])
    marker = markers[0]
    stop = next((i for i, (_, text) in enumerate(body) if text == _CRITICAL_DURATION_HEADER), len(body))
    rows = _head(body[marker + 1 : stop], [f"No. AEP(1inY) {' '.join(peaks)}"])
    if not rows:
        _fail("Empty MC duration probability summary.", body[marker][0])
    summary = Section("mc_duration_probability_summary", list(_DURATION_PROBABILITY_COLUMNS))
    previous = None
    for expected, (line, text) in enumerate(rows, start=1):
        tokens = text.split()
        if len(tokens) != len(peaks) + 2 or _numeric(tokens[0], line, ordinal=True) != expected:
            _fail("Missing, repeated or out-of-order MC duration probability row.", line)
        ordinal, coordinate, *values = tokens
        probability = exact_number(coordinate)
        if probability < 1 or (previous is not None and probability <= previous):
            _fail("Invalid or non-increasing MC duration probability coordinate.", line)
        previous = probability
        for peak, token in zip(peaks, values, strict=True):
            _append(
                summary,
                line,
                [duration, ordinal, coordinate, peak.split()[1], token.removesuffix("*")],
                ordinals=("ordinal", "peak_ordinal"),
            )
            summary.rows[-1]["unreliable"] = token.endswith("*")
            summary.source_tokens[-1]["peak_with_marker"] = token
    return summary


def _collect_duration_probabilities(
    doc: RorbDocument,
    summaries: Section,
    body: list[tuple[int, str]],
    duration: str,
    peaks: tuple[str, ...],
) -> bool:
    try:
        table = _duration_probability_table(body, duration, peaks)
    except ValueError as exc:
        summaries.valid = False
        doc.issue("mc_invalid_duration_probability_summary", str(exc), getattr(exc, "line", None))
        return False
    if table is None:
        return False
    summaries.rows.extend(table.rows)
    summaries.source_tokens.extend(table.source_tokens)
    return True


def _critical_probability_rows(
    rows: list[tuple[int, str]], summary: Section, site: str, description: str, duration_columns: tuple[str, ...]
) -> None:
    previous = None
    for expected, (line, text) in enumerate(rows, start=1):
        tokens = text.split()
        if len(tokens) != len(duration_columns) + 5 or tokens[-1] != "hour":
            _fail("Unexpected MC critical duration probability row layout.", line)
        ordinal, coordinate, *values = tokens[:-1]
        if _numeric(ordinal, line, ordinal=True) != expected:
            _fail("Missing, repeated or out-of-order MC critical duration ordinal.", line)
        probability = exact_number(coordinate)
        # The critical duration table displays reciprocal AEP at integer precision.
        # Distinct source targets can therefore have the same printed coordinate.
        if probability < 1 or (previous is not None and probability < previous):
            _fail("Invalid or decreasing MC critical duration probability coordinate.", line)
        previous = probability
        _append(summary, line, [site, ordinal, coordinate, *values], ordinals=("peak_ordinal", "ordinal"))
        if exact_number(values[-1]) not in map(exact_number, duration_columns):
            _fail("MC critical duration does not identify a reported duration.", line)
        summary.rows[-1]["description"] = description
        summary.source_tokens[-1]["description"] = description


def _critical_duration_summary(
    doc: RorbDocument, start: int, stop: int, durations: tuple[str, ...], peaks: tuple[str, ...]
) -> Section:
    body = _body(doc, start, stop)
    if not body or re.fullmatch(r"~+", body[0][1]) is None:
        _fail("Missing MC critical duration heading divider.", start + 1)
    headers = [(i, match) for i, (_, text) in enumerate(body) if (match := _CRITICAL_PEAK.fullmatch(text))]
    if not headers or headers[0][0] != 1 or tuple(f"Peak {match[1]}" for _, match in headers) != peaks:
        _fail("MC critical duration headings do not match the reported peak ordinals.", start + 1)
    columns = ("peak_ordinal", "ordinal", "coordinate", *(f"{d} hour" for d in durations), "maximum", "critical_hours")
    summary = Section("mc_critical_duration_summary", list(columns))
    ends = [index for index, _ in headers[1:]] + [len(body)]
    header = " ".join(("Num AEP (1:Y)", *(f"{d} hour" for d in durations), "Maximum Tcrit"))
    for (index, match), end in zip(headers, ends, strict=True):
        rows = _head(body[index + 1 : end], [header])
        if not rows:
            _fail("Empty MC critical duration probability table.", body[index][0])
        _critical_probability_rows(rows, summary, match[1], match[2], durations)
    return summary


def _collect_critical_duration(
    doc: RorbDocument, last: int, footer: int, durations: tuple[str, ...], peaks: tuple[str, ...]
) -> None:
    markers = [i for i in range(last, footer) if doc.lines[i].strip() == _CRITICAL_DURATION_HEADER]
    if not markers:
        return
    try:
        if len(markers) != 1:
            _fail("Repeated MC critical duration summary.", markers[1] + 1)
        summary = _critical_duration_summary(doc, markers[0], footer, durations, peaks)
    except ValueError as exc:
        doc.issue("mc_invalid_critical_duration_summary", str(exc), getattr(exc, "line", None))
    else:
        doc.sections.append(summary)
        doc.metadata["mc_critical_duration_table_complete"] = True


def _read_duration_tables(doc: RorbDocument, durations: list[tuple[int, str]]) -> None:
    footer, _ = _one(doc, _MARKERS[-1])
    if footer <= durations[-1][0] or any(line.strip() for line in doc.lines[footer + 1 :]):
        _fail("Missing terminal MC footer or trailing records.", footer + 1)
    hours = [exact_number(token) for _, token in durations]
    if hours[0] <= 0 or any(left >= right for left, right in pairwise(hours)):
        _fail("Repeated or out-of-order MC duration.")
    outputs = _table(doc, "mc_duration_outputs", ("duration_hours", "ordinal", "description"))
    warnings = _table(doc, "mc_routing_warnings", ("duration_hours", "message"))
    events: Section | None = None
    summaries = Section("mc_duration_probability_summary", list(_DURATION_PROBABILITY_COLUMNS))
    summary_blocks = 0
    for (start, duration), (stop, _) in pairwise([*durations, (footer, "")]):
        body = _body(doc, start, stop)
        headers = [i for i, (_, text) in enumerate(body) if tuple(text.split()[:5]) == _EVENT_COLUMNS[:5]]
        endings = [i for i, (_, text) in enumerate(body) if text == _MARKERS[8]]
        if len(headers) != 1 or len(endings) != 1 or headers[0] >= endings[0]:
            _fail("Missing or repeated MC duration event header/analysis boundary.", start + 1)
        head, end = headers[0], endings[0]
        columns = ("duration_hours", *_duration_columns(body[head][1], body[head][0]))
        if events is None:
            events = _table(doc, "mc_duration_events", columns)
        elif columns != tuple(events.columns):
            _fail("MC duration event columns change between durations.", body[head][0])
        runs, divisions = _duration_allocation(body[:head])
        peaks = tuple(c for c in columns if c.startswith("Peak "))
        _duration_outputs(body[:head], outputs, duration, peaks)
        _duration_events(body[head + 1 : end], events, warnings, duration, runs, divisions)
        summary_blocks += _collect_duration_probabilities(doc, summaries, body[end + 1 :], duration, peaks)
    if summaries.rows or not summaries.valid:
        if summary_blocks != len(durations):
            summaries.completeness = "incomplete"
        doc.sections.append(summaries)
    if events is not None:
        peak_columns = tuple(column for column in events.columns if column.startswith("Peak "))
        _collect_critical_duration(doc, durations[-1][0], footer, tuple(token for _, token in durations), peak_columns)
    doc.metadata["mc_duration_event_tables_complete"] = True
    doc.metadata["mc_duration_probability_tables_complete"] = summary_blocks == len(durations)


def read_mc_output(doc: RorbDocument) -> None:
    """Read admitted printed MC tables without inferring effective events or frequency."""
    report_metadata(doc)
    doc.metadata.update(
        mc_structure_complete=False,
        mc_peak_unit=None,
        mc_physical_site_id=None,
        mc_probability_interpretation=None,
        mc_native_event_weights=None,
        mc_exact_effective_inputs=False,
        mc_frequency_law=None,
    )
    versions = [
        line.split()[2] for line in doc.lines if line.strip().startswith("Program version ") and len(line.split()) > 2
    ]
    if versions != ["6.52"]:
        doc.issue("mc_profile_not_admitted", "Only the source-admitted 6.52 printed layout is supported.")
        return
    if any(diagnostic.severity == "error" for diagnostic in doc.diagnostics):
        return
    durations = [
        (i, match[1]) for i, line in enumerate(doc.lines) if (match := re.fullmatch(_MARKERS[0], line.strip()))
    ]
    try:
        if len(durations) > 1:
            _read_duration_tables(doc, durations)
        else:
            _read_structure(doc)
    except ValueError as exc:
        for section in doc.sections:
            if section.name.startswith("mc_"):
                section.valid, section.completeness = False, "incomplete"
        doc.issue("mc_invalid_structure", str(exc), getattr(exc, "line", None), error=True)
        return
    if any(diagnostic.severity == "error" for diagnostic in doc.diagnostics):
        return
    doc.metadata["mc_structure_complete"] = len(durations) == 1
    doc.issue(
        "mc_scientific_fields_unavailable",
        "Printed MC structure only: peak units/site, probability convention, weights and effective events remain unavailable.",
    )
    # Partial means the printed subset is usable but not a fully interpreted native/scientific document.
