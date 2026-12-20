# Deterministic ARR result summaries (#152)

This is a **read-only post-processing step** for the merged [#136](ARR_DESIGN_BATCH.md) deterministic ARR2019/BoM ten-member design ensemble and the unchanged [#119](PROJECT_BATCH_MVP.md) routed event-result contract. It neither recomputes rainfall nor invokes a numerical or native engine. Only CLI, Python API and persisted JSON/CSV/text files are in scope.

## Runnable synthetic example

From the public checkout with the package installed, create the existing synthetic project, execute the existing deterministic source selection, and then summarise **persisted files**:

~~~sh
python examples/create_cmd_project.py
mkdir -p .local
python -m pyrorb.arr_design_batch examples/arr-design-config.json .local/demo
python -m pyrorb.arr_result_summary .local/demo.effective.json .local/demo.json .local/summary
~~~

Create the .local directory first. Use new prefixes when rerunning: output files are **exclusive create** and never overwrite existing files. The first command writes cmd-example-project.json in the current directory. Input examples are authored synthetic control data, not original native rainfall or a hydrological design. Source preparation writes the six original #136 artifacts; this reporting step writes three non-destructive files:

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

The existing reporter accepts `engineering_representative="lower_middle"` or
`"upper_middle"` (CLI: `--engineering-representative upper_middle`).
This is not a native rule. Every requested duration must contain ten complete
comparable member hydrographs on its own original grid, at the same physical
site and label, using the same engine, numerical and loss profiles. The
declared elapsed horizon of each member is its calculation increment count
times its timestep in hours. The shortest and longest horizons must agree
within the existing clock tolerance (relative 1e-10, absolute 1e-9 hours),
and the common horizon must cover the longest requested burst duration.
The original full clocks must pass the existing member checks. A complete
common grid is still required **within** each duration, but different
timesteps and sample counts **across** durations are allowed. This compares
scalar member peaks, not time-series arrays. The maximum of the duration
medians is the declared engineering critical-duration statistic. The fifth and sixth **ascending**
peak values bracket each median; the mean of these two peaks is not a
hydrograph. Every tied member and tied duration is retained. No unique
representative is chosen from a tie or all-zero medians. The native selection
fields remain null/unverified.

Use `run_design_batch(config_path, calculation_horizon_min=...)` to declare
a common elapsed horizon explicitly. The configured dry tail becomes a minimum,
and incompatible or too-short horizons refuse the corresponding cell. Omitting
this keyword preserves the existing preparation and event identities.
Different timesteps are not resampled. For equal-grid cases the existing
`maximum_complete_common_grid_ten_member_median_peak` rule identifier is
retained; otherwise the engineering record identifies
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

Read the duration median table and engineering selection in
`summary.analysis.txt` or `summary.analysis.json`. For a caller-supplied
mixed-timestep design, use the same design-batch API/CLI with a suitable
common calculation horizon and the persisted-summary API/CLI with the
explicit engineering representative policy. The recipe's fixed-step
synthetic preburst remains fixed-step; different-step complete storms must
have supported preburst inputs on their own grids (or use the explicit
no-preburst loss mode). No preburst or storm is resampled to enable selection.

The export index links the critical-duration bracketing hydrographs and
gross TUFLOW STEPPED rainfall CSVs to original routed event IDs, roles,
labels, site and source identities. Plot legends can use the recorded
`plot_legend` (TP label) within a site/duration/AEP group. The complete
routed JSON retains every actual member. The recipe exits nonzero for an
ineligible or nonunique adoption; no arbitrary tie winner is manufactured.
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
