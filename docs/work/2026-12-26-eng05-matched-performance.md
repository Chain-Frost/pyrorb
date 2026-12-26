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
