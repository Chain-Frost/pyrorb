# Calibration throughput and ordered execution (#435, #117)

The [single-event search](2026-12-20-pyr7-c-calibration.md) now accepts
`workers=1` and `cmd_implementation="reference"` as explicit defaults.
The CLI accepts `--workers 4` and optional `--cmd-implementation numba`.
For Python scripts, call the parallel search under
`if __name__ == "__main__":` so spawned processes can import the module.

The parent validates and loads the DESIGN project once. Independent batches
of at most 256 trials share that snapshot, including original hashes. Each
batch reuses the existing routing geometry cache and discards it at the end.
Only scores, identifiers and failure rows return to the parent. Spawned work
uses at most one process per batch and preserves trial and tie order. One
batch runs locally. Worker counts must be integers from 1 to 61, the Windows
executor ceiling. Use one parallel level and avoid nesting per-event and
per-trial pools. Infrastructure exceptions propagate. Unsupported inputs
remain failed rows. No automatic fallback or parameter adoption occurs.

Search uses compact physical output. Reference and compiled paths retain
the same checked print series and physical clocks for scoring. Use explicit
trial replay for detailed diagnostics. Compiled selection requires the
compiled extra and records runtime versions in the JSON report.

## Reproduction

Run from the repository root with the candidate installed, or put `src` on
PYTHONPATH. The original mode reads the public regression register, verifies
the three source hashes, and stages a temporary project. Neither mode starts
a native process.

```sh
python repo-scripts/benchmark_calibration.py --count 10000
python repo-scripts/benchmark_calibration.py --count 10000 --workers 4
python repo-scripts/benchmark_calibration.py --count 100000 --workers 4
python repo-scripts/benchmark_calibration.py --count 10000 --cmd-implementation numba --warmup
python repo-scripts/benchmark_calibration.py --count 10000 --cmd-implementation numba --workers 4
python repo-scripts/benchmark_calibration.py --original --count 16
python repo-scripts/benchmark_calibration.py --original --count 16 --cmd-implementation numba --warmup
python repo-scripts/benchmark_calibration.py --original --count 10000 --cmd-implementation numba --warmup
```

Time spans the search API, including project preparation, process creation
and shutdown, routing, scoring and result aggregation. It excludes fixture
staging, trial construction and output serialisation. Warmup reports a
separate one-trial invocation. Spawned workers pay their own startup costs.
Ordered Python representation digests compare complete result tuples within
the measured runtime. They are diagnostic, not a portable serialization.

## Local observations

Linux CPython 3.12.16, Xeon Platinum 8573C, nine visible CPUs, Numba 0.65.1,
NumPy 2.3.5 and llvmlite 0.47.0. The host was shared and measurements
overlapped. Single observations describe these workloads only. The base was
`4ba15ad53a242f31cd04372263d955354389e2f1` with the changes in this PR.

The six-ordinate linear synthetic control measures short-event overhead.
Profiling 500 distinct routing trials showed substantial preparation and
serialization time. The search keeps the original model digest and reuses
geometry for adjacent loss trials instead of bypassing the project contract.

| Trials | Workers | Backend | Seconds |
| ---: | ---: | --- | ---: |
| 10,000 | 1 | reference | 9.538 |
| 10,000 | 4 | reference | 4.157 |
| 100,000 | 4 | reference | 47.693 |
| 1 | 1 | Numba first call | 13.619 |
| 10,000 | 1 | Numba warmed | 10.955 |
| 10,000 | 4 | Numba fresh workers | 49.615 |

All four 10,000-trial result digests matched
`ba766a5b0534ced23779dd5ee16efbeb24e7532a812e2d8302f05a7f77bc013f`.
The 100,000-trial digest was
`54c0a7380b23db037550ea3bebf4cb0ce94eef1ccfba6dea0c9caa6a17d458e8`.
Parent process peak RSS reached 112,004 KiB in the reference sweep and
254,852 KiB in the compiled sweep, excluding children. These are process
high-water marks over successive invocations.

## Nonlinear registered project

The `review-design-baseline` fixture contains five subareas, a nonlinear
exponent of 0.8, and 201 ordinates. Its model SHA-256 is
`8da6917f0523c485419855bc297f271657bb366e1ad363f26c766cddbe121b59`.
The peak target of 10 m³/s is synthetic. This measures routing and scoring
only, without assessing fit to observations.

The bounded 16-trial serial reference run completed in 17.593 s. The first
compiled trial took 11.136 s including startup. The warmed 16-trial run
took 0.044 s. Both 16-trial result digests were
`19c8d67a0069e76a17e2ebe02c9ae9be5eefd52e5f1b40261f982e025e85ad01`.
A separate warmed Numba search scored all 10,000 original-project trials in
23.508 s (425.39 trials/s) following a 12.225 s first call. Its digest was
`59f0bafd88581feb19661540b52a63320746ee01683ec092d9fceeb0deeb94f6`.
Only the bounded comparison above was checked against reference execution.
A larger 512-trial serial reference attempt reached the 160 s time limit.
Use explicit compiled execution for repeated long-event evaluations in
supported profiles and compare representative rows with the reference.
Short sweeps may benefit more from avoiding compilation altogether.

## Cross-component measurements

The following are provisional development snapshots. Recheck final integrated
software separately. No candidate had a refusal or scoring failure.

- Multi-event module SHA-256
  `4d8a7ab1ee0927bf80b56005070506c225f999a25a8ee4aa04cb1e77b226bef3`.
  For event indices 0–9 the synthetic storm depth was 20 + index mm,
  target peak 10 + index m³/s, and IL increased by 0.01 × index mm from
  each of the first 10,000 synthetic trials. Equal-weight mean absolute
  peak error used 100,000 event-candidate evaluations. Four workers
  completed in 61.858 s and serial execution took 119.234 s. The complete
  ordered result digest matched across both runs
  (`5c9b4731af19059a19656e224ffc8926682c2e8afcaf1494256be4ef45be7d68`).
- Multi-site module SHA-256
  `f6ceedb7623cbf02c680114a978d8f8c3799fd4ec19e6913c26cf8cce2a27a2b`.
  On the public dummy-design two-ISA gauge case the lower ISA retained
  Kc 8, m 1, IL 12 and CL 4. Upper ISA used synthetic trials with Kc raised
  by 1.5. Both target series came from baseline software execution. Serial
  reference execution completed 10,000 paired-site candidates in 43.499 s.

These software timings establish neither scientific calibration nor
statistical performance. They do not address native interactive FIT.
