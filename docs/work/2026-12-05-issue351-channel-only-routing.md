# Area-free channel routing (#351)

PYR4-J candidate, stacked on the coordinator-composed PYR4-F head
`680d6462db43796495e25662246b87f47d8656e9` (PR #360). This is a distinct development slice, not combined-release acceptance.

## Source and method

The [PYR4-I applicability receipt](https://github.com/Chain-Frost/pyrorb/blob/660be0b4d7b32d082820c1d0e8a87bd9d86f1b96/docs/work/2026-12-04-pyr4-i-specialised-routing.md)
records the original CMD 6.44 channel witness and hashes. R1 section 2.2.2
Equation 2-4 supplies length-based relative delay in place of area-normalised
distance. The retained area-free grammar has a GE 002 computational vector
ending at code 0, a three-field DESIGN grid, and prescribed hydrograph
records, without rainfall or subarea arrays. The original channel-specific
CATG/report are not in the transferred storage bundle; public tests use
independently authored analogous input, not copied restricted evidence.
The original channel witness was subsequently replayed offline from the
retained bytes.

The candidate uses one concentrated flag-0 code-9 inlet, an upstream code-7
print, one positive natural code-5 reach, and a terminal code-7 print.
The inlet starts at elapsed increment zero with zero discharge. Only the
reference CMD backend with linear m=1, zero losses and dt <= 2 kc L is
supported. The existing linear reach recurrence and storage state are
reused. No synthetic rainfall subarea, artificial storm or additional
solver is introduced. The empty rainfall arrays and absent mean source
distance distinguish this profile from catchment routing. Edited CATG,
nonlinear area-free routing, other controls, special storage and other
engine profiles are unqualified.

The existing published native receipt describes a 4 km reach, kc=0.5,
m=1, one-hour grid and 49 ordinates. Its peak is 8.2560 m3/s at elapsed
hour 3. The test independently computes the complete recurrence
Q[n] = 0.6 Q[n-1] + 0.2 (I[n-1] + I[n]), compares the full grid, peak,
physical volume, storage and continuity, preserves byte/JSON/STM
round trips, and checks refusals. This is a synthetic analytical
regression, not a fresh native observation or qualification of the
original 49-point native trace. Original raw native clocks remain in
the PYR4-I receipt and have not been rewritten.

## Original channel witness acceptance

**5 December 2026 · Pass for the retained natural linear channel-only profile.** Tested
[PR #371](https://github.com/Chain-Frost/pyrorb/pull/371) source
`c58d89844813a975b36f35e430c71c718d9b8edf`, tree
`5b992860a03d5bca3e9307b86c7794282ebea0cd`, against integration dependency
`060ef39e22a81468b2575896dd376a5bc3eab06a`. The receipt changes documentation only.

The [PYR4-I capture inventory](https://github.com/Chain-Frost/pyrorb/blob/660be0b4d7b32d082820c1d0e8a87bd9d86f1b96/docs/work/2026-12-04-pyr4-i-specialised-routing.md#evidence-and-validation)
identifies the original RORB_CMD 6.44 report. The maintained manifest audit returned
zero discrepancies. The original CATG, STM and PAR survived byte-exact admission
and project staging. The typed run JSON, reloaded project JSON and DESIGN STM
round trips preserved the effective model. No source file was rewritten.

| Original file | Verified SHA-256 |
| --- | --- |
| CATG | `20e5e37b47914f124b2052ec22b1abe86e53d2a8a275db8f928b3d62de900d3a` |
| STM | `16fb4568147d9fbc07190f13c07e8b8b100c331bcaee4325ece8e274280dd3e4` |
| PAR | `e77b78c5c2d24bb24cc15c264471d00acefe753185041b63f1ec5649b11621a4` |
| Native report | `b010c844c690119728b5ffef79184aa7270457243e16cc83ec6966de037292fc` |

The original PAR supplied kc = 0.5, m = 1 and zero losses. No subareas,
pluviographs, rainfall records or rainfall-excess contributions were present.
The first control bound the concentrated prescribed input `Prescribed inlet`
at elapsed increments 0–4, with values 0, 8, 16, 8, 0 m³/s and zeros thereafter.
The canonical report legend and ordered CATG print controls bind
`Hyd001` to `print_1` (upstream) and `Hyd002` to `print_2` (downstream).
The natural 4 km reach gave the reported length-based relative delay 4.000.

### Discharge, clocks and volumes

The maintained `assess_printed_parity` comparator matched **49/49 inlet and
49/49 outlet samples** within half the native last printed digit (0.00005 m³/s).
The physical grid comprises hours 0–48. The archived native grid retains Inc
1–49 and Time tokens `1.00`–`49.00`. The downstream peak occurred at physical
hour 3, native Inc 4 / Time `4.00`, and independently matched the native summary
`3.00` h. The inlet peaks at hour 2. Both peak-time errors were 0 h.

Differences below are Python minus native. Percentage differences use the
corresponding native peak or native printed-grid trapezoidal volume. The two
ordinate error percentages use the corresponding native peak.

| Quantity | Inlet | Outlet |
| --- | ---: | ---: |
| Native grid peak (m³/s) | 16.0000 | 8.2560 |
| Python peak (m³/s) | 16.0000 | 8.255999565 |
| Peak difference (m³/s) | 0 | −4.34875 × 10⁻⁷ |
| Absolute peak error (m³/s) | 0 | 4.34875 × 10⁻⁷ |
| Peak difference (%) | 0 | −0.00000526739 |
| Native physical volume (m³) | 115,200.000000 | 115,200.000000 |
| Python physical volume (m³) | 115,200.000000 | 115,199.998831 |
| Physical volume difference (m³) | 0 | −0.001168942 |
| Absolute physical volume error (m³) | 0 | 0.001168942 |
| Physical volume difference (%) | 0 | −0.00000101471 |
| Maximum / RMS ordinate error (m³/s) | 0 / 0 | 0.0000488426 / 0.0000234036 |
| Maximum / RMS ordinate error (% of native peak) | 0 / 0 | 0.000591601 / 0.000283473 |

Both sites also passed the maintained reported-scalar comparison for peak,
elapsed peak time and inclusive sample-sum volume. The native reported volume
token is `1.15E+05` m³ for each site, with a coarser precision than the grid
integrals above.

### Storage and continuity

The event starts at zero flow and storage. With kc × relative delay = 2 h,
the linear storage law is S = 7,200 × Qout in SI units. The Python reach
stored a peak of 59,443.199219 m³ at hour 3 and ended with 0.000008175 m³.
Maximum deviation from the storage law was 0.003067 m³. Trapezoidal inflow minus
outflow minus stored volume change gave +0.001161 m³ over the event and a
maximum absolute hourly residual of 0.001617 m³. These satisfy the existing
synthetic check's 0.01 m³ storage-law and 0.02 m³ event-closure bounds.

The maintained printed linear balance audit used independently known
prescribed input and inferred storage from printed Q. The native printed grid
closed at 0 m³ within its 8.91 m³ rounding bound. All 48 increments were within
their propagated print bounds. The largest absolute residual was 0.54 m³.
Native internal storage was unobserved. The Python terminal tail that prints
as zero and the nonzero continuity residuals are preserved in the receipts.

### Artifact identity and regression checks

Windows 10 build 19045 (AMD64), CPython 3.14.6. Source and a clean external
`pip --target` install ran under `python -I` outside the checkout. Both
import origins were verified, and the wheel runtime verified its installed
code against the wheel. Package version was `0.0.0.dev0`.

- Local wheel SHA-256
  `b42fee1060432a21c42afb397f815194592272363cf21c9d236ccaacd6184a7d`
- Identical package-code SHA-256
  `7b1b201a4bdeba95694765282447c6bd3f63ecffe5891700778f09099e74fc46`
- Model SHA-256
  `3c01bdef4948bd797c816a7ba10c33879b44b69de1399357655b7e594d7ea164`
- Complete original-path source and wheel witness results were byte-identical
  after recording import origin and wheel artifact identity separately.
  Witness SHA-256 `4b3282fff04a6c8d3cfe44923ba6136b3908391b9b9aa076cfebe0cbba2a66a5`.
  A portable replay with explicit file overrides preserved the input bytes,
  used a different project provenance hash, and produced identical source
  and wheel results including the three scalar checks per site.
  Portable receipt SHA-256 `e7e58f9c2381df7f56a07d78c2b74e16be850a0d4199e9b465cc8f20e477dddb`.
- Full-index preflight verified 254 files. Fresh source and isolated-wheel
  runs of the maintained public probe passed all 19,550 printed ordinates.
  All 50 full case records were byte-identical between the two runs, with 48
  scalar passes and two retained undefined all-zero peak times.
  Report SHA-256 `c0f683f225fc33dce55aea54c3cd90b6e2fd8f21634a3cf37bf2078b38acb61a`.
- [Hosted Windows quality](https://github.com/Chain-Frost/pyrorb/actions/runs/47518030310)
  passed for the candidate on PR merge preview `87bc03669cffb2dd675eba333d4d72d31963854b`,
  whose tree equals the tested source tree. Python 3.11 logged 2,817 source
  passes / 11 skips and 309 installed passes / 5 skips. The aggregate passed
  and the one-shot configuration check was inapplicable.
  [Independent code review](https://github.com/Chain-Frost/pyrorb/pull/371#issuecomment-7437725477)
  found no major issues on `28600ac81c7d329eb7ad768d5050a5ec29d624f6`.
  Only two test-formatting changes separate that review from the tested code.

The original capture, raw clocks, complete comparison and provenance remain
in restricted investigation custody at commit
`aad1639573cfaaadf7a403b4dcdf7c7e63b2ce8e`, under
`evidence/pyr4-j-channel-witness-20261205/`. The capture manifest retains its
original `captured_unverified` disposition. This subsequent receipt qualifies
the bounded replay. The original missing-ordinate fatal result remains in
the PYR4-I evidence.

The channel slice is ready for PYR4-A intake. Coordinator review and combined
integration checks remain separate. Reservoir-only routing remains gated
on qualified #336/#337/#340 storage methods, and the wider #351 issue remains
open. The single CMD feature matrix remains under coordinator ownership.

## Coordinator composition

The composed channel candidate reuses the fixed-storage and diagnostics stack's
computational-only GE 002 and three-field DESIGN parser, prescribed-inlet
accumulator and rainfall-free preparation. Both area-free source types now use
zero pluviographs, empty rainfall arrays and a single prescribed series; the
channel and storage methods retain their own numerical restrictions. The
absence of an area-weighted mean is explicit in diagnostics. The original
acceptance receipt above remains tied to its exact earlier code and model
hashes. Composition requires fresh combined software and source/wheel checks;
no new native execution or claim of a new native observation is made.
