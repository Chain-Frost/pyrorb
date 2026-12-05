# Area-free channel routing (#351)

PYR4-J candidate, stacked on the coordinator-composed PYR4-F head
`680d6462db43796495e25662246b87f47d8656e9` (PR #360). This is a distinct development slice, not combined-release acceptance.

## Source and method

The [PYR4-I applicability receipt](https://github.com/Chain-Frost/pyrorb/blob/660be0b4d7b32d082820c1d0e8a87bd9d86f1b96/docs/work/2026-12-04-pyr4-i-specialised-routing.md)
records the original CMD 6.44 channel witness and hashes. R1 section 2.2.2
Equation 2-4 supplies length-based relative delay in place of area-normalised
distance. The retained area-free grammar has a GE 002 computational vector
ending at code 0, a three-field DESIGN grid, and prescribed hydrograph
records, without rainfall or subarea arrays. The original channel-specific
CATG/report are not in the transferred storage bundle; public tests use
independently authored analogous input, not copied restricted evidence.
Exact original channel-source replay is pending access to its already
retained bytes. No new native execution was performed or requested.

The candidate uses one concentrated flag-0 code-9 inlet, an upstream code-7
print, one positive natural code-5 reach, and a terminal code-7 print.
The inlet starts at elapsed increment zero with zero discharge. Only the
reference CMD backend with linear m=1, zero losses and dt <= 2 kc L is
supported. The existing linear reach recurrence and storage state are
reused. No synthetic rainfall subarea, artificial storm or additional
solver is introduced. The empty rainfall arrays and absent mean source
distance distinguish this profile from catchment routing. Edited CATG,
nonlinear area-free routing, other controls, special storage and other
engine profiles are unqualified.

The existing published native receipt describes a 4 km reach, kc=0.5,
m=1, one-hour grid and 49 ordinates. Its peak is 8.2560 m3/s at elapsed
hour 3. The test independently computes the complete recurrence
Q[n] = 0.6 Q[n-1] + 0.2 (I[n-1] + I[n]), compares the full grid, peak,
physical volume, storage and continuity, preserves byte/JSON/STM
round trips, and checks refusals. This is a synthetic analytical
regression, not a fresh native observation or qualification of the
original 49-point native trace. Original raw native clocks remain in
the PYR4-I receipt and have not been rewritten.

## Validation and remaining work

Candidate source and isolated-wheel quality, exact original witness
replay, and independent review are pending. Do not change the
authoritative CMD matrix until the coordinator composes the supported
slice. Reservoir-only routing remains a separate #351 dependency on
qualified #336/#337/#340 storage methods. No new dry controls, new
native runs, or public redistribution of restricted evidence.
