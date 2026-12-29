# Interpreting routing warnings

Both Python engines can report `formula_transfer_timestep_sensitivity`
for discharge-dependent code 9 or 19 channel exchanges. Review the full
hydrograph, physical volumes and sensitivity to timestep before using the
result. The calculation can still complete. The warning neither changes the
routing method nor establishes a native defect.

See [formula-controlled exchanges](ENGINES.md#formula-controlled-channel-exchanges)
for affected controls. The audit proposals below are historical. The
[backlog](BACKLOG.md) records active work.

## Purpose

Implement RORB procedures in Python, with pinned RORB_CMD and RORBwin executables as the **computational source of truth** for verified effective inputs. Preserve version-specific legacy behavior rather than silently correcting or copying unverified quirks. Independently audited or corrected procedures are a separately reviewed future compatibility profile, not an accepted replacement for native numerical equivalence. Historical RORB may exhibit errors in the graphical entry layer, persisted settings, execution preprocessing, routing engine, or reporting. These boundaries must be tested separately.

The same input can have four different representations:

1. User-intended state: what the engineer selected and entered in RORBwin.
2. GUI displayed state: what the interface currently shows, including defaults, stale selections and dependent controls.
3. Persisted/transported state: contents of .cat, .catg, .dat, .stm, GUI .par, CMD .par and any generated effective data.
4. Executed state: settings/rainfall actually used by a named RORBwin/RORB_CMD executable and its reported results.

Do not infer layer 4 from layer 2, or layer 2 from a saved file. Instrument the transitions. In particular, changing a GUI field followed by Cancel, reopen or a new catchment may leave hidden state inconsistent with the visible field. A plausible-looking output does not prove the intended value was applied.

## Three distinct equivalence promises

| Contract | What is required | What is not implied |
| --- | --- | --- |
| Source preservation | Read and retain exact bytes, line endings, field tokens, source spans, ordering and unknown non-computational metadata; unchanged files can be emitted byte-for-byte. | Parser or numerical support. |
| Semantic round-trip | When edited, export files preserving documented computational meaning, stable IDs and control-vector ordering, graph topology, parameter mappings, GUI references and real-world coordinates; verify acceptance by the relevant legacy tool. | Byte-identical output after an intentional edit, or numerical identity with another RORB build. |
| Version-profile numerical parity | An identical, explicit effective model and time grid produces matching hydrographs, with reviewed tolerances, named engine hashes and traceable output locations. | Mathematical correctness, absence of native bugs, or equivalence across GUI and CMD. |

Record which of these contracts is supported for each dialect, engine version and feature. Do not silently skip unknown computational records.

### CatchmentSIM / RORB GE boundary

CatchmentSIM's [RORB export documentation](https://csse.com.au/csim_online_help/rorb.html) says its generated .catg may include graphical-editor data **without generated RORB computational code**, which RORB GE adds on opening and saving. It also warns that Rescale can discard real-world coordinates. Test and document separately:

- direct imported .catg representation;
- computation codes before and after GE save;
- changed/unchanged geometry and georeferencing after save and after Rescale;
- print-location and network ordering before/after;
- execution success and routed results using a controlled storm.

A GIS editor should not silently invent or regenerate numerical control codes without telling the user; equally, a strict importer should not reject valid pre-save graphical-only files as malformed if they are a recognized dialect.

## Legacy behavior versus improved behavior

Two explicit user-selectable concepts are proposed:

- **Legacy compatibility profile:** reproduce the specified, verified RORB build's behavior when necessary for an auditable migration or exact comparison. Keep quirks and exceptions **version-scoped**. Some defects may be unsuitable to reproduce, in which case explain the limitation rather than pretending parity.
- **Corrected / independently audited calculation profile:** implement documented physical/mathematical intent with validated numerical methods. Warn whenever this produces a **material** difference from a known legacy behavior affecting the supplied model.

Never use a single global "RORB mode" that assumes all RORBwin, CMD and historical releases behave identically. Declare unknown or ambiguous version cases explicitly; default to clear rejection for unsupported executable behavior.

A compatibility warning should identify **which old behavior**, **which engine/version**, **affected inputs**, **physical/numerical consequences**, **what was done instead**, **why** and **how to reproduce/compare**. Warning IDs must remain stable. Diagnostic severity should be error for ambiguity that prevents a defensible calculation; warning for accepted but materially changed model behavior; info for lossless cosmetic differences.

A warning must never claim a bug was present in the user's original run solely because a historical release note describes one.

### Example warning contract (illustrative; not a verified bug)

~~~json
{
  "id": "RORB-GUI-LOSS-STATE",
  "status": "hypothesis",
  "legacy_profile": {
    "engine": "RORBwin",
    "version_observed": null,
    "executable_sha256": null
  },
  "trigger": "GUI displayed loss policy differs from persisted/effective policy",
  "severity": "warning",
  "input_location": null,
  "legacy_effective_value": null,
  "new_effective_value": null,
  "explanation": "A retained GUI state must be verified rather than inferred.",
  "evidence_id": null,
  "reproduction_id": null,
  "recommendation": "Check the saved settings and re-run a pinned reference case."
}
~~~

This is a design example. Do not ship it as a factual warning until a version-pinned reproducer exists. Parameter-level differences and source locations should be emitted in machine-readable JSON as well as concise human-readable text.

### ENG-08: native-defect and numerical-quality warning policy

This owner-directed policy governs future warnings for the two Python engines.
It supersedes the illustrative material-difference-only proposal above; it is
not authority to begin a new native/GUI investigation or to change numerical
methods, engine selections, result schemas or tolerances. The historical
[#16](https://github.com/Chain-Frost/pyrorb/issues/16) audit remains deferred.
Use the existing [feature matrix](CMD_FEATURE_MATRIX.md), [engineering
method](ENGINEERING_METHOD.md), [ordinary-reach attribution
receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-engineering-ordinary-reach-attribution.md) and
[numerical issue #103](https://github.com/Chain-Frost/pyrorb/issues/103).

**Confirmed defect notices.** Once an independently reviewed, version-pinned
native defect and its exact applicability condition are established, both
`python-cmd/cmd-6.44` and the applicable `python` engineering profile must
warn when that condition affects the supplied calculation. The notice must
describe the same finding and trigger in both engines, but distinguish their
actual behavior:

- `python-cmd` retains the demonstrated native-compatible computation and
  identifies the affected native behavior and quantitative consequence. Do not
  silently repair it, substitute an engine, relax its comparison gate or
  imply that compatibility constitutes physical correctness.
- `python` identifies the separately validated corrected computation and its
  consequence **only if that correction is established for the exact affected
  domain**. If the engineering result is still affected, unverified or the
  correction does not apply, report that fact; never claim a correction merely
  because the engine differs. A failed or unsupported calculation retains
  its existing explicit status and is not converted to success by a warning.

Confirm the defect through retained authenticated observations with exact
native build/hash, matched effective inputs, source/control/site identity,
complete original clock and an independently evidenced violated invariant
or documented requirement. Demonstrate the causal mechanism, separate
reporting conventions from physical quantities, and independently review
the applicable domain and the corrected engineering result before granting
a native-defect label or correction claim. For every confirmed finding,
record a version-stable machine code, reviewed evidence identity, affected
native build/profile, exact trigger predicate and scope, selected engine and
actual action, control/site where meaningful, quantitative consequence and
remaining uncertainty. Keep the original observation and corrected result
separately attributable. Use a nonfatal warning only for a valid computed
result; it does not change `computed_unvalidated` or certify scientific/native
acceptance. Keep failure/refusal semantics separate.

**Numerical-quality notices.** Material disagreement, root-residual or floor
effects, timestep sensitivity, nonconservation diagnostics, near-boundary
conditions or incomplete comparison evidence may warrant separately named
numerical-quality notices. Such a notice must describe the actual measured or
established condition and selected implementation; it must not assert a
native defect or imply engineering correction without meeting the stricter
confirmation gate above. A large discrepancy activates causal investigation,
not an automatic bug diagnosis at any percentage threshold. Keep complete
signed peak and physical-volume absolute/percentage differences, first-peak
sample and physical time, maximum and RMS full ordinate errors (normalised
by CMD peak), and separate storage/continuity and native inclusive reported
volume where available. An absent denominator makes a percentage undefined.
Retain incomplete, unsupported and unresolved outcomes.

**First numerical-quality notice (ENG8).** The owner explicitly authorised a
warning for formula-controlled code 9/19 channel exchanges in both Python
engines after the [independent formula divergence investigation](work/2026-12-27-eng8-formula-divergence.md).
The review established temporal discretisation sensitivity for a retained
clipped-withdrawal witness, not a confirmed native defect. The warning applies
to the effective formula control, not just its reported diagnostic code, and
does not run another engine, alter routing or certify a correction. It points
to that bounded evidence and recommends full-hydrograph, timestep and
physical-volume review. Other warning classes and the historical native
audit remain deferred.

**Reporting and implementation gate.** Existing
[`EngineDiagnostic`](../src/pyrorb/engine_types.py) entries are used as
error diagnostics by dispatch and several report consumers. Do not overload
them in a way that confuses a valid calculation with failure. At the first
qualified defect, independently review an additive typed nonfatal warning
contract at the common engine-outcome boundary rather than embedding policy
in a numerical kernel. Preserve existing engine-selection, status and
provenance semantics; unaffected outcomes must keep their existing
representation. Specify machine-readable codes plus informative human text,
evidence and trigger scope, and retain individual metrics in normal JSON,
text and batch reporting. Review CSV, batch summaries, compact Monte Carlo
results/checkpoints and MCP output together: warning identity and counts
must remain visible without pretending the event failed, changing event
identity or dropping a completed sample. No warning-triggered second-engine
execution or expensive full-hydrograph retention in compact execution;
evaluate the admitted condition from the available effective input and
result state, and make unavailable evidence explicit. Test matching and
nonmatching inputs, both applicable engine profiles, unaffected serialization,
the ordinary failure path and consistent full/compact/report behavior before
shipping the contract. Except for the explicitly authorised ENG8 numerical-quality notice above, no
warning implementation is authorised until the relevant finding has a reviewed
trigger and action.

**Current limits.** The retained original CATG comparison documented in the
[engineering receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-original-catg-engineering.md) reports
a largest absolute relative peak difference of 0.519%; the bounded authored
ordinary-reach analysis separates input/output rounding, accepted root
residuals and target-floor effects in a Python proxy comparison, not a native
observation. The adverse original network has not been causally attributed
or exactly replayed in this tranche. Use only the existing restricted
custody and retained original input hashes to recover and verify its exact
controlled effective triplet before a bounded offline per-reach replay.
Retain the frozen engine revision, full per-series identity and original
clock; a guessed storm or inferred parameters are not substitutes. Native
execution is paused; no new launch or wider forensic campaign is requested.
There is presently no admitted native-defect warning or proven engineering
correction arising from these comparisons.

## Versioned finding register

For each **suspected or confirmed** issue, retain:

- finding ID, short description and category (GUI entry / import / persistence / preprocessing / solver / reporting / numerical stability / output format);
- status: hypothesis, reproduced, corroborated, intentional/documented, version-dependent, disproved or unresolved;
- engine kind, installed executable hash, observed banner/build, OS, options and effective inputs;
- minimal authorized reproducer; source/input SHA-256; before/after GUI values and saved bytes; screenshots or screen-state records where permitted;
- exact expected invariant or specification; observed behavior; comparison with independently calculated references or another engine; full ordinate differences when applicable;
- severity, result consequence, affected parameter ranges and event/time-grid conditions;
- reproducibility evidence (test type and count, independent reruns, frozen expected output, unique event ID);
- intended Python behavior and warning/error policy;
- original evidence location, permissions, responsible reviewer, source of claim and remaining uncertainty.

Keep distinct **engine bug**, **UI/persistence bug**, **documented but surprising behavior**, **hydrological modeling assumption**, **incorrect source data**, **parser misunderstanding** and **unclassified divergence**. A bug is not confirmed merely by Python disagreeing with native RORB.

### Priority hypotheses from historical release notes

The supplied RORBwin v6.52 release notes describe fixes concerning CMD code-11 rainfall-excess hydrographs, timestep labels/CSV alignment, variable initial and continuing losses across AEP/duration, ARR pre-burst application and ARF double-application, GUI loss-policy persistence, temporal-pattern selection and Monte Carlo/ensemble representative selection. These are **test seeds**, not claims that the current user's installed executables still contain the defects. Capture a distinct build fingerprint for every probe.

## Systematic latent-defect discovery

Use more than known bug reproduction:

1. **State-machine testing:** changed GUI value, cancel, load new model, save, reopen, switch tabs, batch run; assert visible = persisted = effective when specified to be equivalent. Identify stale caches, defaulting, edit-order dependence and hidden state.
2. **Grammar and boundary tests:** small/large counts, missing terminators, decimal/Fortran numeric tokens, duplicate labels, early EOF, invalid flags, mixed line endings, coordinate ranges and maximum run increments. Never run destructive stress tests against client projects.
3. **Metamorphic properties:** identical run after reloading; identical event after prior unrelated run; different GUI entry order with equal effective settings; area/rainfall scaling with expected effect; zero rainfall, zero inflow, conservation, time-grid refinement, unchanged topological identities under purely graphical edits.
4. **Differential tests:** GUI vs CMD with explicit comparable settings, historical binaries where lawfully available, independent analytical cases and Python reference kernel. Differences require a cause classification rather than averaging or tuning tolerances after seeing results.
5. **Numerical stability:** non-finite/negative/near-zero values, long time steps, m close to 1, small storage, zero runoff, high flows, ties/plateaus, solver non-convergence, overflow and branch-order sensitivity.
6. **Targeted static inspection:** PE metadata, imports/exports, embedded error/format strings and compiler/runtime hints can suggest hidden features, branches and code paths; no automatic claim of a defect from a string or symbol alone. Use these hints to design observable tests.

Randomized or combinatorial probes must have bounded case counts, independent seeds, isolated scratch outputs and full audit manifests. A crash or no response must become a reproducible failure report, not a silently discarded run.

## Source and rights boundary

The user-supplied RORB v6 manual contains a licence that restricts modification/development of the licensed software. Australian Copyright Act section 47D provides a limited **conditional** interoperability exception; it is not a blanket licence for whole-program decompilation or copying implementation details: [legislation.gov.au](https://www.legislation.gov.au/C1968A00063/2026-04-02/2026-04-02/text/original/epub/OEBPS/document_1/document_1.html).

This workpack does not authorize decompilation or disassembly. [AGENTS.md](../AGENTS.md) requires source provenance, private-evidence protection and separately reviewed compatibility claims. This handoff permits **only** normal authorized execution, isolated black-box experiments, file/GUI observations, system-call tracing and read-only PE metadata/string inspection within applicable rights. For targeted disassembly or decompilation, first raise a written, narrowly scoped permission/legal-policy decision and update repository instructions if authorized. Do not circumvent protection mechanisms, patch RORB, upload binaries to third-party analyzers or commit binary-derived code, pseudo-code, disassembly, private strings or proprietary sample files.

The eventual independently authored Python code should derive from public mathematical specifications and separately reviewed behavioral tests, with traceable provenance. This project is public at the time of this document; avoid uploading sensitive working evidence.

## Dependencies and delivery

These responsibilities were originally assigned to historical S0/S1/S2 drafts; they are not current live handoffs. The [current backlog](BACKLOG.md) now allocates public engine, parser and regression ownership, and the [S0 reference-capture contract](REFERENCE_CAPTURE.md) remains the supported native-evidence interface. For further specific GUI/CMD observations, track the bounded, deferred [behavior audit #16](https://github.com/Chain-Frost/pyrorb/issues/16) without adding another public runner or expanding RORBwin before the CMD gate. The [original investigation prompt](https://github.com/Chain-Frost/python-runoff-routing/blob/c789c58fc7605c2341fef969ca426d30c3a477bf/docs/work/2026-11-11-rorb-forensics-handoff.md) remains only in immutable Git history, not as an instruction to start a new native campaign.
