# Compare PyRORB peaks with an external flood frequency analysis

Use the Python API in `pyrorb.ffa_comparison` to examine discrepancies at one physical gauge or regional estimation site. PyRORB consumes the supplied annual flood quantiles. Distribution fitting, extrapolation and inference remain external.

## Prepare a reference table

Follow the UTF-8 [synthetic CSV](../examples/ffa-synthetic.csv) exactly, including its header and column order.

| Column | Meaning |
| --- | --- |
| `source` | Stable reference identity such as station, fit, method and revision. Use one source per file. |
| `site_id` | Exact physical print ID in the selected model. Verify gauge location, contributing catchment and datum before assigning this ID. |
| `units` | `m3/s` for all flows. Convert externally if needed. |
| `probability` | `annual_flood_aep_fraction` for annual flood exceedance. |
| `aep` | Unique fraction strictly between 0 and 1, for example 0.01 for 1% AEP. |
| `peak` | Independent point estimate. Leave blank if unavailable. Zero is a valid discharge. |
| `lower`, `upper`, `interval` | Supply all three or leave all blank. Identify the interval type and level, for example `90% pointwise credible`. |

For [ffa-toolkit](https://github.com/Chain-Frost/ffa-toolkit), retain the original fit outputs, settings and input hashes. Export the selected fitted flow at each annual flood AEP from the results table. If the table gives annual non-exceedance probability F, convert to AEP = 1 − F at the original decimal precision. Use the independently reported pointwise quantile limits when supplied. Keep predictive and parameter uncertainty distinct. Omit unsupported estimates. EY, ARI, conditional event probabilities and rainfall probabilities are inadmissible in this reference column.

## Reproduce the synthetic example

Use an installed wheel or a source installation. Run from the checkout or copy the example CSV beside the script and adjust its path. The two cases share the same draw identity and retain independent loss settings.

```python
from pathlib import Path
from pyrorb.ffa_comparison import compare_mc
from pyrorb.monte_carlo_frequency import (
    CurvePopulation,
    FrequencyScope,
    PeakRecord,
    StratumWeight,
    build_frequency_curve,
)

reference = Path("examples/ffa-synthetic.csv")
cases = {}
for name, peak in [("base", 10.0), ("higher_loss", 4.0)]:
    scope = FrequencyScope("demo", "monte-carlo-statistics", "1", name, 60, "print_1")
    population = CurvePopulation(scope, (StratumWeight("bin", 1.0, 1),))
    draw = PeakRecord(scope, "bin", "shared", 1.0, "valid", peak, "e", f"input-{name}")
    cases[name] = build_frequency_curve(population, [draw])

for row in compare_mc(reference, cases):
    if row.reference.aep == 0.01:
        print(row.case_id, row.difference_m3_s, row.difference_percent)
```

Against the 8 m³/s estimate this prints `base 2.0 25.0` and `higher_loss -4.0 -50.0`. These single-draw controls illustrate the arithmetic only. Differences use model minus reference, with percentages relative to the reference. A zero reference leaves the percentage undefined. An absent point leaves both differences undefined. Use `dataclasses.asdict(row)` for a serialisable record including the original reference, interval and Monte Carlo sampling diagnostics.

## Use existing outputs

For each selected [saved Monte Carlo](MONTE_CARLO_EXECUTION.md) case, read one verified population with its original project, effective request and ledger. Use the original backend and selection. This example assumes the stored project engine and reference implementation. Supply the original wheel or configured reader when required for ledger verification.

```python
from pathlib import Path
from pyrorb.ffa_comparison import compare_mc
from pyrorb.monte_carlo_execution import iter_verified_mc_results
from pyrorb.monte_carlo_frequency_bridge import read_mc_representative_curve

curve = read_mc_representative_curve(
    Path("project.json"),
    Path("effective.jsonl"),
    Path("computed.jsonl"),
    site_id="print_1",
    read_rows=iter_verified_mc_results,
)
rows = compare_mc(Path("reference.csv"), {"base": curve})
```

For paired losses, add each independently read curve under a unique case ID. Each row retains plan, policy, scenario, duration and site. The existing weighted inverse evaluates the reference fractions directly. Incomplete mass retains unresolved probability and available bounds in `estimate`, with no point difference or renormalisation. Conditional fixed-preburst results retain the conditional estimate with no annual discrepancy. Unknown policies and native sampling conventions are unsupported.

For persisted deterministic ensembles use the original effective and routed JSON pair for each selected case.

```python
from pathlib import Path
from pyrorb.ffa_comparison import compare_design

rows = compare_design(
    Path("reference.csv"),
    {
        "base": (Path("base.effective.json"), Path("base.json")),
        "higher_loss": (Path("higher.effective.json"), Path("higher.json")),
    },
)
```

A `design_median` difference is a diagnostic at the same nominal rainfall AEP. It uses only complete comparable ensembles, separately for each duration. An unmatched reference fraction returns `absent`. A partial ensemble returns `incomplete`. Neither produces a difference. The API never interpolates missing cells or chooses a critical duration.

Every model row leaves `annual_applicability` at `not_assessed`. Complete software coverage and numerical agreement cannot establish calibration, convergence, annual flood interpretation or scientific acceptance.
