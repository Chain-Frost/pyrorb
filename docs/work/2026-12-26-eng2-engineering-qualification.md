# ENG2 — independent-engine refinement and restricted deployment (26 December 2026)

Owner authorised ENG2-A–H after merging #467. Baseline main `574a54c09fcf81066c25cdf347cb9471b954f75b` (tree `eac7b75c91ddb07f3ab79ec017e4b5e97adbc0a0`) includes #465/#466 recent integrity and CI changes and the reviewed #467 integration. The exact #467 Windows quality run 51951346285 passed, including compiled checks. One integration branch targets main; reviewed components target that branch, retaining PR history.

| Stream | Owner | Bounded first delivery |
| --- | --- | --- |
| ENG2-A | Corporate compatibility worker | Base installation without third-party native extensions or bytecode generation; source and wheel smoke for both reference solvers, clarify approved CPython stdlib native modules; fail closed on requested unavailable compilation |
| ENG2-B | Performance worker | Profile matched reference engineering workloads, optimise measured overhead without changing outputs or identity |
| ENG2-C | Performance worker, after B | Assess network-level compilation and implement a bounded useful optimisation if parity/profiling supports it; retain reference default and refusal gates |
| ENG2-D | Feature worker | Next independently defensible nonlinear fixed-storage increment, analytical continuity and retained matched comparator; do not overclaim compound/table/structure support |
| ENG2-E | Feature worker, after D | Next bounded concentrated/distributed channel or diagnostic profile with explicit matching evidence; refuse the rest |
| ENG2-F | Numerical worker | Absolute/relative errors and attribution; original-network input-custody search and controlled comparisons, no reconstruction of missing inputs |
| ENG2-G | Numerical worker | Independent timestep, conservation and adverse-case sensitivity with engineering criteria, retained proxy distinction |
| ENG2-H | Coordinator | Review component changes, correct findings, merge components into integration, qualify final exact source and wheel, verify final CI and main dependencies |
| ENG2-I | Paused | Fresh native RORB CMD comparison and timing, tracked under #451; no native launches in this tranche |

Both reference engine implementations are first-class. Corporate deployment may prohibit `.pyc` and third-party `.pyd` loading; never work around security controls. Base install remains dependency-light. Numba is optional, with `cache=False` in both implementations. No module-level compiled dependency on the base path, no silent backend substitution, no default change, no new Monte Carlo implementation. Existing MC selection, ledger identity, checkpointing and sample contract remain intact. Compiled code must remain optional and validated on unrestricted systems.

Prior evidence: [ENG1 receipt](2026-12-26-engineering-engine-development.md), [matched performance](2026-12-26-eng05-matched-performance.md), [retained discrepancy](2026-12-26-engineering-retained-discrepancy.md). Track #1, #4, #5, #9, #103, #197, #451. Do not duplicate the single feature matrix or historical performance campaign, change native goldens/tolerances, publish private evidence, or claim native defect without independently reviewed specific evidence. Compare full Q/peak/clock/volume, signed and absolute differences. Avoid unrelated feature expansions or unsupported combinations. Clear measured claims, focused lint/type/test checks, exact revision and source/installed parity gates. No main merge of this new integration or publication without owner approval.

## Reviewed components

- #483 ENG2-A, exact reviewed head `8dbccbaea56ac6bd3228ab6a0dafe471552715a1`: independently rerun isolated source and base-only wheel; both reference solvers, explicit compiler refusals, 22 supplied/generated outcomes per run. Merged `0f726f893e6bf668dfbf8e6fa88450cdd8337da0`.
- #485 ENG2-F/G, `b3eb65d11dccfd320adc3478440e009455f0b735`: independent reviewer verified active-root/junction/floor accounting, controlled timestep refinement and retained adverse strict refusal; 67 focused tests. Merged `0300c50307afbacb1e3f69e88a37b44e480c172a`. Original M17 input custody remains unresolved; no native warning or new native run.
- #486 ENG2-D/E, corrected head `5da7669e47614a4cef21761227ce05a7af39cf54`: independent review and formula overflow correction (explicit RoutingNumericalError, two direct controls); nonlinear storage and formula profile limits preserved; 365 focused tests before correction, 173 affected after. Merged `8b22834607c5f91d982cdba67384bf54ba65f372`.
- #484 ENG2-B/C, corrected head `33d90e5729a278b8a3b80a3a1da84ba87d9644e2`: independent review caught 3.11 runtime array annotation issue, fixed with delayed annotations and focused 81 compiled tests. 236 earlier focused, exact paired numerical payloads (24 events each). Retains shared stack; on large warm batch reference 30% and compiled 45% elapsed reduction. Small reference, medium compiled and some first-event timings worsened. Merged `2b9f992149487febcf45a45bdfce0f9dcc38b59f` (tree `f71329b33dd6ebf81957b76f35abdf77c21b3e54`).
- ENG2-H: reconciled the overlapping single-storm code cleanly, verified exact integrated tree, consolidated the single feature matrix and evidence index. Final exact source/installed and Windows compiled-inclusive quality are merge gates; no new merge into main or native work authorised.

ENG2-H also extends the existing opt-in compiled quality lane on Python 3.11 to exercise the engineering compiled network and targeted existing-engine MC tests with source and wheel, rather than relying only on the previously CMD-specific compiled gate. No new MC solver or default is introduced.
