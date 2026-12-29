# From fixed-loss calibration to validation and design

Run the [worked example](../examples/calibration_workflow.py) from a checkout with PyRORB installed. A source installation and an installed wheel use the same command. Use a fresh destination for each run.

```sh
python examples/calibration_workflow.py known --candidate kc0.5_shift0
python examples/calibration_workflow.py alternate --candidate kc1.0_shift1
```

The example minimises equally weighted hydrograph RMSE at `print_1` on two synthetic storms. Four candidates combine Kc of 0.5 or 1.0 with a shared extra initial loss of 0 or 1 mm. The exponent m stays at 1. The caller names a candidate explicitly, even if it ranks poorly. The example runs with `python-cmd/cmd-6.44` and requires no native executable.

For a single supplied DESIGN event, `pyrorb.calibration.search` and
`python -m pyrorb.calibration` also accept a project explicitly stored as
`python/engineering-v1`. Use the existing project engine selection; neither
the project default nor the calibration API selects a different engine.
Single-event [multi-site trials](MULTI_SITE.md) accept the same saved profile.
The current engineering input guards, fixed IL/CL scope, independent target
and exact physical-clock requirements remain unchanged. The compiled CMD
option is CMD-only. This does not implement native FIT or TEST. Multi-event
calibration and holdout validation continue to require `python-cmd/cmd-6.44`
for their effective-forcing identity checks.

| Stage | Rainfall | IL (mm) | CL (mm/h) | Purpose |
| --- | --- | ---: | ---: | --- |
| Storm A | 20 mm | 1 + shift | 0.1 | Calibration |
| Storm B | 30 mm | 2 + shift | 0.2 | Calibration |
| Holdout | 40 mm | 3 | 0.3 | Validate the selected Kc and m once |
| Design | Synthetic IFD and patterns | 4 | 0.8 | Independent design assumptions |

Each synthetic observation uses a separate linear reservoir calculation on the 2 km² catchment, with Kc equal to the half-hour timestep. The known candidate reproduces the holdout with RMSE below 0.000002 m³/s. The deliberately slower alternative gives a visibly different hydrograph and RMSE above 1 m³/s. These controls test parameter transfer only. In practice choose the candidate and holdout losses before inspecting the validation data. Reserve further events for independent assessment if validation influences a subsequent fit.

## Check holdout independence

Use a different physical storm for validation. The multi-event and combined multi-site checks retain the original storm identity and also compare gross rainfall at each subarea and interval before losses. For example, a uniform 20 mm storm split 60/40 and direct increments of 12 mm and 8 mm produce the same rainfall. Changing the input format, scaling relative weights or changing trial losses cannot turn that storm into a holdout.

The reports retain `storm_sha256` and add `forcing_sha256` for the effective forcing. These checks catch exact duplicates under the CMD rainfall calculation. Independently check the source event dates, gauge records and loss estimates. Resampling or rounding can change the values while retaining the same underlying event.

## Read the outputs

- `calibration.json` records all candidates, event weights, trials, scores and failures. `validation.json` binds the separate holdout to the calibration report. The validation method carries only the selected routing and uses the specified validation losses.
- Each `*-diagnostics.json` records the phase, candidate and event trial, project and effective model hashes, engine, physical print, scores and first peak indices. Index 0 is the initial sample. Read the exact elapsed-hour token from the corresponding sample. A zero peak has no first peak time. Volumes use trapezoidal integration over this physical window in m³.
- Each `*-samples.csv` gives one row per original model time. Residual is modelled minus observed flow in m³/s. A scalar target leaves the observation and residual series blank. The API retains elapsed hours and has no calendar origin. Do not infer a calendar timestamp or shift a peak to improve a fit.
- `design-project.json` applies the chosen routing with the explicit design losses. `design-config.json` feeds the generated rainfall ensemble. `ffa.json` compares complete medians at 60 and 120 minutes with the [synthetic external reference](../examples/ffa-synthetic.csv). The 5% AEP reference has no model cell and stays absent. See the [FFA guide](FFA_COMPARISON.md) for the limits of rainfall-AEP comparisons.

## Inspect selected candidates in Python

Given a [multi-event report](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-20-pyr8-multi-event.md) and its original project paths, inspect all candidates within a declared margin before choosing a replay.

```python
from pyrorb.calibration_diagnostics import near_best, replay

shortlist = near_best(fit, margin=0.1)
projects = {event.target.event_id: event.project for event in events}
for diagnostic in replay(fit, "kc0.5_shift0", projects):
    print(diagnostic.event_id, diagnostic.result.scores)
    print(diagnostic.to_csv())
```

The margin uses the weighted objective's own units, here m³/s. Zero retains all exact ties. Undefined objectives and failures stay in the original report and cannot rank. Validation reports permit replay only. The replay uses the original physical clocks, verifies project and effective model identities and checks every score before returning the diagnostic series. A shortlist conveys neither parameter uncertainty nor a recommendation to adopt the minimum. The procedure keeps the historical FIT/TEST loss-balancing workflow separate from [fixed-loss trials](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-20-pyr7-c-calibration.md).
