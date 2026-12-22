# Deterministic ARR result summaries (#152)

This is a **read-only post-processing step** for the merged [#136](ARR_DESIGN_BATCH.md) deterministic ARR2019/BoM ten-member design ensemble and the unchanged [#119](PROJECT_BATCH_MVP.md) routed event-result contract. It neither recomputes rainfall nor invokes a numerical or native engine. Only CLI, Python API and persisted JSON/CSV/text files are in scope.

## Runnable synthetic example

From the public checkout with the package installed, create the existing synthetic project, execute the existing deterministic source selection, and then summarise **persisted files**:

~~~sh
python examples/create_cmd_project.py
mkdir -p .local
python -m pyrorb.arr_design_batch examples/arr-design-config.json .local/demo --calculation-horizon-min 300
python -m pyrorb.arr_result_summary .local/demo.effective.json .local/demo.json .local/summary
~~~

The 300-minute horizon makes the synthetic durations comparable for the engineering example below. Choose a suitable common horizon when preparing a real project. Use new prefixes when rerunning: output files are **exclusive create** and never overwrite existing files. The first command writes cmd-example-project.json in the current directory. Input examples are authored synthetic control data, not original native rainfall or a hydrological design. Source preparation writes the six original #136 artifacts; this reporting step writes three non-destructive files:

| Output | Scope |
| --- | --- |
| PREFIX.analysis.json | Complete duration × AEP × physical print-site aggregates, known member ledger, original source identity, partial-state counts, diagnostic peak ranks/ties, selection/critical-duration decisions explicitly unverified |
| PREFIX.analysis.csv | One row per identified member and requested print site, including non-success input/routing status and individual peak/physical-volume metrics where available |
| PREFIX.analysis.txt | Concise population/site/statistic and separate qualification overview |

If source selection failed for a cell, the original cell's **unqualified source candidates** are retained in a separate JSON collection with their original EventIDs and source orders. They are **not** treated as selected/accepted events or used to fill missing denominators. Candidate IDs also appear as explicitly unqualified rows in the summary CSV; their ranks, routed IDs and hydrograph metrics remain empty. An unidentifiable member remains unidentifiable; no missing TP identity or print site is invented. A failed/incomplete member is never silently omitted from the expected ten-member count. When no routed result exists, requested physical print sites cannot be recovered from these two persisted artifacts; a null/unknown site is emitted instead of a fabricated node.

### API

~~~python
from pathlib import Path

from pyrorb.arr_result_summary import (
    read_deterministic_results,
    summarize_deterministic_results,
    write_summary,
)

# Persisted-file API: exactly the same data and checks as the CLI.
report = read_deterministic_results(
    Path(".local/demo.effective.json"),
    Path(".local/demo.json"),
)
print(report.to_text())
write_summary(Path(".local/api-report"), report)

# In-memory #136/#119: pass result.effective and
# json.loads(result.routed.to_json()) to summarize_deterministic_results(...).
# No new batch runner is provided.
~~~

## Contract and statistical interpretation

- Source order (source_order), filtered ensemble order (ensemble_order), original source TP EventID (original_tp_event_id) and internal routed event_id are **different fields**. Repeated source EventIDs across different duration/AEP cells are valid. native_ordinal remains **null** until a source-qualified #142 report establishes it. Source/cell axis order is retained, not filename or sorted EventID order.
- Each cell and requested S1 print ID has the exact expected denominator from #136 (ten for admitted ARR2019 selection cells); failures are distinguished as *not prepared*, *prepared but failed/partial*, and *computed with complete comparable output*. Unqualified source candidates have their own count/identities.
- Peak is the maximum of the full **saved** discharge series (m³/s). Every exact-equality peak time/sample is preserved, including all samples for a zero-flow series. The summary checks the #119 physical volume against the same trapezoidal integral the batch writer uses, evaluated on the saved elapsed hours and discharges. Negative ordinates, negative volume or disagreement with the integral invalidate that member. Preserve the full JSON precision. Native inclusive volume remains separate.
- Each routed clock must agree with its prepared storm, including the timestep, rainfall interval boundaries, preburst, burst duration and calculation end. A shortened series cannot qualify by changing its routed increment count. If a member fails these checks, inspect its `metric_reason` and regenerate the paired records from the original inputs. Successful execution alone cannot qualify a population for selection.
- Observed min/median/mean/max are statistics of **member peak discharges**, not an ARR design-flow quantile or a representative-event algorithm. The even-member median is the arithmetic average of the two centre values **for diagnostic display only**. Descending diagnostic ranks use competition ranking (1, 2, 2, 4) with all equal peaks retained in tie groups; no tie is broken by source, filename or event ID. The default diagnostic report does **not** select from this ranking; the separately declared engineering rule below may use it.
- A cell/site is a complete comparable population only when all ten distinct prepared events have computed outcomes, a complete valid series/volume, exactly one graph for that print ID and identical physical time grid, timestep and site label. Each computed series must contain exactly `calculation_increments + 1` samples and its physical clock must follow the #136 Python-backend elapsed-time convention `t[i] = i × timestep_hours` (relative tolerance 1e-10, absolute tolerance 1e-9 hours); a uniformly truncated or shifted ensemble is incomplete, even if all saved member grids match. For incomplete series, JSON/CSV retain declared versus observed sample counts and a `metric_reason`, and do not attach potentially stale saved volume as a valid derived metric. Incompatible observed horizons/site labels suppress pooled statistics and ranking, while preserving per-member metrics. Partial *observed* statistics are allowed for a common-grid subset but never labelled a complete selection population. Different print sites, effective engines/numerical profiles, source project hashes and design-loss profiles cannot be mixed.
- Native critical duration has **no calculated winner** at this evidence stage. Even complete per-duration cells require an expressly declared comparable cross-duration population and independently supported duration aggregation. Native representative and critical-duration decisions always emit null with unverified status. The `comparable_across_durations` diagnostic is true only if **every** considered duration/AEP/site cell has its entire eligible complete population and a non-null common full-horizon time-grid signature, with equal signatures across all durations. A missing, partial or internally non-comparable duration makes this diagnostic false; it never creates a selected duration.
- Software success, #137 generated-input qualification, routed-native qualification and native-selection qualification are distinct. Routing computed_unvalidated never means a native match.

## Native-selection evidence gate

Candidate reference profile for investigation: **RORBwin 6.52, deterministic GUI design-ensemble batch**, not RORB-CMD 6.44 or a generic ARR2019 rule. Existing [#142](https://github.com/Chain-Frost/pyrorb/issues/142) reader scope identifies a pinned 12-hour batch with **80 run rows and eight native-reported representative references**. The canonical typed reader is now merged through #165/#185, with upstream ryan-tools #233 and the authorised 490-event 6.45 alternative accepted under #142. Cross-binding to #136/#119 outcomes and physical print identity in the identified ordinary report remain unresolved. [#137](https://github.com/Chain-Frost/pyrorb/issues/137) completed its finite evidence task without admitting full sixty-storm effective-input/routed parity; that scientific limitation remains under #8. Historical manual wording does **not** decide statistic, eligible population, upper/first/median choice, tie precedence or missing-member handling.

To enable **one** compatible rule, admit authentic report rows with exact version/build and mode, source hashes, each duration/AEP/source TP EventID, native ordinal and run identity, physical site and complete eligible peak population including failures, reported selected file/event, and effective-input/peak correspondence. Independently check discriminating cases for central-order statistics, exact ties and failures. Define the statistic, population, ranking, ties, missing-member behaviour and duration aggregation for that *specific* build/mode; review against original reports. No native selection is implemented without admission.

Open [#152](https://github.com/Chain-Frost/pyrorb/issues/152) tracks this evidence and the physically/effectively bound use of the merged #142 typed records. Reader implementation/admission is complete; it is not the remaining selection-rule gate. No new report grammar, GUI procedure, PAR dialect, Monte Carlo method, project schema, numerical-engine change or private runtime dependency is introduced.

## Source/installed-wheel verification

Run python -m pytest tests/test_arr_result_summary.py and the standard [development checks](DEVELOPMENT.md) against source. Build the supported wheel, install **outside** the checkout, verify the imported pyrorb package path is inside the installed wheel destination, and rerun the three CLI commands in the example plus the in-memory/file API outside the source tree. Compare complete .analysis.json/.analysis.csv/.analysis.txt bytes and the original routed outcomes between source and wheel. This is **software agreement** only, not RORBwin equivalence.


## Explicit engineering design selection (#241/#274)

Supply any of `statistic`, `representative` or `critical_ranking` to
`read_deterministic_results` or `summarize_deterministic_results` to evaluate
an engineering selection. Without options those functions produce the default
diagnostic report. To evaluate an existing summary directly, call
`select_engineering_design(summary, ...)`. Python callers can use the option
strings below or the `PeakStatistic`, `RepresentativePolicy` and
`CriticalRanking` enums from `pyrorb.arr_result_summary`.

```sh
python -m pyrorb.arr_result_summary .local/demo.effective.json .local/demo.json .local/engineering \
  --statistic mean --representative nearest_upper --critical-ranking statistic
```

| Python option | CLI option | Choices | Default when engineering selection is requested |
| --- | --- | --- | --- |
| `statistic` | `--statistic` | `mean`, `median`, `median_lower`, `median_upper` | `median` |
| `representative` | `--representative` | `none`, `nearest_lower`, `nearest_upper`, `at_or_below`, `at_or_above`, `lower_middle`, `upper_middle` | `none` |
| `critical_ranking` | `--critical-ranking` | `statistic`, `representative` | `statistic` |

The statistic uses the ten member peak discharges. `median` averages the
fifth and sixth ascending peaks, `median_lower` uses the fifth, and
`median_upper` uses the sixth. The representative options select actual
member peaks as follows.

| Representative policy | Selected peak |
| --- | --- |
| `none` | Leaves representative adoption empty and reports the critical duration. |
| `nearest_lower` | Closest to the statistic, favouring the lower peak at an equal distance. |
| `nearest_upper` | Closest to the statistic, favouring the higher peak at an equal distance. |
| `at_or_below` | Highest peak at or below the statistic. |
| `at_or_above` | Lowest peak at or above the statistic. |
| `lower_middle` | Fifth ascending peak, independent of the statistic. |
| `upper_middle` | Sixth ascending peak, independent of the statistic. |

Critical ranking selects the largest positive duration score. The score is the
statistic or the representative peak according to the requested ranking policy.
Ranking by representative requires a policy other than `none`. Multiple
members at the chosen representative peak share its scalar score, and all
remain candidates. An event is adopted only when both the critical duration
and its representative candidate are unique. All tied durations are reported.
The legacy `engineering_representative="lower_middle"` and
`engineering_representative="upper_middle"` arguments and
`--engineering-representative` flag retain median statistic ranking unless
a different statistic or ranking is explicitly requested.

### Worked example — from ten peaks to one critical duration

Use one location, one frequency and comparable model runs. Each temporal pattern
(TP) supplies one peak discharge. The columns below are sorted by discharge,
so TP03 is the lowest response even though its pattern number is three.

| Ascending rank | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TP | 03 | 07 | 01 | 09 | 04 | 08 | 02 | 10 | 05 | 06 |
| 60-minute peak (m³/s) | 0 | 1 | 2 | 3 | **4** | **8** | 9 | 10 | 11 | 32 |

**1. What is the calculated response for this duration?** Choose `statistic`.
The zero contributes to the mean. The high peak of 32 pulls the mean above
the conventional median.

| Statistic | Calculation | Peak (m³/s) |
| --- | --- | ---: |
| `mean` | Sum of 80 divided by 10 | 8 |
| `median` | Average of the fifth and sixth peaks, (4 + 8) / 2 | 6 |
| `median_lower` | Fifth peak | 4 |
| `median_upper` | Sixth peak | 8 |

**2. Which actual run should supply the associated results?** Choose
`representative`. No run produced the median of 6 m³/s. The choices below
use that target. Selecting a run leaves the calculated median at 6.

| Representative | How the run is chosen | Observed peak (m³/s) | TP |
| --- | --- | ---: | --- |
| `none` | Report only the calculated response | — | — |
| `nearest_lower` | Closest, breaking equal distances down | 4 | TP04 |
| `nearest_upper` | Closest, breaking equal distances up | 8 | TP08 |
| `at_or_below` | Highest peak no greater than the target | 4 | TP04 |
| `at_or_above` | Lowest peak no less than the target | 8 | TP08 |
| `lower_middle` | Fifth in ascending order, regardless of target | 4 | TP04 |
| `upper_middle` | Sixth in ascending order, regardless of target | 8 | TP08 |

For a **different mean of 6.5 m³/s**, with the same neighbouring peaks of
4 and 8, both nearest rules choose 8. It is 1.5 away, while 4 is 2.5 away.
`at_or_below` still chooses 4 and `at_or_above` chooses 8. Use a directional
rule if the selected response must stay on one side of the target.

For example, selecting TP08 by discharge identifies the hydrograph to inspect.
When reporting adopted culvert velocity and upstream and downstream levels,
take them from TP08 too. Independently calculated field statistics can come
from different runs. A response above the target discharge does not guarantee
a higher velocity or water level.

**3. Which storm duration governs?** Choose `critical_ranking`. Repeat
the calculation for each duration using `median` and `nearest_lower`.
The other three duration summaries below are illustrative.

| Duration (min) | Calculated median (m³/s) | Adopted peak (m³/s) |
| ---: | ---: | ---: |
| 30 | 4.5 | 4.2 |
| 60 | **6.0** | 4.0 |
| 90 | 5.8 | **5.7** |
| 120 | 5.0 | 4.8 |

- `statistic` selects **60 minutes** because 6.0 is the highest median.
  Its adopted run produced 4.0 m³/s.
- `representative` selects **90 minutes** because 5.7 is the highest
  adopted peak. Its calculated median is 5.8 m³/s.

Use statistic ranking when the calculated response should determine the
critical duration independently of the spacing between observed peaks. Use
representative ranking when the actual selected event should govern. It
requires a representative. Record both values and the rule used.

### Example combinations

| Purpose | Statistic | Representative | Critical ranking |
| --- | --- | --- | --- |
| Conventional median and upper tie break | `median` | `nearest_upper` | `statistic` |
| Traditional sixth of ten | `median_upper` | `upper_middle` | `statistic` |
| Mean with a run at or above it | `mean` | `at_or_above` | `statistic` |
| Mean only, without a run | `mean` | `none` | `statistic` |

### Compare all four statistics from one routed batch

Each CLI invocation accepts one selection. For comparison, read the persisted
files from the runnable example once and reuse the validated summary. This
writes one JSON file containing all four analyses, including eligibility,
tied candidates and duration scores. It does not route any storms again.
Use a fresh filename on repeat runs.

```python
import json
from pathlib import Path

from pyrorb.arr_result_summary import (
    PeakStatistic,
    read_deterministic_results,
    select_engineering_design,
)

report = read_deterministic_results(Path(".local/demo.effective.json"), Path(".local/demo.json"))
comparison = {
    stat.value: select_engineering_design(
        report,
        statistic=stat,
        representative="nearest_lower",
        critical_ranking="statistic",
    )
    for stat in PeakStatistic
}
with Path(".local/peak-comparison.json").open("x", encoding="utf-8") as output:
    json.dump(comparison, output, indent=2, allow_nan=False)
```

For example, ten peaks of 5 m³/s can win against an adopted peak of 4 m³/s.
All ten members then tie for adoption. Read each record's `status` before using a duration or event ID. An ineligible
population remains ineligible in the comparison. When multiple runs share a
chosen peak, PyRORB keeps all candidate IDs and leaves adoption unresolved.

### Eligibility and outputs

Every requested duration must contain ten complete comparable member
hydrographs on its own original grid, at the same physical site and label,
using the same engine, numerical and loss profiles. The
declared elapsed horizon of each member is its calculation increment count
times its timestep in hours. The shortest and longest horizons must agree
within the existing clock tolerance (relative 1e-10, absolute 1e-9 hours),
and the common horizon must cover the longest requested burst duration.
The original full clocks must pass the existing member checks. A complete
common grid is still required **within** each duration, but different
timesteps and sample counts **across** durations are allowed. Engineering
ranking compares scalar member peaks. Its configured policies, per-duration
values and tied candidates are recorded in JSON and summarised in text. The
CSV continues to carry member diagnostics. Native selection fields remain
null and unverified.

Use `run_design_batch(config_path, calculation_horizon_min=...)` to declare
a common elapsed horizon explicitly. The configured dry tail becomes a minimum,
and incompatible or too-short horizons refuse the corresponding cell. Omitting
this keyword preserves the existing preparation and event identities.
For equal-grid median-statistic cases the existing
`maximum_complete_common_grid_ten_member_median_peak` rule identifier is
retained. For mixed-grid median-statistic cases the engineering record identifies
`maximum_complete_common_horizon_ten_member_median_peak`. The separate
`comparable_across_durations` diagnostic still requires equal grid hashes
and can be false even when engineering selection succeeds. Ineligible
populations retain their member metrics and null adoption.

`TP01` through `TP10` are presentation labels derived solely from the selected
ensemble order. The original source EventID, source order, region, frequency
and area bin, pattern source hash and routed event ID remain distinct. Never
join different ensembles using the short label alone. The common routed result
and event request identities remain unchanged. For saved MC plans,
`sample_tp_label(plan, sample)` derives a conditional source-order alias
without modifying the frozen plan/sample record or RNG.


### Runnable engineering study

From the checkout containing the synthetic example files, with the package
installed:

```bash
python examples/deterministic_design_workflow.py .local/design-study --initial-loss-mm 3 --continuing-loss-mm-per-hour 2 --representative upper_middle
```

The recipe copies its source files unchanged to a new directory, writes the
existing project and preparation configuration, uses 60- and 120-minute
1% AEP events and a 300-minute common elapsed horizon, and writes the existing
six batch and three summary artifacts. Both complete-storm rainfall and the
explicit 30-minute wet/dry preburst profile are synthetic. ARF applies to the
burst once; the full project IL/CL is passed to the existing engine once.
The median preburst depth is the source-exported depth, not a second ARF
calculation. No native or physical qualification is implied.

Read the per-duration peak statistics and engineering selection in
`summary.analysis.txt` or `summary.analysis.json`. For a caller-supplied
mixed-timestep design, use the same design-batch API/CLI with a suitable
common calculation horizon and the persisted-summary API/CLI with the
explicit engineering policies. The recipe's fixed-step
synthetic preburst remains fixed-step; different-step complete storms must
have supported preburst inputs on their own grids (or use the explicit
no-preburst loss mode). No preburst or storm is resampled to enable selection.

The export index links critical-duration bracketing and representative hydrographs and
gross TUFLOW STEPPED rainfall CSVs to original routed event IDs, roles,
labels, site and source identities. Plot legends can use the recorded
`plot_legend` (TP label) within a site/duration/AEP group. The complete
routed JSON retains every actual member. The recipe exits nonzero for an
ineligible population, a tied critical duration, or an unresolved representative
when one was requested. A unique duration with `--representative none` succeeds.
The existing TUFLOW writer defaults to event-ID columns; the recipe explicitly
requests TP label columns with `use_tp_label=True`.

For a separate no-preburst sensitivity run use a **new directory** and
`--loss-mode project_il_cl` with explicit user IL/CL. The existing
source-depth and ratio-derived burst-only configurations, including explicit
reject/clamp excess policies, remain documented in
[ARR design batch](ARR_DESIGN_BATCH.md). They use ARR source storm losses,
not the project's supplied storm losses; they are distinct policies, not
interchangeable numerical results. Do not use any of the synthetic data
for an actual design. `--calculation-horizon-min 300` is also available
on the existing design batch CLI.


Optional plotting in a caller's existing plotting environment (not a
PyRORB runtime dependency): for one site/duration/AEP group, read each
indexed hydrograph CSV, plot its original `Time_hours` and
`Discharge_m3_s` columns, and use the index's `plot_legend` for the
legend. Keep the adopted role and median peak in separate annotations;
the median scalar is not a plotted event. No new plot renderer is added.
