# Issue 323 automatic preburst, first implementation increment

The explicit `rorbwin-652-default-preburst/1` policy prepares 11 admitted
RORBwin 6.52 pattern rows through deterministic design and saved-plan
conditional Monte Carlo. The branch starts at held PR #322
`65868e3a7937d308d16210f52d85a3f3e10fc4f0`, tree
`6cd8e9537a47556c0ded83732a1c97120ad5c245`. The main revision at start was
`a7fccacf1b964a598680803f47dcac208789b1bf`. [Issue #323](https://github.com/Chain-Frost/pyrorb/issues/323)
[Held PR #322](https://github.com/Chain-Frost/pyrorb/pull/322)

## Sources and admission

Recovered R5 and all nine R6/R7 capture inventories from the archived local
worktree. The original R6/R7 campaign manifest SHA-256 is
`9cd538f3c3e907e31a9144a3e3b8f68ca7e6119481402cd25b7fe7489e894168`.
All inventoried member sizes and hashes matched. The installed RORBwin 6.52
executable SHA-256 matched
`0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
This increment redistributes numerical pattern values only, as authorised by
the owner in #323. The original software, documents and local captures stay in
their original custody. [R5 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-14-s6-r5-default-preburst.md)
[R6/R7 receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-14-s6-r6-r7-default-boundary.md)

- **Jordan, Nathan, Mittiga and Taylor (2005)**, *Australian Journal of Water
  Resources* 9(1), 69–80, Table 4, p. 75, © Institution of Engineers,
  Australia 2005. The author-posted original presents one average preburst
  pattern with seven published entries from 7 to 0.5 hours before the burst.
  Its 3.2% cumulative total and mixed spacing differ from the saved native
  6 h and 12 h rows, whose active hourly totals are 3.08% and 3.09%.
  The adjoining design-burst pattern material describes a different part of the
  storm. The packaged Jordan-derived rows attest to saved RORBwin data, and
  the derivation of the duration-specific native rows from the paper remains
  unresolved. [Original author-posted paper](https://www.researchgate.net/publication/321536360_Growth_curves_and_temporal_patterns_of_short_duration_design_storms_for_extreme_events)
- **Minty and Meighen (1999)**, Bureau of Meteorology Hydrology Report Series
  No. 6, Appendix B Tables B.1 and B.2. The source report supplies no explicit
  redistribution licence with the tables. The
  published Coastal rows cover 12/24/36/48/72/96/120 h with
  13/11/9/7/5/3/1 three-hour cells. Inland covers 12/24/36/48/72 h with
  8/7/6/5/2 three-hour cells. The original prints Inland 12 h in reverse
  chronological order. Reversing it gives an exact native match across all
  eight incremental tokens. Inland 24 h matches all seven published incremental
  tokens in printed order. At 72 h Inland its two printed increments sum to
  0.18%, while the published cumulative value is 0.17%. Other published
  cumulative and incremental sums can also differ by hundredths. The materialiser
  uses the admitted native incremental tokens for relative weights.
  [Original BoM HRS6](https://www.bom.gov.au/water/designRainfalls/document/hrs6.pdf)
- The installed native duration selector lists 1/2/3/4/5/10/15/20/25/30/45 min
  and 1/1.5/2/3/4.5/6/9/12/18/24/30/36/48/72/96/120/144/168 h.
  This is the burst selector census. The corresponding automatic **preburst**
  availability census is still incomplete. Some retained parameter columns
  contain padding and user-authored timing, including a prior 25/75 row, so
  these columns need fresh effective-state evidence before admission.
  [HARC maintainer discussion](https://harc.com.au/forums/topic/version-6-41-pre-burst-incorporation/)

## Retained event comparison

Captured preburst vectors and total written depths are reproduced exactly for
the five intended cases. Positive source increments divide equally across the
observed finer grid. Each written prefix weight and the combined depth round
to two decimals. The entire written event uses the sum of all written weights
as its denominator. The native row selector changes at 12 h only when the
catchment area exceeds 75 km². Prefix clocks start at the first active source
interval and preserve the full native prefix length.

| Original | Area km² | Row and source → effective min | Prefix bins | Written mm | Peak at h | Native reported volume m³ |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| R6 corrected | 74.9 | Jordan 6 h, 60 → 15 | 16 | 81.05 | 10.25 | 3.78e6 |
| R7 below, corrected | 74.9 | Jordan 12 h, 60 → 30 | 10 | 103.48 | 16.5 | 4.70e6 |
| R7 exactly | 75.0 | Jordan 12 h, 60 → 30 | 10 | 103.47 | 15 | 4.77e6 |
| R7 above | 75.1 | Inland 12 h, 180 → 30 | 48 | 103.47 | 34 | 4.77e6 |
| R5 | 100 | Inland 24 h, 180 → 60 | 21 | 128.43 | 32 | 6.43e6 |

For R6/R7 the preparation uses the published ARF on source gross depth with the
original native burst percentages and the known manual ratio of 0.054. R5 uses
the retained nominal areal burst depth of 121.85 mm. All 225 written weights
and all five combined depths match. The previous printed rainfall comparison
was at native display resolution. The maintained experimental 6.52 loss
function passes 222/225 forcing bins against the unchanged 0.0000018 mm
allowance. The three retained failures are R7 below step 31 and R5 steps 27
and 41. The raw excess clock remains one increment above the hydrograph clock.

The existing deviation calculator compared all 1,005 6.52 CSV hydrograph
ordinates, including trailing zeros, to each Python engine. This is a
diagnostic on an explicit one-area, one-reach projection using the original
computational area, reach length, parameters, prepared input and 200-step
horizon. Importing the original R6 saved PAR fails with an unknown PAR dialect.
Direct CATG and STM admission also refuse its uncharacterised graphical node
and nonunit-pattern depth reconciliation respectively. Both computed engines
match all five first-peak indexes on the physical grid. The native printed
peak and volume above remain separate from the CSV series and its physical
trapezoidal integral.

| Original | python-cmd max abs Q m³/s | python-cmd peak diff % | python-cmd physical volume diff % | python max abs Q m³/s | python peak diff % | python physical volume diff % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R6 corrected | 0.0004974 | −0.0001727 | −0.0000785 | 0.170668 | +0.014938 | −0.242490 |
| R7 below | 0.0004999 | +0.0001191 | +0.0001686 | 0.124701 | +0.028912 | −0.177364 |
| R7 exactly | 0.0004983 | −0.0002752 | −0.0001147 | 0.091964 | +0.006919 | −0.147145 |
| R7 above | 0.0004999 | +0.0002891 | +0.0000243 | 0.092213 | +0.007631 | −0.140799 |
| R5 | 0.0004973 | −0.0003934 | +0.0001156 | 0.061926 | +0.029213 | −0.073326 |

The private report with full Q, maximum/RMS, absolute and percentage differences
has SHA-256 `76a8f5e73c4fa52e4973eacfd9edde99134d3dca736225804d8d4994edb775a2`.
The CSV represents flow to 0.001 m³/s. The comparisons do not increase
numerical tolerances or replace the original references.

## Editor census and additional previews

The isolated RORBwin editor showed all 13 interval columns and the timestep
for each row. Its last row was 72 h. Of the native burst selector's listed
durations, the editor showed no default at any sub-hour duration or at
1.5, 4.5, 18 or 30 h. The 96, 120, 144 and 168 h burst choices sit outside
the preburst table. The two zones use the same displayed Jordan data at
1, 2, 3, 6 and 9 h. The original near-boundary captures separately establish
the 12 h Jordan override. The observed support is duration-specific.

| Family and duration | Editor step min | Non-leading intervals | Check |
| --- | ---: | ---: | --- |
| Jordan 1 h | 15 | 10 | 5 min preview, 30 prefix bins |
| Jordan 2 h | 30 | 7 | 5 min preview, 42 prefix bins |
| Jordan 3 h | 15 | 12 | 15 min preview, 12 prefix bins |
| Jordan 6 h | 60 | 4 | 15 min retained run, 16 prefix bins |
| Jordan 9 h | 60 | 4 | 30 min preview, 8 prefix bins |
| Jordan 12 h | 60 | 5 | 30 min retained runs, 10 prefix bins |
| Inland 12 h | 180 | 8 | Matches all tokens in BoM HRS6 when reordered chronologically |
| Inland 24 h | 180 | 7 | Matches all BoM HRS6 tokens in published order |
| Inland 36 h | 120 | 9 | Preview and wet run, 9 bins at 120 min. BoM HRS6 has 6 bins at 180 min with different values |
| Inland 48 h | 120 | 5 | Preview, 5 bins at 120 min. All BoM increments match in order on its 180 min grid |
| Inland 72 h | 180 | 2 | Preview, 2 bins at 180 min. Both BoM increments match, with the separate 0.17% cumulative token |
| Coastal 12 h | 180 | 13 | Editor values match BoM HRS6 in order |
| Coastal 24 h | 180 | 11 | BoM HRS6 otherwise matches in order. The final editor token is 2.21% instead of 2.24% |
| Coastal 36 h | 180 | 13 | BoM HRS6 has 9 different cells |
| Coastal 48 h | 120 | 7 | All BoM increments match in order on its 180 min grid |
| Coastal 72 h | 180 | 5 | All BoM increments match in order and spacing |
| Coastal 96 and 120 h | | | Present in BoM HRS6, absent from the 6.52 editor table |

The seven new usable row/grid previews applied the controlled 5.4% manual
ratio. Each written prefix matched all its predicted bins. The preview
generated at the design dialog can show the first listed AEP and zero area
before the computational run establishes the effective AEP and area. These
previews qualify the row and equal subdivision rule on the observed grids.
They do not qualify the Data Hub frequency mapping or once-ARF arithmetic.

## New wet Inland 36 h witness

One RORBwin 6.52 solver launch used the effective 36 h and 1% event at
75.1 km², with manual ratio 0.054, full storm IL 0.20 mm and CL 0.25 mm/h.
All 27 written weights match the selector, including nine 2 h prefix bins.
With the original native combined depth of 145.22 mm, all 27 reconstructed
gross intervals match its catchment rainfall listing to 0.1 mm display
precision. The prefix contains 7.440114 mm rainfall and 3.058313 mm native
excess. The candidate loss function has 10/27 passing intervals at the
existing 0.0000018 mm allowance, with a maximum difference of 0.000004158 mm.
The excess labels retain their original one-bin offset.

On the original written rainfall, the explicit computational projection
matches the first native peak at 28 h. Across 201 points, `python-cmd`
maximum absolute Q difference is 0.00004983 m³/s, peak difference
+0.00003412%, and physical volume difference +6.76 m³ (+0.00006828%).
For `python`, those differences are 0.046489 m³/s, +0.028931% and
−4,769.86 m³ (−0.048152%). The original CSV peak is
97.6116 m³/s, its trapezoidal volume 9,905,814 m³, and the original
reported volume is 9.91e6 m³.

The normal published ARF preparation on the 144 mm point burst produces
137.331639 mm areal burst and 144.75 mm written total. Native reported
137.78 mm areal burst and wrote 145.22 mm. With the published-ARF depth
and the same weights, `python-cmd` peak difference becomes −0.356988%
and volume difference −0.354123%, both relative to native. Retain the
input-matched routing comparison alongside this preparation mismatch. No
ARF formula, fallback, tolerance or native reference was changed.

The full private comparison across the six solver cases has SHA-256
`f72c2655f7ace1aa4817cb9b30b4fa2dc4f92fac2f0e1b3fa40faf70dc44aebf`.

## Outstanding

Coastal persistence still fails. Direct window captures confirm the editor
shows distinct GSAM tables with default patterns enabled. Accepting Coastal and
reopening the editor reset the control to Inland. In a separate 12 h preview
and Save As, the persisted PAR contained the Inland row and the preview wrote
the same Inland prefix. The native saved PAR SHA-256 was
`2477f210654be66ac99e364a3cc484eaeb965734ca93d82e372fc5d92e7d952e` and the
preview SHA-256 was
`848e6080e4f92c464ae19c273e86fc558dc89d129848d8a0003f805d2d0d1d97`.
There was no Coastal solver launch. A Coastal editor selection alone is
insufficient evidence of effective Coastal timing.

The installed release notes document a 1%/50% Data Hub endpoint cap and
zero Data Hub preburst for durations longer than 72 h. The current increment
uses exact legacy table cells. It does not implement endpoint capping,
intermediate interpolation, the >72 h Data Hub cutoff, or a sampled-AEP
mapping. The MC integration is deliberately conditional on a fixed source
ratio cell, with the event's own sampled gross rainfall and storm IL. Its
native joint-state and annual-law acceptance remain open.

Exact tie rounding, off-grid resampling, the remaining Coastal effective
settings, native IL at exact preburst equality, and independent final review
remain open under #323.


## Independent review follow-up — written-effective loss audit

The deterministic automatic-pattern preparation previously reported the
nominal ratio depth in the applied-depth and above-storm-IL loss audit, while
the routed event used the rounded written representation. Correct those
fields using the materialiser's returned effective depth; retain the nominal
depth and source ratio in their separate existing provenance fields. The
engine still receives the unchanged full adopted storm IL/CL. Existing
explicit-profile and float64 preparation contracts are unaffected.

The existing shared deterministic/MC test is strengthened with unity ARF,
12 mm burst, 5.4% ratio and 0.65 mm storm IL. The nominal prefix is 0.648 mm,
but the 5.44% written prefix of the 12.65 mm combined storm crosses IL. Check
the represented depth, arithmetic above IL, actual full storm IL, CSV/text
provenance and the unchanged shared MC rainfall/identity checks. This tests
reporting and representation, not an additional native qualification or
change to the accepted pattern data. Focused regression authored; exact-head
validation is required.

## Follow-up — 36 h grids, Coastal persistence and AEP order

The resumed work started at `38fbb21738535f2bcac9556702e7d88d4ad87842`.
The Windows quality run passed at that head. The held base of #326 was still
`65868e3a7937d308d16210f52d85a3f3e10fc4f0`. [Starting quality run](https://github.com/Chain-Frost/pyrorb/actions/runs/47009441366)

- **36 h Inland grid.** Synthetic 36 h areal burst patterns put all burst
  weight in the final bin and kept the accepted 5.4% manual preburst ratio.
  The 60 min preview split each 120 min source interval equally, with 18
  prefix bins. The 180 min preview matched duration-weighted overlaps across
  the same 1,080 min active prefix. Its six written weights were
  `0.75 1.44 0.45 0.75 1.02 1.00`. Both previews retained the original burst
  weights and used the same two-decimal written format. Their SHA-256 values
  were `108a218297583ca8afe7fb5feb23ad1230d0b2ac96dce3b51ae903d90263686c`
  and `97206c8ca88d9b1a5d200d119988f546bf8e481dedfa59b5fb76d00fab9d1082`
  for 60 and 180 min respectively. The 240 min grid divides the burst but
  cannot divide the prefix into whole intervals. Native refused before
  routing with a whole-increment warning. Deterministic and conditional MC
  now share the two additional admitted grids and validate the prefix against
  the event's actual burst grid. Exact tie handling remains unqualified.
- **Coastal persistence.** Selecting the Coastal item by clicking the open
  native dropdown with defaults enabled generated a 48-bin Inland prefix at
  12 h and 30 min. Preview SHA-256 was
  `0c2d64f3b91f6403ec8b160a6bd7c7655f4f1806938ae333fafadae1932555e3`.
  Another attempt toggled defaults off and on after selecting Coastal. The
  reopened editor again showed Inland. Save As retained the Inland row.
  Disabling defaults without supplying user-entered weights refused the 12 h
  event for lack of a pattern. None of these controls established an effective
  Coastal row, so they stopped before solver execution. The five Coastal
  editor rows remain evidence of displayed defaults only.
- **12 h Data Hub AEP order.** The synthetic IFD axis contained 63.2, 50, 20,
  10, 5, 3, 2 and 1%. The reloaded native Data Hub ratio row contained 50, 20,
  10, 5, 2 and 1%. The 3% storm was run first in one fresh RORBwin session and
  after a 5% solve in another. Both used 75.10 km², an 88.10 mm point burst,
  an 82.16 mm areal burst and 0.64 mm nominal preburst. The preceding 5%
  storm used 81.20 mm point burst, 75.97 mm areal burst and 0.76 mm nominal
  preburst. The corresponding 3% STM hashes were
  `d0ffe9fea06fec05e78ad00c18ab8a02a3b38651b318b6f7225c593d7c1393d1`
  and `42d7e33d65a8f7a544537e565239c520cd7c8b89511c5e3f241ca9ee51cdc482`.
  Their generated rainfall tokens, all 201 printed Q ordinates and all 202
  CSV excess rows were identical. The 3% result matches the first-column
  preview's nominal depth in both
  sessions and excludes carryover of the immediately preceding 5% depth for
  this setup. A general absent-cell rule still needs a control that changes
  the first IFD column.
- **36 h ARF provenance.** The original output reports a computational
  catchment area of 75.10 km². The effective storm header confirms 36 h, 1%
  AEP and a 144.00 mm point burst. The replay dialog had the area override
  off and file coefficients on. The saved PAR identifies the synthetic
  South-West Western Australia `[LONGARF]` source, SHA-256
  `dcb5633328cc2c2aa2674c79df9644696408c505b0251cf822530159dcccb0da`.
  Its nine coefficients a–i are `0.183 0.259 0.271 0.33 0.00000385 0.41
  0.55 0.00817 -0.00045`. The saved PAR serializes `0.1830 0.2590 0.2710
  0.3300 0.0000 0.4100 0.5500 0.0082 -0.0004`. The native coefficient
  editor, opened after unchecking the file setting, shows `0.183 0.259
  0.271 0.330 0.00000 0.410 0.550 0.008 0.000`. These are separate source,
  saved and displayed values. The published equation produces areal bursts
  of 137.33163895, 137.67956299 and 137.53069082 mm respectively. The
  effective native 137.78 mm is 0.44836105 mm higher than the full-source
  prediction (+0.32648% relative to that prediction). The native arithmetic
  and its in-memory coefficient precision remain unresolved.

## Continuation with isolated ARF terms and first-column preburst

Assignment K's retained deterministic runs used the same SW WA coefficients
at 24 h and 158 km² and agreed with the published equation at written
precision. The separate Monte Carlo observation and #328 concern
division-boundary ARF for plain bursts.
[Deterministic evidence](https://github.com/Chain-Frost/pyrorb/issues/228#issuecomment-7370782468)
[Division-boundary evidence](https://github.com/Chain-Frost/pyrorb/issues/228#issuecomment-7371186721)

### 36 h deterministic ARF

Four fresh Windows RORBwin 6.52 sessions used the original synthetic
75.10 km² catchment, 2 h grid, 1% AEP, 144.00 mm point depth, uniform rainfall
and first 100 km² areal temporal pattern. The reloaded source path and
file-coefficient option were verified for each hashed derivative. The area
override, preburst, filtering and regional losses were off. Final STM and
report readbacks verified the event settings, Kc 10, m 0.80 and IL/CL 0.20 mm
and 0.25 mm/h. The preview wrote the first IFD column (63.2%) with an area
placeholder. Each control therefore used one wet solve.

| Retained multiplier | Published depth (mm) | Native written (mm) | Native minus predicted interval (mm) |
| --- | ---: | ---: | ---: |
| None | 144.00000000 | 144.00 | −0.00500 to +0.00500 |
| `a` only | 139.48909082 | 139.64 | +0.14591 to +0.15591 |
| `e` only | 143.62222425 | 143.63 | +0.00278 to +0.01278 |
| `h` only | 142.22032389 | 142.51 | +0.28468 to +0.29468 |
| All, retained wet witness | 137.33163895 | 137.78 | +0.44336 to +0.45336 |

At the displayed midpoints, the isolated deductions of 4.36, 0.37 and
1.49 mm sum to 6.22 mm, reproducing 137.78 mm after subtraction from 144 mm.
The `h` term accounts for about two-thirds of the discrepancy. The
AEP-independent `a` term accounts for another 0.15 mm, ruling out an AEP
conversion alone. With the other published operands fixed, the smaller
`e` deduction would require a smaller area or duration. Either change
increases the `h` deduction, whereas native decreases it. The individual
term differences are measured. Native formula or operand handling still
requires separate evidence. Published ARF and numerical allowances were
retained.

### 12 h first IFD column

The matched 20% and retained absent 3% cases used the same model, IFD, Data
Hub and temporal-pattern bytes, 75.10 km² area, 30 min grid, and IL/CL of
21 mm and 2 mm/h. Both used the first IFD column's 0.012 ratio. The fresh
20% witness wrote 59.27 mm areal burst, 0.71 mm nominal preburst and 59.99 mm
combined. Its nominal depth agrees with 0.012 × the 20% areal depth. The
absent 3% cell wrote 82.16 mm areal burst, 0.75 mm nominal preburst and
82.92 mm combined. Its nominal depth agrees with 0.012 × 62.80 mm, the
first IFD column's point depth. Using the first-column areal depth would
produce 0.71 mm nominal.

The deterministic `rorbwin-652-first-ifd-column/1` opt-in records the ratio
cell and depth basis. It uses the unrounded event-specific areal burst to
compute combined depth and the prefix weights relative to the burst. The
opt-in selects the unbanded 100 km² areal ensemble at 3% using exact
duration, bin and region. The 15% reference with a 63.2%-led IFD,
Coastal defaults, exact ties, duration cutoff and sampled MC preburst
remain outside this qualification.

Both engines reproduced all 144 written weights and both combined depths
from source and the isolated wheel using the one-area, one-reach projection.
The original native Data Hub document has a trailing pattern heading and a
requested longitude token different from the IFD's. The local legacy
projection retained the original loss and median ratio tables and used the
IFD's declared coordinate. The original combined document still fails direct
import. Native inputs remain in original custody.

Each routed comparison used all 201 native ordinates and matched the 34 h
first-peak clock. Differences below are relative to the native CSV.

| Engine | AEP | Max abs Q (m³/s) | Signed peak difference | Signed trapezoidal volume difference |
| --- | ---: | ---: | ---: | ---: |
| `python-cmd` | 20% | 0.00004907 | −0.00004608 m³/s (−0.00007561%) | +0.241 m³ (+0.00001282%) |
| `python-cmd` | 3% | 0.00049957 | −0.000125 m³/s (−0.00011385%) | +0.602 m³ (+0.00001783%) |
| `python` | 20% | 0.04707148 | −0.00371087 m³/s (−0.006089%) | −3,631.203 m³ (−0.193322%) |
| `python` | 3% | 0.07967735 | +0.01078708 m³/s (+0.009825%) | −5,434.646 m³ (−0.160947%) |

### Effective Coastal selection

The evidence gap is a saved configuration that reopens with automatic
Coastal timing and writes a Coastal prefix. HARC's published guidance says
preburst settings are saved in the PAR. Its forum question on applied
Coastal patterns has no maintainer answer. Request a minimal 6.52 saved
PAR and emitted STM for 24 h above 75 km² with default Coastal timing,
or confirmation of how to persist the selection in this build. The 24 h
Coastal and Inland prefixes have distinct lengths. User-entered Coastal
weights remain a separate timing choice.
[HARC on PAR persistence](https://harc.com.au/forums/topic/pre-burst-inputs/)
[HARC preburst-pattern discussion](https://harc.com.au/forums/topic/preburst-patterns/)

### Software verification

Windows 10 build 19045 and CPython 3.14.6 with the pinned public reader
fixtures passed repository hygiene, Ruff lint and formatting, strict
Pyright and 2,677 tests. The 14 skips cover optional Numba, POSIX paths
and unavailable Windows symlink operations. The host user-site run had two
import-environment failures involving the MCP subprocess and retired
namespace. Both passed in the isolated source environment.

The wheel was built from a Git archive to preserve the committed file bytes.
Its external installation matched all 91 package files byte for byte and
passed 17 focused tests. All 254 indexed
files verified. Source and isolated wheel produced byte-identical
complete reports for 50 original CMD cases and 19,550 printed Q ordinates,
with 48 reporting-scalar passes and the two retained undefined zero-flow
peak times. The two projected RORBwin comparisons also matched between
source and wheel.

- Package code SHA-256 `434d7ccb953da2c58c770885ba30d5c76ebc29b948017ca4b25b9c52d4232c72`.
- Wheel SHA-256 `e89c49b8f1c2ab94468a42b91eb603b230e85e8c96380588322bd26ade2da212`.
- Complete CMD reports SHA-256 `f187c8d84ddabfeca5d5bcc8f97e3dee0a3bdf0eb051b5dc44c372f033a01267`.
- Full RORBwin comparisons SHA-256 `d9b9450b945065eb8743db3a9e779c36a9fcd162c135378ad43714d1bd52a8f8`.


### Independent review follow-up — batch policy provenance

The first-column AEP option was recorded in successful member loss audits,
but a batch with no prepared members lost the requested option from its
effective manifest. Retain the explicit policy in the top-level selection
metadata regardless of preparation outcome. Omit the field for the existing
exact-cell method, preserving its manifest contract. Keep the per-member
ratio AEP, depth basis and nominal/written-effective depths unchanged.

The existing first-column regression now checks successful selection
metadata, persists an entirely rejected batch using a one-minute dry tail
on the admitted 30-minute grid, and checks the saved effective JSON. The
same test verifies that the existing exact-cell method still omits the
opt-in field. No rainfall, routing, policy admission or native evidence
change. Exact-head software verification is required.
