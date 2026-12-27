# ENG4 adaptive performance and convergence (#103)

Baseline: merged #487, main `653e34e621fa58109cf097ff4030afbefe982b37`.
All changes are confined to the independently engineered adaptive profile and
analysis/qualification tooling; the default, persisted selections, CMD kernels,
engineering-v1 and fixed conservative numerical contracts do not change.
Native RORB CMD validation is paused. Private controlled M17 evidence:
[research PR #113](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113).

## Implementation and review

- Attempt up to six bounded Newton iterations for nonlinear adaptive roots
  with 0.5 <= m <= 1.5 and 1e-150 <= target <= 1e150; retain the existing
  bracket, residual criterion, Illinois fallback and dry-tail precision rule.
  Retain Illinois within 1e-6 relative distance of the incoming discharge.
  This is an algorithm-selection guard, not a change to the root tolerance.
- Reuse validated immutable interval integrations and aligned dyadic grids.
  Enforce tuple immutability, segment type and the existing horizon cap for
  directly constructed flows too. Integration reuse avoids duplicated sums;
  allocation dominates some larger workloads, so do not infer an end-to-end
  speedup from a microbenchmark of repeated integration.
- Explicit `reach_implementation="numba"` optionally compiles the adaptive
  reach traversal with the shared binary64 equations, no fastmath or on-disk
  JIT cache. Reference remains default; missing/disabled JIT refuses rather
  than substituting an engine. The existing compiled CI lane now includes
  adaptive source/installed-wheel checks. No compiled fixed conservative or
  new Monte Carlo capability is claimed.
- Analytical linear affine forcing is retained as an analysis oracle, not an
  automatic solver path. A single reach can be advanced analytically, but
  downstream affine or constant-mean approximations can lose timing despite
  conserving volume. See [linear investigation](2026-12-27-adaptive-linear-investigation.md).
- Manufactured recession tests cover initial flows 1, 10, 100, 1000 m³/s,
  five powers from 0.5 to 2, and three reporting refinements. At 16 intervals
  the maximum normalized ordinate error is below 0.2%; at 64 below 0.05%
  with at least threefold reduction. Each case meets the independent volume
  balance test. These are bounded controls, not global error guarantees.

High-reasoning independent review found that an unguarded Newton shortcut
could attain exact wet equilibrium while Illinois remained marginally below;
the exact steady-state guard and inherited partitions then changed the grid.
The initially unguarded refined M17 case changed 94,669 to 93,988 substeps
and had 1.548 m³/s max ordinate difference (0.07490% of reference site peak).
This candidate was rejected. The near-equilibrium Illinois fallback restored
every original per-reach interval grid on the reviewed M17 refined case
and all six synthetic workloads. A public wet-plateau regression detects
the original shortcut (64/10 versus 64/64 segments). The review also found
mutable input aliasing and direct horizon bypass; the validation fixes above
and regression tests address them. This does not prove exact partition
preservation for all possible events.

## Controlled M17 replay

Same frozen artificial events on original restricted CATG as #487, no original
observed calibration claim. CPython 3.12.16 Linux, AMD EPYC 9V74, Numba 0.65.1,
NumPy 2.3.5, llvmlite 0.47.0. Medians of three prepared runs; excludes reading
input and JIT start-up. Separate timing sessions on a shared host are indicative,
not controlled hardware throughput. Cold first compiled nonlinear case: 4.396 s
including JIT. Lower is better.

| Case | Baseline reference s | Guarded reference s | Guarded compiled s | Accepted steps (all) | Max abs Q delta vs baseline (m³/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nonlinear 30 min | 0.70570 | 0.57793 | 0.27571 | 71822 | 6.215e-7 |
| Linear 30 min | 0.33841 | 0.30741 | 0.25341 | 76432 | 0 |
| Nonlinear 15 min | 1.07627 | 0.85103 | 0.44409 | 94669 | 1.109e-6 |

The final reference and compiled runs match every reported discharge and
actual interval volume bit-for-bit, 50 sites and 49/49/97 timestamps.
Physical timestamps and print IDs match python-cmd. No peak-index offsets
relative to baseline; maximum absolute peak changes equal the max Q deltas
above. Largest normalized ordinate difference is 2.701e-9% of the baseline
site peak; largest normalized RMS 4.289e-10%. Max per-site actual integrated
volume differences vs baseline are 0.005604, 0, 0.005530 m³; whole-network closure
is -0.001692, +0.000000238, -0.002394 m³, for source volume 345,410,850.425 m³.
These compare with #487 adaptive—not fresh native or fixed-grid accuracy evidence.

## Public synthetic prepared workloads

Run `python repo-scripts/benchmark_adaptive_routing.py --implementation reference`
and repeat with `numba` in a compiled environment. The script includes
fixed-grid 16/32/64/128/256 comparisons at three reaches; it records absolute,
signed, normalized and actual-volume errors as well as peak index/time offsets,
refusals and source code identity. Same host/environment as above, three warmed
runs per workload. Baseline was run before the integrated candidate; elapsed
ratios include host variation. Cold first compiled case 4.360 s.

| Reaches | m | Baseline reference s | Guarded reference s | Guarded compiled s | Accepted steps (all) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 0.01125 | 0.00513 | 0.00140 | 454 |
| 3 | 1.0 | 0.00555 | 0.00320 | 0.00180 | 770 |
| 17 | 0.8 | 0.18392 | 0.13005 | 0.04129 | 15234 |
| 17 | 1.0 | 0.07338 | 0.04860 | 0.06656 | 13292 |
| 90 | 0.8 | 1.47875 | 1.58136 | 1.24071 | 265231 |
| 90 | 1.0 | 0.54421 | 0.54583 | 0.74071 | 191291 |

Independent review verified all per-reach grids equal baseline for these six
cases and complete compiled/source results exactly equal. Maximum absolute
Q differences against baseline: nonlinear 1.43e-11, 8.78e-11, 6.21e-10 m³/s
respectively, linear zero. Absolute closure <= 2.18e-6 m³. The 90-reach nonlinear
reference and 90-reach linear compiled cases are adverse timing outcomes.
No automatic backend selection or universal acceleration claim.

Against fixed-256 at three reaches, the maximum normalized ordinate errors
are 0.07927% nonlinear (0.01645 m³/s max) and 0.15364% linear (0.03100 m³/s max);
maximum peak differences 0.000813 and 0.01716 m³/s, respectively; peak indices
match. Fixed-256 is a secondary numerical comparison, not ground truth.

## Next research

Investigate dense grids and object/array boundary allocation before additional
compiler expansion. Near-steady monotonicity and refinement decisions warrant
their own independently reviewed numerical method qualification; do not trade
changed partitions for apparent speed without convergence evidence. Analytical
linear propagation through a network remains unqualified. Native comparison
and long-term default/Monte Carlo scientific acceptance remain separate.

Independent profiling of the 90-reach workload: compiled numeric kernel
10.1–11.2 ms of 633–724 ms (linear), 54.4–54.5 ms of 934–971 ms
(nonlinear). The Python packing/reconstruction, 22,656 joined and 80,256
validated intervals, and allocating 2,211,840 reserved triples for far fewer
accepted segments dominate. Prioritise keeping packed data across reaches,
packed union-grid joins, then reusable bounded scratch buffers; preserve
ordered summation, print identities, alias safety and explicit failures.

An existing near-equilibrium cancellation issue is independently reproducible
in the monotonic theta decision. For k=0.01, m=0.8, constant inflow 1,
and dt=0.02 h, previous states immediately either side of 1 produce
floating secant slopes 0.015625 and 0.0078125 although the limiting slope is
0.008. Thus the numerical choice of theta can differ. Investigate robust
scaled divided differences against an independent high-precision oracle
around equality and the dt/2 boundary; no change to that shared rule in ENG4.
