# Offline CATG edits against the existing-project cohort

Related to [#197](https://github.com/Chain-Frost/pyrorb/issues/197) and
[PyRomb #18](https://github.com/Chain-Frost/pyromb/issues/18).
The [API example](../RORB_GE_AUTHORING.md#editing-an-existing-catg)
requires the parsed original. The separate canonical writer is pinned to
[PyRomb #46](https://github.com/Chain-Frost/pyromb/pull/46) at
`704180abd4a4b10f746f413ad4b6f74db2f964d8`.

## Method and results

On Linux CPython 3.12, verify the archived object sizes and hashes for the
47 original CATG locators in the existing five-project audit. Use only
original bytes. Keep private files and per-project hashes outside public CI.

- The same 46 originals parsed. The expected [pipe-only refusal](2026-12-06-original-catg-combined.md) remains.
- Passing the unmodified model with its source retained all 46 byte streams exactly.
- For each admitted input, start from the original for each of three edits.
  Add 0.001 km to the first reach, the last reach, then every positive-length
  reach together. Preserve zero lengths in the third case.
- All 138 outputs reparsed to the full intended model. Applying the inverse
  edit to the reparsed output recovered the original model. Output SHA-256
  values matched between source and installed wheels. Reverting a number
  can change its spelling, so inverse edits are checked for model equality.
- Source and installed packages each passed 455 focused tests. One
  Windows command-discovery test was skipped on Linux.

## Limits

Without the source, model-only export and reparse succeeded for 2 of 46
admitted inputs. First refusals were intermediate-only output (14),
fractional gauges (11), missing explicit drawings (9), loss of derived
subarea names (9) and a zero-length ordered route (1). The source-backed
path preserves these records in place. It cannot reconstruct a lost drawing
from model JSON. It refuses topology, subarea, gauge and control edits.

These checks cover text and model fidelity. They establish no new native
editor, solver, routing or numerical qualification. The existing native
package restrictions are unchanged.
