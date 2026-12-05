# PYR4-F concentrated discharge-table channel I/O

[Issue #346](https://github.com/Chain-Frost/pyrorb/issues/346) uses the pinned CMD 6.44
build and the wet fixture geometry of [flag 0](2026-12-04-issue343-prescribed-channel-io.md).
The flag 3 CATG record carries `9|19,3,0,type,0`, a physical location, a pair
count and the Q–D pairs terminated by `-99`. Q and D are in m³/s. The first D is zero
and the Q values must increase strictly. CMD rejected a repeated Q even though the
historical manual describes a nondecreasing sequence.

For the tested profile, discharge below the first knot produces zero transfer. CMD
interpolates linearly within the table and terminates routing above its maximum.
The outflow example includes requested transfer greater than the incoming discharge.
CMD limits the actual transfer to available discharge. The high-slope probe completed
without a warning in the retained CMD report. Both wet references match all 102
printed ordinates, peaks, first-peak times and inclusive volumes. The tests also check
the table endpoint and repeated-knot and above-range cases.
[Matched fixture](../../tests/fixtures/cmd-channel-io-table.json).
