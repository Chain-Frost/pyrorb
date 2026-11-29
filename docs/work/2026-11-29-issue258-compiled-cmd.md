# Issue #258 — Workpack A, opt-in compiled CMD implementation

## Scope and interface

Requested starting main: `dcfd6942eefa8071220d67714df06ed5980f49e8`.
Refreshed base: `4911c83d7ee23d9dffadd39b66ca0889fa20073b` (unrelated #259 export merge).
Reference geometry, bounded power, routing, loss preparation and the default
`python-cmd/cmd-6.44` engine remain available and unchanged in ordinary execution.
No engineering-v1 substitution, native/scientific campaign, ledger change,
default switch or publication.

Install explicitly: `python -m pip install -e ".[compiled]"`.
Numba 0.65 is the initially selected compiler family (metadata lists CPython
3.11–3.14); Windows and endpoint wheel qualification remains outstanding.
The ordinary installation does not import or depend on Numba or NumPy.
The JIT uses no fastmath, parallel threads or persistent machine-code cache,
avoiding stale caches of imported reference constants.

Agent B contract (posted on #258): `execute_loaded_engine(...,
cmd_implementation="numba", detailed_cmd_diagnostics=False, prepared_cmd=prepared)`.
The same keywords are exposed by `run_engine_project` for explicit API testing.
Reference is the default; the compiler is not a new engine/profile. Compiled
requests fail explicitly if the optional runtime is missing or JIT disabled,
or if detailed candidate histories are requested. The shared model adapter,
precomputed geometry, source/branch/print order and physical clocks are retained.
The outcome effective inputs identify the implementation and Numba, NumPy and
llvmlite distribution versions. B must bind these into new execution/checkpoint
identity before compiled Monte Carlo use; do not alter or resume the historical
#148 runtime identity under a different implementation. Warm each worker once.
No compiled detailed history report is fabricated.

## Arithmetic

The bounded power polynomial uses the same constants, p53 operation sequence,
integer branches, early-zero and range guards. For admitted stored binary32
operands, the intermediates are well within ordinary binary64, so individual
binary64 operations implement the specified p53 rounding; explicit binary32
stores preserve normal-only versus gradual-underflow boundaries, including the
normal-only rounding threshold just below the smallest normal. The normalization
threshold and signed magic table index are equivalents of the reference word
operations. No general-purpose pow or different solver.

Compact reaches retain full Q/S arrays, incoming series, coefficients and
membership; they do not allocate per-sample State, StepRecord or CandidateRecord
objects. The alternating candidate update, strict budget, zero carry,
linear live p53 carry, terminal copy and failure class remain. For compiled
arithmetic errors other than iteration-limit failure, detailed sample context may
be less specific than the reference. Preparation keeps both loss models, exact
crossing metadata and original wet/dry horizon, using ordered p53 operations
rather than Fraction allocation per bin. Existing prepared geometry is reused;
typed input adaptation/serialization and result materialization still cost time.

## Preliminary measured evidence, not full-product acceptance

Direct HTTPS git checkout failed at DNS resolution. Six reference source blobs
were recovered via authenticated GitHub and verified locally against their Git
blob SHA-1s (precision 5ef00de, power 9c80783, models f6b046b, geometry 8cdb5bb,
preparation d2c9634, routing 3569823). A separate Linux CPython 3.13.5 scratch
checkout with NumPy 2.3.5 and Numba 0.65.1 exercised the candidate kernel and
shared network dispatch. This is not a complete repository checkout, public
corpus run, installed-wheel run or hosted acceptance.

- 2,600 stored power combinations, including 506 matching numerical refusals;
  exact equality for all successful outputs. Six normal-store boundary controls
  matched.
- Authored 11-source/17-reach/two-print network, 24 wet bins and 201 inclusive
  samples: 12 events, 11 successful and one matching numerical refusal.
  Full preparation records, every successful reach Q/S ordinate (75,174),
  print membership/order and outlet exactly equal. Both IL/CL and IL/RoC,
  linear/nonlinear, dry events and terminal copy included.
- Reference preparation/routing for the same 12 events: 6.090 s; compiled mixed
  first-use execution after power warm-up: 1.543 s. Profiling one reference
  positive event: 2.627 s instrumented, 2.046 s cumulative bounded_power,
  1.043 s nearest_binary. Do not compare profiled and unprofiled rates.
- Warm single-worker 1,000 already-constructed events, fixed geometry, varied
  depths including linear edge cases: 1.1165 s, 900 completed and 100 numerical
  refusals, 806.1 completed/s. First variant with reference Fraction boundary
  stores achieved 641 completed/s. No multiprocessing, full product overhead
  or 800k benchmark is claimed here.

Reproduce optional tests with
`python -m pytest tests/test_cmd_compiled.py tests/test_cmd_engine.py -q`
in an authenticated checkout with the extra. The regression test reuses the
existing source-hashed public probe parser and register (50 CMD-eligible
cases plus the separate file-backed code-11 diagnostic case) and compares
full hydrographs, physical times, site identity, zero-flow peak convention,
exact inclusive/trapezoid volumes, diagnostic flows and statuses.
Run the existing `repo-scripts/cmd_public_probe.py` and quality checks too;
do not modify reference data or tolerances.

Opt-in `python repo-scripts/benchmark_cmd_compiled.py --events 1000` measures
already-constructed nonlinear events and counts explicit refusals separately.
Its source/installed-wheel execution on target Windows, actual 50+1 corpus
comparison, Ruff/Pyright/full source tests, independent review and exact
candidate evidence remain required. Agent C owns the integrated multiworker
800,000-event target with sampling and durable checkpoint overhead.

### Exact numerical source follow-up

The initial PR #263 numerical module and shared-routing blob identities
`65fe491434fb9fb95ece6eda0232ac579b76932b` and
`6db07584d0fdcb09c0f1b02950c259ad6aec2471` were verified in the isolated
Linux scratch directory before a new direct `compute_compiled` run. First
compiled call (compilation included, imports excluded): 1.9445 s. Twelve
all-nonlinear events: all completed, 82,008 reach Q/S ordinates, 24 full
physical print hydrographs and all preparation records exactly equal.
Separate positive-flow 25-sample m=0 and m=1 controls: 850 Q/S ordinates
each exactly equal; both completed. Warm 2,000-event all-nonlinear batch:
2,000 completed, zero refusals, 2.28242 s, 876.26 completions/s. This uses
fixed geometry and authored already-adapted events, not complete product
execution; neither multiplication by worker count nor the 800k target is
claimed as measured. The follow-up removes one unused lint directive in the
numerical module without changing arithmetic.

Agent B and C coordination in #258 confirms single-threaded numerical kernels
and retained prepared-model interfaces. C owns propagation of explicit
implementation and dependency/runtime identity through B's shared dispatcher,
ledger, resume and representative replay. The first normal hosted Windows
3.11 job (46244501155) stopped on five Ruff findings before format/type/test/
wheel checks; the follow-up addresses these without weakening quality rules.

Same 12-event all-nonlinear workload, warmed JIT and identical geometry,
reference preparation/routing 6.40587 s; compiled preparation 0.002504 s,
compiled routing 0.012236 s, combined 0.014740 s (434.6x for this small
paired numerical workload, not a product-path speedup). All site hydrographs
exactly equal. Linux dependency versions also include llvmlite 0.47.0.
Normal Windows run 46244762308 passed repository checks and Ruff lint, then
reported exactly two format changes, applied in the next commit. Full type,
test and wheel checks were not reached in that run.

### Target-host receipt and portable follow-up

The independent [target-host receipt on PR #263](https://github.com/Chain-Frost/pyrorb/pull/263#issuecomment-7254841199)
records Windows 10 Pro build 19045, Ryzen 7 7700X, CPython 3.14.6,
Numba 0.65.1, NumPy 2.4.6 and llvmlite 0.47.0. Installed-wheel
benchmark at 47d85bd931e1a8b2a72387cfd506d2c5ff42b364: 10,000/10,000
completed, no refusals, 10.26061 s, 974.60/s; first positive event
2.19957 s including compilation, excluding imports. Source tree and
benchmark were unchanged at test-only follow-up 275c53dae2db12bf80bd75043c60bd12b07e0f26.
Wheel SHA-256 3754129d7cd16a774b3f6a1be5275bce62dc684c27b4f3dba12ccc9165df2da1;
package-code-v1 SHA-256 94174ca0f238122c1abb357975f6adf78be82d6b8457bd7d2d37ad4a125c8d5a.
The same isolated Python 3.14 installation passed all 50 public CMD
cases plus the separate code-11 case (37.90 s); all asserted full series,
clocks, peaks, first-peak times, volumes, taps and statuses matched exactly.
Full-index preflight verified 254 files. This is the local agent's verified
receipt, not a new run by the cloud agent. No duplicate target-host numerical
benchmark is required. Combined product throughput remains C's responsibility.

Normal Windows 3.11 CI run 46255106105 passed repository, Ruff and strict
Pyright checks, then failed 24 pre-existing multisite fault-injection
tests because the reference adapter unnecessarily passed the new compiled
keyword to the existing executor. The follow-up restores the original
reference call signature and restricts compiled-import refusal translation
to explicit compiled requests. No arithmetic or benchmark changes.
A new fail-closed test simulates missing compiled support without disabling
reference execution. A bounded PR #263-only step in the existing Windows
quality workflow runs the compiled source and exact installed-wheel tests on
Python 3.11 in a clean environment after ordinary quality. Remove this
temporary step before integration; no permanent additional CI lane, extra
hardware benchmark or 800k scientific run is authorised. Reverify the
updated dispatcher in the integrated candidate; retain the 3.14 benchmark
as evidence for the identical numerical kernel, not the new package hash.

## Workpack A acceptance and transfer — 29 November

Workpack A standalone implementation acceptance is complete. The temporary Windows 3.11 compiled check originally failed because its isolated environment did not install the already pinned optional CATG test dependency. The only fix in `cf7b592636eeed7aac8fae6a359ef03c8c718827` was to install requirements-catg.txt in that environment. Exact-head [quality 46257178684](https://github.com/Chain-Frost/pyrorb/actions/runs/46257178684) succeeded: 1,980 ordinary source tests passed with four expected skips, normal source and installed-wheel CMD gates passed, compiled source group 51 passed in 79.52 s, compiled isolated wheel group 51 passed in 78.30 s, zero skips in both compiled groups. Python 3.11.9 Windows, Numba 0.65.1, NumPy 2.4.6, llvmlite 0.47.0; pip check passed. Package-code-v1 SHA-256 b4af3814e6a30f4d0345724d20930d297eb43f77a46e761d1967a8e760765706 for both source and installed runtime; wheel SHA-256 dae46a364864a3181791e1d3c990eb9bb717ea4029a94854c8445045d0283944. Independent review of cf7b592 found no major issues.

Retain the existing target Windows 3.14.6 10,000-event numerical-only benchmark (974.60 completions/s; zero refusals) and 50+code-11 installed-wheel exact comparison receipt. No standalone benchmark repeat. Remove the temporary PR-263-only step after qualification, restoring the exact ordinary workflow from main. This cleanup and receipt do not change any package or numerical source blob. Combined #264 owns integration/actual end-to-end 800,000-event acceptance, review, and performance corrections. No separate merge, release or scientific-stage launch.

## Final acceptance and integration handoff

The final cleanup head 88334be7edba7c0f112fef9aa0ba8e478c3011f5 passed [normal CI 46258123995](https://github.com/Chain-Frost/pyrorb/actions/runs/46258123995); the earlier isolated compiled acceptance and target-machine numerical receipts remain valid for their exact revisions. This cleanup is already an ancestor of [combined PR #264](https://github.com/Chain-Frost/pyrorb/pull/264). The owner accepted the integrated baseline 800,000-event benchmark at 966.069 s under [#258](https://github.com/Chain-Frost/pyrorb/issues/258#issuecomment-7255351188); remaining throughput/storage investigations are deferred to [#265](https://github.com/Chain-Frost/pyrorb/issues/265). This final work-record-only receipt supports formally merging the component PR into the integration branch. Retain the reference CMD default; no numerical code change.
