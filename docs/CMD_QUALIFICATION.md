# CMD qualification

[Current capabilities](CMD_FEATURE_MATRIX.md) · [Development history](CMD_DEVELOPMENT_HISTORY.md) · [Comparator and dataset](REGRESSION_DATASET.md)

## Reference, evidence and denominators

The reference is RORB CMD 6.44, executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`. RORBwin
observations have their own executable, source and output identities. The
[public regression register](../tests/fixtures/regression-v1/register.json)
governs all 85 records.

| Population | Denominator | Qualification |
| --- | ---: | --- |
| Original authenticated CMD source/reports | 50 cases, 19,550 ordinates | Fresh compatible source and isolated wheel match all printed Q. There are 48 complete scalar passes, two undefined all-zero unique peak times, and zero scalar failures. |
| Native archive gaps | 11 CMD and 10 RORBwin | Retain the dispositions below, including negative and incomplete outcomes. |
| Authored independent mathematical controls | 10 | These qualify bounded model properties against authored oracles. |
| Authored analytic gaps | 4 | Negative controls, refinement and event isolation remain tracked as gaps. |

The frozen original cohort has 44 archive and six supplemental cases. The two
undefined native peak times are `fig67-zero` and `wheel-zero`. Retain the exact
stored-Q tie policy, original raw increment/time tokens, and the derived model
elapsed grid separately. Native reported volume uses the inclusive sample
sum. Report the physical-horizon trapezoid or actual method-integrated flux
separately with its own balance. An observed terminal Hydrograph column,
a source-model outlet, and an independently verified native physical site
are three distinct evidence claims.

Replaying the original 50 through `python-cmd` qualifies that compatible
path and population. The native adapter's conditional local receipt covers
two 201-row cases. The independent engineering profile has separate
authored and paired numerical comparisons with its own limits. Cached
snapshot reports retain their original software revision; a fresh execution
binds current source, an isolated wheel and its fingerprint, and complete
results to the unchanged fixtures and comparator. Preserve the three
dedicated dry cases and naturally occurring all-zero samples.

## Retained mode, output, and PyRomb qualifications

Reviewed public base `25a1d15fcd915d8446bec4ce30072e1ad5f9f55a`. Existing
[main quality CI 46260571118](https://github.com/Chain-Frost/pyrorb/actions/runs/46260571118)
succeeded on Python 3.11 and 3.14; this is prior-base evidence, not a
fresh run of this change. [#240](https://github.com/Chain-Frost/pyrorb/pull/240)
merged at `282a49201991da60efd16cb59a616dc2b9309421`;
[#242](https://github.com/Chain-Frost/pyrorb/pull/242) merged at
`dcfd6942eefa8071220d67714df06ed5980f49e8`. Their reviewed receipts
supersede the earlier reader-only and combined-preburst-exclusion records.
The single public register supplies exact case, CATG, STM, PAR, OUT and
manifest identities. Native observations use CMD 6.44, executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
No register membership, original outcome, policy, tolerance or fixture
bytes are changed. Report-local proof is not register or physical-site
admission.

**30 November software receipt:** [PR #269 quality run 46279124199](https://github.com/Chain-Frost/pyrorb/actions/runs/46279124199)
succeeded for Windows/Python 3.11 at head `ea8afed982d8e06242f36cbe5897a0a82f787d6d`.
The CI merge checkout `19418b393fb4d6eddc24e6a8382fa3833584bc36` and
that PR head have the same tree `18adc959f5076084c0ff6433fc6e18e0b1d0cf6b`.
Log audit: Ruff passed, strict Pyright zero errors, 1,999 source tests
passed/5 skipped, and the three isolated-wheel test groups total 490
passed/1 skipped. Wheel SHA-256
`c37dd1375a803cc1f7bda5d4814cade1952e7fea6a543dfae454b6e706e088ab`;
installed import origin verified under the external pip target. The
complete two logged fresh-probe JSON records agree exactly, with 50
printed passes, 48 complete reporting passes/two incomplete and retained
code-11 diagnostics. The new PR16 cross-serialization and nonpositive
source tests passed in both suites. These audited hosted results apply to
the exact code tree recorded above. Independent review of #269 was outside
the scope of that log audit. The namespace migration was delivered
separately in [PR #270](https://github.com/Chain-Frost/pyrorb/pull/270).
See [current product status](STATUS.md#product-boundary-and-engines) for
that disposition. The follow-up matrix-only head
`87ddb90a86f30324298378f2a85480e92543a393` also passed [quality run 46290635288](https://github.com/Chain-Frost/pyrorb/actions/runs/46290635288),
with CI checkout `18c584ddc00b9941eaaab396272eab1e011a08b5` on
main `e2b55041e6ab1407be3d8c9dfa84eadaeb1f5c2b`. Log audit again found
1,999 source passes/5 skips, 490 installed-wheel passes/1 skip,
Ruff and strict Pyright success and identical complete logged probe
records (50 printed passes, 48 scalar passes/2 incomplete).
Wheel SHA-256 `c103aa50b2e1997da0d2bc32d316f4ef7db530e014883aa271170ee6faff48bb`.

**#90/#92 — demonstrated report-local comparisons, incomplete formal binding.**
Use the [four-profile receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-15-four-profile-admission-review.md)
and [#242 acceptance](https://github.com/Chain-Frost/pyrorb/pull/242#issuecomment-7231445549).
All four have 301/301 Q and 3/3 directly compared peak/time/inclusive-volume
fields, with source/wheel equality at the reviewed feature head. All use
the original 102.10 combined-preburst STM, five ordered areas and 0.5 h
stored timestep; raw Inc 1–301/Time 0.50–150.50 h is distinct from elapsed
0–150 h. The single terminal code-7 `print_1` is computationally
associated with Hyd001; its native physical label is blank.

| Case | Effective profile | First peak index / elapsed h | Independent engineering-v1 diagnostic peak / max Q / RMS Q / physical volume error (%) |
| --- | --- | --- | --- |
| fig67-ilroc | kc=10, m=0.8, flag 2, IL 20 mm, RoC 0.5 | 73 / 36.5 | -0.036781323 / 0.056044472 / 0.019701328 / -0.177663131 |
| fig67-kc5-m1 | kc=5, m=1, flag 1, IL 20 mm, CL 2 mm/h | 74 / 37.0 | +0.000051557 / 0.000319988 / 0.000100804 / +0.000042169 |
| failure-m-above-one | kc=10, m=1.001, flag 1, IL 20 mm, CL 2 mm/h | 78 / 39.0 | +0.032549149 / 0.034743650 / 0.010331621 / +0.047148530 |
| failure-m-below-one | kc=10, m=0.999, flag 1, IL 20 mm, CL 2 mm/h | 78 / 39.0 | -0.032184168 / 0.034529696 / 0.010298530 / -0.046820155 |

All peak indices match. Max/RMS ordinate errors are divided by CMD peak;
volumes compare physical trapezoids, not original inclusive summary tokens.
The linear result lies within every original printed-Q interval; the
nonlinear differences exceed print uncertainty, not proof of a particular
native defect or an accepted engineering budget. The shared loss forcing
receipt independently checks 1,728 rainfall and 1,728 excess tokens.
The maintained frozen `cmd644-report-scalars-v1` covers the original
50 nominal-m=.8 cases only. The four cases have no `scalar_binding`;
the private register inspected at `345b0b00318a663b9c70c2fe421d1c2c283387ef`
likewise has no independent physical site IDs for these cases. Keep the
four gaps until a reviewed source/site binding and explicit policy scope
decision are available; no new scalar arithmetic or comparator needed.
The 30 November local custody investigation independently anchors the
hypothetical Figure 6.7 outlet at schematic node 10, downstream of
reach 9. The original four native reports leave Hyd001's location blank.
No independently site-bearing native companion or documented eligible
output channel was found. The location text is caller-entered; a repeat
or artificial name cannot prove independent physical identity. The
local investigation stopped with no site-only launch. Retain the four
formal gaps and the frozen 50-case scalar-policy hash/scope; explicit
report-local metrics remain demonstrated. No additional observation is
currently justified.

**#91 — demonstrated bounded diagnostic outputs, unsupported variants.**
The retained `fig67-code11` comparison is separate from the 50-case
population. [Merged #240](https://github.com/Chain-Frost/pyrorb/pull/240)
and [integration CI](https://github.com/Chain-Frost/pyrorb/actions/runs/46094893667)
qualify five full 301-sample flows and 14 defined scalars. Hyd001 is the
zero upstream diagnostic (no unique peak time; native summary time is
not accepted); Hyd002 is rainfall-excess **flow** (not depth); Hyd003
is first-reach downstream flow; Hyd004 is first-reach upstream flow;
Hyd005 is the sole ordinary terminal code-7 print. The two equal
Hyd002/Hyd004 arrays retain distinct identities. All are m³/s; raw and
elapsed clocks remain separate as above. Native report-local legend
and selectors are verified, not independent graphical/geographic
physical locations. First and only code 11 with implicit positive
natural reaches, pervious IL/CL, m=0.8, one ISA/burst and zero rainfall
start is the bounded profile. Other placements/repeats, alternative
loss/reach/exponent settings, edited code-11 CATG export and independent
Python/selected native adapter execution remain unsupported. Ordinary
multiple code-7 software is not a native physical multi-site
qualification. The 30 November custody investigation confirms that
Hyd005's ordinary location is blank; the Figure 6.7 source anchor is
node 10, not an independently observed native receiver. A new case or
site-bearing companion must independently connect the actual receiver
to the source graph before the physical claim can advance. No
site-only launch was justified. Distinguish four diagnostic taps from
physical sites and preserve undefined times.

**#92 — demonstrated native reports, unsupported typed inputs.**
Read-only comparison of the original public CATG, PAR and OUT records
shows each nonpositive case differs from the ordinary Figure 6.7
computational vector only at line 80, first code-1 reach length 5 km
changed to 0 or -5 km. All have kc=10, m=0.8, flag 1, IL 20 mm,
CL 2 mm/h, the same STM and a 301-row Hyd001 report. The two negative
cases use the same CATG/STM but distinct PAR and OUT identities;
all 301 printed increment/time/Q triples match. This is repeat
reporting evidence, not a new independent feature or native rejection.
Descriptive arithmetic on original printed Q at 1,800 s (not hidden
stored Q or a fresh compatible computation):

| Case | Printed peak m³/s / index | Native summary peak / time h / volume m³ | Inclusive sum m³ | Trapezoid m³ |
| --- | --- | --- | ---: | ---: |
| failure-zero-reach | 172.368 / 73 | 172.4 / 36.5 / 5.23E+06 | 5,225,706.0 | 5,225,704.2 |
| failure-negative-reach | 163.577 / 73 | 163.6 / 36.5 / 5.23E+06 | 5,227,210.8 | 5,227,208.1 |
| failure-negative-reach-repeat | 163.577 / 73 | 163.6 / 36.5 / 5.23E+06 | 5,227,210.8 | 5,227,208.1 |

Raw peak row 74 / 37.00 h is elapsed 36.5 h. No native physical name,
storage, conservation or general negative/zero-reach transformation
is established. The current typed source rejects negative length
and rejects a nonterminal zero reach. Only #202's terminal code-5
zero-storage copy immediately before the last code-7 print is allowed.
The focused public native test passed in the exact-head source and
installed-wheel suites, checking recovered original file hashes and
this fail-closed parser behavior. Do not introduce an absolute
length, clamp, deletion or zero-copy generalization. The separate
`failure-invalid-code`, `failure-truncated-storm`, and
`invalid-catchment` have native-error dispositions in both registers;
public raw error artifacts are intentionally absent. A read-only audit
at private revision `345b0b00318a663b9c70c2fe421d1c2c283387ef` verified
all nine original OUT/LOG/manifest byte lengths and SHA-256 hashes
against the private register. The invalid-code case failed reading the
first computational control; the truncated-storm case failed for
insufficient pluviograph input; the invalid-catchment case failed at
the reach-type flag. All three returned zero process exit status, with
fatal log diagnostics and no qualifying Q. These are distinct native
input-error classifications, not native numerical passes. Retain the
restricted raw artifacts in private custody; no fresh capture required.

**#96 — demonstrated producer custody, typed source and exact-LF native
report-local qualification; independent physical binding incomplete.** The [recovery receipt](work/2026-11-15-native-closeout/pr16-recovery.json)
pins exporter `a323d5709f7ce14c6adf46f01e0224b60668340c`,
tree `1d9604ce8d415719e04510167d79646f2ca65d43`, Windows/Python 3.12.16,
GDAL 3130300 and the 20 exact component hashes (basins, centroids,
confluences, reaches; cpg/dbf/prj/shp/shx each). Read-only refreshed
upstream tree contains all 20 components. A batched connector byte audit
now independently matches all 20 SHA-256 hashes and lengths in the
recovery receipt, plus both public CATG artifacts. This supersedes the
initial connector call-limit restriction. The exact 95-line-ending
relationship is also confirmed. Both identities
remain distinct. No producer recovery or GIS dependency is needed.
The focused source/wheel test, passed at the head in the software
receipt above, compares the actual recovered LF
artifact under both .catg and .cat names with the historical CRLF
source, using each of the two unchanged historical PAR/STM pairs.
It requires equal typed model, complete physical clocks, hydrographs,
control identities, diagnostics and statuses, without treating those
new combinations as native observations. Existing historical 49/61
native Q comparisons remain separate.

**30 November exact-LF observation.** [Sanitised local receipt](https://github.com/Chain-Frost/pyrorb/pull/269#issuecomment-7265692218)
records one controlled Windows 10/Python 3.14.6 launch of pinned CMD 6.44
using the unchanged LF CATG
`67ae955b515a0594298fa1b0e48005d4d12db520e0a7dc582f37e6e06d6ad815`
and the original `pyromb-pr2-full` PAR
`7c4ce95174ff18ebca3f0df5fb550a88be65ddbc87e3e336442953d63c164c44`
and STM `7eca0837070e534b9947e0b4ca832763959ec8d973b7b1a18b24fa361f42dda3`.
The staged PAR and STM match the registered bytes, with lumped kc 0.5,
m 0.8, IL 10 mm, CL 2 mm/h, one ISA/burst, h=0.25 h and 48 increments.
The capture stopped on the first result (30 s timeout, no retry): exit
0, no warnings/errors. Fresh raw OUT SHA-256
`00a82d4a84107055102ce650bd03d6ef642f507d0c58ff815dda5395c9894a8c`.
All 49 raw Inc/Time/Q rows and all three report-local scalar tokens
match the historical CRLF reference. The maintained comparator at
`87ddb90a86f30324298378f2a85480e92543a393` reports 49/49 compatible
ordinates and 3/3 scalars within existing intervals. The new observation
is not an independent hydrological event, nor an extension of the
frozen original scalar population.

| Field | Native observation | Fresh compatible comparison |
| --- | --- | --- |
| Peak discharge (m³/s) | 0.3865 | 0.38646796345710754 |
| First peak index / elapsed h | 6 / 1.50 | 6 / 1.50 |
| Raw native peak Inc / Time h | 7 / 1.75 | Matched native row, not candidate clock |
| Native reported inclusive volume (m³) | 1.76E+03 | Report-local pass |
| Printed-grid / computed trapezoid (m³) | 1759.815 | 1760.014519 |
| Maximum Q / RMS Q difference (m³/s) | — | 0.000047363 / 0.000027194 |
| Maximum Q / RMS Q error (% of native peak) | — | 0.0122543 / 0.0070361 |
| Signed peak / trapezoidal-volume error (%) | — | -0.0082889 / +0.0113375 |

Remote receipt audit read the committed private comparison and freeze
records, checked the exact historical input identities and every
recorded native row/scalar token against the public CRLF reference,
verified raw/elapsed axes and recalculated the peak, trapezoids and
ordinate differences (all 49 candidates within printed half-units).
The raw fresh OUT and capture files are retained locally; the remote
audit does not independently re-hash those files or re-execute CMD.
No numerical implementation defect was identified. The pinned GIS
source anchors outlet c1 at r7 downstream (exported graphical node 8,
print flag 70); the native ordinary Hyd001 location remains blank in
both historical reports and the LF report. This is source geometry
and computational association, not independent native physical-site
binding. Other reach types, output flags and the selected native
adapter are not qualified by the raw executable observation.

**Finite workpack disposition:** the authorised retained-evidence
review and one exact-LF native observation are complete. The local
physical-site search has reached its documented stop condition: no
qualifying independent native receiver observation was found, and no
further native launch is justified. Keep #90/#91/#92/#96 and #5 open
for their explicitly incomplete or broader claims, without assigning
another local sweep. Formal register/scalar-policy admission is
blocked by the missing reviewed site binding and scope decision;
retain existing frozen policy, case sets and zero-flow semantics.
Reopen physical evidence collection only if a new independent
site-bearing record or specific eligible discriminator is identified.
No production changes are justified. The focused source/isolated-wheel
checks and original-byte preflight passed at the software trees above.
That documentation follow-up recorded its own bounded evidence and closed
no issues. The namespace migration subsequently merged in
[PR #270](https://github.com/Chain-Frost/pyrorb/pull/270).
The separate scientific and physical-site acceptance limits above still apply.

### Primary PyRomb import target — upstream PR #16

**Current:** merged #132 admits the historical original 2,913-byte CATG/code-2/FI and independently reviewed #135/#113 verifies its original CMD Q/scalars. Authentic separate upstream **2,818-byte** PR16 exporter LF bytes and eight original CMD captures are now **curated on main by [merged #133](https://github.com/Chain-Frost/pyrorb/pull/133)**, with #134 pinning the 95 LF→CRLF identity substitutions. All eight capture cases remain **gap records** pending formal register/physical admission; bounded report-local comparisons and the producer byte relationship are demonstrated as recorded above. Source recovery is not unrestricted producer/native acceptance. The older pre-#132 branch narratives below are dated, not active current-main parser status. #96 owns producer qualification and #139 selective writer reuse.

**Primary source, not yet merged upstream:** [norman-tom/pyromb PR #16](https://github.com/norman-tom/pyromb/pull/16), exporter fork `phantom-branch/pyromb:Shapely-catchment-matching`, **exact head** `a323d5709f7ce14c6adf46f01e0224b60668340c`, Git tree `1d9604ce8d415719e04510167d79646f2ca65d43`. Verified this tree matches reviewed internal candidate `2e947acde8367545fe6faef79e07e83875eec039`, but **PR #16 remains unmerged**. [RORB writer](https://github.com/phantom-branch/pyromb/blob/a323d5709f7ce14c6adf46f01e0224b60668340c/src/pyromb/models/rorb.py) and [graphical constants](https://github.com/phantom-branch/pyromb/blob/a323d5709f7ce14c6adf46f01e0224b60668340c/src/pyromb/resources/rorb.py) are the pinned exporter specification. Do not use upstream main, a moving branch or historic Chain-Frost/pyromb PR #2 as a substitute.

**Two evidence populations, deliberately separate:**

- **PR16 exporter:** upstream reports an **untouched 2,818-byte RORB output**, SHA-256 `67ae955b515a0594298fa1b0e48005d4d12db520e0a7dc582f37e6e06d6ad815`, with eight writer-byte parity checks against the upstream comparison. **Exact bytes and four genuine GIS layers are now curated in main via merged #133; unrestricted producer/native feature admission remains unqualified** and no original CMD numerical output is qualified for it. Writer-byte parity is not native executable acceptance.
- **Historical Chain-Frost/pyromb PR #2:** `pyromb-pr2-full` and `pyromb-novel-storm` share **one** byte-identical CATG of **2,913 bytes**, SHA-256 `2ad4663ddeaacdfd4bba4b199a29d3eed7bcb6d9f096ff62f6d9d107330bd247`. They have different original storms, separate 49-row/61-row CMD 6.44 reports and retained immutable source references. Their past compatible-candidate computations are **not** a fresh public PR16 import/wheel qualification. The earlier #109 header-only branch is superseded by merged #132 source admission of historical original graphical CATG; this is not independent upstream 2,818-byte PR16 producer acceptance.

**Actual PR16 ordinary RORB writer output contract (not later RORB GE edits):** writes the `RORB_GE 6.45` graphical envelope; a leading computation-mode record `0`; code-1/2/5 reach type, length and conditional slope operands; ordered controls and area/impervious tables; a **single terminal code-7** computational print. Graphical output fields are outlet-confluence node `print=70`, other nodes `print=0`, all nodes `excess=0`, all reaches `print=0`. Current writer exposes **no selectable additional print/excess flags**. A graphical outlet marker is not independent proof of the physical HydNNN mapping; additional print-site/excess classes belong solely to [#91](https://github.com/Chain-Frost/pyrorb/issues/91), not an invented PR16 feature.

**Grammar and source-owner acceptance (#96, #3/#7):** preserve the full graphical section and its original metadata; parse the actual leading `0` computation header, per-reach types/length/slope where present, code 2, area IDs/ordinals, impervious fractions, and exact node/reach/source order. Keep raw graphical metadata separate from independently typed calculation semantics. Historical CATG has ordered codes `1,3,1,4,2,3,1,2,4,5,2,7,0`, six sources, seven reaches and impervious fractions `0,0.5,0.2,0,0,0`. Original `Temporal weights` and arbitrary positive-total rainfall weights coordinate with #94/#93; do not re-label them 100% patterns. Accept recognised *graphical CATG content* through both `.catg` and `.cat` file names in the supported import entry point; this does **not** establish support for arbitrary plain `.cat` grammar or `.dat`.

**Actual exporter fixtures:** upstream [four-layer tests/data](https://github.com/phantom-branch/pyromb/tree/a323d5709f7ce14c6adf46f01e0224b60668340c/tests/data) contains `basins`, `centroids`, `confluences` and `reaches` shapefiles; they are the complete writer input. The two 15-basin [bc_basins GeoPackages](https://github.com/phantom-branch/pyromb/tree/a323d5709f7ce14c6adf46f01e0224b60668340c/tests/data/bc_basins) contain **basins and centroids only** and are not valid complete RORB export fixtures. **C/#96** retains the recovered 2,818-byte parity artifact and complete four-layer producer evidence curated by #133, with exact source-layer hashes and original topology/order; the refreshed source-chain and remaining native observation are recorded above. Recovery itself is complete. Save only a small authorised export and negative cases so ordinary public validation requires **no PyRomb, GDAL, QGIS or private repository**.

**Current public numerical interface:** merged #132 typed and adapted original historical graphical 6.45 code-2/per-source impervious inputs through `python-cmd` with original CMD Q matches; #120 guards code-2 domain. The **distinct upstream PR16 2,818-byte** producer remains to be independently qualified beyond matching historical 2,913-byte originals or recovered byte identity. Independent `python/engineering-v1` mode-2/code-2/FI counterparts and their typed adapter are merged through #110/#125; broader accuracy remains a separate open qualification; optional native adapter/source/physical site meanings are separate claims. Keep original CMD numerical policy intact.

**Finite qualification:** (1) authenticate exporter head, RORB writer and four input layers; independently qualify original-native semantics of the 2,818-byte output now curated by merged #133, separately from historical 2,913-byte source; (2) test meaningful branch/code-2, nonzero impervious, accepted reach forms, stable IDs and terminal output; reject malformed, missing-layer, source/graph mismatch and writer-invalid controls with explicit status; (3) independently qualify native CMD validity for each reach enum *before* generalising it; (4) import graphical content as `.catg` and `.cat`, verifying source map, typed JSON/project identity, execution and output mapping separately; (5) from public **source and isolated installed wheel**, compare every qualified full-horizon Q/peak/time/native inclusive volume against pinned CMD 6.44 original source/report via maintained B/#100 comparator; (6) report default-engine absolute and CMD-relative **percentage** errors with #103 residuals clearly deferred. Keep unsupported/incomplete cases visible. No second parser/solver/matrix and no generic claim from header success, byte parity or historical candidate output.

**Ownership:** C/#96 owns PyRomb source admission and provenance, coordinating #3/#7 and #93/#94; A owns negotiated CMD adapter numerical extension, D the default-engine counterpart, B/#100 the one register/comparator, programme #5 this matrix/status, and A/#91 *other* print classes. The existing #96 and #5 cover the PR16 requirement; **no new child or umbrella is created**. Feature owners provide exact proposed row changes and verified receipts for programme integration.


## All 21 native archive gaps and 14 authored items

**Eleven CMD gap cases:** detailed field-level disposition follows; their classes remain three negative, one incomplete and seven captured/unreviewed, never silently promoted.

### 11 original CMD archive gaps — original outcomes and present public-engine states

All **11** records in the [one register](../tests/fixtures/regression-v1/register.json) retain **coverage = gap** and **files = []**; consequently **none** is a current authenticated source-plus-native full-horizon comparator case. IDs are original evidence identities, but original per-gap source hashes and raw file bindings are not in the published register. Eight complete capture groups are now separately indexed by #133; #154 retains all eight gaps and four bounded direct Q diagnostics. Registered case binding and independent feature/physical acceptance remain necessary before promotion. The archived native outcome is distinct from the *selected public rorb-cmd adapter*, which has not executed these gap cases.

In the case-specific phase columns, **?/?/?/U** means the exact source is unbound/unexecuted through that public engine; it does not negate generic mode support. **Y/N/N/U** denotes known *public* adapter numerical rejection, not an original native CMD rejection. The original CMD may have computed a diagnostic that still lacks a qualified source/wheel comparison. Native error means a successful negative-control classification, **not** a passed hydrograph.

| Original gap ID and archived quality | Effective source/required result and evidence | python-cmd R/X/O/Q | python R/X/O/Q | rorb-cmd R/X/O/Q | Accountable owner; finite acceptance |
| --- | --- | --- | --- | --- | --- |
| **failure-invalid-code**; expected native_error (G) | Exact original control/source, native .out/log token and rejection status missing; require no substituted discharge even if process exit code is zero. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **A/#92**, C/#3 and B/#100. Recover original bytes/error; source and wheel must reject/classify a native-invalid control without computed Q. |
| **failure-truncated-storm**; expected native_error (G) | Need original truncated .stm byte count, parse boundary and native log/error, not a fabricated zero series. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **C/#3**, B/#100. Recover original hash and exact failure receipt, then assert correct invalid/incomplete source status with no discharge. |
| **invalid-catchment**; expected native_error (G) | [S0](work/2026-11-11-s0-native.md) observed malformed native catchment error with **process exit zero**. Missing exact derivative byte binding and raw error in public gap. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **C/#3**, B/#100. Recover malformed input/log identity; prove fail-closed status despite exit zero, no numeric pass. |
| **fig67-code11**; recovered native report; admission incomplete (G) | [S0](work/2026-11-11-s0-native.md) observed **five Hyd001..Hyd005 columns** (upstream, excess, reach and outlet); original outlet ordinates match baseline. Merged #133 preserves the complete original five-column/301-row report; independent physical-site/code-11 qualification remains incomplete; code 11 was a separate first-control derivative. | ?/N/N/U | ?/?/?/U | ?/N/N/U | **A/#91**, C/#3, B/#100. Use recovered raw five-column output and authenticate physical-site mapping, qualify required outputs and fresh source/wheel; if irretrievable, predeclare one minimal local native discriminator. |
| **failure-m-above-one**; captured_unverified (G) | #133 recovered successful m=1.001 native 301-row report; #154 source/wheel 301/301 printed Q pass, report-local scalar intervals consistent; registered scalar/site admission incomplete. | Y/Y/Y/U (bounded Q diagnostic) | Y/Y/Y/U (#242 candidate original engineering diagnostic; [#242 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-28-issue90-92-engineering-combined-preburst.md)) | ?/?/?/U | **A/#92**, B/#100. Bind registered scalars, physical site and clocks before admission; filename does not mean failure. |
| **failure-m-below-one**; captured_unverified (G) | #133 recovered successful m=0.999 native 301-row report; #154 source/wheel 301/301 printed Q pass, report-local scalar intervals consistent; registered scalar/site admission incomplete. | Y/Y/Y/U (bounded Q diagnostic) | Y/Y/Y/U (#242 candidate original engineering diagnostic; [#242 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-28-issue90-92-engineering-combined-preburst.md)) | ?/?/?/U | **A/#92**, B/#100. Bind registered scalars, physical site and clocks; do not infer m=0 from filename. |
| **failure-negative-reach-repeat**; captured_unverified (G) | Complete original output recovered #133; typed/physical semantics and repeat independence unqualified. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **A/#92**, B/#100. Compare recovered original/replicate hashes and native outcome; verify preserved repeat classification, no double-counted qualified reference. |
| **failure-negative-reach**; captured_unverified (G) | Complete original output recovered #133; negative-reach typed/physical semantics remain unqualified. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **A/#92**. Authenticate source and native accept/reject boundary, then appropriate computed Q or fail-closed negative check from source and wheel. |
| **failure-zero-reach**; captured_unverified (G) | Complete original output recovered #133; general zero-reach semantics not admitted. #202 admits only the separately observed final code-5 before final code-7 copy, not this archive gap; zero length does not establish any particular native storage rule. | ?/?/?/U | ?/?/?/U | ?/?/?/U | **A/#92**. Use recovered original inputs and native output; qualify zero-delay routing or explicit native rejection with bounded source/wheel test. |
| **fig67-ilroc**; captured_unverified (G), observed CMD mode 2 | S0 executed original loss **flag 2**, IL=20 mm, coefficient=0.50, printed outlet peak **122.662 m³/s**. #133 recovered full source/report; #154 source/wheel 301/301 printed Q pass; report-local scalar intervals consistent; registered scalar/site admission incomplete; example coefficient 2 is not valid evidence. | Y/Y/Y/U (bounded Q diagnostic) | Y/Y/Y/U (#242 candidate original engineering diagnostic; [#242 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-28-issue90-92-engineering-combined-preburst.md)) | Y/N/N/U | **A/#90**, B/#100. Use recovered flag-2 input and 301-row report; preserve mode, qualify entire Q/peak/time/inclusive volume and fresh source/wheel. |
| **fig67-kc5-m1**; captured_unverified (G), observed CMD m=1 | S0 executed kc=5, m=1, IL=20/CL=2 and recorded **155.494 m³/s** printed peak / 301 rows. #133 recovered original source/report; #154 source/wheel 301/301 printed Q pass, report-local scalar intervals consistent; registered scalar/site admission incomplete. | Y/Y/Y/U (bounded Q diagnostic) | Y/Y/Y/U (#242 candidate original engineering diagnostic; [#242 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-28-issue90-92-engineering-combined-preburst.md)) | ?/?/?/U | **A/#92**, B/#100. Bind recovered original source/report/clock and registered scalars/physical site; keep m=0 separate. |

**Fixed 11-way disposition:** **3 expected negatives + 1 incomplete code-11 + 7 captured/unreviewed**. All 10 RORBwin-deferred native gaps remain a different engine profile; no new GUI work. S0 printed-grid trapezoidal volumes are **not** native inclusive reported volume or evidence of mass conservation. The two original 50-case all-zero peak times (fig67-zero and wheel-zero) remain incomplete in the original reporting population, not in these eleven gap cases.

**Dependencies:** C/#3 and #93–#96 may continue source work independently. A/#90 owns mode 2, A/#91 code 11 and multiple physical sites, A/#92 m/routing/native-negative boundaries; B/#100 owns the only maintained reference/comparison schema. #2 is a *completed capture harness*, not an active E/#2 owner. If the original indexed custody hash/raw native output cannot be retrieved, record exactly which field is missing and a bounded single input/output observation under #5 before any new native run. #103 and private #53 retain deferred physical/scientific questions and do not hold up established CMD feature work.


**Ten GUI-deferred:** gui652-ilcl-baseline; gui652-werribee-fit-kc018-m1; mr-design-areal-reopened; mr-ensemble-24h-5pct; mr-ensemble-three-durations-two-aeps; policy-after-cancel; policy-constant; policy-fresh-constant; policy-vary-first; policy-vary-reload.

**Ten independent authored oracles:** pub-zero-runoff, pub-equilibrium, pub-linear-recession, pub-linear-pulse, pub-junction, pub-loss-equality, pub-loss-crossing, pub-initial-state, pub-branch-order, pub-full-recession. **Four authored analytic gaps:** pub-invalid-negative-k, pub-unsupported-code, pub-nonlinear-refinement, pub-event-isolation. Neither authored group is native CMD acceptance.


## Ordered dependency and exact CMD gate

[#5](https://github.com/Chain-Frost/pyrorb/issues/5) remains open. For each
confirmed CMD requirement establish source recognition, selected-engine
execution, required output and numerical qualification for each Python
engine, plus verify the explicit native adapter. A narrower per-engine
claim requires documented owner acceptance. Maintain original outcomes,
all 85 register classifications and separately scoped physical and
scientific evidence. The completed CLI/text MVP #119 and typed text-file
programme #138–#143 have their own acceptance.

Use [the open-work register](BACKLOG.md) for assignments. #90 owns loss,
#91 diagnostic and physical output binding, #92 reach and error boundaries,
#96 distinct PyRomb exporter/adapter evidence, and #103 physical continuity
and broader engineering accuracy. The existing comparator and register
remain the shared acceptance path. Preserve failures and exact provenance
if new independently authorised evidence becomes available through
[#451](https://github.com/Chain-Frost/pyrorb/issues/451).
