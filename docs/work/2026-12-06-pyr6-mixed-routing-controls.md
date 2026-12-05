# PYR6-C — mixed routing controls: prediction and qualification plan

Owning issues [#396](https://github.com/Chain-Frost/pyrorb/issues/396) and
[#397](https://github.com/Chain-Frost/pyrorb/issues/397). Coordinator
[#1](https://github.com/Chain-Frost/pyrorb/issues/1). Exact composed starting source
`4d8967736eb2d05e6121ed679ab0617f4796ab12`, tree `3266ce66b48eaea41291d1c66ef7bc35de319da3` (#400).
The initial work here is **software-only preparation**, not newly supported execution
or native qualification. No new native runs, reports, goldens or tolerance changes.

## Existing evidence and source boundary

- [#392](2026-12-05-pyr5-compiled-distributed-controls.md) retains 170 printed
  ordinates in the single backward-shift typed-reach storage witness. Reuse as a
  regression; do not launch it again. The source adapter still rejects forward
  or repeated shifts for that combination.
- [#342](2026-12-04-issue342-hydrograph-translation.md) defines the observed
  signed finite-horizon copy and partial-clearing semantics, including wet
  first-inflow equilibrium. Zero shift remains outside native qualification.
- [#389](2026-12-05-pyr5-isa-coefficient-rounding.md) defines the separately stored
  whole-catchment relative length, local ISA factor and coefficient. Do not
  replace these with a direct local-distance quotient.
- `RunModel._validate_interstation_profile` (module-level validation in
  `rorb_model.py`) currently refuses distributed channel flows in a code-7.2
  event. Both numerical implementations already share ordered lateral
  traversal, per-source loss preparation and per-reach exponents.
- The tests in `tests/test_cmd_compiled.py` construct internal synthetic
  predictions below these guards; they compare all calculated reach
  inflows/Q/S, local preparation and relevant ordered control results.
  They are not source-bound end-to-end native predictions or acceptance.
  The public production guards remain unchanged.

## Initial native cohort proposal: four wet cases, no repeat of the backward control

Use only the public authored donor inputs below. All generated sources are new
derivatives, not modified retained observations. Use UTF-8 LF bytes for each
new input (including final newline) and the existing file names `model.par`,
`model.catg`, `event.stm`. Before any launch freeze the exact resulting bytes,
input SHA-256s, settings, complete predicted grids, scalar values, identities,
acceptance criteria and executable identity in the existing private work/evidence
records. If the predictions fail to execute or the input layout is not valid,
record the stop; do not silently alter the cohort.

| ID | Exact source recipe | Discriminator |
| --- | --- | --- |
| A1 | Replace only `18,-2,-99` with `18,2,-99` in the authored `explicit-storage-formula-backward` record of `tests/fixtures/cmd-storage-mixed-controls.json`. Use its original STM and the PAR in `tests/test_cmd_storage_mixed_controls.py`. | One +2 shift; leading zeros, tail truncation, typed downstream reach starts dry. |
| A2 | Same donor; replace the shift with consecutive code-18 records `18,2,-99` and `18,-4,-99`. | Ordered, noncommutative finite-horizon operations; the second shift creates a wet initial ordinate in the downstream lined reach. |
| A3 | Same donor; replace the shift with `18,10,-99`. | 17-sample grid, 7 overlapping samples; predicted partial clearing rather than conventional full zero padding. |
| B1 | Derive the two-area `dummy-design` CATG/PAR/STM as in `test_pyr6_interstation_transfer_kernel_prediction`. Set routing rows to kc/m = 2/0.8 and 8/0.9, keep the 2/1 and 12/4 IL/CL rows and distinct 40/50/65 mm source depths. Convert to explicit reach grammar with natural 2 km, unlined 3 km (0.15%), natural 6 km and lined 4 km (0.2%). Immediately before reach 2 insert `19,0,2,1,0,-99`; append the prescribed STM segment `2,5,-99`, `External`, `0,2,1,0,-99` on separate lines. | One lateral prescribed inflow spans reach 2 upstream and reach 3 downstream of a genuine 7.2 partition. |

A1/A2/A3 retain the original fixed storage, distributed formula withdrawal,
17-sample 0.25 h output grid and reach types. For the before-shift vector q,
predict A1 = two zeros plus q without its last two samples; A2 = A1 without
its first four samples plus four zeros; A3 = seven zeros, q indices 7–9,
then q indices 0–6. Zero-based indices. A2's final initial ordinate is q[2].
Keep the first shift's discarded tail discarded even after the reverse shift.
For B1, source memberships by reach are (1), (1,2), (1,2,3), (1,2,3).
The two-area local source distances are 5, 3 and 10 km. Allocate prescribed
flow to reaches 2 and 3 by stored half-length fractions 3/18 and 6/18 on
each side of their routing operation; leave geometry and rainfall preparation
unchanged. The predicted upstream gauge follows reach 2's post-transfer flow,
and the downstream reach adds source 3 with its own losses before its half
transfer. Do not treat the lateral external input as rainfall source membership.
B1 alone tests the transfer boundary initially; no storage/translation there.

## Native execution and admission gate

Pin CMD 6.44 SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Use the existing authorised local Windows installation, one isolated scratch
directory per case, serial execution, no clobber and a 30-second per-launch
timeout. Initial limit four launches total, one per case; no automatic retry.
A failed, refused, missing or incomplete case retains that disposition.
Any further discriminator requires a new explicit prediction-first hypothesis
and finite allowance, not modification of this initial cohort. Preserve
original files, settings, report bytes, clocks, errors and private custody.

Compare all named native sites and code-18/19/16 taps by physical identity
and original print interval (not just peak). Check first peak, both clocks,
native inclusive reported volume separately from physical trapezoidal volume,
signed peak/volume differences, max/RMS Q errors normalised by native peak
(undefined when denominator is zero), and available storage/continuity.
The Python diagnostics are predictions, not observed native internal states.
Measure translation-induced horizon changes separately from storage/transfer
balance. Exact reference/Numba full preparation, reaches, storage, taps and
membership are required. Only widen the existing typed/adapter guards for
the actually evidenced profiles; preserve refusal for other signs/layouts,
zero, different transfer families, observed/MC or other unqualified profiles
as applicable. Do not introduce another engine or parallel routing implementation.

Coordinate any production routing/storage edit and shared matrix/index change
with PYR6-D/PYR6-A. Reuse the existing comparator, fixtures and evidence
register; no new native runner. Run focused source/isolated-wheel tests,
Ruff and strict Pyright; ordinary 50-case fresh source and installed-wheel
reports with identical full grids/scalars/statuses/identities (19,550 ordinates,
two retained incomplete zero-flow times), source identity and wheel hash.
The initial draft adds tests and this plan, not production admission. Native
launches and completed prediction capture still require the custody host.
