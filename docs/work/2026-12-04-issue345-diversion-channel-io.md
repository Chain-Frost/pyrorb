# PYR4-F stored hydrograph reuse and diversion

[Issue #345](https://github.com/Chain-Frost/pyrorb/issues/345) uses the pinned CMD
6.44 executable identified in the [flag 0 receipt](2026-12-04-issue343-prescribed-channel-io.md).
A concentrated I/O definition may carry a nonzero storage ID. Flag 2 consumes
a previously defined ID via `9|19,2,0,type,id,-99`. It inherits the source name and
full clock from that stored hydrograph. No additional STM hydrograph is consumed.
Unresolved and duplicate storage IDs are rejected.

For outflow type 0 the actual withdrawal is stored and the main hydrograph continues.
For type -1 the main hydrograph is stored and the effluent continues. Code 19 reports
main downstream and effluent transfer in the same order in both cases. The recovered
branch starts without a rainfall source member. The first branch retains the original
member, including after the later rejoin. This gives (d_{av}) of 1.85 km for main-first
and 2.55 km for effluent-first in the two matched wet discriminators.

The fixtures print the two physical branches and the terminal outlet, and include code-19
diagnostics at both the split and the recovery. All 238 printed ordinates and the reported
peak, time and inclusive-volume values match the candidate tests. The tests verify the
split and rejoin balances at every calculation ordinate before subsequent storage routing.
[Matched fixture](../../tests/fixtures/cmd-channel-io-diversion.json).

The current qualification is one identified split and one recovery, with the ordinary
storage/confluence stack used to rejoin the physically routed branches. The channel-only
rainfall-free input grammar remains with [#351](https://github.com/Chain-Frost/pyrorb/issues/351).
