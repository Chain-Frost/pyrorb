# ENG-01/02 — ordinary nonlinear reach attribution and timestep diagnostic

Refs #103, #197, #5. Baseline
[`967800c7`](https://github.com/Chain-Frost/pyrorb/commit/967800c7ce94016745c1309ec5d6b0910692209e).
No source kernel, dependency, rainfall, native fixture, comparison tolerance or
engine selection changed. This is an authored wet diagnostic, not a retained
native observation or an additional registered case. No native execution.

## Controlled paired computation

The new focused test uses one ordinary natural reach, prescribed 64
samples at 0.25 h, k=0.125, m=0.8 and zero initial storage. Exactly the same
input hydrograph goes directly to each existing routing kernel. The binary32
stored inputs, coefficient and duration are exactly representable; the
exponent is not. The [existing deviation helper](../../src/pyrorb/cmd_deviation.py)
compares complete grids; no loss preparation, topology, phase or
clock mismatch is present.

| Quantity | Engineering-v1 minus Python CMD proxy |
| --- | ---: |
| Peak (CMD 9681.202148 m³/s) | +6.288196 m³/s (+0.064953%) |
| Max absolute ordinate | 10.599832 m³/s (0.109489% of CMD peak) |
| RMS ordinate | 2.545616 m³/s (0.026294% of CMD peak) |
| Peak index and elapsed time | 0 samples (both index 6, 1.5 h) |
| Physical trapezoid volume (CMD 30,744,733.212090 m³) | +38,853.604589 m³ (+0.126375%) |

A second engineering computation substitutes the stored CMD input operands
and exponent while retaining its original Illinois root. Its difference
from the first engineering run is at most 0.000044060 m³/s; also storing its
emitted ordinates increases the maximum perturbation to 0.000209466 m³/s
(0.000002162% of the unrounded engineering peak). This isolates only input rounding and final emitted-discharge rounding;
it does **not** remove or measure internal CMD rounding effects, nor prove
which internal mechanism caused the paired discrepancy.

For each actual accepted CMD step, independently calculate the raw target
(T_0=S_0/h+(I_0+I_1-Q_0)/2), clamped target T and root residual r.
The physical balance (E=S_1-S_0+h(Q_0+Q_1-I_0-I_1)/2) satisfies
(E=h(r+T-T_0)). Positive E is excess accounted water (storage plus
outlet flux); negative E is missing accounted water.

| Quantity (m³) | Engineering-v1 | Python CMD proxy |
| --- | ---: | ---: |
| Identical inlet trapezoid | 30,780,000.000 | 30,780,000.000 |
| Outlet trapezoid | 30,783,586.817 | 30,744,733.212 |
| Initial/terminal storage | 0 / 0 | 0 / 0 |
| Signed event balance E | +3,586.817 (+0.011654%) | -35,266.788 (-0.114577%) |
| Raw-target floor contribution | +3,586.817 | +1,643.726 |
| Accepted root residual contribution | negligible at shown precision | -36,910.514 |

CMD residuals have the ordinary accepted-state discharge-rate budget,
not a physical conservation tolerance; the absolute difference between
its stored S and (3600 k Q^m) (using stored coefficient and exponent)
is at most 0.058530 m³ in this example. The engineering balance is
reconstructed against its own unfloored target; its positive excess accounted water is due to the opt-in ordinary
recession floor. Since both end
samples are zero, the inclusive sample integral happens to equal the
physical trapezoid in this example, but the two statistics remain distinct.
Neither proxy balance nor synthetic data establishes a native physical defect.

## Fixed-forcing refinement

Subdivide the same piecewise-linear prescribed inflow using the existing
`linear_source_flow` helper. Retain its exact original sample values and
physical forcing integral, original horizon and k/m; no rain-bin or loss
reconstruction. Compare strict engineering routing and the explicit floor
option. The following are fine-grid physical balances including terminal
storage; sampled peak at original clock and true fine-grid maximum are
distinct.

| Substeps | Strict status | Peak at original clock (m³/s) | Fine-grid peak (m³/s) | Terminal storage (m³) | Signed balance (m³) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | refused, floor used | 9687.490344 | 9687.490344 | 0 | +3586.816678 |
| 2 | refused, floor used | 9778.864329 | 9778.864329 | 0 | +583.467050 |
| 4 | completed without floor | 9744.348815 | 9751.835016 | 0.000902 | +0.000002441 |
| 8 | completed without floor | 9743.718268 | 9873.812365 | 0.000911 | +0.000004471 |
| 16 | completed without floor | 9743.706403 | 9871.346310 | 0.000913 | +0.000008518 |
| 32 | completed without floor | 9743.703440 | 9861.530583 | 0.000914 | +0.000012158 |
| 64 | completed without floor | 9743.702700 | 9859.341498 | 0.000914 | +0.000012804 |

This is an isolated reach diagnostic, not a proposed automatic subdivision.
At 4 subdivisions strict and floored flows become identical, but the maximum
sampled discharge still changes with grid, and the CMD reference was
computed only on the original grid. Conservation improvement alone does not
constitute improved CMD agreement or a universal timestep recommendation.

## Disposition

The [original CATG engineering receipt](2026-12-06-original-catg-engineering.md)
remains unchanged. Its worst real-network case is not reproduced or
explained by this synthetic control. In particular the above results cannot
allocate its residual error to binary32 versus iterative stopping versus
geometry, loss, or aggregate routing. Do not publish restricted evidence or
alter the original cohort.

Next gate: apply the same complete-grid accounting to the already retained,
matched original case inside the authorised private environment; isolate
stored geometry and effective source forcing first, then examine accepted
per-reach Q/S carries and floor/root terms in their original order.
Use the existing comparator, retain peak/time/physical-volume/retained
storage and separate native reporting quantities. Attribution across the
actual original network and a prospective reviewed numerical acceptance
policy remain prerequisites for a kernel/default change. #103 and broader
#5/#197 acceptance remain open. No new native work is requested.

Focused tests (Python 3.12.16 Linux):
`PYTHONPATH=src pytest -q tests/test_engineering_ordinary_attribution.py tests/test_engineering_accuracy.py tests/test_reach_routing.py tests/test_cmd_deviation.py`
returned 65 passes. Pinned Ruff 0.16.6 check and formatting and strict Pyright
of the added module passed. Source package unchanged; integration quality
and installed-wheel checks still required.
