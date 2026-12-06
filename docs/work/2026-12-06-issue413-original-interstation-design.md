# Original supplied DESIGN with three observed interstation gauges

6 December 2026. [Saved-project issue #413](https://github.com/Chain-Frost/pyrorb/issues/413)
and [combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430).

The 784-record RORBwin mode-2 profile binds the supplied CATG and STM and
three ordered pairs of routing and IL/CL records. The original CATG has
three code-7.1 gauges and a pending branch at the middle gauge. The supplied
direct-depth STM provides the rainfall and all three observed hydrographs.
Only the first three routing and IL/CL pairs enter the calculation. The
retained Monte Carlo marker, resource paths, numeric tables and fixed-width
inactive `NaN` records remain in the staged PAR. The existing interstation
membership, local geometry and routing kernels keep each area's parameters
and preserve the six output series in their original calculated/observed
order. The supplied event profile does not execute a Monte Carlo assessment.

Three original locators with complete inputs now import, reopen and run
through `python-cmd`. All 828 ordinates in the 18 RORBwin 6.52 hydrographs
match at native printed precision. The native clock, peak index, printed
peak, printed peak time and inclusive reported volume also agree at all 18
series. The physical trapezoidal volumes agree within the rounding interval
of the printed series. The largest absolute discharge difference is below
0.0005 m³/s.

Across the complete inventory, the candidate projects typed effective
settings for 29/174 saved PAR locators. Seven run with matching native
results, including the four [lumped supplied DESIGN cases](2026-12-06-issue413-original-supplied-design.md).
The remaining 22 of these 29 lack their referenced STM. The other 145 retain
explicit refusals. One successful native supplied-storm project still uses
an unsupported direct-depth FIT layout. Its observed series extends past
the calculation horizon and the effective FIT loss treatment needs to be
verified on that grid. Generated ARR ensemble and Monte Carlo workflows
remain open. Original input identities and case-level results are in private
evidence.

Source and the isolated Windows CPython 3.14.6 wheel agree on all 174 original
dispositions and on the seven calculated results. Wheel SHA-256
`cd7cb3c60b0832443a68e71324d951fa2720bedecf70b2d6202a3eba2d804829`.
Package code fingerprint
`b266cd0f61fe2b6e1e03ae934bd065d1711fd1baabd4b166f1374a9e0802ad7f`.
All 50 public CMD discharge cases pass at printed precision from both
runtimes. Their complete results agree with each other and retain the
preceding candidate's numerical output, including 48 scalar passes and two
incomplete zero-flow scalar cases.
