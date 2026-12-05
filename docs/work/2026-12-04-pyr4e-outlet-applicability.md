# PYR4-E special-storage outlet applicability

The 4 December 2026 Windows capture establishes RORB_CMD 6.44 applicability for
one fixed code-16 storage using discharge flag 3, one free spillway, tabulated
elevation–storage and zero initial drawdown. PyRORB execution for both flag 3
and flag 2 remains unsupported at baseline
`b177503c9be5e41467aafdc8d0696222d8ccadda`. See the
[CMD feature matrix](../CMD_FEATURE_MATRIX.md) and the owning
[weir #339](https://github.com/Chain-Frost/pyrorb/issues/339) and
[pipe #338](https://github.com/Chain-Frost/pyrorb/issues/338) issues under
[#115](https://github.com/Chain-Frost/pyrorb/issues/115).

## Documented source contract

[R1](../SOURCES.md) §§2.4.3–2.4.5 and Table 5-2 describe fixed existing
storages separately from interactive basin design. An existing flag-3 storage
specifies initial drawdown, an ordered count and list of crest-elevation /
effective-length pairs in metres, and a single supplied weir coefficient for
all spillways. Equation 2-10 uses the coefficient times effective length
times head above crest to the power 1.5. Each crest defines its own activation
threshold. A tabulated elevation–storage relation supplies ordered (m, m³)
pairs with strictly increasing elevation and nondecreasing storage on a common
vertical datum with the outlet elevations. A formula is also documented. Initial
water level with zero drawdown is at the cease-to-flow elevation. The manual
specifies generating an elevation–storage–discharge table and interpolating
linearly. It does not specify the generated elevation grid or cutoffs.

Flag 2 adds common entrance and bend loss coefficients followed by ordered
groups with length in metres, grade in percent, inlet invert in metres, pipe
count, and diameter in metres. Equations 2-11 and 2-12 switch inlet-control
relations above 0.8 diameters of head above invert. Equations 2-13 and 2-14
give outlet control from one diameter upward, taking the exit obvert as the
tailwater elevation and using fixed roughness. The documented capacity rule
includes capping inlet capacity below pipe full at the lowest outlet-control capacity where applicable, and the
persistence of outlet control at higher elevations once it takes over on the
rising rating relation. These details and the combined discharge and group
transitions require build-specific evidence. The installed `sckdes2.cat`
demonstrates an existing code-16 flag-2 record with a single pipe group and a
formula H–S relation. The sample is historical plain CAT, outside current
PyRORB graphical CATG admission, and it has no matched CMD 6.44 output in this
assessment. No flag-2 case was executed.

## Bounded flag-3 witness

The capture used the [existing reference tool](../../repo-scripts/rorb_reference.py)
on Windows with CPython 3.14.6, a 15-second timeout, and one native launch.
The report identifies version 6.44 (12 March 2019). The executable SHA-256 was
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The probe added one computational code-16 record before the original H2
terminal print. The staged CATG retains the H2 zero-record graphical preamble.
Its storage inputs were one 6 m spillway at elevation 100 m, coefficient 1.7,
zero initial drawdown, and H–S pairs (99 m, 0 m³), (100 m, 5,000 m³), and
(110 m, 55,000 m³). The unchanged public H2 storm applies a 0.30 h timestep
and 48 calculation increments. The generated settings and report agree on
lumped kc 3.7, m 0.8, initial loss 1.65 mm and continuing loss 0.70 mm/h.
The witness is a diagnostic derivative of the retained H2 wet case.

| Artifact | SHA-256 |
| --- | --- |
| Public H2 source CATG | `0c4c14c6500f87794adccbca93e34afddd3461e00b2c76971bd77fa91528fc59` |
| Authored staged CATG | `e77e8fa48b51886184755352841f14b0338478b0e2ad53979f23fcd0fa871821` |
| Unchanged public H2 STM | `81672f8f53082f1edc439b9d9f0e22daa65ddb2bc9451cd5f63b6727ee33c543` |
| Generated staged PAR | `2818c15a3ac281585635ffacd055abb4176c7ec6fd4fb70a9b8dd2f881674584` |
| Native report | `40d6a5446ca1b7a51b79770caadf599a74e1cf7471fb3b375187d86ed0c517b6` |
| Public H2 no-storage report | `3088c3f76d3ae9adba244b6a029419e5f31ac380189a8e6bfd35069d6436c710` |

The native report echoes the spillway and input H–S pairs and contains 49
complete rows for the code-16 outflow (Hyd001), code-16 inflow (Hyd002), and
code-7 outlet (Hyd003). The capture manifest retains its initial
`incomplete_output` disposition because the request declared only the terminal
column. The canonical reader parsed the complete table and legend from the
original capture. All 49 inflow Q values matched the no-storage reference at
identical native increment and time labels. All 49 storage outflows matched the
terminal Q values. This witnesses the inserted storage and report-local roles.
It provides no PyRORB parity result.

Printed inflow and outflow peaked at 8.9603 and 8.9042 m³/s respectively
on native row 9 (printed time 2.70 h, reported peak time 2.40 h). First
positive outflow was 0.0040 m³/s on row 3. Final inflow and outflow were
0.1359 and 0.1530 m³/s, so the recorded event includes recession and
ends with positive flow. Reported volumes were both 1.06E+05 m³.
Endpoint-trapezoidal volumes derived from printed Q were 105,740.154 and
105,470.640 m³, with a difference of 269.514 m³ over the recorded horizon.
Reported peak elevation and storage were 100.91 m and 9.57E+03 m³.

CMD did not print the generated rating table or interval water levels and
storage. For example, integrating the printed ordinates by the
endpoint-trapezoidal rule from crest storage gives a peak storage estimate of
9,506.246 m³. That estimate differs from the printed peak state and does
not identify the internal table, subdivision or continuity behavior. A
continuous weir equation evaluated against inferred state is consequently
insufficient for CMD equivalence. The raw local witness, including the
original manifest, remains in capture `flag3-weir_20261203T184955_8de851e39751`.
No native reference, manual or third-party example was added to the repository.

## Foundation and acceptance gates

Stack the first implementation on PYR4-D's
[flag-1 routing #337](https://github.com/Chain-Frost/pyrorb/issues/337) and
[H–S foundation #340](https://github.com/Chain-Frost/pyrorb/issues/340).
The integration needs a source-preserving storage/control identity, the shared
ordered H–S data and access to the shared bounded table router at zero
drawdown. Code 16 produces two ordered diagnostic outputs in the native
legend. Storage diagnostics need identities distinct from the ordinary code-7
terminal print. Keep the original exported clock and elapsed peak time distinct.

Flag 3 still requires independently evidenced generated rows or an
equivalent discriminator that establishes the table spacing/interpolation
and edge behavior. Use the existing comparator for the complete wet inflow,
outflow and terminal series and available peak/time/volume/state. Extend
scope to multiple crests, formula H–S, code 6 and drawdown only after their
evidence is available. For flag 2, the next slice is one spillway and one
pipe group after the flag-3 gate. Establish the inlet/outlet regime
transitions and generated rating on an authenticated matched case before
considering more groups. Outside the evidence-supported domain, the runtime
must reject the combination explicitly.
