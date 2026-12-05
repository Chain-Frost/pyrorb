# PYR4-H gauging stations and interstation areas

Starting main `b177503c9be5e41467aafdc8d0696222d8ccadda`. Scope is two bounded controls under [#348](https://github.com/Chain-Frost/pyrorb/issues/348) and [#349](https://github.com/Chain-Frost/pyrorb/issues/349). Numerical review and integration remain with the coordinator.

## Observed DESIGN comparison (#348)

Reviewed R1 §§2.3.4, 3.3.3, 4.2 and Table 5-2 items 7–9, R2 CMD parameter instructions, #114, #117 and the existing #251 canonical report reader. R1 puts the real gauge name and discharge in STM item 9. The CATG 7.1 line takes no following location record. This slice admits one terminal 7.1 in a legacy natural-reach RORB_GE 002 vector, with one supplied DESIGN pattern and one observed hydrograph. The typed input retains the source ordinates in m³/s including the part beyond the calculation horizon. File-backed imports can reproduce original bytes. Edited CATG export is unsupported by the pinned PyRomb renderer.

A locally installed Windows RORB_CMD 6.44, SHA-256 `10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`, ran the synthetic two-source chain. The gauge is the full catchment outlet immediately downstream of the 6 km reach. Areas A and B are 3 and 7 km², with 40 and 65 mm depth. The observation is synthetic and runs from increments 2 through 22 at 0.5 h, inclusive. The calculation runs from 0 through 20. The original report retains inputs, effective loss/routing, observed/calculated columns, peak, clock, volume, centroid, lags and its own errors. The portable focused test compares all 42 discharge samples, both peaks, both physical peak times and both native inclusive volumes to their printed intervals. Calculated peak is 34.93 m³/s at physical 2.50 h versus the observation's 12.00 m³/s at 3.50 h. The native table's raw clocks for those peaks are 3.00 h and 4.00 h. Both original clock tokens and correct physical timestamps are accessible through the native adapter. Full observation input is retained separately from the padded, horizon-clipped actual column. Centroid, lag and fit-error statistics are available in the retained native report. PyRORB emits the ordinate comparison and does not calculate those statistics.

The focused [synthetic witness](../../tests/fixtures/rorb/cmd644-gauging/observed-design/) is separate from the maintained 50-case campaign. Its native report SHA-256 is `09754d2d70f212576689f3dcb7cb5604a22de3d106321f02f676117465c09c9e`. The native probe used the same column-11 PAR values as the labelled fixture, with blanks in the first ten columns. The live product native adapter also completed with `print_1 → Hyd001` and the source-bound actual column `Hyd002`. Observation input used for this comparison is authored and does not provide calibration or scientific model acceptance.

The three native STM keywords were tested independently. DESIGN retained supplied IL/CL of 2 mm and 1 mm/h. FIT and TEST were both accepted by CMD for one supplied recorded-pattern form and reported a 25.83 mm/h fitted CL, with matching Q pairs between them at printed precision. The FIT and TEST native report hashes were `573ba915a5509d1c875101066d4bf766efff824e8f4dfb04f6bfdc2fee115967` and `c78f09a4b5f62a7b8153d19ae749d02f9acff49df3f5f5018a6e5bcb43e2f746`. Both modes remain explicitly unsupported in PyRORB. The test does not characterise other fitting profiles, optimisation or independent testing with fixed losses. Generated native batches remain outside this comparison slice. Broader workflows remain under #114 and #117.


## Distributed DESIGN comparison (#349)

The [synthetic two-area witness](../../tests/fixtures/rorb/cmd644-gauging/dummy-design/) uses a natural serial vector `1, 2, 7.2, 2, 5, 7`. CMD consumes the next physical CATG record as the 7.2 location name. The STM stays single-pluviograph and single-burst. The PAR supplies `F` for the lumped-kc flag, two kc/m pairs and two IL/CL pairs in interstation order. Together the gauge and catchment outlet bound two nonempty areas. The gauge exposes the upstream hydrograph and passes it unchanged into downstream operations. The downstream source adds its own rainfall excess after the boundary.

| ISA | Sources and reaches in encounter order | Local distances and mean | kc / m | IL / CL |
| --- | --- | --- | --- | --- |
| 1, above Dummy Gauge | A (3 km?), B (5 km?), reaches 1?2 | 5 and 3 km, mean 3.75 km | 2 / 1 | 2 mm / 1 mm/h |
| 2, to catchment outlet | C (7 km?), reaches 3?4 | 10 km, mean 10 km | 8 / 1 | 12 mm / 4 mm/h |

CMD reports the three whole-catchment distances 15, 13 and 10 km, whole-catchment mean 12 km and interstation factors 3.200 and 1.200. Within each area the reach length divided by the local mean sets the relative coefficient with that area's kc. The four resulting coefficients are approximately 1.066667, 1.6, 4.8 and 3.2 hours. The native subarea/area rows, local mean distances, effective parameters, rainfall/excess tables and two independently named output columns tie the binding to the original solver execution. For this witness the first source in the downstream area has zero first-bin excess while the upstream sources are already wet.

| Native column | Peak, m?/s | Physical peak hour | Inclusive reported volume, m? | Max / RMS error versus printed CMD Q, m?/s | Physical trapezoid difference, m? |
| --- | --- | --- | --- | --- | --- |
| Hyd001, Dummy Gauge | 29.34 | 2.00 | 3.36E+05 | 0.0000461 / 0.0000278 | ?0.103 (?0.0000306%) |
| Hyd002, Outlet | 15.55 | 6.50 | 3.85E+05 | 0.0000493 / 0.0000260 | +0.091 (+0.0000243%) |

The focused test checks all 42 Q samples, both peaks, peak times and the reported inclusive-volume intervals. Peak indices agree at both stations. Peak differences against the printed Q maxima are +0.0000331 m?/s (+0.000113%) and ?0.000000645 m?/s (?0.00000415%). The full native report, SHA-256 `22bea3051f5ccb64fb0a7db71f5d4a4d66407b648aa8c2ad2455db8b7a63b7a8`, also retains centroid and lag rows. The native report comes from a direct launch with the same column-11 values as the labelled PAR fixture. A separate product-native launch from a file-backed project verified the staged PAR, echoed parameter rows and physical site labels, retaining original raw clock tokens.

The reference python-cmd backend and file-backed rorb-cmd accept this bounded 7.2 profile. Compiled execution, the independent engineering engine, edited CATG export, generated native event packages, lumped kc with distributed losses, more than two areas, branches across a boundary, non-linear distributed routing and multi-pluviograph/burst variants remain outside this slice. The native model's unprinted internal storage states are unavailable for direct comparison. Broader #114, #117 and #5 acceptance remains open.

## Observation workflow boundary (PYR4-A review correction)

Code 7.1 remains a single source-bound DESIGN comparison via the normal project-run API. The calculated and actual series retain their original labels, physical clock and distinct identities. Generated design, project batches and Monte Carlo execution explicitly reject projects containing this observation before routing or opening an MC ledger. This avoids counting an actual series as a simulated print or frequency member. The bounded 7.2 dummy-station profile and ordinary projects are unchanged. No new native evidence was needed.
