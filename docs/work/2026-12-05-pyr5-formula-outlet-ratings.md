# PYR5 formula outlet ratings and drawdown

The pinned CMD 6.44 executable (SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`)
generated free and combined outlet tables from a supplied power-law
elevation-storage relation. Static inspection found an upper-stage
search comparing trial release from the first spillway, with a first
pipe capacity contribution where applicable, against event inlet
peak after initial drawdown consumption. Rating generation uses the
working storage inlet after its drawdown adjustment. Delay it until the inlet is available and share it between the
reference and Numba paths. The first three spacing zones reuse the
existing rating loop. The native deep branch adds a fourth zone with
a spacing based on the remaining range. Formula storage uses a
stored head above the datum, the existing bounded power primitive
and a stored volume. Outlet release and interpolation use the existing
rating and storage kernels.

For elevation drawdown the inspected formula branch multiplies the
difference between powers at cease-to-flow and initial level by the
supplied coefficient. Native explicitly rejects an elevation below
the formula datum (retained 64.50 m versus datum 65.00 m, no grid).
Volume drawdown with the same formula is allowed. Calculated elevation
is absent in intervals where the signed storage falls outside the
formula domain. The signed state is still preserved. Peak storage and
water level use the applicable calculated state rather than any
reconstruction of a native trajectory.

The reference and Numba paths agree exactly on inlet, outlet,
storage and calculated elevations. All seven retained comparisons
match 343/343 printed outflow and 343/343 inlet ordinates. The five
formula and drawdown witnesses match rounded native peak storage and
elevation as well as the printed discharge and volume summaries.

The deep case originally missed two recession tokens at elapsed
4.50 and 6.00 h. An explicit native table of the 33 generated
knots reproduced both native 0.0049 m^3/s tokens and the rest of
the grid. Its original report SHA-256 is
`e36af9ad4d4cfe5a86b505e45a726e061a86e3667055d30deafe740b2263239a`.
Translating all volumes so the first knot is zero, with discharge
knots and inflow fixed, changes those two native tokens to 0.0046
and 0.0000. The zero-offset native report SHA-256 is
`ce7e064242ed4be3373ec6cd6c9ee0785dfe1f3aaace8896d048b2a3502e2a35`.
The storage-specific target floor and iteration-limit fallback
resolve both differences. The native print tolerance remains
0.00005 m^3/s.

| Witness | Max / RMS Q error (m^3/s) | Max / RMS (% of native peak) | Peak delta (m^3/s, %) | Trapezoid delta (m^3, %) | Elapsed first peak (h) |
| --- | ---: | ---: | ---: | ---: | ---: |
| formula-weir | 4.738705e-05 / 2.002699e-05 | 0.000534722 / 0.000225987 | -1.38397e-05, -0.000156169 | +0.287271, +0.000383115 | 2.00 |
| formula-combined | 4.55779e-05 / 2.736741e-05 | 9.49021e-05 / 5.69843e-05 | +6.97021e-06, +1.45134e-05 | -0.319641, -8.5699e-05 | 2.50 |
| formula-volume-drawdown | 4.986401e-05 / 2.946682e-05 | 0.00138553 / 0.000818773 | +3.25047e-05, +0.000903183 | -0.260785, -0.000411063 | 3.00 |
| formula-elevation-drawdown | 4.821798e-05 / 2.433126e-05 | 0.000562453 / 0.000283819 | +1.11267e-05, +0.000129791 | +0.525195, +0.000805116 | 2.50 |
| formula-deep-grid | 4.841919e-05 / 1.583815e-05 | 0.000100874 / 0.0000329964 | -5.43213e-07, -1.1317e-06 | -0.036057, -0.00000961279 | 2.50 |
| deep-explicit-table-discriminator | 4.841919e-05 / 1.583815e-05 | 0.000100874 / 0.0000329964 | -5.43213e-07, -1.1317e-06 | -0.036057, -0.00000961279 | 2.50 |
| deep-zero-offset-table-discriminator | 4.841919e-05 / 1.666714e-05 | 0.000100874 / 0.0000347235 | -5.43213e-07, -1.1317e-06 | -0.181971, -0.0000485146 | 2.50 |

The fixture records the original report hashes and native scalar
and hydrograph tokens. The audit of internal calculated substeps
is in [the continuity work record](2026-12-05-pyr5-nonlinear-storage-continuity.md).

