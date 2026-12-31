# Fixed and adaptive conservative controls

[Engineering method](../ENGINEERING_METHOD.md) · [Continuity and formula divergence](storage-continuity.md)

The #4 64-event prefix of the authored 17-reach workload reproduced 61 wet refusals at finite
negative trapezoid targets and three natural dry completions. A nonnegative solution in
zero-inflow recession requires h≤2kQ0^(m−1). For authored-00000001, h=1 h exceeds 0.0951332745
h, yielding a target of −0.0097692019. The explicit theta method switches between midpoint and
backward-Euler weighting as needed to bracket the step and passes actual integrated flux between
reaches. The 64-substep recheck completed all 61 wet events, 122 series/24,522 Q, max
whole-system residual 1.25092e−6 m³. Three independent LSODA comparisons reached max Q
0.0016743% of oracle peak and one near-plateau peak-index difference. The endpoint trapezoid
differed from actual flux by up to 0.4782833%. Preserve the adverse 32-to-64 change up to
1.8346% of peak and the 256-step scaled residual exceedance of the unchanged 1e−9 limit. #327
Windows source/wheel review at `18b493d702a5708efaf6fd3262c8b4258ce09842` matched 20
deterministic events and 16 saved draws, 72 series/6,984 Q, residual maximum 1.899854e−11
relative. Common-grid selection and unobserved probability tails remained incomplete.

Adaptive step doubling retained the same three controlled M17 clocks at all 50 sites. The
authored nonlinear 30-min, linear 30-min and nonlinear 15-min runs showed max relative Q vs
fixed-64 of 0.3076%, 0.4413% and 0.2543%, with signed closure +0.003913, +0.000000723 and
+0.003135 m³. These are fixed-input model controls. An exact linear segment solves a single
reach (2.12e−13 m³/s max error) but shape representation between two reaches gives 4.3948 m³/s
error at the one-segment grid, falling to 0.0012148 at 64 segments. A large dry-tail fixed-64
control refused while adaptive closed below 1e−6 m³.

| Performance checkpoint | Bounded warm timing |
| --- | --- |
| #487 optimisations | M17 linear 30 min 1.292→0.459 s, 179,295→76,432 steps; nonlinear 30 min 0.872→1.049 s. |
| ENG4 | Baseline reference/guarded reference/compiled nonlinear 30 min 0.70570/0.57793/0.27571 s, linear 30 min 0.33841/0.30741/0.25341 s. |
| [ENG5 packed network](#eng5-packed-adaptive-network-benchmark) | M17 compiled speedup 3.83×/6.33×/5.22×. The 90-reach synthetic workloads went from 1938.0 to 329.0 ms at m=0.8 and from 1321.4 to 175.1 ms at m=1. |
| ENG7 retained interval weights | Later A/B against the integrated ENG5 baseline. Synthetic warm improvement 6.0–48.9%. M17 time changes were +7.3%, −32.8% and −25.6%. This used the same workloads and additional source/wheel equivalence checks. [ENG7 timing receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-27-eng7-compiled-interval-weights.md) |

#494 exact linear prescribed external input covers six authored cases on fixed and adaptive grids, including clipped reach counts, distributed transfers and the ISA crossing. Integrated source volumes include 2,700 m³, 5,400 m³ at the crossing and 68,400 m³ in the area-free nonlinear case. Applicable adaptive compiled/reference outputs are exact. Differences vs compatible CMD remain, including 18.7305%/18.5643% max-Q for the lateral prescribed control on fixed/adaptive grids, both with a one-step peak shift. Subsequent supported transfers account for clipped withdrawals, table and formula exchanges, diversion/recovery, parametric storage and positive transport delay. Integrated balance, sampled volume, peak error and first-peak shift retain independent figures. General generated, observed and native comparison claims remain outside this evidence.

## ENG5 packed adaptive network benchmark

The 27 December 2026 benchmark for #103 qualified the opt-in independent adaptive profile.
ENG5 integrated through [PR #492](https://github.com/Chain-Frost/pyrorb/pull/492).
The baseline was ENG4 (`ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b`, merged #488).
The measured product source was the ENG5 candidate before PYR13 integration, identified
below by its package-code digest. The original receipt is pinned in Git.
[Original ENG5 receipt](https://github.com/Chain-Frost/pyrorb/blob/9af268f74eddce1999255541de8fb3496c5455ed/docs/work/2026-12-27-eng5-adaptive-performance.md)

### Implementation and independent review

- Explicit Numba adaptive events retain owned compact binary64 sample and end/left/right triple
  arrays across reaches and confluences. One scratch array per event is bounded by the existing
  reporting horizon and 64 segments per interval. Accepted prefixes are copied before reuse to
  protect stored and printed branches from aliasing. Public reach and storm results remain
  immutable. Zero-K reaches preserve identity and subdivision diagnostics.
- The compiled two-pointer join uses common dyadic refinement, identical endpoint shortcuts,
  interpolation and ordered additions. It retains finite, capacity, alignment, grid and alias
  guards. Fastmath and disk JIT caching are disabled. Integrated flux weights retain Python
  `math.fsum` with the original ordering and scaling. Packed buffers are private and immutable
  by convention.
- Pure-Python reference recursion passes temporary split endpoints as scalars, avoids redundant
  mean and midpoint calculations and reuses eligible half-step trials. It retains the equations,
  immutable validated results and dependency-free reference path.
- Explicit Numba selection validates both adaptive modules even for events without storage or
  joins. Missing imports produce the existing unavailable-engine refusal. The existing compiled
  source/wheel CI lane covers the new confluence, packed and reference tests. The independent
  adaptive profile is the scope of this qualification. CMD kernels, default and saved engine
  selections and the fixed-grid solver are outside that scope.

Independent review found the lazy join-import refusal boundary and verified its fix before
qualification. The reviewer compared 400 deterministic random cases with discontinuous
partitions, zero K among the K values, m from 0.3 to 2, scales from 1e−290 to 1e290 and steps
from 1e−298 to 1e299. Both candidate backends exactly matched their respective baseline serialized
outputs, including signed zero, all flux, work and volume fields and refusal messages. Both
backends had 357 completions and 43 refusals and agreed on all completed results and refusal
classes. The 27 pre-existing reference/Numba exception-text differences were retained. The
review also checked horizon bounds (15,626 samples accepted, 15,627 refused), scratch alias
safety and disabled-JIT refusal. The reviewed source had no remaining blocking numerical or
contract findings.

### Public synthetic prepared events

The host was a shared AMD EPYC 9V74 running Linux x86-64 (kernel 6.18.64, glibc 2.41),
CPython 3.12.16, NumPy 2.3.5, Numba 0.65.1 and llvmlite 0.47.0. The A/B used separate,
sequential processes with shared-host contention. Prepared-event timings cover routing,
reporting and diagnostics, with preparation and source reads outside the timing window.
The first compiled event includes imports, cold JIT and event execution. It took 6.950 s
on ENG4 and 7.257 s on ENG5. The table gives median milliseconds from three warmed repetitions
per case, with speedups based on the displayed compiled medians.

| Reaches | m | ENG4 ref ms | ENG5 ref ms | ENG4 Numba ms | ENG5 Numba ms | Numba speedup |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 9.79 | 5.05 | 2.7 | 1.0 | 2.7× |
| 3 | 1.0 | 5.42 | 5.31 | 2.7 | 0.9 | 3.0× |
| 17 | 0.8 | 208.04 | 198.00 | 79.2 | 24.1 | 3.3× |
| 17 | 1.0 | 68.55 | 62.50 | 48.3 | 12.4 | 3.9× |
| 90 | 0.8 | 2110.31 | 2138.08 | 1938.0 | 329.0 | 5.9× |
| 90 | 1.0 | 790.94 | 841.73 | 1321.4 | 175.1 | 7.5× |

The 90-reach reference timings regressed by 1.3% (nonlinear) and 6.4% (linear). A separate
component A/B used 40 sources, 90 reaches, 48 wet bins and a 384-step horizon. It recorded
2.551→1.816 s and 0.553→0.258 s on that different workload. The reference timings describe
individual runs on a shared host.

All six complete result hashes were identical for both backends on ENG4 and ENG5. SHA-256 of
`json.dumps(asdict(result), allow_nan=False).encode()` binds the entire dataclass, including
sources, prints, storage, every interval volume and every reach subdivision diagnostic. Absolute
differences were zero. Normalized differences were zero for nonzero reference denominators and
undefined otherwise. Clocks, peak indices, closure and subdivision counts matched. The signed
closure in this table uses the public runner's convention (source minus outlet and storage change).

| Reaches | m | Sources | Wet bins | Horizon | Steps | Closure (m³) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 2 | 4 | 48 | 454 | `2.0484277420129704e-08` |
| 3 | 1.0 | 2 | 4 | 48 | 770 | `2.9103830456729235e-11` |
| 17 | 0.8 | 11 | 20 | 200 | 15,234 | `2.415292340838445e-07` |
| 17 | 1.0 | 11 | 20 | 200 | 13,292 | `4.190951585769653e-09` |
| 90 | 0.8 | 60 | 40 | 384 | 265,231 | `2.1742662990030886e-06` |
| 90 | 1.0 | 60 | 40 | 384 | 191,291 | `3.725290298461914e-09` |

The benchmark retains its fixed-grid 16/32/64/128/256-substep comparisons at three reaches.
The JSON includes all six payload hashes, exact timings, step counts, closure values and
package-code IDs.
[Raw warmed timings and exact result hashes](../work/2026-12-27-eng5-synthetic-timings.json)

To reconstruct the public trial offline, use the six prepared inputs above from the ENG5 benchmark
runner at `2ccc2513c4d121216b6800d3b8dec68a64628417`. Run it separately with
`--implementation reference --repetitions 3` and `--implementation numba --repetitions 3` against
each pinned package. The ENG4 package is available at the baseline revision above. For the measured
ENG5 package, apply the `src/pyrorb` changes in the merged ENG5 commit to an isolated copy of the
ENG4 source. Use `git diff 2ccc251^ 2ccc251 -- src/pyrorb` to obtain the four source changes. The
expected `package-code-v1-sha256` digests are
`95bd678ced3f2901549da4148c213df37614aedac47565dba64275789e30e9c6` (ENG4) and
`a150b21f0622b037a54228443c048d3bfa0470969dd8141bdaf8cb426bb9256d` (ENG5). The merged ENG5/PYR13 tree
contains additional package files. The runner at the pinned commit records complete result hashes
for both packages when run against each source tree, for example with `PYTHONPATH` pointing to its
`src` directory. [Pinned benchmark runner](https://github.com/Chain-Frost/pyrorb/blob/2ccc2513c4d121216b6800d3b8dec68a64628417/repo-scripts/benchmark_adaptive_routing.py)

A separate instrumented compiled pass took three warmed measurements after the initial
uninstrumented event for each case. Kernel measurements sum `_route` dispatch calls, excluding
joins, packing, unpacking, volume integration and storage. The paired complete-event and kernel
medians come from that instrumented pass, in milliseconds.

| Reaches | m | ENG4 event | ENG4 kernel | ENG5 event | ENG5 kernel |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 2.6 | 0.5 | 1.3 | 0.5 |
| 3 | 1.0 | 2.8 | 0.2 | 0.9 | 0.1 |
| 17 | 0.8 | 70.3 | 9.5 | 27.7 | 9.5 |
| 17 | 1.0 | 53.4 | 1.5 | 14.3 | 1.2 |
| 90 | 0.8 | 1970.6 | 85.0 | 314.3 | 78.9 |
| 90 | 1.0 | 1229.1 | 17.0 | 176.7 | 14.8 |

### Frozen private M17 replay

The same frozen replay used the five private archive parts 0 and 43–46 from custody commit
`d421ce9f3eecbf5e308650e3625a9c1f361c904f`. Verify part hashes against `BUNDLE.json`, ZIP CRC,
the unchanged original CATG SHA-256 and frozen PAR/STM hashes against the plan. The replay
verified only those parts and ran only the Python engines. It used three warmed prepared-event
runs like ENG4. Private evidence PR #113 is pinned at head
`806df0d4ea0bfd579316f0239415dba9c55c5ba6`.
[Private evidence PR #113](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113)

| Event | ENG4 ref ms | ENG5 ref ms | ENG4 Numba ms | ENG5 Numba ms | Numba speedup | Steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nonlinear 30 min | 817.792 | 861.024 | 422.035 | 110.079 | 3.83× | 71,822 |
| Linear 30 min | 504.142 | 452.679 | 541.710 | 85.599 | 6.33× | 76,432 |
| Nonlinear 15 min | 1330.683 | 1303.862 | 917.653 | 175.859 | 5.22× | 94,669 |

The first compiled event fell from 9.046 to 7.880 s in separate sessions, including import,
JIT and event execution. The nonlinear 30-minute reference time regressed by 5.3%. All four
execution variants exactly match complete `asdict` numerical result digests for each event.
All 50 print identities and 49, 49 and 97 physical clock samples respectively match
`python-cmd`. The 9,750 discharge ordinates per backend, all site actual interval volumes,
all reach inflow and outflow volumes, storage, peak and time/index, adaptive diagnostics and
continuity agree with ENG4. Absolute differences were zero. Normalized differences were zero
where the reference denominator was nonzero and undefined otherwise. The signed whole-network
closures (outlet plus storage change minus source) were −0.0016915202, +0.0000002384 and
−0.0023944378 m³ respectively. This is frozen-input Python replay evidence. Historical-project
scientific acceptance and native CMD validation remain separate.

The complete result hashes use the same SHA-256 and JSON serialization as the synthetic trials.

| Event | Complete result SHA-256 |
| --- | --- |
| Nonlinear 30 min | `1f94164b7bb34b72c0ddd00d1ec5bf1c3e52fea706eea7034506cce9e423d516` |
| Linear 30 min | `fb0294a59f258e4a7a8fecd874c722534d3f65f0c68733a0e58104273d6b5493` |
| Nonlinear 15 min | `7c4c503dd80e87eabd8fb6e70fb7b3d0870245fc330a058c491fb83b4b290740` |

### Local source, wheel and restricted-runtime qualification

The historical runs passed 167 focused tests from source and 167 from an installed pure-Python
wheel outside the checkout. Ruff 0.16.6 passed full lint and format checks. Strict targeted
Pyright 1.1.414 reported zero findings. Full-repository Pyright reported 299 diagnostics in
unrelated MCP and dependency typing, identical to ENG4 after normalizing the checkout path.
The local results cover the measured package. The combined integration head had separate hosted
quality and review gates. [Integrated PR #492](https://github.com/Chain-Frost/pyrorb/pull/492)

The public CMD offline preflight authenticated all 50 cases and 254 indexed files. Fresh source
and isolated-wheel `cmd_public_probe.py` runs produced byte-identical reports with 50 printed
passes, 48 scalar passes, two existing all-zero peak-time incompletes and zero scalar failures.
The probe used retained reference files. The wheel verifier checked every package source byte
and the isolated import origin.

The local wheel SHA-256 was `7205fc172f27b877e839cd93ce7ae49029c3f905253d3f2c0efec4dc9e28b93d`,
with the measured ENG5 package-code digest above. The wheel was installed with `--no-compile`
outside the checkout. A `python -B` smoke run with an import hook refusing numpy, numba and
llvmlite confirmed reference execution without optional imports and explicit Numba refusal.
The Linux simulation qualified only the stated restrictions. Endpoint policy on a corporate
Windows installation requires separate evidence.

### Profiling and later ENG7 qualification

Reviewer profiling attributed about 59–60% of instrumented 90-reach event time to Python
volume integration and 12–16% to storage validation. An uncommitted prototype compiled only
weight formation and retained exact Python `math.fsum`. Complete synthetic results matched,
and seven interleaved warm medians improved from 0.316 to 0.190 s nonlinear and from 0.190 to
0.107 s linear. The ENG5 receipt deferred adoption to separate review across the supported
domains and recorded direct width-one traversal, reusable stack and safe trial reuse as later
research. Analytical linear propagation remained rejected. ENG5 scope was single-event adaptive
routing, with native CMD qualification and owner merge approval separate.

ENG7 subsequently qualified compiled interval-weight generation against the integrated ENG5
baseline. Its later shared-host timing sessions and distinct result serialization give a separate
measurement from the ENG5 A/B above. [ENG7 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-27-eng7-compiled-interval-weights.md)

## Independent reach and network checks

The ordinary results below describe the [pre-correction baseline](https://github.com/Chain-Frost/pyrorb/pull/516).
See [ordinary recession refinement](#ordinary-recession-refinement) for the corrected behaviour.

At [9af268f](https://github.com/Chain-Frost/pyrorb/commit/9af268f74eddce1999255541de8fb3496c5455ed),
halving the step reduced maximum discharge error by about four on smooth
ordinary reaches. The [analytical controls](../../tests/test_reach_routing.py)
set Qᵐ = C + t³ and I = Q + 3kt² with t in hours and k = 0.4. Errors below
use the exact peak on the same grid. The maximum absolute event balance
residual was 1.60 × 10⁻⁹ m³. These cases did not require recession clipping.

| Exponent and initial state | 15 min | 56.25 s |
| --- | ---: | ---: |
| 1, wet | 0.57795% | 0.00224% |
| 0.8, dry | 1.46397% | 0.00570% |
| 0.8, wet | 0.54944% | 0.00213% |

A [two-reach cascade](../../tests/test_engineering_transfer_network.py) with
a triangular 3,600 m³ input gave a maximum terminal error of 0.0025042 m³/s
at 15 minutes and 0.00003831 m³/s at 1.875 minutes. The intermediate gauge
is internal. Both reaches still held water at six hours, totalling 153.75 m³
on the finest grid. Counting this storage closed the event within 10⁻⁹ m³.

### Sharp recession in the lateral inflow cases

In the [12 transfer cases and reproducible checks](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8213509193),
two count declarations describe the same physical lateral network. In each,
`engineering-v1` produced **488.864 m³ excess (0.712% of 68,700 m³)**.
The first reach received no flow from 1.25 to 1.50 h. Its initial discharge
over that interval was 29.217 m³/s. A trapezoid ending at zero would drain
more water than the available storage. Flooring the negative target to zero
leaves the excess in the integrated outflow. Extending the recession by
192 intervals preserved the discrepancy. Local transfers balanced.

For that first reach, a separate DOP853 integration of dS/dt = I − Q used
the same piecewise linear forcing. Maximum error on the 17 original reporting
times fell from 22.676% of reference peak to 2.317% after one timestep
halving and 0.002062% at 64 subdivisions. The first halving removed the
floor. Closing the balance alone did not establish hydrograph accuracy.

Across both horizons the other ten ordinary cases closed within 3.75 × 10⁻⁷ m³.
For all twelve cases the maximum absolute event residual was 5.864 × 10⁻⁶ m³
with fixed 64 subdivisions and 1.091 × 10⁻⁶ m³ with adaptive routing.
Use actual interval volumes for these conservative profiles. Trapezoids
through the sampled terminal flows differed by up to 318.056 m³.
These observations apply to the tested events only.

### Outlet accuracy on the same lateral network

An [independent three-reach integration](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8213584590)
used the same forcing and evaluated all 17 reporting times. Its sampled
terminal peak was 25.58851 m³/s at 1.25 h. The table scales the largest
absolute ordinate error by this peak. Volume error compares terminal
outflow with the independent estimate of 68,383.805 m³.

| Python profile | Peak time (h) | Maximum error | RMS (m³/s) | Volume error (m³) |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1.50 | 16.6082% | 1.44354 | +579.591 |
| Fixed 64 | 1.25 | 0.002771% | 0.000233 | +0.0121 |
| Adaptive | 1.25 | 0.15071% | 0.01261 | +2.4247 |

The ordinary profile also retained 90.727 m³ less water than the reference.
Subtracting this storage difference from its excess terminal discharge
volume gives the 488.864 m³ balance error above.

## Ordinary recession refinement

When the trapezoidal target becomes negative, even a zero right endpoint
would discharge more water than the reach holds. For ordinary storms at
steps up to 30 minutes, repeat the network from its original prepared
sources with 16 subdivisions per reporting interval. Use 64 and then 256
only if a finite negative target recurs. This is the same ordinary
trapezoidal method and selected reach backend throughout. Losses are
calculated once. Source and prescribed ordinates are interpolated linearly.
Apply exchange laws, clipping and confluences at the internal knots.
The event-local restart discards partial routing and diversion state.

A refined result keeps `routing_method="engineering-v1"`, records
`routing_substeps`, and exposes interval volumes, reach storages and
transfer balances. Use `outlet_interval_volumes_m3` for the printed sites or
`unprinted_outlet_interval_volumes_m3` for a separate terminal. Summing
trapezoids on the coarser reporting grid can miss the internal flux.
Unrefined results retain their original representation.

The first grid was chosen to resolve the demonstrated sharp recession
while limiting rerouting cost. Admissibility does not bound global error.
A negative target on a coarser reporting grid, a storage or translation
layout, an unrepresentable step, more than one million internal intervals
or failure at 256 subdivisions causes refusal. Refine the input timestep
or explicitly select an applicable conservative profile. Overflow and
unrelated solver errors do not trigger a retry.

Both lateral count declarations preserved the 17 reporting samples,
four diagnostics and site identities. The [independent storage ODE](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8213584590)
gives a sampled peak of 25.58851 m³/s at 1.25 h.

| Metric | Previous ordinary | Refined ordinary |
| --- | ---: | ---: |
| Sampled peak (m³/s) | 22.84661 | 25.57896 |
| Peak time (h) | 1.50 | 1.25 |
| Maximum error / ODE peak | 16.6082% | 0.04442% |
| RMS error (m³/s) | 1.44354 | 0.003739 |
| Terminal volume minus ODE (m³) | +579.591 | +0.194 |
| Absolute water balance error (m³) | 488.864 | 4.71 × 10⁻⁸ or less |

Both cases closed within 5.35 × 10⁻⁸ m³ with 192 additional dry steps.
The other ten supplied events retained their original results. Reference
and Numba outputs matched on all 54 series and 1,294 samples.
Warmed single-worker routing on Linux x86-64, CPython 3.12.16, Numba 0.65.1
took 4.22–4.43 ms per affected case in reference mode and 1.88–2.11 ms
compiled, up from 0.28–0.36 and 0.19–0.23 ms respectively (51 repetitions
per case, median, shared host). This includes the failed coarse attempt.
## Adaptive conservative routing and fixed-step refinement

PyRORB `ceb922d666eedcd734bf395b8fbfd8fafd3fda0b`, PyRomb writer `33a719463666e72573a94ed2895340f1007dbe49`, public donor tree `4ba15ad53a242f31cd04372263d955354389e2f1`. The cohort used the 12 supplied DESIGN inputs from PyRomb #37 and the separate retained area-free reservoir. Every CATG, PAR and STM hash matched the applicable receipts. The reporting increments, horizon and inputs were unchanged. The comparison used the reference reach implementation through `run_conservative_model` with 64, 128 and 256 fixed substeps or explicit adaptive routing. No native engine or python-cmd ran.

| Candidate / reference | Cases | Series / ordinates | Max absolute / RMS Q difference (m³/s) | Max abs. peak difference (m³/s) | First-peak index differences | Max terminal event volume difference (m³) | Max single-interval volume difference (m³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed64 / fixed128 | 13 | 80 / 2,136 | 0.001274 / 0.000399 | 0.001114 | 0 | 0.06937 | 1.670 |
| Fixed128 / fixed256 | 12 | 70 / 1,926 | 0.0003184 / 0.00009972 | 0.0002785 | 0 | 0.01734 | 0.4174 |
| Adaptive / fixed64 | 13 | 80 / 2,136 | 0.24876 / 0.06389 | 0.24876 | 1 | 73.744 | 397.422 |
| Adaptive / fixed128 | 13 | 80 / 2,136 | 0.24979 / 0.06421 | 0.24979 | 1 | 73.774 | 397.723 |
| Adaptive / fixed256 | 12 | 70 / 1,926 | 0.25005 / 0.06429 | 0.25005 | 1 | 21.357 | 227.182 |

Full-series maxima cover prints, downstream and actual-transfer diagnostics, and fixed-storage inflow/outflow. Volume metrics use recorded interval fluxes. Terminal event volumes exclude intermediate prints and diagnostics. The case and site of each maximum may differ. Per-series percentages use the reference peak for maximum and RMS Q, the reference peak for peak error, and the reference volume for event volume error. Percentages are undefined for zero denominators. Equal repeated diagnostic series retain their distinct site identities.

Each of the 12 complete three-level cases showed a ratio of 3.9997–4.0007 between the maximum 64→128 and 128→256 sampled Q changes, consistent with second-order fixed-grid convergence over this range. The cross-ISA case computed at 64 and 128. At 256 it refused with `solver_numerical` at reach 3, reporting interval 7. The natural-reach continuity residual was 8.57444 × 10⁻⁵ m³ against the existing 6.06852 × 10⁻⁵ m³ local bound. The run was excluded from pairs requiring fixed256. No tolerance change or fallback was used.

Against fixed256, the adaptive maximum absolute Q and RMS differences occurred at the table-inflow downstream diagnostic. The largest normalised maximum Q difference was 1.441% at the formula withdrawal downstream diagnostic. The area-free nonlinear intermediate Reach one print was the only first-peak shift. Adaptive selected index 6 (3.0 h), while each fixed grid selected index 5 (2.5 h). At those two samples adaptive had 5.868112 and 5.875379 m³/s; fixed256 had 5.868838 and 5.862668 m³/s. The retained reservoir’s adaptive terminal peak was 0.003272 m³/s lower and physical event volume was 2.96836 m³ higher than fixed256. In the cross-ISA case, the adaptive terminal volume was 73.774 m³ higher than fixed128.

| Profile | Computed / refused | Worst absolute event / interval conservation residual (m³) | Sum of median per-case routing times (ms) |
| --- | ---: | ---: | ---: |
| Fixed64 | 13 / 0 | 5.8624 × 10⁻⁶ / 2.3050 × 10⁻⁶ | 290.0 |
| Fixed128 | 13 / 0 | 1.8229 × 10⁻⁵ / 1.3035 × 10⁻⁵ | 582.2 |
| Fixed256 | 12 / 1 | 3.2940 × 10⁻⁶ / 1.1628 × 10⁻⁶ | 1,051.8 |
| Adaptive | 13 / 0 | 9.4075 × 10⁻⁷ / 1.2189 × 10⁻⁷ | 63.8 |

The physical ledger used rainfall excess, actual external transfers, physical terminal volume, and changes in natural-reach, fixed-storage and retained diversion storage. The successful 12-case common subset took 57.4 / 258.5 / 514.4 / 1,051.8 ms summed medians for adaptive / fixed64 / fixed128 / fixed256. Times are seven warmed, rotated, serial calls per case/profile on a shared AMD EPYC 9V74 host with Linux x86_64 and CPython 3.12.16. Parsing, input checks, comparisons and serialization were outside the timer. These measurements do not establish CLI or Monte Carlo throughput.

A separate DOP853 check of the lateral-prescribed witness integrated the three storage equations on the published piecewise-linear forcing. Two tight solver tolerances agreed within 3.84 × 10⁻¹⁵ m³/s at the outlet grid. The outlet max error and event volume difference were 0.0001772 m³/s and +0.003024 m³ at fixed128, compared with 0.038564 m³/s and +2.42471 m³ for adaptive. This supports the fixed refinement for that witness. The adaptive output closes the physical ledger across the cohort but differs materially from the fixed-step limit at some sites. Acceptance thresholds and independent numerical references for the remaining cases are still required for broader scientific qualification.

### Replacement decision for adaptive v1

Keep adaptive opt-in. [Reproduction scripts and independent ODEs](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8214273500)
confirm the intermediate first-reach peak at 2.5 h for the area-free
nonlinear case. Adaptive peaks 30 minutes late there. The maximum
adaptive error relative to the independent peak was 0.2874% at that site,
0.4204% downstream of the table inflow and 1.4412% on the residual branch
of the formula withdrawal. These are case-specific measurements.

Adaptive is a promising choice for networks within its tested scope.
Standalone storage and translation, tabulated free-weir storage, some
delay layouts, legacy entry points and compiled Monte Carlo lack equivalent
coverage. Long horizons also face the adaptive tick limit. The follow-up below addresses the peak shift and cross-ISA refusal.
Wider control coverage and workload qualification remain open.

### Adaptive v2 and fixed-grid continuity

The v1 endpoint test can accept a step whose linear interpolation misses
the curvature of the hydrograph. Clipping a withdrawal can amplify that
error in the remaining discharge. Following the [flux-shape study](../work/2026-12-27-eng9-adaptive-flux-shape.md),
v2 checks the midpoint using the existing half-step trial. The two local
checks share a relative threshold of 0.00025. This is one quarter of the
v1 threshold and gave an accuracy margin on the three affected models.
The minimum step, reporting clock, volume integration, implicit and
precision safeguards are unchanged. Saved v1 selections retain their
previous behaviour, including the documented limitations.

The fixed-grid failure had a different cause. At reach 3, interval 7 of
the cross-ISA inflow case, all 256 nonlinear substep residuals had the
same sign. The original solve scaled its stopping criterion by the whole
storage target. This allowed an accumulated 8.57444e-5 m³ discrepancy
against a 6.06852e-5 m³ interval limit. The fixed solver now also caps the
residual by the substep flux scale, allowing for binary64 spacing and the
storage exponent within the original tolerance. The reporting residual
fell to −2.62e-10 m³. The continuity gate is unchanged. Fixed results can
differ slightly at any resolution.

#### Independent storage equations

Maximum absolute ordinate errors below are percentages of each DOP853
reference peak. Terminal volume differences integrate actual routed flux
and subtract the independent volume. The regression tests check both
series in each of the first three cases against a case-specific 0.05%
limit. This is an empirical test budget, not a global error guarantee.

| Case | Internal v1 → v2 (%) | Outlet v1 → v2 (%) | v2 terminal difference (m³) |
| --- | ---: | ---: | ---: |
| Area-free nonlinear | 0.28742 → 0.00792 | 0.40929 → 0.00526 | +0.14558 |
| Table inflow | 0.42041 → 0.01073 | 0.15770 → 0.00536 | +0.18146 |
| Formula withdrawal | 1.44123 → 0.02617 | 0.37676 → 0.00715 | −0.02712 |
| Prescribed lateral | — | 0.15071 → 0.00603 | +0.05970 |

The nonlinear first reach now peaks at sample 5 (2.5 h), matching
the independent solution. Its outlet still peaks at 4 h.

#### Convergence, conservation and cost

Use the same inputs, hashes, accounting and seven rotated repetitions
as the [13-case study](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8214273500).
Use this revision as the engine and set the recorded revision accordingly.
In the study scripts and [lateral check](https://github.com/Chain-Frost/pyrorb/issues/103#issuecomment-8213584590)
pass `adaptive="flux-shape" if n is None else False` using the local
substep variable (`substeps` in `run.py`). Run the fixed cases unchanged.
Linux x86-64, AMD EPYC 7763, CPython 3.12.16, NumPy 2.3.5, SciPy 1.17.0,
Numba 0.65.1, ryan-core 26.12.29.29 and ryan-hydrology 26.12.29.44.

| Method | Computed | Max absolute event / interval imbalance (m³) | Sum of median reference times (ms) |
| --- | ---: | ---: | ---: |
| Fixed64 | 13/13 | 4.01e-8 / 1.81e-8 | 239.7 |
| Fixed128 | 13/13 | 5.24e-8 / 2.13e-8 | 466.3 |
| Fixed256 | 13/13 | 6.34e-8 / 2.84e-8 | 896.3 |
| Adaptive v2 | 13/13 | 2.44e-6 / 1.32e-6 | 204.4 |

The largest absolute discharge change fell from 0.001274 to 0.0003184 m³/s
between successive fixed-grid refinements. Across 80 series and 2,136
ordinates, v2 and fixed256 agreed on every sampled first-peak time.
Maximum peak-normalised absolute and RMS differences were 0.02585% and
0.00825%. The largest interval volume difference was 20.019 m³ and the
largest event terminal difference was 2.822 m³, both in the cross-ISA case.
These are differences between methods, separate from conservation residuals.

A separate prepared-input comparison used one warm-up and seven timed
calls per case and backend. Reference and Numba agreed exactly for both
adaptive profiles on all 13 cases. The v1 result records matched the
#518 baseline. Summed median reference time rose from 43.7 to 199.0 ms
and Numba time from 14.3 to 36.8 ms. These shared-host measurements
exclude compilation and do not predict Monte Carlo throughput. Keep
v2 opt-in while evaluating wider workloads.

## Adaptive v2 integration resolution on a fixed clock

Reducing the report interval can leave the accepted integration mesh unchanged.
Use [the manufactured recession regression](../../tests/test_adaptive_convergence.py)
to separate those variables. Sixteen reporting intervals of 0.25 hours cover
the same four-hour recession in each run. Each dry interval carries 8, 16, 32,
or 64 equal incoming flux segments. Their endpoints are all zero, so inserting
these dyadic breakpoints preserves both the forcing and the exact solution.
The adaptive reach cannot step across an incoming breakpoint. The test counts
accepted steps and verifies that no further splitting or implicit fallback
occurs on this mesh. It compares every reported ordinate against the analytical
storage recession and checks integrated release plus final storage. The
convergence check covers smooth recession at four initial discharges for
`m` values of 0.5, 0.8, 1.0 and 1.2. Across the 16 controls, halving the
accepted step reduced maximum discharge error to 0.249977–0.250001 of its
former value. The finest maximum error was 4.003 × 10⁻⁷ of initial discharge.
Finite-time extinction can activate
a different step rule, as documented in [the #519 qualification](https://github.com/Chain-Frost/pyrorb/pull/519).

The [mixed-network tests](../../tests/test_area_free_channel_routing.py) retain
the public area-free prescribed pulse and combine one natural reach, parametric
fixed storage, and a one-hour transport delay. On a one-hour clock the linear
reference uses the closed-form ramp response of two cascaded reservoirs.
The optional SciPy reference repeats the nonlinear storage-state integration
at two DOP853 resolutions and uses a half-hour reporting clock. Both tests verify
intermediate and terminal hydrographs, first reporting-peak indices, actual
interval and event volumes, nonempty storage remaining at the finite horizon,
and transfer of the exact modeled interval flux across the delay. Run the
nonlinear reference with the existing `research` extra.

| Mixed storage law | Maximum terminal error (% of reference peak) | RMS terminal error (% of reference peak) | First sampled outlet peak (h) | Terminal volume difference (m³) |
| --- | ---: | ---: | ---: | ---: |
| Linear, closed form | 0.008898 | 0.004979 | 5.0 | −1.3372 |
| Nonlinear, DOP853 | 0.004975 | 0.002765 | 4.5 | +0.3846 |

Fresh reference-backend replay at [the #519 merge](https://github.com/Chain-Frost/pyrorb/commit/2c5cc1cacf61aba7cafc49a01e2abdfe6be8436c)
authenticated the public inputs for all 13 retained transfer and reservoir
cases. The v1, v2 and fixed 64/128/256 modes computed on the original grids.
Across 80 diagnostic and printed series and 2,136 samples, v2 and fixed256
selected the same first peak at every site. Maximum v2 differences from
fixed256 were 0.025854% of the reference peak, 0.008249% RMS of the reference
peak, and 2.8223 m³ integrated volume at a single site. V2's largest absolute
whole-system balance residual was 2.441 × 10⁻⁶ m³. The maximum ordinate
difference between fixed128 and fixed256 was 0.000962% of the fixed256 peak.
The reference-backend medians summed to 632 ms for v2 and 649 ms for fixed64
on the shared host. These are different numerical accuracy levels and an
offline comparison, with no new CMD observation.

### Scope and recommendation

The conservative mixed path admits bounded ungauged parametric storage without
drawdown or elevation state. The typed-model gate requires a reporting interval
at most `2 ks` for `ms=1`, or at most 0.5 h with `ks >= 2` for `ms=0.8`.
A positive translation delay must be an integer number of reporting intervals
and at most half the sample count, rounded down. Both conservative paths
computed the mixed pulse with a four-increment delay on a nine-sample grid
and refused a five-increment delay. Both conservative paths refused the
standalone linear-storage rainfall case. Adaptive refuses at the initial
control gate. Fixed routing reaches the storage control without its
transfer-enabled storage handler. Table-based storage, elevation or drawdown
state, and more general translation and generated mixed-event inputs require
their own qualification.

The established public benchmark can compare v2 with v1 using
`python repo-scripts/benchmark_adaptive_routing.py --implementation numba --flux-shape`.
Omit the flag for v1. Compare warmed medians, fixed-grid errors and accepted
steps for matched workloads on the same interpreter and host.

The frozen M17 Python replay used the same three hash-verified events and
reporting clocks as the earlier private study. Both adaptive profiles matched
between reference and Numba on their complete results. All 150 printed series
and 9,750 ordinates were compared against fixed256, with no first-peak shifts.
The largest whole-event v2 residual was 0.002590 m³.

| Frozen event | V2 max / RMS (% of fixed256 peak) | Fixed128→256 max (% of fixed256 peak) | V2 worst site integrated-volume difference (m³) | V1 → v2 Numba median (ms) |
| --- | ---: | ---: | ---: | ---: |
| Nonlinear, 30 min | 0.451906 / 0.098575 | 0.089813 | 8.3385 | 102.2 → 205.5 |
| Linear, 30 min | 0.014708 / 0.002655 | 0.000191 | 69.4526 | 114.1 → 194.8 |
| Nonlinear, 15 min | 0.182207 / 0.044559 | 0.091439 | 7.7712 | 215.2 → 555.3 |

Each warmed timing is the median of five calls with prepared geometry on a
shared AMD EPYC 9V74 host under Linux CPython 3.12.16 and Numba 0.65.1.
Many reaches used all 64 segments in a reporting interval. The nonlinear
fixed-grid comparisons were still changing at 256 subdivisions. The v2
error estimate and whole-event closure do not settle the discharge at those
sites. [Private frozen evidence](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113)

On the public 90-reach nonlinear benchmark, a warmed v2 profile attributed
about 28% of instrumented event time to interval volume processing, 18% to
storage evaluation and 23% to the compiled routing call and wrapper. A
scratch trial-reuse variant preserved complete numerical results on six
prepared benchmarks in both profiles. With nine interleaved warm repetitions
per case, the 90-reach v2 nonlinear and linear medians increased by 7.8% and
9.2%. The trial-reuse variant was discarded.

Retain v2 as an explicit profile. Use the independent reference for case
qualification where available, and check successive refinements on the same
forcing and reporting clock when relying on a discrete comparison. Assess
the nonlinear M17 sites at the subdivision limit before treating the current
fixed-grid comparison as converged. Comparable-accuracy workload timing and
wider mixed-control qualification are still open.

## ENG11 subdivision limits and equal-result timing

The six synthetic workloads in
[the adaptive benchmark](../../repo-scripts/benchmark_adaptive_routing.py)
use 30-minute forcing and reporting intervals. Starting at
`67330038c512b3875b485fd34f898b37097757c8`, run each cap in a fresh
process and isolated source copy, changing only `MAX_ADAPTIVE_SUBSTEPS`
in `reach_routing.py`. Changing this constant also changes the tick grid
and the maximum permitted horizon. No production setting changed.

For an independent reference, integrate each reach in discharge-hours,
starting dry, with dS/dt = I − Q and Q = (max(S, 0)/k)^(1/m). Interpolate
each source linearly within each interval. The two chains meet immediately
before the first shared reach. Integrate discharge at the first chain's
end and the final outlet as two extra states. Convert storage and volumes to
m³ by multiplying by 3600. Restart SciPy DOP853 at every forcing breakpoint
with relative and absolute tolerances 2e−12 and 2e−14 and step at most
1/8 interval. Against 2e−10, 2e−12 and 1/4 interval, maximum nonlinear
changes were below 1.23e−7 m³/s and 8.2e−8 m³. For linear chains use a
matrix exponential with source rates and constant slopes in the state.
The three-reach linear DOP853 check agreed with that solution within
8.3e−13 m³/s. These are synthetic continuous references.

Each cell gives the larger of the two site maximum absolute errors over
all reported ordinates, as a percentage of that site's reference peak.
All six peaks were positive at both sites. The final column counts reaches
that used 64 segments in at least one interval at the production limit.

| Reaches | m | v2 at 32 | 64 | 128 | 256 | Reaches at 64 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 0.011445 | 0.011413 | 0.011414 | 0.011414 | 3 |
| 3 | 1.0 | 0.015695 | 0.015695 | 0.015695 | 0.015695 | 3 |
| 17 | 0.8 | 0.023600 | 0.009501 | 0.007006 | 0.006763 | 17 |
| 17 | 1.0 | 0.011963 | 0.011671 | 0.011659 | 0.011659 | 16 |
| 90 | 0.8 | 2.08020 | 0.929564 | 0.010049 | 0.000298 | 90 |
| 90 | 1.0 | 0.22783 | 0.001031 | 0.004421 | 0.004769 | 88 |

On the 90-reach nonlinear case, increasing the limit from 64 to 256
raised accepted steps from about 291,000 to 814,000. Worst site RMS
error fell from 0.05942% to 0.0000180% of peak and maximum storage error
from 10.52 to 0.00895 m³. Absolute event closure stayed below 3e−6 m³.
At 256 the outlet first maximum was at index 7 (3.5 h) versus 20 (10 h)
in the continuous reference. The reference at index 7 was within
2.4e−12 of its maximum as a fraction of peak. Retain this timing
difference even on such a flat crest. Peak magnitude and closure alone
would miss substantial errors on the limbs.

The fixed-grid nonlinear comparison originally refused at 16, 32, 64,
128 and 256 subdivisions. At a dry front, adjacent binary64 discharges
can straddle a root with no representable interior value. The fixed method
now shares the precision-boundary treatment for tiny subnormal roots
including a positive previous discharge. When the lower state cannot meet the residual budget,
it transfers the remaining volume as actual interval flux. The
[regressions](../../tests/test_conservative_routing.py) include zero and
positive subnormal endpoints. At those five resolutions the maximum
errors were 4.702%, 2.080%, 0.9296%, 0.01005% and 0.000195% respectively.
A completed grid still needs a convergence check.

For comparable timing, run
`python repo-scripts/benchmark_adaptive_routing.py --implementation numba --flux-shape --compare-backends --repetitions 4`.
This checks complete adaptive results before and during alternating warm
pairs and records first calls separately. On shared Linux x86-64
(AMD EPYC 9V74, one process, Python 3.12.16, NumPy 2.4.6, SciPy 1.17.0,
Numba 0.65.1, llvmlite 0.47.0), all six v2 pairs matched on the baseline.
Warm 90-reach medians were 301 ms compiled and 6013 ms reference for
m = 0.8, and 195 ms and 3334 ms for m = 1. These timings cover prepared
events, exclude first-call compilation and are sensitive to host load.

Keep 64 and explicit v2 selection. Reaching the limit alone does not
identify inaccurate sites. Evaluate selective refinement against the
whole hydrograph and work count, including linear cases where a higher
limit increased error. This study does not establish native equivalence,
mixed-control acceptance or Monte Carlo throughput.

## Selective refinement on nonlinear recessions

Use `--nonlinear-only` with the paired benchmark above to time only m = 0.8.
For the storage law S = k Qᵐ, m = 1 gives linear storage. Keep linear
cases as correctness controls. Performance work targets nonlinear events.

The [selective recession test](../../tests/test_adaptive_convergence.py)
asks where a larger subdivision budget can improve accuracy. For zero
inflow and positive discharge, the storage response time is
τ = dS/dQ = km Qᵐ⁻¹ and Q″ = (2 − m) Q / τ². At each hourly boundary,
estimate the midpoint error of a straight chord over h = 1/64 hour as
Q″h²/8. If this exceeds the v2 shape tolerance times the initial peak,
route that hour in four quarter-hour blocks. Otherwise use one hourly
block. The same v2 solver handles each block. Only hourly samples and
summed physical releases enter the comparison. Four blocks allow up to
256 steps and impose quarter-hour boundaries even if v2 would skip them.

Start at 1 m³/s with m = 0.6, 0.8 or 0.9. Choose k so that the ratio
of one hour to initial τ is 1, 10 or 20. Compare all 17 samples against
the exact recession, including the initial peak. Check the balance of
every hour against the change in storage. The slow controls should keep
the original grid. For the faster controls the predicted benefit is
concentrated in the first hour. Test for at least a fivefold reduction
in maximum error relative to hourly blocks, equal maximum error to
four blocks throughout and RMS error within 1% of that finer schedule.
Check accepted step savings for the faster m = 0.8 and 0.9 controls.
At m = 0.6 both schedules may accept the same number of steps.

These are case-specific predictions. Accepted steps exclude rejected
trials and orchestration costs. They cannot establish a runtime gain.
The derivation assumes zero inflow and decreasing discharge. Rising
limbs, changing forcing, downstream flux breakpoints and mixed networks
need separate qualification before considering a production selector.

### A dry start needs the incoming ramp

For the hourly ramp I(t) = t from zero to 1 m³/s with k = 0.005 and
m = 0.8, the recession estimate vanishes at the dry start. The shortest
response time over the forcing range is 0.004 h. A 1/64 h tick exceeds
twice that time, where the linearised trapezoidal decay factor becomes
negative. The test therefore tries four blocks for this ramp.

An independent bound follows from the monotone exact solution 0 ≤ Q ≤ t.
At any t from 0.9 to 1 hour the preceding 0.1 hour has mean input at
least 0.85 m³/s. Storage increases by at most 0.005 discharge-hours,
so mean release is at least 0.8 m³/s. Monotonicity gives Q(t) ≥ 0.8.
Consequently τ lies between 0.004 and 0.004 × 0.8^(-0.2) hours there.
Bound the final lag L = t − Q by solving L′ = 1 − L/τ at those constant
limits, starting from 0 and 0.9 respectively at t = 0.9. The refined
endpoint must fall in that interval and the routed volume plus storage
must equal 1800 m³ within the test tolerance. The original v2 lag
is predicted to exceed the upper bound by more than the bound width. This is a single rising
limb control. It does not qualify a general forcing rule.

## ENG13 forcing-aware refinement across a network

The [existing benchmark](../../repo-scripts/benchmark_adaptive_routing.py)
offers an experimental schedule for dry-start ordinary networks with one
common nonlinear exponent below one. It leaves production routing, the
64-tick limit and saved profiles unchanged. Run with the compiled extra.

```shell
python repo-scripts/benchmark_adaptive_routing.py --implementation numba --flux-shape --nonlinear-only --compare-backends --repetitions 6
python repo-scripts/benchmark_adaptive_routing.py --implementation numba --flux-shape --nonlinear-only --refinement-study --repetitions 9
```

### How the intervals are selected

Let B be the sum of the individual source peaks and D the sum of absolute
source changes over one reporting interval. Opposing changes count even
when the combined inflow stays constant. For B > 0, evaluate each reach
response time τ = km B^(m−1). Divide the reporting tick (Δt/64) by the
shortest τ to obtain r. Where D > 0, select four blocks if r > 2 or
(2 − m) r² D > 8 ε B, with ε the v2 flux shape tolerance. The first check
screens for a possible sign change of the linearised trapezoidal response.
The second uses the recession curvature estimate as a heuristic for the
size of a forcing change.

Extend each trigger by ceil(sum(τ)/Δt) reporting intervals. This estimate
includes parallel branches and uses short response times at high flow.
It cannot bound downstream arrival or settling time. All branches use the
same schedule. The solver interpolates the original source ramps, carries
each reach's last discharge into the next window, joins the actual flux
segments, sums integrated releases and retains the original reporting
clock. Each block can use 64 ticks. Window boundaries also reset the
negligible-flow scale based on the window samples and carried state.
The comparison therefore includes that effect.

### Full-event comparison

The baseline was [#525](https://github.com/Chain-Frost/pyrorb/commit/cdce26b1f4e6a89724c458115e62b96782d900b1).
Linux x86-64 on a shared AMD EPYC 9V74, one process, CPython 3.12.16,
NumPy 2.4.6, SciPy 1.18.1, Numba 0.65.1 and llvmlite 0.47.0.
All three prepared m = 0.8 events matched exactly across both backends.
First compiled call including startup took 4.54 s. Warm paired medians
(compiled / reference) were 2.11 / 19.72 ms, 16.02 / 185.59 ms and
117.71 / 1588.52 ms respectively.

The separate study rotates three schedules over nine warm repetitions
using prepared source series. Timing includes schedule selection for the
selective run, routing and accounting. It excludes rainfall preparation,
JIT startup, result comparison and JSON output. One block reproduced the
ordinary v2 print ordinates, reach volumes, storage and accepted step counts.
The table reports the worse of two print sites for each error, using all
reported samples and each site's own continuous reference peak.

| Reaches | Blocks | Accepted steps | Median ms | Max Q error (%) | RMS Q error (%) | Max interval volume error (m³) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 3 | One | 2,127 | 1.97 | 0.0114135 | 0.00219865 | 2.0842 |
| 3 | Selective | 2,402 | 2.60 | 0.0114141 | 0.00218926 | 2.0476 |
| 3 | Four | 2,406 | 2.72 | 0.0114141 | 0.00218926 | 2.0476 |
| 17 | One | 23,818 | 16.53 | 0.00950118 | 0.00080222 | 0.8060 |
| 17 | Selective | 29,072 | 20.69 | 0.00676281 | 0.00062067 | 0.3322 |
| 17 | Four | 37,669 | 30.62 | 0.00676281 | 0.00062063 | 0.3322 |
| 90 | One | 290,721 | 119.85 | 0.929564 | 0.0594204 | 161.1891 |
| 90 | Selective | 358,351 | 158.87 | 0.00029764 | 0.00001819 | 0.1260 |
| 90 | Four | 897,672 | 371.03 | 0.00029764 | 0.00001803 | 0.1260 |

The independent reference follows the ENG11 branch layout. Integrate
storage in m³ and the two print flux integrals in seconds using DOP853.
Reset only the volume integrals at each half-hour source knot. Use
Q = (max(S, 0)/(3600 k))^(1/m), with exact linear source interpolation.
Tight settings (relative 1e−12, absolute 1e−11 m³, maximum step 112.5 s)
versus coarse (1e−9, 1e−8 m³, 225 s) changed discharge by at most
5.41e−7 m³/s, storage by 5.53e−6 m³ and interval release by 2.98e−6 m³.

On the 90-reach event, four of 384 intervals were selected (zero-based
4, 5, 40, 41). Maximum storage error fell from 10.519 to 0.00895 m³.
Event closure was within 2.8e−6 m³ on every grid even when one interval
missed by 161 m³. Selective routing still used 86,018 implicit steps,
versus 1,915 for four blocks throughout. First peak indices at the two
prints were (8, 10), (10, 12) and (6, 7) for one, selective and four
blocks, versus (32, 16) for DOP853. On the 17-reach case they were
(7, 14), (8, 10), (10, 20) versus (12, 20). Multiply indices by 0.5 h.
Reference discharge at those selected peaks was within 6.4e−12 of its
maximum as a fraction of peak. The crests are too flat to claim timing
agreement. Both three-reach peaks stayed at 2 h.

### Scope and limitations

The [two-pulse controls](../../tests/test_adaptive_refinement.py) check
opposing changes, a stiff tributary, true flux addition, storage and a
material recession tail. Use the compiled and research extras together
for all checks. The stiff case refined 16 of 17 intervals and accepted
more steps than uniform refinement. A draft assertion on its coarse
downstream interval 4 found a 1.83e−7 m³ residual against 108.676 m³
net storage change. The existing reach continuity rule scales by the
largest of gross inflow, gross outflow and absolute storage change, with
its existing 1e−12 floor. That rule passed without changing the solver.

Selective routing saved time against four blocks throughout on the large
events. It cost more than one block on every workload. The three-reach
maximum error increased slightly, and the 17-reach first print rose from
0.00242249% to 0.00245115%. Keep this schedule experimental pending
broader testing of forcing changes, long transit times and mixed controls.
These measurements establish neither native agreement nor a production
performance guarantee.
