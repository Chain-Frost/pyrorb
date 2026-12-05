# PYR5 compiled interstation routing and physical balance

Numba applies each rainfall source's local initial and continuing loss
and each reach's local exponent using the existing network planner.
The nested branched, mixed lined/unlined, and terminal-storage witnesses
match the reference for all 231 physical and storage diagnostic ordinates,
clocks and identities. This covers dummy interstation gauging with
compact diagnostics. Distributed lateral flows, actual observed gauges
and multi-storage interstation networks remain open for compiled execution.

Two wet CMD 6.44 runs changed only the unlined reach's slope token from
0.15 to 0.15000000596046448 or 0.149999999. All three round to the same
binary32. Both reruns reproduce all 63 original native tokens, including
31.2558 m^3/s at the first gauge, elapsed 2.50 h (native clock 3.00 h).
The original report SHA-256 digests for the two variants are
`9dff4fd9bfcbfe06e57e08f23dbe79120d421a236017a5f454dd65aa2449422c` and
`718e5bbd6b26b7d30b21d3461e37cd461d8761f8669e8811ba2d87702bbf7bf6`.
Both runs used CMD 6.44 SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.

Evaluating the original CATG slope before the binary32 store can make
the original sample pass locally, but the spelling experiment supplied
no native support for that arithmetic change. Both Python backends
produce 31.25585174560547 m^3/s. The original print envelope of
0.00005 m^3/s and the adverse result remain in force.

## Physical-grid volume accounting

Trapezoidal integration uses the unrounded Python inlet/outlet and each
operation's own physical grid. Closure is outlet minus inlet plus
final minus initial stored volume. The native report captures printed
flow grids and inclusive scalar volumes; it provides no full storage
state trajectory for these operations.

| Witness and operation | Inlet (m^3) | Outlet (m^3) | Stored change (m^3) | Closure (m^3) | Largest step residual (m^3) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Terminal storage, linear special storage | 442366.699 | 380511.415 | 61855.285 | +0.001607 | 0.002850 |
| Mixed reaches, unlined reach 2 | 337911.624 | 337470.305 | 215.943 | -225.375882 | 80.033585 |
| Mixed reaches, natural nonlinear reach 3 | 666470.313 | 594250.825 | 72531.391 | +311.902249 | 255.239865 |
| Mixed reaches, lined reach 4 | 594250.825 | 580140.379 | 14030.498 | -79.948077 | 56.431458 |

The mixed network's two linear reaches each close within 0.003 m^3.
The largest relative nonlinear event residual is 0.067% of the
affected reach's integrated inlet. These solves accept a nonzero step
residual within their existing numerical budget. The check quantifies
physical volume accounting and leaves native internal-state and
substep continuity qualification open.

