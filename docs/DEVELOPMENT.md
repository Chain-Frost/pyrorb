# Developing PyRORB

## Plan a change

Use [roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1) and the
[backlog](BACKLOG.md) to select an existing assignment. Check [delivery status](STATUS.md)
and [dated evidence](work/README.md) before opening new work.

### Define the scope

Identify the user workflow, engine, numerical profile, source formats and expected
outputs. Keep CLI, Python API and text-file behaviour consistent. Distinguish
source recognition, exact preservation, editable round trips, computation and
numerical qualification in the [CMD feature matrix](CMD_FEATURE_MATRIX.md).

### Plan verification before implementation

1. Freeze the input identities, effective settings, comparison sites, clocks,
   tolerances and reference revision. Record unsupported cases and exclusions.
2. Use the [regression dataset](REGRESSION_DATASET.md). Add evidence under the [regression policy](REGRESSION.md).
   Include refusal paths. Preserve stored selections and [protocol identifiers](NAMING.md).
3. Coordinate overlapping branches and verify the final candidate.
   Link the evidence and remaining limitations in the owning issue.
4. Separate software delivery from native comparison, scientific acceptance and
   [publication](PUBLISHING.md). Keep deferred Windows work in the
   [existing handoff](https://github.com/Chain-Frost/pyrorb/issues/451).

### Monte Carlo study constraints

Prespecify independent draws, practical margins, uncertainty in both populations,
physical sites, effective settings, zero-flow mass, peaks and distribution tails.
Distinguish conditional results from annual flood probabilities. Retain unsupported
probability mass and failed events. See the [method](MONTE_CARLO.md).

[Scoped private-use permission and constructed-study freeze](https://github.com/Chain-Frost/pyrorb/issues/148#issuecomment-7242295445) and [250/250 retained intake results](https://github.com/Chain-Frost/pyrorb/issues/148#issuecomment-7243328632) are complete. Preserve the original runtime, seven frozen manifests, roots, 35-row prefix, prior failed/partial attempts and complete ledger. Intake is excluded from inference; all 830,000 later planned slots were unstarted at intake closeout. Accelerated-runtime adoption requires independently reviewed exact source/wheel equivalence and a separately frozen study-stage identity; no repinning the intake or launching a later stage solely because software merged. Original physical admission remains false; constructed conditional reliability, matched native statistical comparison, physical-catchment and annual design-flood acceptance are distinct.

## Set up a checkout

Use Python 3.11–3.14 on Windows or Linux. Prefer 3.14 for development and
keep source syntax compatible with 3.11. Run these commands at the repository root.

```sh
python -m pip install -e ".[dev]"
python repo-scripts/check_local.py
```

The checker stops on failure. It runs repository hygiene, Ruff lint and format
checks, strict Pyright and non-native, non-benchmark tests. It does not install
tools or launch RORB. Windows users can also run `check_local.cmd`.

## Choose the checks

| Change | What to verify |
| --- | --- |
| Documentation | Run `python repo-scripts/check_repository.py`, check anchors and claims, and try changed examples. |
| Parser or model | Add focused tests for source preservation, ordering, supported inputs and refusal paths. Run affected regressions. |
| Numerical method | Compare complete results against the [regression policy](REGRESSION.md). Include diagnostics, physical continuity and adverse cases. |
| Package or installed behaviour | Build with `python -m build`. Verify both distributions, isolated imports and source/wheel equivalence as described below. |
| Optimisation | Retain the reference path. Record hardware, environment, cold and warm timing, workers, attempts, completions and failures. Separate kernel and total time. |

One supported Linux or Windows environment suffices for ordinary Python checks.
Use Windows for native executables and Windows-specific behaviour. Record the
actual interpreter and environment. Report missing inputs, skips and failures
separately. Reuse independently verified results only for the exact candidate and scope.

## Code layout

- `src/pyrorb` contains the product. Keep report grammar in `pyrorb.rorb_readers`.
  Adapters reuse the canonical parser. No external reader, ryan-tools or GIS
  installation is needed for core use. The [PyRomb writer](third_party/PYROMB_WRITER.md)
  ships inside PyRORB. See [shared rainfall and statistics](SHARED_HYDROLOGY.md) for dependency boundaries.
- `tests` holds focused tests and approved fixtures. `repo-scripts` contains developer
  tools. Use ignored `.local` for scratch material.
- Follow [ruff.toml](../ruff.toml), the Ruff pin in [pyproject.toml](../pyproject.toml)
  and strict Pyright. Use 120-column formatting. Upgrade the tool and configuration
  together. Review fixes individually and explain any rule-specific suppression.

## Scientific Python docstrings

PyRORB exposes functions through submodules. Start with the [engine guide](ENGINES.md)
for saved projects and the [compatibility contract](COMPATIBILITY.md) for evidence limits.
The first pass covers these calculation modules under `src/pyrorb`.

| Module | Entry points and interpretation |
| --- | --- |
| `arr_storm` | `storm_from_bom` and `storm_from_arr_2026` distribute gross depths over a selected pattern. |
| `arr_losses` | `select_legacy_preburst_loss`, `prepend_explicit_preburst` and the two excess calculations distinguish storm and burst loss budgets. |
| `single_storm` | `rainfall_excess`, `prepare_catchment`, `calculate_storm` and prepared variants cover interval depths, reporting clocks and physical balances. |
| `reach_routing` | `storage_volume`, `route_reach` and conservative and adaptive variants distinguish sampled flows from integrated fluxes. |
| `calibration` | `axis`, `grid`, `physical_volume_m3`, `score` and `search` cover fixed losses and independent physical observations. |

The inventory at `9a7826c3` found 411 top-level functions and 306 classes in
98 modules by counting definitions without a leading underscore in non-private
Python paths. These include command entry points and implementation helpers.
Use documented workflows to establish support. Other API families include
project loading and dispatch (`project_json`, `engine_execution`, `project_batch`),
CMD calculation (`cmd_engine`), design batches (`arr_design_batch`), calibration
studies, Monte Carlo, frequency analysis, native adapters, readers, export and
regression tooling. Vendored code and frozen snapshots are outside this migration.

Use NumPy sections for the inputs, outputs, failure modes and assumptions that
matter to callers. Give units, axis order, time origin and applicability bounds.
For example, compare the full continuing loss allowance in `rainfall_excess`
with the remaining wet fraction in `calculate_burst_only_excess`. Check against
the [source register](SOURCES.md) and the implementation before editing examples.

`repo-scripts/check_local.py` scopes Ruff's NumPy rules and pytest
`--doctest-modules` to the five paths in `DOCUMENTED`. The ordinary pytest run
uses [numpydoc on six calculations](../tests/test_scientific_documentation.py).
It checks docstring presence, recognised sections and order (GL06–GL08),
parameters (PR01–PR10),
returns (RT01–RT05), yields for generators (YD01) and descriptions in existing
See Also sections (SA02–SA04). RT01 uses the callable's source to detect a
value-producing return. Test fixtures verify the diagnostics and show that a
function returning only None can omit Returns. Review units, equations and
engine limits manually. Keep numerical assertions in regression tests.

## Compare implementations

Check [engine selection](ENGINES.md) and the [feature matrix](CMD_FEATURE_MATRIX.md)
before changing a method. Run [the public probe](../repo-scripts/cmd_public_probe.py)
against the [registered inputs](REGRESSION_DATASET.md) to execute current
`python-cmd` against retained original CMD 6.44 reports. The dataset's
`--snapshot` option replays an unvalidated historical candidate. Never submit
those rows for fresh acceptance through `--csv`.

Compare matched effective inputs, sites, full horizons, hydrographs, first-peak
indices, physical times, diagnostic flows, storage and continuity. Report signed
peak and physical trapezoidal-volume differences in absolute terms and percentages
relative to CMD. Normalise maximum and RMS ordinate errors by CMD peak. A zero
denominator makes the percentage undefined. Preserve the native inclusive volume
and one-based clock separately.

Use synthetic tests for invariants and edge cases. For independent `python`
comparisons, label any pinned, independently matched `python-cmd` baseline as an
offline proxy. Direct native claims require authenticated observations for the
same effective inputs and profile.

## Verify an installed wheel

Use a clean virtual environment or fresh `pip install --no-deps --target`
directory outside the checkout. Run outside the source tree, isolate imports and
prove that `pyrorb.__file__` is under the chosen destination. Record the revision
or merge tree, wheel SHA-256, package fingerprint, platform and interpreter.
Compare complete individual 50-case hydrograph, scalar, status and identity
reports from source and wheel. Matching counts alone are insufficient.
See [portable verification](REGRESSION_DATASET.md#portable-offline-vm-target-installation).

## CI and publication

Ordinary PRs run Windows Python 3.11. Main runs 3.11 and 3.14 with a required
aggregate. Hosted runners must avoid native execution, restricted inputs and
costly benchmarks. Preserve the existing quality and publication workflows.
Eligible successful main merges trigger [automatic publication](PUBLISHING.md).
Use the documented opt-out for documentation-only changes.

## Git and data safety

Topic branches and reviewable PRs; never merge or publish without owner instruction. Preserve concurrent/unrelated work and re-read the target head before publishing a batch. Do not force-push. Keep versions unchanged unless a version change is selected; bootstrap version is 0.0.0.dev0.

Ignore generated directories rather than all .out/.dat/.csv files: these extensions can be legitimate regression inputs. Original approved RORB fixtures under tests/fixtures/rorb are byte-preserved. The hygiene checker enforces no reference executables/manual PDFs/wheels, private local folders, generated results or files over the 1 MB bootstrap review threshold. This is a guard, not a comprehensive secret scanner or a substitute for provenance review.

Use no-clobber defaults; no silent destructive cleans or baseline regeneration. Preserve Windows path spelling and resolve paths relative to their owning configuration. Kernels have no filesystem side effects or process-level logging setup.

## Work tracking and completion

[docs/work/README.md](work/README.md) indexes useful evidence. Current state belongs in STATUS/BACKLOG and the selected GitHub issue; completed prose handoffs may be retired to Git history after replacement/link checks. Preserve unique hashes, source observations, frozen policies and independent numerical results. Keep at most one working record per active work front; stage issues hold detailed task scope. Record status, owner (Unassigned unless accepted), update/review date, branch/revision, exact validation, blockers and one concrete next action. Do not imply an agent is running in the background. Review dates are session-driven, not scheduled tasks.

Distinguish implemented, validated, committed, pushed, reviewed, merged and released. Link limitations rather than closing them implicitly. The selected licence and notices are recorded in the repository LICENSE and package metadata. Changes to release policy and final scientific MVP designation remain separate owner decisions; eligible routine releases follow the authorised automatic policy. Preserve the accepted reader ownership transfer and reuse/licence decision.

### Maintain the evidence index

Update the relevant [validation report](work/README.md) for repeat work.
Use a dated file for an active handoff or when a protocol, fixture or
independent receipt needs a stable path. Link it directly from the work
index. Keep the original population, precision, failures and exclusions.
Before retiring a file, check incoming references including non-Markdown
consumers, link its exact Git revision and run `python repo-scripts/check_repository.py`.
The original consolidation register is frozen. Add later retirements
separately so its population remains reproducible.
