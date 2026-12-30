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
