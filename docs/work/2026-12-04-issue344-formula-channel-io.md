# PYR4-F concentrated discharge-formula channel I/O

[Issue #344](https://github.com/Chain-Frost/pyrorb/issues/344) follows the
[prescribed hydrograph slice](2026-12-04-issue343-prescribed-channel-io.md).
The same pinned native CMD 6.44 executable accepted flag 1 for concentrated codes 9 and 19.
The CATG record carries `9|19,1,0,type,0`, a physical location line, and
`a,b,c,d,-99`. STM carries rainfall only for this profile.

For the characterised domain, native applies `a+c*max(Q-b,0)**d` to the incoming
discharge at the node. The positive-exponent formula equals `a` at or below the threshold.
With `d=0` the probe observed `a+c` at zero as well as on the wet hydrograph. Inflow adds
the requested amount. Outflow is limited by available discharge and reported as actual
transfer. The four wet combinations of parameters exercise positive baseflow, fractional
powers, limiting withdrawal and zero exponent. All 204 printed ordinates, first-peak
indices and native peak, time and inclusive-volume scalars are checked by the matched tests.
[Matched fixture](../../tests/fixtures/cmd-channel-io-formula.json).

The bounded implementation requires nonnegative `a`, `c` and `d`. Diagnostic probes of
negative `a` or `c` produced signed transfers and anomalous limiting. A negative exponent
produced unprintable values at the threshold. Those profiles stay unsupported.
Distributed formula routing and diversion storage have separate owning issues.
