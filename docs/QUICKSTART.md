# PyRORB quickstart

Choose rainfall preparation, routing and reporting rules using the [three-engine workflow matrix](ENGINES.md#workflow-rules-by-stage-and-engine).


## 1. Install the published package

Use Python 3.11–3.14 on Linux or Windows:

```sh
python -m pip install pyrorb
python -c "import pyrorb; print(pyrorb.__file__)"
```

The distribution and sole import package are `pyrorb`. [v26.12.5.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.5.1) includes #322 and #355. The newer #400 main integration is not in that release. Use a matching release checkout, not arbitrary main examples, when validating the installed distribution. For a reproducible release check, install `pyrorb==26.12.5.1` rather than an unpinned package; see the [bounded MVP acceptance record](work/2026-12-06-pyr6-mvp-acceptance.md). The current project JSON module prints its usage with exit code 2 when invoked with `--help`; the import command above is the installation smoke check. Ordinary execution needs neither a private repository nor a native executable. Edited CATG writing uses the optional separately installed PyRomb writer; see [CATG authoring](RORB_GE_AUTHORING.md). For repository examples and developer/regression commands below, obtain the matching checkout; examples and test fixtures are not assumed to be installed with the wheel. See [naming](NAMING.md) and [status](STATUS.md).

## Run a supported project with the default engine

```sh
python -m pyrorb.project_json validate project.json
python -m pyrorb.project_json run project.json result.json
```

For new schema-2 projects the temporary default is `python-cmd/cmd-6.44`. Existing projects retain their stored engine/profile; use new output paths. See section 3 for explicit alternatives.

## Run an original saved RORBwin PAR

Use the [saved RORBwin project workflow](PAR_PROJECTS.md#run-an-original-saved-rorbwin-project) to choose the supplied-storm, ARR2016 ensemble or Monte Carlo entry point in the combined candidate.

## Export a printed RORB rainfall boundary for TUFLOW

Use [the rainfall export guide](TUFLOW_RAINFALL_EXPORT.md) to select gross or excess rainfall
and named subareas from one supported report and write a new metric STEPPED boundary data CSV.

```sh
python -m pyrorb.tuflow_rainfall report.out rainfall.csv --kind gross --column Subarea_A_mm
```

This exports printed interval depths, not hydrograph discharge or unrounded storm inputs.

## 2. An explicit, single-storm Python calculation

From the checkout root, run this Python code; `examples/synthetic-run.json` is a **typed S1 RunModel**, not a schema-2 project file:

```python
from pathlib import Path
from pyrorb.integration import read_run_json, run_model

run = read_run_json(Path("examples/synthetic-run.json").read_text(encoding="utf-8"))
report = run_model(run)  # direct S2 engineering API, not the schema-2 project default
print(report.to_csv())
```

This checks that an already-supplied supported DESIGN event can execute. It does not validate native parity, physical conservation or a general ARR storm generator.

## 3. JSON project and engine selection

For an existing supported [JSON project](PROJECT_JSON.md) (`project.json` below), use a *new* output filename:

```sh
python -m pyrorb.project_json validate project.json
python -m pyrorb.project_json run project.json result.json
python -m pyrorb.project_json run project.json python-result.json --engine python --numerical-profile engineering-v1
python -m pyrorb.project_json run project.json native-result.json --engine rorb-cmd --numerical-profile cmd-6.44 --native-config local-cmd.json
```

New schema-2 projects temporarily default to `python-cmd/cmd-6.44`; existing projects
keep their stored selection, and schema-1 projects preserve their historical
`python/engineering-v1` selection. The improved `python` engine is available
by explicit override and remains the intended future default. The merged bounded [CMD-compatible engine #79](https://github.com/Chain-Frost/pyrorb/pull/79) computes supported DESIGN events separately and returns `computed_unvalidated`, **not** native equivalence. Unsupported features fail closed. To create and execute a complete publicly reproducible CMD example:

```sh
python examples/create_cmd_project.py
python -m pyrorb.project_json run cmd-example-project.json cmd-example-result.json
```

Use new result names; exclusive-create refuses overwrites. For **PAR-led import**, file overrides, source preservation, editable settings and relocation, see [PAR project workflow](PAR_PROJECTS.md). Native `rorb-cmd` still requires a separately installed hash-checked executable and original file-backed inputs. See [engine selection](ENGINES.md), [project import](PROJECT_JSON.md) and [single CMD feature matrix](CMD_FEATURE_MATRIX.md).

## 4. Delivered explicit-event batches and ARR design rainfall

From the matching checkout with the public package installed and the example project already created in section 3 (create it once only), [#119's completed workflow](PROJECT_BATCH_MVP.md) runs ordered selected-engine event files, and outputs no-overwrite JSON/CSV/text:

```sh
mkdir -p .local
python -m pyrorb.project_batch cmd-example-project.json .local/mvp-results --events examples/mvp-events.json
python -m pyrorb.project_batch cmd-example-project.json .local/eng-results --events examples/mvp-events.json --engine python --numerical-profile engineering-v1
```

With no override, the temporary default is `python-cmd/cmd-6.44`. Choose unused prefixes for each run. `examples/mvp-events-with-failure.json` is a deliberate failure-isolation/non-success aggregate example; it preserves the other event outcomes rather than aborting the batch.

The [merged #136 design workflow](ARR_DESIGN_BATCH.md) produces replayable explicit-event requests for the same #119 runner:

```sh
python -m pyrorb.arr_design_batch examples/arr-design-config.json .local/arr-design
python -m pyrorb.project_batch cmd-example-project.json .local/arr-replayed --events .local/arr-design.events.json --engine python-cmd
```

Its synthetic source CSVs are **not** real design rainfall. Six generated artifacts preserve original source/effective precipitation, ten-member event IDs, statuses and complete routing reports. The [actual 60-event #137 receipt](work/2026-11-15-issue137-actual-execution.md) demonstrates source/wheel execution, **not** accepted native-effective storm/routed parity; the later explicit written-depth profile #175/#177 resolves the reconstructed written-input difference while native internal precision/routed decisions remain under #8. Persisted deterministic summaries are delivered, and native representative/critical-duration rules remain tracked by [#152](https://github.com/Chain-Frost/pyrorb/issues/152). The separate [engineering explicit prepared-batch API](ENGINEERING_BATCHES.md) from completed #6/#99 remains available, but does not establish Monte Carlo or complete CMD physical acceptance.

## Organise a practical engineering campaign

Run the [deterministic design example](../examples/deterministic_design_workflow.py) for synthetic engineering selection across two durations (not a native representative claim):

```sh
python examples/deterministic_design_workflow.py synthetic-design --initial-loss-mm 1 --continuing-loss-mm-per-hour 0.1 --representative upper_middle --loss-mode project_il_cl
```

Use a new output directory. The [synthetic engineering workflow](ENGINEERING_WORKFLOW.md) keeps base, near/far design scenarios and base-only Monte Carlo loss cases separate:

```sh
python examples/engineering_campaign.py --sources examples --output synthetic-campaign
```

To specify your own ordered list, save the JSON shown in the engineering workflow guide as a new `cases.json` and pass `--loss-cases cases.json` with a new campaign root. Cases share draws, not event IDs or independent replicates. It
demonstrates staged publication, explicit roots, a relative file hash index,
and persisted-result reporting without introducing a new project format.

## Monte Carlo: in-memory and saved execution

The released bounded CLI/API/text workflow includes source-backed sampling, effective-event materialisation, checkpoint/resume, revised-plan reweighting and per-site weighted results. #322 also delivers explicit native-style areal sampling and imported-IFD reporting for their supported domains. These do not establish general native statistical or annual flood-frequency acceptance. No silent engine substitution.

For routine `python-cmd` and `python` Monte Carlo jobs, use the
[in-memory simulation command](MONTE_CARLO_EXECUTION.md#run-a-python-simulation-in-memory).
It generates draws, routes them in chunks and returns frequency results. The saved workflow is required when durable restart is needed. For an existing supported project, spec and source CSVs:

```sh
python -m pyrorb.monte_carlo_execution simulate project.json spec.json --ifd ifd.csv --patterns patterns.csv --arf-region "South-West Western Australia" --dry-tail-min 120 --aep 0.01 --workers 4
```

Use the adopted region and actual source inputs, not the illustrative values above. Saved execution uses `plan`, `prepare`, `validate`, `run`, `run --resume`, `frequency` and `replay` as appropriate; retain the original request and ledger and use the same selected runtime. The explicit [native frequency convention](MONTE_CARLO_EXECUTION.md#opt-in-imported-ifd-rorbwin-frequency-convention) uses its bound metadata instead of ordinary weighted targets.

Follow the [versioned Monte Carlo method](MONTE_CARLO.md) and [complete CLI plan → prepare → validate → run → frequency → replay sequence](MONTE_CARLO_EXECUTION.md). Unknown rainfall tails, missed/failed samples, invalid sources and unsupported profiles remain visibly incomplete; there is no automatic full-design-flood AEP when probability support is partial. [Native rules and statistical convergence remain open under #9](https://github.com/Chain-Frost/pyrorb/issues/9). The released software retains the normal routing defaults.

## 5. Public cached regression and mathematical controls

The source-controlled register is `tests/fixtures/regression-v1/register.json`. Create `.local` first (ignored by Git), and use unused output names:

```sh
python -m pyrorb.regression_dataset preflight tests/fixtures/regression-v1/register.json --set cmd-eligible --full-index --output .local/preflight.json
python -m pyrorb.regression_dataset diagnose tests/fixtures/regression-v1/register.json --case H1-three-source-asymmetric --snapshot --output .local/one.json
python -m pyrorb.regression_dataset compare tests/fixtures/regression-v1/register.json --set cmd-eligible --snapshot --output .local/cached.json
python -m pyrorb.regression_dataset preflight tests/fixtures/regression-v1/register.json --set authored --engine python --output .local/analytic.json
python -m pytest tests/test_regression_dataset.py tests/test_regression_scalars.py tests/test_regression_public_native.py -q
```

The `--snapshot` path authenticates a historical candidate snapshot, *not* a fresh execution of `python` or `python-cmd`. The **all-case scalar cached comparison is intentionally non-success** because two all-zero peak times are unavailable; do not suppress its exit code or claim full success. Ordinary `--csv` submission of `computed_unvalidated` legacy output is deliberately rejected. All original hashes, clocks, horizons, status labels and frozen budgets must remain intact. Use [the maintained regression dataset contract](REGRESSION_DATASET.md) for full/subset/wheel commands and the expected status of each case.

## RORB_GE 6.52 graphical source profiling

To inspect a local CATG, run the inspector without profile flags:

```sh
python repo-scripts/rorb_inspect.py "path/to/catchment.catg"
```

If typed import refuses a CATG with a recognisable graphical envelope, the JSON reports
`partial`. It includes graphical sections, declared counts, original records and the
ordered computational tail with source line numbers. The `catchment` is null and the
import diagnostic explains the first blocker. This output contains local source text.

For a **private** CATG that is not yet admitted, run the read-only, redacted
structural profiler to identify its graphical version, known section counts
and record shapes without copying or modifying the model:

```sh
python repo-scripts/rorb_inspect.py "path/to/catchment.catg" --ge-profile
```

A successful profile **does not** imply typed 6.52 import, executable
support or numerical equivalence. The redacted profile JSON excludes model names,
paths, coordinates, operands, raw lines and the source SHA. See
[the exact qualification boundary](GE_652_SOURCE_PROFILE.md).

## 6. Installed wheel and acceptance

```sh
python -m build --wheel
```

Verify the resulting wheel with an **out-of-tree installation and import** before claiming wheel behaviour; do not import from the source checkout by accident. The existing CI checks pure-Python software quality and isolated wheel use; it does not run native CMD. Report distinctly: parser/software conformance; cached reference comparison; freshly executed source and installed-wheel computation; CMD-native numerical equivalence; independent engineering accuracy/conservation/refinement; and batch performance. Do not promote one category to another. [Regression policy](REGRESSION.md).

## Native CMD interoperability acceptance (16 November 2026)

Merged #138–#141 support backed CMD PAR-led input selection, typed edits
and portable native CMD export. See [PAR projects](PAR_PROJECTS.md),
[native export](NATIVE_CMD_EXPORT.md) and
[S5 interoperability](S5_INTEROPERABILITY.md).

[Issue #143 genuine Windows RORB CMD 6.44 acceptance](work/2026-11-16-issue143-native-acceptance.md)
records 5/5 successful direct executions of relocated emitted PARs,
unchanged native input bytes and real verbosity 1/2/3 differences.
The merged, installed #142 canonical reader retained all 1,005
original native ordinates. [#142 PR #165](https://github.com/Chain-Frost/pyrorb/pull/165)
is merged and its bounded reader software acceptance is evidenced by the owner-authorised authentic 490-event 6.45 population; the historical distinct 420-event population remains unlocated.
The five reader states remain `partial`; physical site identities
and numerical equivalence are not accepted. Keep #5 open.

## Development installation and checks

From the repository checkout, using any supported Python:

```sh
python -m pip install -r requirements-catg.txt -e ".[dev]"
python repo-scripts/check_local.py
```

The optional PR-pinned CATG writer is installed explicitly for development. The checker runs repository hygiene, Ruff, strict Pyright and non-native tests; it does not launch native RORB. GitHub PR CI covers Python 3.11. See [development details](DEVELOPMENT.md).
