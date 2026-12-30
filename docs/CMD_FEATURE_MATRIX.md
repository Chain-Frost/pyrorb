# CMD 6.44 capability and acceptance matrix

[Qualification and evidence limits](CMD_QUALIFICATION.md) · [Development history](CMD_DEVELOPMENT_HISTORY.md) · [Current status](STATUS.md) · [Backlog](BACKLOG.md)

`python-cmd/cmd-6.44` is the temporary default for new schema-2 projects.
`python/engineering-v1` is explicit and the intended future default. Engine-less
schema-1 projects retain the independent engineering profile. `rorb-cmd` uses
an explicitly configured native executable. Preserve saved selections and reject
unsupported cases without fallback.

The maintained original compatible regression has **50/50 printed-Q cases
and 19,550 ordinates**, with **48 complete reporting-scalar passes and two
undefined all-zero peak-time incompletes**. The open
[full CMD gate #5](https://github.com/Chain-Frost/pyrorb/issues/5) includes
physical sites, wider native applicability and scientific qualification.

## One matrix: required/observed CMD capabilities

Engine cells give **R / X / O / Q** in order: recognition, execution,
required output and numerical qualification. **Y** means supported in the
named subset, **N** explicitly refused or unimplemented, **?** unestablished,
and **U** qualification outstanding. **C50** refers to the qualified
compatible original-50 printed Q, with scalar exceptions noted separately.
The boundary column scopes each positive claim. Rows that include several
modes list the supported mode first and identify the remaining modes.

| ID and capability | python-cmd | python | rorb-cmd | Evidence and limits |
| --- | --- | --- | --- | --- |
| 01 Original CMD PAR, CATG and DESIGN STM | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Bounded original source dialect; preserve control order. |
| 02 Original 102.10%-total DESIGN patterns | Y/Y/Y/C50 | Y/Y/Y/U | ?/?/?/U | Compatible original-eight admission preserves original lexemes and effective forcing. |
| 03 Supplemental marker dialects | Y/Y/Y/C50 | Y/Y/Y/U | ?/?/?/U | Three original H cases; independent raw-relative subset. |
| 04 Graphical GE 6.45 code 2 and source fractions | Y/Y/Y/C50 | Y/Y/Y/U | Y/?/?/U | The historical CATG and distinct PR16 producer require separate qualification under #96. Direct native LF execution was observed. |
| 05 Ordered sources and stored/unstored control stack | Y/Y/Y/C50 | Y/?/?/U | ?/?/?/U | The N4 original confirms the bounded compatible path. |
| 06 Single supplied DESIGN event with lumped kc | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | One ISA/pluviograph/burst; native adapter coverage is separately bounded. |
| 07 IL/CL loss crossing, equality, dry and zero loss | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Original and analytical controls; preserve natural zero flows and analytical gaps. |
| 08 IL/RoC loss flag 2 | Y/Y/Y/U | Y/Y/Y/U | Y/N/N/U | `fig67-ilroc` has 301 compatible Q and three report-local scalars; formal site/scalar admission remains open #90. |
| 09 Forcing, source membership and coefficient order | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Independent physical-source and preparation checks extend beyond original printed Q. |
| 10 Positive-m natural routing and confluences | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Supplied ordinary codes 1/3/4/5/7. |
| 10a Ordinary reach types 2/3/4 | Y/Y/Y/U | Y/Y/Y/U | Y/?/?/U | Types 2/3 slope adjustments and type 4 zero delay retain physical distance; five wet witnesses, 414 Q. [Ordinary routing](validation/ordinary-routing.md) |
| 11 Linear and near-linear m, legacy m=0 | Y/Y/Y/U | Y/Y/Y/U | Y/?/?/U | Report-local m=1 and ±0.001 cases; m=0 legacy constant-storage scope remains unresolved. |
| 12 Zero/negative/omitted reaches and nonconvergence | Y/N/N/U | Y/N/N/U | Y/?/?/U | The exact-zero terminal copy is a supported exception. Native archived zero and negative first-reach reports are observed; the selected adapter and general semantics remain unqualified #92. |
| 13 Terminal code-7 and Hyd001 binding | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Bounded terminal source association, with independent native physical binding still required for additional profiles. |
| 14 Multiple outputs and code-11 diagnostics | Y/Y/Y/U | Y/Y/Y/U | Y/N/N/U | Independent Python supports ordinary multiple code-7 outputs only here. Code 11 diagnostics require python-cmd and matched 1,505 Q and 14 defined scalars, with one undefined zero-flow time. Compatible codes 12/14/15 matched 549 Q and 27 scalars in one pervious wet case. |
| 15 Original row tokens and elapsed time | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Python elapsed and original raw native clocks are distinct. |
| 16 Peak magnitude and time | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Compatible scalar gate retains 48 complete and two undefined all-zero times, with separate stored ties. |
| 17 Inclusive reported and physical volume | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | C50 refers to native inclusive scalar only. Physical trapezoid and method-integrated flux use distinct policies. |
| 18 Source pre-addition and initial states | ?/?/?/U | ?/?/?/U | ?/?/?/U | See fixed-storage initial state below. Ordinary nonzero native hidden state is unverified. |
| 19 Physical balance, full recession and refinement | Y/Y/Y/U | Y/Y/Y/U | ?/?/?/U | The [v2 flux check](validation/conservative-routing.md#adaptive-v2-and-fixed-grid-continuity) is opt-in for independent Python only. General accuracy, timestep and conservation acceptance remains #103. [Continuity](validation/storage-continuity.md) |
| 20 Selected engine and persisted provenance | Y/Y/Y/U | Y/Y/Y/U | Y/Y/Y/U | [Versioned workflows](PROJECT_BATCH_MVP.md) and engine-specific failure reporting. |
| 21 Source/wheel verification and fail-closed comparator | Y/Y/Y/C50 | Y/Y/Y/U | Y/Y/Y/U | Original Q comparator covers the current compatible original cohort. Native adapter and independent software checks have separate receipts. |
| 22 Negative source, invalid controls and failure classification | ?/?/?/U | ?/?/?/U | ?/N/N/U | Bounded software guards have separate coverage. The three original CMD negative gaps remain unqualified. Process exit zero can accompany a native fatal error. |
| 23 Repeated events and carry/reset | Y/Y/Y/U | Y/Y/Y/U | ?/?/?/U | Bounded ordered batch isolation; native carry/reset and analytic event-isolation gap remain open. |
| 24 Plain CAT/DAT and graphical CATG named .cat | ?/N/N/U | ?/?/?/U | ?/?/?/U | Cells describe plain CAT/combined DAT. Bounded graphical CATG content with a .cat suffix is an import contract. |
| 25 ISAs, distributed parameters, spatial and multi-burst forcing | Y/Y/Y/U | Y/Y/Y/U | Y/Y/Y/U | Bounded supplied ISA profiles and tailored gauges/controls; broader multi-pluviograph, bursts and mixed distributed combinations are open. [Interstation routing](validation/interstation-routing.md) |
| 26 Generated rainfall, ARR and external preparation | ?/N/N/U | ?/N/N/U | ?/N/N/U | Cells concern CMD generation. [Upstream preparation](ARR_DESIGN_BATCH.md) supplies bounded inputs separately. |
| 27 Per-source imperviousness and DCIA/ICIA | Y/Y/Y/U | Y/Y/Y/U | ?/N/N/U | Historical CMD source fractions 0.5 and 0.2 are authenticated. Distinct DCIA/ICIA and other advanced loss forms remain unresolved. |
| 28 Fixed storage, outlets and initial states | Y/Y/Y/U | Y/Y/Y/U | Y/N/N/U | Native adapter refuses storage capture. Compatible flag 0–3, rating, drawdown and reporting subsets. Independent shared tabulated free weirs and bounded reference parametric zero-drawdown profiles, mₛ=1 with dt≤2kₛ or mₛ=0.8 with kₛ≥2 h and dt≤0.5 h. Interactive design and native internal continuity remain open. [Storage evidence](validation/fixed-storage.md) |
| 29 Concentrated exchanges, diversion/rejoin and mixed networks | Y/Y/Y/U | Y/Y/Y/U | ?/?/?/U | Bounded flags 0–3, area-free, supplied DESIGN and mixed ISA/storage/translation profiles. Compiled and fixed/adaptive subsets have explicit compatibility checks. Observed/general generated transfer workflows remain open. |
| 29a Code 8/18 translation | Y/Y/Y/U | Y/Y/Y/U | Y/Y/Y/U | Native adapter permits translation only within bounded direct observed DESIGN ([three-gauge example](../tests/fixtures/rorb/cmd644-gauging/translated-branch-direct-observed/native.out)). Native zero shift timed out. Compatible signed finite-horizon routing includes code-18 taps. Independent ordinary diagnostics and bounded compiled transfers; conservative positive transport only. |
| 30 Distributed inflow/outflow, baseflow/transmission and limits | Y/Y/Y/U | Y/Y/Y/U | ?/?/?/U | Prescribed/formula/table distribution and capped withdrawals in bounded inputs. General flow limits and wider mixed ISA profiles remain open. [Transfer evidence](validation/channel-transfers.md) |
| 31 Observed DESIGN, FIT and TEST | Y/Y/Y/U | Y/Y/Y/U | Y/Y/Y/U | python-cmd supports bounded supplied events and explicit FIT trials. Independent Python covers terminal DESIGN and interstation TEST. Selected-engine calibration does not establish native FIT support. The native adapter runs bounded DESIGN only. |
| 32 RORBwin raw excess and archive requests | Y/Y/Y/U | Y/N/N/U | Y/N/N/U | Native adapter refuses raw-excess capture. Selected GE 6.52 flags and compatible CSV. CMD acceptance of one flagged CATG did not produce native excess CSV. |

## Delivery sequencing — CLI/text-file MVP versus full CMD replacement

The delivered [CLI and text-file MVP](PROJECT_BATCH_MVP.md) covers declared
source-to-project and single/batch execution subsets. Advanced unresolved
profiles are tracked in #114–#118 alongside #90–#92/#96 and #103.
[Qualification](CMD_QUALIFICATION.md) records the 11 CMD and 10 RORBwin archive
gaps, 10 authored oracles, four authored analytic gaps and the per-engine gate.
