# ENG-05/06 — paired sampled-event baseline, 26 December 2026

A bounded pilot on public main `967800c7ce94016745c1309ec5d6b0910692209e`, not a native run, historical-project comparison, compiled-engineering test, repeat of #258/#265, or scientific MC acceptance. Reuse the actual product planning, preparation, saved checkpoint and frequency paths. No new runner, goldens or dependencies.

## Reproduction and provenance

- Use the existing authored model in `repo-scripts/benchmark_mc_execution.py:_authored_model` (11 subareas, 17 reaches, two sites, lumped Kc=0.5, m=0.8, continuing loss 0.1 mm/h), with the existing synthetic IFD, patterns and plan spec from `tests/test_monte_carlo_integration.py:_fixture`. Replace the fixture's embedded model with the benchmark model; set project identifier `eng_paired_pilot`, initial engine selection default, spec fixed m to 0.8 and one stratum count to 32. Keep seed 42, 60-min duration, 1–2% rainfall AEP stratum (mass 0.01), two TP choices and fixed storm IL 1 mm; 2,400 min dry tail (83 samples at 0.5 h), ARF region South-West Western Australia.
- Use `create_saved_sample_plan` once, then `prepare_saved_sample_plan` separately for explicit `python-cmd/cmd-6.44` and `python/engineering-v1`; order and sample IDs exactly paired. The CMD schema 3 and engineering schema 5 requests are **different** preparations for the same sample population, not a claim of bitwise-identical effective gross bins. No legacy native frequency weighting.
- Execute each via the existing `execute_mc_request` with one worker, default chunk/checkpoint size, explicit engine and runtime. For compiled CMD use `cmd_implementation="numba"` (the same CMD request) and a new ledger for each measurement; no resumed or cached rows. Verify via `iter_verified_mc_results`. Run `frequency_from_rows` with 0.011, 0.015 and 0.019 AEP targets; all remain incomplete because the pilot excludes 0.99 of probability mass. Use `iter_project_events` over the effective records' existing `project_event()` for full Q comparison (no native executable; compact CMD diagnostics as in MC). All event IDs, physical print IDs and complete clocks match. Use the existing `assess_cmd_deviation` function; no new metric.
- SHA-256 plan file `7a67c740a8248847c3f63193e9992db16ab4043ea1b6f0d7a476ddd48a08bf61`; sample file `da9cb7f15201a6de9f70eade34704d76635b59267d0a2f9b0b8957b177d84c4d`; effective requests CMD `cc33af2a84ab5eaabc83e9e9d11487772be835f18e858fb2b1d990fcc28f2744`, engineering `8d0ab753ffa8ba0eb55e002d88d82e3991fa4b59800d7d1b11d7142a380966ac`. Regeneration before full-grid comparison reproduced these digests exactly. All source files are in the pinned public checkout; scratch ledgers and request files are not fixtures.
- Shared Linux x86-64 AMD EPYC 9V74 host (9 logical CPUs exposed to Python), CPython 3.12.16, Numba 0.65.1, NumPy 2.3.5, llvmlite 0.47.0. Single worker; shared-host timing not a hardware acceptance benchmark.

## Paired results

Each implementation completed 32/32 events, 64 paired hydrographs, 5,312 ordinates. Compiled CMD versus reference CMD: exact Q, peaks, clocks and volumes for all sites. CMD site peaks range 37.5520–75.7340 m³/s. Engineering-v1 compared to reference CMD:

| Metric | Range or maximum |
| --- | ---: |
| Signed peak difference | −0.121374 to +0.290305 m³/s |
| Median absolute peak difference | 0.104319 m³/s |
| Signed peak percentage | −0.286983% to +0.383323% |
| Max absolute ordinate | 0.387938 m³/s |
| Max ordinate by own CMD peak | 0.603942% |
| Max RMS ordinate | 0.050124 m³/s |
| Max RMS by own CMD peak | 0.077421% |
| Peak index offset | 0 at all 64 sites |
| Signed physical trapezoidal volume difference | +66.2233 to +1084.8740 m³ |
| Signed physical-volume percentage | +0.062357% to +0.491133% |

No native inclusive reported volume was observed or inferred. Two different quantities (peak relative error and full ordinate relative error) must not be conflated. These are authored results; not evidence of the cause of an original large-network discrepancy, or proof of hydrological materiality, native defect, annual frequency or equivalence.

## Illustrative elapsed timings

One pilot measurement per runtime, fresh ledger. Stage wall times include request validation, routing, compact peak output and ledger/checkpoint writing; exclude sample generation, per-engine ARR preparation, full-grid replay and frequency calculation. Separate common plan 0.0035 s; separate materialisation CMD 0.0190 s and engineering 0.0143 s.

| Runtime | 32 event execution wall |
| --- | ---: |
| Python CMD reference | 0.8856 s |
| Python CMD compiled, initial import/JIT included | 6.5765 s |
| Python CMD compiled, warmed | 0.0401 s |
| Python engineering-v1 reference | 0.0569 s |

Engineering reference was ~15.6× faster than uncompiled CMD in this bounded MC pilot, but warmed compiled CMD was faster than engineering reference. This is deliberately a small baseline; no speed claim against the actual RORB CMD executable. Compiled engineering remains a separate ENG-03/05/06 qualification subject. Final comparison must separate startup, warm kernel, full project preparation, scheduling, output and frequency and not extrapolate this pilot to production workloads or 800,000 events.

## ENG-06a — prepared event runtime attribution optimisation

The compiled ordinary engineering backend (#470/#472) initially repeated distribution metadata
queries in every direct or supplied event dispatcher call. Capture one immutable runtime identity
per prepared event context instead, preserve per-event selection and optional dependency guards,
and capture a new identity for independently prepared contexts. No arithmetic or fallback changes.

A separate batch-only replay of the same 32 sampled events above (not saved ledger execution),
against local pre-change `e4011cd6a0efd72b85d91f0996c1a39d3b00399c` and the optimised source,
used CPython 3.12.16, Numba 0.65.1, NumPy 2.3.5 and llvmlite 0.47.0 on the shared Linux host,
nine exposed logical CPUs, one worker. Plan/sample and CMD request hashes reproduced exactly.
Engineering request hashes before/after were
`5d95e4765a73b1fcf8192ae29ddf7aaf63f00796ffbc6abd85d032011477a896` and
`0ccba9f718b9ce09990a0c65e3f68430d65f5f698d1e1e2a7dbd7a8ded45cf22`;
only the preparation context's implementation fingerprint and the 32 corresponding context-digest
fields changed. The effective sample and forcing fields were identical.

| Batch runtime | Before (s) | After (s) |
| --- | ---: | ---: |
| CMD reference | 1.5282 | 1.4301 |
| CMD compiled, first import/JIT | 10.1579 | 10.9334 |
| CMD compiled, warmed | 0.04127 | 0.04625 |
| Engineering reference | 0.05331 | 0.04796 |
| Engineering compiled, first JIT after CMD warmup | 1.2371 | 0.9343 |
| Engineering compiled, warmed | 0.19367 | 0.04245 |

Each engine/runtime completed 32 events, 64 hydrographs and 5,312 ordinates; within each engine,
reference and compiled Q, physical clocks, diagnostics and diagnostic-flow series matched exactly
before and after. A separate instrumented warmed engineering compiled batch decreased metadata
identity calls from 33 to one and distribution version reads from 99 to three. Profiled batch
elapsed fell from 0.437 s to 0.124 s, with identity attribution from 0.311 s to 0.009 s.
The observed warmed batch ratio is approximately 4.56×, not a production throughput or ledger
speed claim. Timing includes prepared context construction and full-grid routing, excludes request
generation, disk ledger/checkpoint/frequency work, and is one shared-host measurement per runtime;
the compiled engineering first call followed CMD import/JIT, not a cold standalone process.
No new native observation or 800,000-event extrapolation is implied.
