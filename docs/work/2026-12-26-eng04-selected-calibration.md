# ENG-04: fixed-loss selected-engine calibration

Base: `967800c7ce94016745c1309ec5d6b0910692209e` (main). Component of the engineering-engine development integration under #4, #5, #114 and #117. No change to defaults, schema versions, numerical kernels, original fixtures or tolerances.

## Bounded implementation

- Single-event `calibration.search` (including its CLI) and one-event `multi_site.search` accept the stored `python/engineering-v1` selection alongside the existing `python-cmd/cmd-6.44` profile. The same existing prepared project dispatcher executes the immutable typed trial edits, without fallback. Native CMD and the separate conservative candidate are outside this tranche.
- The existing independent external target, DESIGN, fixed IL/CL, physical print, explicit one-based ISA and exact clock restrictions remain. Single-site trials require one lumped ISA and burst; multi-site trials require explicit linked/independent parameter groups on existing mapped ISAs. These workflows never imply native FIT or TEST loss balancing. Numerical and input refusals retain their ordinary status and reason; failed trials cannot be adopted. Report engine identity must match the source project on adoption.
- The CMD compiler option stays CMD-only. Both preparation caches are bounded or cleared at existing trial chunk boundaries. The report continues to carry the selected engine, model and source identities. For engineering multi-site reports, the existing nullable forcing hash is unset: the earlier specific hash is of CMD binary32 gross rainfall, not independent engineering effective forcing. Cross-event aggregate studies therefore refuse a successful engineering report, and multi-event/holdout calibration explicitly stays CMD-only until independent effective-forcing identity is established.

## Verification

Linux CPython 3.12.16; Ruff 0.16.6 lint and formatting pass on changed Python files, strict Pyright reports zero errors/warnings/information. The focused calibration, multi-site, multi-event, calibration-study and calibration-diagnostics suite passed 47 tests from source and passed the same 47 from an isolated installed wheel outside the checkout. The tests include synthetic analytical linear recovery, exact scoring of each replayed candidate, selected model hashes/engine/physical clocks, reversed two-site ordering, original/selected project identity, engine/scoring failures without adoption, and subsequent successful trials. The engineering cross-event refusal and CMD option misuse are tested. No native execution or new scientific reference.

Development sdist SHA-256: `49244ef2272fff5243782a4184179720551d59ccc13e2a00ce01aa498a9fcce7`.
Wheel built from that source SHA-256: `732c736ff42487d57c41c3087187105c8951b8edb8fffbef476d9d0b38a12728`. Installed import was `/tmp/pyrorb-eng-c-installed/pyrorb/__init__.py` under Python isolated mode. These are component checks, not the final combined integration's complete 50-case source/installed qualification, which remains with integration.

## Follow-up priorities and scope ownership

Use the single [CMD feature matrix](../CMD_FEATURE_MATRIX.md) and existing issues; these are prioritised implementation leads, not new qualification entries or assignments:

1. Output-only channel/routing/rainfall diagnostics (11/12/14/15/18 and selected raw excess): #91/#353; reuse bounded retained CMD #240/#350/#396 witnesses. Ordinary code 7 and supported code 8 are distinct from these diagnostic controls.
2. #117 engineering effective-forcing fingerprints, cross-event/holdout calibration, and direct-depth observed DESIGN, FIT and remaining TEST combinations. Supplied terminal observed DESIGN and bounded observed interstation TEST already execute, but the engineering FIT profile is refused. Do not remove guards or claim native calibration parity.
3. #116 concentrated and distributed channel I/O (9/19), diversion and recovery; retained completed CMD #396/#397/#437 work provides bounded reference leads, not a mandate to reopen closed scopes.
4. #115 storage beyond the admitted fixed tabulated free-weir configurations: parametric/table ratings, combined outlets and pipes, initial-state and carryover extensions. Retain #395/#412/#438 results/limits and #103's physical continuity concerns.
5. #114 multiple rainfall sources/bursts, spatial/distributed general inputs and the remaining mixed ISA profiles and nonzero forcing start. Existing independent deterministic design schema 2 and MC effective schema 5 are supported for their bounded generated-event inputs; original saved-native PAR generated workflows have different contracts. Native areal sampling is not engineering preparation. #8/#152/#192 own independent rainfall/selection scientific qualification, #197 the original model/effective-input evidence. #413's already delivered saved-PAR subset is closed; extend only separately assigned residuals.
6. #118 unqualified DCIA/ICIA and advanced impervious modes; ordinary per-source fractions and source identity under #96 are distinct.

Native replay and broader evidence remain separately held under #451 and #5. A working synthetic calibration is not evidence of native FIT equivalence, parameter identifiability or full physical accuracy.

**Review follow-up.** Added a 257-wet-trial engineering-v1 source control:
two chunks (256 and one trial), actual spawn-safe process pool (`workers=2`) versus
serial `workers=1`, byte-identical complete JSON and CSV, identical ranking,
input-order trial identities, unique effective-model hashes and all successful
scores. The CLI report matches API JSON and omits all CMD-prefixed metadata;
explicit Numba selection is rejected. The expanded five-module source suite
passes 49 tests, and both added controls pass against the previously tested
isolated wheel (no package bytes changed by the test-only follow-up). Ruff
lint/format and strict Pyright pass on the changed test file.
