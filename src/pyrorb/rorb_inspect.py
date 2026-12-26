"""Read-only RORB inspect/validate dispatcher; never launches a native executable."""

from __future__ import annotations

from pathlib import Path

from .rorb_codec import FormatProblem, is_graphical_cat, parse_catg, parse_stm
from .rorb_documents import Diagnostic, Inspection, RorbSource, SourceField
from .rorb_ge_profile import graphical_catg_source_fields
from .rorb_model import CatchmentModel
from .rorb_out import inspect_output
from .rorb_par import inspect_par_bytes


def inspect_file(path: Path) -> Inspection:
    """Return structured diagnostics while preserving the original source file."""
    payload = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".par":
        return inspect_par_bytes(payload, source_path=path.absolute())
    source = RorbSource.from_bytes(path, payload)
    if suffix == ".cat" and is_graphical_cat(payload):
        suffix = ".catg"
    if suffix == ".out":
        return inspect_output(source)
    if suffix in {".catg", ".stm"}:
        try:
            parsed = parse_catg(payload) if suffix == ".catg" else parse_stm(payload)
        except FormatProblem as exc:
            diagnostic = Diagnostic(
                exc.code, str(exc), "unsupported" if exc.status == "unsupported" else "error", exc.line
            )
            if suffix == ".catg" and exc.status == "unsupported":
                fields = graphical_catg_source_fields(payload)
                if fields:
                    return Inspection("catg", "partial", source, (diagnostic,), fields)
            status = "unsupported" if exc.status == "unsupported" else "invalid"
            return Inspection(suffix.removeprefix("."), status, source, (diagnostic,))
        fields = tuple(
            SourceField(item.line, item.field, item.source_text, source.lines[item.line - 1])
            for item in parsed.source_map
        )
        notes = (Diagnostic("execution_unverified", "Parsed syntax is not native or S2 numerical approval", "warning"),)
        if isinstance(parsed.model, CatchmentModel):
            return Inspection(parsed.dialect, "parsed", source, notes, fields, catchment=parsed.model)
        return Inspection(parsed.dialect, "parsed", source, notes, fields, storm=parsed.model)
    if suffix in {".cat", ".dat"}:
        return Inspection(
            suffix.removeprefix("."),
            "unsupported",
            source,
            (Diagnostic("fixture_required", "Combined/text grammar is not characterised", "unsupported"),),
        )
    return Inspection(
        "unknown",
        "unsupported",
        source,
        (Diagnostic("unknown_extension", "File type is not a supported RORB inspection format", "unsupported"),),
    )
