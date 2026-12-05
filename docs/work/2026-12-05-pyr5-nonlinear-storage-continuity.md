# PYR5 nonlinear storage substep continuity

Retain the original one-hour reservoir comparisons and the separate
native linear printed-grid continuity qualification. This audit uses
newly observed Python internal states for nonlinear and tabulated
storage. All recorded internal state trajectories below come from Python.

Read-only inspection follows the pinned CMD 6.44 basin routine into
the routing routine for a supplied parametric relation, a supplied
S-Q table, and a generated outlet table. The reader and basin code
store the working coefficients and tabulated operands as binary32.
A generated formula volume uses stored head above datum and the
native real-power operation. The inspected tabulated route forms its lower target once from
the first storage volume and the full output interval. It then
retains that target through shorter working increments. The limit
branch averages the last two discharge estimates, obtains storage
from the selected rating, and carries that state without the
normal midpoint subdivision test. Matching the effective interval
and limit fallback together reproduces two previously adverse dry
recession ordinates. A wet discriminator that translated the
storage datum to zero also matches all 49 native outflow tokens.

This establishes branch arithmetic and output agreement for the
tested profiles. Complete native substep fluxes and internal
volumes remain unobserved.

The Python audit intercepted iteration results and subdivision
decisions at execution time. It kept the actual accepted start/end
inlet, discharge and storage and the actual accepted duration.
Candidates followed by a halving decision were excluded. Accepted
steps tile the active physical interval and join at the carried
state. Their terminal Q and S agree with the emitted interval
values. Independent trapezoidal integration of the captured inlet
and outlet, plus the measured storage change, gives the residuals
below. The calculation does not use the solver's residual or target
change. Beginning and ending storages, substep traces and accounting
rows are retained in the local evidence.

| Wet case | Accepted / rejected subdivisions | Shortest (s) | Max abs. substep residual (m^3) | Active event closure (m^3) |
| --- | ---: | ---: | ---: | ---: |
| Nonlinear parametric, wet start | 102 / 54 | 56.25 | 16.071 | +49.896 |
| Tabulated, wet start | 103 / 55 | 56.25 | 0.920 | -2.030 |
| Combined generated outlets | 97 / 49 | 56.25 | 77.904 | +479.313 |
| Nonlinear parametric, volume drawdown | 87 / 40 | 112.5 | 16.391 | +106.106 |
| Formula outlet, elevation drawdown | 118 / 75 | 28.125 | 8.515 | -47.128 |
| Deep outlet holdout, recession and second pulse | 40 / 27 | 56.25 | 202.273 | +208.686 |

The deep case uses the limit estimate at two 900-second dry steps.
The larger independently integrated release was 455.930 m^3.
Storage fell 253.657 m^3 in the same accepted step, giving the
+202.273 m^3 residual. Its output endpoint agrees with CMD.
The calculated active event residual is +208.686 m^3 (0.0557%
of its 374,400 m^3 inlet). Avoid treating the iteration-limit
estimate as proof of discrete or scientific conservation.

The drawdown phase consumes inflow by the existing CMD-style bin rule
before routing the remainder. For the 4,100 m^3 signed deficit this
leaves 64,300 m^3 routed active inlet versus 68,400 m^3 integrated
from the original interval-grid inlet. The elevation drawdown witness
leaves 65,274.084 m^3 routed active inlet versus 71,100 m^3 on the
original interval grid. Its first emitted storage already reflects
the wet first-bin input. An endpoint-only volume difference combines
drawdown phase allocation and the finer routing-grid quadrature.

All captured accepted surcharge states and discharges are
nonnegative. The volume drawdown fixture retains negative accounting
states before the datum is reached. Nonzero physical residuals
remain, even in witnesses with 49/49 native endpoint matches. These
results quantify the current Python method and keep native internal
conservation, deeper recession behavior and independent scientific
acceptance open.

