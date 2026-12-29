"""Connect PyRORB reporting and TUFLOW export to Ryan Hydrology storms."""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from ryan_core.functions.csv_safety import safe_cell
from ryan_hydrology.functions.hydrology.nested_storms import StormResult
from ryan_hydrology.functions.hydrology.storm_robustness import StormPeak, StormReview, review_storms

from pyrorb.arr_result_summary import DeterministicSummary, select_engineering_design
from pyrorb.tuflow_rainfall import PreparedRainfallBoundary, build_prepared_tuflow_rainfall


def review_pyrorb_summary(
    summary: DeterministicSummary, *, site_id: str, aep_label: str, durations_min: Sequence[int]
) -> StormReview:
    """Diagnose a PyRORB result from read_deterministic_results for one site and AEP.

    Supply the independently planned durations. PyRORB checks the ten-member
    population and common elapsed horizon. TP is the one-based ensemble order.
    The event ID is retained for joining each omission to its source member.
    A zero median has no positive design winner, even if the diagnostic reports ties.
    """
    if not site_id or not aep_label:
        msg = "Specify both a physical site ID and an AEP label"
        raise ValueError(msg)
    records = [
        row
        for row in select_engineering_design(summary, statistic="median", representative="none")
        if row["site_id"] == site_id and row["aep_label"] == aep_label
    ]
    if len(records) != 1 or records[0]["status"] not in (
        "selected_duration_only",
        "tied_critical_durations",
        "no_positive_median",
    ):
        msg = "Expected one complete, comparable PyRORB site/AEP population"
        raise ValueError(msg)
    peaks: list[StormPeak] = []
    for cell in summary.data["cell_sites"]:
        if cell["site_id"] != site_id or cell["aep_label"] != aep_label:
            continue
        for member in cell["members"]:
            if member["metric_status"] != "complete" or member["site_id"] != site_id:
                msg = "Incomplete or misidentified PyRORB site member"
                raise ValueError(msg)
            peaks.append(
                StormPeak(
                    f"{site_id} / {aep_label}",
                    member["event_id"],
                    cell["duration_min"],
                    member["ensemble_order"],
                    member["peak_m3_s"],
                )
            )
    return review_storms(peaks, durations_min=durations_min, tps=range(1, 11))


def build_gross_boundary(storms: Mapping[str, StormResult]) -> PreparedRainfallBoundary:
    """Use PyRORB's STEPPED writer for named gross nested storms sharing one clock.

    Include preburst intervals in the physical clock. Round-trip each mm depth
    through its shortest float string. PyRORB adds any required boundary tail.
    This adapter never pads, resamples or applies rainfall losses.
    """
    entries = tuple(storms.items())
    clocks = {(storm.timestep_min, len(storm.gross_mm)) for _, storm in entries}
    if len(clocks) != 1:
        msg = "Require one or more storms with the same timestep and interval count"
        raise ValueError(msg)
    step, count = clocks.pop()
    for name, storm in entries:
        if safe_cell(name) != name:
            msg = "Formula-like rainfall column names are unsafe for CSV"
            raise ValueError(msg)
        if (
            type(storm.timestep_min) is not int
            or step <= 0
            or type(storm.duration_min) is not int
            or storm.duration_min <= 0
            or type(storm.preburst_intervals) is not int
            or storm.preburst_intervals < 0
            or (count - storm.preburst_intervals) * step != storm.duration_min
        ):
            msg = f"Inconsistent burst duration, timestep or preburst interval count for {name!r}"
            raise ValueError(msg)
    return build_prepared_tuflow_rainfall(
        kind="gross",
        columns=tuple(name for name, _ in entries),
        time_edges_seconds=tuple(i * step * 60 for i in range(count + 1)),
        depths_mm=tuple(tuple(Decimal(str(depth)) for depth in storm.gross_mm) for _, storm in entries),
    )
