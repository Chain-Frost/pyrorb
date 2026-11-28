# #148 — compact Monte Carlo reporting performance

Baseline: `08b0b36ea715dc4d6915d1073960bbfcca513d42`. The completed private intake is retained without change. Its end-to-end 215-event resume cost was about 1.30 s/event; the existing serial campaign is estimated to take about 12.5 days. That is a planning projection, not a solver profile.

## Narrow implementation

The compact ledger consumes event identities, statuses, physical print hydrographs, exact peak indices/time tokens and diagnostics for failures. It never consumes the verbose per-reach/per-step CMD report dictionary. The existing batch geometry and wheel attribution caches already avoid invariant repeated work.

Thread an internal detailed-CMD-report switch through the existing dispatcher, defaulting to the original detailed behavior. Only the compact MC run/resume and extension path disables that report construction. Both paths invoke the identical numerical kernel and preserve all physical print, horizon, identity and code-11 checks. Representative-event replay and ordinary explicit batches retain the full report. Keep the unchanged durable JSONL append/checksum/fsync and source/package fingerprint guards.

This is a targeted report-only optimisation candidate, not a new solver, numerical method, parallel runner or change to the scientific design. The actual private intake event profile is unavailable in the remote environment; no measured private speedup is asserted. An authored nonlinear two-print 200-hour control records full/compact timing without a timing assertion; regression tests compare complete outputs and fault rejection, and check that actual MC skips target reporting while replay retains it.

Validation: local clone DNS failure; no full local checkout or private intake execution in this change. Hosted existing quality/review gates required. Use a small number of retained intake events in an isolated noninferential benchmark on the local host after integration if necessary to establish practical throughput. No repeat intake, new draws, modified seed/weight/protocol, native execution, publication or automatic adoption of a new installed runtime. Retain prior receipts; rebind a new runtime for future stages explicitly. Do not close #148 on software merge.
