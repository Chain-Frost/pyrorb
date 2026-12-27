# ENG9 — adaptive flux-shape refinement and numerical-quality warning (#103, #116)

## Purpose and baseline

This follow-up to [ENG8](2026-12-27-eng8-formula-divergence.md) investigates
whether the adaptive reach can more accurately transmit the *shape* of the
computed inter-step flux, while retaining all existing profiles. The experiment
uses the source tree of ENG8 #502
(`e93a7aaae7b1d193d118ef8089cccf24bb2ec95b`), with explicit scratch-copy
changes only; no production solver or default selection is changed. No native
program was launched. The retained 28% CMD departure remains scientifically
distinct from adaptive error against the independent continuous-forcing
reference.

The existing adaptive local estimate compares one whole-step endpoint with
the endpoint from two half steps. Even when the endpoint difference is small,
the straight segment passed downstream may have a poorly represented
midpoint. This matters especially when a subsequent formula clips flow at a
threshold or availability limit.

Two prospective criteria were explored:

- Tighten the existing endpoint tolerance, without changing its scale.
- Retain the existing endpoint estimate and add this flux-shape check for
  non-implicit, refinable steps, using the already calculated half-step
  discharge (`first[0]`):

  ```python
  if not split:
      split = abs(0.5 * previous + 0.5 * current - first[0]) > tolerance * scale
  ```

  Here `scale` is the current maximum local flow scale from
  `_adaptive_trials`. The existing precision, negligible-flow and minimum
  dyadic-tick gates are retained. This check requires no extra root solve per
  trial, but adds subdivisions and downstream flux segments. A separate
  residual-transformed local criterion was also tried; it failed to capture
  upstream integration error in intervals of saturated withdrawal and did not
  outperform the simpler flux-shape criterion on the retained clipped case.

## Independent continuous reference probes

Reference-only scratch runs on the four public formula cases used the
continuous two-reach storage equations and piecewise-linear forcing as in
ENG8. For each different formula the corresponding capped withdrawal or
additive inflow law was evaluated inside the ODE. DOP853 integrated the state
and transfer/outlet volume, with rtol 1e-12, atol 1e-13 and maximum internal
step one 128th of the reporting interval. Errors below are full-series
maximum absolute residual (for withdrawals) or downstream (for inflows)
and outlet ordinates divided by each independent reference peak.

| Case | Current adaptive downstream/outlet (%) | Midpoint + endpoint (1e-3) downstream/outlet (%) | Accepted steps, current → midpoint |
| --- | ---: | ---: | ---: |
| formula | 1.441233 / 0.376756 | 0.101814 / 0.025771 | 145 → 400 |
| formula-in | 0.487162 / 0.233256 | 0.059531 / 0.036710 | 453 → 637 |
| formula-threshold | 0.571808 / 0.259889 | 0.044152 / 0.022247 | 461 → 651 |
| formula-zero-d | 0.374589 / 0.163495 | 0.045757 / 0.018927 | 119 → 364 |

For the original formula witness, tightening the endpoint estimate alone to
1e-4 yielded 0.207235% residual error and 0.071023% outlet error (288 steps);
1e-5 yielded 0.027960% and 0.019693% (597 steps). The midpoint rule at 1e-3
gave 0.101814% and 0.025771% with 400 steps. Formula-residual-only refinement
at 1e-3 performed poorly (1.2456% residual and 0.4175% outlet). Do not tune
the source model or use a CMD difference as the convergence target.

## Reference and compiled scratch benchmark

The same midpoint check was compiled through the shared registered trial
kernel in isolated processes, not implemented as a separate production
method. It and an endpoint-only 3e-5 comparison both used identical
prepared source geometry, normal routing, reporting samples and actual
transfer/continuity checks. Exact reference/Numba result equality held for
all five cases in each variant, including accepted-step diagnostics. The
fourth and fifth cases were ordinary natural-reach chains without formulas.

The original formula row uses the archived independent ODE. Formula-in and
formula-threshold use fixed256 as a discrete comparison in this table
(the independent results are given separately above); the ordinary chain
comparisons use fixed128. Both chain cases use 120 intervals of 0.25 h,
an area of 2.75 km², rainfall depth 24 mm, weights (5, 7, 8, 80), zero
losses, kc=0.65, initial natural reach length 0.65 and subsequent lengths
0.7 + 0.025 × (reach index modulo 5). The 2-reach case has m=0.8, the
32-reach case has m=1. A larger nonlinear-chain attempt did not obtain a
valid fixed256 comparison (the existing solver refused convergence); it
is not treated as a passed candidate or regression.

| Case | Current adaptive downstream/outlet error (%) | Endpoint 3e-5 | Midpoint 1e-3 | Accepted steps current / tighter / midpoint |
| --- | ---: | ---: | ---: | ---: |
| formula | 1.441233 / 0.376756 | 0.123427 / 0.042081 | 0.101814 / 0.025771 | 145 / 429 / 400 |
| formula-in | 0.486995 / 0.233278 | 0.039845 / 0.029926 | 0.059364 / 0.036655 | 453 / 671 / 637 |
| formula-threshold | 0.571677 / 0.259825 | 0.068400 / 0.038085 | 0.044066 / 0.022109 | 461 / 675 / 651 |
| ordinary-2 (outlet only) | 0.118770 | 0.003313 | 0.022486 | 365 / 935 / 824 |
| ordinary-32 (outlet only) | 0.239040 | 0.024509 | 0.071086 | 16434 / 20794 / 18293 |

Warm prepared-event medians from 13 repetitions of formula cases and seven
of ordinary chains, Linux x86-64, shared AMD EPYC 9V74 nine-visible-CPU host, CPython
3.12.16, Numba 0.65.1 (milliseconds; reference / Numba):

| Case | Current | Endpoint 3e-5 | Midpoint 1e-3 |
| --- | ---: | ---: | ---: |
| formula | 7.919 / 5.961 | 8.525 / 3.059 | 8.593 / 3.069 |
| formula-in | 7.442 / 5.151 | 11.242 / 4.993 | 14.009 / 6.349 |
| formula-threshold | 9.578 / 5.426 | 12.372 / 7.121 | 12.295 / 6.510 |
| ordinary-2 | 7.317 / 1.251 | 14.192 / 1.384 | 11.432 / 1.709 |
| ordinary-32 | 43.811 / 6.334 | 54.550 / 9.844 | 56.683 / 7.082 |

Separate processes incurred 8–10 s cold initial compilation on this shared
host. Timings are noisy (including the unexpectedly slow baseline formula
compiled observation); they are not a claim of a speed-up over current
adaptive. Accepted steps are deterministic and expose the extra work. The
midpoint rule substantially improves these cases, with fewer steps than
the tightened endpoint variant, but the tighter variant is more accurate
on the ordinary chains and formula-in. Neither dominates at equal cost.

## Decision and remaining work

Do not alter the existing `conservative-adaptive/1` profile, reporting grid
or default engine. Preserve the fixed64 profile for the previously qualified
high-accuracy case. The candidate flux-shape criterion is a prospective
explicit profile, not scientific acceptance or a production performance
improvement. Before admitting a new version, qualify the estimate across a
wider frozen cohort (mixed reaches, branch interactions, distributed formula
controls, storage, event duration, varied input and extreme coefficients),
including source/compiled/prepared/batch/MC provenance and end-to-end
cost at comparable accuracy. Continue to investigate cheaper ways to
represent the propagated flux; consistency and mass closure do not
establish a bound on global ordinate error.

Both Python engines now have a separately reported numerical-quality
advisory for formula-controlled channel exchanges. This is model/input
scope rather than an assertion that a particular calculation has a
measured 28% error. It preserves compatibility and independent profiles
unchanged and does not launch a second engine or native process.

Independent unchanged-numerics check: all 22 retained public channel-I/O
fixtures computed in CMD, ordinary Python, fixed64 and adaptive reference
(88 outcomes in each tree). Complete outcome serialization excluding only
warning and implementation-version metadata had an identical SHA-256 digest
`62827577434b70f0c113a39d63c6e02afc382c142fdf5ae2aa20d01ee8b2766a`.
The warning helper uses immutable precomputed formula positions; the measured
shared-host helper-only cost was about 1.55 µs/call for formula cases and
0.124 µs/call otherwise (100,000 calls each), not an end-to-end MC benchmark.
No native execution or tolerance change occurred.
