# S7 Monte Carlo effective-event execution boundary (#149)

For independent gauge or regional checks, [compare persisted outputs with external flood quantiles](FFA_COMPARISON.md).

**Status — 5 December 2026:** the bounded #151 plan/prepare/run/frequency/replay path and #322 in-memory Python execution, shared CMD preparation, native saved execution and opt-in #189/#190 conventions are released. **Software acceptance only**: native statistical equivalence and engineering/annual flood-frequency interpretation remain separate. [#146](https://github.com/Chain-Frost/pyrorb/issues/146) owns sampling; [#147](https://github.com/Chain-Frost/pyrorb/issues/147) weighted results; [#145](https://github.com/Chain-Frost/pyrorb/issues/145) adopted probability policy. Reuse the [existing #119 runner](PROJECT_BATCH_MVP.md).

The [bounded K4 comparison](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7397314654) completed using the released reference implementation, with statistical compatibility inconclusive and engineering/annual applicability unqualified. See [STATUS.md](STATUS.md) and the [independent review](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7431722911). The paired fixed-loss workflow below is integrated in #355, with combined quality and publication still pending at this checkpoint.

## Run a Python simulation in memory

Use `simulate` with the same JSON plan specification used by `plan`. It reads the project,
source rainfall and temporal patterns, generates the draws, routes bounded chunks, and
returns per-site weighted AEP estimates, coverage and event status counts as JSON on stdout.

```powershell
python -m pyrorb.monte_carlo_execution simulate project.json spec.json --ifd ifd.csv --patterns patterns.csv --arf-region "South-West Western Australia" --dry-tail-min 120 --aep 0.01 --aep 0.02 --workers 4
```

The stored project selects the engine. Use `--engine python-cmd` or `--engine python`
for an explicit selection. Each engine uses its own storm preparation and the existing
routing and frequency implementations. Input source files belong under the specification
directory. In Python, `simulate_mc(...)` returns the report dictionary. Exact frequency
curves retain one compact peak record per draw and site. The number of full storms and
hydrographs in flight is bounded by the chunk size and worker count.

By default the run writes no intermediate files. For storm debugging, add
`--retain-request effective.jsonl` in the source directory. A background thread writes the
canonical effective request in order while the workers route. Its bounded queue applies
backpressure if storage falls behind, and the call waits for validation and propagates writer
errors before returning. The retained request can subsequently be used with `run`.

For a job that must resume after interruption, use the saved `plan`, `prepare` and
`run` workflow below from the start. Checkpoint writes run on a background thread and
`run --resume` verifies and reuses the durable prefix. The same selected-engine, weight
and incomplete-probability rules apply in both workflows. An incomplete frequency report
is still returned and the CLI exits with status 2.

## Opt-in imported-IFD RORBwin frequency convention

Use `--native-frequency-metadata metadata.json` in place of `--aep` with
`frequency` or `simulate`. The latter requires metadata for the exact plan
the simulation prepares. The equivalent Python argument is `native_metadata`
on `write_mc_frequency` and `simulate_mc`. Load a sidecar with
`read_native_frequency_metadata` from `pyrorb.monte_carlo_native_frequency`.
The existing `--aep` commands still select the weighted step estimator for
its admitted populations; native areal sampling requires the explicit sidecar
policy and is not admitted to standalone weighted or representative selection.

```powershell
python -m pyrorb.monte_carlo_execution frequency project.json effective.jsonl ledger.jsonl result --native-frequency-metadata metadata.json
```

The sidecar contains these fields. Obtain anchor labels, AEP fractions, and
finite sampling edges from independently bound source metadata.

| Field | Value |
| --- | --- |
| `result_policy_id` | `rorbwin-6.52-imported-ifd-frequency/1` |
| `plan_sha256`, `sample_population_id` | Evaluated plan digest and its sample population digest, or JSON null for the latter when the request omits it |
| `scenario_id`, `duration_min`, `physical_site_id` | One request population and the model's single print ID |
| `ifd_sha256` | Original IFD source SHA-256, registered in the request |
| `samples_per_division` | Configured positive integer count common to every division in the evaluated revision |
| `anchors` | Array of objects with `source_label` and `aep`, containing the original end and interior anchors in source order |
| `divisions` | Array of objects with `stratum_id`, `frequent_aep` and `rare_aep` in frequent-to-rare order, with a common edge between adjoining divisions |

All probabilities in the sidecar are fractions. Supply source labels and
bound fractions from the imported input, including both outer anchors. The
reporter checks the division counts, finite allocation, sample probabilities,
plan, IFD digest and scope. For native areal sampling the existing verified
request context binds the original anchor labels and probabilities. Legacy
sidecars distinguish verified BoM sources from caller-supplied anchor metadata.
The same-ledger weighted comparison is a diagnostic, not native weighting.
Use a complete verified ledger of successful peaks.
Zero peaks stay in the denominator. An incomplete or unsupported population
fails before reports are retained.

JSON includes the sidecar values, omitted outer targets, the threshold grid,
native per-division contributions, reliability bounds and the weighted step
estimates for the same ledger and interior targets. CSV lists each threshold
and its division contributions. The text table uses `*` for targets outside
the native reliability range. Interpolated ordinates have no native
representative-event selection. Annual applicability remains unassessed.
[Scope and admission evidence](https://github.com/Chain-Frost/pyrorb/issues/190#issuecomment-7377459848)

## API and CLI

The public API in monte_carlo_effective provides MCRequestHeader,
MCPopulation, EffectiveMCEvent, write_effective_request,
validate_effective_request and materialise_arr_sample. The last function
transforms an **already sampled** BoM gross depth, exact TP source ordinal,
rainfall AEP and storm IL into pervious IL/CL explicit ProjectEvent overrides.
It uses the existing ARR2019 published ARF calculation exactly once. Its
preburst policy is explicit (none, complete_storm, subtract_reject, subtract_clamp);
a positive preburst is never silently subtracted twice. It does not draw
random numbers, interpolate IFDs, assume a source CDF or extend the valid
ARF domain.

The public API in monte_carlo_execution provides execute_mc_request,
summarise_ledger and replay_mc_event. These call the established prepared
iter_project_events and the standard report/export layer, not a second
numerical engine. The Decimal request routes through `python-cmd` or a configured `rorb-cmd` using the same saved draws. On a checkout or release containing #311, the bounded production independent pathway uses effective schema v5 and ledger schema v4 with `python/engineering-v1`. Research schema v4 remains non-production. Incompatible requests/engines refuse without fallback.

For native routing use a hash-pinned, file-backed CMD project and the existing [native configuration](ENGINES.md).

```text
python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --engine rorb-cmd --native-config native.json
```

Each draw writes its effective storm and losses to a separate package. The adapter launches RORB_CMD once per new draw and reads the mapped native hydrographs. Native ledger schema 5 records each package and capture manifest, the package digest and native output digest. Supply the same configuration identity for resume, inspect, frequency, extension and representative replay. Resume reuses checkpointed outcomes. Replay launches the selected native engine again.

For generated engineering MC, store the explicit `python/engineering-v1` selection in the project before `prepare`, or call `prepare_saved_sample_plan(..., selection=EngineSelection.for_engine("python", "engineering-v1"))` in Python. The CLI `prepare` honours the stored project engine. The expanded package also supports the explicit `python/conservative-theta-64-v1` candidate through the same direct-bin preparation and saved/streaming workflow; preserve the selected profile in routing and reporting, and never substitute it for an existing saved profile. Prepare a **new** effective request from the existing exact plan and sample files; `run`, `inspect`, `replay`, `frequency` and `extend` use the same explicit independent engine (or stored choice) and default reference implementation (or the explicit ordinary engineering
Numba backend described below), not the optional CMD Numba backend. The admitted ARR2019 domain is uniform, fully pervious, one-ISA/burst IL/CL, with no preburst or supported fixed/ratio complete-storm prefix. Schema v5 binds direct gross bins, source/model/grid, original draw/weight tokens and full losses; ledger v4 binds its profile. Existing requests/ledgers remain as stored. No silent migration, new draw, clipping or reapplication of losses. See [#311's bounded production evidence](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-02-issue295-direct-engineering-forcing.md).

CLI, with one existing project and a fully materialised request:

    python -m pyrorb.monte_carlo_execution validate effective.jsonl
    python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --engine python-cmd
    python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --resume
    python -m pyrorb.monte_carlo_execution inspect project.json effective.jsonl ledger.jsonl
    python -m pyrorb.monte_carlo_execution replay project.json effective.jsonl ledger.jsonl sample-1 selected-event

### Preparing an ARR preburst for saved draws

Copy the [synthetic preburst configuration](../examples/mc-preburst-config.json)
and its [ARR2016 TXT](../tests/fixtures/arr/2016-era-synthetic.txt) into
the effective request directory with the original IFD and TP files. This
example uses the synthetic 60-minute plan and 30-minute burst increments.

```sh
python -m pyrorb.monte_carlo_execution prepare project.json study.plan.json study.samples.jsonl complete.jsonl --ifd bom-source.csv --patterns source-increments.csv --arf-region "South-West Western Australia" --dry-tail-min 120 --preburst-config mc-preburst-config.json
python -m pyrorb.monte_carlo_execution run project.json complete.jsonl complete-ledger.jsonl --engine python-cmd
```

The equivalent API is `prepare_saved_sample_plan(..., preburst_config_path=path)`.
`table_aep_percent` explicitly selects one fixed ARR column for the entire
plan duration. Each trial retains its own sampled rainfall AEP, burst
depth, TP, weight and full storm IL. The default supplied-source
configuration uses median (50th-percentile) complete-storm preparation.
Under empirical scaled storm IL the plan has already multiplied the
sampled CDF ratio by its specified median IL before saving the draw.
Choose `as_exported_depth` for the table depth in mm, or
`ratio_x_areal_reduced_design_depth` for the source ratio multiplied by
each event's once-reduced burst depth. The supplied temporal profile must
match the burst timestep; zero-percent bins represent dry gaps. A positive
prefix advances the burst start. A zero preburst leaves its clock at zero.
The engine receives the complete sequence and applies sampled storm IL and
fixed project CL continuously. Config and ARR source hashes are pinned.

For explicit no-preburst use `{"loss":{"mode":"project_il_cl"}}`. Omitting
the configuration preserves historical PB=0 replay. For reduced burst IL
select `legacy_source_depth_burst_only` or `legacy_ratio_areal_burst_only`
with `arr_txt` and an explicit `excess_policy`. With `reject`, an invalid
reduction refuses the complete request. With `clamp_burst_il_to_zero`, all
draws remain and omitted prefix excess can change storage and routing.
Use `summarise_preburst_clamp(request_path)` from `pyrorb.monte_carlo_effective`
for the affected count and fraction and the maximum and total omitted depth.
Each clamped request row records its floor flag and omitted depth. The
execution ledger pins the population totals in its header. Gross PB minus IL alone
does not determine runoff when CL applies.

For a materialised event from `iter_effective_events(request_path)`,
`build_mc_tuflow_rainfall(event)` from the same module exposes represented
gross depths and clock edges to the [existing TUFLOW writer](TUFLOW_RAINFALL_EXPORT.md).
Each engine applies its own loss timing. The fixed source-cell policy is
a conditional sensitivity: `frequency` refuses annual flood AEP output.
Sample-specific ARR preburst interpolation, native default GSAM/Jordan
ordinates and native MC loss equivalence require separate evidence.

### Explicit compiled engineering execution

For admitted ordinary natural-reach `python/engineering-v1` events, use
`--reach-implementation numba` for `simulate`, `run`, `inspect`, `frequency`,
`replay` and `extend` (API keyword `reach_implementation="numba"`). The
optional compiled extra is the same as for CMD; do not also select compiled
CMD or the conservative profile. Serial and process workers are supported;
thread mode is refused. The original sample plan and effective request
schemas are unchanged. The compiled ledger binds the implementation and
runtime identity and refuses mismatched/unavailable execution or resume;
reference remains the default with its previous ledger identity. This uses
the existing solver, not a separate Monte Carlo routing implementation.

### Explicit compiled CMD execution

Install the optional acceleration extra (`pip install 'pyrorb[compiled]'`, or
`pip install '.[compiled]'` in a source checkout). The engine/profile remain
`python-cmd/cmd-6.44`; the reference implementation remains the default.
The explicit `--cmd-implementation numba` choice uses compact CMD diagnostics
and complete physical site hydrographs, without silent fallback.

```sh
python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --cmd-implementation numba --workers 4 --chunk-size 64 --checkpoint-batch-size 256 --timings
python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --cmd-implementation numba --workers 4 --resume
python -m pyrorb.monte_carlo_execution inspect project.json effective.jsonl ledger.jsonl --cmd-implementation numba
python -m pyrorb.monte_carlo_execution frequency project.json effective.jsonl ledger.jsonl frequency --cmd-implementation numba --aep 0.01
python -m pyrorb.monte_carlo_execution replay project.json effective.jsonl ledger.jsonl sample-1 selected-event --cmd-implementation numba
```

Supply the same implementation and optional wheel artifact to all operations,
including `extend`. Compiled checkpoints bind implementation, Numba/NumPy/llvmlite
versions, Python version, OS and machine architecture; workers independently
compare those identities. Reference checkpoints retain their header shape.
Retained ledgers still require their original code/wheel; never migrate #148 intake.
Compiled representative replay returns full hydrographs without reference-only histories.

API: `execute_mc_request(..., cmd_implementation="numba", workers=4)` and
`replay_mc_event(..., cmd_implementation="numba")`. For the existing injected
frequency reader use `functools.partial(iter_verified_mc_results, cmd_implementation="numba")`.
Spawn workers require a guarded Python entry point. Only the parent writes the ledger.

The optional `--worker-mode thread` (API `worker_mode="thread"`) is restricted
to explicit `numba` execution; `process` remains the default. One worker uses
the serial path. Thread workers share only the immutable validated project
snapshot; each has its own Decimal context and prepared caches. Both modes
use the same bounded ordered consumer and checkpoint writer. Worker mode does
not change the engine/profile, persisted schema or resume identity. Choose
worker counts within the available physical resources; no nested numerical
thread pool is added. Target-host performance qualification remains separate.

### Extending an immutable B plan without discarding earlier event work

After B creates an explicitly extended plan (using its `SamplePlan.extend`
and `write_sample_plan` API), materialise that revision into a **new**
effective request with `prepare`, then run:

```sh
python -m pyrorb.monte_carlo_execution extend project.json original-effective.jsonl original-ledger.jsonl extended-effective.jsonl extended-ledger.jsonl --engine python-cmd
python -m pyrorb.monte_carlo_execution frequency project.json extended-effective.jsonl extended-ledger.jsonl extended-frequency --aep 0.01
```

By default, `extend` synchronises each record to disk. Set `--checkpoint-batch-size N` or pass `checkpoint_batch_size=N` to `extend_mc_execution` to synchronise groups of N records. N must be a positive integer. Larger groups reduce the number of disk synchronisations and increase the amount of work that may need replay after interruption. The final partial group is always flushed on success. A batch size of one preserves the original extension policy.

The extension operation requires the new plan's original
`sample_population_id`, explicit `parent_plan_sha256`, unchanged
policy/IFD/TP source SHA-256, rainfall domain, stratum identities/masses,
project source, engine/profile and package revision, with only **increased**
per-stratum allocations. It compares the full retained effective input
of each previously computed logical sample **excluding old
`stratum_size` and `probability_weight` only**. A temporary SQLite
index retains earlier scalar peaks and error statuses on disk without
keeping full Q arrays in memory. Previously completed events are
reused only when their computation-input hashes agree; new events
are routed through the existing prepared iterator. The original
ledger is never modified.

**Every old event's weight is recalculated** as the current full-plan
`w_h/n_h(new)` and rechecksummed into the new ledger, and the C estimator
must use the new complete planned allocations. Changing source,
policy, original draw, loss, routing, effective-event identity,
stratum mass or parent revision **rejects** reuse. This differs from
`--resume`, which permits only the exact **unchanged** request/checkpoint
prefix. An interrupted extension may be resumed with ordinary
`run --resume` on its new ledger (which reroutes any uncompleted
members rather than silently applying old weights). The tests compare
extended reused results to complete fresh execution of the same
effective events.

Checksum chains and independent file digests are integrity safeguards,
**not signatures**. Qualification of any retained computation still
requires the appropriate engine, source and native acceptance evidence.

The last command exclusively creates selected-event.json, selected-event.csv
and selected-event.txt, retaining the full ordinary hydrograph, time and
project/engine provenance.

## Provisional B → E → C text-file workflow

The #146 sampler and #147 results module are now incorporated into the
**#151 software admission**. The same CLI exposes the complete sequence
without copying either implementation:

```sh
python -m pyrorb.monte_carlo_execution plan mc-spec.json study
python -m pyrorb.monte_carlo_execution prepare project.json study.plan.json study.samples.jsonl effective.jsonl --ifd bom-source.csv --patterns source-increments.csv --arf-region "South-West Western Australia" --dry-tail-min 120
python -m pyrorb.monte_carlo_execution validate effective.jsonl
python -m pyrorb.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --engine python-cmd
python -m pyrorb.monte_carlo_execution frequency project.json effective.jsonl ledger.jsonl study-frequency --aep 0.01 --aep 0.02
python -m pyrorb.monte_carlo_execution replay project.json effective.jsonl ledger.jsonl "mc:..." selected
```

`plan` delegates directly to B's **one** sample-plan schema and immutable
JSON/JSONL writer; `prepare` reads B's *persisted, validated* samples with
no RNG, uses B's already z-interpolated gross rainfall depth and the
published once-only ARR ARF, and checks source IDs/order and original BoM
IFD/TP hashes. Source files must lie within the output request's directory
so the effective manifest can pin safe relative paths. The first
integrated subset admits original BoM **depth in mm** (not inferred
EY/ARI/intensity conversion), fixed original kc/m/continuing losses,
a pervious one-ISA model and **zero preburst** for historical requests.
New ARR preburst preparation for this subset is described below.

The effective header includes the *full* original per-stratum planned
allocation, including count-zero strata, source-plan revision and the
separately named rare/frequent unmodelled masses. Positive-weight
failures are retained. A count-zero stratum contributes unresolved mass,
not a fictitious zero hydrograph.

`frequency` passes **verified** per-event physical peaks and explicit
planned weights to the single C/#147 estimator. It writes a streaming
CSV of the **actual attained weighted peak groups** plus compact
JSON/text per-site/duration coverage and requested fraction-AEP quantiles.
It does not implement quantiles itself. **Missing positive weights and
unmodelled probability tails cannot become a complete flood-frequency
curve.** Non-complete results return exit code 2 while retaining
diagnostic output. The complete C method and independent F review
remain separately owned.

The actual B→E→C source-backed integration test exercises the staged
sampler, saved source plan, effective-event routing, weighted incomplete-tail
results and selected replay. Exact-head source/isolated-wheel CI receipts
are tracked on PR #161. These checks qualify software behaviour only,
not native RORBwin behaviour or hydrological acceptance.

## Streaming effective event request (not B's plan)

One newline-terminated JSON header record (schema v3) contains:

- format = python-runoff-routing-mc-effective-events; schema_version = 3
- plan_sha256: original immutable #146 plan content hash
- policy_id: selected versioned statistical/materialisation policy
- source_files: original input paths relative to this request and exact SHA-256
- populations: each scenario_id, duration_min, modelled_mass and explicitly split rare/frequent missing-tail mass
- strata: every planned scenario/duration/stratum, original probability mass and allocation count (including zero)
- event_count: exact total expected source records
- preparation_model_sha256: SHA-256 of the canonical complete RunModel
  serialisation used to materialise the effective storms, including
  catchment geometry/areas, fixed routing kc/m and loss parameters.
  Execution validates this hash against the selected project **before
  routing or opening a ledger**. Neither an engine choice nor an
  otherwise compatible but altered project may silently replace it.

#146's currently generated sample IDs contain colons, whereas the existing
#119 event contract admits a narrower ASCII identifier. The execution adapter
preserves the **original B sample_id verbatim** and uses a separate stable
ProjectEvent event_id: an already-legal sample ID can be used unchanged;
otherwise the engine ID is mc- followed by the SHA-256 of the UTF-8 sample ID.
The checkpoint stores **both IDs**. No sampling identity, source TP EventID,
physical print_id or source ordinal is substituted, and plan extensions
preserve both logical and engine IDs for unchanged samples. Human-readable
policy/scenario/stratum IDs may include separators such as / or : and
remain bounded trimmed/control-free text.

Each following newline-terminated JSON record contains sample_id, scenario_id,
duration_min, stratum_id, stratum_mass, stratum_size,
probability_weight, original_tp_id, original_tp_order,
rainfall_aep_percent, gross_depth_mm, arf_factor, storm_initial_loss_mm,
preburst_depth_mm, loss_policy and event. A conditional request also records
`preburst_cell` with the source hash, table AEP, percentile, exported
depth, ratio, selected basis and optional profile. An explicitly floored
conditional row also records its clamp diagnostics. All noninteger numbers are
exact decimal strings. The event is the existing explicit project event
with the separate deterministic legal engine-event ID, storm with complete percentages/horizon/
subarea depths, and explicit effective initial and continuing losses. The
subarea depth includes represented preburst for complete storms. The
record carries full sampled storm IL for these events. No second project JSON schema is introduced.

For example, a stratum of mass 0.1 with 100 sampled events has
probability_weight 0.001 for **each** event. The request must contain all
100; neither missing members nor new allocations are silently ignored.
Separate populations preserve probability mass for each duration/scenario;
unmodelled tails (modelled_mass < 1) remain explicit and are not
renormalised. All originally sampled TP IDs and source-order ordinals
are retained; physical print-site identities come from the verified
existing project. The exact sampled depth and loss are retained for replay. The source TP kind, region,
source AEP category and area bin are retained separately from the #146 TP conditional-bin ID.

**Deliberate narrower project restriction:** for this first supported MC profile,
point TP is accepted only below 75 km2 and areal TP at or above 75 km2.
RORBwin v6.52 describes this threshold as a recommendation which a user
may override, not a mandatory native rule. This software restriction is
not a RORBwin compatibility assertion. The sampled source IDs and TP
frequency categories are never replaced with an area-only category.
The explicitly optional `subtract_clamp` preburst policy is an
**experimental separate statistical choice**, not `monte-carlo-statistics/1`;
under that policy ID it is rejected rather than silently adopted.

The validator checks original source hashes, all population masses,
per-stratum allocations and weights, duplicate samples, exact 100% TP
percentages, original source IDs, duration/timestep consistency, one-time
ARF application, supported preburst representation, and effective initial
loss for the chosen policy. The execution
boundary additionally restricts the project to fully pervious single-ISA,
single-burst, IL/CL and fixed continuing/routing parameters. It does
not independently qualify the probability interpolation or sample
selection performed under B.

Compact Monte Carlo execution and extension omit the detailed CMD reporting dictionary,
including per-reach/per-step target views that the compact ledger never uses. They
retain the same numerical kernel, source and geometry checks, full physical print
and clock validation, status/peak identities and durable checkpoints. Ordinary
single/explicit-batch runs and representative-event replay retain full diagnostics.
A changed package revision still cannot resume an older revision's ledger.

## Compact checkpoint and resume

The ledger JSONL header binds the full effective-request SHA-256, prepared
canonical model identity, B plan
SHA-256, policy ID, original sources, project JSON/original-file hashes,
explicit engine/profile, running package-code fingerprint and optional
exact installed-wheel SHA-256. Every event record retains both sample and engine-event identity,
scenario/duration/stratum and **original weight**, effective-event hash,
effective-model hash, typed success/error diagnostics, all requested output
site IDs and, on success, the peak, index and physical time for each site.
A successful zero remains numeric zero; a failed/unsupported sample
retains its probability weight but has no fabricated peak or hydrograph.

**Ledger schema v3** includes a SHA-256 hash chain over *every* result
record, starting from the versioned header digest and continuing through
all site peaks, physical times, status, diagnostics, plan weights and
TP/loss/ARF provenance. Resume, inspection and selected replay verify the
chain, so accidental modification of an existing numerical result fails
even if the sample/plan identities still match. This is a **checksum, not
a digital signature**: someone who can replace all records can recompute
the chain. The CLI prints the complete-ledger SHA-256 for **independent
external retention**. `inspect --expected-ledger-sha256 HASH` verifies such
a separately retained SHA-256; independent scientific authenticity still
requires actual input/output custody and selected deterministic replays.
Earlier v1/v2 ledgers cannot be silently read as v3 checkpoints.
Likewise, older effective requests without a preparation-model SHA must
be re-prepared from their immutable B plans and original sources; the
adapter does not infer the missing identity from the project supplied
at execution.

The header and each configured batch of rows are flushed/fsynced; the final
batch is synchronised before successful return. Strict resume refuses a torn
final row; opt-in `--resume --recover-partial-tail` validates complete rows
and discards only an unterminated bounded final row. The project must have the same
canonical RunModel used at sample preparation: a change to kc, m, area,
geometry, source storm or loss parameters invalidates run/resume/replay/
extension and cannot silently reuse the previous ARF or routed peaks.
The common event runner consumes the exact validated `LoadedProject`
snapshot through an internal-only keyword rather than independently
reopening the project after checking the digest. This protects against
a source change in the window between opening a checkpoint and routing.
Native `rorb-cmd` does not accept this in-memory snapshot mechanism. The bounded executor binds Decimal schema v3 to `python-cmd/cmd-6.44` and production direct schema v5 to `python/engineering-v1`; incompatible engines and replay identities refuse.
Resume accepts **only a verified
unchanged prefix** of the same request and engine implementation. It
rejects changed plan/policy/source/engine code, mixed samples/weights,
truncated JSONL and duplicate events. A changed/extended #146 plan needs
a **new** effective request and ledger. An explicit `extend` operation can reuse identical event computations from
a separately verified parent ledger, rewriting all applicable weights for
the new plan revision. Extension is not silently emulated by `--resume`. A new
plan may preserve logical samples but change every affected stratum
weight (w_h / n_h).

Hydrographs are not accumulated across events in the ledger; ordinary
full Q is available by replay of any completed selected sample. Exact
quantile processing can consume compact per-event records without
imposing a lossy approximate quantile estimator. The validator currently
retains sample IDs and stratum counters, not Q arrays. This is a
small O(n) metadata cost; Q storage is bounded to individual in-flight worker events,
with compact result batches retained by the parent.

**A complete routed ledger is a software-complete run, not a frequency
curve.** Failed positive-weight events, missing tails and interrupted
runs are not reported as complete frequency estimates. #147 must consume
these exact weighted records and report its own completeness/quantile/
envelope policies; the CLI deliberately does not invent those results.

## Outstanding gates

- B/E/C source-backed integration, source identities, saved-draw materialisation,
  event results, weighted frequency, replay and explicit extension are
  implemented in the provisional software on main. Each subsequent numerical revision still requires its own
  exact-head CI and independent review receipts before merge.
- The supported engineering subset and `monte-carlo-statistics/1` policy
  remain distinct from native RORBwin qualification. Unmodelled tails,
  missing samples and positive-weight failures cannot become complete
  design-flood quantiles through reweighting or extra simulations.
- F/#150 retains separate source, statistical and named native/effective-input
  qualification. No broad GUI/native investigation is authorised.

Neither a green execution test nor this adapter closes parent
[#9](https://github.com/Chain-Frost/pyrorb/issues/9),
scientific rainfall qualification [#8](https://github.com/Chain-Frost/pyrorb/issues/8),
or the full CMD gate [#5](https://github.com/Chain-Frost/pyrorb/issues/5).

### Deterministic Decimal context

The E adapter preserves #136's Decimal-28 gross-increment, ARR ARF and
once-only adjusted-increment summation. B-sampled AEP conversion, 60-digit
sample/stratum mass and storm/burst IL arithmetic use a separate explicit
Decimal-60 context. Both contexts pin ROUND_HALF_EVEN and standard
InvalidOperation/DivisionByZero/Overflow traps, rather than inheriting
the caller's rounding or Inexact trap. Saved effective inputs and
mass/weight/once-only transformation checks therefore do not depend on
the Python API caller's Decimal context. Source tests cover deliberately
changed precision, ROUND_DOWN/ROUND_UP and enabled Inexact traps.


## Paired fixed-loss plans

Use an ordinary weighted sample-plan spec with `loss.mode` equal to
`fixed_storm_il` and an explicit `continuing` fixed parameter in `mm/h`.
The supplied list replaces those two numerical values; all other plan
inputs (sources, allocation, policy, routing parameters and seed) remain
fixed. The optional paired mode does not change ordinary `plan` or
`simulate` inputs.

```python
from pyrorb.monte_carlo_plan import create_paired_loss_plans

plans = create_paired_loss_plans(spec, [(10.0, 1.0), (20.0, 1.0), (20.0, 2.5)])
for case, plan in plans:
    print(case.case_id, case.initial_loss_mm, case.continuing_loss_mm_h, plan.draw_population_id)
```

For named cases use `LossCase("case-a", Decimal("10"), Decimal("1"))`.
Distinct names permit identical numerical pairs; duplicate identifiers
(including case-insensitive collisions) are rejected. Unnamed IDs derive
from the pair's exact decimal tokens, not its list position.

Text input uses an ordered JSON array of explicit records (decimal strings):

```json
[
  {"case_id": "a", "initial_loss_mm": "10", "continuing_loss_mm_h": "1"},
  {"case_id": "b", "initial_loss_mm": "20", "continuing_loss_mm_h": "1"},
  {"case_id": "c", "initial_loss_mm": "20", "continuing_loss_mm_h": "2.5"}
]
```

```sh
python -m pyrorb.monte_carlo_execution plan spec.json new-cases --loss-cases cases.json
```

The new directory has one ordinary plan/sample ledger pair per case and an
ordered `index.json` recording case, draw population and case plan/population
identities. No existing directory is adopted. A partial write has no completed
index. For each record, use the existing `prepare`, `run`, `frequency` and
`replay` commands with that case's own project configured for the selected CL
(and the adopted numerical storm IL); use the same rainfall sources, routing
model and preburst convention. The saved plan controls storm IL; existing
preparation applies any preburst adjustment exactly once. Do not swap
case plans, projects, effective requests or checkpoints. Correspondence
is through common draw ID/stratum/index in the saved plans, not a common
routed event ID. Reordering or adding other cases retains existing plans.

For example, after creating the project for case `a` with IL 10 mm and
CL 1 mm/h (and the same routing parameters), prepare and route using the
ordinary saved workflow. Here the request is in the parent directory of
the rainfall sources, so their relative paths remain valid:

```sh
python -m pyrorb.monte_carlo_execution prepare project-a.json new-cases/case-a.plan.json new-cases/case-a.samples.jsonl effective-a.jsonl --ifd ifd.csv --patterns patterns.csv --arf-region "South-West Western Australia"
python -m pyrorb.monte_carlo_execution run project-a.json effective-a.jsonl ledger-a.jsonl
python -m pyrorb.monte_carlo_execution frequency project-a.json effective-a.jsonl ledger-a.jsonl frequency-a --aep 0.01
```

Repeat with each record's own project and filenames; no case is added
implicitly. The same plan also works with the maintained resume and replay
commands.

The [engineering campaign example](ENGINEERING_WORKFLOW.md) demonstrates
the full composition including separate case projects, reports and actual
representative replays. Cases route through the existing executor with
its usual worker, chunk, resume, refusal and coverage semantics. This is
fixed-loss sensitivity, not a stochastic median-loss input, native
qualification, or an annual flood-frequency acceptance.
