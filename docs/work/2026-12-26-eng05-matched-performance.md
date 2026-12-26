# ENG-05 — bounded matched deterministic performance and diagnostics

Refs #467, #470, #472, #476. Benchmark source is the #476 head
`6b7582fc0e98c369aa74f9e4a53a01e66519ed75`, reconstructed from the
integration predecessor and the five verified changed blobs (local tree
`4d26fbff67a7f5ccd3ee5a0b4d05f40b51dcea68`). No native executable,
private evidence, MC study, golden changes or new acceptance criteria.

## Reproducible workload and scope

Reuse the authored model in [benchmark_mc_execution.py](../../repo-scripts/benchmark_mc_execution.py)
(`_authored_model`) and the existing ordered project API, not an additional
campaign runner. Keep its lumped Kc=0.5, m=0.8, IL 5 mm, CL 0.1 mm/h and
two print sites. For each profile below replace the catchment with:

- N sources, identifiers `area_{i}`, areas 1 + i % 4 km² (zero-based i).
- R ordinary natural reaches, identifiers `reach_{i}`, lengths 1 + i % 4 km.
- For the first N//2 sources, execute one code-1 per source/reach in
  increasing order, print `upstream` and store (code 3). Execute code-1
  for the remaining N - N//2 sources/reaches, join (code 4); route through
  remaining reaches (code 5) in increasing order and print `outlet`.
- Supplied uniform rainfall with W bins, each exactly 100/W percent of
  50 mm for each source, followed by the dry remainder. Timestep 0.5 h;
  T calculation increments, start 0. All shapes and gross depths match,
  but each engine retains its own effective binary32/binary64 arithmetic.
- Write one embedded project with this model. For eight ordered events,
  use `ProjectEvent(f"event_{i}")` with no overrides. These are repeated
  deterministic events, not independent rainfall samples. Prepare once
  via `prepare_project_events` with explicit engine, backend selection and
  `_detailed_cmd_diagnostics=False` (compact CMD output, complete printed Q).
  The engineering path retains its ordinary full source diagnostics.
  Measure preparation, first event, three warmed eight-event materialisations
  with `RoutingTiming`, and a separate cProfile replay. No reporting JSON
  serialisation, file I/O beyond opening the project, or event generation is
  included in the warmed measure. RoutingTiming includes dispatch, numerical
  preparation/routing, validation and diagnostic mapping, not just kernels.

| Profile | N | R | Area (km²) | W | Wet hours | T | Samples per print |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | 2 | 3 | 3 | 4 | 2 | 48 | 49 |
| Medium | 11 | 17 | 26 | 20 | 10 | 200 | 201 |
| Large | 60 | 90 | 150 | 40 | 20 | 384 | 385 |

CPython 3.12.16, Linux x86-64 shared AMD EPYC 9V74 (nine logical CPUs
visible), Numba 0.65.1, NumPy 2.3.5, llvmlite 0.47.0. One worker. Start a
separate process for each engine/backend; first small-profile event includes
lazy optional import and JIT but excludes Python process launch and initial
ordinary imports. Medium and large first events are already warmed in that
process. Host load varied substantially; these are illustrative measurements,
not a hardware SLA or independent attribution of size versus duration effects.

## Timings before optimisation

Median of three complete warmed batches (eight events), wall seconds;
parentheses are median dispatch/routing seconds on the same repeats.

| Profile | CMD reference | CMD compiled | Engineering reference | Engineering compiled |
| --- | ---: | ---: | ---: | ---: |
| Small | 0.05774 (0.05537) | 0.00662 (0.00450) | 0.00534 (0.00364) | 0.00475 (0.00278) |
| Medium | 0.52063 (0.51747) | 0.01189 (0.00891) | 0.04463 (0.03934) | 0.02295 (0.01860) |
| Large | 4.91758 (4.90709) | 0.04650 (0.03895) | 0.31653 (0.30875) | 0.16297 (0.15291) |

Small first-event seconds: CMD reference 0.02482, CMD compiled 9.52358,
engineering reference 0.00205, engineering compiled 1.94606. Initial
context preparation was 0.01595, 0.02457, 0.01999 and 0.03088 s respectively.
Medium CMD compiled one warm repeat took 0.19608 s; its other repeats
were 0.01151 and 0.01189 s. Do not extrapolate the medians.
At large size the warmed compiled CMD path is faster than engineering's
per-reach compiled backend; the latter still executes Python network
control, validation and reporting. Different internal diagnostic workloads
preclude a pure kernel throughput interpretation.

For a separate existing ordinary reach API measurement, use a prescribed
series of length n=49/201/385, beginning with zero, then 39 samples
`float(4*(i%5+1))` for i=1..39, then zeros. K=0.125, m=0.8,
dt=0.5 h; ordinary engineering floor explicitly true. CMD
`ReachGeometry(1,1.,1.,.125,450.)`, seconds=1800, membership=(1,);
call the existing reference or compiled CMD reach and retain Q. For
engineering use `route_reach` with explicit implementation. Warm once;
median of three 100-call repeats in seconds (includes reach API validation
and conversion, but no network, project preparation or output mapping).
Q was exactly equal within each engine.

| n | CMD reference | CMD compiled | Engineering reference | Engineering compiled |
| --- | ---: | ---: | ---: | ---: |
| 49 | 0.39640 | 0.00212 | 0.01828 | 0.00199 |
| 201 | 0.44328 | 0.00269 | 0.02398 | 0.00371 |
| 385 | 0.61045 | 0.00492 | 0.03353 | 0.00605 |

## Complete-grid agreement

Each implementation completed 24/24 events, two prints/event, 48 Q series
and 10,160 ordinates; no observed refusals in these three wet controls.
Within each engine reference and compiled results matched exactly for every
event ID, status, clock, print identity, Q, Python diagnostic mapping and
diagnostic flow series. All paired clocks and print identities matched
across the engines. Compare each complete grid using
`pyrorb.cmd_deviation.assess_cmd_deviation`. Since events within each
profile repeat exactly, table gives both distinct prints once rather than
eight duplicate rows. E-C means engineering minus Python CMD proxy;
volumes are trapezoidal physical horizon integrals, not native report totals.

| Profile/site | CMD peak (m³/s) | E-C peak (m³/s / %) | Max abs (m³/s / % CMD peak) | RMS (m³/s / % CMD peak) | First peak index (both) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small/upstream | 6.99485 | +0.000304 / +0.00434 | 0.005071 / 0.07250 | 0.000776 / 0.01110 | 2 |
| Small/outlet | 21.78583 | +0.001306 / +0.00600 | 0.014497 / 0.06654 | 0.002640 / 0.01212 | 3 |
| Medium/upstream | 17.54281 | +0.025004 / +0.14253 | 0.040929 / 0.23331 | 0.003708 / 0.02113 | 4 |
| Medium/outlet | 39.73938 | +0.182900 / +0.46025 | 0.201551 / 0.50718 | 0.021179 / 0.05329 | 4 |
| Large/upstream | 57.78207 | -0.198574 / -0.34366 | 0.684952 / 1.18541 | 0.044859 / 0.07764 | 6 |
| Large/outlet | 120.70015 | -0.293608 / -0.24325 | 3.380183 / 2.80048 | 0.217745 / 0.18040 | 6 |

| Profile/site | CMD physical volume (m³) | E-C volume (m³ / %) |
| --- | ---: | ---: |
| Small/upstream | 45562.53712 | +6.13536 / +0.01347 |
| Small/outlet | 136511.50936 | +52.17863 / +0.03822 |
| Medium/upstream | 487022.54519 | +96.97025 / +0.01991 |
| Medium/outlet | 1152052.97513 | +722.91704 / +0.06275 |
| Large/upstream | 3158990.97233 | +1754.99725 / +0.05556 |
| Large/outlet | 6487954.33041 | +11639.34704 / +0.17940 |

Peak clock offsets all zero (0.5 h per increment). No zero denominators
here; the comparator retains its undefined-percentage convention elsewhere.
This is neither direct native evidence nor a physical conservation test,
and the increased large-profile shape difference is not causal attribution.

## Profile-driven change

Large engineering reference cProfile (eight events) took 1.340 s, including
0.899 s in 720 reach API calls and 0.609 s in 276,480 scalar steps. The
diagnostic mapping recursively copied immutable numerical vectors with
`dataclasses.asdict`: 0.126 s, 211,928/8 calls to its recursive helper.
Avoid that work for exact ordinary StormResult instances; preserve a fresh
diagnostic dict and fresh translation mappings, unchanged optional key
omissions, immutable ordinates and subclass recursive serialisation.
No reach recurrence, validation, refusal or engine selection changes.

A controlled five-pair A/B replay in one process on the large profile,
alternating original recursive mapping and updated method on the same
prepared context, matched complete EngineOutcome objects exactly for
every event; median engineering reference 0.25164 -> 0.25440 s (no
demonstrated whole-batch improvement); engineering compiled 0.17925 ->
0.15380 s (about 14% reduction, shared-host variability substantial).
Separate profiled optimized replay no longer spent significant time in
recursive diagnostic copying. Most remaining reference time is the
nonlinear recurrence and most compiled cost is Python validation and
network work. No further speculative numerical optimisation is proposed.

Focused source checks: initially two conservative-report failures exposed
that StormResult has a specialised subclass; the final implementation
retains its original full recursive reporting. Final 180 tests in
single_storm, reach_routing, engineering_compiled, engineering_batch,
engineering_accuracy and conservative_routing passed. An additional engine
contract run could not complete 16 CATG-dependent tests because the pinned
optional PyRomb writer was absent; no substitute unpinned writer was used.
Ruff lint/format, strict Pyright for changed files passed. The final combined
tree must still be qualified with the existing integration CI and exact
source/installed reports; this component does not claim wheel, native,
statistical or broad scientific acceptance.

## Follow-up attribution of the large synthetic ordinate difference

Reproduce only the original 60-source / 90-reach large supplied storm,
with the same #477 source and reference implementations. Its adapted CMD
event input SHA-256 is
`bd2170ce9d7f82379f8e8f11ba4ddfdb20e7896e98e412f12bb33b47b054c9f8`.
Use the existing CMD `adapt_event`, `compute_geometry`, `prepare` and
`route_network` (detailed actual accepted Q/S and candidate histories);
engineering `prepare_run_model` and `run_model`. For the scratch
counterfactuals reuse engineering's existing ordered `_route_network`,
capture each callback input/output, and verify its original prints exactly
against the public API. No new runner, numerical source or public fixture.

Source forcing differences are small: maximum rainfall excess ordinate
4.7684e-8 mm, source Q ordinate 7.9473e-8 m³/s, and total engineering
minus CMD source trapezoid volume -0.135183 m³ on about 6.48 million m³.
Both traverse the same 90 reaches and branch order. Mean distance
112.026666667 km engineering, 112.026664734 km CMD. Max coefficient
difference 1.2370e-9 between engineering k and actual CMD stored
coefficient-seconds divided by 3600; m=0.8 versus stored 0.800000011921.

Reuse the same engineering recurrence and sequentially substitute CMD
effective source arrays, actual stored coefficient-seconds/3600 and m,
then the existing CMD stored addition and internal output rounding at
each reach. This is a diagnostic calculation, not a new backend.
The complete original and progressively substituted outlet differences:

| Engineering calculation | Max absolute Q change from original (m³/s) | Max absolute Q difference from CMD (m³/s) |
| --- | ---: | ---: |
| Original | 0 | 3.380182684 |
| CMD source only | 0.000002607 | 3.380183681 |
| Plus CMD coefficient and exponent | 0.000005553 | 3.380180159 |
| Plus CMD stored joins and emitted Q | 0.000035285 | 3.380180359 |

Thus input, geometry, combination and emitted rounding together do not
explain the observed sizeable discrepancy. Internal solver arithmetic is
not disposed of by those substitutions.

### Worst sample and causal control

The worst outlet ordinate difference is +3.380182684 m³/s at sample 5
(2.5 h elapsed): engineering 39.644953192, CMD proxy 36.264770508.
This is **the first wet sample**, following four initial-loss bins:
all 90 reaches have zero previous Q, S and I and positive targets at
sample 5. The recession floor cannot affect that sample. The
rounding-matched engineering run diverges at this sample on reach 1
(0.653956592 versus CMD 0.654067099). Differences then accumulate,
including across the confluence, with both signs possible locally.

| Reach (one-based) | Rounding-matched engineering minus CMD, sample 5 (m³/s) |
| --- | ---: |
| 1 | -0.000111 |
| 30 (first print) | +0.374611 |
| 31 (second branch begins) | -0.000685 |
| 60 (second branch end) | +0.326103 |
| 61 (following join) | +0.774117 |
| 70 | +1.563908 |
| 80 | +2.747730 |
| 90 (outlet) | +3.380180 |

For actual CMD accepted step state, define e = S/1800 + Q/2 - T,
where T is its clamped target in m³/s. All 90 first-wet targets are
positive; 50 residuals are negative and 40 positive, ranging
-0.122737088 to +0.008458269 m³/s (sum -2.276552645).
The maximum discrepancy of stored S from (stored coefficient-seconds
times Q raised to stored m) at this sample is 0.000117914 m³.

As a **retrospective explanatory control**, traverse the same network
on its prefix through sample 5, use the same stored source and addition
arithmetic, and solve the existing high-accuracy engineering root with
a deliberately adjusted target. For reach j with actual accepted CMD
residual e_j, and current incoming q (earlier state zero), the
engineering-hour target is (q/2 + e_j) times 0.5. Use actual CMD
coefficient-seconds/3600 and stored m, and store the emitted Q using the
same internal storage conversion. This reproduces both original CMD
prints **exactly at sample 5**: 34.440792083740234 and
36.2647705078125 m³/s, respectively. Without the observed residual
adjustment they are 34.81540298461914 and 39.64495086669922.
This demonstrates accumulation of the accepted-step residual as the
dominant mechanism for this particular leading-edge ordinate
discrepancy; it does not imply a predictive method for those residuals,
recommend relaxing the engineering root budget, or establish the cause
of any different original case. In particular the actual M17 case
requires separate matched analysis. No native defect is inferred from
a synthetic CMD proxy.

### Event physical balance

For each reach at each step use actual previous Q/S and prescribed
inflow, reconstruct raw target T0 and the actual clamped T. The signed
balance (outlet volume minus inlet volume plus storage change) is
1800 times the sum of accepted residual e and floor term (T-T0).
This decomposition independently matches integrated actual Q/S for
every CMD reach within 1e-5 m³. Both engines have zero initial and final
total reach storage. Sum over all reaches; internal transfers cancel
apart from CMD stored addition. Positive means excess accounted water.

| Quantity (m³) | CMD proxy | Engineering | Engineering minus CMD |
| --- | ---: | ---: | ---: |
| Source physical volume | 6480000.13518 | 6480000.00000 | -0.13518 |
| Signed raw-target floor contribution | 17840.50645 | 19593.67744 | +1753.17099 |
| Signed accepted root residual contribution | -9886.37592 | +0.00001 | +9886.37593 |
| Sum of local reach balances | +7954.13053 | +19593.67745 | +11639.54692 |
| Stored source/branch addition net effect | +0.06469 | negligible | -0.06469 |
| Outlet physical volume | 6487954.33041 | 6499593.67745 | +11639.34704 |

The CMD floor is active at 85 steps, engineering at 90; CMD absolute
accepted-root volume residual sums to 10276.61226 m³ versus engineering
9.52e-6 m³. The signed root-residual term accounts for about 85% of the
net outlet-volume difference in this balance decomposition; the two
terms are not independent causal effects because accepted states change
subsequent targets and floor activations. The larger engineering volume
is not by itself evidence of better conservation. Retain the adverse
floor results. No change to numerical implementation or policy.
