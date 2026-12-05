# CMD hydrograph translation (PYR4-C, 4 December 2026)

[#342](https://github.com/Chain-Frost/pyrorb/issues/342) delivers code 8 and code 18 in the reference
implementation of `python-cmd/cmd-6.44`. The starting main was
`b177503c9be5e41467aafdc8d0696222d8ccadda`. Coordination is through
[#1](https://github.com/Chain-Frost/pyrorb/issues/1) and the diagnostic contract in
[#350](https://github.com/Chain-Frost/pyrorb/issues/350). The
[#116](https://github.com/Chain-Frost/pyrorb/issues/116) and
[#5](https://github.com/Chain-Frost/pyrorb/issues/5) parents remain open.

## Input and execution

RORB Version 6 manual R1 §2.5, §4.2 and Table 5-2 items 4.1 and 4.2 define a signed integral count of
calculation increments and a `-99` terminator. The admitted CATG form is `8,shift,-99` or
`18,shift,-99`, optionally followed by an annotation. The operand and delimiter can continue on
following records. Whole-valued real spellings (for example `-2.0`) are admitted. The model accepts
integers in the contiguous exact binary32 integer range ±16,777,216. CMD accepted an operand of
`-99` when followed by the separate sentinel. Fractional operands and an incorrect or absent
terminator were refused in the native probes. The original source map retains the operand spelling.
Typed JSON adds `translation_increments` only to controls 8 and 18.

Translation updates the live hydrograph in control order and consumes neither routing distance nor a
source. A downstream reach starts with the translated first ordinate and its corresponding equilibrium
storage. The nonlinear reach's convergence budget continues to use samples after time zero, including
when the translated first ordinate is its largest inflow. A later source adds its own unshifted flow.
Code 18 records both snapshots in native After, Before order using distinct IDs derived from the
one-based control position. Earlier code 8 operations count towards native translation ordinals. The
generated clocks start at elapsed zero. Native `Inc` and table `Time` start at 1 and one timestep
respectively, while native reported peak times use elapsed time. The two clocks are retained separately
in the comparison.

Let `N` be the number of calculation increments and `L = N + 1` the stored sample count.
Pinned CMD 6.44 copied `L - abs(shift)` in-range samples for a nonzero shift with overlap. At the
vacated edge it cleared the smaller of the shift magnitude and the overlap count, leaving any
intervening samples in place. Positive shifts copy towards the end and clear the leading edge.
Negative shifts copy towards the start and clear the trailing edge. With zero overlap the native
candidate left the entire sequence as it was. The observations distinguish `abs(shift) == N` (one
overlapping sample) from `abs(shift) >= L` (none). There is no wrap, interpolation or horizon extension.
The partial clearing differs from the full edge padding described in the manual. Neither native
zero-shift variant completed or emitted a report before the 12-second cutoff. The reference
implementation deliberately gives zero shift identity semantics and emits the two identical taps for
code 18. This case has no native numerical verdict.

## Native discriminator and comparisons

Windows CMD executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`, with the observed
`Program version 6.44` banner dated 12 March 2019. All matched inputs were authored. The baseline
uses one pervious 1 km² source and a 1 km natural reach, lumped kc 0.5, m = 1 and IL = CL = 0.
DESIGN rain has a 0.5 h increment, weights 10/20/30/40%, 25 mm total and six calculation increments.
The two-source case adds a 2 km² source with 13 mm rain and a different flow signal. The placement
checks include a downstream 1 km reach, linear and m = 0.8 nonlinear routing, an extended
nine-increment calculation, both ordinary source addition and explicit code 2, and two consecutive
code-18 operations after a code 8. Input bytes were verified after native execution and preserved by
the source reader. The representative `18,2,-99` files and report have these SHA-256 values.

| File | SHA-256 |
| --- | --- |
| CATG | `2e29cf8a154bd00bfc735516bdc3d70927ac79e46f42fdd6bdce963f2929cb15` |
| PAR | `26b66a88d8e0cf52f08ade0a829739b15af7030c253e456587ad48ddd5c440c9` |
| STM | `b0c0f808f2dde543980a7ea0aa626c97d645e9a54ab9c017b37a9fc410472ea8` |
| CMD report | `bfe174882ef5aa5131e1203acb5cd41cd99e700978de50ef05878edad5b07f92` |

| Shift | Full post-shift Q at elapsed 0–3 h, m³/s | First peak, h | Trapezoidal volume, m³ | Native inclusive volume token, m³ |
| ---: | --- | ---: | ---: | ---: |
| Before | 0, 0.4630, 1.5432, 2.8292, 4.1838, 3.2465, 1.0822 | 2.0 | 23,052.24 | 2.40E+04 |
| +2 | 0, 0, 0, 0.4630, 1.5432, 2.8292, 4.1838 | 3.0 | 12,469.14 | 1.62E+04 |
| −2 | 1.5432, 2.8292, 4.1838, 3.2465, 1.0822, 0, 0 | 1.0 | 21,803.94 | 2.32E+04 |
| +4 | 0, 0, 0, 2.8292, 0, 0.4630, 1.5432 | 1.5 | 7,314.84 | 8.70E+03 |
| −4 | 4.1838, 3.2465, 1.0822, 2.8292, 0, 0, 0 | 0.0 | 16,649.64 | 2.04E+04 |
| +6 | 0, 0.4630, 1.5432, 2.8292, 4.1838, 3.2465, 0 | 2.0 | 22,078.26 | 2.21E+04 |
| −6 | 1.0822, 0.4630, 1.5432, 2.8292, 4.1838, 3.2465, 0 | 2.0 | 23,052.24 | 2.40E+04 |
| ±7, ±8, ±20, −99 | Same as Before | 2.0 | 23,052.24 | 2.40E+04 |

The +2 shift removed 10,583.10 m³ from the represented trapezoidal volume. The −2 shift moved a
wet ordinate to the half-weighted time-zero endpoint and reduced the represented volume by
1,248.30 m³. These are differences computed from the native printed Q. The native inclusive
volume has a different endpoint convention.

The existing printed-interval comparator passed 33 complete cases, 121 identified wet series and
859 Q ordinates. All 121 peak magnitudes, first-peak times and native inclusive reported volumes
passed their scalar print intervals. The two zero-shift native timeouts had complete software identity
checks and remain outside those counts. A nonlinear trial that included the first ordinate in its
convergence budget failed the full downstream Q comparison. Retaining the existing subsequent-sample
budget resolved both nonlinear discriminators.

| Candidate vs native printed Q | Largest magnitude across all matched series | Largest magnitude relative to native |
| --- | ---: | ---: |
| Maximum ordinate error | 0.00004882 m³/s | 0.0013094% of peak |
| RMS ordinate error | 0.00003719 m³/s | 0.0007389% of peak |
| Peak discharge difference | 0.00004462 m³/s | 0.0009881% |
| First-peak index and elapsed time difference | 0 samples / 0 h | |
| Trapezoidal volume difference | 0.18920 m³ | 0.0012109% |

The complete per-case local source and isolated-wheel receipts each retain the input/report hashes,
native column descriptions, both clocks, every native Q token, every candidate binary value, native
scalar tokens and signed absolute/percentage errors. Both receipt files have SHA-256
`5991cf308101347619090aea847d3f8e3f3bf3604219dddcd3f11bf4976b5c6f`.

## Software and acceptance boundaries

- Windows 10 / CPython 3.14.6. Ruff 0.16.6 lint and formatting, strict Pyright and 33 focused
  tests passed from source. The 33 tests also passed with the wheel installed outside the checkout
  and imported under Python isolation. The wheel SHA-256 is
  `705d6d31e9bb68000f47cf4e078e7e796b8ee866ca56e34ee9e2b0e8c3c1e1a7` and both runs used
  package fingerprint `9e02843d61db383d6e41bab87502d2e3caa8a8819e05bbf0b59a510bf1512bba`.
  The authenticated full-index preflight verified 254 indexed files and all 50 eligible cases.
  Source and wheel produced identical complete 50-case reports, including 19,550 passing Q
  ordinates, 48 reporting-scalar passes and the two retained undefined zero-flow peak times.
- Unchanged original CATG bytes and embedded JSON are supported. Edited CATG translation output awaits
  the pinned PyRomb writer. The optional compiled CMD backend, `rorb-cmd` project adapter and
  independent `python` engine return explicit unsupported outcomes.
- The #197 lexical observation in four original background-flag models remains source evidence.
  No private original was used to qualify this control. The authored witness covers the existing
  natural-reach reference profile on Windows with ordinary pervious IL/CL events and wet
  linear/nonlinear routing. Other source dialect and hydrological gates continue to apply.
- The single CMD feature matrix row 29 should record bounded code 8/18 implementation and matched
  authored evidence after coordinator reconciliation with the concurrent PYR3 documentation.
  Diversion, external flows and original-project qualification retain their own dispositions.
