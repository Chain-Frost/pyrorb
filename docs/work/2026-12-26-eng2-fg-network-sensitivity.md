# ENG2-F/G — controlled flow-scale attribution and timestep sensitivity (26 December 2026)

Refs #4, #103, #197, #451, #471 and integration #482. Base `ce3a7650074f8f055371edf946bf769c8c3b1601` (local exact tree `726fe58741ba436a8e4591ec6fc12fb60b5160c7`). [The preceding original-network comparison](2026-12-26-engineering-retained-discrepancy.md) remains authoritative for its frozen population. These additional authored engineering kernel controls are not original events, new native observations, a new comparison runner, general acceptance tolerances, or a native-defect determination.

## Two branches and one downstream reach

The executable [test](../../tests/test_engineering_network_sensitivity.py) uses two dyadic piecewise-linear source hydrographs, 32 samples, base step 0.25 h and common exponent 0.8, routing coefficients 0.5, 0.75, 0.625 in computational order. The CMD-compatible ordinary-reach solver is used as an offline secondary numerical reference; input and junction storage precision follow the existing kernel. This tests selected kernels in an authored three-reach control, not general full-project engine acceptance. Rainfall losses and original-network ISA geometry are deliberately excluded. At fixed source scales 2, 15, 110, 1000 and 10000, the downstream peak bands are approximately 1, 10, 100, 1000 and 12000 m³/s. All five comparison clocks and first-peak indices align; no zero-denominator case was included.

| Proxy peak m³/s | Engineering signed peak Δ m³/s | Peak Δ % | Max ordinate Δ m³/s | Max ordinate Δ / proxy peak % | RMS / proxy peak % | Physical volume Δ m³ | Volume Δ % |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.058708 | +0.001825 | +0.172349 | 0.001825 | 0.172349 | 0.086683 | −5.933 | −0.082096 |
| 10.719667 | +0.008415 | +0.078502 | 0.012506 | 0.116663 | 0.063607 | −56.710 | −0.103580 |
| 102.154442 | +0.020577 | +0.020143 | 0.075513 | 0.073921 | 0.028356 | +20.886 | +0.005196 |
| 1037.691162 | +0.683662 | +0.065883 | 0.683662 | 0.065883 | 0.021641 | +2926.967 | +0.080124 |
| 12078.502930 | +1.453536 | +0.012034 | 9.872166 | 0.081733 | 0.027247 | +26698.028 | +0.073074 |

All comparisons use full-grid trapezoid volume, not native inclusive reported volume. Independent signed event balance (outlet − source + change in storage) equals actual accepted root residuals × seconds, floor target correction × seconds and signed junction volume rounding. At this step neither engine has a floor correction. The dry-start active candidate residual sum is not a general treatment of skipped-step prior residuals; only executed candidates are counted.

| Proxy peak m³/s | CMD root contribution m³ | Junction addition m³ | CMD balance m³ |
| ---: | ---: | ---: | ---: |
| 1.058708 | +11.350061 | −0.000049 | +11.350012 |
| 10.719667 | +68.387372 | +0.000714 | +68.388086 |
| 102.154442 | −1.741892 | +0.000488 | −1.741404 |
| 1037.691162 | −2904.265852 | −0.040985 | −2904.306837 |
| 12078.502930 | −26673.816581 | −0.555375 | −26674.371956 |

Accepted root residuals dominate the *balance* here, not necessarily every ordinate; no native internal state is asserted. Engineering physical balance on the base grid is between −1.69e−10 and +6.63e−6 m³. Signed integrated volume difference is not itself closure error; retained end storage differs.

## Timestep sensitivity

Refine the same piecewise-linear source flux and physical horizon by factors 2, 4, 8 and 16; no rainfall re-sampling or changed losses. The source integrals remain exactly equal on the dyadic grid. Strict engineering routing conserves flux/storage at every refinement within the numerical control and all selected successive common-grid max-Q differences shrink by a factor under 0.5. Actual sampled peak locations change as grids refine, so compare common physical times for grid differences. No claim of universal convergence order.

| Proxy peak m³/s | Engineering base to 16× refined peak Δ m³/s | Peak Δ / base engineering peak % | Max difference on common base grid m³/s |
| ---: | ---: | ---: | ---: |
| 1.058708 | +0.008817 | +0.8313 | 0.023321 |
| 10.719667 | +0.259297 | +2.4170 | 0.302931 |
| 102.154442 | −1.118360 | −1.0946 | 3.165024 |
| 1037.691162 | +37.321087 | +3.5942 | 44.965253 |
| 12078.502930 | −364.479217 | −3.0172 | 532.376710 |

In these particular authored controls the sampling/discretisation effect is larger than the same-grid engineering-vs-compatible difference. This is not a materiality threshold for real designs. A separate 1-hour base pulse at scale 1000 refuses strict negative-target routing. Explicit floor compatibility yields physical closure imbalance +15,143.535801 m³, independently computed floor +15,143.535798 m³, and peak 1311.809706 m³/s. Strict 16× refinement preserves the same 14,625,000 m³ source integral, closure 5.18e−6 m³ and peak 1230.224939 m³/s. The peak difference combines timestep and floor, so may not be assigned to floor alone. Preserve the existing fail-closed strict path; no automatic profile/timestep substitution and no new warning claiming a CMD defect.

## Exceptional original M17 custody

The earlier M17 finding remains unresolved. Re-read the exact private pinned qualification at `d421ce9f3eecbf5e308650e3625a9c1f361c904f` (within [existing private receipt](https://github.com/Chain-Frost/runoff-routing-investigations/tree/d421ce9f3eecbf5e308650e3625a9c1f361c904f/evidence/issue197-ge649-qualification-20261206)). The two-active-ISA plan identifies all three exact input SHA-256s. Compared the pinned and current private main `42d9445e1eeaa40b385ab1d90c79590ae5324d68` recursive inventories: 343 named STM/PAR files in each, identical 270 unique Git blob identities, no additional candidate by blob identity and none bearing the exact frozen input hash as its path. The qualification preserves hashes and previously matched Q but not exact authored input bytes in that receipt. This bounded inventory check is not an exhaustive search of other historical branches, compressed payloads or local custody. No input reconstruction, substitute run, new native job or raw private bytes disclosed.

Remaining gate (#197/#103): when authorised exact input custody is available, recover the original two-active-ISA authored CATG/STM/PAR bytes, verify against `native_two_isa_plan.inputs`, reproduce both offline implementations at all 50 physical sites/1,050 ordinates and trace first causal per-reach/state divergence. If unavailable, retain unresolved classification. Native execution and timing remain paused under #451. No native defect warning is justified now.

## Verification

11 new controls, 67 focused tests including existing ordinary attribution/engineering/reach controls, Linux CPython 3.12.16, Ruff and strict Pyright. Independent reviewer replayed all 11 controls, checked balance, floor, junction and same-clock refinement, and confirmed scope cautions. No production arithmetic changes, no native execution, no tolerance/golden changes. Exact integrated source/wheel/hosted validation remains ENG2-H's responsibility.
