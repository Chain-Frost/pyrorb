# PYR5 mixed special storage, external flow and routing controls

Two authored rainfall-backed cases used local CMD 6.44, SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The exact unsanitized report identities and native printed scalar tokens
are in the existing-style focused test fixture. Both cases use a 0.25 h
step, m=0.8 and kc=1.

The first witness adds prescribed inflow before a linear storage and
removes separately prescribed outflow after a natural reach. A second
tabulated storage consumes the remaining channel flow. Ten published
native series independently expose both transfers, both storage inflows
and outflows and the two physical sites. The second witness puts an
unlined reach and a forward code-18 shift after a linear special
storage. Its six native series include both storage and translation
diagnostics. Each backend matches every printed discharge sample (272
ordinates), the first peak, physical time, inclusive reported volume and
trapezoidal volume at the printed resolution. Largest absolute Q
difference across these witnesses is 4.99e-5 m³/s.

The reference and Numba hydraulic paths execute the same ordered
controls and retain the same compact diagnostic series. Compiled
storage combinations use concentrated channel flow and forward shift
controls, with existing per-operation hydraulic kernels. Distributed
I/O in a compiled storage network and backward compiled shifts remain
unqualified. No change is made to the native CLI adapter or to
interstation controls.

For the retained single-reservoir event with prepared geometry, an
isolated Windows CPython 3.14.6 microcheck measured median Numba event
times of 0.123 ms on the PYR4 special-storage shortcut, 0.380 ms with
the initial shared traversal, and 0.144 ms after reusing the already
stored first prescribed or recovered transfer as the running flow.
Each result uses three 50-event samples after warm-up. This measures
the affected prescribed-flow path; it does not change the ordinary
network planner or the earlier programme benchmark.
