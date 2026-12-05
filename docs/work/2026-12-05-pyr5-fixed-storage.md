# PYR5 fixed-storage qualification

This follow-up to [#362](https://github.com/Chain-Frost/pyrorb/pull/362) covers #336,
#337, #338, #339, #340 and the retained #351 reservoir pair. The starting
storage source is `4cd84748e4bca5f5b8dacadb49fdd8ed247a4db5`.

## New prescribed-inflow witnesses

Twelve independently authored, wet GE 002 cases ran locally on Windows with
RORB CMD 6.44 (12 March 2019), SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The effective PAR uses one ISA/burst, lumped kc 0.5, m 1, IL/CL 0/0 and
verbosity 3. The native raw clock is 0.50?24.50 h at increments 1?49 and
the physical elapsed clock is 0?24 h. The test fixture retains authored
CATG/STM inputs, the native report hashes, complete outflow tokens, first
peak positions and native inlet/outlet summaries. The inlet matches the
prescribed values and the terminal tap repeats the storage outflow. Both
backends use the same source-binding and storage-rating preparation.

The initial 3 m?/s inflow is also the initial outlet discharge in both
flag-0 witnesses with no drawdown. For the linear case (ks=2 h), the resulting
initial state is 21,600 m?. The nonlinear case uses ms=0.8. Adaptive
reference and Numba routes carry the first inlet as discharge and use its
storage?discharge state. The rated table and free-weir witnesses also initialize outflow at the
nonzero inlet and invert their rating to obtain storage. The wet drawdown
witness first spends the inlet volume against the deficit, reporting zero
outflow and an initial sampled volume of ?4,600 m?. The short-ks witness
uses ks=0.1 h and dt=0.5 h and exercises the native nonnegative linear
recession rule outside the old dt ? 2ks boundary. Lower and interior repeated storage knots are admitted when discharge
increases strictly and the terminal volume interval has positive width. The repeated-volume witness crosses a 12,000 m?
knot at which the tabulated release spans 2?5 m?/s.

The Version 6 manual's special-storage form documents 100 separate
spillways and 100 separate pipe outlets. The installed CMD produced
complete wet output for six and 100 ordered outlets, both spillway-only
and combined. The parser and numerical adapter now use that documented
bound. The witnesses keep distinct crest and invert elevations and the
shared rating generation. No new outlet equations are introduced.

All twelve outlet traces match 49/49 on each backend. The first-peak elapsed
times and the native inclusive-volume report tokens match. Differences
below are Python minus printed CMD. The absolute peak and volume errors
are the magnitudes of the signed values shown. Grid continuity is
trapezoidal inlet minus outlet volume minus the change in modelled storage.
For adaptive cases that diagnostic uses hourly or half-hourly output
samples and does not measure internal substep continuity.

| Case | Max / RMS Q error (m?/s) | Max / RMS (% of native peak) | Peak difference (m?/s, %) | Physical volume difference (m?, %) | Grid continuity (m?) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wet first, linear | 4.68e-5 / 2.57e-5 | 0.000831 / 0.000457 | +8.10e-6, +0.000144 | ?0.895, ?0.000966 | +0.000652 |
| Wet first, nonlinear | 4.78e-5 / 2.43e-5 | 0.000716 / 0.000363 | +2.69e-5, +0.000402 | +0.433, +0.000490 | +19.1 |
| Repeated interior knot | 4.91e-5 / 3.15e-5 | 0.000675 / 0.000432 | ?4.75e-5, ?0.000652 | ?0.604, ?0.000889 | +539 |
| Six spillways | 4.81e-5 / 2.65e-5 | 0.000495 / 0.000273 | ?8.72e-6, ?0.000090 | +0.197, +0.000286 | ?472 |
| Six spillways and pipe groups | 5.00e-5 / 2.95e-5 | 0.000104 / 0.000062 | ?4.62e-6, ?0.000010 | +0.090, +0.000024 | ?3,523 |
| 100 spillways | 4.73e-5 / 2.69e-5 | 0.000486 / 0.000277 | ?3.44e-5, ?0.000353 | ?0.307, ?0.000445 | ?525 |
| 100 spillways and pipe groups | 4.87e-5 / 2.75e-5 | 0.000101 / 0.000057 | ?4.69e-5, ?0.000098 | ?0.201, ?0.000053 | ?1,542 |
| Short linear ks | 4.89e-5 / 1.30e-5 | 0.000491 / 0.000130 | ?4.89e-5, ?0.000491 | ?0.152, ?0.000221 | ?705 |
| Wet first, rating table | 4.66e-5 / 2.08e-5 | 0.000647 / 0.000289 | ?1.37e-5, ?0.000190 | +0.328, +0.000395 | +64.2 |
| Wet first, free weir | 4.80e-5 / 1.61e-5 | 0.000499 / 0.000167 | ?1.92e-5, ?0.000200 | ?0.123, ?0.000167 | ?222 |
| Wet first, drawdown | 4.95e-5 / 3.02e-5 | 0.001065 / 0.000648 | +4.08e-5, +0.000878 | ?0.631, ?0.000989 | +2,700 |
| Repeated lower storage knot | 4.48e-5 / 7.10e-6 | 0.001409 / 0.000224 | +1.34e-5, +0.000422 | +0.111, +0.000392 | +556 |

The adverse upper-repeat case entered routing and gave a fatal table range
error at 2.73 m?/s. The flat-release flag-1 case failed data checks because
discharge values must increase. Original report hashes are
`2baea3025d0bffddd69f95db33f5f714042becc53bb2d3b55880955aba313f76`
and `dd8e182114c796dccbede647871a164f6afe58603331b7726c360622e1778b85`, respectively.

## Retained one-hour reservoir pair

The exact #362 head ran the original and later-pulse captures from private
custody commit `27b3623fd3f42f1929da898327432cff6e12a6c8`. All 54 hashes in
the custody index matched. The replay used the exact CATG, STM and native
reports, with a derivative PAR changing only the two input paths. The
manifest's original `captured_unverified` status is retained. The report
legend binds Hyd002 to the reservoir outlet and Hyd003 to its inlet. For
each backend, both cases match all 49 values in all four printed series.
The original case peaks at physical hour 3 and the later-pulse case at
hour 25. The raw CMD table clocks are one hour higher. Printed outlet
max/RMS errors were 4.95e-5/2.33e-5 m?/s and 4.99e-5/2.94e-5 m?/s.
Physical outlet volume differences were +0.761 and +0.254 m?. The matching
replay resolves the prior proposed-method discrepancy for these two
captured traces. It does not add a new native launch or change their
provenance classification.

Multi-storage networks and mixed routing are a separate follow-up
under #351 and #115. Repeated upper endpoints, additional rating and elevation combinations and
internal continuity qualification remain open.

## Local software verification of the initial seven cases

Windows 10 with CPython 3.14.6 ran Ruff, strict Pyright and the editable
source suite (2,899 passed, 22 platform or absent optional-fixture skips).
An external wheel installed under Python isolated mode passed 88 focused
tests, including both storage runtimes. Its SHA-256 is
`55bfb2b27fd2a80973b1f9c5740a1aa2c98a5202b9394d9b8be5c032244e0d8b`.
Source and wheel package-file fingerprints match
`49b3cb46de0b38d1586ff4692b0ef8955ba137436cf48327885b7e829efcc6f3`.
The full-index preflight verified 254 files and source/wheel returned
identical complete results for the 50 ordinary cases. There were 19,550
printed Q matches, 48 reporting passes and two undefined zero-flow peak
times. The wheel was built from the same source/test tree before this
receipt was appended.
