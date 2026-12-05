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

The reference and Numba paths agree exactly on the inlet, outlet,
storage and calculated elevations in all five cases. The first four
match 196/196 printed outflows and the deep case matches 47/49.
Every printed inlet matches. All five match native reported peak
discharge, first-peak time, inclusive volume and rounded peak storage
and elevation. The retained deep discrepancy is on the recession
at elapsed 4.50 h and 6.00 h. Native prints 0.0049 m^3/s at both
points. Python emits 0.00455643 and zero respectively. The largest
absolute difference, 0.0049 m^3/s, is about 0.0102% of native peak.
The signed trapezoidal volume difference is -9.546 m^3 versus the
existing 4.32 m^3 print rounding envelope. Deep-grid equivalence
remains open. A further wet discriminator supplied the 33 generated
knots as an explicit native tabulated rating. CMD reproduced the entire
generated-outlet report grid, including both recession tokens. Both
Python backends retained the same two differences with the explicit
table. This isolates the remaining mismatch to rating use or routing
rather than the generated knot values for this witness. Original
explicit-table report SHA-256
`e36af9ad4d4cfe5a86b505e45a726e061a86e3667055d30deafe740b2263239a`.

| Witness | Max / RMS Q error (m^3/s) | Max / RMS (% of native peak) | Peak delta (m^3/s, %) | Trapezoid delta (m^3, %) | Elapsed first peak (h) |
| --- | ---: | ---: | ---: | ---: | ---: |
| formula-weir | 4.738705e-05 / 2.002699e-05 | 0.000534722 / 0.000225987 | -1.38397e-05, -0.000156169 | +0.287271, +0.000383115 | 2.00 |
| formula-combined | 4.55779e-05 / 2.736741e-05 | 9.49021e-05 / 5.69843e-05 | +6.97021e-06, +1.45134e-05 | -0.319641, -8.5699e-05 | 2.50 |
| formula-volume-drawdown | 4.986401e-05 / 2.946682e-05 | 0.00138553 / 0.000818773 | +3.25047e-05, +0.000903183 | -0.260785, -0.000411063 | 3.00 |
| formula-elevation-drawdown | 4.821798e-05 / 2.433126e-05 | 0.000562453 / 0.000283819 | +1.11267e-05, +0.000129791 | +0.525195, +0.000805116 | 2.50 |
| formula-deep-grid | 0.0049 / 0.0007018875 | 0.0102084 / 0.00146228 | -5.43213e-07, -1.1317e-06 | -9.545715, -0.00254488 | 2.50 |

The fixture records the original report hashes and native scalar
and hydrograph tokens. The audit of internal calculated substeps
is in [the continuity work record](2026-12-05-pyr5-nonlinear-storage-continuity.md).

