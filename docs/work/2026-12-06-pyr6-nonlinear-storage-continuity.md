# PYR6-D independent fixed-storage continuity assessment

Refs #395, #103, #4 and #5. Checkpoint: `4d8967736eb2d05e6121ed679ab0617f4796ab12` (#400).
Private evidence register main: `ee2c46b7411aa7ce54c74ca16c0c769201a8265e`
(read-only; no private evidence copied). The [prior audit](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-05-pyr5-nonlinear-storage-continuity.md)
and [formula qualification](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-05-pyr5-formula-outlet-ratings.md) remain unchanged.
No new native launches, native internal observations, fixture changes, tolerances or production
arithmetic changes. The ordinary main Windows quality run
[47554965449](https://github.com/Chain-Frost/pyrorb/actions/runs/47554965449)
passed before this work.

## Independent reproduction and attribution

An independent ECMAScript binary64/binary32 reconstruction read the unchanged
public fixture blob `68ce483dea8c801e969688fbdd9862196538b93f`,
routing blob `b87a3aeb3fe8aaafbc681e849030abcefe8552d7` and
CMD adapter blob `b6ddffb913db84be4bc4149d6edd1cc231296b26` at the
checkpoint. It separately transcribed the stored power operation, rating generation,
alternating coordinate iteration and actual subdivision decisions. It used the
original six wet witnesses and two already-retained deep table discriminators,
not a new corpus or native execution. This is an independent reconstruction,
not execution of the installed Python package. All eight comparisons reproduce
392/392 native printed outflow tokens within the existing 0.00005 m3/s
tolerance. All six earlier accepted/rejected counts, shortest duration, maximum
absolute substep imbalance and signed event imbalance agree to their reported
precision.

For an accepted substep of duration h, define the signed physical residual

    E = h*(Q0+Q1-I0-I1)/2 + S1-S0.

A positive E is excess accounted release/storage, not a storage loss.
Let T0 = S0/h + (I0+I1-Q0)/2, T = max(Tmin,T0), and
r = S1/h + Q1/2 - T. Then E = h*r + h*(T-T0).
For a fixed table Tmin = Smin/H, where H is the full output interval;
parametric Tmin = 0. The accepted root residual is not a physical acceptance
criterion. Its ordinary discharge-rate budget is max(binary32(1e-8),
max(effective inlet excluding first sample)*binary32(0.001)). The floor term
is nonnegative; midpoint fallback bypasses normal acceptance/halving.
Independent endpoint accounting and the attribution identity agree to
within 8.5e-12 m3 per accepted step in this reconstruction.

| Fixture | Accepted/rejected | Min h (s) | Max abs E (m3) | I active (m3) | O active (m3) | S active start/end (m3) | E event (m3) | E/I (%) | E dry intervals (m3) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| wet-nonlinear | 102/54 | 56.25 | 16.071 | 71100 | 88412.212 | 17339.219 / 76.903 | +49.896 | +0.0702 | +74.361 |
| wet-start-table | 103/55 | 56.25 | 0.920 | 71100 | 83097.970 | 12000 / 0.000298 | -2.030 | -0.0029 | +0.000340 |
| formula-combined | 97/49 | 56.25 | 77.904 | 374400 | 374289.381 | 6217.079 / 6807.011 | +479.313 | +0.1280 | +447.552 |
| formula-volume-drawdown | 87/40 | 112.5 | 16.391 | 64300 | 63482.284 | 0 / 923.822 | +106.106 | +0.1650 | +118.470 |
| formula-elevation-drawdown | 118/75 | 28.125 | 8.515 | 65274.084 | 65226.956 | 11608.589 / 11608.589 | -47.128 | -0.0722 | -18.638 |
| formula-deep-grid | 40/27 | 56.25 | 202.273 | 374400 | 374608.686 | 347.568 / 347.568 | +208.686 | +0.0557 | +348.523 |
| deep-explicit-table-discriminator | 40/27 | 56.25 | 202.273 | 374400 | 374608.686 | 347.568 / 347.568 | +208.686 | +0.0557 | +348.523 |
| deep-zero-offset-table-discriminator | 40/28 | 56.25 | 120.160 | 374400 | 374370.364 | 0 / 0 | -29.636 | -0.0079 | +110.177 |

For the first five cases, there is no positive target-floor contribution or
limit fallback; ordinary accepted equation residuals explain their event
balances. In the combined case, +447.552 m3 occurs in fully zero-inlet intervals,
leaving +31.761 m3 in the other intervals. This is accumulated accepted
root residual, not a failed iteration, a volume-reporting convention or a
storage-origin adjustment.

The deep grid has two 900 s limit fallbacks:

| Output interval end (elapsed h) | Q0/Q1 (m3/s) | S0/S1 (m3) | Inlet (m3) | Outlet (m3) | E (m3) | Floor part (m3) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 4.5 | 0.991577089 / 0.021600001 | 616.687805 / 363.031189 | 0 | 455.929690 | +202.273074 | +3.305927 |
| 6.0 | 0.762269020 / 0.021600001 | 570.428833 / 363.031189 | 0 | 352.741059 | +145.343415 | 0 |

The limit subtotal is +347.616489 m3; non-limit steps offset -138.930496 m3.
Across all deep-grid steps, the floor term is +4.212884 m3 (two steps), the
root term +204.473109 m3. This separates the dominant limit issue from the
floor convention. The explicit-table discriminator gives the same result.
The zero-offset discriminator has no limit fallbacks, one floor contribution
+120.160345 m3 and root contribution -149.796248 m3. These differences are
not grounds to alter the compatible native-specific rules.

Wet equilibrium initial storage is not event-created water. In the signed
volume drawdown case, the original elapsed-grid inlet is 68400 m3, the
effective inlet 64299.999976 m3 and the deficit 4100 m3. The initial signed
states are -4100 and -2300 m3. In the elevation drawdown case the specified
deficit is 8525.916016 m3 relative to the first rating knot at 11608.588867 m3.
The corresponding initial level-derived volume is 3082.672852 m3. The
first emitted signed-accounting state is already 8482.672852 m3 (credit
5400 m3 from the first wet bin), followed by 10282.672852 m3. The original
elapsed trapezoid inlet is 71100 m3 and the effective 65274.084091 m3.
Their difference is 5825.915909 m3, the deficit less half the first-bin
inflow (2700 m3, apart from storage rounding). Do not interpret the initial
reported sample as the pre-bin physical initial condition or conflate this
phase convention with the active-routing error of -47.128006 m3.
A physically integrated drawdown method would need an explicitly defined
clock and crossing within a source interval.

The Python-compatible computation has a demonstrable discrete conservation
defect on these reconstructed cases, independently of coarse-grid output
quadrature. The native print-compatible output is a separate result:
the native internal substep fluxes/states remain unobserved. Earlier
153 positive endpoint storage-interval checks are reported by #393, not
fresh native state observations. The earlier read-only arithmetic
evidence and datum-shift discriminator support the interpretation, but cannot
prove the magnitude of native internal water creation. Neither a native
inclusive reported volume nor a coarse endpoint trapezoid establishes the
integrated active release. No general native physical defect is claimed.

## Bounded engineering-only method proposal (not approved)

Extend the held [conservative-theta candidate](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-02-issue4-conservative-routing.md)
in research, not the compatible kernel. Reuse a single existing topology
and conservative interval-volume interface if subsequently authorised.
For a monotone, continuous release Q(S), nonnegative active inlet mean B,
and explicit fine step h solve

    S1 + h*theta*Q(S1) = S0 + h*(B-(1-theta)*Q0).
    Vout = h*((1-theta)*Q0+theta*Q(S1)).
    Vin = h*B.

Choose theta=1/2 when abs(S(B)-S0) >= h/2*abs(B-Q0), otherwise 1.
For the tested strictly increasing inverse relation and nonnegative forcing,
this brackets the root between the previous state and the equilibrium
state under B. Refuse a nonfinite or unbracketed solution and an out-of-rating
state. The candidate must not clip a state, raise a target floor, silently
accept an iteration limit, or substitute an outflow. Use the existing
engineering scaled conservation criterion prospectively: local error
<= 1e-9*max(abs(delta S), Vin, Vout, 1e-12 m3); if finite precision
prevents satisfying it, return numerical refusal, not a relaxed tolerance.
The test prototype below is an exploratory fixed-bisection computation,
not a production convergence or fail-closed implementation receipt.

Supported proposal domain: positive parametric coefficient/exponent,
strictly increasing continuous tabulated storage and release with Q(Smin)=0,
and the tested monotone generated combined ratings; keep dead storage
explicit. Repeated S or Q knots, discontinuous ratings, overtopping,
unrated extrapolation and general mixed-control topology need independent
qualification. For the present comparison use the same effective inlet,
same initial active equilibrium and stored rating knots as CMD, but
independent binary64 parametric powers and interpolation. This isolates
active routing. Do not treat the inherited CMD drawdown bin semantics as a
physically conservative whole-event method. In a future approved physical
drawdown treatment, fill the signed deficit using the integral of the
piecewise-linear source, locate the exact crossing, and route only the
remaining time/inflow. Specify the initial state at elapsed zero rather
than silently crediting the first bin. Hold this extension until separately
matched evidence and an owner decision.

Preserve the original 1800 s output clock and 49 ordinates; split into
explicitly selected 64 or 128 fine intervals. Use exact piecewise-linear
inlet interval means; store the integrated fine-grid volumes separately
from sampled-Q trapezoids. Exploratory bisection used 80 iterations over
[Smin, Smax] for a rating or [0,S0+h*B] for a parametric storage, with no
fallback. Below is the bounded N=64 comparison to the actual retained
printed CMD hydrographs; differences are evidence, not acceptance. Native
coarse integral is computed trapezoidally over the original elapsed grid.
Normalise max and RMS ordinate errors by native peak.

| Fixture | Active event E (m3) | Peak delta (m3/s; %) | Peak elapsed h (both) | Max abs Q error (m3/s; %) | RMS Q error (% of peak) | Coarse volume delta (m3; %) | Strict Q matches /49 |
| --- | ---: | --- | ---: | --- | ---: | --- | ---: |
| wet-nonlinear | -9.46e-10 | +0.002632; +0.039382 | 2.5 | 0.007248; 0.108455 | 0.037906 | +23.043; +0.026083 | 1 |
| wet-start-table | -9.60e-10 | -0.000842; -0.011672 | 2.5 | 0.005526; 0.076620 | 0.023947 | +40.231; +0.048451 | 19 |
| formula-combined | -2.50e-9 | -0.034981; -0.072837 | 2.5 | 0.077559; 0.161492 | 0.038909 | -2.908; -0.000780 | 1 |
| formula-volume-drawdown | -2.55e-9 | +0.000954; +0.026521 | 3 | 0.003115; 0.086550 | 0.057856 | -10.584; -0.016682 | 2 |
| formula-elevation-drawdown | -3.13e-9 | -0.005691; -0.066383 | 2.5 | 0.008699; 0.101473 | 0.034948 | +101.701; +0.155906 | 23 |
| formula-deep-grid | -8.73e-10 | +0.000400; +0.000833 | 2.5 | 0.124425; 0.259222 | 0.041765 | +461.711; +0.123092 | 35 |

All first peak indices agree; none of these six comparisons passes the
existing strict CMD tolerance over the entire hydrograph (no tolerance
relaxation proposed). N=64 event residual magnitude at most 3.13e-9 m3
and maximum individual step residual 1.45e-11 m3 in the exploratory
calculation. Refining to 128 changes any ordinate by at most 0.000651%
of its respective native peak, all event residual magnitudes <= 6.18e-9 m3.
The nonzero coarse-volume differences remain despite active conservation;
do not infer fine-grid accuracy from that closure or report universal
64-step sufficiency. Peak differences are modest on these witnesses but
can accumulate across long simulations; the recession-specific discrepancies
and altered terminal storage matter for water balances. No independent
physical/native substep evidence or universal error threshold supports
admission to the engineering engine yet.

### Analytical controls (independent binary64 Python 3.13.5)

Separate numerical implementation of the same proposed implicit equation
with exact interval means, 80 bisections, and explicit initial conditions.
Wet equilibrium Q=2, base=500 m3, K=100 s, h=1800 s: Q remains 2,
S=700 m3, Vout=3600 m3, E=0. Stiff dry recession starting from Q=1
with the same law: theta=1, Q=100/1900=0.05263157894736842
(the computed 0.05263157894736878), E=6.82e-13 m3.
No new dedicated dry event/native witness: these are analytical controls
of wet starting storage.

For K=720 s, m=1, initial Q=1 and zero forcing after start, use
Q(t)=exp(-t/K). For m=0.8 use
Q(t)=(1+(1-m)*t/(K*m))^(-1/(1-m)) with S=K*Q^m.
Manufactured positive nonlinear Q=2+0.64*(t/3600)^2, with
exact interval integral of I=Q+dS/dt. All controls over 3600 s;
maximum absolute sampled discharge errors (m3/s):

| Subdivisions | Linear recession | Nonlinear recession | Manufactured wet |
| ---: | ---: | ---: | ---: |
| 8 | 0.012128380 | 0.018696375 | 0.001685912 |
| 16 | 0.003020548 | 0.004397874 | 0.000421379 |
| 32 | 0.000748959 | 0.001083774 | 0.000105338 |
| 64 | 0.000187214 | 0.000270110 | 0.000026334 |

The refinements show second-order convergence in the theta=1/2 regime.
Max absolute event residual in these controls 7.28e-12 m3. This does not
establish accuracy in other physical domains or on all original projects.
Backward-Euler switching is deliberately first-order when needed.

## Reproduction procedure and disposition

The existing prescribed-storage test module now includes
`test_fixed_storage_continuity_receipt`, observing the actual reference
kernel with no arithmetic replacement. Run from a source checkout:

    python -m pytest tests/test_cmd_prescribed_storage.py -k continuity_receipt -q --basetemp=.local/pyr6-storage-audit

The eight parameterisations check unchanged native print parity, exact
carried Q/S and full accepted interval tiling, independent endpoint
accounting, floor/root decomposition and the adverse aggregate receipt
to its stated three-decimal reporting precision. Rejected midpoint
attempts are excluded. Each writes `continuity-audit.json` below the
explicit pytest temporary directory with actual accepted endpoint/target
operands, original/effective inlet, rating knots, native tokens and emitted
Q/S. The pytest basetemp should be a disposable directory (pytest clears it).
The exact production instrumentation test is new; source/wheel execution
is pending at submission, not claimed by the independent reconstruction.

For research reproduction use a receipt with the same inputs and the
following prototype recipe (Python 3.11+ standard library; this is not a
production solver or a second maintained regression runner). Refuse
repeated or out-of-range rating knots rather than silently extrapolating.
The six receipts here all have strictly increasing active rating knots.
For linear interpolation use the two enclosing knots. For each full
output interval interpolate I at the midpoint of each of N fine steps.
Starting S=law(I[0]), Q=I[0], evaluate the theta rule above. Bisect the
monotone equation for 80 iterations; after each step retain Q(S1) and
the actual theta-weighted flux. The following core suffices to reproduce
the fine integration for given S_of_Q and Q_of_S (ordinary binary64):

```python
from math import fsum


def replay(inlet, S_of_Q, Q_of_S, base, top, subdivisions):
    h = 1800.0 / subdivisions
    q = inlet[0]
    s = initial = S_of_Q(q)
    out, vin, vout, balances = [q], [], [], []
    for left, right in zip(inlet, inlet[1:]):
        for j in range(subdivisions):
            mean = left + (right - left) * (j + 0.5) / subdivisions
            theta = 0.5 if abs(S_of_Q(mean) - s) >= h / 2 * abs(mean - q) else 1.0
            rhs = s + h * (mean - (1 - theta) * q)
            lo, hi = base, top if top is not None else s + h * mean
            if not lo + h * theta * Q_of_S(lo) <= rhs <= hi + h * theta * Q_of_S(hi):
                raise ValueError("unbracketed storage root")
            for _ in range(80):
                mid = (lo + hi) / 2
                if mid + h * theta * Q_of_S(mid) < rhs:
                    lo = mid
                else:
                    hi = mid
            next_s = (lo + hi) / 2
            next_q = Q_of_S(next_s)
            vi, vo = h * mean, h * ((1 - theta) * q + theta * next_q)
            balances.append(next_s - s + vo - vi)
            vin.append(vi)
            vout.append(vo)
            s, q = next_s, next_q
        out.append(q)
    return out, fsum(vout) + s - initial - fsum(vin), max(map(abs, balances))
```

For parametric receipts use S_of_Q(q)=coefficient*q**exponent,
Q_of_S(s)=(s/coefficient)**(1/exponent), base=0, top=None. For
tabulated/generated receipts use the captured volume/discharge knots
and their inverse piecewise-linear interpolation, base=volume[0],
top=volume[-1]. Compare the resulting samples to native tokens with the
existing parity metrics; never compare integrated volumes to inclusive
native reporting volumes as if they were the same metric.

**Disposition:** #395's independent reconstruction and numerical
attribution are complete within the retained wet population. Exact
production trace reproduction remains to be verified on the new PR's
source and wheel. Keep #395 open until that receipt/review is recorded.
The native internal observation limitation is explicit, not a request
for a new broad native campaign. #103/#4 remain open; the proposed
active-storage conservation method is scientifically justified for further
bounded research, not yet an admitted engine or production change.
Owner approval is needed before implementation or changed selections.
Coordinate with PYR6-C without changing shared routing or tolerance
contracts. No source/default/profile/release changes.
