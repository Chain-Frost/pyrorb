# Storage continuity and formula transfer divergence

[Storage profiles](fixed-storage.md) · [Conservative routing](conservative-routing.md)

The independent PYR6-D ECMAScript reconstruction of compatible binary32/binary64 stores at
merged checkpoint `4d8967736eb2d05e6121ed679ab0617f4796ab12` reproduced 392/392 native printed Q
within 0.00005 m³/s across six wet and two retained deep-table controls. It reused fixture blob
`68ce483dea8c801e969688fbdd9862196538b93f`. Native internal states are unobserved. Let
E=h(Q0+Q1−I0−I1)/2+S1−S0. With target T0=S0/h+(I0+I1−Q0)/2, T=max(Tmin,T0) and r=S1/h+Q1/2−T,
independent endpoint accounting confirms E=h·r+h·(T−T0). A table's Tmin is Smin/H for output
interval H; the parametric floor is zero.

| Control | Accepted/rejected | Max substep E magnitude m³ | Signed event E m³ |
| --- | --- | ---: | ---: |
| Wet nonlinear | 102/54 | 16.071 | +49.896 |
| Wet-start table | 103/55 | 0.920 | −2.030 |
| Combined formula | 97/49 | 77.904 | +479.313 |
| Volume drawdown | 87/40 | 16.391 | +106.106 |
| Elevation drawdown | 118/75 | 8.515 | −47.128 |
| Deep grid and explicit-table controls | 40/27 each | 202.273 | +208.686 |
| Deep zero-offset control | 40/28 | 120.160 | −29.636 |

The combined case accumulated +447.552 m³ in zero-inlet intervals. Deep-grid limit fallbacks
contributed +347.616489 m³ before other step offsets, with a +4.212884 m³ floor subtotal and
+204.473109 m³ root subtotal. The zero-offset control has +120.160345 m³ floor and −149.796248
m³ root, with no limit fallback. The elevation drawdown's deficit 8525.916016 m³ is relative to
the first rating knot, and initial sampled state follows crediting 5400 m³ from the first wet
bin. These terms retain separate physical reference clocks.

ENG8 compared the authored formula withdrawal to a separately integrated continuous storage ODE.
The ordinary independent residual/outlet differed from compatible CMD by 0.8071%/0.8329%, and
from the ODE by 26.3047%/18.3190%. Fixed-64 differed from compatible CMD by 28.0408%/21.9672%
and from the ODE by 0.005128%/0.001401%. Fixed-256 narrowed the ODE differences to
0.000321%/0.000087%. Adaptive's corresponding ODE result was 1.441233%/0.376756%. The ODE's
integrated withdrawal and outlet are 63,189.731564 and 2,566.710554 m³. Fixed-256 returned
63,189.732768 and 2,566.709643 m³ with −2.22e−7 m³ closure. The comparisons establish
witness-specific divergence under refinement and qualify neither a native defect nor a general
acceptance tolerance.

ENG9's proposed midpoint-plus-endpoint shape control improved that adaptive formula
residual/outlet to 0.101814%/0.025771% vs ODE at 400 steps versus the original 145. Tighter
endpoint control used 429 steps for 0.123427%/0.042081% and was more accurate on an ordinary
32-reach outlet. Keep the previously delivered timestep-sensitivity warning and the experimental
shape controller at research status until broader equal-accuracy and throughput evidence exists.
