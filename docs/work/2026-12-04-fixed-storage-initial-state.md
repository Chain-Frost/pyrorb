# Shared elevation–storage and initial state (#340)

The source and typed JSON preserve the three initial states independently of the storage–discharge definition. Omitted `drawdown` means cease-to-flow. A negative CATG value is stored as a positive volume deficit in m³. A positive CATG value is stored as an initial water elevation in metres on the outlet and elevation–storage datum. For the bounded positive-elevation profile, the elevation must lie inside a supplied H–S table and its interpolated storage must fall below cease-to-flow storage. The cease-to-flow reference is zero for the formula law and the first S value for the S–Q table. Elevation and signed storage retain their original numerical datum.

The shared types represent no relation, a linearly interpolated H–S table with strictly increasing elevations and nondecreasing storage, or the formula parameters for `S = a(H − H₀)^b` above zero-storage elevation `H₀`. Signed table storage is preserved. This slice gives the shared model to PYR4-E for outlet work. The original #369 dispatch held all drawdown and elevation–storage execution.

## Native observations

The [same wet CMD 6.44 event](2026-12-04-fixed-storage-source.md) with the [linear parametric profile](2026-12-04-parametric-storage.md) tested four linked controls. All 201 printed native inflow ordinates in each matched the unchanged ordinary `python-cmd` upstream calculation. Each code-16 outflow agreed with its downstream print. Source CATG bytes and the typed model round-tripped each of the four inputs.

| Input | Native observation | Original report SHA-256 |
| --- | --- | --- |
| `0,-10000,4,1,-99` and `0,-99` | First measurable outflow at sample 15 (physical elapsed 7 h), peak 126.497 m³/s, first peak elapsed 14.5 h, reported inclusive outflow `5.15E+06` m³ | `b0b8bf956197e8286ae794107be69c7fe2136fe9f71c0aed315ce9c3e0e9c304` |
| `0,50,4,1,-99`, `1,3`, `50,-10000,51,0,60,3000000,-99` | Calculated drawdown 10,000 m³ and all 201 printed outflow ordinates identical to the deficit case. Peak water elevation 56.46 m and peak storage `1.82E+06` m³ | `cf4ba16d6e57a1bc442400fb80f04a22d6c99bf28d8f190b7c3be79928c72677` |
| `0,0,4,1,-99` and `2,300000,1,51,-99` | All 201 printed outflow ordinates identical to the no-relation linear case. Peak elevation 57.08 m and peak storage `1.82E+06` m³ | `368cd3d12acf01c0127b937461c93a939e03a0474fd2ba59bcf44071ac60e78a` |
| `0,-6000000,4,1,-99` and `0,-99` | Wet inflow, native drawdown-not-filled message and all 201 outflow ordinates zero. This is an insufficient-storage-fill control, not another dry-forcing case | `aa083865971b79e09b17cc6648da64acc8c2515271497b43aee252f8d1e85927` |

An independent calculation integrated inflow linearly to find the fill time, then used the current linear trapezoidal recurrence for the partial step and subsequent full steps. It matched 175/201 printed outflow ordinates. The first positive model outflow was 0.487654 m³/s against 0.485 from CMD. The largest discrepancy was 0.01221 m³/s (0.00965% of CMD peak), with RMS 0.001844 m³/s (0.00146%). First peak sample agreed, signed peak error was +0.001867 m³/s (+0.00148%), and signed physical volume error was +186.97 m³ (+0.00363%). This rejects the tested crossing procedure at printed precision. The native raw report lacks per-substep fill and storage values. Reuse the paired volume and elevation runs and focus on native rows 14–17 to establish the fill-crossing and following-interval inflow treatment before enabling any drawdown routing. Keep physical sample time and the one-based print clock separate.

## PYR4-LOCAL continuation, 4 December 2026

Above [#369](https://github.com/Chain-Frost/pyrorb/pull/369) at
`339256476a052d9cdc4c883963cbf0b22efb31ef`, the reference CMD implementation adds
`python_diagnostics.fixed_storage.elevation_m` for one terminal-adjacent code 16 with flag-0 linear discharge,
zero drawdown, and a linear flag-2 H–S formula. It evaluates `H = H₀ + S/a` from the existing computed
volume series on the supplied datum. The compiled backend, independent Python and the native adapter
retain their storage refusals. Drawdown, tabulated H–S and other H–S exponents or storage layouts remain gated.

The canonical reader and existing deviation comparator replayed the retained formula report above.
CATG, PAR and STM SHA-256 values are `fa8e053454e8d7a0517c77961a0089cd7e986ccee4740f6487b0e3f6302dc8d5`,
`ba1ac73e10fe7542a12d41dbc708284ff64930e98f995897cee1ae41147ffc7b` and
`4860e1531cd1bcbfb7439d4271436e6c3af40053635a7a4b8753c51cf20a1c33`.
All 603 ordinates and both first-peak indices matched at the printed precision and time grid.

| Site | CMD peak (m³/s), physical h, raw h | Signed peak difference (m³/s; %) | Max / RMS difference (m³/s; % of CMD peak) | Signed physical volume difference (m³; %) |
| --- | --- | --- | --- | --- |
| Inflow | 190.247, 12.0, 12.5 | +0.000406006; +0.000213410% | 0.000499676 / 0.000279118; 0.000262646% / 0.000146713% | +6.25950; +0.000121302% |
| Outflow and terminal, separately compared | 126.588, 14.5, 15.0 | −0.000437439; −0.000345561% | 0.000499576 / 0.000285746; 0.000394647% / 0.000225729% | −1.72881; −0.000033503% |

Native inclusive volumes were `5.16E+06` m³. Computed inclusive volumes were 5,160,294.81 m³ inflow
and 5,160,187.47 m³ outflow/terminal. Computed initial elevation is 51 m. Peak elevation and storage
are 57.076202 m and 1,822,860.875 m³, matching the native summary tokens `57.08` m and `1.82E+06` m³.
The maximum computed continuity residual from the emitted Q and volume states is 0.09052 m³ per step.
CMD printed peak state only. The elevation trace remains `computed_unvalidated`.

### Unresolved storage and outlet routing

- For the retained collinear flag-1 table (report SHA-256
  `03c7df05959ec3ed1c539cb1858a3676003eed6f9f3561ee639ee8697cff630d`), native rows 14–17
  fit one full step, two half steps, two quarter steps and a half step, then finer unequal dyadic steps.
  Swapping those lengths gives the same endpoint for the collinear relation with linear inflow and
  trapezoidal continuity. Row 27 fits a full step.
- On the retained steep table, exact per-substep continuity over all 677 dyadic partitions through four
  halvings fails at rows 17 and 18, even when restarted from the previous printed state. The closest
  candidates give 18.588686 and 74.462044 m³/s against 18.582 and 74.454 m³/s from CMD. The gaps exceed
  print uncertainty. Recession rows 42–44 fit a full step, including the return below the kink. The
  native solve residual, step-selection rule and crossing arithmetic remain open. The nonlinear
  flag-0 single-step comparison remains 59/201.
- The paired 10,000 m³ drawdown controls remain the fill witnesses. Linear-inflow integration fills
  the deficit 0.214047 h into the interval ending at row 15. The exact partial step gives 0.487654 m³/s
  versus 0.485 from CMD. The next observed Q pair implies a full-step inlet-endpoint sum about
  0.16776 m³/s below the inflow pair. The discrepancy lies in the crossing and following interval.
  The complete fill calculation remains 175/201.
- In the [#339](https://github.com/Chain-Frost/pyrorb/issues/339) free-weir witness, the first two wet
  rows report 0.0040 and 0.0281 m³/s. A first rating segment between zero head and 0.10 m gives
  0.004005 and 0.028133 m³/s with full trapezoidal steps. The continuous weir equation under the same
  stepping gives 0.000677 and 0.01206 m³/s. A uniform 0.10 m candidate table with one full step per
  interval matches 18/49 ordinates. These comparisons constrain the first rating segment. The
  complete grid and routing remain unqualified. The pipe regime transition in
  [#338](https://github.com/Chain-Frost/pyrorb/issues/338) remains untested.

### One native reservoir discriminator

For [#337](https://github.com/Chain-Frost/pyrorb/issues/337) and
[#351](https://github.com/Chain-Frost/pyrorb/issues/351), one Windows CMD launch kept the retained
reservoir, 1 h step, 48 increments, zero drawdown and effective `kc=0.5, m=1, IL=CL=0`. It kept the first
pulse `0,8,16,8,0` and added 96 m³/s at elapsed index 24 followed by zero. The executable hash and its
retained 6.44 banner were verified before dispatch. The new report confirms the banner, 49 rows and no
runtime warnings or errors. The existing capture tool recorded exit code zero, with an audited
`captured_unverified` manifest that retains the outstanding provenance fields.

The first 24 printed inflow ordinates and clocks are identical. Outflow at native rows 2–5 changes
from 1.7008, 5.8817, 8.1644, 6.3988 to 1.6886, 5.8675, 8.1915, 6.4274 m³/s. Over those 24 rows, max
and RMS deviations are 0.0286 and 0.010765 m³/s (0.35030% and 0.13185% of the original peak).
The first peak index is unchanged and its difference is +0.0271 m³/s (+0.33193%). The printed-grid
outflow integral changes by −17.28 m³ (−0.01502%). This rejects rules driven solely by past and
current inflow and carried state. Dependence on a tolerance scaled by the whole-event inflow peak
is consistent with the result. The tolerance and internal substep balances remain undetermined.
The full new run's printed-grid inflow and outflow volumes are 460,800.00 and 459,826.56 m³,
leaving an outflow-minus-inflow difference of −973.44 m³ (−0.21125%).

| Artifact | SHA-256 |
| --- | --- |
| Executable | `10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f` |
| CATG | `9aef2d743082490cb56e55affda297454ecf9a9d6fc8b0c47f49cf8ba0ca3f1a` |
| STM | `3235a16d047aa4d265f0aece384e5b7f6873bddca0f2af3efeb1b801bb60aafa` |
| Staged PAR | `fc1a8ffd221427b09dbf9c0f3091e911ba6642e1976c84327840ade3b5ed778a` |
| Native report | `2fce0ad207b63d779632c123161208b57651005b087f37d5d6c39175afeacd0e` |
| Manifest | `5d7d50328b0b36972d682e0759e38dcbf61ccb1dc2fa4dfea1349c9f498013d0` |

The local capture retains original inputs, logs and full output. PYR4-A can review the formula
reporting slice independently. Before admitting flag-1, reservoir-only or generated-outlet routing,
check any proposed event-wide step/solve criterion against both reservoir traces, then against the
retained crossing and recession evidence. Local Windows 10 build 19045 and CPython 3.14.6 checks
passed Ruff and strict Pyright for the changed code and 119 focused tests. Combined regressions,
hosted quality and isolated-wheel qualification remain with the coordinator.

## Original #369 software verification

Windows 10 and Python 3.14.6. Source `4db14375f10634da61b03a78dd5178daf020531d`, wheel SHA-256 `2637db8cb60fbb4848e7514b81ff805bbcd5dbe9ecd942246cf947d0f046b3a7`, package-code fingerprint `a561bcc116afa0f34d081d42aa6d953912a46778d3d3c4873ea2c70c038e0f06`. Repository checks, Ruff and strict Pyright passed. The source suite passed 2,732 tests with 28 environment/optional skips. The isolated external wheel passed 160 focused tests. All four local native source/state receipts agree between source and wheel. Full-index verification covered 254 files. All 50 individual ordinary case reports agreed across source and wheel, with 19,550 printed-Q matches, 48 scalar passes and two undefined zero-flow peak times.
