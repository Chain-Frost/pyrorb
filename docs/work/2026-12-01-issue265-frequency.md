# #265 — PERF-C frequency and report optimisation

## Baseline and scope

Common frozen source: `8afedb6dabc3a87675e9570ea1261e08780cb7d0` (merged #284).
Topic parent: PERF-D integration `56f94c31b26b92af8d7b38f842a4a734ac46d1e7` (#290).
Baseline frequency/bridge Git blobs: `2459177b9b4357ee3c734f20136814a6ad7b4fbc` /
`f89a8c030ad1b5d57312031bf04534fe927421e1`. Candidate blobs:
`8d5034202c82a033586277e6dc6cdf5432e10261` /
`8c89bbafb96838f7769a616cd4e95c438263f7d8`.
The existing exact index, one verified read, compact peak projection, sequential
site lifetimes, schema and dependencies are retained. #258 stays closed.
See [PERF-D's baseline](2026-12-01-issue265-performance.md).

## Changes and reasoning

Profiling the complete population identified repeated representative searches,
strict-exceedance and interval-audit scans as material. For multiple targets,
resolve through the existing arbitrary-precision integer index, deduplicate
attained peaks, and sweep descending thresholds in sorted observations. Bisect
locates ties; the minimum original sample/event identity within the attained
tie is retained. Advance interval counts only through the newly included
strict suffix. Preserve original stratum order, exact rational audit masses
and original ordered individual binary64 math.fsum terms for the displayed
known and boundary probabilities. Reusing rounded group sums or rounded
count-times-weight would change the last bit in an explicit regression case.
Return targets in caller order including duplicates. Retain the scalar
diagnostics path for incomplete or single-target requests and fall back for
unsorted directly constructed curves. No fixed-width integer or approximate
quantile implementation. No observations-by-strata or peaks-by-strata matrix;
per-target audits have the existing target-by-stratum output size; temporary
slices remain bounded by observations. No persistent duplicate observation
columns. Population-invariant DKW work was small and remains unchanged.

The CSV group writer reads the three typed scalar attributes directly instead
of recursively copying every group via asdict. This does not change the
verified reader or its exhaustion, output paths, no-clobber or cleanup
semantics. No parallel population/site workers introduced.

## Executed isolated measurements

Linux x86-64 VM, CPython 3.13.5, Intel Xeon Platinum 8573C, five logical
CPUs visible, 5.8 GiB RAM visible, single-process frequency-only. Exact
baseline and candidate frequency sources were materialised and Git blob
identities checked. This is an authored projected-peak control, not a
compatible retained request/ledger or an end-to-end workload.

One population/site, 100,000 observations, 50 strata of 2,000 each,
84,569 distinct peak groups, 12 requested AEPs (11 distinct), three
alternating fresh processes per version and completeness regime. Reproduce
the raw sequence with random.Random(265), h=i%50 and Q=0.0 when i%20==0
(otherwise float(rng.randrange(400000))), i from 0 to 99999. Sample/event/input
IDs are s/e/i followed by i; stratum IDs are h followed by h. Complete mass
0.02 per stratum; incomplete mass 0.0098 per stratum plus 0.51 other tail.
All observations valid. Targets in order: 0.99, 0.9, 0.5, 0.2, 0.1, 0.05,
0.02, 0.01, 0.002, 0.001, 0.0002, 0.01. Time PeakRecord creation, curve
construction, estimate_many, group CSV to StringIO and JSON serialization of
all estimate dataclasses with allow_nan=False. Measure exact index separately
by constructing then discarding it; exclude that extra diagnostic timing
from the total (estimate_many includes its own index). Peak RSS is the
process high-water mark, includes Python and input generation; not a
precise allocation measurement.

Median seconds (three trials each):

| Stage | Complete base | Complete candidate | Incomplete base | Incomplete candidate |
|---|---:|---:|---:|---:|
| PeakRecord projection | 0.4963 | 0.4558 | 0.5477 | 0.4727 |
| Curve construction | 0.4652 | 0.4435 | 0.5631 | 0.5831 |
| Extra index diagnostic (excluded) | 0.0936 | 0.0892 | 0.1114 | 0.1002 |
| estimate_many (includes index) | 0.9162 | 0.1596 | 0.0692 | 0.0764 |
| Group output and estimate serialization | 0.3463 | 0.2410 | 0.3407 | 0.2404 |
| Total (median of measured totals) | 2.2511 | 1.3010 | 1.5793 | 1.3465 |
| Peak RSS (MiB) | 171.06 | 171.04 | 170.65 | 170.67 |

Complete totals: base 2.4770/2.0271/2.2511 s; candidate
1.2525/1.3315/1.3010 s. Incomplete totals: base 1.6223/1.2126/1.5793 s;
candidate 1.3465/1.1890/1.5797 s. Complete median total reduction 42.2%,
estimate_many reduction 82.6%. Incomplete timings overlap; do not infer
a robust improvement in its estimator, which has no complete diagnostics.
RSS effectively unchanged at this scale. Projection/build/index unchanged
apart from timing variation. No extrapolation to production throughput.

All six runs per regime produced identical SHA-256 of concatenated group
CSV and serialized estimator JSON (complete
`105b04b745c486a5ce1c176f15bcdbb95f2144ff5c0bf360f27fdaab4033ef58`;
incomplete
`5f486162ce0d25c2c35a1a14aa3a86654f3c89052fc3a15f6073c2ea555c1557`).

Four new focused tests passed in isolated source imports (4 passed);
bridge dependencies were stubbed, not a full checkout. Controls include
adjacent exact AEP boundaries, coprime allocations and common denominator
above 2**64, individual display rounding, tied/zero peaks, repeated targets,
permuted observations, interval tie order and incomplete populations.
The bridge control has two populations/two physical sites, mixed statuses,
absent and unallocated mass. Candidate batch/scalar reports matched directly;
separate baseline-v-candidate execution of both real adapter sources and
estimators with the same mocked header/project/reader also matched all three
files byte for byte (43,712 JSON, 713 CSV, 2,844 text bytes).
Late reader exception, output cleanup, existing output protection and
conditional fixed-preburst refusal exercised with mocked reader dependencies.

## Outstanding qualification

Direct repository HTTPS clone/archive access failed DNS in this environment;
authenticated GitHub reads and writes work. The frozen compatible request and
ledger and target Windows host are not present. Do not substitute this
authored control or historical #258 timing for the required verified
frequency-only replay. PERF-D owns the frozen artefacts and shared reader
integration. On that host, compare the exact original and candidate estimator
results and JSON/CSV/text reports with identical inputs/settings. Verify
actual reader exhaustion and integrity failure/cleanup; profile parse and
verification, projection, build, index, diagnostics and output, total and
peak process memory, separately complete and incomplete populations and
multiple sites/targets/strata, with repeatability. No rerouting or rebinding
ledger provenance. Run the full focused repository tests and coordinated
bridge/integration tests, Ruff, strict Pyright and source/installed checks
under D's combined qualification. Neither full repository validation, actual
ledger profiling, target-host acceptance nor independent review was executed
here. No merge or publication. No scientific acceptance claimed.
