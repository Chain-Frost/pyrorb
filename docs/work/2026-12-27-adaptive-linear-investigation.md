# ENG4 analytical linear reach investigation

The segment solver in the existing reach analysis module is retained as an analytical control for future
routing research. Leave it unselected until a downstream flux representation
has its own accuracy and continuity evidence. This work follows [PR #487](https://github.com/Chain-Frost/pyrorb/pull/487) and supplies synthetic evidence
for the research tracked in [#103](https://github.com/Chain-Frost/pyrorb/issues/103).
The predecessor source tree is `cd9b81140a02d72800fd8052c1d1f41cf419f705`
(main commit `653e34e621fa58109cf097ff4030afbefe982b37`).

## Segment solution

With storage exponent 1, a combined coefficient k in hours and segment duration
h in hours, continuity is k dQ/dt + Q = I(t). Let I(t) interpolate from L to R.
Set x = h/k, E = exp(−x), A = (1−E)/x, B = 1−A and C = 1/2−B/x. The
integrating-factor solution and its normalized integral are

```text
Q(h) = E Q(0) + (A−E) L + B R
mean(Q) = A Q(0) + (B−C) L + C R
outgoing_volume = 3600 h mean(Q)
```

The mean comes from integrating the solution analytically. Computing it
directly avoids subtracting nearly equal influx and storage-change terms, for
example on a short dry-start ramp. The coefficients of both expressions are
nonnegative in exact arithmetic. The kernel uses `expm1` for 1−E and Horner
series for B and C at x ≤ 1/8. Their leading terms are x/2−x²/6+x³/24 and
x/6−x²/24+x³/120. The small-x left endpoint weight uses (1−E)−B.
For k=0 the result is direct pass-through. The tests cover the series boundary,
dry starts, nonzero initial storage, steep and very slow responses, endpoint
agreement with the existing continuous oracle, and the volume/storage identity.
A zero ratio caused by binary64 underflow is rejected on a nonsteady segment.
Extreme scaling where a coefficient underflows before multiplication, or a
volume or storage term overflows, remains outside this qualification.

## Downstream representation

The response contains an exponential term, so the affine line through its
endpoints generally changes its volume. Even preserving a single endpoint can
be impossible with nonnegative affine forcing. For k=1 h, h=0.1 h, Q(0)=0 and
inflow increasing from 0 to 1 m³/s, Q(h) is approximately 0.04837 m³/s and the
exact mean is 0.01626 m³/s. Every nonnegative affine segment ending at Q(h)
has a mean of at least 0.02419 m³/s.

Forwarding the exact mean as a constant preserves the volume and discards
within-segment timing information. Refinement reduces that error in the
cascade below. A deployment candidate would need a separately qualified
reconstruction or propagation of the curved flux, including its integration
over refined partitions and at confluences and mixed linear/nonlinear
reaches. The linear step is exact for its supplied affine inputs only.

## Synthetic convergence and timing

The control used one, two and four serial reaches with k=0.7 h, no other
transfers, zero initial discharge and one-hour reporting intervals from
hour 0 through 24. The source rises from zero to 100 m³/s by hour 1 and returns
to zero at hour 2, then remains dry. The independent response of n identical
reaches to a unit ramp beginning at zero is

```text
F_n(t) = t − nk + k exp(−t/k) sum(j=0..n−1, (n−j)(t/k)^j/j!)    (t > 0)
F_n(t) = 0                                                     (t ≤ 0)
Q_n(t) = 100 [F_n(t) − 2F_n(t−1) + F_n(t−2)]
```

For each fixed subdivision count, sample the source at the uniform subgrid.
Run the analytical segment step serially, keeping the correct endpoint as
the next state and using each step's mean at both ends of the next reach's
corresponding segment. Sample every original report boundary for errors
against Q_n. The integrated outlet reference is 360,000 m³ minus the
terminal storage summed across all reaches using Q_n(24) and 3600 k.
For comparison, route the same input through `adaptive_source_flow` and
`route_adaptive_reach` with m=1, and use `adaptive_interval_volumes` to
integrate its outlet. Median per-run wall times are from seven sets of 50
calls, using Python 3.12.16 on Linux x86-64, AMD EPYC 9V74. Timed analytical
calls include constructing the uniform grid and allocating and forwarding
means. The adaptive calls start with the prepared source. Both include
collecting the outlet volume and terminal storage.

| Reaches | Segments/hour or method | Max Q error (m³/s) | RMS Q error (m³/s) | Outlet volume error (m³) | Median (ms) |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 1 | adaptive-v1 | 0.15513 | 0.034823 | +1.57e−9 | 0.6770 |
| 1 | 1 | 2.12e−13 | 1.16e−13 | −4.66e−10 | 0.0249 |
| 2 | adaptive-v1 | 0.040769 | 0.012196 | +5.47e−8 | 1.1428 |
| 2 | 1 | 4.3948 | 1.0466 | −1.37e−8 | 0.0525 |
| 2 | 4 | 0.30872 | 0.071513 | −1.40e−9 | 0.1855 |
| 2 | 8 | 0.077608 | 0.017962 | −8.15e−10 | 0.3776 |
| 2 | 16 | 0.019429 | 0.0044957 | −8.73e−10 | 1.4240 |
| 2 | 64 | 0.0012148 | 0.00028108 | −1.11e−9 | 5.3725 |
| 4 | adaptive-v1 | 0.046747 | 0.014954 | +1.30e−6 | 2.0898 |
| 4 | 1 | 3.8766 | 0.98714 | −7.46e−6 | 0.0841 |
| 4 | 4 | 0.24989 | 0.070982 | −3.85e−7 | 0.3417 |
| 4 | 8 | 0.062309 | 0.017881 | −9.58e−8 | 0.6588 |
| 4 | 16 | 0.015566 | 0.0044788 | −2.46e−8 | 2.7535 |
| 4 | 64 | 0.00097266 | 0.00028009 | −2.91e−9 | 10.8803 |

Reference reporting-grid peaks for one, two and four reaches were 46.77557,
44.49459 and 29.98810 m³/s, respectively. All reported runs retained the
reference peak index. For the four-reach control, at one segment/hour the
signed peak error was −3.87655 m³/s (−12.93%). At 16 segments/hour it was
−0.01557 m³/s (−0.05191%) and the RMS ordinate error was 0.01494% of
reference peak. Absolute water-balance closure across all measured runs
was at most 1.05e−9 m³. The dry horizon makes integrated volume relatively
insensitive to flux timing in this control.

The single reach needed just one segment per hour on this source. The two-
and four-reach errors were approximately second order under successive
refinement from four segments per hour. Sixteen segments per hour improved
on the adaptive max and RMS errors in both cascades, with higher elapsed
times. These timings describe this small uniform-grid experiment, without a
general performance or network-accuracy claim. CMD equivalence, realistic
catchments, packaging and native qualification were outside the experiment.
