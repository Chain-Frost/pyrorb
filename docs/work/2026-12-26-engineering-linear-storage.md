# ENG-04 — bounded independent linear storage

Refs #4, #5, #103, #115 and integration #467. This component is based on
`e94be16f8332047e2a12fa306f8e06f5fe526a8e`. On the prior integration
`89498991c74af0f3bb73c7ee3ec0f3c88b4946b8` the decision to admit only the
linear case was made after comparing both the linear and adverse table
witnesses below. The subsequent parent changes did not alter either
numerical kernel.

## Admission and method

The reference `python/engineering-v1` supplied-storm route now accepts one
ungauged fixed parametric storage (control 6 or 16) with positive ks in hours,
ms=1, zero drawdown, no elevation relation, no translation, and output
timestep Δt ≤ 2ks. Existing free-weir support, all `python-cmd` arithmetic,
engine selections and typed source/diagnostic identities remain unchanged.
This extends source admission and independent computation, not general storage
design, pipe support, conservative/compiled execution or Monte Carlo.

The independent binary64 reach kernel already solves the applicable storage
law. Reuse its trapezoidal continuity recurrence with ks (not catchment kc)
and exactly m=1; store S=3600 ks Q in m³. The initial state Qout[0]=Qin[0]
represents equilibrium (zero for ordinary dry-start rainfall). For consecutive
samples,

```text
(ks + Δt/2) Q1 = (ks - Δt/2) Q0 + Δt (I0 + I1)/2
S1 - S0 = 3600 Δt (I0 + I1 - Q0 - Q1)/2
```

The nonnegative coefficients within this bounded timestep admit a
nonnegative recession without a target floor. At Δt=2ks the output equals
the mean of adjacent inlet ordinates. A zero inlet tail follows a geometric
recession ratio (2ks-Δt)/(2ks+Δt). The full inflow, outflow and volume states
use the existing fixed-storage diagnostic record and code-16 ordered taps.
No native process, substituted compatible solver, new dependency or newly
generated reference observations are involved.

## Matched evidence

The existing [prescribed native fixture](../../tests/fixtures/cmd-prescribed-storage.json),
blob `68ce483dea8c801e969688fbdd9862196538b93f`, SHA-256
`117cea3d5bb2646fe4dad6c1dc4f40c8e2d3b206a42cc48d3d1c55f745a16131`,
includes `wet-first` (ks=2 h, initial inlet=3 m³/s, 49 samples, Δt=0.5 h)
and its authenticated native 6.44 printed outlet. It is qualified under
[PYR5 fixed-storage qualification](2026-12-05-pyr5-fixed-storage.md).
The current `python-cmd` reference computes this same complete inlet and
outlet; the engineering linear kernel on that exact inlet also matches
49/49 printed ordinates. Initial storage is 21,600 m³, not event-created
water. This prescribed-only empty-catchment layout is not admitted by the
engineering project adapter; the comparison is at the actual reused kernel.

Two synthetic supplied-storm end-to-end cases use the existing
`examples/synthetic-run.json` and the linear storage CATG fixture already
embedded in `test_fixed_storage_source.py`, inserting an upstream print.
The test evaluates code 6 and code 16 at each ks, all six ordinates of both
physical prints, stable print/tap identities and equal 0–2.5 h grids.
These are synthetic matched computations against the qualified **offline
python-cmd proxy**, not new native observations.

| Outlet case | Reference peak (m³/s) | Max/RMS Q error (m³/s) | Max/RMS (% of reference peak) | Signed peak error (m³/s; %) | Reference physical volume (m³) | Signed physical volume error (m³; %) | First peak index; elapsed h | Max step continuity residual (m³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Synthetic ks=.25 | 7.040122986 | 4.710e-7 / 2.388e-7 | 6.690e-6 / 3.392e-6 | +4.710e-7; +6.690e-6 | 35508.64012 | +0.001853; +5.218e-6 | 3 / 3; 1.5 | 9.095e-13 |
| Synthetic ks=4 | 1.912195802 | 5.665e-8 / 3.332e-8 | 2.962e-6 / 1.742e-6 | +5.665e-8; +2.962e-6 | 10201.61285 | +0.000269; +2.634e-6 | 4 / 4; 2.0 | 3.183e-12 |
| Wet-first vs proxy | 5.627108097 | 2.298e-7 / 4.936e-8 | 4.084e-6 / 8.772e-7 | +8.615e-8; +1.531e-6 | 92698.38455 | +0.000652; +7.034e-7 | 6 / 6; 3.0 | 4.547e-12 |
| Wet-first vs retained native printed Q | 5.6271 | 4.679e-5 / 2.571e-5 | 0.00083144 / 0.00045688 | +8.183e-6; +0.00014543 | 92699.28 | -0.894803; -0.00096527 | 6 / 6; 3.0 | 4.547e-12 |

Physical volumes use only the elapsed-grid trapezoidal integral; absolute
peak/volume errors are the magnitudes of the signed differences shown.
Native inclusive reported volume is distinct and retains the original
fixture/qualification; no native scalar is replaced. The regression tests
check the existing native printing budget and plain absolute differences
against the proxy, independent geometric recession/boundary cases and
interval continuity. No existing native tolerance was changed.

## Adverse table comparisons — not admitted

A separate exploratory calculation of a fixed-grid, piecewise-linear
S–Q relation used exact inversion of S+900Q at each half-hour sample
and ordinary trapezoidal continuity, with no floors or extrapolation
required in these cases. Both `tabulated-kink` and `wet-start-table`
are unmodified retained fixture cases. The initial states agree with
the proxy (0 m³ and 12,000 m³, respectively); all 49 grid ordinates were
compared and the time of first peak was 2.5 h (zero-based index 5).
The compatible reference midpoint check requested 67 halvings (minimum
checked h=28.125 s) for the first case and 55 (112.5 s) for the second:
adaptive substeps rather than different initial conditions are a material
difference. This observation does not isolate all causes or establish
a native defect. Neither exact output-grid continuity nor similar event
volumes justifies replacing the validated CMD-target algorithm.

| Exploratory case | Proxy peak (m³/s) | Max/RMS error (m³/s; % of proxy peak) | Signed peak error (m³/s; %) | Proxy physical volume (m³) | Signed physical volume error (m³; %) | Maximum step residual (m³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Tabulated kink | 7.900155067 | .197865 / .047384; 2.50458 / .59978 | +.165080; +2.08958 | 68395.49867 | +3.53954; +.005175 | 9.095e-13 |
| Wet start table | 7.211786270 | .084105 / .022457; 1.16622 / .31140 | +.035523; +.49257 | 83035.76816 | +64.23154; +.077354 | 9.095e-13 |

Against the retained native printed tokens (not fresh native execution),
the max/RMS errors were .197857/.047383 (2.50445%/.59977%) and
.084081/.022460 (1.16589%/.31144%). The first peak indices remained equal;
absolute/signed peak errors were +.165035 (2.0890%) and +.035509 (0.49238%),
respectively. Physical-volume errors were +2.90820 m³ (+.004252%) and
+64.55971 m³ (+.077750%). The existing table, repeated-knot, nonlinear,
short-ks, initial deficit and combined-outlet profiles therefore remain
outside this new independent route. The already-supported free-weir remains
unchanged. See the [nonlinear continuity audit](2026-12-06-pyr6-nonlinear-storage-continuity.md)
for prior independent attribution and the unresolved scientific questions.

## Software verification

Linux x86_64 Python 3.12.16, Ruff 0.16.6 and optional Numba 0.65.1.
On the exact pre-documentation source commit
`8c6d3bbcb07812eae2785fab27dbae41ac2b83c6`, package-code-v1 SHA-256
`8219ed87db16cf16c91116d8da75a2873d15a7405ad097998ae95b725cf86b7f`,
the three focused modules (`test_fixed_storage_source.py`,
`test_cmd_prescribed_storage.py`, `test_cmd_storage_mixed_controls.py`)
passed 179 tests, one warning. Both independently selected alternative
engineering implementations remain explicitly refused. Ordinary PR CI
and the integration coordinator own combined candidate qualification,
including source/wheel and full original corpus equivalence. This bounded
receipt does not assert broader scientific acceptance or new native timing.
