# ENG-01/02 — retained original-network discrepancy follow-up

Refs #4, #5, #103, #197 and integration #467. This is a read-only analysis
of the previously qualified original CATG output cohort and a retained CMD
6.44 report, not a fresh native run, a historical-event reconstruction,
new native observation, new tolerance, or acceptance of a native defect.

## Flow-magnitude bands

The [original engineering receipt](2026-12-06-original-catg-engineering.md)
compared 43 effective original-CATG triplets and 143 output series with
9,383 ordinates, using qualified Python-CMD as the secondary reference.
Re-read the frozen private comparison receipt at
[the existing pinned evidence revision](https://github.com/Chain-Frost/runoff-routing-investigations/tree/d421ce9f3eecbf5e308650e3625a9c1f361c904f/evidence/issue197-original-catg-engineering-20261206).
Bin by the reference series **peak**, not each individual ordinate.
No zero peaks occur in this population; it has no series peaking below
10 m³/s. Maxima in different metric columns need not occur at the same site.

| CMD peak band (m³/s) | Series | Exceptional-network series | Max abs peak difference (m³/s) | Max abs peak difference (%) | Max abs ordinate difference (m³/s) | Max ordinate / own CMD peak (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0–1 | 0 | 0 | — | — | — | — |
| 1–10 | 0 | 0 | — | — | — | — |
| 10–100 | 3 | 0 | 0.02258 | 0.07388 | 0.10843 | 0.35472 |
| 100–1,000 | 84 | 33 | 1.78472 | 0.21240 | 1.78472 | 0.21240 |
| 1,000–10,000 | 45 | 6 | 50.54352 | 0.51888 | 50.54352 | 0.51888 |
| 10,000+ | 11 | 11 | 50.94739 | 0.48563 | 104.80150 | 0.54151 |

Bands are lower-inclusive, upper-exclusive. Across all 143 series,
141 peak differences are within 0.5%, all within 1%. Outside the
exceptional network's 50 sites, all 93 peak differences are within
0.07734% and 0.28239 m³/s (17 exceptional-network peaks exceed 0.1%).
The small-flow gaps should not be represented as measured agreement;
the separate [matched performance controls](2026-12-26-eng05-matched-performance.md)
do include approximately 7 and 22 m³/s peaks.

## Exceptional original: confirm against retained native printed Q

The earlier [GE 6.49 qualification](2026-12-06-issue197-ge649-gauges.md)
has 155 natural reaches, 78 sources, 50 prints and two dummy gauges.
Join the frozen engineering receipt to the retained native report and its
two-row qualification at the same private revision as above. The original
CATG SHA-256 is identical. The controlled qualification's 50 ordered
physical print IDs, elapsed clock, and all 1,050 unrounded Python-CMD
ordinates equal the frozen engineering receipt's secondary reference
exactly. The qualification's ordered raw native Q tokens also equal the
retained report table. The native raw clock begins one increment later
than physical elapsed time; the qualification establishes the same physical
sample order, not equivalence of raw time-token conventions. The controlled
inputs were authored for this original geometry, not recovered historical
event settings.

Using each original decimal token's half-print-unit budget, all 1,050
Python-CMD ordinates fall within the retained native print interval
(max absolute discrepancy 0.04981 m³/s). Direct engineering comparison
to the same printed tokens gives:

| Metric | Result |
| --- | ---: |
| Sites / samples | 50 / 1,050 |
| Engineering ordinates outside native print intervals | 704 |
| Max absolute Q difference | 104.76410 m³/s |
| Max ordinate / corresponding native printed peak | 0.54132% |
| Max RMS / corresponding native printed peak | 0.28110% |
| Largest absolute peak difference | +50.90345 m³/s at 10,491 m³/s |
| Largest percentage peak difference | +0.51892% (+50.54731 m³/s at 9,740.88 m³/s) |
| First-peak index offsets | 0 at all sites |
| Max absolute physical trapezoid volume difference | 758,599.17 m³ |
| Max absolute physical trapezoid volume percentage | 0.63629% |

Printed-Q integrals use the verified 0.5 h physical step and trapezoids,
not native inclusive reported volumes. Finite native printing introduces
uncertainty in the direct volume integral. No hidden native storage,
inflow or internal state was inferred from the report. The disagreement
is real at the printed-output level, not solely a secondary-proxy artefact.

The largest absolute ordinate difference occurs at the first dummy gauge;
its peak difference is +0.07325% despite the larger shape difference. The
largest relative peak difference is at the terminal second dummy gauge.
Consequently peak-only tests fail to represent shape differences. Absolute
differences at these flow magnitudes may matter to a specific downstream
hydraulic design; no universal materiality threshold is imposed.

## Cause, limitations and next gate

The existing [ordinary-reach controlled attribution](2026-12-26-engineering-ordinary-reach-attribution.md)
demonstrated material residual contributions beyond external operand
rounding on a different synthetic control. It did not establish the cause
for this original network. The retained original qualification preserves
interstation distances, coefficients, source/reach membership, output
grids and frozen authored CATG/STM/PAR hashes, but the exact authored
storm/parameter bytes and paired complete accepted per-reach/source
states were not found in these retained receipts. Do not substitute a
nearby historical saved PAR, reconstruct missing operands from rounded
report settings, or infer a native error from a difference in Q.

For a later authorised offline replay, recover the exact frozen authored
CATG/STM/PAR triplet from the cited private evidence custody and verify
each hash against the recorded two-active-ISA plan. Keep all source
bytes, derived settings and per-reach histories private. Reproduce all
50 CMD-proxy and engineering series, isolate effective source forcing,
ISA geometry and routing factors before comparing accepted per-reach
root/floor terms in computational order, and audit physical source/flux/
storage continuity. Report the first causal divergence and material
absolute/full-grid effects. If the bytes cannot be recovered, preserve
the unmatched status rather than creating a substitute observation.
No native executable is required for that offline replay. Fresh native
execution and timing remain paused under #451. The evidence-gated warning
policy remains appropriate; this result does not establish a validated
native algorithm defect or a scientifically preferable replacement.
