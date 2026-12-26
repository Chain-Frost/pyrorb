# Independent engineering-engine development — 26 December 2026

Owner-directed development, based on `967800c7ce94016745c1309ec5d6b0910692209e` (merged #464). #465 and #466 are separate concurrent integrity/CI work. Do not duplicate or supersede either. Reconcile the eventual integration candidate with their accepted revisions before main acceptance.

## Scope and allocation

| Stream | Owner | Initial scope | Existing gates |
| --- | --- | --- | --- |
| ENG-01 | Agent A | Attribute matched numerical differences; quantify absolute and relative engineering effects; bounded public controls | #4, #103, #197 |
| ENG-02 | Agent A | Timestep robustness and continuity diagnostics; retain refusals and adverse cases | #4, #103 |
| ENG-03 | Agent B | Explicit optional compiled engineering-v1 ordinary routing, reference-equivalence tests and bounded timing | #4; reuse closed #258/#265 research without reopening |
| ENG-04 | Agent C | Practical selected-engine calibration first; then bounded advanced control/diagnostic parity as separately reviewed | #5, #114–#118 |
| ENG-05 | Coordinator / Agent B | Matched current Python reference/compiled timings with equal effective inputs; native timing deferred | #4, #5, #451 |
| ENG-06 | Subsequent worker | Deterministic and MC matched-event comparison, separate statistical qualification and shared effective settings; no restart of frozen studies | #9, #148, #228 |
| ENG-08 | Agent A / Coordinator | Causal discrepancy classification and warnings for verified native defects, based on existing warning contract | #103, #197, #5, #451 |
| ENG-07 | Coordinator | Review every component diff and exact evidence, send corrective tasks, merge approved components into integration, reconcile current main, qualify combined candidate | #1, #5, #213 |

Use one integration PR against main. Component PRs target this integration branch and are merged only after review, preserving PR history. The current default remains `python-cmd/cmd-6.44`; no default/profile migration, implicit backend substitution, relaxation of tolerances, redefinition of golden references, or publication is authorised by this tranche.

Fresh native RORB CMD execution and timing are **paused** pending availability of the authorised Windows installation. Offline comparisons may use qualified retained native observations and same-input pinned `python-cmd` results with distinct provenance. Existing native work is tracked under #451; no cloud native execution. Do not represent an offline comparison as a new native run.

## Acceptance and review

- For every component, distinguish input recognition, supported execution, numerical comparison, physical correctness, and scientific acceptance. Use existing regression and comparison tooling rather than adding a second inventory or runner.
- Report signed/absolute peak and physical-volume differences, first peak indices, clocks, and max/RMS ordinate differences normalised by reference peak, with undefined percentages for zero denominators. Report m³/s alongside percentages and compare physical storage continuity separately from native reported volume.
- Evaluate interpreted versus compiled engineering for identical inputs before performance conclusions. Bound initial timings, state workload, CPU/interpreter, dependency versions, JIT startup/warmup and worker count; no repeat historic 800k benchmark without explicit owner request.
- Preserve all unsupported cases and actual backend identities; no tolerance or golden changes. Add focused tests, use Ruff and strict Pyright, record actual test/CI outcomes and exact head. Final software qualification must include complete source/installed 50-case regression reports and artifact provenance per AGENTS.md, without claiming those checks establish broad scientific acceptance.
- No merge into main or publication before independent combined review and owner approval. Maintain the single CMD feature matrix once evidence and scope are reviewed.

Owner direction: investigate the cause of material differences. Only independently demonstrated, profile-specific native CMD defects may be named as such. Preserve CMD compatibility and issue an appropriately scoped warning; engineering may correct a defect only with independent justification and must communicate that correction. Unattributed discrepancies and general numerical-quality cautions must not be labelled as known native defects. Keep warning policy in `docs/BEHAVIOUR_AND_WARNINGS.md`.

Component receipts and links will be added to the integration PR as work is reviewed.
