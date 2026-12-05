# PYR4-F distributed channel I/O, baseflow and transmission loss

[Issue #347](https://github.com/Chain-Frost/pyrorb/issues/347) uses the pinned CMD
6.44 executable identified in the [prescribed receipt](2026-12-04-issue343-prescribed-channel-io.md).
Replace the concentrated reach count 0 with a positive count or the -1
all-remaining sentinel. CMD caps a positive count at the remaining number of reaches
and normalises by their actual total length. The original count is retained in the
typed model. A declaration with no remaining reach is outside the supported domain.
Native CMD rejected overlapping ranges. Concentrated I/O can coexist with a lateral
declaration. A nonzero stored ID can identify a prior concentrated series for flag 2.
Distributed outflow does not select the effluent branch.

Weight each reach by its length divided by the total length of the ordered population,
then apply half that share at each end. Formula and table transfers are evaluated
against the discharge at the respective end. Outflow is limited by available discharge
at each operation. For code 19, emit the downstream flow and the sum of the actual
transfers at both ends, in encountered reach order. The maintained tests identify
each affected reach, including a second source branch visited between confluences.
The constant formula inflow exercises lateral baseflow. The formula and table
outflows exercise transmission loss through the same operations.
[Matched fixture](../../tests/fixtures/cmd-channel-io-distributed.json).

## Matched CMD observations across the stack

The tests compare complete wet hydrographs, native first-peak clocks and peak and
inclusive-volume tokens on their respective grids. The table gives the largest
absolute error within each slice. Ordinate percentages use the corresponding CMD peak.
Volume differences are for the physical trapezoidal integral, with inclusive native
volume checked separately.

| Scope | Cases / ordinates | Max Q error m³/s / % of CMD peak | RMS Q error m³/s / % of CMD peak | Peak error m³/s / % | Physical volume error m³ / % |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Prescribed, flag 0](2026-12-04-issue343-prescribed-channel-io.md) | 5 / 221 | 0.00004982 / 0.001254 | 0.00003046 / 0.000304 | 0.00004979 / 0.001254 | 0.07478 / 0.001002 |
| [Formula, flag 1](2026-12-04-issue344-formula-channel-io.md) | 4 / 204 | 0.00004993 / 0.011136 | 0.00003041 / 0.006092 | 0.00004930 / 0.006153 | 0.08270 / 0.003269 |
| [Table, flag 3](2026-12-04-issue346-table-channel-io.md) | 2 / 102 | 0.00004982 / 0.002994 | 0.00003076 / 0.001737 | 0.00004117 / 0.002517 | 0.10445 / 0.000351 |
| [Reuse, flag 2](2026-12-04-issue345-diversion-channel-io.md) | 2 / 238 | 0.00004953 / 0.001159 | 0.00003174 / 0.000589 | 0.00004389 / 0.000796 | 0.22400 / 0.000858 |
| Distributed, flags 0–3 | 8 / 714 | 0.00004948 / 0.007137 | 0.00003270 / 0.002218 | 0.00004934 / 0.007137 | 0.20690 / 0.004002 |

The routing-balance tests account for external additions and withdrawals, storage change,
the outgoing flux and internal branch transfers. The total channel balance agrees with
the sum of the existing reach solver residuals within 0.02 m³ in the matched
distributed and diversion examples. The greatest distributed whole-event residual
in these cases was about -539 m³ (0.82% of the 66,000 m³ rainfall-source volume) for the limited
prescribed withdrawal. The matched CMD output retains the legacy routing approximation.

The receipt covers the reference `python-cmd` backend, bounded RORB_GE 002 natural reaches
and explicit single-burst DESIGN. Other source dialects, compiled or independent Python
implementations, public native adapter code-19 binding and rainfall-free routing are
separate scope. Independent approval remains with PYR4-A through [#1](https://github.com/Chain-Frost/pyrorb/issues/1).
