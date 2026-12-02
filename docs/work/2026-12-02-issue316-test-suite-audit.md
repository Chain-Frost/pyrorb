# Assignment M — Test-suite efficiency and rationalisation (#316)

## Baseline — 2026-12-02

Pinned main `a7fccacf1b964a598680803f47dcac208789b1bf`, tree `67be243d3fb74e80b8c77e0a823ea2e8b8388b78` (#315 integrated). Test engineering only. Preserve 50 original CMD cases / 19,550 ordinates, 48 complete scalar comparisons and two legitimate incomplete zero-flow times, three distinct dedicated dry-event qualification cases, independent engineering references, and source/installed/compiled, lint, type and publication safeguards. No change to product code, fixtures, tolerances, classifications, test selection, Python matrix or publishing rules.

Measured existing hosted receipts (Windows, elapsed seconds). Main [quality 46869667922](https://github.com/Chain-Frost/pyrorb/actions/runs/46869667922) and final [#315 quality 46824438017](https://github.com/Chain-Frost/pyrorb/actions/runs/46824438017) succeeded on the same product tree. The latter included optional compiled checks.

| Measurement | Main 3.11 | Main 3.14 | #315 PR 3.11 compiled opt-in |
| --- | ---: | ---: | ---: |
| Job wall time | 461 | 341 | 690 |
| Install development dependencies | 49 | 48 | 46 |
| Local quality step (all gates) | 139 | 100 | 135 |
| Source pytest | 109.51 | 76.27 | 107.44 |
| Fresh source CMD probe | 69 | 43 | 67 |
| Build wheel and sdist | 8 | 6 | 8 |
| Installed-wheel step | 93 | 77 | 92 |
| Installed ordinary group 1 | 56.15 | 41.31 | 55.39 |
| Installed saved-PAR group | 5.00 | 3.92 | 4.89 |
| Installed MC/GE group | 10.44 | 20.99 | 10.21 |
| Installed readers/export group | 11.97 | 2.49 | 11.84 |
| Fresh installed CMD probe | 69 | 45 | 68 |
| Compiled qualification step | not selected | not selected | 242 |
| Compiled source pytest | not selected | not selected | 113.68 |
| Compiled installed pytest | not selected | not selected | 113.55 |

Jobs: [main 3.11](https://github.com/Chain-Frost/pyrorb/actions/runs/46869667922/job/143420181826), [main 3.14](https://github.com/Chain-Frost/pyrorb/actions/runs/46869667922/job/143420182570), [PR 3.11](https://github.com/Chain-Frost/pyrorb/actions/runs/46824438017/job/143265948591). The two main version jobs overlapped; aggregate version-runner occupancy 802 s, not 802 s serial elapsed. Required aggregate job additional. Main 3.11 included approximately 27 s Pyright and 6.86 s pytest startup/collection. Both main source lanes collected 2,637 items plus one collection skip: 3.11 2,629 passed / 9 skipped, 3.14 2,615 passed / 23 skipped. Installed groups: 3.11 333 + 2 + 227 + 245 = 807 passes / 5 skips; 3.14 333 + 2 + 227 + 231 = 793 passes / 19 skips. Optional compiled PR: 10 source and 10 installed controls. Cold process, dependency installation, JIT and execution are not separately profiled by the historical log. Public reader checkout only on 3.11; optional Numba and POSIX-path skips retained.

### Hot groups

Approximate main 3.11 source file-group elapsed times from pytest progress timestamps (including continuation lines; buffering affects attribution; not individual pytest duration measurements). Public native regression 25.77 s; project batch 19.67 s; MC execution 6.41 s; original 6.52 readers 5.16 s; regression dataset 4.95 s; original 6.45 readers 4.81 s; PAR import 4.09 s; RORB roundtrip 3.49 s; ARR design batch 2.97 s; regression scalars 2.90 s. The two largest account for about 45 s, distinct from mandatory fresh probes.

### First low-risk slice: coverage mapping

| Change | Previously | Retained unique coverage |
| --- | --- | --- |
| Remove one redundant ordinary preflight in `test_curated_population_and_full_snapshot` | Exact cmd-eligible preflight then snapshot and native-all/authored preflights | `test_native_full_index_uses_checkout_stable_attributes` independently runs exact cmd-eligible preflight and asserts verified 50, index length and original attributes bytes/hash. Snapshot still asserts 19,550 rows, 48 pass/2 incomplete, policy and scalar fields. Native-all verifies 50 plus 21 gaps; subgroup and authored preflights remain. Explicit isolated-wheel preflight and fresh probe unchanged. |
| Narrow `test_snapshot_changed_bytes_are_rejected[csv/series]` setup | Two temporary copies of all 256 files / 3,511,789 bytes | Both distinct tampered candidate members, unchanged authentic register/index/scalar policy and other candidate file, CLI compare exits 2 and names changed member. `regression_dataset._run` authenticates register/snapshot before case selection/reads. Missing prerequisites cannot satisfy the new assertion. Full inventory and index checks remain. |
| Report existing test durations | No individual duration receipts | Local source gate reports 20 slowest phases; installed and optional compiled invocations report 10. No additional run, dependency, workflow, changed selection or parallelism. |

Five files totalling 1,471,481 bytes per variant instead of 256 files / 3,511,789 bytes: 502 fewer copies and 4,080,616 fewer bytes across both variants per suite invocation. Static setup-work reduction, not a measured time saving. No collected tests deleted. Specific negative diagnostic strengthens prior exit-code-only assertion.

### Other opportunities, not part of this patch

- Five original CMD cases in `test_real_public_original_cmd_inputs_match_single_and_batch` each execute standalone, two-success/one-failure batch, embedded reconstruction and actual CLI batch. Separate two-original storm/kc override and four-event isolation case exercises API and CLI paths. Distinct import bytes, timestep variants, embedded behaviour, repeat isolation, failure ordering and actual CLI reports retained. Prior test explicitly requires CLI for every original. Consider one representative full CLI repeat plus all five typed API comparisons only after local profiling and L review; retain all if paths differ materially.
- Original 6.45/6.52 reader tests cover distinct 490 and 640 associations plus hashes and clocks. Retain both; consider immutable parsed-document setup only if measured reuse is significant and mutation excluded.
- MC execution includes distinct serial/spawn, checkpoints, failures, replay and frequency outputs. Do not collapse real worker/restart paths or eliminate natural zero-mass checks. Inspect slow phases before reducing event counts.
- Public regression snapshot, fresh original probe, parser/import, full-index integrity and genuine installed package tests have different failure-detection roles. Keep both fresh 50-case reports and exact equality. Historical 36-case step labels do not change current gate.
- Dependency install takes ~49 s; build ~8 s. Existing pip cache, one wheel/sdist build per interpreter and one external target installation sensible. Compiled opt-in re-installs editable extras and independently cold-starts source and wheel; retain both populations. Do not share JIT or remove a cold provenance check without evidence. Main 3.11/3.14 and fail-closed aggregate unchanged.
- Dedicated dry controls: identical-input fig67-zero/wheel-zero already share current computation; pub-zero-runoff and pub-loss-equality complete the three distinct dedicated inputs. No new dry investigation or fixture removal. Existing zero-mass/failure/undefined-percentage checks are distinct.

### Remaining validation

Authenticated existing hosted baseline available; current agent container has no project checkout or dependency environment (GitHub DNS lookup for git failed; authenticated GitHub connector works). Local matched timing and per-test baseline not yet available. Pin exact existing/new revisions, same interpreter, dependencies and public fixtures. Run one baseline and candidate with `python -m pytest -m "not native and not benchmark" --durations=20`; use focused `tests/test_regression_public_native.py` and `tests/test_project_batch.py` measurements on the same environment. Use existing external-wheel procedure if measuring installed groups locally. Confirm both tampering variants fail specifically on their changed member; retain all 50 fresh report rows and exact equality, original index and existing compiled controls. Do not attribute speedup from unmatched runners or request separate hosted benchmarks. Review the normal candidate quality run and add matched local receipt before acceptance. Coordinate final quality with L; see #316.
