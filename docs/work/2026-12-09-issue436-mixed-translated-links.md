# GE mixed translated links and the retained CMD wet case (9 December 2026)

[PyRORB #436](https://github.com/Chain-Frost/pyrorb/issues/436) serves the
[PyRomb mixed-reach writer](https://github.com/Chain-Frost/pyromb/pull/24).

## Graphical CATG source scope

The canonical reader accepts the bounded GE 6.45 authored and GE 6.52
native T F serial layouts in [the four captured files][editor]. Both
versions use mixed header 0, route natural, lined and drowned reaches,
and replace the interior unlined R2 with a −2 increment shift. Code 8 has
reach print flag 0, and code 18 has flag 1. Source spans retain the
directed B→C endpoints, the printed flag, and inactive R2 type 2,
2.100 km and 0.150% slope. The model has three routed reaches. The
authored outlet label is `Outlet`; the native computational and attached
outlet names are blank. Both retain the physical outlet binding. The
reader checks graph exhaustiveness, reach lengths and types, active
slopes, source area and native annotation IDs. No additional native
editor session was used.

## One retained headless CMD event

The [native CMD 6.44 receipt][cmd] records the exact GE 002 CATG, PAR,
STM and report identity. The public test fixtures preserve the synthetic
input bytes and the original retained CSV. This headless case **inserts**
+2 and −2 shifts while still routing all four reaches. Its topology
differs from the graphical replacement case above.

The reference backend matches all 345 ordinates at four printed decimal
places for the five mapped native columns over 69 rows. Hyd002 and Hyd003
are code 18 After and Before. They match the ordinary Hyd004 and Hyd001,
respectively, and are separated by two increments. The outlet is Hyd005.
The first peak index matches for all sites. The native table spans
0.25–17.25 h, and the elapsed axis spans 0–17 h. Native reported inclusive
volume is 4.00E+04 m³ at each site and stays separate from the physical
trapezoidal volume. Distances and relative delays match the native report
at its displayed precision. Total physical length is 10.40 km, and the
4.2 km drowned reach has zero relative delay.

| Native series | Max absolute Q difference (m³/s, % of CMD peak) | RMS Q difference (m³/s, % of CMD peak) | Signed peak difference (m³/s, %) | First-peak time (h) | Signed physical volume difference (m³, %) |
| --- | --- | --- | --- | ---: | --- |
| Hyd001, Hyd003 | 0.0000499543, 0.00036608% | 0.0000309063, 0.00022649% | −0.0000480469, −0.00035210% | 1.50 | +0.149928, +0.00037507% |
| Hyd002, Hyd004 | 0.0000499543, 0.00036608% | 0.0000309063, 0.00022649% | −0.0000480469, −0.00035210% | 1.00 | +0.161384, +0.00040373% |
| Hyd005 | 0.0000499588, 0.00041682% | 0.0000295797, 0.00024679% | +0.0000176376, +0.00014716% | 1.00 | −0.060062, −0.00015027% |

The PyRORB reach balance audit found horizon residuals −16.21, −10.22,
−3.83 and 0.00 m³ in route order, with maximum absolute step residuals
17.76, 4.39, 9.79 and 0.00 m³. End-of-horizon storage states were
0.1463, 0.2056, 0.1736 and 0.0 m³. The original native report does not
supply comparable reach states. Numerical evidence is limited to the
retained headless case. The compiled implementation explicitly returns
`cmd_compiled_translation`, and graphical replacement still needs its
own solver qualification.

## Software verification

Windows CPython 3.14.6. Ruff and strict Pyright passed. The focused suite
passed 335 tests from source and an isolated installed wheel, with five
skips for the optional compiled dependency, archived settings checkout
and Windows symlink permission. The ordinary public regression index
verified 254 files and 50 cases. The complete fresh source and installed
50-case CMD reports match, including the two retained undefined
zero-flow peak times.

- Wheel SHA-256 `9464c9539b5d534d69a0753bb452e849f0d3b645e2ea8e9ae01721cb993c6183`
- Package implementation `package-code-v1-sha256:05507da2cd2c9a373e271c9a345bf5ea23dc7e1a5eb63de910919199df7f31ac`
- Complete source and installed report SHA-256
  `b693576f45425b57decaceebe1fe9137d46a122d32b49f71572a4eba1d5af2ec`

[editor]: https://github.com/Chain-Frost/pyromb/tree/76491d6b915107c6ae7f0d7d7f29089ed27eec0c/documentation/evidence/romb1-i-translated-links
[cmd]: https://github.com/Chain-Frost/pyromb/blob/79181af51ecb7348e7d1377f0da5f16fbc0f446f/documentation/romb1-i-native-reaches.md

## Integration review, 20 December 2026

Review of [#443](https://github.com/Chain-Frost/pyrorb/pull/443) at
`80c10cb13eb897881d0e5c8513dd470cb1cf4c64` reproduced a GE 6.45 regression
against main `00ef176785b60cd5bcdb2add67c728959f9234d2`. An inserted
shift immediately after the first route selected the replacement parser
even when every graphical reach still had a route. The correction retains
ordinary print and reach validation when the counts match. Tests cover
inserted codes 8 and 18 in a four-reach branched drawing, including refusal
of a conflicting graphical translation flag.

Two input errors also escaped the reader's typed diagnostic contract.
Noncanonical mixed-link node identifiers and negative graphical transfer
coefficients a, c or d now yield line-specific unsupported format errors.
The signed threshold b remains available under the existing contract.

On Linux CPython 3.12.16, the 267 GE tests passed from source and from
an isolated wheel installation outside the checkout. Ruff 0.16.6 and
strict Pyright 1.1.414 passed on the four changed Python files.
Wheel SHA-256 `7c5041cbbc2e27d4753dc6c85bf6997ff90507f76a71c4f58f323928eef157b9`.
No fresh native process ran. The existing numerical scope is unchanged.
