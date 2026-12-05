# PYR4-F concentrated prescribed channel inflow and outflow

[Issue #343](https://github.com/Chain-Frost/pyrorb/issues/343) is the flag 0 slice of
[issue #116](https://github.com/Chain-Frost/pyrorb/issues/116). The source baseline is
`b177503c9be5e41467aafdc8d0696222d8ccadda`. The reference is RORB CMD 6.44
(12 March 2019), executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The original January 2010 Version 6 manual (R1 in [the source register](../SOURCES.md)), §§2.1.2–2.1.3,
3.3.1, 3.3.5, 4.2 and table 5-2 groups 5 and 9, supplied the hypotheses for CMD discrimination.

The characterised RORB_GE 002 control vector carries `9|19,0,0,type,0,-99`. Type 1 adds and type
0 removes discharge. The prescribed series are bound in control order from single-burst DESIGN STM.
Each inclusive start/finish pair belongs to one named series in m³/s on the physical zero-based
calculation grid. The series is zero outside the stated interval. The first ordinate, including nonzero
initial inflow, is retained at its physical time. A downstream reach starts in equilibrium with its
initial inflow. Withdrawal is limited by available discharge at each ordinate. Code 19 produces the
downstream and actual-transfer series in that order. Code 9 applies the same flow operation silently.

Five authored wet discriminators used one pervious source, two positive natural reaches,
`kc=1`, `m=0.8`, zero IL/CL and 17 samples on a 0.25 h timestep. The test projection preserves the
exact supplied input bytes, source and report hashes, native site order, complete printed table
and reported peak, peak time and inclusive-volume tokens. It covers inflow, ordinary and excess
withdrawal, a nonzero time-zero input and the code-9 diagnostic suppression. For excess demand at
physical 0.75 h, native CMD limited 200 m³/s to 3.9703 m³/s with zero remaining flow at the node.
All 221 ordinates match within their printed half units, with matching first-peak indices and
physical trapezoidal volumes within printed-rounding bounds. The reported time of the first sample
is one increment ahead of the physical time used by the peak scalar. Inclusive reported volume is
checked separately. [Matched fixture](../../tests/fixtures/cmd-channel-io-prescribed.json).

The slice executes with the `python-cmd` reference backend, retaining typed JSON and unchanged
original bytes. Edited STM output is checked by reparsing. Edited CATG rendering, compiled and
independent Python execution, and native adapter code-19 report binding each require separate
support. The five local observations are a component receipt for review under
[the single feature matrix](../CMD_FEATURE_MATRIX.md). They do not change the 50-case routine cohort.
