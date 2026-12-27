# ENG7 — compiled interval-volume weights

## Scope and exact baseline

Follow-up to [ENG5](2026-12-27-eng5-adaptive-performance.md), related to
[#103](https://github.com/Chain-Frost/pyrorb/issues/103). Baseline main
`2ccc2513c4d121216b6800d3b8dec68a64628417` includes ENG5 and PYR13.
Concurrent ENG6 [#493](https://github.com/Chain-Frost/pyrorb/pull/493) at
`9e8a7a01535c5f870cf14f11ed19ccd060ee70f1` concerns transfer/control coverage,
not this kernel. No changes to single-storm traversal, reference engine,
python-cmd, saved engine selection, reporting grid, or native validation.
Native validation remains paused.

The optional Numba compiled packed-flow path now forms each binary64
trapezoidal term and its reporting-interval offset in a single compiled scan.
The original arithmetic order, Python `math.fsum` per interval, final timestep
scaling and scale-independent cached weights are retained. No fastmath,
analytical routing, additional dependency, alternate solver or fallback.
The wrapper allocates exact-size local term/offset buffers bounded by the
existing reporting horizon; no retained scratch aliases. Invalid partitions
and compilation failures refuse explicitly. The private compiler helper
relies on its wrapper for buffer capacities.

Candidate compiled-module SHA-256:
`4a0b4345f8d1a7f1111533c1c2246c9de98511bb57bfe02d44598236f2fb5fad`.

## Matched synthetic workloads

Linux x86-64, AMD EPYC 9V74 shared host, CPython 3.12.16, Numba 0.65.1,
NumPy 2.3.5, llvmlite 0.47.0. Separate baseline/candidate processes, single
thread of event orchestration, prepared identical inputs. No guaranteed
dedicated CPU allocation. Use the existing
`repo-scripts/benchmark_adaptive_routing.py` workload and closure functions:
`_workload(sources, reaches, wet_steps, reporting_steps, exponent)` with
(2,3,4,48), (11,17,20,200), (60,90,40,384), each at exponent 0.8 and 1.0.
Time `calculate_prepared_adaptive_storm(..., reach_implementation="numba")`
once, then three times per case; assert the complete result equals the
first result and hash UTF-8 `repr(result)`. These are complete prepared-event
routing times, not isolated kernel or unprepared project times.

| Reaches | Exponent | Baseline warm ms | Candidate warm ms | Time change | Speedup |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 1.004 | 0.943 | -6.0% | 1.06x |
| 3 | 1.0 | 0.732 | 0.427 | -41.7% | 1.72x |
| 17 | 0.8 | 21.440 | 15.891 | -25.9% | 1.35x |
| 17 | 1.0 | 15.782 | 10.233 | -35.2% | 1.54x |
| 90 | 0.8 | 275.864 | 175.470 | -36.4% | 1.57x |
| 90 | 1.0 | 157.476 | 80.489 | -48.9% | 1.96x |

Cold first event (including all JIT): 7.304 -> 7.754 s (+6.2%).
Separate isolated numerical-kernel time was not measured for this increment.
Complete result equality (including hydrographs, storage, actual interval
volumes, diagnostics and continuity) on all six cases and repetitions.
Baseline and candidate complete-result hashes:

| Reaches | Exponent | SHA-256 |
| ---: | ---: | --- |
| 3 | 0.8 | `e87559ba65d98f732e1860e9e2461f193b00b5bb21c59a9f091234bc585b7203` |
| 3 | 1.0 | `9d7a70bb8eed7d65227c84e1bd29fea2b165b43aa6db87d6b941f88ac574aea3` |
| 17 | 0.8 | `10536357db003ef8d1b968d4f94e090736c43b4979fca906626647e24b39dc14` |
| 17 | 1.0 | `23ba7bc0159e50bdd1ef8ca98c0bf3ce7c2abdc21f0cfca828ad15e45d659ee7` |
| 90 | 0.8 | `77573de6dcd61fb8743a05cbf3317bb9f3279a39b3b2e6fcd3c3aeca104c9864` |
| 90 | 1.0 | `2106889e7a6f33e40eaa82c3828e0f5bd3398904ed735452ceaf398dfd8e6553` |

## Controlled private M17

Fresh matched replay of the same authorised frozen ENG5 event inputs
([private provenance #113](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113));
verified input hashes before running. Separate baseline/candidate processes
on the same environment as above, median of three warmed prepared-event
runs. Each repeat equals its first result. The unchanged Python-only
python-cmd reporting clock and printed IDs agree with the adaptive engine;
no native executable was run. All 50 printed sites match exactly across
baseline/candidate for every event. Private input/output records are not
redistributed.

| Case | Baseline warm ms | Candidate warm ms | Time change | Accepted steps | Samples |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nonlinear 30 min | 104.971 | 112.636 | +7.3% | 71822 | 49 |
| Linear 30 min | 64.861 | 43.569 | -32.8% | 76432 | 49 |
| Nonlinear 15 min | 166.860 | 124.148 | -25.6% | 94669 | 97 |

Cold first M17 event: 6.839 -> 7.562 s (+10.6%). Nonlinear 30-minute
regression is retained; three shared-host repetitions cannot establish its
cause or statistical significance. Results do not promise universal gains.

All complete numerical result dictionaries compare exactly. Absolute
differences in peak discharge, first peak indices, physical times,
actual interval volumes, storage, closure and subdivisions are zero;
percentage differences are 0% for nonzero denominators and undefined for
zero denominators. Closure is unchanged at -0.0016915202140808105,
2.384185791015625e-7 and -0.002394437789916992 m3, respectively.
SHA-256 of compact JSON (`asdict(result)`, separators comma/colon, no NaN):

- Nonlinear 30 min: `a9a76cb8b20fd2cdcd8ed84c3a4d2e8733e46c0f64e0ab1de45705ff09a1b056`
- Linear 30 min: `62e7a99641292426bac02793e95621cf86d4d81b98eb2a6fc99674aeee9130fa`
- Nonlinear 15 min: `41322980c660ecc001c0b2a465eb1aa42265f66246c113127d1c1891f1a4cf98`

## Software validation and independent review

- Focused source and installed-wheel adaptive/reach/conservative tests:
  187 passed each, 20 new weight-specific tests included. Installed tests
  ran outside checkout and verified the import location. Both runs had
  one third-party pytest deprecation warning. Build produced a wheel and sdist.
- Wheel SHA-256 `3e7e554f98613f2b95a96fdbd42b28af2edc789d895394b7dba2dd270fc7defe`.
  Sdist SHA-256 `858548332c42276bce3247e6f5945108656c7422e5e15d11a86801d32de41cfd`.
  These are local software-build receipts before this documentation-only update.
- Existing restricted corporate smoke, CPython `-I -B -S`, isolated source
  and wheel, only base typing_extensions 4.16.0, no package bytecode or native
  extensions, optional compilers absent and explicitly refused: byte-identical
  receipts SHA-256 `c687a47c46335303bb513d890480f46e4fad3e113d36899f3ba7fa815b4bfb52`.
- Ruff lint/format and strict Pyright for changed Python files passed.
  Added new test module to source/wheel compiled CI selection.
- Separate high-reasoning engineering review: 807 independently generated
  flows and 5691 volume calculations with mixed/dense dyadic grids,
  discontinuities, signed zero/subnormals, extreme magnitudes, overflow,
  invalid timesteps, maximum 15625-interval horizon and cache retry/scaling.
  Byte-identical candidate, ENG5 and reference results/refusal classes/messages
  (packed cache also identical to ENG5); receipt SHA-256
  `ce3ef811c9194a585a776c67053d996551184d024c9d1b74e7a81a395280ccd8`.
  Twelve malformed-wrapper controls and simulated Numba error also refused
  as intended. No merge-blocking finding; private helper capacity invariant
  must remain enforced by wrapper.
- Exact-head hosted CI and Codex review are separate acceptance gates.
  Final merge requires owner approval. This qualifies software equivalence
  to ENG5, not native scientific acceptance.
