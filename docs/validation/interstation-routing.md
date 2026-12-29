# Interstation areas, gauge clocks and routing sensitivity

[CMD capabilities](../CMD_FEATURE_MATRIX.md) · [Comparison contract](../REGRESSION_DATASET.md)

## Gauges and independently parameterised areas

CMD 6.44 authored terminal-gauge DESIGN used 3 and 7 km² subareas
and storm depths 40 and 65 mm. The 42 observed/calculated Q samples
matched printed intervals, with peaks 12.00 and 34.93 m³/s at
physical 3.50 and 2.50 h respectively. Raw native peak-row clocks
are 4.00 and 3.00 h. The observed source is retained independently of
its horizon-clipped output. The report SHA-256 is
`09754d2d70f212576689f3dcb7cb5604a22de3d106321f02f676117465c09c9e`.
Separate recorded-pattern FIT and TEST probes reported an effective
25.83 mm/h CL and matching calculated/observed pairs. Those controls
are evidence of that native form. Subsequent [bounded supplied FIT
and TEST work](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-05-pyr5-observed-events.md) can be
evaluated independently.

Code 7.2 binds the next physical CATG record as the dummy gauge name,
reports its upstream calculated hydrograph and carries it into the next
area. The two-area linear witness uses vector `1,2,7.2,2,5,7` and two
ordered kc/m and IL/CL tuples. Both sites match all 42 Q and the peak,
physical time and inclusive volume intervals. The filed native run
also validates staged source values and native labels.

The nonlinear three-area serial/branched controls use kc 2/8/3,
m 0.8/0.9/1, IL 2/12/4 mm and CL 1/4/2 mm/h. Native local mean
distances are 3.75/10.00/9.00 km (serial) and 3.75/9.11/9.00 km
(branched). Both match all 126 Q, peak, elapsed first-peak and
inclusive volume scalars. Raw native time 0.50–10.50 h and elapsed
0–10 h are both retained. The original serial and branched report
SHA-256s are `35fcb68fc1c3b2b21a9da1f06b842538ef0eb5902e68565278d4c683ec0b2aff`
and `1c730efbde1fcf67ea17125062add12d0edca47673242f9fabf592ec84a88880`.

## Mixed controls, coefficient rounding and physical balance

The retained terminal-storage and concentrated prescribed-flow
cases match 210 Q across ten sites and diagnostics. An explicit-type
mixed reaches control initially matched 62/63, with first-gauge error
0.00005175 m³/s against a 0.00005 m³/s half-unit. Preserve that
historical adverse result. #389 corrected the separate stores for
whole-catchment relative length, local area scale and their product
with local kc. Local weighted areas and distances accumulate with
single-precision stores. A mathematically equivalent direct local
quotient changes the rounding sequence.

With that correction, mixed reach types match 63/63 and the independent
50× area, m=1 control improves from 60/63 to 63/63. At physical
2.50 h (native raw 3.00 h) the original candidate is 31.255847930908203
m³/s against 31.2558 m³/s. Reference and compiled calculations agree,
including physical volume and peak diagnostics. The separate compiled
accounting still measures +0.001607 m³ closure for terminal linear
storage, −225.375882 m³ for its mixed unlined-reach witness, and
+311.902249 m³ for the nonlinear natural reach. Printed matches and
balance remain separate results.

## Flow scale and timestep sensitivity

ENG2-F/G held two piecewise-linear source series and three nonlinear
reaches fixed, at scales spanning peaks near 1–12,000 m³/s. At the
common base clock, the compatible proxy showed closure from +11.350012
m³ (lowest scale) to −26,674.371956 m³ (highest), primarily from
accepted root residuals, with small junction rounding. Engineering
base-grid physical closure was between −1.69e−10 and +6.63e−6 m³.
Refining the same source volume and physical horizon 16× changed
selected peaks by +0.8313%, +2.4170%, −1.0946%, +3.5942% and −3.0172%.
A separate coarse pulse failed strict negative-target routing. Its
explicit floor variant accounted for +15,143.535801 m³ imbalance,
and strict refinement retained 14,625,000 m³ source volume with
5.18e−6 m³ closure.

The original M17 input receipt retains exact hashes but the read-only
historical inventory check did not recover the required source bytes.
The authored controls isolate numerical effects without resolving that
original discrepancy. General actual-gauge and cross-area branch,
distributed and generated workflow qualification remains open.
