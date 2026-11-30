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
