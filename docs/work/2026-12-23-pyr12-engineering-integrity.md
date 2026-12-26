# PYR12 engineering integrity and migration notes

This change builds on [PYR10](2026-12-22-pyr10-maintenance.md), [source-backed CATG edits](2026-12-22-catg-source-edits.md) and [#464](https://github.com/Chain-Frost/pyrorb/pull/464). The software baseline is [967800c](https://github.com/Chain-Frost/pyrorb/commit/967800c7ce94016745c1309ec5d6b0910692209e). Keep the [CMD matrix](../CMD_FEATURE_MATRIX.md) as the single source of feature evidence. Native qualification remains separate under [#451](https://github.com/Chain-Frost/pyrorb/issues/451).

## Changes for existing users

| Area | Behaviour and migration |
| --- | --- |
| A · Input validation | Model JSON and `save-run` reject duplicate keys at any depth. Retain one reviewed value for each parameter. Replace malformed PAR numbers such as `1__0` with the verified intended value. Valid Fortran D exponents retain their meaning. |
| B · Time | Both Python engines generate elapsed clocks under an explicit context. The caller's Decimal precision no longer changes those labels. Native clock labels remain independent. |
| C · Printed results | Comparison uses the original printed resolution and inclusive limits. Rounding by an external Decimal context cannot bring an out-of-range candidate inside the interval. Native reported volume and physical integration retain distinct meanings. |
| D · File identity | Inspection reports the actual storm dialect, including `design_relative_weights` and `design_preburst_combined`. Consumers filtering on `design_explicit` should check the reported dialect. Supported saved PAR and graphical .cat inputs use the existing recognised profiles. Cached comparisons verify each canonical table and its declared print sites and horizon before comparing. |
| E · Design rainfall | A saved band requires a finite AEP greater than 0% and at most 100%. A point selection now carries the point policy even when catchment area alone selects the source. Existing ordinary supported frequency bins still apply. |
| F · Output recovery | For a relocated project choose a manifest name distinct from all assets, including case variants. The manifest is written last. If an operation raises, cleanup checks ownership of newly created files and removes newly created empty directories. Cleanup is best effort. Process or power loss may leave files that require inspection before retry. See [#459](https://github.com/Chain-Frost/pyrorb/issues/459) for project layout work. |
| G · Sampling types | Use `SamplePlan` and `SampleRecord` from `pyrorb.monte_carlo_plan` in place of the former bridge protocols `SamplePlanView` and `SavedSampleView`. The frequency adapter consumes `FrequencyCurve` directly. |
| H · Checkpoints | [Extension](../MONTE_CARLO_EXECUTION.md) accepts an optional positive checkpoint batch size. The default still synchronises each record. Execution ledgers retain independent resume and recovery checks. Keep the matching software version for a prior checkpoint. Changed package identities prevent cross-build resume. |

The [separate quality change](https://github.com/Chain-Frost/pyrorb/pull/465) covers I. For J, use [status](../STATUS.md) for delivered capabilities, [backlog](../BACKLOG.md) for open decisions, and [roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1) for coordination.

## Verification boundary

Regression tests cover duplicate keys and invalid PAR source lines, precision-sensitive clocks and thresholds, canonical report structure, saved rainfall selection, failed writes and project relocation. The extension fixture compares the complete four-event ledger with fresh execution and exercises an interrupted write followed by resume. The existing public CMD probe and full-index preflight cover the retained reference population. Report actual source and wheel results and artifact hashes against the tested revision in the pull request. No new native observation, scientific acceptance or throughput claim follows from these checks.
