# Ordinary routing, preparation and reporting evidence

[CMD capabilities](../CMD_FEATURE_MATRIX.md) · [Comparison contract](../REGRESSION_DATASET.md) · [Engineering method](../ENGINEERING_METHOD.md)

## Early S2 checks and reporting conventions

The isolated S2 reach prototype and offline single-storm integration exercised
linear recession, equilibrium, pulses, loss crossing and source/junction
ordering. The routing equation and its physical balance are separate from the
CMD claim. The printed-precision audit compares each complete raw Q token at
its own decimal half-last-place unit. For example, 1.23445 lies on the interval
boundary for 1.2344, whereas 1.2344500001 is outside it. This retains the
authored exact-Decimal boundary without widening observed budgets.

For a linear reach with independently prescribed inflow and hour-based
routing coefficient and timestep k and h, the one-step printed balance
rounding bound is `3600*((k+h/2)*e[n] + abs(k-h/2)*e[n-1])`. The nonlinear
audit propagates the full nonnegative Q interval through the storage law,
including the zero-flow boundary for m below one. A narrow printed balance
bound assumes independently verified prescribed inputs and cannot establish
unseen native storage or forcing phase. The original nonanticipation
analytic control remains adverse to the observed native dependence on
later forcing.

The #40 reporting review checked 36 original reports (30 CMD and six GUI)
in an isolated wheel against the private indexed record. All 116 columns
were consistent with the inclusive sample sum, and 26 discriminated
against trapezoidal volume. The report's raw clock and an index-based
elapsed grid are retained separately. The #46/#60 onset audit examined
36 historical S2 mismatches, 35 first at the first nonzero Q and one
on the next sample. It did not identify a cause. Its source and tests are
byte-identical after #60; the successor wheel checks did not replay that
private population.

## Engineering method corrections and original diagnostics

The first #6 comparison computed both Python engines on 36/50 originals
(16,836 complete ordinates); the other 14 were stopped by source admission.
The independent v1 preparation correction reduced peak and trapezoid
differences, for example for `review-ensemble-tp9` from +10.4715% and
+8.8243% to +0.05278% and −0.43742%. The `review-ensemble-tp3` changes
were +4.1164% to +0.00531% and +8.3088% to −0.17333%. The separate
zero-loss control stayed at −0.05418% and −0.21192%. The engine kept
its own strict routing method and explicit source accounting.

#90 computes IL/RoC with a separate per-source loss/excess calculation.
#96 preserves code-2 source membership, source-weighted distances and
impervious fractions. Independent code-2/fraction execution and the typed
adapter/relative-weight work were verified separately, including rejection
of underflow and preservation of unequal subnormal Decimal ratios.
Historical CRLF PyRomb cases and the independently identified LF producer
cannot share a source qualification solely because the grammar and volumes
are similar.

The #242 combined-preburst engineering diagnostics compare original 301-row
CMD reports, raw and elapsed clocks separately, and the physical-grid
trapezoid. All four first-peak indices agreed. The records bind original Q
tokens and computed float vectors, with independently audited rounding bounds.

| Case | m | Signed peak Δ | Max Q Δ / CMD peak | Signed physical volume Δ |
| --- | ---: | ---: | ---: | ---: |
| fig67-ilroc, IL 20 mm and RoC 0.5 | 0.8 | −0.036781% | 0.056044% | −0.177663% |
| fig67-kc5-m1 | 1 | +0.000052% | 0.000320% | +0.000042% |
| failure-m-above-one | 1.001 | +0.032549% | 0.034744% | +0.047149% |
| failure-m-below-one | 0.999 | −0.032184% | 0.034530% | −0.046820% |

For the linear diagnostic, all native print intervals could contain the
engineering result. For the other three, observed differences persist
after reference printing uncertainty. Their formal site/scalar gap status
remains unchanged. #4 later recorded a 1,000-event isolated-kernel
median of 1.273625 s versus 1.376564 s for its prior reference, with
unchanged 11,699,744-byte traced peak. This pilot measured the kernel,
separately from batch or end-to-end throughput.

## Ordinary types and diagnostic output

PYR4-B matched 414 Q ordinates and 18 reporting scalars across five wet
CMD 6.44 cases. Types 2/3 adjust effective routing length by reach type and
slope. Type 4 passes without routing delay while retaining physical
distance. Physical source ordering and inherited downstream positions
remain part of the test. PYR4-G binds its nine ordinately matched columns
by operation and physical site with original Inc 1–61 / Time 0.50–30.50 h
and elapsed 0–30 h. Its separate RORBwin 6.52 raw excess witness has 201
matched ordinates, including the original first peak at index 8 and a
largest absolute difference of 0.00004961 m³/s. CMD acceptance of a
flagged CATG did not emit a native file with the RORBwin excess output.
Selected PyRORB CSV export and unresolved multi-column/contextual
bindings remain separately classified.

## Independent discrepancy and Monte Carlo controls

The original-geometry follow-up measured 143 paired physical series.
At the retained exceptional original (50 sites, 1,050 native Q), 704
engineering samples were outside printed intervals, largest absolute
Q difference was 104.76410 m³/s (0.54132% of its site's peak), and
largest relative physical trapezoid difference was 0.63629%. Peak
indices agreed at all sites. These values retain absolute error at
large flows alongside normalised error. Synthetic reach controls
separate accepted root residual, floor contribution and junction
rounding from timestep sensitivity. They leave original divergence
attribution open and do not establish a native defect.

The separate 32-draw paired Monte Carlo pilot used one sample plan and
distinct per-engine preparation. It computed 64 series / 5,312 ordinates.
Compiled and reference CMD agreed exactly. Independent max-Q difference
was 0.603942% of the corresponding proxy peak; the independent signed
peak range was −0.286983% to +0.383323%. Frequency targets were
incomplete because the projected stratum had mass 0.01. This was an
authored pilot on `967800c7ce94016745c1309ec5d6b0910692209e`,
with distinct effective request hashes and no native execution.
