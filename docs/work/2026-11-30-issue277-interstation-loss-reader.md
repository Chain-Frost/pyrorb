# Canonical interstation loss-table correction (#277 / #251)

## Scope

Built on reconciled #251 `e4d6c2a19911fedaa817c2f43c35ed1f435bfb58`.
The reviewed isolated lowercase-footer correction and its tests are preserved.
This adds only the CMD 6.44 IL/CL interstation grammar authenticated on the
RT348 custody host. The earlier [diagnostic archive replay](https://github.com/Chain-Frost/ryan-tools/issues/348#issuecomment-7279667525)
is retained; it is not relabelled as acceptance.

The supported heading is `Loss parameters     Initial loss (mm)   Cont. loss (mm/h)`,
followed by `Interstation area above:`, named area rows with two space-separated
numeric fields, an explicit `Catchment outlet` row, and a blank-line boundary.
Multiple spaces delimit columns; single spaces may occur inside area labels.
The canonical `interstation_losses` section retains each printed area in source
order, IL, CL, units, loss-model identity, numeric/area source tokens, row line,
and both heading lines. The original lines retain exact spacing and headings.
It does not place area-specific values into the catchment-wide `parameters`
section or infer a common pair. Existing single-pair IL/CL and IL/ROC contracts
are unchanged. Unobserved table headings/models are not admitted as this grammar.

Malformed, nonfinite, missing or extra fields, ambiguous repeated area identities,
repeated tables, missing outlet rows and missing/unsupported boundaries invalidate
the report. Case variants of the same area are treated as ambiguous while printed
identity is preserved. No invalid-document fallback, engine change, native run,
reference-byte edit, threshold relaxation or new dependency is introduced.

The consumer inventory found the Monte Carlo presentation reader selecting the
existing `parameters` section as descriptive settings; it does not treat the new
section as one effective event-wide pair. Generic canonical section consumers
retain the new rows. No downstream adapter is changed here.

## Verification and delivery

Public synthetic tests use artificial area names and loss values, preserving
grammar only. Tests cover valid rows and provenance/units, single-pair formats,
malformed/missing/extra/nonfinite values, duplicate labels, truncation, unsupported
headings and boundaries, and unsigned-table scope. Existing footer, full-report,
hydrograph and site safeguards remain in the reader suite.

Development host: Windows 11, Python 3.14.5. Focused strict Pyright passed for the
changed parser and contract tests. Local Ruff execution is blocked before launch
by Windows policy (WinError 5); the unchanged hosted quality workflow supplies
the final pinned Ruff lint/format and whole-project strict Pyright gates.
The initial whole-project local Pyright attempt reported 158 existing pytest
`approx` typing diagnostics outside the edited files; no policy was weakened.
Public fixture checkout is pinned to `4535ff86ea978666b990748d72d927695be2158c`.
Full-index preflight reported 44 registered cases verified and 254 indexed files authenticated.

## RT-D custody acceptance and heading validation follow-up

The concurrent implementation commits `dae1280` and `a5fb5b7` were incorporated without overwriting
their changes. A narrow follow-up validates the interstation heading before the generic unsupported-loss
check: wrong units cannot downgrade a malformed table to a warning-only partial report. Its negative tests
now require invalid status and error severity. The typed section contract documents separate area losses.

On **RT345-CUSTODY-PC**, the corrected candidate wheel SHA-256 is
`8cc9bb0e561a355e0ef0558be7afedf40ac4a495a417223591b90dab688bcb67`.
Every installed product file matched its wheel and every wheel product file matched source. The import
origin was asserted under an external target using `-I -B`. Source and isolated-wheel reader checks,
including pinned public 6.45/6.52 controls, each passed **210 tests with one Windows symlink-privilege skip**.
The complete existing 50-case fresh CMD source/wheel reports are exactly equal, including individual Q,
scalar, status and identity fields: **50 printed-Q passes, 48 scalar passes, two undefined zero-flow peak
times**. Fresh-probe code identity:
`package-code-v1-sha256:5242e4c83516a43fa008048cb8c5f55317fd17aec683d8f510e845f8cf1737ec`.

The original custody receipt matched its closeout pin; all five staged/original file pairs matched their
manifest hashes and sizes. A private local record binds the actual computer name, workstation designation,
archive, original project root and receipt locations. The corrected wheel reads the full report as
**partial, not invalid**, retaining both distinct loss rows, original values/tokens, units and provenance.
Rainfall/raw-section warnings remain. All **2,023 Q ordinates / 289 increments/times**, exact table tokens,
other summary sections/tokens and explicit calculated/observed mapping match the completed diagnostic receipt.
RMSE **95.1206399347255**, MSE **9047.936141591696**, NSE **-20.074156571084288**; calculated peak
**467.856 at 5.75 h**, observed **101.09 at 11.5 h**. Current comparison plots are byte-identical under
Matplotlib 3.11.2, including comparison with the prior current-environment plot. Original archive bytes are
unchanged. **Zero native launches**, enforced by an audit hook. The historical three lanes were not repeated.

Initial broad local tests used relative `PYTHONPATH` and the existing workstation PyRomb, yielding
89 failures / 1,976 passes / 14 skips. This is not a passing quality gate; an absolute import path and the
repository-pinned PyRomb are used for the follow-up run. Final issue receipts record its result and hosted
quality/review disposition. No local Ruff or full Pyright success is inferred from focused checks.

The existing downstream calibration branch and producer integration remain coordinated with PY-A and
the ryan-tools coordinator under #346: bare `pyrorb`, no pin, legacy shim or fallback. Matched STM #349
retains separate rainfall/catchment/reference pairing and recession-horizon gates. No such acceptance is
claimed from this archive replay. No merge, release or new native run is authorised.

Final commit, source/installed-wheel reader tests, complete 50-case comparison,
wheel SHA-256/code fingerprint, final hosted CI and review disposition are recorded
in [#277](https://github.com/Chain-Frost/pyrorb/issues/277) and
[#251](https://github.com/Chain-Frost/pyrorb/pull/251). The final corrected-wheel
custody replay must admit the full report as non-invalid, retain correct separate
loss records, and preserve all 2,023 Q ordinates, 289 clocks/increments, scores,
source/summary tokens and current comparison plots with unchanged originals and
zero native launches. Its sanitized receipt belongs in
[ryan-tools #348](https://github.com/Chain-Frost/ryan-tools/issues/348), linked from
[#346](https://github.com/Chain-Frost/ryan-tools/issues/346).

This is bounded reader software and archive acceptance, not full-report numerical
or physical-model qualification. Remaining raw sections stay explicit. Actual
published-wheel downstream adoption is separate. No merge or publication is
authorised by this work record.
