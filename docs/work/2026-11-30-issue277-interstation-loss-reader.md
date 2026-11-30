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
Full-index preflight authenticated all 50 cases and 254 indexed files.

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
