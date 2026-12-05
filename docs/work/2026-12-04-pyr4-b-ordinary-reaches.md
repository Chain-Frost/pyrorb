# PYR4-B ordinary extended reaches

Issues [#333](https://github.com/Chain-Frost/pyrorb/issues/333), [#334](https://github.com/Chain-Frost/pyrorb/issues/334)
and [#335](https://github.com/Chain-Frost/pyrorb/issues/335) start from
`b177503c9be5e41467aafdc8d0696222d8ccadda`. [Roadmap coordination](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7388782355).

R1 section 2.2.3, Tables 2-2 and 5-2, and the South Creek DESIGN example section 10.4.2.1
specify the ordinary reach grammar and the relative-delay calculation. The
installed R1 PDF SHA-256 is `8faf7661a50aedf7c8dbc49511472913c63fa9341c0b73869e8fb35bb8267ed7`.
South Creek gives type-2 operands at 0.15% and a type-3 operand at 0.10%.
Its historical plain CAT also includes special storage and basin-design
controls, so the wet controls reuse those ordinary-reach operands in authored
CATG inputs. [Source register](../SOURCES.md).

| Type | Homogeneous header | Record after the control code | Delay factor |
| --- | --- | --- | --- |
| Natural | 1 | length, -99 | 1 |
| Excavated unlined | 2 | length, slope, -99 | 1 / (3 * slope^0.25) |
| Lined or piped | 3 | length, slope, -99 | 1 / (9 * slope^0.5) |
| Drowned | 4 | length, -99 | 0 |

Header 0 inserts the type immediately after each ordinary reach control code.
Lengths are in km. Slopes are in percent and the calculation clamps them
to 0.05% to 5%, preserving source tokens and the unclamped typed value. The
compatible runtime applies the factor to length / `dav`, then multiplies by
`kc`. `dav` uses area-weighted physical path lengths, including any drowned
reach. Type 4 copies discharge with zero storage at its own position in the
network. Zero-length natural reaches retain their existing terminal code-5 rule.

## Bounded CMD 6.44 observations

The Windows executable reported version 6.44 (12 March 2019), SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Five authored wet events used one ISA and burst, 0.25 h steps, 68 calculation
increments, weights 10/30/45/15, lumped `kc=2.5`, `m=0.8`, and zero IL/CL.
The [focused tests](../../tests/test_cmd_extended_reaches.py) give the computational
CATG and DESIGN inputs. The native PAR used absolute paths to those inputs.
Preliminary data-check outputs with zero effective routing parameters were
excluded. No new dry events were needed.

The mixed `dav` printed as 6.86 km for areas 2 and 3 km^2 and distances 10.4
and 4.5 km. Native relative delays in encounter order were 0.248, 0.000,
0.164 and 0.123. Candidate coefficient values were 0.61953360, 0,
0.40991247 and 0.30731565, consistent with the printed delays at the recorded
`kc`. Single-reach native delays were 0.536 (type 2), 0.351 (type 3) and
0.000 (type 4). The eight-reach slope case had `dav=8.50` km and native
delays 0.050, 0.091, 0.031, 0.034, 0.041, 0.064, 0.007 and 0.008. Both
types were exercised at 0.01%, 0.05%, 5% and 10%.

The maintained printed-precision and reporting-scalar comparators passed
414/414 ordinates and 18/18 scalars across the six sites. The native
`Inc/Time` tokens span 1 to 69 and 0.25 to 17.25 h. The candidate's elapsed grid
spans 0 to 17 h. Native labels and control positions bind the two mixed prints
to the drowned outlet before the source addition and the final lined outlet.
All first-peak offsets were zero. Inclusive reported volume was compared
separately from the physical trapezoidal volume below. Signed differences
are candidate minus CMD. Ordinate percentages use the CMD peak.

| Case and site | Max Q difference m^3/s (%) | RMS Q difference m^3/s (%) | Peak difference m^3/s (%) | Physical volume difference m^3 (%) |
| --- | ---: | ---: | ---: | ---: |
| Type 2 outlet | 4.9613e-5 (0.0006101) | 2.6754e-5 (0.0003290) | -1.5833e-5 (-0.0001947) | -0.00907 (-0.0000226) |
| Type 3 outlet | 4.9971e-5 (0.0004675) | 3.0769e-5 (0.0002879) | -5.043e-6 (-0.0000472) | +0.18169 (+0.0004538) |
| Type 4 outlet | 4.4656e-5 (0.0002233) | 7.807e-6 (0.0000390) | 0 (0) | +0.03976 (+0.0000994) |
| Mixed, before junction | 4.9548e-5 (0.0003989) | 2.8019e-5 (0.0002256) | +2.2008e-5 (+0.0001772) | -0.31919 (-0.0007972) |
| Mixed, outlet | 4.8436e-5 (0.0002491) | 3.1089e-5 (0.0001599) | -1.3651e-5 (-0.0000702) | +0.26438 (+0.0003622) |
| Slope bounds outlet | 4.7584e-5 (0.0003368) | 2.2826e-5 (0.0001616) | -3.5977e-5 (-0.0002547) | +0.14651 (+0.0003678) |

The independent candidate trapezoidal reach balance gave exact zero closure
and step residuals for both drowned transfers. Routed nonlinear reaches
retained finite residuals under the existing iterative solver. Maximum
absolute closure was 104.38 m^3 and maximum absolute step residual was
18.72 m^3 across these controls. Hidden native reach storage was unavailable
for direct continuity comparison.

| Case | Native report SHA-256 |
| --- | --- |
| Type 2 | `1afbcc1876753e3ff0d8fb4269cebdfa07030fe859dde09bb1ff433c15e6b61f` |
| Type 3 | `d0738e8daca8419bd551b6e7ef96ed00f05f4c762d2d3b73469660e27fe9ac16` |
| Type 4 | `58be9eb006a4dd95ce9ecc6f446895f0b803495d67b600ad3171f622cd4c89dc` |
| Mixed | `ef2ccf6f7a57a30e8563c8d780b2d685db49b79fa72a882e3fb8ad62553b01a4` |
| Slope bounds | `e1a46785aeaae274de58d7fe68db2bbe86215439939090150755dbd67785b85d` |

## Runtime and review boundaries

The existing reference and opt-in Numba implementations use the same
geometry. Tests exercise compiled versus reference flows, stored state,
site identities and routing metadata at `m=0.8` and `m=1`. The new native
comparisons cover `m=0.8`; the linear checks are software equivalence checks.

Imported extended CATG is preserved byte-for-byte and round-trips through the
typed project. The independent Python engine and edited CATG generation via the
pinned natural-only PyRomb ordered writer return explicit refusals. This slice
keeps the existing graphical dialect restrictions, including the GE 6.52 and
GE 6.45 background profiles. The public 50-case register remains the natural
regression population. Native wet originals, RORBwin equivalence and extended
physical acceptance remain open under #5/#92/#96/#197. The fresh authored native
receipts are available for independent review through PYR4-A.
