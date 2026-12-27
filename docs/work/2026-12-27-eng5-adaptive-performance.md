# ENG5 packed adaptive network performance (#103)

Baseline `ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b` (merged #488).
All numerical work concerns the opt-in independent adaptive profile; no CMD
kernel, default engine, persisted selection, fixed-grid solver or native
observation changes. Native CMD validation remains paused.

## Implementation

- Explicit Numba adaptive events retain owned compact binary64 sample and
  end/left/right triple arrays across reaches and confluences. A single event
  scratch array is sized to the existing reporting horizon and at most 64
  segments per interval. Accepted prefixes are copied before reuse; stored and
  printed branches cannot alias scratch. Public reach/storm results remain
  immutable. Zero-K reaches preserve identity and subdivision diagnostics.
- The compiled two-pointer join uses common dyadic refinement, identical
  endpoint shortcuts, interpolation and ordered additions; finite, capacity,
  alignment, grid and alias guards are retained. No fastmath or disk JIT cache.
  Integrated flux weights retain Python `math.fsum` and its original ordering
  and scaling; no approximate summation. Private packed buffers are immutable
  by convention and must not escape into public APIs.
- Pure-Python reference recursion passes temporary split endpoints as scalars,
  avoids redundant mean/midpoint calculation, reuses eligible half-step trials,
  and keeps existing equations and immutable validated results. No optional
  dependencies imported by the reference path.
- Explicit Numba selection validates both adaptive modules, even when no storage
  or joins execute. Missing imports refuse with existing unavailable-engine
  classification; there is no fallback. Compiled source/wheel CI includes the
  new confluence, packed and reference tests via the existing lane.

Independent high-reasoning review found the lazy join-import refusal boundary;
fixed before qualification. Reviewer compared 400 deterministic random cases
with discontinuous partitions, K including zero, m 0.3–2, scale 1e-290–1e290,
step 1e-298–1e299. Both candidate backends exactly matched respective baseline
serialized outputs (including signed zero, all flux/work/volume and refusal
messages): 357 completed, 43 refused. Both backends agreed on all complete
results and refusal classes; 27 pre-existing reference/Numba exception-text
mismatches remain. Reviewer also checked horizon bounds (15,626 samples allowed,
15,627 refused), scratch alias safety, and disabled JIT refusal. No remaining
blocking numerical/contract findings in reviewed source.

## Synthetic prepared events

Linux CPython 3.12.16, AMD EPYC 9V74 shared host, NumPy 2.3.5, Numba 0.65.1,
llvmlite 0.47.0. Same six workloads and benchmark as ENG4, three warmed
repetitions per case; separate processes/sequential A/B sessions, shared host
contention (not controlled hardware throughput). End-to-end prepared event
execution includes network, reporting and diagnostics; excludes preparation
and source reads. First compiled event separately measures imports + cold JIT
+ event, not isolated compilation. Baseline 6.950 s; candidate 7.257 s.

| Reaches | m | ENG4 ref ms | ENG5 ref ms | ENG4 Numba ms | ENG5 Numba ms | Numba speedup |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 0.8 | 9.79 | 5.05 | 2.7 | 1.0 | 2.7x |
| 3 | 1.0 | 5.42 | 5.31 | 2.7 | 0.9 | 3.0x |
| 17 | 0.8 | 208.04 | 198.00 | 79.2 | 24.1 | 3.3x |
| 17 | 1.0 | 68.55 | 62.50 | 48.3 | 12.4 | 3.9x |
| 90 | 0.8 | 2110.31 | 2138.08 | 1938.0 | 329.0 | 5.9x |
| 90 | 1.0 | 790.94 | 841.73 | 1321.4 | 175.1 | 7.5x |

Reference 90-reach times were adverse (+1.3% nonlinear, +6.4% linear) in
this run. A separate component A/B using 40 sources, 90 reaches, 48 wet bins,
384 horizon recorded 2.551→1.816 s and 0.553→0.258 s; the latter is not the
same workload. No universal reference speed-up is asserted. The added complete
result SHA-256 in `benchmark_adaptive_routing.py` binds the entire dataclass
result incl. sources, prints, storage, every interval volume and every reach
subdivision diagnostic. All six same-backend and cross-backend hashes equal
ENG4; absolute differences zero, normalized differences zero for nonzero
reference denominators and undefined otherwise. Clocks, peak indices, closure
and subdivision counts unchanged. Existing fixed-grid comparison remains. [Raw warmed timings and exact result hashes](2026-12-27-eng5-synthetic-timings.json) are retained.

A separate warmed instrumented pass timed only `_route` dispatch (not joins,
pack/unpack, volume integration or storage), after initial uninstrumented
warmup; complete event medians vs kernel medians (ms):

| Reaches | m | ENG4 event | ENG4 kernel | ENG5 event | ENG5 kernel |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.8 | 2.6 | 0.5 | 1.3 | 0.5 |
| 3 | 1.0 | 2.8 | 0.2 | 0.9 | 0.1 |
| 17 | 0.8 | 70.3 | 9.5 | 27.7 | 9.5 |
| 17 | 1.0 | 53.4 | 1.5 | 14.3 | 1.2 |
| 90 | 0.8 | 1970.6 | 85.0 | 314.3 | 78.9 |
| 90 | 1.0 | 1229.1 | 17.0 | 176.7 | 14.8 |

## Frozen private M17 replay

Private [#113](https://github.com/Chain-Frost/runoff-routing-investigations/pull/113)
head `806df0d4ea0bfd579316f0239415dba9c55c5ba6`: retrieve the same five private
archive parts (0, 43–46) from custody commit `d421ce9f3eecbf5e308650e3625a9c1f361c904f`,
verify individual part hashes against BUNDLE.json, ZIP CRC and unchanged
original CATG SHA-256, plus frozen PAR/STM hashes against plan. No complete
archive verification or native execution. Same replay as ENG4, with full
`asdict` numerical results serialized and compared, three warmed runs.

| Event | ENG4 ref ms | ENG5 ref ms | ENG4 Numba ms | ENG5 Numba ms | Numba speedup | Steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nonlinear 30 min | 817.792 | 861.024 | 422.035 | 110.079 | 3.83x | 71822 |
| Linear 30 min | 504.142 | 452.679 | 541.710 | 85.599 | 6.33x | 76432 |
| Nonlinear 15 min | 1330.683 | 1303.862 | 917.653 | 175.859 | 5.22x | 94669 |

Cold first compiled event: 9.046→7.880 s including import/JIT; separate
sessions, not a compilation-only improvement. Nonlinear 30 min reference
adverse (+5.3%). All four execution variants exactly match complete numeric
result digests for each event; all 50 print identities and 49/49/97 physical
clock samples equal `python-cmd`. 9,750 discharge ordinates per backend, all
site actual interval volumes, every reach's inflow/outflow volumes, storage,
peak and timestamp/index, adaptive diagnostics and continuity agree with ENG4
(absolute and normalized differences zero where denominator nonzero).
Whole-network closure retained -0.0016915202, +0.0000002384, -0.0023944378 m³
respectively (outlet + storage change - source). No new native observations
or historical-project scientific acceptance.

Complete result hashes (SHA-256 of `json.dumps(asdict(result), allow_nan=False).encode()`):

- nonlinear: `1f94164b7bb34b72c0ddd00d1ec5bf1c3e52fea706eea7034506cce9e423d516`
- linear: `fb0294a59f258e4a7a8fecd874c722534d3f65f0c68733a0e58104273d6b5493`
- refined: `7c4c503dd80e87eabd8fb6e70fb7b3d0870245fc330a058c491fb83b4b290740`

## Local source/wheel and restricted reference

167 focused tests passed from source; 167 passed from installed pure-Python
wheel outside checkout. Ruff 0.16.6 full lint/format passed; strict targeted
Pyright 1.1.414 zero findings. Full-repository Pyright produced 299 diagnostics
in unrelated MCP and dependency typing; exact same output normalized for
checkout path on ENG4, not a new failure. Hosted exact-head quality remains
required; no claim of full local clean type check.

Public CMD offline preflight authenticated all 50 cases and 254 indexed files.
Fresh source and isolated wheel `cmd_public_probe.py` reports are byte-identical:
50 printed passes and 48 scalar passes, two existing all-zero peak-time
incompletes, no scalar failures. No native process. The wheel verifier checked
every package source byte and the isolated import origin.

Local wheel SHA-256 `7205fc172f27b877e839cd93ce7ae49029c3f905253d3f2c0efec4dc9e28b93d`,
package code `a150b21f0622b037a54228443c048d3bfa0470969dd8141bdaf8cb426bb9256d`.
Installed with `--no-compile` outside checkout, launched `python -B` with an
import hook refusing numpy/numba/llvmlite: reference success and explicit Numba
refusal, no optional import. Linux simulation of restricted runtime, not proof
of endpoint policy on a particular corporate Windows installation.

## Remaining optimisation and qualification

Reviewer profiling shows ~59–60% of instrumented 90-reach event time in
Python volume integration; storage validation ~12–16%. Isolated uncommitted
prototype compiled only weight formation, retained exact Python `math.fsum`,
matched complete synthetic outputs, and seven interleaved warm medians improved
0.316→0.190 s nonlinear, 0.190→0.107 s linear. Defer to a separate reviewed
qualification; do not introduce it without independent evidence on all domains.
Review direct width-one traversal, reusable stack and safe trial reuse later.
Analytical linear propagation remains rejected; no Monte Carlo rewrite.
Native CMD qualification and owner merge approval remain separate.
