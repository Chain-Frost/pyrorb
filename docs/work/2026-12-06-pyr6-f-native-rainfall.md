# PYR6-F — remaining RORBwin rainfall and selection evidence

Reviewed public main `4d8967736eb2d05e6121ed679ab0617f4796ab12` (tree
`3266ce66b48eaea41291d1c66ef7bc35de319da3`).
Public [#323](https://github.com/Chain-Frost/pyrorb/issues/323),
[#273](https://github.com/Chain-Frost/pyrorb/issues/273),
[#152](https://github.com/Chain-Frost/pyrorb/issues/152) and parent
[#8](https://github.com/Chain-Frost/pyrorb/issues/8) remain open for their
specific native evidence gates. This is a bounded evidence disposition, not
a new numerical profile, native run, or claim of broad RORBwin equivalence.

## A. Automatic preburst selection

The [#323 work record](2026-12-03-rorbwin-preburst-323.md), current
`src/pyrorb/rorbwin_preburst.py` and
`tests/test_arr_design_batch.py` agree on the delivered support:

- Six Jordan rows (1, 2, 3, 6, 9, 12 h) and five Inland rows
  (12, 24, 36, 48, 72 h), with two additional admitted 36 h grids.
  The 12 h boundary selects Jordan at or below 75 km², independently of
  the burst TP kind; above 75 km² the declared GSAM zone is required.
  The five retained original pattern witnesses and seven usable preview
  comparisons underpin the bounded admission, not every possible grid.
- Coastal long-duration editor rows are displayed, but effective saved
  parameters and generated previews did not establish Coastal timing.
  Do not add the five Coastal rows to the native-compatible catalogue on
  the basis of display or published BoM tables. User-defined timing is
  a separately selected option, not automatic Coastal compatibility.
- Sub-hour, 1.5, 4.5, 18 and 30 h defaults are not admitted; 96 h and
  longer are outside the observed preburst editor. The implemented 72 h
  row does not establish an automatic Data Hub zero-preburst cutoff
  beyond 72 h. Retain the explicit refusal for unsupported rows/grids.
- The separate deterministic `rorbwin-652-first-ifd-column/1` opt-in has
  the retained 20%-led first-column and absent 3% witnesses. It distinguishes
  the areally reduced exact-cell burst from the first-column point-depth
  basis for the missing cell. The saved policy survives an entirely rejected
  batch. Do not generalise to the 63.2%-led IFD/15% case, endpoint capping,
  interpolation or sampled AEP. Half-even rounding in the implementation
  is not an independently qualified native exact-tie rule.
- Deterministic and fixed-cell conditional saved MC use the shared written
  storm materialiser. Existing tests compare the written percentages,
  represented rather than nominal prefix depth, full storm IL and persisted
  cell/member provenance. Native sampled MC preburst and annual-law
  applicability are not established by this software identity.

Next qualifying evidence: a genuinely effective, reopened Coastal PAR and
corresponding generated STM (24 h above 75 km², distinguishable Coastal/Inland
prefix lengths); alternatively a maintainer clarification. Stop before
routing if the setting does not persist. Only then admit the corresponding
observed row/grid, not the entire displayed catalogue. For cutoff/missing
cell/tie work require an independently justified new distinguishing input
and predicted alternatives; reuse existing boundary cases. No repeat of
the failed Coastal selection sequence or existing default-pattern sweep.

## B. Deterministic 36 h ARF residual

Reuse the [isolated 36 h observations](2026-12-03-rorbwin-preburst-323.md)
and [negative vector discrimination](https://github.com/Chain-Frost/pyrorb/issues/323#issuecomment-7378062258).
At 75.10 km², 1% AEP and 144.00 mm point depth, the published full-source
depth is 137.33163895 mm versus native written 137.78 mm (+0.44836105 mm
at the printed midpoint). The isolated a/e/h residuals are +0.15090918,
+0.00777575 and +0.28967611 mm. They sum to the combined discrepancy
at display precision. None of the three previously evaluated coefficient
vectors reproduces the isolated written intervals; the closer combined
saved-PAR value is cancellation, not acceptance. The independent
coefficient-loading evidence for retained plain-burst MC concerns
the effective vector at its own operation stage, not this deterministic
36 h operand/calculation discrepancy.

No supported correction follows. Preserve the published ARR method and
separate explicit MC [division-ARF](2026-12-03-issue324-division-arf.md)
policy. The next discriminator must establish an effective operand or
calculation-stage difference, preferably from an authenticated retained
record or maintainer clarification. If a specific competing rule is
identified, freeze its predicted isolated-term written intervals at a
new distinguishing input before a bounded wet native comparison. Do not
repeat the three-vector comparison, fit a multiplier or infer a correction
from an aggregate depth. No new binary inspection or native execution.

## C. Low IL: independent arithmetic on a retained wet witness

The 36 h Inland wet witness in the existing #323 record is relevant to
#273 in addition to the older high-IL R4b observation. It used a 120 min
event grid, 5.4% manual ratio, full IL 0.20 mm and CL 0.25 mm/h.
The recorded written total is 145.22 mm and the retained nine prefix
weights are also in the current parameterised preview test:

`0.39 0.73 1.07 0.25 0.40 0.55 0.68 0.67 0.66`

Their sum is 5.40; the burst weights total 100. The written denominator
is therefore 105.40. Using exact rational arithmetic on these existing
public tokens, each gross prefix bin is 145.22 times its weight divided
by 105.40. Apply IL once, then the full 0.50 mm per-bin CL capped at
remaining rainfall (not the entire unclipped CL demand).

| Prefix quantity | Independent written-basis result (mm) | Retained native receipt (mm) |
| --- | ---: | ---: |
| Gross | 7.440113851992 | 7.440114 |
| Excess, whole-step CL | 3.058322580645 | 3.058313 |

The signed excess residual (calculated minus recorded native total) is
+0.000009580645 mm. For a fractional crossing-step CL alternative under
uniform rainfall intensity, the first bin would produce an additional
0.023442926488 mm and the total would be 3.081765507134 mm; its residual
is +0.023452507134 mm. A burst-only zero-clamp representation has no
preburst bins or prefix excess. The recorded positive native prefix
excess excludes that representation as a reproduction of this event.
These are arithmetic diagnostics on a retained receipt, not newly
observed per-bin effective native values or a new acceptance tolerance.

Reproduction (Python standard library, independent of PyRORB):

```python
from fractions import Fraction as F

weights = tuple(map(F, "0.39 0.73 1.07 0.25 0.40 0.55 0.68 0.67 0.66".split()))
gross = tuple(F("145.22") * weight / (100 + sum(weights)) for weight in weights)
il, cl = F("0.20"), F("0.50")
excess = []
for depth in gross:
    consumed = min(il, depth)
    il -= consumed
    excess.append(max(F(0), depth - consumed - cl))
remaining_first = gross[0] - F("0.20")
fractional_first = max(F(0), remaining_first - cl * remaining_first / gross[0])
print(float(sum(gross)), float(sum(excess)), float(sum(excess) + fractional_first))
```

Executed on Linux CPython 3.13.5. The original #323 record retains
10/27 fine excess comparisons passing, a maximum absolute bin difference
of 0.000004158 mm, and the one-bin excess-export clock offset. Its
input-matched one-area projection matched the first peak at 28 h and
all 201 Q comparisons were calculated, with compatible max absolute
difference 0.00004983 m³/s and physical-volume difference +6.76 m³.
Those prior results are reused at receipt level, not rerun. They do
not eliminate the 36 h ARF mismatch or prove full effective state,
exact IL equality, unchanged original project admission, spatial
source assignment or sampled MC losses.

The remaining #273 work is a materially distinct admissible wet case:
verified effective inputs and common clock, source-bound two-area
complete storm if possible, with distinguishable gross depth/IL
exhaustion and nonzero CL, full excess and Q vectors, and physical
and reported volumes. Verify original CATG computational source order,
area closure and admissible flags first, in coordination with PYR6-B.
Do not infer spatial assignment from table closure or a synthetic
control. Reuse the [direct/spatial receipt](2026-12-02-issue8-spatial-direct-rainfall.md)
and existing complete-storm implementation. Do not repeat the
high-IL witness, the frozen PB=0 population, or a broad MC campaign.
A joint native sampled loss/preburst/source state must be newly
available before extending MC compatibility.

## D. Representative pattern and critical duration

The [deterministic workflow receipt](2026-11-30-issue274-deterministic-design-workflow.md)
retains 640 6.52 and 490 alternative 6.45 reader associations. Eight
6.52 12 h references agree with the upper-middle printed peak when
the middle values differ; first-above-median is indistinguishable in
that condition. A single 6.45 all-zero tie does not establish tie
precedence or missing-member handling. Neither population supplies
the complete common-effective, source-order/native-ordinal and
physical-site binding required by #152. The later real-project
conditional and engineering cohorts are not matched complete native
ensembles with verified effective settings. No new representative
or critical-duration rule is admitted.

Preserve the [existing reporting](../ARR_DETERMINISTIC_RESULTS.md) and
explicit engineering median/actual-member choice, including ties,
ineligibility and mixed-grid equal-horizon handling. Native selections
remain unverified/null. Only independently bound complete native
ensembles with mode/build, original TP identities, physical site,
effective inputs, all members/statuses, native selected reference and
duration aggregation can justify a change. Reuse existing report
readers; do not rerun a solver merely to fill this issue.

## Verification and disposition

Authenticated review of public main and the relevant retained work
records, current selector/test source, private evidence index and
active rainfall/MC and real-project evidence PRs; no new admissible
Coastal, sampled-preburst, 36 h effective-operand or representative
observation located in the reviewed surfaces. The current main
[quality run](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449)
completed successfully (Windows Python 3.11 and 3.14 jobs, strict
quality, packaging, installed-wheel and fresh source/installed CMD
gates). This is existing main evidence, not a new software test run.
No production code, saved schema, data, fixture, policy or tolerance
changed. No executable or private client evidence redistributed.
No new native calculation or broad regression/MC rerun is justified.
The independent rational check above was executed; the documentation
change is subject to proportionate link/claim checking and review.

The evidence-review slice is complete. New native-compatible rule
branches admitted: zero. Keep #323/#273/#152 and parent #8 open for
the precise new-evidence conditions above. PYR6-A owns integration;
PYR6-B owns original topology admission and PYR6-E owns the separate
native MC numerical/frequency evidence continuation. No merge or
release is requested.
