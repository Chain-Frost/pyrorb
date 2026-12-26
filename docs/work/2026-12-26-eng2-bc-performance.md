# ENG2-B/C — reference dry-interval and compiled network-buffer optimisation

Refs #1, #4, #9, #103, integration #482. Base commit
`ce3a7650074f8f055371edf946bf769c8c3b1601`, tree
`726fe58741ba436a8e4591ec6fc12fb60b5160c7`.
This component does not change engine selection, reach implementation identity,
event sampling, MC, output schema, numerical tolerance or native observations.

## B: measured reference overhead

Reuse all three matched deterministic controls described in
[ENG-05](2026-12-26-eng05-matched-performance.md), with the same project API,
event IDs, geometry, losses and rainfall. In a separate large-control cProfile
replay (8 events), 720 reaches had 276,480 time intervals, only 27,464 of which
required recurrence after the optimisation. For a validated positive-storage
reach, if both inflow ordinates and the previous outflow are exactly zero,
the original storage/target expression is exactly zero and the original
recurrence returns positive zero. Append that same result directly; preserve
initial signed zero, whole-series inflow validation, zero-coefficient identity,
nonzero recurrence and all unsupported/numerical refusals. No near-zero
threshold is introduced. Preserve the original pairwise operand order.

Combine source/confluence addition and finite-result validation into one pass,
finishing the strict zip before raising overflow, so mismatched lengths keep
precedence. Also used by conservative flow combinations; no arithmetic order
changes. The reference large profile fell from 0.926 to 0.581 profiled seconds
and scalar recurrence calls from 276,480 to 27,464. Profile conditions varied;
this is not a separate reproducible timing gate.

## C: bounded compiled network pilot

The prior compiled implementation repeatedly converted Python tuples to
binary64 arrays and back, executed summations in Python and validated each
ordinate in Python. Retain ordinary sources as binary64 buffers through the
**existing ordered stack machine**; compile pairwise sums and finite/nonnegative
inflow scanning, reusing the original compiled reach recurrence with the same
parameter/shape checks. Return immutable tuples at output boundaries.
Allocate a fresh buffer for each summation and routed positive-storage reach,
never mutate buffers already captured by print/stack or reuse event state.
Zero-storage routing remains identity. Existing natural-control gates
(1/2/3/4/5/7), unavailable-runtime refusal and lazy imports are unchanged;
no fastmath, disk cache, new dependency, fallback or compiled feature expansion.

The large compiled profile showed 0.368 -> 0.196 profiled seconds, with
`_route_network` 0.200 -> 0.016 cumulative seconds. Most remaining profiled
time was result validation (0.093 s) and source preparation (0.038 s), not the
control stack. Full compilation of the stack or feature controls would
duplicate mature dispatch semantics and is not justified by this measured
bounded pilot; this is a network-buffer optimisation, not a wholly compiled
network scheduler.

## Matched timings

CPython 3.12.16, Linux x86-64 shared AMD EPYC 9V74, one worker. Compiled
dependencies: Numba 0.65.1, NumPy 2.3.5, llvmlite 0.47.0. Run each table cell in
its own process, baseline then candidate for each implementation/size.
Prepare once, time one first event, then three warmed batches of eight events.
Wall seconds, with dispatch/routing seconds in parentheses; medians of the
three repeats. Excludes Python process startup and ordinary imports.
First event includes optional compilation where selected.

| Profile (sources/reaches/wet bins/increments) | Reference before | Reference after | Compiled before | Compiled after |
| --- | ---: | ---: | ---: | ---: |
| Small (2/3/4/48) | 0.00471 (0.00312) | 0.00590 (0.00422) | 0.00400 (0.00226) | 0.00324 (0.00153) |
| Medium (11/17/20/200) | 0.03604 (0.03285) | 0.02999 (0.02676) | 0.01331 (0.01100) | 0.01358 (0.01027) |
| Large (60/90/40/384) | 0.29820 (0.28964) | 0.20811 (0.20035) | 0.12771 (0.11892) | 0.06977 (0.06126) |

Large complete warmed batch wall reductions: 30% reference, 45% compiled.
Individual large warmed wall repeats (baseline -> candidate):
reference [0.27594, 0.29820, 0.30606] -> [0.20811, 0.22238, 0.17629];
compiled [0.13325, 0.11914, 0.12771] -> [0.06977, 0.06406, 0.08038].
Shared-host variability is appreciable, especially for short runs; small
reference and medium compiled medians worsened in this sample. These are
bounded workload results, not universal speedups, native timings or MC claims.

First-event wall seconds (small/medium/large) for reference baseline
0.00168/0.00748/0.03654, reference candidate 0.00194/0.00433/0.03056;
compiled baseline 1.85281/1.86934/1.80984, compiled candidate
2.50475/1.63367/2.43765. Explicit compiled preparation seconds baseline
0.04267/0.01951/0.04413, candidate 0.02718/0.02837/0.02665.
Compilation may increase cold startup: warm gains do not imply one-event
gains. Reference remains the default implementation.

## Exact paired results and checks

All 24/24 events per implementation/revision completed as
`computed_unvalidated`, two print sites per event, 10,160 discharge ordinates.
Serialize an ordered list of tuples containing event ID, status, physical
clock, ordered (print ID, discharge) pairs, Python diagnostics and diagnostic
flows from each batch using `json.dumps(data, default=str)`. Baseline and
candidate byte-identical in both implementations, and reference/compiled
candidate bytes identical. Therefore all complete Q, peaks, first peak times,
integrated physical volumes and source diagnostic differences are zero
(percentage undefined where denominator zero). SHA-256 of matching serialized
results:

- Small: `ffd83b7782168e5d65d1e89f84f5102497cf56a8032f7938cd657f24f81be296`.
- Medium: `6275a40a6064cfa7ae5633db82626d35842d69237a06073664bfee5cc9ef6f6e`.
- Large: `83f4557c95d58907d19b1d678835ebce4b0fcb6a9dc4caa62b3dd31df34f9a8d`.

Focused tests include signed-zero dry restarts, length-vs-overflow precedence,
nested branches, ordered source addition, earlier print and unprinted terminal,
zero/nonzero storage, nonlinear/linear recurrence and compiled refusal checks.
236 tests passed in the following modules: `test_single_storm`,
`test_reach_routing`, `test_engineering_compiled`, `test_engineering_batch`,
`test_engine_contract`, `test_engineering_accuracy`, `test_engineering_loss_mode2`,
`test_float64_engineering_forcing`. Ruff 0.16.6 lint and format on all six
changed Python files and strict focused Pyright 1.1.414 passed. No native
executions, new independent scientific acceptance, final integrated wheel
qualification or remote CI result is claimed here; ENG2-H owns final exact
integration source/wheel checks.

Independent review identified an evaluated inner `array[float]` annotation
in the optional network path incompatible with Python 3.11. Quote the
annotation (no runtime subscript), and remove an incidental unused import
inside the disabled-JIT test script. Rechecked the 81 compiled tests,
Ruff and strict focused Pyright on Python 3.12; the local runtime has no
Python 3.11 interpreter. The ordinary PR 3.11 lane remains necessary.
