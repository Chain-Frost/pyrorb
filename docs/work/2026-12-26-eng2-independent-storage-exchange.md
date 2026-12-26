# ENG2-D/E — bounded nonlinear parametric storage and concentrated formula exchange

Integration [#482](https://github.com/Chain-Frost/pyrorb/pull/482), component
base `ce3a7650074f8f055371edf946bf769c8c3b1601` (tree
`726fe58741ba436a8e4591ec6fc12fb60b5160c7`). References #4, #5, #103,
#115 and #116. This is bounded reference `python/engineering-v1` computation,
not native equivalence, scientific acceptance, or a change of default engine.

## D — nonlinear parametric storage

Admit one fixed parametric storage (control 6 or 16), zero drawdown, no
elevation relation, without gauges or translation, with ms exactly 0.8,
ks >= 2 and timestep <= 0.5 h. These constraints retain the exponent
and the minimum coefficient / maximum timestep of the two retained
no-deficit witnesses; they are not an independently established general
native applicability or stability range. The previous linear profile
and tabulated free-weir route remain unchanged. No new storage law or
runner is introduced. Coefficients for the nonlinear relation have
exponent-dependent units, not simply hours.

The existing independent binary64 monotone trapezoidal root solves

`ks Q1**ms + dt Q1/2 = ks Q0**ms + dt (I0+I1-Q0)/2`.

The initial Q0=I0 defines equilibrium initial storage (not newly generated
water). Sampled storage is S=3600 ks Q**ms in m³, so
`S1-S0 = 1800 dt (I0+I1-Q0-Q1)`. With a nonnegative target the left
side is strictly increasing on nonnegative Q. Negative/nonfinite targets
or root failure are explicit numerical non-success, with no floor,
substitution or concealed loss. The source gate does not guarantee a
nonnegative target for every possible flow scale. The full sequence is
checked for sampled inlet/outlet and storage continuity, not merely
volume closure at the last sample. No claim is made over ordinary
upstream reach floor effects.

### Matched evidence

The unchanged [prescribed storage fixture](../../tests/fixtures/cmd-prescribed-storage.json)
SHA-256 `117cea3d5bb2646fe4dad6c1dc4f40c8e2d3b206a42cc48d3d1c55f745a16131`
has the two qualified native CMD 6.44 witnesses: `nonlinear` (dry, ks=4)
and `wet-nonlinear` (wet, ks=2), each 49 ordinates on physical 0–24 h
(0.5 h increments). The [existing native-print qualification](2026-12-05-pyr5-fixed-storage.md)
and [tests](../../tests/test_cmd_prescribed_storage.py) run the compatible
reference against all original printed Q, peak time and applicable
summary tokens. The independent storage kernel is exercised on the
identical inlet from that fresh compatible execution. These networks
have no rainfall source, so the engineering project adapter remains
unadmitted there. Two additional synthetic rainfall-fed matching
projects use the same existing six-ordinate storm, with code 6/16 and
ks=2/4, comparing both physical prints and (for 16) the two ordered
diagnostic taps. The code-6/16 present results are identical at the
physical outlet. No new native observations are asserted.

Signed differences below are engineering minus qualified compatible
proxy, each with its magnitude and percent; max/RMS use proxy peak
as denominator. Physical volume is trapezoidal, with native inclusive
reporting-equivalent difference separately reported (not native volume
or physical conservation). The physical first-peak clock is the
zero-based index times 0.5 h. For both retained prescribed witnesses,
the inlet is the identical compared series (49/49 Q exactly, signed
peak and volume errors zero and zero peak offset). Raw original
one-based report clocks remain in the pre-existing native comparison.

| Series | Proxy peak m³/s | Proxy physical m³ | Peak index both | Δ peak m³/s (%) | Max Q m³/s (%) | RMS Q m³/s (%) | Δ physical m³ (%) | Δ inclusive m³ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Retained dry outlet | 3.826128006 | 67535.561056 | 6 | +.007463211 (+.195059%) | .015586329 (.407366%) | .004914278 (.128440%) | −12.959416 (−.019189%) | −15.231342 |
| Retained wet outlet | 6.682726860 | 88343.172752 | 5 | +.017525083 (+.262244%) | .060015882 (.898075%) | .015786256 (.236225%) | +27.368845 (+.030980%) | +26.961276 |
| Synthetic inlet (both ks) | 8.351851463 | 36654.319632 | 2 | +3.89e-7 (+.000005%) | 3.89e-7 (.000005%) | 1.85e-7 (.000002%) | +.001356 (+.000004%) | +.001375 |
| Synthetic ks=2 outlet | 3.667731285 | 20001.354289 | 4 | +.001782905 (+.048611%) | .051568984 (1.406019%) | .022485715 (.613069%) | −117.419738 (−.587059%) | −112.259816 |
| Synthetic ks=4 outlet | 2.193350315 | 11192.759138 | 4 | +.002643242 (+.120512%) | .013047401 (.594862%) | .006644853 (.302954%) | −34.163010 (−.305224%) | −30.008823 |

| Storage case | Initial / final independent storage m³ | Max absolute step residual m³ | Signed sum residual m³ |
| --- | ---: | ---: | ---: |
| Retained dry | 0 / 877.398361 | 1.87e-9 | +4.07e-9 |
| Retained wet | 17339.217734 / 68.676136 | 8.19e-12 | +1.08e-11 |
| Synthetic ks=2 | 0 / 16770.386436 | 3.67e-10 | +4.14e-10 |
| Synthetic ks=4 | 0 / 25495.724860 | 1.74e-9 | +2.08e-9 |

The max Q errors exceed native print precision, including the 1.406%
synthetic discrepancy. The pre-existing native-target adaptive storage
method calculates substeps with different numerical decisions; this
receipt does not isolate those decisions or claim a native defect.
The exact grid-conservative independent solution does not establish
native accuracy. All reported differences remain engineering
comparison evidence, rather than acceptable tolerances. The new test
regression guards describe the observed differences rather than a
scientific acceptance budget; original native comparator tolerances
remain unchanged. Other nonlinear exponents, shorter ks, larger
timestep, drawdown, compound, repeated-knot and general table ratings
remain unsupported (existing free-weir exception unchanged). Prior
[adverse table controls](2026-12-26-engineering-linear-storage.md) and
[nonlinear substep audit](2026-12-06-pyr6-nonlinear-storage-continuity.md)
remain necessary. Compiled and conservative engine paths remain refused.

## E — concentrated formula exchange

Extend the existing one concentrated prescribed-exchange profile to
flag-1 concentrated formula controls 9/19. Preserve the required
ordinary natural rainfall-fed DESIGN network, no stored/reused or
distributed transfers, gauge, storage or translation, and printed outlet.
Four retained native witnesses under [#344](2026-12-04-issue344-formula-channel-io.md)
characterise `request = a + c max(Q_up-b,0)**d`, with a,c,d >=0,
finite b, and d=0 yielding a+c including at or below threshold. The
model supplies finite converted binary64 operands in the existing
immutable control, not an artificial prescribed hydrograph. Compute
fresh requests from each event's upstream hydrograph; withdrawal is
capped by available flow. The same existing zero-storage exchange
operator and diagnostic identities apply. Invalid signed/singular
operands are refused by the original parser and typed input validation;
overflow is numerical non-success. Direct forcing, ordered/generated
batches, compiled and conservative execution remain refused. Code 19
emits two ordered taps; code 9 retains silence. A synthetic code-9
variant uses the same formula and verifies physical node identity and
recomputation under edited rainfall on reused prepared geometry. No new solver or sample
identity changes are made.

The unchanged [formula fixture](../../tests/fixtures/cmd-channel-io-formula.json)
SHA-256 `e98656d6198e9caf64096ac7fd8978575ee660f8fdb49eeaea969b8bb30188de`
contains 4 cases with verified input and report hashes; the
[existing native-print tests](../../tests/test_cmd_channel_io.py) exercise
204 ordinates, all native summary tokens and original raw clocks. Both
engineering and compatible proxy complete 4/4 cases and 12/12 series,
all 17 ordinates on physical 0–4 h at 0.25 h intervals. All first peak
indices match (the constant transfer has ties, so the reported zero
index represents first occurrence, not a unique peak). In every case
the node pointwise balance `Q_down = Q_up ± Q_actual` and the
trapezoidal integral balance hold to floating point roundoff. The
reported volumes below are physical; final column retains separately
the inclusive sample-sum difference times 900 s. Signed errors use
engineering minus proxy; percentages use proxy denominators. The
physical first peak clock is the index times 0.25 h.

| Case / series | Proxy peak m³/s | Proxy physical m³ | Peak index both | Δ peak m³/s (%) | Max Q m³/s (%) | RMS Q m³/s (%) | Δ physical m³ (%) | Δ inclusive m³ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| formula/down | 1.333051324 | 2599.881399 | 2 | +.003530077 (+.264812%) | .010758727 (.807075%) | .003119468 (.234010%) | +12.123068 (+.466293%) | +12.123068 |
| formula/transfer | 28.729787827 | 63254.948377 | 5 | +.003963404 (+.013795%) | .021381036 (.074421%) | .007342754 (.025558%) | +25.870895 (+.040899%) | +25.192779 |
| formula/outlet | .414774477 | 2487.276300 | 9 | +.003454698 (+.832910%) | .003454698 (.832910%) | .001232305 (.297102%) | +11.324102 (+.455281%) | +11.268789 |
| formula-in/down | 79.370689392 | 162551.827705 | 5 | +.013636421 (+.017181%) | .070896713 (.089324%) | .020706880 (.026089%) | +102.493405 (+.063053%) | +101.815281 |
| formula-in/transfer | 50.640899658 | 96696.996331 | 5 | +.009674925 (+.019105%) | .049515676 (.097778%) | .013676265 (.027006%) | +64.501039 (+.066704%) | +64.501039 |
| formula-in/outlet | 61.464862823 | 162283.857778 | 5 | +.046638274 (+.075878%) | .050499465 (.082160%) | .022783715 (.037068%) | +183.193702 (+.112885%) | +182.357426 |
| formula-threshold/down | 2.096152306 | 7684.087323 | 7 | +.000472542 (+.022543%) | .010758775 (.513263%) | .003539294 (.168847%) | +12.179357 (+.158501%) | +12.179357 |
| formula-threshold/transfer | 28.729787827 | 58170.742494 | 5 | +.003963404 (+.013795%) | .021381036 (.074421%) | .008142726 (.028342%) | +25.814567 (+.044377%) | +25.136450 |
| formula-threshold/outlet | 1.221620083 | 7496.758415 | 8 | +.001470120 (+.120342%) | .004164399 (.340891%) | .001724914 (.141199%) | +13.348370 (+.178055%) | +13.112279 |
| formula-zero-d/down | 29.929788589 | 83134.832168 | 5 | +.003962641 (+.013240%) | .021380274 (.071435%) | .007644546 (.025542%) | +37.991572 (+.045699%) | +37.313405 |
| formula-zero-d/transfer | 1.200000048 | 17280.000687 | 0 | −4.8e-8 (−.000004%) | 4.8e-8 (.000004%) | 4.8e-8 (.000004%) | −.000687 (−.000004%) | −.000730 |
| formula-zero-d/outlet | 22.432750702 | 83031.137699 | 5 | +.008489164 (+.037843%) | .020768653 (.092582%) | .007676697 (.034221%) | +21.295907 (+.025648%) | +20.510982 |

Capped outflow causes small routing differences to materialise as
larger relative differences on the low-flow downstream/outlet series.
Retain max Q .833% and physical volume .466%, not a new general
acceptance limit. Formula comparison guards are distinct from the
previous prescribed-transfer guards, which are unchanged. This is not
a native defect claim. General formula/table/distributed transfers,
diversions, mixed controls and row 30 remain unresolved.

## Software verification

Linux CPython 3.12.16, NumPy 2.3.5, Numba 0.65.1, Ruff 0.16.6,
Pyright 1.1.414, pytest 9.2.0. Focused Ruff and strict Pyright passed;
reviewed native fixture preservation and focused reference and compiled
regression tests include a finite extreme-recession refusal, coarse-step
source refusal, unchanged prescribed cases and alternative engine guards.
Final combined source/wheel identity, CI and independent review are
owned by ENG2-H. Native execution remains paused. No fixtures or
goldens were edited.
