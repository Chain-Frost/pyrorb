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
native real-power operation. The observed branch entry and rounded
native endpoints constrain these inputs. They do not determine every
native intermediate state, accepted substep or low-flow termination
branch. The deep-grid explicit-table discriminator preserved the
same native recession output with the candidate-generated knots.

For the largest Python deep-grid residual, the accepted 900-second
dry step released 343.021 m^3 while storage fell by 222.861 m^3 from
570.429 to the 347.568 m^3 lower rating knot. The excess of 120.160 m^3
is consistent with the minimum-target clamp in the current Python
step solve. The pinned machine path also forms a lower target from
the first tabulated volume divided by the working duration before
iteration. This establishes the structural clamp. Native substep
fluxes and its exact low-flow acceptance sequence remain unobserved.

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
| Deep outlet holdout, recession and second pulse | 40 / 28 | 56.25 | 120.160 | -29.637 |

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

