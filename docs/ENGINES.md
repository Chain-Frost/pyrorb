# Choosing a routing engine

Use the stored project selection unless you need a specific method. Both
Python engines work without native RORB. Selecting an unavailable method
returns an error. See the [quickstart](QUICKSTART.md) for a worked example.

| Engine and profile | Use it for | Check before running |
| --- | --- | --- |
| `python-cmd/cmd-6.44` | CMD-compatible arithmetic for supported DESIGN events. Default for new schema-2 projects. | Check controls, loss model and print locations in the [feature matrix](CMD_FEATURE_MATRIX.md). |
| `python/engineering-v1` | Independent routing with elapsed model time and Python diagnostics. | Check the [method limits](ENGINEERING_METHOD.md) for storage, transfers and generated rainfall. |
| `rorb-cmd/cmd-6.44` | Local native execution with original report clocks and discharge tokens. | Supply a verified Windows executable and original PAR, CATG and STM files. Native internal states are unavailable. |

Require `python-cmd` to reproduce supported `rorb-cmd` results exactly at
native reporting precision. Assess `python` independently using
[convergence and water balance](validation/conservative-routing.md#ordinary-recession-refinement).
On a sharp recession, `engineering-v1` may repeat the network on a finer
internal grid. When diagnostics report `routing_substeps`, use the recorded
interval volumes for water balance. The output clock stays unchanged.

For [event batches](PROJECT_BATCH_MVP.md), verify each event's status and
output sites. Check the [compatibility contract](COMPATIBILITY.md) before
interpreting numerical agreement.

Select `python/conservative-adaptive-v2` to check both the endpoint and the
shape of flow passed downstream. [Independent reference tests](validation/conservative-routing.md#adaptive-v2-and-fixed-grid-continuity)
show the effect on transfer accuracy, peak timing and cost.
`python/conservative-adaptive-v1` retains its original endpoint check.
Neither profile changes the default or migrates saved selections. Internal subdivisions are invisible in
the hydrograph reporting clock. See the [adaptive qualification receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-27-adaptive-conservative-routing.md)
for its initial limitations and measured performance, and the [ENG4 optimisation receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-27-eng4-adaptive-performance.md) for optional compiled routing and adverse timing cases.

## Audit an engine choice and its water balance

Record the project schema, stored and effective selections, selection source,
reporting step and any internal subdivisions. The following tests separate
software decisions from an independently calculated physical quantity.

| Decision | Evidence and limit |
| --- | --- |
| Omitted engine | V1. [Engine contract](../tests/test_engine_contract.py), `test_v1_engine_less_preserves_python_and_new_schema2_defaults_to_python_cmd`, keeps legacy schema-1 behaviour distinct from the schema-2 default. |
| Explicit selection | V1. `test_explicit_persisted_engine_and_override_precedence` preserves the stored choice while applying the API override. `test_native_without_explicit_config_is_unavailable_and_does_not_fallback` requires no hydrographs and an unavailable status. Compare identifiers and status exactly. |
| Internal refinement | V2 for the linear pulse below. [Conservative routing tests](../tests/test_conservative_routing.py), `test_ordinary_recession_restarts_from_source_on_original_clock` and `test_ordinary_recession_exhaustion_and_delay_refuse_instead_of_clipping`, check the refined solution and rejection limits. |
| CMD reporting | V3 only for the [matched native cases](REGRESSION_DATASET.md) at their printed precision. Independent conservation remains a separate [deferred question](https://github.com/Chain-Frost/pyrorb/issues/103). |

### Reproduce the linear pulse check

In the ordinary engineering fixture a triangular inflow rises from zero
to 1 m³/s at 0.25 h, then returns to zero at 0.5 h. Initial storage
is zero. The input volume is 0.5 × 1800 s × 1 m³/s = 900 m³.
For storage coefficient k in hours and final discharge Q in m³/s, the
remaining linear storage is 3600 k Q m³. Sum the eight outlet interval
volumes and add that storage. The total must recover 900 m³ for all
three tested coefficients, including when the tail has not drained.

The [ordinary recession method](validation/conservative-routing.md#ordinary-recession-refinement)
uses 16, 64 and 256 subdivisions respectively for k = 0.04, 0.005 and
0.001 h in this test. Nine output samples remain on the original clock.
The analytical check solves k dQ/dt + Q = I separately on each linear
segment, with time in hours. The fixture allows 0.0001 m³/s absolute
discharge error for time discretisation and 1e-9 m³ absolute closure
error for accumulated numerical roundoff, both with zero relative tolerance.
These limits are specific to this linear fixture. Use the original interval
fluxes for continuity even when sampled discharges agree with the analytical curve.

## Formula-controlled channel exchanges

Both Python engines report a numerical caution when the effective CATG uses a
discharge-dependent code 9 or 19 formula exchange. This includes silent code 9,
concentrated and distributed controls, and formula inflow, withdrawal and diversion.
It is an advisory, not a failed calculation or a claim that every formula exchange
has a large error. The stable code is `formula_transfer_timestep_sensitivity`;
its typed warning identifies the affected one-based control positions, evidence
record, selected engine/profile and retained routing action. Successful event
results carry a conditional `warnings` field, CLI text reports the caution,
and batch summaries report affected events separately from failures. Compact MC
and calibration summaries retain a model-level notice without adding warnings
to repeated sample identities or claiming that a refused event computed.
Unaffected result representations retain their original fields. Low-level
numerical kernels do not generate warnings themselves.

[ENG8's retained clipped-withdrawal witness](work/2026-12-27-eng8-formula-divergence.md)
shows why this matters: the fixed64 conservative Python solution differed from the
CMD proxy by 28.04% of the CMD **residual hydrograph peak**, but by only 0.0052% of
the independent continuous reference residual peak. Neither value is a general
error bound. The formula can shift flows between reporting times, especially at
thresholds and availability limits. For engineering decisions involving these
controls, compare full upstream, transferred, residual and outlet hydrographs,
physical volumes and timing under justified timestep refinement. The explicit
`python/conservative-theta-64-v1` profile provides a useful finer-grid check for
admitted supplied events, not a guarantee of accuracy or native equivalence.
The ordinary profiles, CMD numerical compatibility contract and defaults are
unchanged.

## Workflow rules by stage and engine

**CMD rule precedence.** Use a documented `rorb-cmd` rule where one exists. Otherwise
`rorb-cmd` inherits the corresponding `python-cmd` rule. Both share the CMD workflow outside
native-specific file, execution and report handling. Selecting `rorb-cmd` for routing requires
the configured executable. Preparation can finish even when native execution of that workflow
is unavailable.

Read down one engine column for a complete workflow. The project selects a routing engine.
A design configuration or saved Monte Carlo plan also selects the rainfall method. For an
existing storm file, start at the routing table. Applying design rainfall preparation to
an already adjusted storm would apply its reduction twice.

### From rainfall source to effective storm

| Stage | `rorb-cmd` | `python-cmd` | `python` |
| --- | --- | --- | --- |
| Existing project or storm | The adapter verifies the local executable and original native inputs. Generated events need an admitted native input package. | Reads admitted file-backed or embedded models and explicit storms. New schema-2 projects select this engine by default. | Reads admitted file-backed or embedded models and explicit storms. Engine-less schema-1 projects retain this selection. |
| Design depth and temporal pattern (TP) | Inherits the CMD source-depth and TP selection rules before native packaging. | Uses the selected source depth, duration, region, TP frequency or area bin and original pattern order. ARR2019 BoM and the separately bounded RecIFD explicit-cell method have distinct source contracts. | Direct-bin design schema 2 uses ARR2019 source depths and patterns. Legacy schema-1 requests retain their stored representation. |
| Deterministic ARF and rounding | The generated native package requires the written-depth profile. It rounds the adjusted total to 0.01 mm before distributing it by source percentages. | Schema 1 defaults to published Decimal ARF arithmetic. The explicit written-depth profile reproduces the two-decimal storm representation. | Direct-bin preparation uses float64 ARF and actual interval depths. The ordinary published ARF method has its own probability and area-duration domain. |
| Preburst and adopted losses | Generated written-depth events require project IL/CL and burst-only forcing. | Design schema 1 can pass project losses, prepend a declared complete preburst, or reduce storm IL under an explicit burst-only depth or ratio rule. | Schema 2 supports project IL/CL or a declared uniform complete storm. Its gross bins include the preburst once and carry full storm losses to routing. |
| Monte Carlo divisions, draws and weights | Uses the same saved draws, weights and Decimal preparation as python-cmd. Writes each draw to a verified package, runs the configured executable and checkpoints the peaks from its mapped native hydrographs. | The plan specifies probability support, counts, weights, TP choices and losses. The Decimal preparation path consumes those saved draws. | Uses the same plan and draw contracts. Production engineering preparation uses float64 and passes direct gross bins. |
| Frequent ARF in an extended, no-preburst MC plan | Inherits the selected CMD ARF policy, including division-boundary treatment. Both CMD selections produce the same effective rainfall request. | Select `monte-carlo-rorbwin-division-arf/1` for new compatibility work. The upper AEP of each declared division sets one factor. Rainfall depth varies along the line between the division endpoints in normal coordinates. Older plans replay their explicit policy. | Select `monte-carlo-extended-arr-boundary-arf/1` for the engineering sensitivity workflow. Use the draw's source-interpolated depth and hold the 50% factor at more frequent AEPs. Engineering superiority remains unassessed. |

For exact configuration keys, accepted source profiles and preparation limits, see
[PAR import](PAR_PROJECTS.md), [design batch](ARR_DESIGN_BATCH.md),
[ARR2019 TP and ARF selection](ARR_S6_P2_SELECTION_ARF.md),
[RecIFD method](ARR_S6_ARF_2026_METHOD.md) and [MC policy selection](MONTE_CARLO.md#rainfall-preparation-by-engine).

### From effective storm to design result

| Stage | `rorb-cmd` | `python-cmd` | `python` |
| --- | --- | --- | --- |
| Rainfall excess | The configured CMD executable applies losses to the admitted input storm. Internal loss states are unavailable in the common result. | CMD-style IL/CL charges the full bin's CL allowance when rainfall strictly exceeds remaining IL. Equality yields zero excess for that bin. | Engineering IL/CL adopts the same crossing convention. The engine consumes the prepared gross bins and applies losses once. Support for other loss models depends on the input adapter. |
| Routing and network | Executes the pinned native binary and reads its written hydrographs. File grammar, executable configuration and output checks gate execution. | Uses the CMD 6.44 arithmetic profile in source control order. The readable reference backend is the default; compiled acceleration is explicit. | Uses independent reach and bounded linear-storage kernels in source control order; fixed tabulated free-weir routing uses the shared CMD kernel. `conservative-theta-64-v1` is an explicit candidate alongside `engineering-v1`, not CMD-equivalent or an automatic fallback. |
| Sites, clock and volume | Retains native HydNNN columns, printed tokens and native clock. | Binds admitted model prints to their CMD comparison identities. Comparisons retain native one-based time and inclusive reported volume alongside elapsed time and physical trapezoidal volume. | Reports typed print IDs, elapsed hours and full discharge. CMD comparisons use matched sites, clocks and physical integration horizons. |
| Deterministic ensemble and critical duration | A native routed event contributes its inspected hydrograph. RORBwin's representative-event convention has a separate qualification. | Persisted-result analysis can apply the declared engineering rule to complete comparable cells. | Same analysis. The maximum duration median selects the engineering critical duration. A requested lower- or upper-middle actual member must satisfy the tie and common-grid rules. |
| MC frequency and missing mass | Uses the shared explicit result policies for admitted complete populations; imported native reports retain printed AEPs, markers and omissions. | Saved and in-memory workflows support the existing weighted result or the separate imported-IFD native convention with bound metadata. Native areal sampling requires the latter; weighted same-ledger output is diagnostic, not native weighting. | Uses admitted saved/in-memory engineering populations and explicit result policy; native areal sampling is not an independent-engine preparation profile. No annual flood-frequency acceptance follows from engine selection. |
| Export and replay | Native package manifests bind the executable inputs and source files for replay. | Effective requests, identifiers and engine settings bind replay. Gross rainfall export uses the prepared event; hydrograph reporting uses routed outcomes. | Direct-bin requests also retain the float64 preparation and representation identities. The same prepared gross bins can be exported to TUFLOW. |

For numerical feature-by-feature status use the [CMD feature matrix](CMD_FEATURE_MATRIX.md).
For the downstream contracts see [engineering routing](ENGINEERING_METHOD.md),
[native package export](NATIVE_CMD_EXPORT.md), [reporting clocks and volumes](RECORDED_PRINT_REVIEW.md#interpret-volumes),
[deterministic result selection](ARR_DETERMINISTIC_RESULTS.md),
[MC execution](MONTE_CARLO_EXECUTION.md), [frequency and incomplete mass](MONTE_CARLO_FREQUENCY.md)
and [TUFLOW rainfall export](TUFLOW_RAINFALL_EXPORT.md).

## Generated rainfall preparation and engine binding

Select `python/conservative-theta-64-v1` explicitly for the bounded conservative candidate. It preserves the original forcing/output clocks with 64 internal subdivisions, and is not a replacement for the existing CMD-compatible or independent engineering-v1 numerical meanings. [Candidate workflow evidence](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-03-issue4-explicit-conservative-workflows.md). The separate [native areal sampling](MONTE_CARLO.md) and [imported-IFD result convention](MONTE_CARLO_EXECUTION.md#opt-in-imported-ifd-rorbwin-frequency-convention) apply only to their stated input and reporting domains. The existing default remains unchanged.

Supported generated engineering events use `python/engineering-v1`, `float64/1` and `direct-gross-bins/1`; see [deterministic schema 2](ARR_DESIGN_BATCH.md#bounded-independent-engineering-preparation-design-schema-2) and [MC effective schema 5](MONTE_CARLO_EXECUTION.md#api-and-cli). These pass actual gross bins through the existing loss and routing kernel once. The initially admitted domain is published ARR2019, uniform fully pervious single-ISA/burst IL/CL; deterministic schema 2 supports project IL/CL or declared uniform complete storms, while saved-plan MC supports the evidenced no-preburst and fixed/ratio complete-storm cases. Other methods explicitly refuse. New CMD-compatible generation retains its applicable Decimal contract; the existing deterministic v1, MC effective v3 and isolated research v4 identities are not migrated. The temporary default remains `python-cmd/cmd-6.44`. Software acceptance is not native or hydrological qualification.

## JSON schema and selection

Project **schema 2** adds a required top-level field independent of
`rainfall_profile`:

```json
"engine": {"id": "python-cmd", "numerical_profile": "cmd-6.44"}
```

Newly constructed schema-2 projects temporarily default to `python-cmd/cmd-6.44`.
Schema-1 files without an engine preserve their historical implicit
`python/engineering-v1` choice; migration does **not** silently change
computation. The intended long-term default remains the improved `python` engine.
Saving an ordinary legacy project writes schema 2. See [project schemas](PROJECT_JSON.md) for source-bound and generated cases. An unknown engine, profile or field fails closed.
A project does not store an executable path.

`run_engine_project(path)` honours the stored selection. Explicit
`selection=EngineSelection.for_engine("...")` is the **effective API override**,
even if it differs from storage. The original and effective selections, source
of the override, event/project identity, model hash, original source hashes,
effective settings, requested print-site IDs and control order are included in
success **and failure** reports. Overrides are never silently accepted as if
the stored project had changed. The legacy `project_execution.run_project`
is intentionally Python-only and rejects non-Python stored selections.

```python
from pathlib import Path

from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import CAPABILITIES, EngineSelection

project_path = Path("project.json")
result = run_engine_project(project_path)  # stored engine, as recorded in this project
other = run_engine_project(
    project_path,
    selection=EngineSelection.for_engine("python", "engineering-v1"),
)
assert other.status == "computed_unvalidated"  # computation only; public native parity unassessed
print(result.to_json(), [item.engine for item in CAPABILITIES])
```

## Opt-in ordinary engineering reach acceleration

Install the existing optional extra (`pip install "pyrorb[compiled]"`) and
select the ordinary engineering implementation explicitly in the Python API:

```python
result = run_engine_project(
    project_path,
    selection=EngineSelection.for_engine("python", "engineering-v1"),
    reach_implementation="numba",
)
```

This compiles the ordinary natural-reach recurrence, buffer validation and
pairwise confluence/source additions (controls 1/2/3/4/5/7). The shared
ordered control stack, source preparation, output binding and reporting remain
in Python; binary64 intermediate buffers are converted to immutable tuples at
output boundaries. The implementation uses binary64,
the unchanged Illinois root iteration and convergence budget and no fast-math.
The default remains `reference`, independently of the unchanged persisted
engine/profile, and the existing `cmd_implementation` option remains separate.
A selected but unavailable compiler returns `unavailable_engine`; unsupported
controls and profiles refuse explicitly. No implicit fallback is included. The
adaptive conservative profile also supports explicit Numba reach acceleration
for supplied events; fixed conservative routing remains reference-only. Ordinary direct gross-bin rainfall (uniform or ordered spatial)
and supplied events can explicitly select the same backend through
`prepare_project_events`, `iter_project_events` and `run_project_events`
using `reach_implementation="numba"`. Existing generated requests can be
replayed without changing their schema or preparation. Saved/streamed MC
execution uses the same solver: explicit `--reach-implementation numba`
(or the API keyword) records runtime identity in the ledger and requires
the same selection for resume, inspection, frequency, extension and replay.
Only serial or process workers are admitted for compiled engineering; the
reference default is unchanged. The project report records
the requested implementation and versions of Numba, NumPy and llvmlite.
Low-level `route_reach(..., implementation="numba")`, `calculate_storm`,
`calculate_prepared_storm` and `run_model` expose the bounded option as well
(the latter three use the `reach_implementation` keyword).

See the [ENG-03 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng03-compiled-reach.md) for bounded
implementation agreement and measured, warmed synthetic speed. Neither
implementation agreement nor speed establishes new native/physical/Monte
Carlo acceptance. See the [three-size benchmark](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng05-matched-performance.md)
for workloads where compiled CMD remains faster. The [ENG2 performance receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng2-bc-performance.md)
records before/after matched timing including adverse short-run and cold
results. Reference execution remains supported in
[restricted environments](QUICKSTART.md#restricted-corporate-environments)
with no optional binary dependencies or generated bytecode.

The bounded independent [linear fixed-storage profile](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-engineering-linear-storage.md)
and [ENG2 nonlinear storage/formula exchange](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng2-independent-storage-exchange.md)
are reference only. One concentrated prescribed or formula exchange is
supplied individual rainfall-fed ordinary DESIGN only (not compiled,
generated or ordered batch). These bounded software admissions are not
general numerical or scientific acceptance.

## Reproducible command-line project example

From the public checkout, create a complete schema-2 project using the existing
S1 input model and the safe, exclusive-create project writer:

```powershell
py -3.14 examples/create_cmd_project.py
py -3.14 -m pyrorb.project_json run cmd-example-project.json cmd-example-result.json
```

The generated project explicitly stores `python-cmd/cmd-6.44`. Both the selected
model and printed output site are visible in its JSON. Running the CLI a second
time with the same destination fails without modifying the existing result.
For a comparison, run with an **explicit** `--engine python` override into
a different new output file, or with `--engine rorb-cmd --native-config ...`
for an independently verified local native executable and original file-backed
model. These commands do not claim native equivalence.

```python
from pathlib import Path
from pyrorb.engine_execution import run_engine_project
from pyrorb.engine_types import EngineSelection

project = Path("cmd-example-project.json")
cmd = run_engine_project(project)
assert cmd.effective_selection == EngineSelection.for_engine("python-cmd")
assert cmd.status == "computed_unvalidated"
assert cmd.native_parity_status == "not_assessed"
assert len(cmd.hydrographs[0].discharge_m3_s) == 6
```

## CLI

```powershell
py -3.14 -m pyrorb.project_json run project.json cmd-result.json
py -3.14 -m pyrorb.project_json run project.json python-result.json --engine python --numerical-profile engineering-v1
py -3.14 -m pyrorb.project_json run project.json native-result.json --engine rorb-cmd --numerical-profile cmd-6.44 --native-config local-cmd.json
py -3.14 -m pyrorb.project_json run --help
```

Specifying `--engine` overrides the project choice; `--numerical-profile`
requires `--engine` and neither can quietly change the other. Missing native
config or unsupported CMD profiles/features produce explicit failures, not
Python fallback. Exit code is 0 for a completed (still **unvalidated**)
calculation, 2 for a reported failure or invalid usage/input. Reports use
exclusive-create file writing and never overwrite an earlier run.

## Exact implementation and installed-wheel identity

The package version is not a source revision. Every `EngineOutcome` records
`implementation_revision` as a **versioned SHA-256 fingerprint of the installed
Python package source bytes** (`package-code-v1-sha256:<digest>`). The
`package_version` field is separate. This works from a checkout or an installed
wheel, without Git, private data or a native executable. It identifies the
package's Python source files, **not** the Git commit, input dataset or compiled
third-party libraries. Keep the actual Git commit in the accompanying validation
receipt.

For a stronger installed-wheel attribution, supply the exact wheel file in the
API or CLI. The adapter reads the artifact and verifies that every
`pyrorb` source file in the wheel matches the installed package
**byte-for-byte**, rejecting added, missing or duplicate package files. Only
then does it populate `verified_wheel_sha256`; otherwise it remains `null`.
An incorrect or missing artifact returns `invalid_input / wheel_identity`
**before any computation or native CMD launch**. The wheel is never installed
by this operation and cannot be silently assumed from a package version.

```python
from pathlib import Path
from pyrorb.engine_execution import run_engine_project

outcome = run_engine_project(
    Path("project.json"),
    wheel_artifact=Path("dist/pyrorb-0.0.0.dev0-py3-none-any.whl"),
)
print(outcome.implementation_revision, outcome.verified_wheel_sha256)
```

Equivalent CLI:

```powershell
py -3.14 -m pyrorb.project_json run project.json result.json --wheel-artifact dist/pyrorb-0.0.0.dev0-py3-none-any.whl
```

The installed-wheel quality workflow exercises this path with the actual built
artifact and prints its SHA-256. Source-code and wheel content identity is
distinct from numerical acceptance and physical output-site mapping.

## Optional local CMD configuration

`local-cmd.json` is operator-supplied, machine-specific and **not** included in
a committed project. The two paths below are *examples relative to this local
configuration*, not an installed executable claim. Replace the hash with the
observed SHA-256 of the installed RORB CMD binary, and independently verify its
observed banner/version. The mapping of HydNNN column identities must be
established by the operator; labels alone are insufficient.

```json
{
  "schema_version": 1,
  "executable": "RORB_CMD.exe",
  "executable_sha256": "REPLACE_WITH_VERIFIED_LOWERCASE_64_HEX_SHA256",
  "observed_version": "6.44",
  "observed_banner": "REPLACE_WITH_INDEPENDENTLY_OBSERVED_BANNER",
  "numerical_profile": "cmd-6.44",
  "output_root": ".local/native-runs",
  "print_columns": {"print_1": "Hyd001"},
  "timeout_seconds": 180
}
```

Only the *characterised* `cmd-6.44` adapter boundary is enabled. The
`print_columns` map must cover every ordered S1 print ID exactly once. It is
**caller-asserted**, not an automatic proof of physical site equivalence.
Wrong profile, incorrect SHA-256, unprocessed ARR assets, unsupported
multi-ISA/loss/storm configurations and incomplete print mappings fail before
launch. Native files are neither bundled nor downloaded.

The adapter reuses the S0 fingerprinting, isolated staged-copy run directory,
generated CMD parameter writer, no-clobber capture, binary stdout/stderr,
timeout, source mutation checks and manifest inventory. It verifies S0
records again, reconciles effective parameters and source hashes against
the typed project, checks native diagnostic warnings/errors and requires a
*single complete* S1-inspected report with all requested columns, exact
horizon, native duration and timestep. A zero exit code without these
conditions is not a successful computation. Source `.par` is preserved,
not executed or overwritten; the staged effective `.par` is explicitly recorded.

For the observed CMD 6.44 clock convention, raw increments are 1..N+1
and the first native printed time is at one step, not the Python engine's
model-elapsed zero. The adapter preserves the original native increment,
time and discharge strings; the separately reported native physical-hour
axis is the *validated printed native time* without shifting or aligning it to
Python by assumption. Numerical comparison and scientific approval remain
separate. Native storage, loss internals and routing state are not available
from the supported printed output and are explicitly marked unavailable.

## Structured status and acceptance

The common outcome statuses are `computed_unvalidated`,
`invalid_input`, `unsupported_feature`, `unavailable_engine`,
`numerical_error`, `incomplete_output`, and
`native_execution_failed`. Every failure includes a reason code and never
produces substitute hydrographs. An isolated native capture manifest is
retained on failure when S0 has already created one.

CMD Python computation is a separately isolated complete event path within its
bounded typed-input domain: binary32/53 arithmetic, loss/source conversion,
ordered geometry and coefficient arithmetic, routing and distinct m=0
model/native target diagnostic views. The public typed model currently rejects
m=0, so the private dry-step qualification is not an accessible public feature.
Other unsupported cases reject without implicit fallback. The Python CMD
model-elapsed hour axis does **not** fabricate original one-based native time or
print tokens. Candidate states are computed Python values, not independently
observed native states. Exact ties/sub-print times and network conservation
are not accepted by this integration.

Ordinary tests use process stubs. Hosted CI never launches RORB.
See the [regression dataset](REGRESSION_DATASET.md) for recorded comparisons.
Native execution alone cannot establish Python equivalence or physical site identity.
