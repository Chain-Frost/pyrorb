# Optional calibration search and descriptive diagnostics

For [#435](https://github.com/Chain-Frost/pyrorb/issues/435) and [#117](https://github.com/Chain-Frost/pyrorb/issues/117), install the existing `pyrorb[research]` extra. SciPy 1.15 or later is required for the solvers and Latin hypercube. The core calibration API has no new dependency.

## Example with measured rainfall and a peak target

Prepare the [single DESIGN project](2026-12-20-pyr7-c-calibration.md) or run `python examples/create_cmd_project.py` once from the checkout for the synthetic illustration below. The same ordered coordinates can be used to construct joint event candidates, with separate named coordinates for event-specific losses. Keep fixed values outside the search space.

```python
from pathlib import Path
from pyrorb.calibration import Target, Trial, search
from pyrorb.calibration_search import (
    Evaluation, diagnose, differential_evolution, latin_hypercube, least_squares,
)

project = Path("cmd-example-project.json")
target = Target("synthetic", "print_1", peak_m3_s=8.35)
bounds = {"kc": (0.3, 1.0), "il_mm": (0, 2)}
points = latin_hypercube(bounds, count=32, seed=74)
trials = tuple(Trial(kc, il, 0.1, 1) for kc, il in points)
report = search(project, target, trials, budget=32)
evaluations = []
for point, row in zip(points, report.results, strict=True):
    if row.scores is None or row.scores.peak_error_m3_s is None:
        raise ValueError(row.reason or "Undefined peak error")
    evaluations.append(Evaluation(point, abs(row.scores.peak_error_m3_s)))

summary = diagnose(tuple(bounds), evaluations, absolute_gap=0.1)
print(summary.near_optimal, summary.sensitivity, summary.correlations)
```

The gap of 0.1 m³/s is illustrative. Inspect all candidates whose objective is within this amount of the lowest observed absolute error. Diagnostics deduplicate exact repeats and refuse inconsistent repeated losses. Sensitivity is the signed Spearman association with loss, and parameter correlations use the same rank statistic. Constant inputs yield `None`. Prefer a space-filling design for these summaries. Adaptive sampling concentrates points near minima and distorts descriptive associations. Nonmonotone effects may have little rank association.

## Optimisation and replay

For a small illustrative search, keep the evaluation receipts, including failures, and terminate on any unsupported trial. Never replace a failure with an attractive score. Each trial below reloads the project, so hold the project and all inputs immutable and use the batched design above for large fixed campaigns.

```python
receipts = []

def peak_residual(point):
    trial = Trial(point[0], point[1], 0.1, 1)
    current = search(project, target, (trial,), budget=1)
    receipts.append(current)
    row = current.results[0]
    if row.scores is None or row.scores.peak_error_m3_s is None:
        raise ValueError(row.reason or "Undefined peak error")
    return row.scores.peak_error_m3_s

trace = differential_evolution(bounds, lambda p: abs(peak_residual(p)), seed=74, budget=80)
print(trace.best, trace.converged, trace.message)

# With a single scalar observation, fix IL before fitting one unknown.
fit = least_squares({"kc": bounds["kc"]}, lambda p: (peak_residual((p[0], 1.0)),),
                    start=(0.5,), budget=30)
print(fit.best, fit.converged, fit.message)
```

Use bounded least squares only for sufficiently smooth signed residuals with at least as many observations as variables. The trust-region solver uses a relative difference step of 0.0001. Check for rounding plateaus, changes in the peak sample and correlated parameters. DE uses five candidates per variable, a single worker and no polishing. Each run counts all objective calls, including derivative probes, against the hard budget. Limits are 64 varying parameters and 100,000 calls. The best evaluated point can be a probe, even on budget exhaustion. Convergence and scientific acceptance are separate. Retain bounds in insertion order, starting values, seed, exact NumPy and SciPy versions, trace, objective definition, target and project receipts. Only a deliberate selection through the calibration report can write an adopted project.

For pointwise empirical envelopes, replay selected distinct trials at one print and event. Supply `empirical_envelope(series, probabilities=(0.05, 0.5, 0.95))`, where each member of `series` is a pair of equal-length tuples of physical hours and discharge in m³/s. Clocks must match exactly. Rows follow probability order and use equally weighted linear sample quantiles. The resulting bands describe the selected sample only. They have no probabilistic coverage guarantee and do not represent annual flood frequency.

No native execution, interactive FIT equivalence or automated parameter adoption is involved.
