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
| ENG5 packed network | M17 compiled speedup 3.83×/6.33×/5.22×; 90-reach synthetic m=0.8 at 1938.0→329.0 ms and m=1 at 1321.4→175.1 ms. |
| ENG7 retained interval weights | Synthetic warm improvement 6.0–48.9%; M17 time change +7.3%, −32.8%, −25.6% respectively. Reuse the unchanged ENG5 vectors and source/wheel equivalence evidence. |

#494 exact linear prescribed external input covers six authored cases on fixed and adaptive grids, including clipped reach counts, distributed transfers and the ISA crossing. Integrated source volumes include 2,700 m³, 5,400 m³ at the crossing and 68,400 m³ in the area-free nonlinear case. Applicable adaptive compiled/reference outputs are exact. Differences vs compatible CMD remain, including 18.7305%/18.5643% max-Q for the lateral prescribed control on fixed/adaptive grids, both with a one-step peak shift. Subsequent supported transfers account for clipped withdrawals, table and formula exchanges, diversion/recovery, parametric storage and positive transport delay. Integrated balance, sampled volume, peak error and first-peak shift retain independent figures. General generated, observed and native comparison claims remain outside this evidence.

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
