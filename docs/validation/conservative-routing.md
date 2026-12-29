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
