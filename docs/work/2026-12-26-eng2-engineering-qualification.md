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
