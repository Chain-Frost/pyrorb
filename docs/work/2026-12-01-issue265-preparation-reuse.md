# Prepared IFD anchors and explicit fixed-cell ARF reuse (#265 / #295)

Status: IFD implementation and bounded local checks complete; review, CI and combined installed-wheel qualification pending. Fixed-cell ARF design is a measured scratch prototype, not admitted production code. NP-A owns shared materialisation/profile files; PY-G owns deterministic/RecIFD preparation; NP-B owns arithmetic leaves. No cross-owner source edits.

## Identities

Baseline #290: 8019e06a541767ec0050f9501e03c57ddb9ef810. Preserve its frozen 800k acceptance wheel unchanged. Component stacks on #301 at 3d6dd12539d63612eee06a5a3284b7cb5a60656a (#299); sampler blob 7c83b016ded68b690373af50291c469a8694a24f identical on both. Local trials used recovered #290 source with exact sampler blob d6651ef0d7edac078f88f807f8235d804eb3be98, test blob 2e4427ae0c542c74e398012b3abee7423e957dd9 and unchanged baseline wheel. Joint decoder runtime is a final integration check.

Authenticated [artifact 15436665822](https://github.com/Chain-Frost/pyrorb/actions/runs/46538894667/artifacts/15436665822): ZIP SHA-256 3cbdd8c1789c96f7da53d11dd5de9fa10dc0329d56711171d1de6e07c31d7b19; wheel feeab3276aa6176a5b331e9a9ada66d793f8ee55e540463e6c2d6831af40ec6e; sdist 9749d8ee62aa6154eb4593dc706de538beaacf042065ad7cd6eba0af41257c5d; original harness b343cb1e3e2f318ba5aba6b4c532602e9fcd940aec700332e37cdfc58374a4bf; manifest 04e7a663926a52ada6b0c9de743b2951c2fd3be88f2957c9aa497fd22099a7a6. Linux x86_64 AMD EPYC 9V74, CPython 3.13.5. Baseline wheel installed outside checkout. No candidate-wheel or target-host claim.

## IFD implementation

Retain immutable admitted source decimals, fixed inverse-normal coordinates and adjacent brackets, maximum 128 points/127 brackets per validated plan. Reuse admission conversions. Do not precompute slopes or reassociate interpolation. Endpoint tokens, sampled coordinate, 60-digit expression, sample identities and source guards unchanged. Direct construction/replacement and subclass semantics retain scalar fallback. Derived state excluded from plan equality and persisted identities. No ARF/routing/sampling-law change.

New benchmark_mc_preparation_reuse.py invokes the existing saved-plan harness, with --output new-directory --events 256 or 4096; optional separate --profile. Wrapper exercised in both environments. Scratch driver used the same maintained harness. Three alternating trials per runtime/count; all full file hash maps identical. 4096 distinct AEPs, two TP ordinals, no routing, zero failures. Wall seconds:

| Stage | Baseline trials | Candidate trials | Median |
| --- | --- | --- | --- |
| Plan and draws, 4096 | .352749, .303041, .341945 | .277045, .276276, .296135 | .341945 -> .277045 |
| Independent sample validation, 4096 | .289514, .256216, .289684 | .235183, .229026, .238849 | .289514 -> .235183 |
| Effective prep, 4096 PB=0 | 1.074804, .997974, 1.016754 | .940063, .993221, .960774 | 1.016754 -> .960774 |
| Independent effective validation, 4096 | .243079, .253704, .263737 | .203007, .289283, .225848 | .253704 -> .225848 |
| Plan and draws, 256 | .021550, .022535, .023132 | .020772, .019208, .019282 | .022535 -> .019282 |
| Sample validation, 256 | .015954, .016019, .015869 | .014335, .013899, .014277 | .015954 -> .014277 |
| Effective prep PB=0, 256 | .065639, .068575, .063602 | .065429, .066721, .060117 | .065639 -> .065429 |
| Effective prep exported PB, 256 | .075508, .081277, .076299 | .071437, .069234, .074207 | .076299 -> .071437 |
| Effective prep ratio PB, 256 | .073788, .076435, .090889 | .074188, .073016, .074379 | .076435 -> .074188 |

Peak process RSS about 119.4 MiB (4096) and 102.5 MiB (256), essentially unchanged; not allocator bytes. Largest benefit is sampler generation/validation; effective preparation smaller/noisier. No extrapolated 800k claim.

| File | Exact SHA-256 both paths |
| --- | --- |
| 4096 plan | e61507c0fee6bc3164c8aa66f2c070f9fb0e97f4406ca44a9c2da3813f4006fe |
| 4096 samples | 04ef618f44b7f6f672785d16bc43e21ef33478552838df1e26d2f106f565f7a8 |
| 4096 effective (4,768,758 bytes) | 6fb124f87ba6b3a6eed317452f876379397294bae7f2f0cbad2838c7e449d77a |
| 256 plan | 796397ee9c7cdb8101eb875467dcd952a8a51ebd4bd2437d49cded919e3e8e34 |
| 256 samples | 34cf9189dc6dffd2f482a2b98ce1dcfe36fa0e3149f5de91675c7fc699e7445d |
| 256 effective PB=0 | 03624dd7ea7c8367525b4b82b3678057a34823496c5724770f7da2cbfc7d2e77 |
| 256 effective exported PB | b39d35f924a9ab773b3ed606560e783a41530431422bcc44fc089a573892296e |
| 256 effective ratio PB | 80234e25e6f5f85e4cade5cf728a4164bcbaa5f85e58a94542abdff833851a9d |

Input SHA-256: IFD dbeeb8ffe2dba7e83b4065ae44ea28cb62dab6d112cd1284a46a285b2c4d0e8b, patterns 0d947eec2edcd3bc84c27b1307a39adbc0c98597a3b19922137d7f64a613662c, project c28ee02d8245d85e9492c8d431f3a438a8554832789339556afdbaef74e6cc34, loss CDF 0e3d6b1d2928966857895f215d87ed48fba2fe7738b24313d157ddcf7ae3c7b4. All original 256 manifest hashes verified. Scratch trial receipt SHA-256 c30c469be4958aaa3c8d9fe43e9be03cc0c0a848f1be3b8bef422f3d2a36d33f (4096) and 461520705d28b128e89514695f1339d513a7035234f2abf7cf5d0013f5483ed5 (256).

Actual focused pytest on #290 source plus sampler: test_monte_carlo_plan.py, test_monte_carlo_ifd_reuse.py, test_monte_carlo_bridge.py, test_monte_carlo_integration.py, test_arr_arf.py, test_arr_arf_2026.py: 215 passed. Initial expanded run 211 passed, four missing ARR2026 fixture failures; retrieved exact fixture blob 01aaf0ad4dab8ccbeb28024ec2c58ad994c703af and reran all 215. Nine new test cases cover endpoint representation, call counts, repeated probabilities, clear/sticky caller flags, changed source/duration, degenerate brackets, warmed refusal order, uniqueness/exhaustion, malformed direct plans, bounds, cleanup/no-clobber. Local pinned Ruff/Pyright absent; attempted pinned install returned no matching distribution. No lint/type pass or complete candidate wheel claim.

## Batch extension authorised by owner

Existing #291 prepared evaluator is per selected TP ordinal, not unique rainfall cell. Exploratory bounded one-entry-per-evaluator reuse, 4096 authored fixed 2% AEP: 4086 hits/10 misses, median .749001 -> .569376 s. Varying-AEP 4096 saved draws: 0 hits, median .976187 -> 1.104474 s, full request bytes unchanged. Three completed trials per mode; about 100.6/114.6 MiB peak RSS. Scratch receipt SHA-256 d06ae8b156528d760359aa429f5ed73fae72503d66593ef9fd0c173e881fa312. Earlier combined command exceeded time limit; use completed retained trials only. Reject general whole-factor caching.

Separate explicit-cell scratch prototype on #290 plus sampler declares one exact duration/AEP token at batch creation and computes full ARF once at original first valid evaluation point. Reuses complete immutable ARFResult after exact cell and copied-context checks. Variable path unchanged. Scratch materialiser blob 560ac3e7347df18587e4207e186ceba98fb34d26, scratch harness blob 282d6f14361fb92455cbcb8d06bc4e074046faf4. Not production-quality: prototype uses private context representation check; not integrated with #300/#297. Retain architecture and measurement, not that private-access mechanism.

| Authored 4096 events, 10 TPs, 1440 min / 2% | Existing path | Explicit cell prototype |
| --- | --- | --- |
| Canonical ARF evaluations per trial | 4096 | 1 |
| Elapsed seconds (3 trials) | .697138, .746462, .760471 | .628594, .647084, .604004 |
| Median | .746462 | .628594 |
| Peak process RSS MiB | 100.52 | 102.77 |

All six trials exhausted independent request validation; SHA-256 7fe491356927f5a4f1e036223aa0462f0918124a5018f60d80d0edf158669d99. 15.8% lower median preparation, no routing gain claim. Receipt SHA-256 dedc5a2a57b38aa7dacf17b7314d77b90a4593a0396db8be61bbef7a89b99757.

### Integration instructions to existing shared-file owners

NP-A #300: explicit fixed duration/AEP only where the batch contract guarantees that cell; bind full factor once, after original first valid gross/source/TP checks, to immutable batch settings and arithmetic profile. Check event identity and exact decimal representation; mismatches refuse or enter a separately declared cell. Capture exact context identity outside hot path, not private context repr checks. Continuous saved-plan AEPs: evaluate each actual probability, prepare fixed terms per exact duration/area/coefficient/context, with no whole-result lookup or prescan/reorder. Preserve every validation and original failure order.

PY-G #297: deterministic source_rainfall/event/prepare_cell currently recompute ARF for all ten members; prepare one immutable factor per exact explicit cell and pass it to the other source-order members, after original first gross/source admission. Bind area, duration, AEP representation, coefficient source, policy, numerical profile and context; retain RecIFD admission, failure stage/order and full audit bytes.

NP-B #303: keep canonical equation leaves and shared invariant-data architecture compatible with both explicit arithmetic profiles. Do not infer a float64 admission or duplicate equations.

Important: current Decimal areal total sums individually rounded gross increments times ARF. Do not replace this by gross total times ARF, or share a different TP's total, unless exact existing contract proves equality. Only share complete rainfall arrays when all physical and representation inputs match. IL/CL and routing parameters are not ARF inputs.

Required owner tests: 10 members -> 1 factor, 4096 fixed -> 1, variable -> each AEP; exact repeated/distinct representations; changed area/duration/coefficient/profile/context; invalid source and late failures; no-clobber, exact report/request bytes and bounded memory. Compare fixed vs varying full preparation against optimized baseline. NP-A coordinates #301 and NP-E independent review/final applicable source/installed-wheel qualification; PERF-D retains #290 acceptance. No merge/release/native/800k/#148 changes; #258 stays closed. Scientific acceptance unchanged.

## CI correction and combined #299 source replay — 1 December 2026

The first ordinary CI run [46567001818](https://github.com/Chain-Frost/pyrorb/actions/runs/46567001818) stopped at Ruff with two PLW2901 findings (overwritten bracket loop variables) and one RUF043 (unescaped literal dot in test refusal regex). Corrected only the local variable names and the test regex. No computation or interpolation order change. Exact corrected sampler/test Git blobs: 941940e4ac052caa0661828a5ce040d624a2002f / 1dff0421da3367515ffa3b2972034e0b9ca85b64. The benchmark wrapper blob is unchanged (2b8fe8cabf07b8e8000c3bf5600febb86f569047).

Actual Linux CPython 3.13.5 focused execution: 215 passed on the authenticated recovered #290 package plus corrected sampler; a second 215 passed after applying the exact #299 decoder production blob d39c0f2cf9fbe0c0a6d6a76d6498ac4c2bbecab9 (verified against #299's pinned head 3d6dd12539d63612eee06a5a3284b7cb5a60656a). These are scoped source tests, not complete repository, strict static, or candidate-wheel qualification.

Fresh combined-source execution of the maintained preparation wrapper (256 and 4096 events): every previously recorded plan, sample and effective-request SHA-256 matched, including all three 256-event preburst variants. The 4096 cohort again had 4096 distinct AEPs and loss values and two TP ordinals. Complete retained trial receipt SHA-256: 0cddb7b882d502736193bed3728627d8f344deba4d6d0f2b12b1dea10209ac29 (256), 81f3cee7f8a2d64a13432f4e17bb4a2cfe88e3a85fe2b949b978721652daaae0 (4096). Single combined trial times: 4096 plan/draw generation 0.278065 s, sample validation 0.229023 s, effective preparation 0.894120 s, independent effective validation 0.183664 s. This supports interoperability, not a repeated speed comparison or final combined wheel acceptance. No routing/native run or 800k repetition.

Pinned Ruff/Pyright are still unavailable locally (no Ruff distribution in accessible index); do not report static success before the corrected hosted gate. NP-A and PY-G remain sole editors of their materialisation/design files, and fixed-cell ARF production integration remains outside this sampler correction.

Second ordinary CI [46568187918](https://github.com/Chain-Frost/pyrorb/actions/runs/46568187918) at 332b7e4b027245c03001f1a05cf7260a9d8f98af passed repository hygiene and pinned Ruff lint, but stopped at one formatter-only test comprehension line. Applied the exact formatter diff to test_monte_carlo_ifd_reuse.py (blob 6d7685530f29ed0412348b7efdd3f3d90faee24a); all nine new focused cases passed again on the combined local source. Production sampler blob and preceding measured evidence unchanged. Static typing and full quality gate not yet reached; retain both failed runs.

Third ordinary CI [46568519945](https://github.com/Chain-Frost/pyrorb/actions/runs/46568519945) at 2807e76b14b67b0a3f441dc6bdd208fcc22eb56b passed repository hygiene, Ruff lint/format and strict Pyright (zero errors, warnings or information diagnostics). Windows CPython 3.11.9 source pytest: 2214 passed, two new controls failed, nine skipped. Both failures show all nine Decimal signal values identical but SignalDict-vs-dict equality false with inherited InvalidOperation and Rounded flags. Test-only correction compares plain dict values and explicitly covers four clear/sticky Inexact/InvalidOperation combinations. Local CPython 3.13.5 combined-source controls: 11 passed, and 11 passed again with inherited InvalidOperation/Rounded set before pytest. Exact test blob 3ad43127412eb0c6041effd22483908b316a16ce. Production sampler and benchmark wrapper unchanged; no tolerance or arithmetic change. Corrected Windows source/wheel gate still required.
