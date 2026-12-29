# Work records and evidence

Use the [documentation index](../README.md) for workflows and methods, the
[CMD feature matrix](../CMD_FEATURE_MATRIX.md) for current support, and
[open issues](https://github.com/Chain-Frost/pyrorb/issues) for assignments.
Dated work records document a specific revision, population and scope.

## Markdown inventory

At [`2f7eb138`](https://github.com/Chain-Frost/pyrorb/tree/2f7eb1389e43104a53b7b3f3f3111d18e403c821),
`git ls-files '*.md'` reported 326 tracked Markdown files.

| Files | Location and purpose |
| ---: | --- |
| 258 | Dated work records under `docs/work/`, including observations, qualification results, handoffs and software receipts |
| 1 | This evidence index |
| 58 | Top-level `docs/` pages, including user workflows, methods, maintenance guides and supporting records |
| 2 | The synthetic convergence study under `docs/research/` and writer provenance under `docs/third_party/` |
| 4 | Test fixture provenance and setup under `tests/fixtures/` |
| 3 | Root README and agent instructions, plus the pull request template |

Find any of the 258 dated records in the [topic and disposition review](RECORD_REVIEW.md).
It links the individual records, groups related integration receipts and identifies superseded
plans. The [directory listing](https://github.com/Chain-Frost/pyrorb/tree/main/docs/work)
includes the supporting data files and any records added since the review.

## Recent engineering records

- [ENG9 adaptive flux-shape investigation and formula warnings (#103, #116)](2026-12-27-eng9-adaptive-flux-shape.md) — reference/compiled scratch estimates and trade-offs; existing adaptive and CMD profiles unchanged.

- [ENG8 formula divergence (#103, #116)](2026-12-27-eng8-formula-divergence.md) — continuous storage-state reference, fixed-grid convergence, control-timing attribution and retained CMD compatibility departure.

- [ENG6 conservative transfer fluxes and mixed controls (#494)](2026-12-27-eng6-conservative-transfers.md).
- [ENG6 conservative prescribed inflows (#494)](2026-12-27-eng6-conservative-inflows.md) — exact actual-flux source addition, bounded 6/13 authored cases and continuity.
- [ENG6 independent transfer and network control execution (#116)](2026-12-27-eng6-transfer-qualification.md) — retained authored/native evidence, full matched series metrics and explicit capability boundaries.

Current decisions and ownership belong in [STATUS](../STATUS.md), [BACKLOG](../BACKLOG.md),
[roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1) and the
[single CMD feature matrix](../CMD_FEATURE_MATRIX.md). Dated receipts describe an exact historical
revision and scope, not a new assignment, general acceptance, or a request to re-run completed work.
For the full pre-PYR13 topic-by-topic index, use the
[immutable historical index](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/README.md); the
[complete directory at that revision](https://github.com/Chain-Frost/pyrorb/tree/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work)
also preserves records that were never indexed.

## Current engineering and deferred evidence
- [ENG7 compiled interval weights (#103)](2026-12-27-eng7-compiled-interval-weights.md) — matched synthetic and M17 numerical qualification, with adverse timings retained.

- [ENG5 packed adaptive performance (#103)](2026-12-27-eng5-adaptive-performance.md) — exact synthetic and controlled M17 results, source/wheel and independent review; native validation paused.
- [ENG4 adaptive performance and convergence](2026-12-27-eng4-adaptive-performance.md),
  [analytical linear reach investigation](2026-12-27-adaptive-linear-investigation.md) and
  [initial adaptive conservative routing](2026-12-27-adaptive-conservative-routing.md):
  controlled M17 clocks, continuity and performance, with adverse timing cases retained.
- [ENG2 engineering qualification](2026-12-26-eng2-engineering-qualification.md) and
  [independent engineering engine development](2026-12-26-engineering-engine-development.md):
  bounded routing, storage, exchange, restricted deployment and compiled/reference evidence.
  Native validation remains paused.
- [PYR12 integrity and migration](2026-12-23-pyr12-engineering-integrity.md),
  [PYR10 maintenance](2026-12-22-pyr10-maintenance.md),
  [PYR9 reporting and calibration](2026-12-20-pyr9-integrity.md),
  [PYR8 calibration/release](2026-12-20-pyr8-integration.md) and
  [PYR7 workflow integration](2026-12-20-pyr7-integration.md).
- [Single test-machine handoff](2026-12-20-pyr7-local.md) and
  [issue #451](https://github.com/Chain-Frost/pyrorb/issues/451): deferred local reference and
  offline ARR donor work. Do not restart native execution during the pause.
- [Standard RORB input project (#459)](2026-12-27-issue459-standard-project.md) — synthetic three-approach native CMD handoff, stable input identities and isolated operator preparation.
- [Explicit Datapack ARR consumer #407](2026-12-06-issue407-datapack-arr-patterns.md) and
  [bounded MVP acceptance](2026-12-06-pyr6-mvp-acceptance.md); final scientific/engineering
  acceptance remains separate from preliminary publication.

## Retained scientific and original-reference evidence

The [canonical public regression guide](../REGRESSION_DATASET.md) and
[regression contract](../REGRESSION.md) define the maintained evidence and comparator.
The retained original observations, hashes, clocks, frozen policies, adverse cases, and
independent analytical qualification records remain unchanged. Historical snapshots are not fresh runs.

| Area | Selected retained receipts |
| --- | --- |
| Original CMD and report identities | [Original native closeout](2026-11-15-independent-native-closeout.md), [feature verdicts](2026-11-15-independent-cmd-feature-verdicts.md), [public dataset transfer](2026-11-15-public-cmd-data.md) |
| Original CATG/STM/PAR | [Combined CATG admission](2026-12-06-original-catg-combined.md), [independent engineering original execution](2026-12-06-original-catg-engineering.md), [saved deterministic qualification](2026-12-06-issue413-regenerate-short-point-storms.md), [saved MC qualification](2026-12-06-issue413-saved-monte-carlo-expanded.md) |
| Mixed routing, storage and interstation | [PYR6-C](2026-12-06-pyr6-mixed-routing-controls.md), [PYR6-D](2026-12-06-pyr6-nonlinear-storage-continuity.md), [local ISA](2026-12-05-pyr5-interstation-areas.md), [mixed ISA](2026-12-05-pyr5-interstation-controls.md), [compiled ISA](2026-12-05-pyr5-compiled-interstation.md), [coefficient rounding](2026-12-05-pyr5-isa-coefficient-rounding.md), [observed gauges](2026-12-05-pyr5-observed-interstation-events.md) |
| ARR native controls and remaining selection | [PYR6-F](2026-12-06-pyr6-f-native-rainfall.md), [S6 native timing and precision](2026-11-14-s6-r0-r1-local-verification.md), [ARR2019 ARF qualification](2026-11-25-issue192-arr2019-arf-qualification.md), [preburst controls](2026-12-03-rorbwin-preburst-323.md) |
| MC science, frozen research and native evidence | [Ownership separation](2026-11-24-mc-science-software-ownership.md), [conditional/reference study](2026-11-29-issue148-independent-rorbwin-comparison.md), [independent native qualification](2026-11-15-mc150-independent-qualification.md), [native observation receipt](2026-11-16-issue150-windows-native-receipt.md), [rainfall tail/annual applicability](2026-11-25-issue228-rainfall-tail-applicability.md), [bounded #329 numerical completion](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7447244187) |
| Software/performance qualification | [PYR6-A integration audit](2026-12-06-pyr6-a-integration.md), [#258](2026-11-29-issue258-integration.md), [#265 accepted target-host result](2026-12-01-issue265-performance.md), [test efficiency #316](2026-12-02-issue316-test-suite-audit.md) |

The immutable historical index contains the remaining subject-specific links. Current method,
workflow and feature guides also link directly to their evidence. Material not appearing above is
not thereby retired or scientifically superseded.

## PYR13-A/B/C historical retirement (27 December 2026)

The following records are superseded *planning, integration or software-only* handoffs. Their exact
historical Git objects remain available via these links. No original native or independent
scientific evidence, native fixtures, production source, scientific reference or tolerance was
deleted. Retained observations with unique evidence are deliberately left in the active tree.
No extra archive folder is created.

| Retired historical note | Replacement or reason |
| --- | --- |
| [2026-11-10-s0-capture.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-10-s0-capture.md) | Initial evidence-capture implementation replaced by the current capture guide and subsequent actual native campaign. |
| [2026-11-11-s1-s2-integration.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-11-s1-s2-integration.md) | Pre-merge integration handoff superseded by the final implementation merge record, which retains all actual source/wheel comparison counts and failures. |
| [2026-11-15-issue6-batches.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-issue6-batches.md) | Draft batch implementation handoff superseded by the measured batch receipt and maintained engineering interface. |
| [2026-11-15-issue76-cleanup.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-issue76-cleanup.md) | Completed administrative retirement/closure crosswalk; original safeguards and historical evidence remain in maintained tests, records and linked PRs. |
| [2026-11-15-issue9-scoping.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-issue9-scoping.md) | Initial MC planning without calculations; current method records, live scientific issues and the later explicit ownership decision supersede it. |
| [2026-11-15-issue138-types-and-editing.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-issue138-types-and-editing.md) | Merged effective-editing software implementation and CI handoff; maintained workflow and independent integrated S5 qualification retain the actual evidence. |
| [2026-11-15-issue141-native-export.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-issue141-native-export.md) | Merged native-export software receipt (native execution not run at that point); subsequent #143 directly qualified the actual relocated exports. |
| [2026-11-15-probe-nonretained-fail-closed.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-probe-nonretained-fail-closed.md) | Completed software-only comparator-guard proposal; current fail-closed probe and tests own its contract. |
| [2026-11-16-issue143-windows-rorbcmd-handoff.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-16-issue143-windows-rorbcmd-handoff.md) | Obsolete pre-execution Windows prompt; actual #143 native acceptance and separate deferred #451 handoff remain. |
| [2026-11-22-issue9-main-reconciliation.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-22-issue9-main-reconciliation.md) | Historical branch integration and identity reconciliation; no new MC method, research or source evidence. |
| [2026-11-22-pyrorb-identity.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-22-pyrorb-identity.md) | Rename/release-preparation planning, superseded by the canonical namespace migration and maintained package metadata. |
| [2026-11-22-pyrorb-publication.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-22-pyrorb-publication.md) | Historical inactive/one-shot publisher staging and review; retained release-policy and migration receipts, current publishing guide and merged PRs own the accepted process. |
| [2026-11-24-pr-only-writer-release-preparation.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-24-pr-only-writer-release-preparation.md) | Historical delayed-release dependency preparation; maintained packaging and writer documentation replace it. |
| [2026-11-29-issue213-selected-release-policy.md](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-29-issue213-selected-release-policy.md) | Superseded manual-publisher policy; current automatic publication record and publishing guide are retained. |

One historical validation report was deduplicated:
[main-wheel-50.json](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-native-closeout/main-wheel-50.json)
is a byte-for-byte copy of the retained
[main-source-50.json](2026-11-15-native-closeout/main-source-50.json)
(143,592 bytes; SHA-256 `71d87bb28eb9e262839d419420a0a6cd47bb903ee19f24dc7a2a475de01aebaf`).
The original [validation manifest](2026-11-15-native-closeout/validation.json) is unchanged and
describes the historical pair, not two independently present current paths. The historical
[full closeout directory](https://github.com/Chain-Frost/pyrorb/tree/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/2026-11-15-native-closeout)
preserves both exact files. All other distinct closeout and issue #75/#81 validation reports remain active.

The prior six-note November retirement remains documented in the
[pre-retirement index](https://github.com/Chain-Frost/pyrorb/blob/ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b/docs/work/README.md#retired-narrative-handoffs---17-november-2026)
and [immutable November directory](https://github.com/Chain-Frost/python-runoff-routing/tree/1a5175ad9dbf6be03d78b164b169b3ec836e6a9e/docs/work).
