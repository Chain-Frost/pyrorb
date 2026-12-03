# Issue 323 automatic preburst, first implementation increment

The explicit `rorbwin-652-default-preburst/1` policy prepares four admitted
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
their original custody. [R5 receipt](2026-11-14-s6-r5-default-preburst.md)
[R6/R7 receipt](2026-11-14-s6-r6-r7-default-boundary.md)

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

## Outstanding

A new isolated editor/preview attempt selected Coastal in the editor and
emitted the Inland 12 h weight vector after acceptance of the parent design
dialog. No new solver run was made. Coastal persistence and the remaining
row and grid census are open. Publication of source tables alone does not
establish native default availability, temporal gaps or effective behaviour.

The installed release notes document a 1%/50% Data Hub endpoint cap and
zero Data Hub preburst for durations longer than 72 h. The current increment
uses exact legacy table cells. It does not implement endpoint capping,
intermediate interpolation, the >72 h Data Hub cutoff, or a sampled-AEP
mapping. The MC integration is deliberately conditional on a fixed source
ratio cell, with the event's own sampled gross rainfall and storm IL. Its
native joint-state and annual-law acceptance remain open.

Broader and low-IL native comparisons, tie and off-grid resampling behaviour,
the full native census and independent final review remain open under #323.
