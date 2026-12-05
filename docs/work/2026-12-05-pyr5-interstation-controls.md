# PYR5 mixed interstation routing

The three-area nonlinear DESIGN witnesses from #378 were extended with
a terminal special storage and, separately, a concentrated prescribed
tributary. A third witness assigns unlined and lined ordinary reaches
to different parameter areas. The native runs preserve distinct
kc/m and loss tuples, the prescribed flow and the parameter-area source
membership. CMD 6.44 SHA-256 is
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The fixture retains the original report hashes and all site tokens.
The raw CMD clock is 0.50–10.50 h and elapsed time is 0–10 h.

The storage and concentrated flow cases match all 210 native ordinates
over ten independent physical and diagnostic series. For mixed reach
types, 62 of 63 printed ordinates match. The first gauge's largest
error is 0.00005175 m³/s against the 0.00005 m³/s print envelope,
about 0.000091% of that gauge's native peak. Candidate rounding-order
checks for global relative distance, the ISA factor and kc produced the
same stored coefficients and did not resolve the residual. The fixture
retains this adverse result and the engine labels its computation
`computed_unvalidated`. Exact native equivalence for mixed reach types
remains open. First-peak indices and physical-grid volume comparisons
meet the printed-grid check in all three witnesses.

The reach-type factor applies to local distance through the shared
ordinary geometry evaluator. Rainfall source distances are still
physical lengths, and a prescribed tributary supplies flow without
creating a rainfall source. The existing storage kernel supplies the
volume/state and code-16 taps. Compiled distributed ISA, lateral
channel flows and the native adapter for mixed interstation diagnostics
remain outside this slice.
