# Fixed-loss calibration of one DESIGN event (#435)

Use a project with the measured rainfall on its original physical clock, a
selected physical print corresponding to the gauge, and saved
`python-cmd/cmd-6.44`. The storm must be a DESIGN calculation without
embedded observations. The measured flow is an external scoring target.
This preserves supplied IL and CL and leaves the observed FIT/TEST
loss-balancing and #385 routing trials unchanged. Confirm the site and event
association yourself. A matching print identifier cannot establish that an
external gauge measured the same storm.

## Reproducible example

From the public checkout with PyRORB installed, create the synthetic example
once. The following CLI evaluates two joint tuples against a synthetic peak
of 8.35 m³/s. Each tuple gives Kc, IL (mm), CL (mm/h) and m in that order.
The CLI writes JSON to standard output and exits with code 2 for a rejected
request or a report containing failed rows.

```sh
python examples/create_cmd_project.py
python -m pyrorb.calibration cmd-example-project.json --event synthetic --site print_1 --peak 8.35 --trial 0.5 1 0.1 1 --trial 1 2 0.2 1 --budget 2
```

For a complete hydrograph, supply a UTF-8 CSV with the exact two-column
header `physical_time_hours,discharge_m3_s` and one row per physical sample.
The following command evaluates the Cartesian grid of specified levels.
Use `--volume 20000` instead of `--hydrograph measured.csv` for an observed
physical volume of 20,000 m³. Use `--sample 5 --seed 93` or
`--one-at-a-time` with grid levels only.

```sh
python -m pyrorb.calibration cmd-example-project.json --event synthetic --site print_1 --hydrograph measured.csv --kc 0.5 1 --il 0 1 2 --cl 0.1 0.2 --m 1 --budget 12
```

The API accepts the same target types and can also generate ranges.
Here a short synthetic hydrograph illustrates a 12-trial grid.

```python
from pathlib import Path
from pyrorb.calibration import Target, Trial, axis, grid, search
from pyrorb.project_batch import run_project_events

project = Path("cmd-example-project.json")
observed = Target("synthetic", "print_1", axis(0, 2.5, step=0.5), (0, 4, 8, 6, 2, 1))
trials = grid(kc=axis(0.5, 1.0, count=2), il_mm=(0, 1, 2), cl_mm_h=(0.1, 0.2), m=(1,), budget=12)
print(len(trials))
report = search(project, observed, trials, budget=12)
print(report.to_csv())
for row in report.ranked("rmse_m3_s")[:3]:
    print(row.trial_id, row.trial, row.scores)

# Deliberately choose a tuple after inspection. No automatic adoption.
choice = next(row for row in report.results if row.trial == Trial(0.5, 1, 0.1, 1))
replay = run_project_events(project, (choice.event(),))
assert replay.outcomes[0].model_sha256 == choice.model_sha256
report.save_selected(project, Path("selected-design.json"), choice.trial_id)
```

For paired losses pass a tuple such as
`(Trial(0.5, 1, 0.1, 1), Trial(1, 2, 0.2, 1))` directly to `search`.
For one-at-a-time sweeps pass `one_at_a_time=True` to `grid`. The first
level on each axis is the baseline. Alternatively, pass `sample=5, seed=93`
for a discrete uniform sample without replacement from the Cartesian grid.
Record the seed, Python version and axes with the full ordered JSON report
for reproducibility. The report includes the actual tuples for exact replay.
Both axis endpoints are included. A step must divide the span. Use singleton
axes for fixed parameters. Trial limits are checked before routing and the
absolute bound is 100,000. The implementation uses one worker and clears
the prepared geometry cache after each 256-trial chunk. Only the observation,
identities, parameters, statuses, reasons and scores are retained.

## Interpretation and limits

- One ISA, one burst, lumped Kc > 0, 0 < m ≤ 1, nonnegative IL and CL.
  Engine-specific refusals remain failed rows. The source project is
  unchanged. Saving a choice checks the input identities and creates a new
  project with the selected routing and storm-specific losses.
- Choose exactly one target. Scalars use `peak_m3_s=` or `volume_m3=`
  over the full simulation window. Series use strictly increasing physical
  hours coincident with every simulated sample and finite nonnegative m³/s.
  No padding, lag search, interpolation or missing-value deletion is applied.
- Errors use simulated minus observed values. Compare absolute magnitudes
  for peak, peak percentage, first peak time in hours and trapezoidal volume
  in m³. Zero observed peaks have no percentage. Equal positive peaks use the first
  sample. Timing is undefined when either hydrograph has zero peak. Physical volume is distinct from native inclusive reporting.
- RMSE weights samples equally. Higher NSE and original KGE (correlation,
  standard deviation ratio, mean ratio) rank first. Constant observations
  have neither efficiency. Constant predictions have no KGE. Undefined
  metrics and failed rows stay out of the respective ranking. Equal scores
  preserve trial order. Compare separate rankings to inspect trade-offs.
- Peak-only agreement cannot demonstrate shape recovery or uniqueness.
  Validate selected routing on separate events with appropriate losses.
  Interactive native FIT, simultaneous multi-event fitting, spatial parameter
  search, Monte Carlo interpretation and engineering acceptance remain
  separate. This increment requires no RORB executable.
