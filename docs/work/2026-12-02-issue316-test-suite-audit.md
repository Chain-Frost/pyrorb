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

### Matched local timing and final coverage — 2026-12-02

Windows 10 Pro 22H2 (build 19045), CPython 3.14.6 x64, pytest 9.1.1, pluggy 1.7.0 and MCP 2.3.0. Detached baseline and branch worktrees used the same clean dependency environment, pinned PyRomb `ecd5caa45e5c9204233d9a793e4cae9656bbe778` and a shared clean public reader checkout at `4535ff86ea978666b990748d72d927695be2158c`. Each invocation installed the matching editable project first and checked its import origin. The measurements ran serially using the command below.

```text
python -m pytest -m "not native and not benchmark" --durations=20
```

| Revision | Process elapsed | Pytest elapsed | Items collected | Passed | Skipped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main `a7fccacf1b964a598680803f47dcac208789b1bf` | 68.65 s | 67.89 s | 2,637 | 2,624 | 14 |
| Initial PR `56188cc26420051800583ab70050901e334520ca` | 70.83 s | 69.80 s | 2,637 | 2,624 | 14 |
| Final patch (test blob `9e164fa4e1db4846748831f9f356cec7a1421519`) | 60.84 s | 59.95 s | 2,637 | 2,624 | 14 |

Each row includes 13 runtime skips and one collection skip. Six are optional Numba controls, five require local symlink permission and three exercise POSIX paths. All pinned reader tests ran. The compiled selection was qualified separately. Process elapsed excludes editable installation and includes interpreter startup, collection and test execution. Setup attempts with the editable missing or previously created exclusive receipt paths are excluded. File caches and host load can vary between runs. Single full-suite samples do not establish a general speedup.

Selected slow calls (pytest call phase in seconds). Full duration logs and the profiles are retained locally.

| Call | Main | Initial PR | Final patch |
| --- | ---: | ---: | ---: |
| `test_curated_population_and_full_snapshot` | 7.11 | 4.76 | 2.27 |
| `test_real_public_original_cmd_inputs_match_single_and_batch[timestep-ensemble-tp3-f4]` | 3.77 | 3.79 | 3.41 |
| `test_original_645_all_490_batch_csv_associations_and_composite_event_ids` | 3.69 | 3.53 | 3.34 |
| `test_original_652_all_batch_csv_associations[48hr-areal-example-480]` | 2.99 | 3.08 | 2.99 |
| `test_native_full_index_uses_checkout_stable_attributes` | 2.33 | 2.68 | 2.23 |
| `test_public_authored_full_set_and_explicit_gaps` | 2.35 | 2.53 | 2.06 |
| `test_curated_named_preflight_subsets_are_complete[cmd-selected-44]` | 2.03 | 2.25 | 1.79 |
| `test_real_public_original_cmd_inputs_match_single_and_batch[timestep-design-baseline-f2]` | 1.86 | 2.20 | 1.79 |
| `test_curated_one_case_and_timestep_snapshot_diagnosis` | 1.66 | 1.90 | 1.66 |
| `test_authored_mc_benchmark_frequency_smoke` | 1.04 | 1.07 | 0.99 |

The same four requested files, run together with `--durations=0`, returned 155 passes and five skips on each side of the final edit. Process elapsed was 31.06 s before and 28.78 s after. The snapshot call moved from 4.96 s to 2.32 s. Before this edit, the full snapshot profile recorded 100 native-reference reads and 300 canonical report parses across the comparison and preflight. After the edit, those counts were 50 and 150. The independent dataset preflight on `all --engine python` still read 50 native references. The slowest 6.45 and 6.52 association tests performed 491 and 481 reader calls, including the batch document. The MC smoke invoked the execution API three times and spent time in Windows worker waits as well as routing. The profiler wall times are diagnostic and excluded from the matched timing table.

| Coverage | Disposition |
| --- | --- |
| Full snapshot and `native-all` evidence | Run the existing snapshot comparison on `native-all` once. Its per-case original authentication runs before the comparison or gap classification. All 50 eligible case records were exactly equal to the former `cmd-eligible` comparison. All 21 other records were exactly equal to the former `native-all` preflight gaps, and the test now asserts their IDs and recorded reasons. Retain 19,550 ordinates, all 50 peak and reported-volume passes, both named undefined peak times, original policy and cached-provenance checks. |
| Other regression paths | Keep the standalone exact `cmd-eligible --full-index` preflight, dedicated `native-gaps` and named subset tests, single-case/timestep snapshot selection, and authored engine selections. The dataset's `all --engine python` test still checks the independent engine's general mixed-evidence handling. |
| CSV and series byte tampering | Both parameterised tests passed. For each variant, independent replay authenticated both pristine members and the index/policy, appended one byte to the named member and got exit 2 with the exact registered size/hash and the actual modified size/hash. Restoring that byte sequence reauthenticated both members. |
| Real original batches and readers | The longest batch test executed the CMD kernel six times across standalone, typed batch, embedded and actual CLI paths. Preserve per-original source/time/site attribution, failure order and all three output formats for all five inputs. Retain all 490 and 640 version-specific reader associations and the 1,472-file manifest authentication. Sharing a solver result between entry points or sampling the corpora would require separate review. |
| Monte Carlo | Keep the four-event authored comparison across three worker/checkpoint configurations and the independent cross-checks of ledger bytes and frequency reports. Spawn and restart paths, hash-chain recovery, provenance and natural zero-mass checks retain separate coverage. Profiling did not justify removing a parameter variant. |
| Fresh CMD, dry controls and packaging | The existing source/wheel probes, both original repeat references, `pub-zero-runoff`, `pub-loss-equality` and the compiled selection are intact. All changed behavior is in the public regression test. |

### Local quality and integration disposition

- Repository hygiene, Ruff 0.16.6 lint and format, and strict Pyright 1.1.414 passed. Pyright returned zero errors, warnings and information diagnostics. The exact checkout's full-index preflight authenticated 254 index entries and verified all 50 eligible cases.
- Built and checked the wheel and sdist with setuptools 84.2.1 and Twine. Wheel SHA-256 `db3927e17efaafd130a8920ad3e7a19b269356d67abe178c2b6205a38bbb60b4`. Sdist SHA-256 `8fa69b2ec3d1604613218146449359d196c026cc123d9059e6bec173876e12d9`. Canonical package-code fingerprint `package-code-v1-sha256:f39f39aba78189aa803fa118d98bb9a1d59002ded9d4fc7698904b8304c65512`. An isolated interpreter confirmed the wheel import under the external install and verified artifact identity. The sdist namespace and `py.typed` checks passed.
- The four installed-wheel pytest groups returned 333, 2, 225 and 244 passes respectively, for 804 passes and eight skips. Source/installed MC representative and RecIFD report receipts were byte-identical.
- Fresh source and isolated-wheel CMD reports were byte-identical across all 50 individual Q, scalar, status and identity records. Report SHA-256 `24eba54e456e8d889720d89fcd4b2e2507668d5e660e6e4b40366926736329e1`. Both reported 50 printed-Q passes across 19,550 ordinates, 48 scalar passes and two incomplete undefined peak times. The separate code-11 diagnostic passed. Elapsed 40.24 s for source and 36.64 s for installed, during other validation work. These figures describe the executions and are outside the matched pytest series.
- The external installed CLI returned 0 for three completed events and 2 for a three-event request with one unsupported event. JSON preserved outcome order, CSV retained the failure row, and the text report was complete in both runs.
- Compiled CI selection, locally, passed 10 source and 10 isolated-wheel cases with no skips. Numba 0.65.1, NumPy 2.4.6 and llvmlite 0.47.0 were isolated from the matched ordinary environment. Process elapsed was 65.63 s from source and 59.63 s from the wheel. This covers the two compiled CMD controls (full state/loss and original corpus), serial/spawn/resume/frequency, threaded failure order/resume and worker initialisation failure, conditional paired window, both required print-window variants, code-identity refusal and complete-storm replay.

Existing candidate [quality run 46879145276](https://github.com/Chain-Frost/pyrorb/actions/runs/46879145276) passed at `56188cc26420051800583ab70050901e334520ca`, including the required aggregate and installed-wheel CMD equality. The source lane reported 2,629 passes and nine skips under Windows/Python 3.11. The five local symlink skips account for the count difference. The historical compiled run remains attributable to #315. The local compiled checks used the same nine selected nodes as CI (ten collected cases per import mode). No separate hosted timing run.

#319 remains draft for Assignment L's independent review and stack qualification. The test-only change and evidence are ready for that review. The G–K implementation branches remain independently owned.
