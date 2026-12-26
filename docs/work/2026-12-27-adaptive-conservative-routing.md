# Adaptive conservative routing (#103)

Baseline: public main `41e32f8834b9eca9b57e036de283edeadfe1b2b1`.
Independent source Python, explicit profile `conservative-adaptive-v1`.
No default or existing saved-profile migration. Private controlled M17 evidence:
[research PR #113](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113).
No fresh native CMD execution; native validation remains paused.

## Method and reporting

Use conservative theta routing with step doubling (local relative target 0.001),
dyadic subdivision up to 64 per original interval and an implicit conservative
step at the limit. Pass accepted integrated flux between reaches, respecting
different internal grids at confluences. Count cap and precision-limited steps;
the latter deal with vanishing discharges at the binary64 representability
boundary, not a physical recession floor. Neither local tolerance nor conservation
proves a global discharge-error bound. Only ordinary reach topology is supported;
translations, storage and channel exchange are refused. The adaptive profile
refuses compiled requests explicitly.

The internal substeps are not reported hydrograph ordinates. The exact public
output clock tokens matched python-cmd across all 50 M17 sites in each controlled
case: 49 samples at 30 min for nonlinear and linear, 97 at 15 min for refined
nonlinear, all spanning 0–24 h. All adaptive peak sample indices also matched
fixed-64 conservative routing (not a claim of native agreement).

## Controlled comparisons and performance

Frozen original CATG and artificial controlled storm/parameters from the private
research plan; not observed original event calibration or native validation.
Linux x86-64, CPython 3.12.16; median of three warmed runs including prepared
model execution, routing and results, excluding file reads and compilation.

| M17 case | Engineering-v1 s | Adaptive s | Fixed 64 s | Adaptive closure m³ | Largest adaptive vs fixed-64 peak error | Largest ordinate error / reference peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nonlinear, 30 min | 0.01745 | 0.67996 | 1.32175 | +0.003913 | 0.2391% | 0.3076% |
| Linear, 30 min | 0.00457 | 0.81794 | 0.42529 | +0.000000723 | 0.3428% | 0.4413% |
| Nonlinear, 15 min | 0.03684 | 0.99560 | 2.57360 | +0.003135 | 0.2367% | 0.2543% |

Previous engineering-v1 physical imbalance on the same controlled cases was
+157,499, +223,205 and +235,967 m³ respectively. For the 30 min nonlinear
event the outlet peaks were 40,610.575 (engineering-v1), 40,660.554 (adaptive)
and 40,662.804 m³/s (fixed 64). Fixed-64 is a secondary numerical comparator,
not ground truth. The earlier stability-only adaptive trial was rejected after
substantially larger differences; the step-doubling accuracy criterion is necessary.

| Synthetic case | Engineering-v1 s | Adaptive s | Fixed 64 s |
| --- | ---: | ---: | ---: |
| 3 reaches, 48 intervals | 0.000268 | 0.007324 | 0.026003 |
| 17 reaches, 200 intervals | 0.001597 | 0.146832 | 0.591783 |
| 90 reaches, 384 intervals | 0.020089 | 1.585613 | Refused |

The large dry-tail witness exposed an existing fixed-64 nonlinear root
iteration failure. Adaptive completed with physical closure below 0.000001 m³.
Adaptive is not uniformly faster than fixed-64 and remains substantially slower
than engineering-v1. It is a candidate for explicit use, not an unconditional
replacement. Further profiling and convergence studies are needed before
default admission; no native speed comparison is available.
