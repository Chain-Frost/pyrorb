# Static result plots

Use `pyrorb.result_plots` with existing results. The Python API retains physical clocks and exposes the samples as JSON and CSV. For static rendering, install Matplotlib separately with `python -m pip install matplotlib`. Only rendering imports it. Calling `figure()` creates a standalone Matplotlib figure without opening a window. Choose fresh output paths because Matplotlib can overwrite files.

## Event, temporal pattern and engine overlays

```python
from pathlib import Path
from pyrorb.engine_execution import run_engine_project
from pyrorb.result_plots import hydrographs

event = run_engine_project(Path("project.json"))
site = event.requested_print_ids[0]
view = hydrographs([event], site)
print(view.to_csv())
print(view.to_json())
view.figure().savefig("hydrograph.svg")
```

Pass several computed outcomes for temporal pattern ensembles or engine comparisons. Confirm that the same print ID identifies the same physical site across inputs. The event ID and effective engine/profile distinguish lines. The plot keeps each original elapsed grid, including different end times. Refused results, duplicate series identities and non-increasing clocks raise errors. Overlay agreement alone establishes no numerical acceptance.

For a combined hyetograph and hydrograph, supply `rainfall_mm` for a single event. Supply one depth in mm for each successive pair of physical times, including explicit dry intervals. The CSV records interval ends. The bars extend left from each end to its preceding sample. No resampling or rainfall inference occurs.

## Design storm selection

Supply the original parsed effective and routed dictionaries from the same deterministic batch.

```python
from pyrorb.arr_result_summary import summarize_deterministic_results
from pyrorb.result_plots import critical_hydrograph, duration_boxplots

summary = summarize_deterministic_results(effective, routed)
boxes = duration_boxplots(summary, site, "1%")
boxes.figure().savefig("duration.pdf")
critical = critical_hydrograph(
    effective, routed, site, "1%", representative="upper_middle"
)
critical.figure().savefig("critical.png", dpi=300)
```

Boxes require complete comparable populations within each duration and preserve individual event IDs in the data exports. They do not rank durations. The critical hydrograph uses the [existing engineering policies](ARR_DETERMINISTIC_RESULTS.md), including the common horizon requirement. Choose `statistic`, `representative` and `critical_ranking` explicitly when changing the policy. Missing selections, unresolved ties and ineligible populations yield no critical plot. Native selection remains unverified.

## Other views

| Function | Input and interpretation |
| --- | --- |
| `storage(event, storage_id, quantity)` | Retained fixed-storage `"flow"` (inflow and outflow), `"level"` (elevation) or `"volume"`. Missing levels are never inferred. |
| `continuity(balance, hours, reach)` | A conservative reach balance and its endpoint times. The residual is storage change minus net integrated inflow in m³, plotted at interval ends. |
| `frequency(curve, [0.01, 0.02, 0.1])` | A weighted frequency curve and target AEP fractions. The x-axis shows percent. Markers show provisional estimates, including resolved zero atoms. Connecting lines are visual guides only. |
| `convergence(checkpoints, 0.01)` | Complete curves from increasing nested populations with one scope. The x-axis counts positive-weight events. This diagnostic does not establish independent-seed convergence. |
| `peak_map(event, locations, axes=ax)` | Explicit mapping from print ID to an (x, y) pair in the catchment axes' coordinate system. Pass existing geometry axes or omit them for a standalone site plot. Returns the figure directly. |

Frequency views use canonical estimates and refuse incomplete targets. Site coordinates and rainfall intervals are caller-supplied bindings. Verify them against the source model before drawing engineering conclusions. Keep original results for provenance, native clock tokens, statuses and metrology. Plot exports are derived views.
