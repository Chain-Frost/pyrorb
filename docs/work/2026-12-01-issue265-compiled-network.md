# #265 PERF-B — compiled ordered CMD network (draft candidate)

Refs #265; #258 remains closed. Owner-approved new optimisation. Baseline
main 8afedb6dabc3a87675e9570ea1261e08780cb7d0, integration base
56f94c31b26b92af8d7b38f842a4a734ac46d1e7. No change to CMD profile,
reference default, selected optional dependency, project dispatcher, checkpoints,
event sampling or native/scientific acceptance.

## Implementation

The existing reference routing remains readable. The explicit compiled path
builds a bounded (32-entry) immutable topology plan keyed by ordered control
codes and source count. Every event binds its actual reach coefficient triples,
timestep, exponent and horizon; no hydraulic state, geometry signed zero or
loss state is cached. The topology encodes original ordered additions, reach
invocations, branch membership, print and outlet row identities. Native numeric
buffers are owned by a single event. Each reach scans the complete incoming
hydrograph for its residual budget before invoking the same alternating or
linear algorithm. Reach kernels now write into preallocated full Q/S rows.
Copies and confluences retain the binary32 stores, live binary64 carry,
iteration limits and explicit refusal. One Python-to-Numba network call,
rather than per-reach/per-addition calls; box each output row only at the
existing immutable result boundary. No fastmath, new numerical method,
new dependency, event batching or new threads. Source preparation is unchanged.
Existing code-11 and compact-report boundaries are retained.

## Measured scratch evidence

Linux x86_64, AMD EPYC 9V74, four CPU cgroup quota, CPython 3.13.5, NumPy
2.3.5, Numba 0.65.1, llvmlite 0.47.0, one numerical execution thread.
Git HTTPS failed DNS; archive retrieval also unavailable. Seven actual base
files were fetched by authenticated GitHub, reconstructed and verified with
git hash-object: compiled d991d3715791e87117068841f482d76a71b9f586,
routing 6bb1bb47c7805f89feecb5c7ce770c54fbf89589,
precision 5ef00deaa153f2ef08b8ab94395d9422ec496bff,
power 9c8078375f7a235440f4f55c3cedb60bde67ca20,
geometry 8cdb5bb809869e3b1fd79999f23935148036114e,
models f6b046b9969f376ec82231b80869447543920288,
preparation d2c96344430aa19bdaa2d3ebb973fa85acd588c3.
Measured direct compute_compiled using authored 11-source, 17-reach, two-print
network, 24 wet bins/201 ordinates except indicated cases. Three warmed trials
of 150 calls per case/stage, median wall ms per event; all measured statuses
counted, no sampler/project adaptation, process workers, checkpoint, or
frequency included. Source and network are independently timed, so rounded
stage medians need not sum to event medians.

| Case | Base preparation | Candidate preparation | Base network | Candidate network | Base event | Candidate event |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Positive nonlinear | .08877 | .08993 | 1.07869 | .92047 | 1.25582 | 1.03181 |
| Zero flow | .08835 | .08457 | .43648 | .28116 | .54319 | .37343 |
| Successful linear, 25 ordinates | .05196 | .05318 | .15539 | .08157 | .18665 | .14563 |
| Long linear refusal | .09095 | .08975 | .02107 | .14358 | .13130 | .24687 |
| IL equality/crossing | .07693 | .07407 | 1.11440 | .92038 | 1.16169 | .99710 |
| Complete storm, 261 ordinates | .10836 | .10588 | 1.35464 | 1.16760 | 1.39903 | 1.27940 |
| IL/RoC | .08648 | .08545 | 1.04501 | .91831 | 1.12762 | 1.00292 |

Each success row completed 450/450 per stage and each long-linear row refused
450/450 for network/event (source preparation succeeded). First positive call
including JIT, excluding imports, 2.02540 -> 3.03888 s. Process peak RSS
223492 -> 323664 KiB, including compiler memory; not a target-host process-tree
measurement. Early arithmetic refusal became slower. Retain both adverse
findings: do not assume a multiworker end-to-end improvement or acceptable
memory. No precise SIMD claim.

Scratch independent reference comparison: 15 successful authored full
Preparation and compact NetworkResult pairs (including dry/positive/short
linear/m=0, IL/RoC, equality/crossing, late peak, preburst-style dry gaps, code
11, changed geometry/timestep), and one matching long-linear refusal.
All full incoming/Q/S, source rain/excess/flow and crossing records, membership,
peak/budget, prints and outlet compared exactly. Additional signed-zero
coefficient refusal followed by a valid event, iteration-limit refusal and
zero-length copy passed. Scratch script is not a full pytest/engine/corpus run.
The expanded tracked multireach test includes these controls. No reference
tolerance or fixture changes.

## Conditional second increment: bounded batch experiment (not adopted)

256 independent authored events, 26 zero/230 positive, all 201 ordinates,
same topology, precomputed source hydrographs, all 256 completed. Scratch
Numba wrappers invoked the exact candidate network numeric buffer operation
with fixed per-event arrays, no Python result materialisation, prep, IPC,
ledger or other product overhead. Five warm measurements, median:

| Mode | Seconds | Completed/s |
| --- | ---: | ---: |
| Single numerical dispatch per event | .151743 | 1687 |
| Compiled serial batch | .150101 | 1706 |
| Compiled parallel, 2 threads | .079511 | 3220 |
| Compiled parallel, 4 threads | .040369 | 6341 |

Full flow, storage, scalar metadata and status arrays exactly equal across
successful modes. Batch allocated 22,849,536 bytes of numeric arrays (excluding
source objects, code/JIT). Serial batch first call .713 s and parallel 2-thread
first call 1.834 s after per-event signature warm-up. Injected negative exponent
in event 13 aborted the serial batch rather than producing independently
recoverable per-event outcomes. Serial batching brings negligible gain; the
parallel experiment does not satisfy failure isolation, mixed horizons or
product ordering. Do not adopt it or nest threads in workers. Actual process
worker/compiled thread comparison on the designated host remains PERF-D
coordination; historical #258 rates are not matched current measurements.

## Remaining gates

Draft only. Exact source and isolated wheel, Ruff, strict Pyright, all
test_cmd_compiled/test_cmd_engine/test_engine_contract and complete-storm/
public 50+1 comparisons, engine site/time/volume and refusal equivalence
and target-host memory/throughput are not yet qualified. The connector can
commit/PR but no full source checkout or Ruff/Pyright in scratch. PERF-E
independent review; PERF-D controls process counts, benchmark recipe, final
integrated source/wheel and 800k/600s. Assess first-call/peak memory and early
refusal trade-offs before adoption. No merge, release, scientific study or
new acceptance claim.


## Owner-authorised follow-up — GIL-free fused physical output (1 December 2026)

The earlier decision not to pursue parallel execution is superseded by the owner
challenge and explicit direction to proceed; see #265 comment 7294279440.
Per-event numerical failure remains a recorded refusal (not a zero or a global
request abort). The preceding homogeneous batch remains experimental; the
follow-up uses independent event calls, not a compiled exception-aborting batch.

The standalone ordered-network candidate at 3f80c2464033802cdcf1dbbbcc609d73569d0151
passed Windows quality 46528721062, including opt-in compiled source and installed
wheel. PERF-E's favourable source review covered that earlier revision, not this
new fused candidate. This increment exposes a GIL-free physical-output path via
the existing run_cmd_model(..., implementation="numba", detailed_diagnostics=False)
and unchanged execute_loaded_engine contract. No public engine choice, batch
schema, orchestration, checkpoint, request, sampling or thread-count API change.
The existing full compute_compiled and reference histories remain available.
Common preparation-header, impervious guard, source, network and reach kernels
are reused. Full incoming rows, Q/S and reach metadata remain in event-owned
numeric buffers; only site/outlet and required code-11 source/reach taps are
boxed for the compiled engine outcome. No truncation, fastmath, SIMD claim or
internal Numba thread pool. Each caller owns its numeric buffers; immutable
topology cache remains bounded. The fused path is for validated typed input
models; malformed internal structures need not have identical multi-error
precedence before source calculation.

### Measurements

Same four-CPU-quota Linux/CPython 3.13.5/Numba 0.65.1 environment as above.
One numerical thread per caller, BLAS/OMP/NUMBA thread env 1. Three warm
trials of 1,200 already-constructed events, 24 events per cohort, fresh
interpreter per configuration; serial/direct, ThreadPoolExecutor and
spawn ProcessPoolExecutor (geometry initialised once per process; workers
warmed before timing). Parent collects ordered compact event ID, outcome
or refusal message, and print peak/first-peak index. Each trial: exactly
1174 successes/26 refusals; identical canonical JSON digest
b14a2f4d10f6d4eeecbabae3737c7778f3319f22309c337b6c02f9970c04930e.
No project adaptation, stochastic preparation, durable ledger, frequency,
or target-host timing. Peak RSS is sampled summed process-tree RSS at
50ms (includes JIT and shared pages; not unique physical memory).
Warm-up is first call/all worker readiness, not isolated JIT.

| Path | Workers | Warm-up s | Median s | Attempts/s | Sampled RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full ordered network, direct | 1 | 3.012 | 1.169068 | 1026.5 | 235.8 |
| Full ordered network, threads | 1 | 3.000 | 1.159343 | 1035.1 | 237.0 |
| Full ordered network, threads | 2 | 3.210 | .644745 | 1861.2 | 237.7 |
| Full ordered network, threads | 4 | 3.015 | .527407 | 2275.3 | 238.1 |
| Full ordered network, threads | 8 | 2.864 | .561525 | 2137.0 | 239.8 |
| Full ordered network, spawn | 1 | 3.588 | 1.165526 | 1029.6 | 467.9 |
| Full ordered network, spawn | 2 | 3.861 | .647399 | 1853.6 | 692.9 |
| Full ordered network, spawn | 4 | 4.531 | .355619 | 3374.4 | 1142.7 |
| Projection only, direct | 1 | 3.162 | .939759 | 1276.9 | 236.0 |
| Projection only, threads | 2 | 3.230 | .523496 | 2292.3 | 237.3 |
| Projection only, threads | 4 | 3.105 | .354855 | 3381.7 | 237.9 |
| Fused source/network, direct | 1 | 4.956 | .777003 | 1544.4 | 259.8 |
| Fused source/network, threads | 2 | 4.812 | .426413 | 2814.2 | 261.4 |
| Fused source/network, threads | 4 | 4.864 | .224941 | 5334.7 | 261.9 |
| Fused source/network, threads | 8 | 5.135 | .210284 | 5706.6 | 262.6 |
| Fused source/network, spawn | 1 | 6.087 | .857358 | 1399.6 | 492.4 |
| Fused source/network, spawn | 2 | 6.663 | .444418 | 2700.2 | 741.0 |
| Fused source/network, spawn | 4 | 6.479 | .235068 | 5104.9 | 1238.3 |

Fused four-thread successful throughput is 1174/.224940848 = 5219/s
(rounded), not 5335 successful/s. Four-thread trial seconds
.238317261/.219707398/.224940848; four-process
.237118195/.228247587/.235068234. Thread-vs-process difference is
modest and not a statistical superiority claim. Four threads used about
79% less summed RSS; the larger fused signature increases single-caller
first-call time and compiler memory. Eight threads oversubscribe the quota;
no matched eight-core or eight-process measurement. Full-result GIL release
alone was inferior to four processes; projection and fusion were essential.

Reproduction population: the existing authored_event in
repo-scripts/benchmark_cmd_compiled.py, plus the eight prepared network
controls (dry gap IL 3/4/5, late peak, code11, changed kc/timestep,
short linear and m=0) in tests/test_cmd_compiled.py. Ordered 15 templates:
base, zero, short linear, complete-storm weights [2,3,0,0,0,0] followed by
24 weights 1+i%7 with IL 7 and n=260, threshold four unit weights/depth 20/
IL 5/CL .5, IL/RoC .5, first six prepared controls, long linear, exponent
-1, FI 2. For ordinal i choose template (i//3)%15 when i%5==0, otherwise
zero when i%25==1, otherwise base. Base depth scale .7+(i%73)/40; all
depths converted through the existing stored representation. Prepare geometry
once per template, then route and collect independent immutable outcomes.
No benchmark runner added to production. D owns end-to-end measurements.

### Exactness and local software evidence

360 authored events: 352 successful and eight refused. Before projecting,
all source, confluence and reach flow buffers, S buffers, coefficient/
peak/budget metadata and topology equal full compiled results. At 1/2/4/8
threads, exact full physical prints/outlet, code-11 first source/reach and
refusal messages. Actual full-result threaded tests also matched full
Preparation/NetworkResult. LLVM wrapper inspection of the actual compiled
signature showed PyEval_SaveThread and PyEval_RestoreThread; GIL release is
verified, not inferred from array syntax.

Recovered authenticated publisher artifact 15427797320; ZIP SHA-256
4a2397ee707c6f6afee6fdc8f5a8553ba90df350f759ff26a99dcd2dc1218790,
baseline wheel 2400d7fcbb3a5db500709ea0f36d423c416ca67fd52c11a7af02e6628d113d4a,
sdist 496192976eab626c1399d259f965254c044e1f4de32836f2d5f57e74656ffb26
verified. Recovered sdist package/tests with candidate B sources overlaid
and original Git-hash-verified synthetic run, pattern, ARR and compiled
benchmark files. This is not a full git checkout or a candidate installed
wheel. Tested candidate package-code fingerprint
9bcd424f026fc019b907a7393f76704e793c9042c33afa52ea6a52b00afa21ee.
Local pytest: test_cmd_compiled excluding public corpus 11 passed, one
deselected; test_cmd_engine and test_cmd91_multisite 69 passed, four
deselected (PyRomb-dependent); selected test_engine_contract 13 passed,
16 deselected. Complete-storm and focused MC run: 10 passed, one failed
because benchmark_mc_execution.py was absent from the sdist. PyRomb writer
not installed; full source/CI tests and public fixture corpus still required.
No local Ruff/Pyright. Tests compare numeric buffers before projection and
threaded interleaved failure/valid outcomes; existing reference full-state
and source rain/excess comparisons remain.

### Coordination and acceptance

PERF-D owns optional shared-memory scheduling at the existing worker/
chunk boundary and the actual matched 1/2/4/8-worker product benchmark;
this change does not introduce an executor or silently change defaults.
Use a thread-local PreparedProjectEvents and copied caller Decimal Context,
or shared immutable geometry with independently safe caches. Do not
share mutable timing accumulators, mutable per-event buffers, or global
worker state across threads. Warm one actual fused event signature before
dispatch; test cold concurrency, mixed horizons, ordered failure records,
identity, resume, shutdown and durability. Bound pending plus ready work,
use no nested full pool, preserve ordered ledger and exact weights.
PERF-E independently reviews this new candidate and final combined source/
installed results. Prior successful CI does not qualify the new commit.
No target-host or 800k/600s acceptance, merge, publication or scientific
admission is claimed.


## Follow-up: adapter conversion reuse and bounded hybrid comparison

Owner asked to proceed after D's measured full-application comparison and
asked about multiple processes with two or three event threads each. The
previous full-application trial used B f32b512 and D orchestration without
A/C changes: four-process median 15.519866 s, four-thread median 22.624459 s
for 10k authored events, all 10k successful and exact ledger/frequency
outputs. This adverse whole-run thread result is not superseded by a
numerical-only benchmark. Process remains the default.

### Exact numeric conversion cache

Profiled the actual B cmd_engine.run_cmd_model on 400 already constructed
typed authored models (existing benchmark_mc_execution._authored_model,
11 sources, 17 reaches, two prints, 201 ordinates; synthetic depth varied
30+i%171 except zero every 25, IL 5+i%10, ten patterns). Profiled elapsed
0.769 s; adapt_event cumulative 0.571, 33,200 _number calls 0.487,
reference Fraction store 0.429, compiled physical output 0.103.
Each event repeatedly converts unchanged numeric operands. No evidence
that a new solver or different precision is needed.

Cache only successful immutable NumberInput values by exact decimal
lexeme plus widened binary64 float, with a 4096-entry LRU; bypass cache
for tokens longer than 128 characters. Always retain the original
per-operand float conversion, finite and nonzero-underflow checks; misses
invoke the original exact store and typed exception. Exceptions never
cached; no Decimal numeric-equality or approximate float key, no signed
zero conflation, no context-dependent calculation or changed lexeme.
Same shared typed adapter for reference and compiled; existing reference
arithmetic unchanged. No new dependencies. Bounded module-local cache is
safe for independently owned event state and thread-safe LRU operations.

Matched Linux warm serial adapter measurements, CPython 3.13.5 / Numba
0.65.1 / NumPy 2.3.5, four CPU cgroup quota. Three trials, 1200 typed
events per trial; prior vs cache only, no sampler, request decode,
ledger or frequency.

| Workload | Prior median s | Cache median s | Exact comparison |
| --- | ---: | ---: | --- |
| Repeated depth, full CmdComputed objects | .847641754 | .510647287 | repr SHA-256 2c3c6796edcb28e944a6fb587ccf4efc66819be90d596f08b79bdc9df0d3747b |
| Distinct depth per positive event/source, varied windows/exponent, compact physical output | .818255502 | .560343333 | repr SHA-256 a5c8e20cfb9133d47ccdb0401317e2e52269ea27f364417736548ba01207a33e |

Distinct workload all 1200 successful; cache reduces warm adapter wall
time by about 31.5%, repeated workload by about 39.8%. Actual comparison
uses previous unmodified B adapter 8195b46 and candidate adapter
9828b4a33121bd21f850067b212f8533b0ed9387 on the same verified sdist
and compiled kernel ca1d8e392df16cbff5ddb6b40e7dd001820f7c84.
Profile with cache: 400-event elapsed .282 s, adapt_event .104,
_number .033, compiled .090, checked physical output .084.
Profiled and unprofiled times must not be combined.

Direct previous/candidate numeric comparison 25,557 operands (7,591
successes, 17,947 unsupported_feature and 19 invalid_input), repeated
under Decimal precision 3/23/64 and in four concurrent threads. Exact
NumberInput, error status/code/message on every pair; normal/overflow
rounding neighbours, binary64 underflow, signed zero, nonfinite,
long token, deterministic 20k binary64 bit patterns and 5k distinct
ordinary operands plus repeats. Observed LRU reached but never exceeded
4096 entries. New tracked boundary tests: 18 selected passed (17 new
cases and existing single-source test). Additional adapter tests 38
passed, one failed on unavailable optional PyRomb writer in scratch.
Not a fresh complete repository/installed-wheel qualification.

### Hybrid experiment (not a production scheduler change)

Use fixed total four computational worker threads on this Linux cgroup,
persistent spawn process workers each owning its immutable prepared
geometry, optional ThreadPoolExecutor within each process, caller
Decimal Context copied into inner threads. Same adapter and cache for
all modes, no Numba/BLAS inner pool. For one process execute in parent
without spawn. Each process cohort of 48 events split into at most
threads-per-process ordered subcohorts; each event calls the existing
run_cmd_model. Warm initial signature before trials; startup separately
recorded. Scratch-only preconstructed typed models, no durable ledger,
request validation, effective model resolution or frequency; not an
alternative production runner. Report per-event IDs, statuses, ordered
physical print IDs/peaks/first indices/horizons. Do not infer full
hydrograph equality solely from compact digest. Existing fused full
buffer and threaded adapter tests remain independent evidence.

1200-event repeat-depth cohort: depth 0 every 25th event, otherwise
30+i%171; 10 patterns and IL 5+i%10; m=1 when i%53==7, otherwise
calculation increments 240 when i%17==1, otherwise 200. All events
completed; three warm trials, per-configuration fresh interpreter.

| Processes × threads | Ready s | Median warm s | Successful/s | Peak sampled tree MiB |
| --- | ---: | ---: | ---: | ---: |
| 4 × 1 | 6.012 | .141559 | 8477 | 1220.875 |
| 2 × 2 | 5.653 | .283449 | 4234 | 713.355 |
| 1 × 4 | 5.248 | .443750 | 2704 | 264.031 |

Each ordered compact SHA-256
114676f3a7b2f3e9bb226aafb8c00beeb93c8f008861fd88ed486f7a09e2b451.

Longer 6000-event distinct-depth cohort uses the same recipe, adds
(i*11+j)/100000 mm for positive event i/source j; precision 23,
all 6000 successful. Three warmed trials per config.

| Processes × threads | Ready s | Median warm s | Successful/s | Peak sampled tree MiB |
| --- | ---: | ---: | ---: | ---: |
| 4 × 1 | 6.181 | .848934 | 7068 | 1262.230 |
| 2 × 2 | 5.402 | 1.456726 | 4119 | 750.914 |
| 1 × 4 | 4.961 | 2.491778 | 2408 | 294.828 |

Each ordered compact SHA-256
a8a3dcfbc27711f04e879e03f348db3404b55bf00cefd467f7978c25f001c61b.
Peak sampled summed process-tree RSS at 50ms, includes compiler/shared
pages, not USS or target Windows physical memory. Small repeated cohort
has noisy subsecond timings; longer distinct workload confirms direction.
The hybrid is viable for constrained memory (approximately 40.5% less
sampled RSS than four processes on the longer test) but slower by
approximately 42% in successful throughput. No hybrid production
adoption, no universal speed conclusion, no test of 2×3 on four-CPU
quota as if it were matched six cores. Three-thread runners merit
equal-budget comparisons on a six/eight-core target: e.g. 2×3 vs 6×1
vs 1×6, plus 4×2 vs 8×1 vs 1×8 on eight cores. Keep worker total,
chunks, contexts, per-event failures and parent-only ordered durable
checkpoints bounded. Hybrid failure isolation/ledger/restart, memory
and actual end-to-end timings remain D/E gates. D's orchestration code
and benchmark ownership unchanged; coordinate only one final combined
CI, no duplicate performance campaign. Neither #258 reopening nor
#148 change, merge, release or 800k acceptance authorised.
