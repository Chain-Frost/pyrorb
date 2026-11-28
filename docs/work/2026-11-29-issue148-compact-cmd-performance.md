# #148 — compact Monte Carlo reporting performance

Baseline: `08b0b36ea715dc4d6915d1073960bbfcca513d42`. The completed private intake is retained without change. Its end-to-end 215-event resume cost was about 1.30 s/event; the existing serial campaign is estimated to take about 12.5 days. That is a planning projection, not a solver profile.

## Narrow implementation

The compact ledger consumes event identities, statuses, physical print hydrographs, exact peak indices/time tokens and diagnostics for failures. It never consumes the verbose per-reach/per-step CMD report dictionary. The existing batch geometry and wheel attribution caches already avoid invariant repeated work.

Thread an internal detailed-CMD-report switch through the existing dispatcher, defaulting to the original detailed behavior. Only the compact MC run/resume and extension path disables that report construction. Both paths invoke the identical numerical kernel and preserve all physical print, horizon, identity and code-11 checks. Representative-event replay and ordinary explicit batches retain the full report. Keep the unchanged durable JSONL append/checksum/fsync and source/package fingerprint guards.

This is a targeted report-only optimisation candidate, not a new solver, numerical method, parallel runner or change to the scientific design. The actual private intake event profile is unavailable in the remote environment; no measured private speedup is asserted. An authored nonlinear two-print 200-hour control records full/compact timing without a timing assertion; regression tests compare complete outputs and fault rejection, and check that actual MC skips target reporting while replay retains it.

Validation: local clone DNS failure; no full local checkout or private intake execution in this change. Hosted existing quality/review gates required. Use a small number of retained intake events in an isolated noninferential benchmark on the local host after integration if necessary to establish practical throughput. No repeat intake, new draws, modified seed/weight/protocol, native execution, publication or automatic adoption of a new installed runtime. Retain prior receipts; rebind a new runtime for future stages explicitly. Do not close #148 on software merge.

## Measured exact-rounding hotspot and implementation

The source-matched public precision and power modules were recovered through the
authenticated Git interface despite the local clone failure. Git blob identities
were independently checked in the Linux CPython 3.13.5 environment:
precision `6bb3662cf11030911f1c8582b7916aa6097d8e3c`, power
`9c8078375f7a235440f4f55c3cedb60bde67ca20`. A fixed authored 1,000-input
cold-cache power-helper profile took .997 s under cProfile; 35,000 calls to
nearest_binary accounted for .820 s cumulative (inclusive). This measures the
helper on public authored operands, not the private intake or a routing profile.

Replace only the exact-rational rounding internals with integer shifts and a
single quotient/remainder. The two bit lengths provide a floor-log candidate,
corrected by exact comparison against the corresponding power of two.
Scaling the numerator or denominator by the required power of two gives the
same ratio as division by the old Fraction step. The integer quotient and
twice-remainder comparison implement the same nearest-even choice; reconstruct
the same signed Fraction by a shift. No conversion to float, transcendental
substitution, rounding-rule, precision, or power polynomial change.

Local candidate precision blob `5ef00deaa153f2ef08b8ab94395d9422ec496bff`.
55,005 exact comparisons against the old implementation (signed ties and
adjacent rational values, powers of two, wide magnitude, precisions 1/2/24/53/80,
10,000 deterministic arbitrary ratios); all matched. Separately 5,000 authored
stored binary32 bases spanning powers of two from -50 to +50, split equally
between stored m=.8 and inverse m=1.25, fixed RNG seed 148, both caches cleared
before each trial; all output binary32 bytes identical. Three interleaved
timings: original 1.291/1.239/1.347 s; candidate .402/.390/.386 s.
Median 1.291 -> .390 s, **3.31x helper speedup**. Not a demonstrated end-to-end
speedup. The seven focused regression tests in test_cmd_precision_rounding
passed locally against the exact candidate module (only import path adjusted);
full repository tests still require hosted CI. First hosted run 46173940789
passed repository checks/Ruff lint, stopped at two formatter changes; apply
the reported formatting exactly in this batch. No private study draws or new
numerical acceptance claim.
