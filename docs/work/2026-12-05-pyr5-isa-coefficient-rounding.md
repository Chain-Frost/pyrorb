# PYR5 interstation coefficient stores

Follow-up to #382 and #386 on #349. The two reference cases use CMD
6.44 executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.

The native layout normalises a stored, reach-type-adjusted effective
length by the whole-catchment mean distance. It separately stores the
interstation area scale, computed from the whole-catchment and local
area-weighted distance, before routing. It multiplies those two stored
factors and the local routing coefficient, then stores the product.
A direct local length-to-distance ratio is equivalent in real
arithmetic, but the calculation has a different rounding sequence.
Applying the stored stages to natural reaches matters too, including
the natural reach immediately upstream of the earlier discrepancy.

Use the existing ordered source membership for physical distances.
For interstation geometry, accumulate the local area and weighted
distance with single-precision stores, evaluate the local mean before
the area scale is stored, and keep the whole-catchment relative delay
available for reporting. The ordinary lumped-routing calculations
are unchanged. Only the established interstation numerical path is
affected.

The original mixed-reach grid now matches 63/63, up from 62/63. At
elapsed 2.50 h / native clock 3.00 h the first gauge is
31.255847930908203 m^3/s against native 31.2558 m^3/s and its original
0.00005 m^3/s half-unit. The high-flow linear discriminator now
matches 63/63, up from 60/63. It retains the original wet storm,
reach types, slopes and gauge positions. The linear case sets each
routing exponent to 1 and scales each area by the same factor of 50.
The fixture binds the original native report identities and preserves
each printed token's actual precision.

| Witness and site | Max / RMS Q error (m^3/s) | Max / RMS (% native peak) | Signed peak change (m^3/s, %) | Signed trapezoid volume change (m^3, %) | Elapsed peak (h) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mixed reaches, gauge 1 | 0.000047931 / 0.000030937 | 0.00008391 / 0.00005416 | +0.00002917, +0.00005106 | +0.17173, +0.00005089 | 2.00 |
| Mixed reaches, gauge 2 | 0.000048880 / 0.000031573 | 0.00014162 / 0.00009147 | +0.00002173, +0.00006295 | +0.09225, +0.00001590 | 3.00 |
| Mixed reaches, outlet | 0.000042871 / 0.000026596 | 0.00017524 / 0.00010871 | -0.00001837, -0.00007510 | -0.12768, -0.00002277 | 5.50 |
| Linear discriminator, gauge 1 | 0.00488770 / 0.00269652 | 0.00023603 / 0.00013022 | +0.00220703, +0.00010658 | +32.03370, +0.00018964 | 2.00 |
| Linear discriminator, gauge 2 | 0.00486816 / 0.00274625 | 0.00041786 / 0.00023572 | +0.00173828, +0.00014920 | -6.08325, -0.00002386 | 4.00 |
| Linear discriminator, outlet | 0.00045898 / 0.00028869 | 0.00004780 / 0.00003006 | -0.00022900, -0.00002385 | -3.68611, -0.00001565 | 6.50 |

Both backends agree on the complete calculation series. Native printed
peak values, elapsed first-peak times and inclusive reported volumes
match independently of the physical trapezoid comparisons. This
resolves the two retained mixed-reach comparisons. It does not
establish native internal storage-state or nonlinear substep continuity.

