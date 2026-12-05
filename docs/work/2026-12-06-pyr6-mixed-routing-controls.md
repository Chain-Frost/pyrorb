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
| A2 | Same donor; replace the shift with consecutive code-18 records `18,2,-99` and `18,-4,-99`. | Ordered, noncommutative finite-horizon operations; the second shift creates a wet initial ordinate in the downstream unlined reach. |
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

## Windows CMD 6.44 qualification

The four original authored cases completed serially on Windows 10 build 19045
with one launch each, a 30-second timeout per case, and zero retries.
The executable matched the pinned SHA-256 above. Post-run input hashes
matched the pre-launch freeze, SHA-256
`d3295bde3472b7a699587511630b8c97850dea01dea11369e3f9d74721b603e5`.
Both backends were exactly equal for preparation, ordered reach inflows,
Q/S, physical prints, and storage, translation and transfer diagnostics.
A1, A2, A3 and B1 matched 170, 204, 170 and 126 original printed ordinates,
respectively. All 38 series passed their first-peak index, native and
elapsed clocks, printed peak and inclusive volume intervals, and the
trapezoidal volume bound implied by the printed Q. The backward donor
remains a regression and was not relaunched.

| Case | CATG SHA-256 | Original report SHA-256 |
| --- | --- | --- |
| A1 | `959420d278ddace341dc4e2428356fd1812b4fc146135721a28fe13ecb851ca5` | `b1a435efa6a1efa7dfd675b09558a6adb54c04be4209dbec9afb3b51d457420f` |
| A2 | `ef02f23093eb53d66b050c36d9f867333be2eafb24a80414f05be4d403c79093` | `1de5a5217d46102ec02d026a7b73863617b3ea60b601d360618685037cc03225` |
| A3 | `50d9b884453544912ded06d27bc9619a5179a2bb7ff81207dfc8308ad5079c35` | `0b05776d51fffc42f6e7ea97ec997da111f5ff5976d404dcfc13dfb0ee79f339` |
| B1 | `ccc395bb6adb97589aba53d3cb288b32680a03073e559eb09603ff7534bfa5f8` | `9bd32fc454989ba8af59d096fb0520a2415cc6b1122a18ab753d86f5a7e78ca7` |

A1–A3 share PAR
`291ef4a7ec0f31ab8284526dc67d0219b727aca5722bf90d85fc4bc6ee3d0191`
and STM `17e7582c1e8b7075b5c7e8b66d6e7d120293326ecc26bb7a1e76ebbdb0a32882`.
B1 uses PAR `0396c0d4023c6dbae364e2e8e7749d0f12655713be344bdc8d3188007762e62e`
and STM `b4cc6d9e31c6f92986935159ab9307e4892dd57fed2439306acb2ca78352fa66`.

| Witness and physical site | First peak index (zero-based) | Peak: elapsed / native table (h) | Max / RMS Q error (m³/s) | Max / RMS (% native peak) | Signed peak delta (m³/s, %) | Signed trapezoid delta (m³, %) | Native inclusive token (m³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1–A3 Before shift | 6 | 1.50 / 1.75 | 0.00004749 / 0.00002048 | 0.0010635 / 0.0004587 | +0.00001010, +0.0002261 | +0.07819, +0.0002320 | 3.42E+04 |
| A1 Outlet | 8 | 2.00 / 2.25 | 0.00004816 / 0.00002651 | 0.0011075 / 0.0006096 | −0.00002904, −0.0006678 | −0.11598, −0.0003844 | 3.11E+04 |
| A2 Outlet | 4 | 1.00 / 1.25 | 0.00004768 / 0.00002835 | 0.0010965 / 0.0006520 | −0.00001283, −0.0002950 | −0.12432, −0.0003887 | 3.20E+04 |
| A3 Outlet | 16 | 4.00 / 4.25 | 0.00003889 / 0.00001993 | 0.0008943 / 0.0004584 | −0.00002236, −0.0005143 | −0.01998, −0.0001172 | 1.90E+04 |
| B1 Dummy Gauge | 4 | 2.00 / 2.50 | 0.00004944 / 0.00003327 | 0.00008593 / 0.00005783 | +0.00004293, +0.00007462 | +0.27328, +0.00008055 | 3.39E+05 |
| B1 Outlet | 6 | 3.00 / 3.50 | 0.00004292 / 0.00002959 | 0.00012323 / 0.00008495 | +0.00003535, +0.00010148 | +0.13663, +0.00002335 | 5.90E+05 |

The A-series downstream reach is **unlined** (CATG type 2, 0.18% slope),
as confirmed by the CMD reach table. The earlier description called it
lined. A2 starts that reach at native printed Q of 0.1079 m³/s and
predicted equilibrium storage of 94.2543 m³. The native printed
trapezoidal changes for the +2 tap, its subsequent −4 reversal and the
+10 tap are −2,569.140, +768.555 and −14,841.765 m³ respectively.
The calculated fixed-storage grid changes from 0 to 3,673.689 m³
with +0.00055 m³ endpoint flux residual. B1's prescribed flow contributes
1,800 and 3,600 m³ across reaches 2 and 3 on the respective sides of 7.2.
The B1 Python normal-reach endpoint residuals are −29.779, +227.813,
−313.039 and +80.569 m³. The printed matches do not establish physical
closure or expose native internal storage and substep states.

The #396 extension admits the witnessed serial, pervious IL/CL relative-weight
DESIGN layout with one linear parametric fixed storage, a two-reach diagnostic
formula withdrawal, and an overlapping forward code-18 shift or a consecutive
forward then larger backward code-18 pair with full edge clearing at both
steps. A single forward shift also supports partial clearing within the
existing grid. Other storage/transfer families, shift orders and zero or
non-overlapping forward operands remain outside this extension. The existing
backward profile is retained. The #397 extension admits the witnessed
four-reach natural/unlined/natural/lined two-area supplied DESIGN layout,
with one positive-direction prescribed code-19 input after the first reach
spanning two reaches and crossing 7.2. Different distributed families or
layouts, observed/MC, and simultaneous storage or translation remain outside
that extension. The existing traversal, precision, and per-area preparation
are unchanged. PYR6-A retains integration and independent review.
