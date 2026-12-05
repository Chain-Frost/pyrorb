# PYR6-G — bounded MVP candidate acceptance intake

**Status, 6 December 2026:** proposed scope and evidence reconciliation, not final MVP approval. Own #10/#213; coordinate final candidate selection through #1. No publication action, version allocation, release-policy or engine-selection change. The authoritative feature-level record remains [CMD_FEATURE_MATRIX](../CMD_FEATURE_MATRIX.md); this is a release-readiness receipt, not another feature matrix.

## Candidate identities and publication disposition

| Identity | Verified value |
| --- | --- |
| Published version | [v26.12.5.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.5.1), tag/source `2e3cc8ed2ea0a21b0eb6403be1f71b37c3317874`, merged #355 |
| Integrated provisional baseline | `4d8967736eb2d05e6121ed679ab0617f4796ab12`, tree `3266ce66b48eaea41291d1c66ef7bc35de319da3`, merged [#400](https://github.com/Chain-Frost/pyrorb/pull/400) |
| Final #400 PR head | `cf1467a2848b53d4d84f0289bbea83ef418d1962`, same tree; [review clear](https://github.com/Chain-Frost/pyrorb/pull/400#issuecomment-7443181250) |
| #400 publication | [47555718644](https://github.com/Chain-Frost/pyrorb/actions/runs/47555718644): eligibility succeeded, log reports PR label or merge marker opt-out; tag/build/publish/release skipped |
| Final MVP candidate | Pending coordinator selection and owner approval; do not claim #400 features are on PyPI |

The [coordinator intake](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7443573065) requests selection after PYR6-B–F dispositions. An eligible future reviewed main merge may use the existing automatic policy. Do not backfill the opted-out #400 commit, manually retry, or designate a final release without the owner decision.

## Published artifact receipt (publisher evidence, not independent index consumption)

[Publisher 47495896575](https://github.com/Chain-Frost/pyrorb/actions/runs/47495896575), build job 145598836738 and upload job 145599712707: all five jobs successful. Actual upload log records these SHA-256 values, also present in the publish attestation subjects:

| Distribution | SHA-256 |
| --- | --- |
| `pyrorb-26.12.5.1-py3-none-any.whl` | `30b367c223777c33a22e9dd44aa10c4034fa8bd9dd7c20f9888018539df093f2` |
| `pyrorb-26.12.5.1.tar.gz` | `8e742c32ca28f02a651c1df8928f7543f8e914efe58e4a6f77e18554b9fd4879` |

Package-code-v1 SHA-256: `4c9e7c7580464afb9b6510b366dab88d61e2b7c62bef9030d720ba0febe5a346`. The publisher built and inspected both distributions, independently installed each outside the checkout on Linux CPython 3.13.18, verified package version/origin, canonical namespace and py.typed, matching installed code against the exact wheel, base dependencies and mcp/dev/research extras with pip check, 24 direct-STM tests per install and the separately pinned PyRomb writer. Source and isolated-wheel complete CMD probe reports were byte-compared. Twine checks passed before upload. The compiled extra is not included in that publisher extras check; it requires a separately evidenced installed runtime.

Actual index JSON/bytes remain independently unverified in this intake: local GitHub and PyPI DNS resolution failed, pip index found no pyrorb distribution, and public web access to the release JSON failed. The publisher hashes are not independently downloaded PyPI hashes. Reuse the existing publisher receipts when the index artifacts, archive metadata and package code are independently bound to them.

## Integrated software candidate: reused exact-tree checks

[Final PR quality 47553529901](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901) and [main quality 47554965449](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449) passed. Main CI Windows 3.11: 2,942 source tests passed, 77 skipped; Windows 3.14: 2,928 passed, 91 skipped. The skipped optional/native controls are not passes. Both lanes verified source/wheel full CMD reports, mixed-grid selection, RecIFD, area-free channel, representative reports, API/CLI smoke and partial-failure results. Main CI artifacts are development builds, not publishable/index artifacts.

| Main CI build | Wheel SHA-256 | sdist SHA-256 |
| --- | --- | --- |
| 3.11 | `83d16fc015234d4ecaa16983a0b2d1258c65ebea25acd12c9f6738bb682d1cda` | `81304ff99a67f21e8ed314fe3f3aaa2411f6da3b272fd846ab85438cf7e959b0` |
| 3.14 | `6231b75b7bf5512161c7c85d4f55334ce0dde80c93bc2eb1f96a19bea5582666` | `4f0c475049eac8fa1987009322a02b48291547fb794bebf05e0fa92fb5afb7a4` |

Package-code-v1 SHA-256: `52d3a383af9657e5c0685f21932d1f5012c0896a948ef5c1aa4077bf62fc0014`. The exact-tree PR 3.11 compiled qualification ran 118 source and 118 installed-wheel tests, both passed. [Retained compiled artifact](https://github.com/Chain-Frost/pyrorb/actions/runs/47553529901/artifacts/15947596158) ZIP SHA-256 `a9d89da7fd67c6f9c11926dae96e834755bc23817466f516edb1ec28f6b7c910`; ZIP digest is not the wheel digest. Main CI intentionally did not rerun the opt-in compiled step.

The existing probe ran all 50 ordinary original CMD comparisons (19,550 Q ordinates), with 48 reporting passes and two undefined all-zero peak-time incompletes. CI compares complete source/installed JSON byte hashes, not just the counts. This is software regression evidence using retained authentic inputs, not new native executions, complete CMD equivalence or independent physical conservation.

## Proposed bounded MVP statement

Installable Python 3.11–3.14 package on Linux/Windows; CLI, Python API, supported RORB text-file imports/exports and typed JSON only. Use the temporary project default python-cmd/cmd-6.44 with reference implementation; explicit independent python/engineering-v1 (and separately bounded conservative candidate) and optional local rorb-cmd are not interchangeable. Engine-less schema-1 retains historical python; never silently migrate explicit selections. No private checkout or native executable required for ordinary use.

| Workflow | Existing evidence and user entry point | Proposed claim |
| --- | --- | --- |
| Create/validate/edit/import/export | [Quickstart](../QUICKSTART.md), [typed editing](../TYPED_PROJECT_EDITING.md), [PAR import](../PAR_PROJECTS.md), [S5 acceptance](../S5_INTEROPERABILITY.md); installed CI test_s5_workflow_acceptance | Admitted graphical CATG/STM/CMD PAR and typed projects; optional separately pinned PyRomb for edited CATG writing |
| Single and ordered events, multiple sites | [batch workflow](../PROJECT_BATCH_MVP.md), engine and batch installed checks | Full selected-engine hydrographs, ordered JSON/CSV/text, explicit site binding and event failures |
| Storage and network controls | [single matrix](../CMD_FEATURE_MATRIX.md), [fixed storage](2026-12-05-pyr5-fixed-storage.md), [mixed storage](2026-12-05-pyr5-mixed-storage-controls.md), [area-free networks](2026-12-05-pyr5-river-reservoir.md) | #400 integrated supported finite profiles only; not all CATG layouts/combinations and not in v26.12.5.1 |
| ARR design and ensembles | [design](../ARR_DESIGN_BATCH.md), [summary](../ARR_DETERMINISTIC_RESULTS.md), installed design and RecIFD checks | Explicit source/probability/pattern/loss/ARF domains, engineering selection from complete comparable cells |
| Multiple durations and paired fixed losses | [deterministic example](../../examples/deterministic_design_workflow.py), [campaign](../ENGINEERING_WORKFLOW.md), [paired loss receipt](2026-12-04-issue313-paired-loss-cases.md); #355 released | Engineering maximum median across durations, explicit lower/upper-middle actual member; ordered fixed pairs share draws, not event IDs or independent replicates |
| MC execution/checkpoint/frequency | [MC execution](../MONTE_CARLO_EXECUTION.md), [frequency](../MONTE_CARLO_FREQUENCY.md), existing source/wheel integration and representative tests | Saved and in-memory finite-population computation, restart/replay, conditional frequency and explicit incomplete/missing mass; scientific use provisional |
| Reference and compiled backends | [engines](../ENGINES.md), [compiled execution](../MONTE_CARLO_EXECUTION.md#explicit-compiled-cmd-execution), exact-tree compiled CI | Opt-in Numba for qualified supported profiles only; no fallback, native executable not bundled |
| Refusals | Installed partial batch and invalid-event checks, engine contract and project validation tests | Explicit invalid, unsupported, unavailable and incomplete outcomes; non-success aggregate where required; no fabricated hydrograph or quantile |

## Executable documentation check

Run the [quickstart](../QUICKSTART.md) from a matching checkout with the installed package import verified from a separate scratch directory. The existing design and campaign subprocess tests already exercise the actual scripts; reuse them rather than adding another campaign runner. A focused test exercises the actual quickstart creation/validation/single/batch commands and collision refusal in a new working directory. Its result is pending PR CI at this intake.

For installed acceptance, run the existing source and external-wheel checks from the maintained quality workflow; run the public design and campaign recipes on the final exact installed artifact with fresh paths. Preserve explicit source hashes, clocks, site IDs, event order, statuses, common-draw identities, checkpoint/runtime identity, incomplete mass and output manifests. Do not regenerate golden data. In the example, an intentionally incomplete frequency report or refused input is a successful negative control only when the expected nonzero status and unavailable fields are retained.

## Remaining release gates and external limitations

- [ ] Coordinator selects exact final candidate after #1/PYR6-B–F dispositions, without claiming any unmerged work.
- [ ] Owner approves the bounded MVP scope, exclusions and final designation; no universal CMD/MC claim.
- [x] Audit the currently published release and current integrated baseline, including skipped publisher.
- [ ] Independently download exact index wheel/sdist and verify SHA-256, size, package source and archive RECORD/metadata, licence/notices and absence of restricted data or direct-URL dependencies. Reuse identical publisher install receipts; separately verify compiled extras on selected artifact.
- [ ] Final artifact installed workflow and full source/installed report acceptance, including examples and explicit refusals; reuse existing exact-tree evidence when identities agree. Record final SHA/version/wheel/sdist hashes and actual environment. No final package exists yet for #400.
- [ ] Exact documentation PR quality and independent review; resolve findings. Reconcile final public claims with selected candidate.
- [ ] Owner-authorised routine eligible release (if needed) under unchanged quality-gated Trusted Publishing; confirm actual index distribution and tag before final designation.

The two published/supported saved DESIGN profiles do not establish broad RORBwin PAR admission (0/174 originals in the retained audit); CATG typed admission is 26/47 on the earlier #322 population, not new #400 original-cohort evidence. Broader #197/#144 belongs to PYR6-B. Unqualified mixed-routing combinations #396/#397 belong to C; nonlinear storage continuity #395/#103 belongs to D, and the +208.686 m³ deep-storage and +479.313 m³ mixed-outlet adverse audits are not resolved by matching printed endpoints. Native inclusive reported volumes and physical integrated volumes are separate. E owns #329/#150 statistical qualification, including the retained adverse frequent-tail and missing 50% result. F owns #323/#273/#152 native rainfall/preburst/ARF/representative limitations. The K4 five primary points passed the finite ±10% screen, but 0.5 EY differs +49.2%, native independence/precision and annual applicability remain inconclusive. Do not promote provisional MC or partial support to scientifically accepted annual flood estimates.

Full CMD #5, wider independent accuracy #4, broader source/project #3/#7, native preparation #8, MC science #9/#148/#228, advanced or unsupported #114–#118/#63 and general GUI/RORBwin authoring are not blanket blockers **if explicitly excluded from the owner's selected MVP scope**. A defect in a claimed ordinary workflow, incorrect/missing result or silent engine substitution, inaccurate installation instructions, missing required artifact/provenance/quality or review, or unresolved evidence needed for a claimed feature **is** an MVP blocker. Native or physical claims require their own evidence. Historical performance #265 is 800,000 in 504.871343 s on its documented runtime, not a new candidate benchmark. No new native or performance campaign is necessary for this documentation receipt.

Keep #10 and #213 open until owner scope/designation and exact final artifact checks are satisfied. Record any newly identified defects against their existing issue; do not close independent science trackers merely because a software release is selected.
