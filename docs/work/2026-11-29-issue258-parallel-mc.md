# #258 — B: ordered parallel Monte Carlo execution

Base: `dcfd6942eefa8071220d67714df06ed5980f49e8`. Scope: existing explicit MC request/ledger execution; no sampler, physical study, numerical method, or release changes.

## Inspection and changes

The previous executor validated the request, parsed it again to check fixed parameters, parsed two separate event streams during dispatch, and opened and synchronised the ledger for each event. The ordinary event iterator prepared geometry and attributed the package once per iterator, so repeatedly constructing it for small tasks would repeat those operations. The new context is shared by serial cohorts and persistent spawn workers; it retains the same event resolver, invariant geometry cache, selected CMD dispatcher, output validation, and exact per-event effective-model SHA-256. Parent validation still verifies sources, allocation, identities and fixed parameters before writing. Dispatch now consumes a single bounded effective-event stream, returning compact scalar rows rather than transferring hydrographs. Exact model and event digests remain required for the existing schema-3 ledger and replay. There is no new production runner.

## Usage

```sh
python -m runoff_routing.monte_carlo_execution run project.json effective.jsonl ledger.jsonl --workers 4 --chunk-size 64 --checkpoint-batch-size 256 --timings
```

The API takes the same options as keyword arguments (`workers`, `chunk_size`, `checkpoint_batch_size`, `recover_partial_tail`, optional `MCRunTimings`). The default is one process; Windows uses explicit spawn when workers > 1. Python scripts launching parallel execution must use a normal `if __name__ == "__main__":` guard. Workers receive one validated project snapshot and caller Decimal context, verify their implementation/wheel identities, and cache invariant geometry. A worker owns no output file and draws no randomness. At most two cohorts per worker are in flight; output is consumed in original order. The existing pure Python CMD backend has no nested thread teams; Agent A's compiled implementation must keep each worker's kernel single-threaded.

A single parent writes the same schema-3 checksum chain, now with a persistent append stream, one flush/fsync per configured checkpoint batch, and a final flush. The header is synchronised separately. A crash can leave valid complete rows beyond the last fsync or an incomplete final row: ordinary resume accepts only a verified complete prefix, retaining the existing strict default. If explicitly requested with `--resume --recover-partial-tail`, verify all complete rows and discard only an unterminated bounded final row before resuming. Never repair a corrupted complete row, a different header, an oversized tail or a changed request. Do not run two writers against the same ledger. Restart recomputes only missing events; a clean completed run should have identical bytes across worker counts, chunk sizes, and checkpoint batch sizes. Existing ledger attribution is unchanged; an older code revision still requires its exact runtime. Preserve original study ledgers; do not migrate or repair them without separate authorization.

`--timings` reports request/model validation and resume-prefix verification, execution wall time including startup and dispatch, summed worker preparation (resolve/validate/model SHA), routing and compact peak extraction times, checkpoint sealing/writing/fsync wall time, and final request/ledger verification and aggregation wall time. Worker sums overlap across processes and are not additive to wall time. Frequency calculation uses the existing frequency command; time it separately for end-to-end acceptance. Final summary verifies and counts ledger rows in a single decoded pass. The separate plan-extension path retains its existing per-row sync behaviour.

## Validation and limitations

Focused tests exercise exact serial/parallel ledger bytes, different chunk and batch sizes, failure records, representative replay, interrupted tail recovery, invalid arguments and rejection of a corrupted complete row. No test or throughput measurement has yet been executed for this candidate at authoring time. Ordinary PR CI and Windows spawn/installed-wheel validation are required; no heavy benchmark CI expansion. Measure a public authored representative 17-reach/201-ordinate workload (positive and zero flows) and existing permitted retained effective controls, recording startup, stage timings, frequency aggregation, memory and output bytes. B's pure-Python measurements are not compiled CMD acceptance. C owns A/B integration and actual target-host 800,000-event <= 600 s acceptance; do not launch the larger physical study or repeat the completed intake. A/B interface proposed on #258: existing prepared CMD model / dispatcher, exact attribution, single-threaded worker kernel and normal replay.

No independent review or merge authorization yet.
