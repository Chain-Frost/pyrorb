# Assignment I — deterministic float64 complete-storm increment (#8)

Base: `a7fccacf1b964a598680803f47dcac208789b1bf` (tree `67be243d3fb74e80b8c77e0a823ea2e8b8388b78`). Assignment:
https://github.com/Chain-Frost/pyrorb/issues/8#issuecomment-7344087152.

This increment connects the existing float64 fixed/ratio preburst leaf to the
deterministic ARR2019 design v2 producer. Reuses the legacy source selection,
point agreement, full adopted storm losses, project event v2, loss/routing
kernel and gross TUFLOW writer. The original source depth and ratio are retained
alongside computational preburst depth and once-ARF-adjusted burst depth.
Positive preburst keeps all explicit prefix bins; the common horizon includes
the prefix and dry gap. No change to CMD Decimal, MC draws/weights, default
engine, routing solver or topology interface.

Focused controls cover fixed below/equal/above IL, ratio preburst, nonzero CL,
gross export, direct replay, full hydrograph comparison against the existing
engineering represented-event pathway, hand-calculated excess and reach volume
continuity, explicitly selected ARR losses, and grid/horizon refusals. Tests are
authored, not yet executed. This is not native or scientific acceptance.

Remaining: exact-head quality and independent review; bounded nonuniform
source-area mapping and spatial prepared forcing/export; actual source-bound
RecIFD assessment. Coordinate shared project-batch/single-storm interfaces with
G/H and integration with L. No additional native campaign or issue closure.
