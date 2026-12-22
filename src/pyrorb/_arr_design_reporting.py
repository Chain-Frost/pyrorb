"""Report prepared design events using the same rows as ordinary project batches."""

from __future__ import annotations

import csv
import io
import json
from typing import cast

from .project_batch import ProjectBatchReport


def _loss_summary(record: dict[str, object]) -> str:
    loss = cast("dict[str, object]", record["loss"])
    selected = loss.get("preburst_percentile")
    default = " (default)" if loss.get("preburst_percentile_defaulted") else ""
    return (
        f"{record['tp_label']} (ARR event {record['original_tp_id']}; {record['event_id']}): "
        f"{loss['method']}; preburst percentile={selected}{default}; "
        f"PB={loss['preburst_applied_depth_mm']} mm ({loss['preburst_depth_basis']}); "
        f"source PB={loss['preburst_source_depth_mm']} mm; ratio={loss['preburst_ratio']}; "
        f"loss source={loss['storm_loss_source']}; basis={loss['loss_basis']}; "
        f"storm IL={loss['storm_initial_loss_mm']} mm; burst IL={loss['burst_initial_loss_mm']}; "
        f"CL={loss['continuing_loss_mm_per_hour']} mm/h; excess={loss['preburst_excess_handling']}; "
        f"burst start={record['burst_start_seconds']} s; "
        f"source={loss.get('source_profile')}/{loss.get('policy_version')}/{loss['source_sha256']}; "
        f"source versions PB/loss={loss.get('source_preburst_version')}/{loss.get('source_loss_version')}; "
        f"profile={json.dumps(loss.get('preburst_profile'), ensure_ascii=False, sort_keys=True)}"
    )


def summary_text(effective: dict[str, object], *, recifd: bool, routed_count: int, succeeded: bool) -> str:
    """Short overall status; full generated-input and routed evidence live in separate files."""
    lines = [
        (
            "ARR2026 explicit RecIFD design rainfall (caller-declared point depth / published ARF)"
            if recifd
            else "ARR2019 deterministic design rainfall (BoM / published ARF)"
        ),
        f"Method: {effective['method_profile']}",
        f"Input: {effective['prepared_population']}/{effective['expected_population']} events prepared",
        f"Input population complete: {effective['input_population_complete']}",
        f"Routed events: {routed_count}",
        f"Routed statuses: {effective['routing_status_counts']}",
        f"Overall: {'computed_unvalidated' if succeeded else 'incomplete'}",
        "Generated-input reference acceptance: not assessed",
        "Routed original-native parity: not assessed",
        "Critical duration/representative event: not selected (rule unverified)",
    ]
    lines.extend(
        f"FAILED {cell['duration_min']} min / {cell['aep_label']}: {cell['error']}"
        for cell in cast("list[dict[str, object]]", effective["cells"])
        if cell["status"] != "ready"
    )
    lines.extend(
        _loss_summary(record)
        for record in cast("list[dict[str, object]]", effective["members"])
        if record["status"] == "ready"
    )
    return "\n".join(lines) + "\n"


def design_csv(routed: ProjectBatchReport, records: list[dict[str, object]]) -> str:
    """Append producer loss provenance without changing the common routed CSV contract."""
    members = {str(record["event_id"]): record for record in records if record["status"] == "ready"}
    tp_fields = (
        "tp_label",
        "original_tp_id",
        "source_order",
        "ensemble_order",
        "duration_min",
        "aep_label",
        "pattern_kind",
        "tp_region",
        "tp_aep_band",
        "tp_area_bin",
        "tp_source_sha256",
    )
    fields = (
        "method",
        "preburst_percentile",
        "preburst_percentile_defaulted",
        "preburst_applied_depth_mm",
        "preburst_source_depth_mm",
        "preburst_ratio",
        "preburst_depth_basis",
        "storm_loss_source",
        "loss_basis",
        "storm_initial_loss_mm",
        "burst_initial_loss_mm",
        "continuing_loss_mm_per_hour",
        "preburst_excess_handling",
        "source_sha256",
        "source_profile",
        "policy_version",
        "source_preburst_version",
        "source_loss_version",
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    header = routed.csv_header
    writer.writerow((*header, *tp_fields, *(f"design_{field}" for field in fields), "design_preburst_profile_id"))
    event_column = header.index("event_id")
    # Every sample and diagnostic for one event shares the same provenance.
    previous: str | None = None
    extra: tuple[object, ...] = ()
    for row in routed.iter_csv_rows():
        event_id = str(row[event_column])
        if event_id != previous:
            member = members.get(event_id, {})
            loss = cast("dict[str, object]", member.get("loss", {}))
            profile = cast("dict[str, object]", loss.get("preburst_profile") or {})
            extra = (
                *(member.get(field) for field in tp_fields),
                *(loss.get(field) for field in fields),
                profile.get("id"),
            )
            previous = event_id
        writer.writerow((*row, *extra))
    return output.getvalue()
