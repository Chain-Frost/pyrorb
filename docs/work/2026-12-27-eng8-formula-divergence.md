# ENG8 — independent formula-transfer divergence investigation (#103, #116)

## Scope and evidence

Investigated the largest retained ENG6 fixed-conservative versus CMD ordinate
departure, on PyRORB `81126318380a9f64a7cc13094366380739ebdace`
(merged ENG6 #501). This is the same public `formula` wet witness, not a new
native experiment. The existing native CMD 6.44 report is retained; the
offline `python-cmd` series matches its printed ordinates under the existing
print-budget comparator. Fixture SHA-256
`e98656d6198e9caf64096ac7fd8978575ee660f8fdb49eeaea969b8bb30188de`;
retained native report SHA-256
`debcdc3bc29e662aa16c9a3a13937543e954ab462f45eb5df95a3d40f677b83e`.
No native executable was launched, no native golden output was regenerated,
and neither the CMD engine nor the default selection is changed.

The ordinary engineering profile remains close to CMD on this case, while
the opt-in conservative profiles solve a different temporal discretisation.
Do not infer equivalence from a small net volume error; a clipped withdrawal
can substantially shift the timing and magnitude of the small residual.

## Independent reference problem

Two nonlinear natural reaches, initially dry, with storage in
(hour × m³/s), discharge in m³/s and time in hours:

- S₁ = (0.65/1.35) Q₁^0.8; S₂ = (0.70/1.35) Q₂^0.8.
- Withdrawal W = min(Q₁, 0.5 + 2 max(Q₁ − 2, 0)).
- Residual R = Q₁ − W = max(0, min(Q₁ − 0.5, 3.5 − Q₁)).
- dS₁/dt = I − Q₁; dS₂/dt = R − Q₂.
- Integrate dVw/dt = W and dVo/dt = Q₂ as separate states; multiply storage
  and integrated fluxes by 3600 to obtain m³.

The source is independently established from 2.75 km², 24 mm excess, four
relative temporal weights (0.1, 0.2, 0.3, 2.7), zero loss and 0.25 h steps.
Its reporting samples are [0, 2.222222222222222, 4.444444444444444,
6.666666666666667, 60, followed by twelve zeros]. For the conservative
profile, interpolate these linearly within each interval. The physical input
is 66,000 m³. The piecewise-linear forcing is an explicit assumption of
this reference, **not** an inference about how native CMD constructs
between-reporting-time flux.

Independent SciPy DOP853 integrations (SciPy 1.17.0, CPython 3.12.16)
in storage state, restarting on each reporting-interval boundary, used
`max_step=0.25/32` h and paired tolerances (rtol, atol) of
(1e-11, 1e-13) and (1e-12, 1e-14).
The maximum absolute ordinate difference between these runs was
2.844e-10 m³/s. A separate investigator independently implemented the same
ODE and confirmed convergence. The reference is **conditional on the stated
forcing and storage law**, not a replacement native reference or evidence for
unqualified profiles. There is no new runtime dependency.

## Attribution and refinement

Values are maximum full-series absolute errors as percentages of the
respective reference series peak. The CMD comparator is the retained
`assess_cmd_deviation`; the same arithmetic used for the independent
reference in this table normalises by its own peaks, not the CMD peaks.

| Profile | Residual vs CMD (%) | Withdrawal vs CMD (%) | Outlet vs CMD (%) | Residual vs ODE (%) | Withdrawal vs ODE (%) | Outlet vs ODE (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 0.807075 | 0.074421 | 0.832910 | 26.304701 | 14.721188 | 18.319004 |
| Fixed 1 | 0.807075 | 0.074421 | 21.716123 | 26.304701 | 14.721188 | 5.924564 |
| Fixed 2 | 22.254188 | 11.119699 | 21.635333 | 5.501573 | 2.910065 | 1.268110 |
| Fixed 4 | 26.648654 | 13.211184 | 21.917053 | 1.327461 | 0.691284 | 0.358658 |
| Fixed 8 | 27.699713 | 13.701921 | 21.963635 | 0.329106 | 0.170680 | 0.087924 |
| Fixed 16 | 27.959751 | 13.822711 | 21.966728 | 0.082108 | 0.042538 | 0.022290 |
| Fixed 32 | 28.024594 | 13.852791 | 21.967117 | 0.020516 | 0.010626 | 0.005634 |
| Fixed 64 | 28.040794 | 13.860304 | 21.967229 | 0.005128 | 0.002656 | 0.001401 |
| Fixed 128 | 28.044844 | 13.862182 | 21.967261 | 0.001282 | 0.000664 | 0.000349 |
| Fixed 256 | 28.045856 | 13.862651 | 21.967271 | 0.000321 | 0.000166 | 0.000087 |
| Adaptive | 26.528876 | 13.765978 | 21.861143 | 1.441233 | 0.391187 | 0.376756 |
| ODE | 28.046193 | 13.862808 | 21.967275 | — | — | — |

At 1.75 h physical time, the CMD upstream ordinate is 2.9597295 and the
fixed64 ordinate is 3.3335276 m³/s. Both use the same withdrawal law.
The residuals are respectively 0.5402706 and 0.1664724 m³/s; the absolute
difference of 0.3737982 m³/s becomes 28.0408% of the CMD residual peak
(1.3330513 m³/s). The adaptive residual at that instant is 0.1866270 m³/s.
The formula is not the cause of differences in upstream routing. It amplifies
and reshapes their consequences for the residual because its slope changes
at 0.5, 2 and 3.5 m³/s.

A second, analytical attribution test separates sampled upstream error from
within-step flux: linearly connect the CMD upstream samples and integrate R
exactly by splitting at those three knots. Over 1.50–1.75 h, R integrates to
27.053602 m³ rather than the trapezoid of the two sampled residuals
(243.121755 m³); over 1.75–2.00 h the two integrals are 972.165010 and
618.074995 m³. This counterfactual demonstrates the timing sensitivity even
if upstream reporting samples are held constant. It does not reconstruct
native internal flux. Independently audited transfer arithmetic and
computational ordering did not identify a defect responsible for the witness.

## Peaks, physical balance and disposition

| Quantity | CMD sampled | Independent ODE sampled | Difference |
| --- | ---: | ---: | ---: |
| Residual peak (m³/s), physical time | 1.3330513, 0.50 h | 1.4034241, 0.50 h | +5.2791% |
| Withdrawal peak (m³/s), physical time | 28.7297878, 1.25 h | 27.0815006, 1.00 h | −5.7372% |
| Outlet peak (m³/s), physical time | 0.4147745, 2.25 h | 0.4939123, 2.25 h | +19.0797% |

CMD-relative RMS ordinate differences for the ODE are 8.2712%, 4.0786% and
9.6694% respectively. Sampled trapezoidal volumes differ by +30.2281,
−4.0345 and +67.2315 m³. These are **not** the actual integrated fluxes.

| Actual physical quantity (m³) | ODE | Fixed64 | Fixed256 | Adaptive |
| --- | ---: | ---: | ---: | ---: |
| Withdrawal | 63189.731564 | 63189.750951 | 63189.732768 | 63192.093884 |
| Outlet | 2566.710554 | 2566.695860 | 2566.709643 | 2566.570086 |
| First reach final storage | 118.837342 | 118.834614 | 118.837172 | 117.556205 |
| Second reach final storage | 124.720540 | 124.718576 | 124.720418 | 123.779826 |
| Input minus outlets, withdrawal and storage | −2.91e−11 | −1.03e−6 | −2.22e−7 | +7.68e−9 |

Fixed-grid refinement tends to the independent ODE, **not** the coarse CMD
proxy. Forcing the refined solver toward the CMD hydrograph would degrade
the independently demonstrated numerical accuracy under the conservative
forcing contract. The retained 28% departure is therefore classified for
this witness as a discretisation and control-timing compatibility difference,
not a demonstrated defect in the convergent conservative transfer law.
Adaptive accuracy remains materially lower than fixed64 on the small residual
(1.44% vs the independent reference); mass closure alone is not an accuracy
criterion. The reference applies to this specific initially dry, natural-reach
formula case; other nonlinear transfers, network types, native physical
semantics and general scientific acceptance remain open. No tolerance or
capability declaration is relaxed and the ordinary/CMD modes remain unchanged.

### Adaptive tolerance sensitivity (diagnostic only)

An isolated reference-only probe changed the local relative error estimate
(not the public profile or compiled code). Tightening the estimate improves
the continuous-reference result, but increases work:

| Local relative estimate | Accepted reach steps (upstream/downstream) | Residual maximum error vs ODE (%) |
| --- | ---: | ---: |
| 1e-3 (current) | 59 / 86 | 1.441233 |
| 3e-4 | 89 / 114 | 0.364040 |
| 1e-4 | 132 / 156 | 0.207235 |
| 1e-5 | 286 / 311 | 0.027960 |
| 1e-6 | 613 / 642 | 0.005190 |

At the tightest setting the total accepted steps increase about 8.7 times
and the observed reference runtime about five times on the shared host.
These are investigatory measurements, not a proposed global error guarantee
or a compiled benchmark. The existing local reach estimate is not a bound
on a downstream clipped residual. A transfer-aware adaptive error budget
would require a separately qualified, explicit profile, provenance, packed
and reference agreement and wider performance and convergence testing;
changing the existing profile silently is not justified by this witness.
Use the explicit fixed64 profile when the demonstrated higher accuracy on
this case is required. No existing adaptive setting has been altered.

## Retained regression coverage

The [independent oracle fixture](../../tests/fixtures/eng8-formula-continuous-oracle.json)
retains the four full reference series, physical state totals, exact input
identities, solver tolerances, source parameters and reconstruction method.
The [continuous-reference tests](../../tests/test_formula_continuous_oracle.py)
exercise full-series convergence at 4/16/64/256 subdivisions, physical volume
accounting, formula diagnostics, reporting clocks, adaptive accuracy and
packed/reference equivalence. They do not require production output to
reproduce the adverse native departure.

The [manufactured analytical tests](../../tests/test_formula_transfer_analytic.py)
use triangular external inflows (peaks 3 and 4 m³/s) through the clipped formula
and a linear reservoir (k = 1 h). The withdrawal volumes per wet interval
are respectively 2,850 and 5,175 m³, and residual volumes 2,550 and 2,025 m³;
the analytic outlet recurrence splits at all the formula knots, including
off-grid crossings. Fixed64 maximum errors are respectively 0.00235% and
0.00255% of analytical peak, adaptive 0.14932% and 0.16370%; the packed
and reference results agree exactly. These cases and the independently
archived nonlinear oracle require only the normal test environment,
with optional compiled checks. The existing native fixture remains untouched.
