# Issue #4 — explicit conservative wet-network routing candidate

2026-12-02 — Assignment G. This is a proposed independent numerical method, not a new default or an accepted replacement for the frozen engineering-v1 or CMD profiles.

## Reproduction and diagnosis

Authenticated #315 source distribution (artifact 15577323748, run 46824438017; main a7fccacf1b964a598680803f47dcac208789b1bf). Reused the existing authored benchmark preparation recipe. Effective 10,000-event request SHA-256 63abfd4002c344a3eb90f5cddfd6465fc7a7be109cf813dbc3968c94e5150ef6; first 64 records, 17 reaches, two sites, 60-minute source step, 201 output samples. Three naturally dry events completed; 61 wet events refused. All 61 finite negative targets reproduced, from -0.05233170775103761 to -0.006010981955757287. Original assessment had the same refusal pattern with Decimal and float64 preparation.

For storage s = k Q^m, in flow-hours, the trapezoid equation is s(Q1) + h Q1/2 = s(Q0) + h (I0 + I1 - Q0)/2. Its left-hand side is nonnegative and strictly increasing for nonnegative discharge. A negative target has no nonnegative solution. In zero-inflow recession the necessary condition is h <= 2 k Q0^(m-1). First reproduced event authored-00000001: Q0=0.021592576290849957, k=0.02208835341365462, m=0.8, I0=I1=0, h=1 hour; target=-0.009769201901609924, applicable limit 0.09513327450882192 h. This is a discretisation failure, not a root tolerance, preparation or input-domain defect.

## Candidate method conservative-theta/1

The caller explicitly selects 1..256 routing substeps per unchanged source/output interval (bounded fine grid). Use linear source interpolation and exact interval means. With h the explicitly selected routing interval and B the mean inflow, solve

    s(Q1) + h theta Q1 = s(Q0) + h [B - (1-theta) Q0].

Use theta=1/2 if abs(s(B)-s(Q0)) >= h/2 * abs(B-Q0); otherwise use theta=1 (backward Euler). For constant mean forcing the residual is monotone, and this condition brackets the solution between Q0 and B in exact arithmetic. Retain the existing nonlinear root implementation and tolerance. No clipping, water adjustment, hidden step refinement or fallback. Report actual implicit-step counts.

Transfer the actual integrated interval means (1-theta) Q0 + theta Q1 separately from endpoint samples through source addition and confluences. Store integrated interval inflow/outflow volumes and reach storage; integrate on the fine grid then aggregate to the original source intervals. Do not infer conserved volume from coarse endpoint trapezoids. Rainfall/loss computation, source/output clock and branch order remain unchanged. One shared network traversal, including H's unprinted physical terminal. The original route_reach and calculate_prepared_storm contracts remain intact. Candidate is exposed through calculate_prepared_conservative_storm and run_conservative_model with required routing_substeps. No persisted engine selection, default, schema, CMD engine, MC event identity or legacy profile is changed.

## Evidence

Local Linux CPython 3.13.5 source from authenticated #315 artifact, overlaid with G and the matching H single-storm changes. Artifact SHA-256 af02ecf70c41ada878252d3366d3f1e6a8702b7c9d7216321db5d5a932d42d98; sdist SHA-256 325d0b0712f53d82017ffe9affcf9b53dcf2c56dcdf12c86d4708beb0c2cf0c1. This is component execution, not an exact full H+G checkout. 110 focused tests passed (100 existing, 10 new). New controls include analytic linear/nonlinear recession, convergence, wet confluence, printed/unprinted terminal, explicit subdivision validation, direct float64 forcing and typed API.

Screened three retained wet events at explicit resolutions before choosing 64 substeps (0.9375 minutes) for a single bounded reassessment of the 61 previously refused wet records. All 61 completed, 122 requested series, 24,522 ordinates, no refusal. Whole-network maximum absolute storage/flux residual 1.2509179800923405e-6 m3 (relative 1.1049113524097283e-12); maximum absolute local source-interval residual 1.5074192560859956e-7 m3 (scaled relative 5.856066163861643e-11). Implicit steps 51,967. Final total reach storage at most 5.722575096507531e-7 m3. No dedicated dry rerun. Full scratch cohort JSON SHA-256 0f3cc4547c5d8521f7fbbf51e91d259e6e38687ca0ecb7de9b7adb7624258df9; this hash identifies local evidence, not a committed dataset.

Independent SciPy 1.17.0 LSODA storage ODE integration on authored events 1, 32, 63, with piecewise-linear source forcing and separately implemented topology, rtol=2e-9, atol=1e-12, max_step=0.05 h. Six series, 1,206 ordinates: max absolute ordinate difference / reference peak 0.00167425149%; max RMS / reference peak 0.0001424795%; max peak relative error 0.000057865%; max relative integrated-volume difference 8.439e-9%. One first-peak index differs (9 vs 10 on near-flat plateau); five agree. Oracle evaluates the physical nonnegative storage RHS for solver trial states; all sampled storage nonnegative. The production candidate does not clip.

Adverse evidence: 32 to 64 substeps changed some full hydrographs by up to 1.8346% of peak, so 64 is not a universal resolution recommendation. On event 63, 64 to 128 difference 0.0005182259%, 128 to 256 difference 0.0001294618%; at 256 a local scaled interval balance residual reached 1.090584e-8, beyond the existing 1e-9 policy. Do not relax that policy. Coarse endpoint trapezoidal volume differs from conservative flux volume by up to 0.4782833245381539%; do not substitute endpoint volume or imply subgrid peak capture.

## Qualification and coordination

Stack on Assignment H #318 to preserve its shared routing and terminal contracts. I #317 owns forcing preparation; J owns real-project comparisons; L owns independent review, integration and approval. Preserve the source/output grid and distinguish true interval volumes from sampled hydrograph metrics. No blanket acceptance of all timesteps, all substep counts, native equivalence, annual inference or general storage regimes. Retain #103 as separate deferred work.

The authenticated prior CMD baseline remains unchanged in implementation; fresh matched CMD comparisons and exact stacked source/wheel CI are still required. The source distribution lacks the full original regression fixture tree. Local component wheel was built but at initial commit its isolated execution is not yet verified. Do not promote the candidate to an engine selection or main until method/profile/clock/volume contract, practical resolution guidance, source/wheel gates and J's applicable comparison evidence are independently reviewed. No new native execution, broad MC campaign or performance qualification. See issue #4 and programme #1 for exact-head updates.
