# Conditional complete-storm Monte Carlo

PY-H built on production release `f8cb603319ac63af88ae1dffb2a77a41cff20f96` and programme main
`cf4d8964fced221b6cdf277a983debe4928f16c2`. PY-A checked integration and cost.
PY-C independently reviewed the numerical treatment and authenticated original native evidence.
The [MC guide](../MONTE_CARLO_EXECUTION.md) includes the CLI, Python entry point and runnable configuration.

## Software scope

One plan duration, one explicitly selected ARR legacy table AEP cell and one declared profile
are supported for conditional sensitivity. Persisted draws still supply rainfall AEP, TP,
storm IL, weight and sample ID. Empirical scaling precedes preparation. Supplied ARR defaults
to the median complete storm. An exported cell depth stays fixed. A cell ratio multiplies
each draw's once-ARF-adjusted burst. Both routes put gross PB ahead of the burst and route
the entire sequence through the selected CMD-compatible backend with full sampled IL and project CL.
Both the reference and opt-in compiled execution paths retain their original kernels.

A dry profile bin advances the clock while storage continues routing. Zero PB introduces
zero prefix bins. Prepared gross rainfall is available through the existing TUFLOW writer.
TUFLOW computes its own losses. Explicit burst-only rejection refuses a whole invalid
request. An explicitly selected clamp retains the original trials and records the floor flag
and omitted depth per trial, plus affected count, fraction, total and maximum in the ledger.
The annual-frequency adapter refuses the fixed-cell policy. Source selection occurs during
preparation. Replay checks the referenced bytes, request, population, model and engine identity.

## Independent numerical controls

On a half-hour grid with CL 2 mm/h, gross rainfall of 7, 0, 1.2 and 10.8 mm gave the
following rainfall excess in the four successive bins under the existing CMD full-bin convention.

| Sampled storm IL (mm) | PB bin | Dry gap | Burst bin 1 | Burst bin 2 |
| ---: | ---: | ---: | ---: | ---: |
| 9 | 0 | 0 | 0 | 9 |
| 7 | 0 | 0 | 0.2 | 9.8 |
| 3 | 3 | 0 | 0.2 | 9.8 |

At IL 3 mm, outlet flow persisted through the dry gap. Gross export covered 0 to 7,200 s
in 1,800 s steps. Both backends produced identical full Q and physical clocks through
the routing tail for all three events. Serial and spawn execution gave byte-identical
reference ledgers. Changed request order and backend each refused checkpoint reuse.
The low-level gross exporter refuses a shifted origin. Mixed fixed cells and incomplete
clamp populations are refused. PY-C's final independent checks returned 55 passes and one
Windows directory-symlink privilege skip. A two-draw PB=0 control produced identical plan,
draw and effective-request bytes on base and candidate. Effective-request SHA-256 was
`8e9c201d628db4b1740b2426b0f7902a150e3ee46c1836dc108949f3766560cb`.
The frozen #148 study was neither executed nor modified.

## Native evidence and remaining gates

PY-C verified SHA-256 and size for all 23 R4b/R5 inventory members and 80 R6/R7 members.
RORBwin 6.52 executable SHA-256 was `0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
Installed release-note SHA-256 was `96b0624a8b554b7356a634be69978f6e01fa0301705227f0126e420eab45ccb1`.
R4b and R5 used 6.58 mm of PB, a 121.85 mm burst, IL 21 mm and CL 2 mm/h.
Each original showed 64.2410964 mm total excess and the retained one-bin output label offset.
R5's earlier Decimal comparison retains its 43/45 result at the original tolerance.
See the original [R4b](2026-11-14-s6-r2-r4-loss-preburst.md)
and [R5](2026-11-14-s6-r5-default-preburst.md) observations.

At 6 h and 74.9 km² the recorded Jordan prefix had 16 quarter-hour bins.
At 12 h the 74.9 and 75.0 km² Jordan prefixes each had ten half-hour bins.
At 75.1 km² the observed Inland GSAM prefix had 48 half-hour bins. R5 at 24 h and
100 km² had 21 hourly prefix bins. Coastal effective settings remain unresolved.
The documented ratio caps and >72 h cutoff do not specify a continuous sampled-AEP
law. No native default ordinates were inferred.
See the [duration and area boundary receipt](2026-11-14-s6-r6-r7-default-boundary.md).

Original individual MC summaries lack the full coincident sampled losses and effective
rainfall history. A new deterministic launch could not establish that missing native
MC state. No new native process was launched. Native stochastic equivalence, site/physical
qualification and annual flood-frequency acceptance remain open under #273/#8/#9/#148.
The [native effective-state receipt](2026-11-16-issue150-windows-native-receipt.md)
records the original observability limit.

## Cost and artifact checks

PY-A used 128 fixed saved draws, one warm-up and the median of five serial runs
on Windows 10 x64, CPython 3.14.6. Every event completed. The measurement includes
validation, routing and file I/O, using a 60-minute burst and a 120-minute dry tail.

| Configuration | Preparation (ms) | Execution (ms) |
| --- | ---: | ---: |
| Base PB=0 | 65.271 | 71.193 |
| Candidate PB=0 | 66.310 | 72.940 |
| Candidate with two additional 30-minute prefix bins | 75.203 | 90.011 |

The candidate PB=0 differences were +1.6% preparation and +2.5% execution on this
fixture. Adding the prefix cost 8.9 ms preparation and 17.1 ms execution relative to
candidate PB=0. These timings characterise this small run.

PY-C reviewed package-code-v1-sha256 `b8ef79eaa595df3140d28c0335cb9d55f2cbd44e30f6319a9e7554ab54fceaab`.
Local development wheel SHA-256 was `f5db228f0210a980d7aefa9f9164d65f656393e50be3fb722e2b034fc64855e1`.
Windows 10 x64, CPython 3.14.6, Numba 0.65.1. An isolated interpreter outside the checkout
verified the wheel's package bytes in its own site-packages. Installed affected-module checks
returned 16 passed and one Windows directory-symlink privilege skip. Both full-index
preflights verified 254 original files and 50 eligible cases.

The complete fresh source and installed-wheel 50-case individual Q, scalar, identity
and status reports were byte-identical. Local report SHA-256 (ASCII JSON, Windows
line ending) was `00368f4cd2b8f74701e4cc1fcd65a77d8bec6f2d4c129978420f11b452e943c9`.
The original zero-flow peak-time incompletes are preserved. Whole-repository Ruff
lint/format and strict Pyright passed. The full non-native/non-benchmark source
suite passed 2,043 tests with eight Windows-specific skips (five symlink privilege,
three POSIX-only checks) before the final export-origin guard and clamp control.
Final local and hosted checks are recorded against the exact revision on #273.
