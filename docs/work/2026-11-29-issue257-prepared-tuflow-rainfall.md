# Prepared gross TUFLOW BC data export (#257)

Base `dcfd6942eefa8071220d67714df06ed5980f49e8`. Downstream [PMP Toolkit #18](https://github.com/Chain-Frost/pmp-toolkit/issues/18) /
[PR #43](https://github.com/Chain-Frost/pmp-toolkit/pull/43). The existing
[#253](https://github.com/Chain-Frost/pyrorb/pull/253) report exporter has a native
2026.3 HPC metric STEPPED two-series control (450 s, first/last wet, dry interior).
[#249 work record](2026-11-28-issue249-tuflow-rainfall.md) is the original evidence.

The new public Python API `build_prepared_tuflow_rainfall` returns a
`PreparedRainfallBoundary` without requiring a RORB OUT document. It shares row
construction, CSV serialization and exclusive write with the report-derived
API. No changes to the canonical reader or routing engine. Gross only,
column-major Decimal mm values and a uniform integer-second clock from zero;
refuse nonuniform clocks rather than changing them. A necessary dry tail is
a boundary-only row; original edges and exact per-column totals remain in
the receipt. The 15-place absolute decimal-hour projection has a separate
one-microsecond binary64 guard and distinct-time check. No source-step or
report-total fabrication. No rainfall factor, loss model, model run, or
physical boundary mapping is inferred.

Focused synthetic tests are in the existing `tests/test_tuflow_rainfall.py`
so the existing source/installed-wheel quality workflow covers them without
CI changes. They compare an independent literal CSV and numeric rows to the
retained 450-second native control shape; a separate exact rational reader
checks the 300-second recurring-hour clock and dry-tail arithmetic. Other
controls refuse invalid clock/depth/column/kind/dimensions and check no-clobber
output. No new native run; source/wheel checks and independent review required.
Local authenticated checkout failed DNS; repository changes use the
authenticated GitHub API. Do not claim source or installed execution until
the exact-head hosted evidence is read.

Latest GitHub release v26.11.24.1 lacks the later APIs. No publication,
version change or downstream package pin authorized by this PR. Downstream
must qualify an exact compatible wheel and preserve event/area/provenance
in its own receipt. A native check is only warranted for a new convention
not covered by prior evidence. Nonuniform timing and other model variants
remain unsupported in this API.
