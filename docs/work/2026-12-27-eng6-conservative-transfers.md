# ENG6 conservative transfers and mixed controls (#494)

## Routing contract

The explicit fixed and adaptive Python profiles support supplied DESIGN prescribed,
formula and bounded table transfers, including concentrated or distributed
withdrawals and diversion/recovery. The reporting clock and existing code-19
quantities and site identities are retained. A positive stored template supplies
external water at each use. A physically diverted branch has one permitted
recovery and remains in off-channel storage if it is never recovered. Distributed
recovery applies the prepared physical half-length shares to the stored flux.

The adaptive transfer control traverses the exact union of the retained dyadic
partitions, including one-sided flux at discontinuities. The fixed control
retains each cell's flux shape from the route kernel: affine for trapezoidal
steps and constant for implicit steps. Prescribed forcing is affine on its own
source clock. Withdrawal integrates `min(available, demand)`. Formula thresholds
and table knots split the integration domain. Affine crossings use the analytic
intersection. Power-law clipping uses bounded monotone root refinement and
analytic integration between the threshold, extrema and crossings. Near-complete
power-law withdrawals integrate the small remaining branch independently at
72-digit local decimal precision to avoid subtracting rounded totals. The fallback
uses binary64 input values exactly, with its own rounding and exception policy. The method
retains affine pieces and projects unresolved within-tick or within-cell shape
to a nonnegative constant preserving its volume. A curved or kinked
projected flux becomes the valid input to subsequent controls and reaches. This
projection has finite resolution and affects the downstream numerical solution.

Sampled diagnostics alone do not establish the transfer or terminal mass. Each
local record exposes actual upstream/downstream/transfer volumes, transfer
direction, signed external contribution and any diversion storage change.
Whole-system continuity includes retained diversion, reach and fixed-storage
changes, and water still in transit from a positive translation. Each external
transfer is counted once. Intermediate print sites are excluded from the mass
boundary. A running hydrograph of 0→3 m³/s with a demand of 1 m³/s over one hour
withdraws 3,000 m³ and leaves 2,400 m³. The reporting samples of 0 and 1 m³/s
would give 1,800 m³ for the withdrawal by trapezoid.

Conservative storage in transfer networks uses the admitted parametric law
without drawdown or elevation state. The typed conservative profiles can
combine it with positive translation. Positive translation delays the actual flux by an
integer number of reporting intervals up to half the reporting grid. Long or
negative shifts, tabulated/weir conservative storage, and unsupported source
layouts are explicitly refused. The ordinary supplied transfer profile permits
compiled reaches with the admitted storage and translation controls. Parametric
storage uses the selected reach backend. The existing tabulated free-weir and
translation operators remain shared. Adaptive nonlinear controls use the same
Python integration operator with either reference or packed flows. The packed
reach and join kernels still execute when selected.

## Authored source witnesses

The [earlier ordinary result](2026-12-27-eng6-transfer-qualification.md) admitted
11 of 13 compiled transfer witnesses. The new 13 of 13 result includes both
storage witnesses. Generated-event binding, pervious single-ISA prepared rainfall
and schema-5 Monte Carlo replay are covered separately in [PR #500](https://github.com/Chain-Frost/pyrorb/pull/500).

The 13 retained authored inputs use PyRomb `202732c1f7f2b7135595062820d8167366ca8bc3`
and the immutable donor files from PyRORB `32f97b36962e9e739c6bbe3f1013079b7d8448da`.
The existing authored witness constructor validates the donor blob identities.
All 13 computed for each of fixed 64 substeps, adaptive reference, adaptive
packed, ordinary reference and ordinary compiled reaches. Both reference/compiled
pairs agreed exactly on all 58 print/diagnostic hydrographs, 1,490 ordinates,
clocks, control order and internal diagnostics. The source check matched CMD
by diagnostic identity where storage reports use a different presentation order.
All conservative executions passed their explicit local and actual terminal
continuity checks. Prescribed withdrawal was 2,700 m³ (fixed and adaptive).
Formula withdrawal was 63,189.751 m³ fixed and 63,192.094 m³ adaptive. The
recovered diversion cases had zero net diversion storage and external exchange.

The table shows per-case maxima across all available print and diagnostic series
against the same-input offline **Python CMD proxy**, using the existing full-series
`assess_cmd_deviation` comparator. Q columns divide absolute ordinate errors by
CMD peak. Peak and sampled trapezoidal-volume percentages use their matched CMD
quantities. The time difference is the largest absolute first-peak shift in
reporting increments. Retained original observations are unchanged. These are
observed deviations, and the largest adverse departure is retained.

| Witness | Fixed max Q / RMS Q / peak / sampled volume (%) / shift | Adaptive max Q / RMS Q / peak / sampled volume (%) / shift |
| --- | --- | --- |
| inflow | 13.8603 / 4.0469 / 11.2828 / 0.1124 / 1 | 13.7660 / 3.9768 / 11.1068 / 0.2205 / 1 |
| valid-out | 13.8603 / 4.2928 / 12.8656 / 0.1523 / 1 | 13.7660 / 4.2411 / 12.6651 / 0.2552 / 1 |
| silent-9 | 11.2828 / 3.8484 / 11.2828 / 0.1124 / 0 | 11.1068 / 3.8034 / 11.1068 / 0.2205 / 0 |
| formula | 28.0408 / 9.6689 / 19.0784 / 2.7024 / 1 | 26.5289 / 9.5276 / 18.7764 / 2.6631 / 1 |
| table-valid-in | 15.6376 / 4.5463 / 12.5174 / 1.5657 / 1 | 15.5312 / 4.4690 / 12.4082 / 1.7804 / 1 |
| lateral-prescribed | 18.7305 / 6.3370 / 12.0405 / 1.3808 / 1 | 18.5643 / 6.2845 / 11.8742 / 1.4072 / 1 |
| lateral-count-exceeds-remaining | 18.7305 / 6.3370 / 12.0405 / 1.3808 / 1 | 18.5643 / 6.2845 / 11.8742 / 1.4072 / 1 |
| diversion-0 | 20.9661 / 6.0399 / 10.7166 / 0.2401 / 1 | 20.7938 / 5.9655 / 10.4136 / 0.2608 / 1 |
| diversion--1 | 25.2296 / 7.2941 / 18.0514 / 0.5730 / 0 | 25.0925 / 7.2346 / 18.0154 / 0.5653 / 0 |
| area-free-nonlinear | 1.4440 / 0.3290 / 0.8933 / 0.1014 / 1 | 1.0342 / 0.2496 / 0.7829 / 0.1898 / 0 |
| area-free-branches | 1.2101 / 0.2953 / 0.6604 / 0.0006 / 0 | 0.9158 / 0.2162 / 0.4968 / 0.1934 / 0 |
| isa-cross-boundary-inflow | 4.4058 / 1.2998 / 4.4058 / 0.0935 / 0 | 4.2320 / 1.2487 / 4.2320 / 0.1202 / 0 |
| area-free-reservoir | 0.0809 / 0.0545 / 0.0102 / 0.0234 / 0 | 0.4074 / 0.0910 / 0.0754 / 0.2483 / 0 |

The control and network tests independently cover affine and nonlinear clipping,
exact common grids including hidden table overflow, explicit and implicit fixed
cell shapes, both diversion directions, retained and recovered branch volumes,
distributed shares, wet-start refusal, parametric storage and retained terminal
translation volume. The existing cross-ISA witness tests stay in compiled CI.

## Prepared-routing timing

Linux x86_64, CPython 3.12.16, Numba 0.65.1, NumPy 2.3.5, shared AMD EPYC
9V74 host with nine visible CPUs. The same 13 authored cases were prepared once
and each mode computed nine times per case. Warmed case medians from eight runs
ranged 20.46–125.10 ms fixed, 3.73–15.69 ms adaptive reference, and 0.59–24.40 ms
packed. The first packed execution included compilation and took 24.31 s while
other local qualification processes were active. These are observed shared-host
prepared-routing costs. Some cases were slower with packed reaches.

No native process was launched. Scientific acceptance and equivalence to native
routing remain open.
