# PYR6-A — combined integration verification and branch custody (6 December 2026)

## Exact tested identity and disposition

Owning issues [#1](https://github.com/Chain-Frost/pyrorb/issues/1) and [#399](https://github.com/Chain-Frost/pyrorb/issues/399). [#400](https://github.com/Chain-Frost/pyrorb/pull/400) is merged; base and latest released revision `2e3cc8ed2ea0a21b0eb6403be1f71b37c3317874` (#355, [v26.12.5.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.5.1)). Reviewed head `cf1467a2848b53d4d84f0289bbea83ef418d1962`, PR CI merge preview `023ef7a4b283c7410147e4daa2e2c0f555d804c0` and squash merge `4d8967736eb2d05e6121ed679ab0617f4796ab12` have the identical Git tree `3266ce66b48eaea41291d1c66ef7bc35de319da3`. This is verified using Git commit/tree metadata, not inferred ancestry.

The coordinator independently audited the actual CI job logs, parsed both complete individual source and installed-wheel reports in each of the three lanes, and verified report equality, not just totals. Each reports 50 original CMD cases, 19,550 rows, 50 printed passes, zero mismatch counts, 48 scalar-case passes, and exactly two incomplete outcomes (fig67-zero, wheel-zero: undefined zero-flow unique peak time). The source/wheel report file hash equality guard ran successfully. The report includes input/project identity, site mapping limitations, scalar intervals and stored time; its native physical site and numerical acceptance are unassessed. No fresh native processes or new tolerances. Full-index preflight, outside-checkout import and wheel artifact checks passed. Common package identity `package-code-v1-sha256:52d3a383af9657e5c0685f21932d1f5012c0896a948ef5c1aa4077bf62fc0014`.

| Exact run and job | Strict source tests | Built wheel SHA-256 | Extended installed suite |
| --- | --- | --- | --- |
| [PR 47553529901 / 145778402897](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901/job/145778402897), Windows CPython 3.11.9 | 2942 passed, 77 skipped | `9b299c25698484050fb90fc87301e9d8b67270c5d4870f37a0c8079d95bc0e8b` | 245 passed |
| [main 47554965449 / 145782983628](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449/job/145782983628), Windows 3.11 | 2942 passed, 77 skipped | `83d16fc015234d4ecaa16983a0b2d1258c65ebea25acd12c9f6738bb682d1cda` | 245 passed |
| [main 47554965449 / 145782983158](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449/job/145782983158), Windows 3.14 | 2928 passed, 91 skipped | `6231b75b7bf5512161c7c85d4f55334ce0dde80c93bc2eb1f96a19bea5582666` | 231 passed, 14 skipped |

PR compiled qualification passed 118 tests each from source and isolated wheel, with the exact source/wheel code and artifact verification. Retained [compiled qualification artifact 15947596158](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901/artifacts/15947596158), ZIP digest `sha256:a9d89da7fd67c6f9c11926dae96e834755bc23817466f516edb1ec28f6b7c910`; logs and metadata audited, ZIP not independently downloaded/rehashed. Main compiled-specific step was skipped; the PR compiled evidence applies to the identical tree. [Exact-head Codex review](https://github.com/Chain-Frost/pyrorb/pull/400#issuecomment-7443181250) has no findings; no formal human GitHub approval was recorded.

The combined suite covers extended reaches, translation, distributed channel I/O, fixed-storage source and prescribed routing, area-free channels, gauging and diagnostic outputs. Retained component regressions include reporting elevation-table projections (#374), local loss/exponent bindings (#386), wet mixed storage and shifts (#387), both mixed-reach interstation precision cases (#389), ordered distributed transfers (#392), generated outlet ratings, drawdown and fixed-storage iteration-limit handling (#393). Existing component receipts are revision-specific. Software integration passes, not blanket native or physical equivalence. Preserve the +208.686 and +479.313 m³ nonlinear storage residuals; #395/#103 remain open. Wider forward/repeated shift and cross-area transfers (#396/#397), source admission (#197/#144), #353, interactive #398, #5/#114–#118 and independent-engine qualification remain open.

## Branch custody

Initial live inventory: eight branches, no open public PRs. Git tree listings were complete (not truncated); three immediate retirement candidates have no missing paths, but differing blobs do not by themselves establish preservation. Linked component PRs, retained test cases and exact CI support the following bounded dispositions. No remote branch deletion in this audit; owner-authorised retirement is a distinct guarded operation. Verify no new PR head/base or other consumers immediately before deletion.

| Branch / exact tip | Disposition |
| --- | --- |
| `feat/remaining-storage-network-support` `0aa3c3608cb64b436ad9d46cf3f04b5f4e1ba919` | #375 closed unmerged, superseded by merged #381 and #400. 39 differing existing blobs, no missing paths. Wet first inlet/rating/outlet tests retained; tip's BOM removal present in main. Retire only after final guarded content/consumer check. |
| `integration/pyr4-extended-structures` `0e44dab044ac8a8083221a1ec163bfc7dfae3509` | #374 merge receipt; 24 differing existing blobs, no missing paths. Reporting-only table projection and drawdown regression retained; later #393 composition verified. Retirement candidate. |
| `review/pyr5-interstation-linear-restack` `d9e5c5b21c44a357bb3644a0e764d854dd3f2f70` | Recovery branch; 20 differing existing blobs, no missing paths. #389 rounding receipt and both original/linear holdout tests retained; retirement candidate. |
| `evidence/np-c-301-registered-ad4f8a1` `7d341ec323cc6c5c0f913c3326df682250a15f64` | Retain: branch-only docs/work/2026-12-01-npc-registered/README.md, compatible.json.gz, engineering.json.gz (Git blobs 34e1560643cd5629b6535b1313013b0d0a3fa3ab, 2566cea9ae7fae18a98969b363d961432bc799d3, 86386c015132a9a2e6c455694014c2acf1782387). Preserve original runtime and exact evidence bytes. |
| `integration/py-source-20261129` `0ed35f526f7d37f51eb0736c7ad8cc92d558cf9b` | Retain pending frozen PY-B/PY-D source/runtime custody audit; legacy package paths are not production gaps. |
| `review/independent-source-mcp-20261122` `ca492a42c1989f0bdaa092e0e9d2305afb0a6414` | Retain: unique review docs/work/2026-11-22-independent-source-mcp-review.md (blob 0acca857884c19dcb48a0579be1a548a61746c86) absent on main. |
| `review/pr240-5d273167-independent` `f7b36d5d6236f016765e31bae36eef0661f0826b` | Retain pending exact #240 independent review and frozen runtime disposition. Legacy package paths are not production gaps. |

Retain historical records at exact identities in suitable public history or approved private evidence custody, not by copying historical implementations into main or rebinding them to the new namespace/runtime. Target main plus four historical branches after retirement (plus genuinely active work). No new release, merge, force-push, native or benchmark run in this disposition.

## Coordination

PYR6-A coordinates combined integration, documentation and branch custody; B (#197/#144) owns original-project admission, C (#396/#397) mixed routing controls, D (#395/#103) storage continuity, E (#329/#150) bounded MC numerical evidence, F (#323/#273/#152) rainfall preparation, and G (#10/#213) final MVP acceptance. Allocations are not proof of worker commencement; see [roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1).

Use isolated branches from verified main. B owns original source/codec changes; C owns ordered mixed-control traversal and shared reference/compiled routing changes; D initially audits retained storage flux/state data without production kernel changes, coordinating any proposed change with C; E independently reviews retained K4 method/replay and only specifically authorised native evidence; F owns preparation policy, not MC sampling/frequency or routing kernels; G owns the final acceptance inventory and package/release readiness, not publication. A coordinates overlaps and the final candidate CI. No new issue needed for existing trackers. Do not infer worker activity until a receipt or PR exists. Original engineering project inputs/observations remain private unless authorised for public admission. 

## Subsequent branch custody and PYR6 candidate — 6 December 2026

The [local retirement receipt](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7446614976) supersedes the initial branch inventory above. Three authorised refs retired atomically after preservation and recovery verification. Both bundles were fetched back, rehashed and restored with `git fsck --full` exit 0. Four historical refs remain archived at exact identities; historical wheel binaries are outside the archive. Owner authorised their retirement; connector does not expose deletion and local network resolution fails. No further deletion claimed.

The initial [K4 bounded comparison](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7397314654) retained the adverse +49.2% 0.5 EY contrast and unavailable 50% target. [Subsequent independent acceptance and closure of #329](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7447244187) admits bounded recovered-state replay and the 24-hour areal seed-design comparison: all six joint mean-Q intervals within ±10%, CDF upper bound 0.03855, 0.5 EY mean difference +1.40% (joint interval −2.18% to +4.99%). Individual-cohort variability, original scope breach, excluded cohort, approximate observed-support bootstrap and runtime provenance limitations remain. No annual/site/calibration or general RNG acceptance. #150 parked; #9/#148/#228 remain distinct.

**PYR6 combined candidate — 6 December 2026.** PRs #401–#406 are composed for final exact-tree quality and independent review, not yet merged or released. B's bounded candidate admits 29/47 original CATGs with the earlier 26 preserved, 531/594 STMs and 0/174 original saved PARs. Two retained projected wet events match 288/402 printed Q; the third has a clock incompatibility. C's four bounded matched CMD mixed-control witnesses match 670/670 printed Q. D retains continuity research and a test, not a new production method; F records rainfall evidence limitations; G verifies the prior published distribution and executable documentation. Preserve original component runtime identities and adverse evidence. Broader scientific gates remain open.

Real Git merge ancestry retains the original main and exact component heads. Production, test, fixture and component work records are retained byte-for-byte; reconcile only the overlapping feature matrix/work index and current-status documentation. Component review and final combined qualification remain gates.

| Component | Included head |
| --- | --- |
| [#401](https://github.com/Chain-Frost/pyrorb/pull/401) | `6f1aba96aca3b9160e9239fbf92be21cb4bfc968` |
| [#402](https://github.com/Chain-Frost/pyrorb/pull/402) | `26bfb98b426529ad74fa166ca7b2480cc527117b` |
| [#403](https://github.com/Chain-Frost/pyrorb/pull/403) | `4897b734df0deb53587b5e17b3ed707af3b23586` |
| [#404](https://github.com/Chain-Frost/pyrorb/pull/404) | `930a58149412c1a5a7161ea61634c17d5481e239` |
| [#405](https://github.com/Chain-Frost/pyrorb/pull/405) | `de4c1193cec5ae77dd9830e4c1b6a5148142f5ae` |
| [#406](https://github.com/Chain-Frost/pyrorb/pull/406) | `5b8e7b513e9188f808d2d87926be708575fbb135` |

No merge of this candidate, native reruns, new release version or closure of B/C/D/G issues asserted. #407 remains separate.

## Final integrated disposition and component merge records

[PR #408](https://github.com/Chain-Frost/pyrorb/pull/408) was squash-merged at `b82cab1968159ce2f400a423f26c8f07a57152ff`; its exact qualified tree is `929e6945c923cb850c3fcb0394b0f2bddedb698c`. [Combined quality](https://github.com/Chain-Frost/pyrorb/actions/runs/47580754002) and [post-merge main quality](https://github.com/Chain-Frost/pyrorb/actions/runs/47615061177) passed. [Bounded integration and issue disposition](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7452613759) records #395/#396/#397 closure, distinct broader scientific gates and the newer #406 follow-up. [Historical branch retirement](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7450102527) is complete. The independently verified archive remains in private custody. Publication opted out; no new version selected.

The owner requires actual GitHub PR merges rather than closing component PRs as incorporated by reference. The five unchanged components #401–#405 are reconciled on the already-qualified main tree. The original component heads remain in the history of the reconciled topic commits. #402 is the consolidation PR; other component PRs merge into its branch, carrying only their respective acceptance record below. No implementation, test, fixture, engine or tolerance change is reapplied. Final documentation-only integration retains normal main protection and CI. Intermediate component merge records do not constitute a new numerical qualification. #406 contains newer work and is not included in this reconciliation.

| PR | Original qualified component head | Preserved scope and disposition |
| --- | --- | --- |
| [#402](https://github.com/Chain-Frost/pyrorb/pull/402) | `26bfb98b426529ad74fa166ca7b2480cc527117b` | Combined #399/#400 audit, roadmap allocation and branch custody; all substantive changes incorporated through #408. Consolidation and current acceptance receipt. |
| [#401](https://github.com/Chain-Frost/pyrorb/pull/401) | `6f1aba96aca3b9160e9239fbf92be21cb4bfc968` | Native rainfall and selection evidence disposition; original rules, adverse findings and unsupported cases retained through #408. #323/#273/#152 remain open. |
| [#403](https://github.com/Chain-Frost/pyrorb/pull/403) | `4897b734df0deb53587b5e17b3ed707af3b23586` | Bounded mixed-routing admission, native comparisons and regression coverage incorporated through #408; #396/#397 closed, broader routing and physical acceptance limits retained. |
| [#404](https://github.com/Chain-Frost/pyrorb/pull/404) | `930a58149412c1a5a7161ea61634c17d5481e239` | Bounded published-artifact acceptance, executable documentation and quickstart regression incorporated through #408; final MVP scope, artifact qualification and #10/#213 remain separate. |
| [#405](https://github.com/Chain-Frost/pyrorb/pull/405) | `de4c1193cec5ae77dd9830e4c1b6a5148142f5ae` | Independent continuity audit and instrumented regression incorporated through #408; adverse residuals retained, #395 closed, #103/#4 and engineering-method approval remain separate. |

GitHub confirms actual component squash merges into the #402 consolidation branch: #401 `7606adbc77e054a9cfc776fd04694f5568c252b6`; #403 `bf05f713e1128e2a5f14328d66675c502dcfbbad`; #404 `b7e44212b8ff61f40fd0840e1abe5120a0e85342`; #405 `52ca6dd2c67a61a731bd244e8cd02d3b082242d6`. The final #402 diff against qualified main is documentation only. Its merge remains subject to the normal protected-main checks; intermediate receipt-only merges do not require separate native, performance or release qualification.
