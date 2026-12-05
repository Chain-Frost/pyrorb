# PYR5 nonlinear elevation-storage reporting

Two wet, supplied-inflow CMD 6.44 cases use the same power-law
elevation-storage relation S = 3780(H − 65)^2.3, with S in m³ and H in
metres. One uses nonlinear parametric S–Q and the other a tabulated
discharge rating. The executable SHA-256 is
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The test fixture binds the complete raw report hashes, printed outflow
series and native peak storage and elevation.

The original native peak H/S tokens were 67.85 m and 4.21E+04 m³ for
the parametric case and 67.26 m and 2.46E+04 m³ for the tabulated
case. Source and compiled routing match all 98 four-decimal Q
ordinates per backend and both native peak H/S tokens. The code
reports the computed complete H series by inverting the supplied
positive formula against the existing routed volumes. Native reports
provide the peak scalars only. The sample-level elevation trace and
continuity cannot be accepted from those peak summaries.

The scope is positive power-law H–S reporting with zero drawdown
under code 16. PYR4 #374 separately qualifies elevation-table
reporting and a drawdown combination. Formula H–S combined with a
negative initial storage state and formula-generated outlet grids
remain outside this comparison.
