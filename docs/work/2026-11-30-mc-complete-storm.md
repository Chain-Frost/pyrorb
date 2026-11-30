# Conditional complete-storm Monte Carlo

PY-H built on production release `f8cb603319ac63af88ae1dffb2a77a41cff20f96` and programme main
`cf4d8964fced221b6cdf277a983debe4928f16c2`. PY-A checked integration and cost.
PY-C independently reviewed the numerical treatment and authenticated original native evidence.
The [MC guide](../MONTE_CARLO_EXECUTION.md) includes the CLI, Python entry point and runnable configuration.

## Software scope

One plan duration, one explicitly selected ARR legacy table AEP cell and one declared profile
are supported for conditional sensitivity. Persisted draws still supply rainfall AEP, TP,
storm IL, weight and sample ID. Empirical scaling precedes preparation. Supplied ARR defaults
to the median complete storm. An exported cell depth stays fixed. A cell ratio multiplies
each draw's once-ARF-adjusted burst. Both routes put gross PB ahead of the burst and route
the entire sequence through the selected CMD-compatible backend with full sampled IL and project CL.
Both the reference and opt-in compiled execution paths retain their original kernels.

A dry profile bin advances the clock while storage continues routing. Zero PB introduces
zero prefix bins. Prepared gross rainfall is available through the existing TUFLOW writer.
TUFLOW computes its own losses. Explicit burst-only rejection refuses a whole invalid
request. An explicitly selected clamp retains the original trials and records the floor flag
and omitted depth per trial, plus affected count, fraction, total and maximum in the ledger.
The annual-frequency adapter refuses the fixed-cell policy. Source selection occurs during
preparation. Replay checks the referenced bytes, request, population, model and engine identity.

## Independent numerical controls

On a half-hour grid with CL 2 mm/h, gross rainfall of 7, 0, 1.2 and 10.8 mm gave the
following rainfall excess in the four successive bins under the existing CMD full-bin convention.

| Sampled storm IL (mm) | PB bin | Dry gap | Burst bin 1 | Burst bin 2 |
| ---: | ---: | ---: | ---: | ---: |
| 9 | 0 | 0 | 0 | 9 |
| 7 | 0 | 0 | 0.2 | 9.8 |
| 3 | 3 | 0 | 0.2 | 9.8 |

At IL 3 mm, outlet flow persisted through the dry gap. Gross export covered 0 to 7,200 s
in 1,800 s steps. Both backends produced identical full Q and physical clocks through
the routing tail for all three events. Serial and spawn execution gave byte-identical
reference ledgers. Changed request order and backend each refused checkpoint reuse.
The low-level gross exporter refuses a shifted origin. Mixed fixed cells and incomplete
clamp populations are refused. PY-C's final independent checks returned 55 passes and one
Windows directory-symlink privilege skip. A two-draw PB=0 control produced identical plan,
draw and effective-request bytes on base and candidate. Effective-request SHA-256 was
`8e9c201d628db4b1740b2426b0f7902a150e3ee46c1836dc108949f3766560cb`.
The frozen #148 study was neither executed nor modified.

## Native evidence and remaining gates

PY-C verified SHA-256 and size for all 23 R4b/R5 inventory members and 80 R6/R7 members.
RORBwin 6.52 executable SHA-256 was `0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
Installed release-note SHA-256 was `96b0624a8b554b7356a634be69978f6e01fa0301705227f0126e420eab45ccb1`.
R4b and R5 used 6.58 mm of PB, a 121.85 mm burst, IL 21 mm and CL 2 mm/h.
Each original showed 64.2410964 mm total excess and the retained one-bin output label offset.
R5's earlier Decimal comparison retains its 43/45 result at the original tolerance.
See the original [R4b](2026-11-14-s6-r2-r4-loss-preburst.md)
and [R5](2026-11-14-s6-r5-default-preburst.md) observations.

At 6 h and 74.9 km² the recorded Jordan prefix had 16 quarter-hour bins.
At 12 h the 74.9 and 75.0 km² Jordan prefixes each had ten half-hour bins.
At 75.1 km² the observed Inland GSAM prefix had 48 half-hour bins. R5 at 24 h and
100 km² had 21 hourly prefix bins. Coastal effective settings remain unresolved.
The documented ratio caps and >72 h cutoff do not specify a continuous sampled-AEP
law. No native default ordinates were inferred.
See the [duration and area boundary receipt](2026-11-14-s6-r6-r7-default-boundary.md).

Original individual MC summaries lack the full coincident sampled losses and effective
rainfall history. A new deterministic launch could not establish that missing native
MC state. No new native process was launched. Native stochastic equivalence, site/physical
qualification and annual flood-frequency acceptance remain open under #273/#8/#9/#148.
The [native effective-state receipt](2026-11-16-issue150-windows-native-receipt.md)
records the original observability limit.

## Cost and artifact checks

PY-A used 128 fixed saved draws, one warm-up and the median of five serial runs
on Windows 10 x64, CPython 3.14.6. Every event completed. The measurement includes
validation, routing and file I/O, using a 60-minute burst and a 120-minute dry tail.

| Configuration | Preparation (ms) | Execution (ms) |
| --- | ---: | ---: |
| Base PB=0 | 65.271 | 71.193 |
| Candidate PB=0 | 66.310 | 72.940 |
| Candidate with two additional 30-minute prefix bins | 75.203 | 90.011 |

The candidate PB=0 differences were +1.6% preparation and +2.5% execution on this
fixture. Adding the prefix cost 8.9 ms preparation and 17.1 ms execution relative to
candidate PB=0. These timings characterise this small run.

PY-C reviewed package-code-v1-sha256 `b8ef79eaa595df3140d28c0335cb9d55f2cbd44e30f6319a9e7554ab54fceaab`.
Local development wheel SHA-256 was `f5db228f0210a980d7aefa9f9164d65f656393e50be3fb722e2b034fc64855e1`.
Windows 10 x64, CPython 3.14.6, Numba 0.65.1. An isolated interpreter outside the checkout
verified the wheel's package bytes in its own site-packages. Installed affected-module checks
returned 16 passed and one Windows directory-symlink privilege skip. Both full-index
preflights verified 254 original files and 50 eligible cases.

The complete fresh source and installed-wheel 50-case individual Q, scalar, identity
and status reports were byte-identical. Local report SHA-256 (ASCII JSON, Windows
line ending) was `00368f4cd2b8f74701e4cc1fcd65a77d8bec6f2d4c129978420f11b452e943c9`.
The original zero-flow peak-time incompletes are preserved. Whole-repository Ruff
lint/format and strict Pyright passed. The full non-native/non-benchmark source
suite passed 2,043 tests with eight Windows-specific skips (five symlink privilege,
three POSIX-only checks) before the final export-origin guard and clamp control.
Final local and hosted checks are recorded against the exact revision on #273.

## 1 December: original STM and remaining native-effective-input qualification

PY-H read-only follow-up at integrated main `8afedb6dabc3a87675e9570ea1261e08780cb7d0` (v26.12.1.1).
The original #275/#280 software qualification and the frozen PB=0 #148 study are unchanged.
This receipt concerns evidence, not a new product admission or solver result.

### Native observations and gaps

The previously independently authenticated R4b/R5/R6/R7 receipts establish only the tested
RORBwin 6.52 settings. R4b uses the explicit 25/75 prefix over two hourly bins; R5 uses
21 hourly bins from the Inland GSAM default. R6 uses four hours of Jordan preburst
(16 quarter-hour bins) for the 6 h/74.9 km² case. R7 has five hours (10 half-hour bins)
at 12 h/74.9 and 75.0 km², and 24 hours (48 half-hour bins) at 12 h/75.1 km².
The transition occurs despite the same areal source at 75.0 and 75.1 km². It is not
a universal pattern-selection or Coastal-zone rule.

The 5.4% nominal ratio is applied to the once-areally-adjusted burst, not the point depth.
Use the actual written combined depth and complete written weights to reconstruct the supplied
forcing. R6/R7 rounding changes the written weight totals; nominal header depths do not
establish full-precision effective internal rainfall. Retain the observed one-increment
excess-versus-hydrograph clock-label offset, without modifying raw clocks. The earlier strict
excess residuals and unqualified Coastal effective settings remain adverse/unresolved.
The full-bin CL loss-crossing diagnostic is consistent with the principal observed
crossing differences, but its remaining fine-precision failures are not passes.
Do not transfer a different native loss-timing rule to CMD or change the established CMD kernel.

The native R4b/R5 preburst depth is less than storm IL. The existing conditional Python
controls demonstrate low-IL prefix excess and continuous routing, not the native MC joint
sampling/effective-state law. Retained MC summaries do not identify a coincident full
sampled IL, gross/excess arrays, site Q and clocks. Fixed-cell conditional sensitivity
must not be interpreted as continuous-AEP selection or annual flood-frequency evidence.
The parked #150 effective-state investigation remains stopped.

### Original-byte audit (#197)

Read the existing authorised private five-project archive and #95 STM ledger at
`3c2f9053b2e8b04daba78f4f6f043aff7cd2da8e` through authenticated GitHub.
Verified the ZIP directory, relevant transport-part SHA-256 and ledger SHA-256,
and every excluded original object's CRC, SHA-256 and size. All 63 rejected locators
resolve to 56 distinct byte objects. Read all 63 layouts, preserving multiplicity.
The [private supplemental audit](https://github.com/Chain-Frost/runoff-routing-investigations/pull/95#issuecomment-7293721330)
records individual object identities and dispositions against the existing ledger.
No raw project bytes, paths or client data are transferred here.

| Observed source layout | Locators | Disposition |
| --- | ---: | --- |
| Single common combined pattern, non-uniform ordered subarea depths | 36 | 12 annotation/timing candidates; 23 depth-partition failures; one burst-split failure |
| Uniform flag-0 single-burst/single-pluviograph DESIGN, rainfall only | 24 | Candidate for existing explicit #250 direct-depth codec; not generic import or execution |
| Uniform flag-0 single-burst/single-pluviograph DESIGN, additional trailing records | 2 | Retain unsupported; must characterise the additional records separately |
| FIT (rainfall and observed hydrograph records) | 1 | Retain unsupported; not a DESIGN title variation |

The original 26 multiple-pluviograph/ISA/burst error messages were generic parser
guards, not evidence of 26 genuine multiple-source storms. The 24 rainfall-only
direct layouts meet the inspected header, title, interval count and finite
nonnegative depth shape controls. The existing explicit `parse_direct_design_stm`
API is format-only; its actual execution on these originals is not yet verified.
Do not route a flag-0 direct hyetograph through the weighted StormModel or
silently discard trailing observed records.

All 36 combined storms have one shared pattern, start zero, a sufficient horizon,
ordered nonuniform depth tokens and a declared areally weighted average.
32 carry an embedded-burst-filtering-applied annotation. The 12 candidate locators
(10 with that annotation, two without) satisfy the existing suffix tolerance
0.05 percentage points and all 0.01 mm header reconciliation checks when evaluated
against the **declared areal average**, using exact integer hundredths/cross-products.
The other 23 partition checks and one burst-split check fail without changing
the thresholds. A declared areal average is not proof of the actual weighted
mean, source-to-subarea mapping, embedded-filtering procedure or native effective
rainfall. Preserve all spatial depths and written weights. Do not substitute a
uniform depth, regenerate filtering or reapply ARF.

All 36 declared CATG paths differ from retained absolute paths, but match a
retained path after stripping its drive letter. This is a diagnostic alias, not
an authenticated path mapping. All 12 combined candidates have rejected CATG
basename candidates in the final source reassessment (eight distinct
drive-stripped CATG candidates across those 12 locators). None of the 63 rejected
STM locators is among the 394 sampled-attempt STM references. Thus they cannot
explain the historical sampled routing differences and no new original event
execution is demonstrated. Current generic weighted admission remains 531/594.

### Prioritised bounded extension and next evidence

Select the 12-candidate common-pattern/nonuniform combined layout first, after
explicit source/CATG binding and a per-area effective-input observation. Within
that population prefer the two without the filtering-applied annotation for the
initial bounded native check; importing an already written filtered storm is
separate from implementing the native filtering algorithm. No assumption that
the remaining 24 combined layouts share the admitted effective state.
Coordinate with PY-D/PY-I before touching the shared codec/model; roadmap #1
currently reserves that editor scope to PY-D. PY-K owns independent matched-event
qualification. The 24 direct-depth candidates should receive an existing-API
format-only check without broadening #114.

For the combined slice, establish the actual CATG area/depth source order and
the areal-average closure using original bytes and a justified path mapping.
Check full per-area gross rainfall as depth times each written weight divided
by the sum of the complete written weights. Verify exact source tokens, clocks,
preburst split, nonnegative rainfall and per-source depth conservation;
preserve the distinction between gross depth and rainfall excess.
Use full storm IL/CL once and a continuously routed state under the selected
CMD convention. No second ARF, no burst-only IL reduction, no state reset
and no second loss application. TUFLOW receives the identical prepared gross
forcing where its existing export contract supports that spatial input; if it
does not, retain explicit refusal rather than average the inputs.
Do not extend edited nonuniform combined export until its annotation and spatial
binding contract is established; retain original source bytes for unchanged export.

An authored two-source control for subsequent implementation uses 1 and 3 km²,
ordered combined depths 12 and 24 mm, half-hour weights [20, 0, 40, 60],
two prefix bins and two burst bins. Weighted mean is 21 mm; the nominal
preburst and burst annotations are 3.5 and 17.5 mm. Per-source gross arrays
are [2, 0, 4, 6] and [4, 0, 8, 12] mm. With pervious full storm IL 1 mm
and CL 2 mm/h, CMD full-bin excess is [0, 0, 3, 5] and [2, 0, 7, 11] mm.
These are hand-derived synthetic expectations, not native observations.
Verify dry-gap routing, unequal depths, ordered identities, zero and crossing
loss cases, source preservation, wrong counts/IDs, missing/inconsistent
annotations, suffix failure, unsupported flags and export refusal.
Reuse the existing prepared-storm and comparator contracts; no new solver,
runner or regression register.

If existing retained evidence cannot supply a native low-IL deterministic
comparison, prespecify at most one new R4b-style RORBwin 6.52 deterministic
control using the same authorised fixture and verified full storm IL 2 mm
(CL unchanged at 2 mm/h), with R4b IL 21 mm as the retained high-IL control.
Before calculation pin executable, model, source storm, effective settings,
written pattern and both predicted gross/excess vectors, full Q comparison
and raw clocks; confirm the actual output mechanism and isolated destination.
This tests the deterministic loss crossing only. It is not a native MC draw.
A single matched two-source combined comparison may be planned separately
only after exact source binding and effective-input observability are verified.
Native MC low-IL acceptance requires an authenticated coincident sample,
including full sampled loss, forcing, effective excess and site hydrographs.
Do not run the parked #150 campaign or a new MC population to seek those fields.
Keep annual-frequency applicability and continuous-AEP stochastic selection open.

### Validation and integration

The exact original-byte audit and exact-decimal checks above were completed.
No local product parser/solver, source/wheel suite, native process or new
numerical comparison was executed in this follow-up. No product source,
tests, tolerances, goldens, engine selections, prepared-storm contracts or
frozen studies were changed. The existing implementation remains integrated.
The next software batch, when the bounded source semantics are established
and the shared codec ownership is coordinated, requires focused public
synthetic controls, fresh original per-locator source/wheel dispositions,
affected regressions and complete existing 50-case source/wheel reports.
Keep #273/#8/#197 open and #114 deferred beyond the specifically scheduled
bounded slice. No merge or release.

## 1 December continuation: explicit direct-depth execution and spatial boundaries

On AGIL-5LFNZ54, Windows 11 build 26100, CPython 3.14.5, PY-H continued from
`bb2742ca911bf65c41f72f4fb8e276358848c04c`, based on main
`8afedb6dabc3a87675e9570ea1261e08780cb7d0`. This batch adds executable synthetic
safeguards and evidence; it does not change product parsing or numerical kernels.
Shared CATG/codec dependencies were reported to PY-D/PY-I on #273/#197 before editing.

### Original direct-depth API qualification

The existing `parse_direct_design_stm` API admitted **24/24 rainfall-only locators,
17 distinct original byte objects**. Original ZIP SHA-256, compressed ledger SHA-256,
and selected object sizes/SHA-256/CRCs were verified. Every literal interval-depth
vector matched the typed Decimal vector, including zeros and its complete length.
Original bytes, all source spans, timestep, rainfall interval edges and complete
calculation clocks were retained. The isolated installed wheel produced byte-identical
complete per-locator records. The two additional-record files and the FIT file were
refused by that API. This is explicit format-only admission: no generic project
import, direct-depth routing, new historical active settings or native equivalence.
The earlier generic 531/594 STM intake and 394-attempt populations are unchanged.

### Spatial source associations and remaining admission gates

For all **12** combined candidates, the entire declared CATG path after its drive
letter matches exactly one retained CATG locator. Substituting only that locator's
drive yields a live file whose SHA-256 equals the retained object. These are bounded
exact-path/content associations; they do not establish a global historical drive
alias or prove the model was active in a historical native calculation.

All 12 ordered area/depth tables reconcile to the declared areal-average depth
within the existing 0.01 mm allowance using exact rational arithmetic. Complete
written weight tokens and per-depth gross vectors are preserved; each vector
conserves its original depth exactly. This checks the literal tables without
silently sorting graphical labels or admitting computational bindings.
The lexical generation-control order is recorded separately: some GE6.52 models
include storage and nonalphabetic source labels. Their general computational
interpretation remains owned by the CATG workstream.

The two priority candidates without filtering annotations have simple six-source
vectors and exact table closure. Both original CATGs remain refused for
uncharacterised GE6.45 background-image flags; the other ten candidates reference
unqualified GE6.52 CATGs and carry filtering annotations. **0/12 combined storms
are newly admitted**. No original spatial event was routed and no site hydrograph
comparison was manufactured. PY-D/PY-I must independently qualify the CATG source
contracts; spatial annotation/native forcing acceptance remains separate.

### Authored spatial safeguards and software evidence

The authored two-source control above now has 17 executable tests. They cover
unequal depths, full IL 0/1/3 with CL 2, continuous dry-gap routing, source order/IDs,
invalid counts/timing/suffixes, incomplete source annotations and preserved export
refusals. At IL 1 the existing CMD backend produces exactly [0,0,3,5] and
[2,0,7,11] mm excess from gross [2,0,4,6] and [4,0,8,12] mm.
Source and wheel complete outcomes, including all Q, clocks and source diagnostics,
are byte-identical. The existing prepared TUFLOW writer preserves both gross
columns and depths on edges 0/1800/3600/5400/7200 s. This caller-bound synthetic
export does not admit original spatial sources; edited nonuniform STM export
still refuses. No average replaces spatial rainfall.

Package-code fingerprint is
`5cdb0be95c9049dc73322ccfd4c09d4d5ec0d7475aa373b6be07b3f10631bde9`;
wheel SHA-256 is `b40ea523624eb6b4d279965e31056c7e2614dea05fd4332b51e57f8f50fd9a2a`.
The wheel was built from the exact continuation head; subsequent edits are tests
and documentation only. Its package bytes were verified against both runtimes.
Execution used `-B -I`, explicit import roots and asserted package origins from
outside the checkout. An explicit existing dependency location supplied typing
extensions; its `.pth` files were not processed. A local C: target had unreadable
Python files, so the successful fresh installed target is outside the checkout on W:.
The private receipt records exact paths, package file hashes and dependency context.

Both fresh existing CMD probes passed all **50 cases / 19,550 printed ordinates**,
48 scalar passes and the two original zero-flow peak-time incompletes. The complete
individual reports are byte-identical, SHA-256
`706eaab131546e5fcff3ab3ab31b7ff1b83aafd103b02a4bc8bd10bd2a0c7c50`.
Both full-index preflights passed. No snapshots were presented as fresh execution.
The new 17-test file and its strict Pyright check passed. Repository/link and
whitespace checks passed. Broader local quality is not a pass: Ruff launch was
denied; full strict Pyright encountered existing `pytest.approx` unknown types;
affected suites encountered the installed PyRomb missing `OrderedControl` and
temporary copied-helper provenance failures. Complete logs and initial setup
failures remain in the private receipt. Hosted exact-head quality is separate.

### Native disposition and next action

Native calculations in this continuation: **zero**. The installed RORBwin executable
matches the retained SHA-256
`0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
The previously independently authenticated R4b IL21/CL2 evidence is reused as the
high-IL observation, preserving its precision and clock discrepancies. No current
low-IL observation, exact effective-settings preflight or operational R4b capture
mechanism has been verified here. The prespecified single IL2 deterministic control
therefore remains **not run**, rather than launching from unverified settings.
The two-source native comparison is also not run. Neither would supply the missing
coincident native MC sampled-loss/gross/excess/site-Q record by itself.

Next: independent PY-K review of the direct-depth records and synthetic controls;
PY-D/PY-I qualification of the exact priority CATGs; then establish the source/native
spatial binding and operational capture preflight before any bounded native calculation.
Keep #273/#8/#197 open. No frozen PB=0 files, native references, tolerances, register
membership, product source, engines, releases or historical receipts were changed.
