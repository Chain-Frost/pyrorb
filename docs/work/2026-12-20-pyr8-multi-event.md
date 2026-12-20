# Shared routing across events and independent validation

Use one ordinary fixed-loss DESIGN project per historical storm. Each must
represent the same catchment and physical print using the same saved
python-cmd profile. Use [external targets](2026-12-20-pyr7-c-calibration.md)
with their original physical clocks. The example assumes three independently
prepared storms and peak observations in m³/s.

```python
from pathlib import Path

from pyrorb.calibration import Target
from pyrorb.multi_event import Candidate, Event, EventLoss, search, validate


def main() -> None:
    events = (
        Event(Path("march.json"), Target("march", "print_1", peak_m3_s=120), weight=2),
        Event(Path("july.json"), Target("july", "print_1", peak_m3_s=90), weight=1),
    )
    losses = (EventLoss("march", 10, 1), EventLoss("july", 4, 0.5))
    choices = (Candidate("a", 2, 0.8, losses), Candidate("b", 3, 0.8, losses))
    report = search(events, choices, objective="peak_error_m3_s", budget=4, workers=2)
    for row in report.ranked():
        print(row.candidate.candidate_id, row.objective_value, row.per_event)

    # Deliberate selection after checking both signed residuals.
    replay = report.replay("a", "march", Path("march.json"))
    print(replay.model_sha256)
    holdout = Event(Path("may.json"), Target("may", "print_1", peak_m3_s=115), weight=1)
    validation = validate(report, "a", (holdout,), (EventLoss("may", 7, 1),))
    print(validation.to_json())


if __name__ == "__main__":
    main()
```

Each candidate sets one Kc and m across all events, with explicit storm IL
(mm) and CL (mm/h) joined by event ID. Budget counts all event-candidate
pairs before repeated trial settings are shared within each event. The
default uses one worker. Larger counts parallelise whole events in input
order. Use the main guard for process spawning.

Choose one objective from the single-event API. The aggregate is the
weighted mean of absolute signed errors, RMSE or one minus NSE/KGE.
Smaller values rank first with stable ties. Each event requires a positive
weight. One undefined metric or failed trial excludes that entire candidate
from ranking. Inspect the individual statuses and scores retained in
`per_event` in event order. `reports` holds one search report per event
with unique trials and full provenance. The original projects stay unchanged.

Reserve validation storms before calibration. Freeze a candidate and
estimate validation losses independently before examining the held-out
discharges. Validation accepts one candidate, preserves the objective and
records a hash of the calibration report. It cannot rank alternatives.
Duplicate event IDs, identical forcing ignoring labels, decimal padding and reporting horizon, and identical
complete observed series on identical clocks are rejected. Equal scalar
peaks may occur independently. These checks cannot establish statistical
independence, detect all transformed duplicates or verify loss provenance.
Use independent records to establish those facts. Neither a successful
calculation nor peak agreement establishes full hydrograph fidelity.
