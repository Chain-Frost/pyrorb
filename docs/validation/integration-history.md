# Integration and release history

Use [status](../STATUS.md) and the [CMD capability matrix](../CMD_FEATURE_MATRIX.md)
for current support. For a release use [publishing](../PUBLISHING.md) and the
package from that release. The [integration source register](../work/RECORD_REVIEW.md#integration-and-release-history)
links the original receipts for these milestones.

| Milestone | Decision to carry forward |
| --- | --- |
| Reader, routing and ARR integration | The early S1/S2 run reproduced 16,836 retained Python predictions. All 36 computed CMD catchment profiles fell outside the frozen full-ordinate printing budget, and 25 unreviewed captures were excluded from numerical comparison. [S1/S2 integration receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-12-s1-s2-implementation-merge.md) |
| CMD phase A and installed checks | The later isolated-wheel CMD-compatible run passed 36 admitted original cases over 16,836 native printed ordinates. Fourteen cases were still source-unsupported at that checkpoint. The maintained comparator covers 50 original cases. [Phase A receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-15-cmd-phase-a-completion.md) · [Current CMD regression](../REGRESSION_DATASET.md) |
| November namespace migration, #266 and #270 | Use `pyrorb` for both distribution and imports. The migration provided no forwarding aliases. Replay frozen studies using their original wheels. |
| Practical project review | The historical compiled RORBwin replay retained 96 differing reports and 429 blocked reports. Its population is measured at event/report level. [Original project MVP review](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-original-project-mvp-review.md) · [Compiled replay and saved-project scope](saved-rorbwin-projects.md#historical-compiled-rorbwin-replay) |
| PYR6 K4 | The first retained pair differed by +49.2% at 0.5 EY. The later seed-level comparison found a +1.40% difference in mean discharge at that target and supported acceptance within its bounded numerical scope. [PYR6-A integration receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-pyr6-a-integration.md) · [Initial comparison](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7397314654) · [Bounded assessment](https://github.com/Chain-Frost/pyrorb/issues/329#issuecomment-7447244187) · [Populations and limits](monte-carlo-native-evidence.md#k4-24-hour-areal-comparisons) |
| PYR7 and PYR8 | Keep the selected FIT, observation identities and independent test inputs through calibration and search. Preserve the [Windows handoff](../work/2026-12-20-pyr7-local.md) under [#451](https://github.com/Chain-Frost/pyrorb/issues/451). |
| PYR9, PYR10 and PYR12 | Treat maintenance and integrity checks as software evidence. Preserve engineering exclusions when changing a public interface. |
| Independent engineering allocation and ENG2 | Distinguish reference/compiled agreement, physical continuity and comparison with native runs. Earlier task allocations are historical. |

Automatic publication records establish which artefact was distributed.
Numerical verdicts apply to the tested profiles, dependencies and
populations recorded in the receipts.
