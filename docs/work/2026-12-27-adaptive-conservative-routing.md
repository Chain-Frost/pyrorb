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

## Initial controlled comparisons and performance (before optimisation)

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

## Follow-up optimisation on PR #487

Compared with the initial adaptive candidate (PR head
`fea96d9166ec71afa42ade4a1fbad49d0e8c5e7e`), the optimiser reuses calculated
half-step trials only when their initial states match, avoids interpolation
on aligned confluence grids, bypasses recursive dispatch on unit-width
intervals and uses the linear storage relation directly. It also avoids
further subdivision when all incoming endpoints and previous/trial outflows
are at most 1e-10 of the reach's incoming reporting peak. This latter rule
changes the numerical partition and is explicitly recorded as
`routing_negligible_flow_ratio`. It does not set Q or storage to zero or
discard integrated flux. Different upstream partitions can alter the
downstream wet interval partition; the small local threshold is not a
bound on the global resulting ordinate error.

Same frozen M17 inputs, all hashes reverified, Linux CPython 3.12.16, median
of three prepared warmed runs per candidate. No native execution.

| M17 event | Initial adaptive s | Optimised s | Speed ratio | Accepted steps before / after | Max absolute Q difference (m³/s) | Max Q difference / site peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nonlinear 30 min | 0.872 | 1.049 | 0.83x | 72,195 / 71,822 | 0.02390 | 0.000800% |
| Linear 30 min | 1.292 | 0.459 | 2.81x | 179,295 / 76,432 | 0.31384 | 0.010049% |
| Nonlinear 15 min | 1.469 | 1.315 | 1.12x | 94,887 / 94,669 | 0.02865 | 0.001145% |

Every print ID, reporting clock token and peak sample index agrees with
the earlier adaptive run (clock independently checked against python-cmd).
The nonlinear peak discharges are unchanged at every print; the largest
linear peak difference is 0.16352 m³/s, with outlet peak 7276.16205 to
7276.25129 m³/s. Maximum per-site integrated volume changes are 0.2945,
1724.8485 and 0.06884 m³ respectively; maximum relative site volume changes
are 0.0000000853%, 0.001200% and 0.0000000199%. Whole-network closure remains
below 0.004 m³ in all cases. The increased outlet volume is accompanied by
reduced final storage, not a water-balance loss. Source volume remains
345,410,850.425 m³.

| Synthetic network | Exponent | Initial adaptive s | Optimised s | Speed ratio | Accepted steps before / after |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 reaches | 0.8 | 0.01462 | 0.016 | 0.9x | 454 / 454 |
| 3 reaches | 1 | 0.02554 | 0.005 | 5.39x | 3,538 / 770 |
| 17 reaches | 0.8 | 0.20943 | 0.205 | 1.02x | 15,237 / 15,234 |
| 17 reaches | 1 | 1.17644 | 0.074 | 15.85x | 201,968 / 13,292 |
| 90 reaches | 0.8 | 2.36141 | 2.347 | 1.01x | 267,083 / 265,231 |
| 90 reaches | 1 | 13.51998 | 0.824 | 16.42x | 2,085,182 / 191,291 |

Synthetic results retain all peak values and indices, with maximum
peak-normalised ordinate difference 0.000300% and whole-network closure
below 0.000001 m³. The synthetic baseline used three warmed repeats;
optimised 90-reach cases used two, other optimised cases three. Shared-host
timings are variable; no general nonlinear speedup is claimed. The
linear-tail performance gain is substantial but remains model-dependent.
The adaptive profile is still opt-in and not a compiled implementation.

### Compiled regression found during follow-up

Installing the previously unavailable pinned Numba 0.65.1 exposed a
JIT compilation regression on the initial unmerged adaptive PR: registering
the shared root with an added keyword-only argument caused a Numba
argument-binding failure; making it positional still left adaptive-only
precision operations unsupported by JIT. Restore the exact pre-PR
ordinary nonlinear root and separate the adaptive root's normalised
interpolation and precision checks. The legacy compiled method is not
modified. All three M17 optimised discharge and integrated interval-volume
arrays replayed exactly after this correction. PyRomb source package
bootstrap verified the 42 needed blobs against pinned
`704180abd4a4b10f746f413ad4b6f74db2f964d8`; Git clone itself failed TLS
certificate verification. Local focused suite with Numba and PyRomb:
236 passed including the engineering compiled kernel, adaptive/fixed
routing and storage tests; hosted compiled qualification requested.
