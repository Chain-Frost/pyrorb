# PYR4-G routing diagnostics and selected raw rainfall excess

Base `b177503c9be5e41467aafdc8d0696222d8ccadda`. Scope [#350](https://github.com/Chain-Frost/pyrorb/issues/350)
and [#353](https://github.com/Chain-Frost/pyrorb/issues/353), with [#91](https://github.com/Chain-Frost/pyrorb/issues/91),
[#197](https://github.com/Chain-Frost/pyrorb/issues/197) and [#5](https://github.com/Chain-Frost/pyrorb/issues/5) open.
The source references are [R1 §4.2, §9.1, Tables 4-1 and 9-2, and R3 §1.4, Table 1-1](../SOURCES.md).
The manual describes the operations and conventional headings. R3 describes contextual RORBwin names when drawing
names exist, including source/reach names for codes 11/12 and reach names for 15. The pinned CMD trial establishes
which columns actually occur and in what order.

## CMD 6.44 wet control

The executable banner identifies version 6.44, updated 12 March 2019. Executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The authored implicit-natural network runs source A, adds B, stores that branch, runs C, combines C with the
stored A+B branch, routes the combined flow, and prints the outlet. The areas are 5, 13 and 29 km² and the
source depths are 19, 37 and 64 mm. Reach lengths are 2, 3, 4 and 1 km. The supplied storm uses five
weights 8, 21, 44, 16 and 11%, 60 intervals of 0.5 h, `kc=10`, `m=0.8`, IL 2 mm, CL 1 mm/h.
The paired CMD run replaces 12/14/15 with ordinary 2/4/5. Both returned zero and generated complete reports.
The authored source vector is exercised in [the focused tests](../../tests/test_routing_diagnostic_outputs.py).

| Native ordinal | Physical quantity | PyRORB binding | Peak index | Signed peak difference m³/s (% of printed peak) | Physical volume difference % |
| --- | --- | --- | ---: | ---: | ---: |
| Hyd001 | Before B adds its source flow | Code 12, area_2 upstream | 5 | −0.0000207 (−0.000425%) | −0.000769 |
| Hyd002 | Unrouted B excess flow | Code 12, area_2 excess | 3 | −0.000325 (−0.000285%) | +0.0000979 |
| Hyd003 | Reach 2 downstream | Code 12, reach_2 downstream | 5 | +0.0000227 (+0.0000829%) | −0.0000799 |
| Hyd004 | Reach 2 upstream after A+B addition | Code 12, reach_2 upstream | 3 | −0.0000312 (−0.0000268%) | +0.001325 |
| Hyd005 | Running branch C before the confluence | Code 14, running, area_3 | 5 | −0.000120 (−0.000116%) | −0.0000556 |
| Hyd006 | Stored branch A+B before the confluence | Code 14, stored, area_1 and area_2 | 5 | +0.0000227 (+0.0000829%) | −0.0000799 |
| Hyd007 | Reach 4 downstream | Code 15, reach_4 downstream | 6 | +0.000122 (+0.000109%) | +0.000259 |
| Hyd008 | Reach 4 upstream | Code 15, reach_4 upstream | 5 | +0.000408 (+0.000310%) | −0.000113 |
| Hyd009 | Ordinary named outlet | Code 7, print_1 | 6 | +0.000122 (+0.000109%) | +0.000259 |

All **549/549 diagnostic-run ordinates** and **27/27 reporting scalars** pass their original printed
intervals. The ordinary run passes **61/61 and 3/3**. Its outlet equals the diagnostic run's outlet
as original printed tokens and as bit-exact candidate Q. All nine first peak indices agree.
The maximum absolute ordinate difference is 0.000498 m³/s across the two runs.
The full local record retains individual ordinates, signed and percentage differences, max/RMS errors normalised
by the printed peak, physical trapezoidal volumes, and separate native inclusive volume scalar verdicts.
Native table labels are Inc 1–61, Time 0.50–30.50 h. Model elapsed time is 0–30 h. Native peak-time
scalars match the elapsed grid. Both source clocks are retained in the evidence.

CATG SHA-256 diagnostics `74c3c04333fc1169db90b13318ba75bc3a798b13638a0036097353b27951e95d`,
ordinary `45b598f7ab702341993e57cab81cd8caa10080d5e86f14db53ddfe195c604d75`.
Shared STM `e413d9e76d2514e1952963f3569e3a7f2cb081dbe0e5891a9c196364170beb0a`.
Native report hashes respectively `faf2261a24bc22431e4580512114f9e150350bd2d95c3669c84499969f34de74`
and `072686e06ee0e4f7650775ba15abdca1b714c8864035ca0964c06c66ee004096`.
The effective CMD parameter files, reports, and full comparison records are retained locally.

## RORBwin raw excess

The earlier R0 capture inventory was rechecked against every recorded member. The RORBwin 6.52 executable has SHA-256
`0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
The original source node has ordinary print **0** and raw excess **1**. Its terminal has ordinary print **70**
and raw excess **0**. The vector has only ordinary codes 1 and 7. The selected source consumes the next
computational source and raw excess is its completely unrouted flux in **m³/s**. The original CSV has column
`Subarea SYNTHETIC_A`, 201 rows with a leading zero, and one-based Inc/Time one interval ahead of the
physical hydrograph clock. Computational source order comes from the vector and bound drawing IDs.
The R0 raw CSV `9c14e6d021a6dc75b0f04eee203327debcdb3fb29e083fc8d128fd26ea052e62` passes
**201/201** printed intervals and all raw clock pairs against the CMD-compatible loss projection.
The largest raw difference is 0.00004961 m³/s. The first peak index is 8 in both series, signed peak difference
+0.00001948%, and trapezoidal volume difference +0.00000528%. See the [original timing receipt](2026-11-14-s6-r0-timing-r1-arf.md).

The third local CMD run used the original R0 flagged CATG
`189bc5d27f9dddbbdf9d555fa3fb0b79137dd54c9c5d06f4f9a5b02c62b3dc09` and effective STM
`ff90f21587dc63d208487af0c2237ecbd70068b20f2480c6184f723a67ed5779` at the verified original
zero losses and routing settings. Its ordinary report
`4458d5f0f9382af8d94558f6b3b9fc871bd79b4f352e8a1e3f9184d90b9c167f` passes 201/201 and 3/3.
It produced only one Hyd column and no excess CSV. The raw CSV convention is a RORBwin feature.
The PyRORB export carries an explicit PyRORB banner and uses the selected Python-CMD loss method.
Multiple selected columns are exercised with authored sources and use a stable computational-order suffix.
Native multiple-column spellings and nonzero-loss 6.52 equivalence remain unqualified.

## Product and coordination

Use the normal `python-cmd` project API and batch CLI. `EngineOutcome.diagnostic_flows` carries the
typed control order, source/reach or branch membership and physical grid. Native legend and raw clocks
remain available through the canonical readers. `EngineOutcome.raw_rainfall_excess` carries selected
source IDs, names, order, units and full values. `ProjectBatchReport.to_raw_excess_csv(event_ordinal)`
renders the separate export. Batch output writes `PREFIX_excess.csv` for one event or
`PREFIX_<event ordinal>_excess.csv` for a batch, with the same exclusive-create protections as the
ordinary outputs. Compact Monte Carlo execution omits these additional projections.

Codes 12/14/15 are supported for the reference Python-CMD pervious implicit-natural IL/CL profile.
The selected executable adapter, compiled backend, independent engineering engine, explicit reach
types and RORBwin contextual routing report bindings are outside the qualified software scope.
Unchanged original CATG bytes can be retained. Edited diagnostic or selected-excess CATG writing
requires a renderer with explicit support. Wider code 11 remains #91. PYR4-C–F can extend the
ordered diagnostic flow and canonical report contracts for their own evidenced state boundaries.
Their calculations and independent qualification stay with the corresponding workpacks.

## Verification

Windows 10 build 19045, CPython 3.14.6, Ruff 0.16.6 and strict Pyright.
Focused source and isolated installed-wheel suites each passed 157 tests.
The wheel SHA-256 is `3299603bca8507308dc9b1b68b265904fd3639814265f08f88a75987164a24d5`.
Source and wheel report package fingerprint
`package-code-v1-sha256:f923a9888f36bbbf469d13fe1e6a62d79c616ee72527e8e3ee42b63501913ef0`.
Both paths ran outside the source checkout with `-I` and a resolved package-origin assertion.
The installed full index verified all 254 files. Complete source/wheel 50-case reports are byte-identical,
with 19,550 original ordinates, 48 reporting-scalar passes and two expected undefined zero-flow times.
The complete extended-case evidence also agrees after excluding the package import locator.
Independent review and composition with the other PYR4 branches remain due.
