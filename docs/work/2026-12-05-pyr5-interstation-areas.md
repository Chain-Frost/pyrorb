# PYR5 interstation-area routing

Follow-up to the reviewed #357 observed DESIGN and two-area implementation.
The 7.2 dummy gauges retain their own source and output identity. The
ordered reach and source bounds select each area's independent kc, m,
initial loss and continuing loss. The kernel accumulates local source
distances up to the corresponding gauge and carries the complete
upstream hydrograph forward. Branches must close within a local area.

Two authored, wet CMD 6.44 cases have three interstation areas and
parameters kc 2/8/3, m 0.8/0.9/1, IL 2/12/4 mm and CL 1/4/2 mm/h.
The serial case has local source distances 5/3, 10 and 9 km. The
branched case has local source distances 5/3, 10/6 and 9 km. Native
printed mean distances were 3.75/10.00/9.00 and 3.75/9.11/9.00 km.
Independent source signals cross both dummy gauges into a final outlet.

The reference implementation matches all 126 printed ordinates at the
native precision, together with the three peak magnitudes, physical peak
times and inclusive reported volumes in both cases. The native raw time
grid is 0.50–10.50 h and the physical elapsed grid is 0–10 h. Maximum error
over all sites is 4.97e-5 m³/s. The tests check ordered source memberships,
local distances, report station binding and complete grids. Source
transfers only remove machine-local absolute path prefixes from the PAR
and report files. Original report SHA-256 values follow.

- Serial: `35fcb68fc1c3b2b21a9da1f06b842538ef0eb5902e68565278d4c683ec0b2aff`
- Branched: `1c730efbde1fcf67ea17125062add12d0edca47673242f9fabf592ec84a88880`

CMD executable SHA-256 is
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Compiled ISA execution, actual gauges as area boundaries, branches across
area boundaries, other control combinations, generated workflows and
physical model acceptance remain open under #349/#114. The existing
file-backed CMD adapter now validates all native gauge labels and echoed
parameter rows in source order.
