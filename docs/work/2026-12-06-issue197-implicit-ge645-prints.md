# GE 6.45 implicit natural reaches with multiple prints

[Issue #197](https://github.com/Chain-Frost/pyrorb/issues/197), based on [#419](https://github.com/Chain-Frost/pyrorb/pull/419) at `b8fe3d95c430bd94d44f29ffb768033486aef188`.

One unchanged original GE 6.45 file uses mode 1, code 2, two named ordinary prints, repeated reach lengths and a zero-length natural code-5 copy before its terminal print. The importer now recognises that bounded profile when the original vector has explicit source/reach annotations. It checks directed connectivity, computational source order and original labels and lengths by reach ID. A zero-length reach is permitted only at the terminal under the existing typed control-order check.

The linear solver also permits gradual binary64 underflow of the live carry during recession. This path can outlast the emitted binary32 tail while the incoming flow has already gone to zero. Source representation checks, nonlinear arithmetic checks and finite binary32 state overflow checks remain in force. A wet-pulse regression checks that a second pulse restarts correctly after the carry has decayed.

One controlled wet native CMD 6.44 run accepted the unchanged original CATG with authored rainfall and explicit single-area parameters. The candidate matched **482/482** printed discharges at the two physically bound sites over 240 half-hour routing increments, the complete clocks, both reported peaks, first-peak times, native inclusive volumes and the physical trapezoidal-volume checks. Source and the isolated wheel match individually. Opt-in Numba and reference also agree on the compact outcome. Historical event inputs for this locator remain unauthenticated. [Private evidence](https://github.com/Chain-Frost/runoff-routing-investigations/tree/962365e4b70feaadb28657af9f70df311748ed7d/evidence/issue197-implicit-ge645-20261206).

Typed CATG admission becomes **36/47** on this stack. All 47 individual records agree between source and isolated wheel. Exactly one differs from #419. The 50-case public CMD outputs and all 19,550 ordinates agree. The full index verified 254 files. Source quality passed 2,972 tests with 96 skips on Windows 10 and CPython 3.14.6.

Verified code `5d3aa7fe39947f4a71af48c1457fa9b577a3728a`, tree `a7c1e41e388e615eab5916026b96f15cfa98b458`. Wheel SHA-256 `191e7096dba4f89a38031a05167673512ac157c262a6ed44c60952a9c563ea1f`. Package code SHA-256 `430ba39a2e41cd40123bc81ffe411b80d5185adccb80df897a390d904a24b653`. The other original-corpus work stays with its existing owners. The stacked count awaits coordinated integration.

## Unnamed terminal print follow-up

The second original GE 6.45 catchment has explicit natural reaches and unique graphical lengths. Its drawing selects the last two consecutive non-source nodes for ordinary printing, while the numerical vector supplies only a terminal code 7 with a blank physical location. The importer verifies the terminal in the existing directed traversal and preserves the drawing flags and blank computational label. A drawing selection does not add an output operation.

A controlled 120-hour wet CMD 6.44 test of the unchanged CATG emitted one unnamed hydrograph. Source and isolated wheel match all **241 ordinates**, the original clock, peak magnitude, first-peak time, inclusive volume and physical trapezoidal-volume interval. The prior code-2 original still matches all 482 printed ordinates and its native scalar checks at this revision. Both events use authored rainfall and parameters. [Private source and comparison evidence](https://github.com/Chain-Frost/runoff-routing-investigations/tree/203d2a4ed6bc524eee9c9bcd53f7c5bcd6740523/evidence/issue197-implicit-ge645-20261206/terminal-followup).

Typed admission is now **37/47** on the #419 stack, with all 47 individual source and installed reports matching. Only the two selected GE 6.45 originals differ from #419. All 50 public CMD reports and 19,550 Q values agree. Local quality passed 2,973 tests with 96 skips, and full-index preflight verified 254 files.

Verified code `9d1a120768fb2b5a93f32c4764f6ae1b59cf8208`, tree `dfdad636620de1aacfd5644e6a27ef4c24ef1ccf`. Wheel SHA-256 `a0843670e677cbdc19d59f967796de60a1dfc2c12c3bebfa909cdd4e5bf59671`. Package code SHA-256 `41cc775f5aa4717d67a89875a51c5f06f1aaf78e15b2b4ffdfadcf7f3ef527ec`.
