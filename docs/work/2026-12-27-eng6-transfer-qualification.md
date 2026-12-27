# ENG6 — authored transfer witness qualification

**Retained evidence only. Native CMD and RORBwin execution were paused.**

## Revisions and boundary

- PyRORB baseline: `ace6cfb5efc9e13dd4fd546e8f04debc2aa31f4b`.
- Measured PyRORB integration: `79e422c08fa99d2f345091e5487fb80e95cdef80` (source, clean checkout).
- PyRomb authored witnesses: `202732c1f7f2b7135595062820d8167366ca8bc3`; exact public donor revision: `32f97b36962e9e739c6bbe3f1013079b7d8448da`.
- Linux x86_64, CPython 3.12.16, NumPy 2.3.5, Numba 0.65.1.
- The existing PyRomb witness generator checks the eight donor Git blob IDs, preserves source PAR/STM bytes (area-free cases use the existing donor consumer parameter contract), and constructs 13 CATGs. All newly authored and donor inputs parse into equal typed run models.
- The existing PyRORB `assess_printed_parity` and `assess_cmd_deviation` compare complete matched-site series. The authored CATG, effective PAR/STM, original report, physical clock and complete output-series SHA-256s are in the [machine-readable receipt](2026-12-27-eng6-transfer-qualification.json).
- Receipt SHA-256: `4ec3193f8b52d92e33a16cb9b89056144f4c04e5786df8988bad1fc79c0bdc6a`.

## Execution and reporting

| Engine | Baseline computed / refused | ENG6 measured computed / refused |
| --- | ---: | ---: |
| `python-cmd` | 13 / 0 | 13 / 0 |
| `python` reference | 4 / 9 | 13 / 0 |
| `python` Numba reaches | Not measured in this cohort | 11 / 2 |

All executions returned `computed_unvalidated`, not scientific acceptance. The 13 candidate reference runs preserve the exact command order, 58 print/tap identities and 1,490 Q ordinates on the original physical grid (the native report clock is one increment ahead). All 13 prepared runs equal the fresh independent result. The 11 applicable independent compiled-reach results have identical print and diagnostic series, clocks and internal diagnostics to reference. The fixed-storage branch and standalone reservoir refuse compiled transfer execution explicitly; no fallback.

The original CMD engine retains all 58 complete full-precision output series unchanged from baseline and its 55 directly retained printed series (1,343 ordinates) meet the existing printed and integrated rounding bounds and first peak indices. The prescribed reservoir supplies only one retained outlet/49 printed values and its native one-based peak increment: the other three computed series are compared to the separately verified same-input CMD proxy, not presented as native observations.

## Numerical comparison with retained printed CMD

For each witness, the maxima below are over its available printed series; each absolute and percentage maximum may belong to a different site. Percentage ordinate errors are normalised by the reference series peak; peak and physical trapezoidal-volume percentages use the corresponding CMD reference. These are deviations, **not revised tolerances or acceptance bounds**.

| Case | Max absolute Q error m³/s / % | Max RMS m³/s / % | Max abs. peak error m³/s / % | Max abs. volume error m³ / % | First-peak offset |
| --- | ---: | ---: | ---: | ---: | ---: |
| area-free-branches | 4.98291e-05 / 0.00118693% | 3.08257e-05 / 0.000716503% | 3.96474e-05 / 0.000687593% | 0.540509 / 0.00111216% | 0 |
| area-free-nonlinear | 0.00424328 / 0.129772% | 0.0022168 / 0.0754476% | 0.00297179 / 0.101143% | 63.414 / 0.0939667% | 0 |
| area-free-reservoir | 0.0156323 / 0.408569% | 0.00492142 / 0.128628% | 0.00749122 / 0.195792% | 13.0384 / 0.0193059% | 0 |
| diversion--1 | 0.0145775 / 0.0780123% | 0.00621002 / 0.0509309% | 0.00611992 / 0.0443047% | 33.1848 / 0.0709672% | 0 |
| diversion-0 | 0.0189454 / 0.0897095% | 0.00927221 / 0.0439054% | 0.0128741 / 0.057314% | 49.4775 / 0.100276% | 0 |
| formula | 0.0213746 / 0.826706% | 0.0073281 / 0.297762% | 0.00395123 / 0.826706% | 25.8943 / 0.464802% | 0 |
| inflow | 0.0213746 / 0.0743986% | 0.00763597 / 0.0347896% | 0.014445 / 0.0662908% | 52.4381 / 0.076945% | 0 |
| isa-cross-boundary-inflow | 0.0425713 / 0.118841% | 0.0165054 / 0.0473883% | 0.0425713 / 0.103941% | 421.962 / 0.0721073% | 0 |
| lateral-count-exceeds-remaining | 0.0407365 / 0.12484% | 0.0147269 / 0.0569089% | 0.00851206 / 0.0372713% | 28.8881 / 0.0428541% | 0 |
| lateral-prescribed | 0.0407365 / 0.12484% | 0.0147269 / 0.0569089% | 0.00851206 / 0.0372713% | 28.8881 / 0.0428541% | 0 |
| silent-9 | 0.0148926 / 0.0683446% | 0.00758079 / 0.0347896% | 0.014445 / 0.0662908% | 52.4381 / 0.076945% | 0 |
| table-valid-in | 0.0504677 / 0.0894329% | 0.019017 / 0.0390404% | 0.0357452 / 0.0733821% | 127.113 / 0.0981706% | 0 |
| valid-out | 0.0213746 / 0.0743986% | 0.00763597 / 0.0374572% | 0.0143547 / 0.0716375% | 41.6636 / 0.0663844% | 0 |

Every directly available native first-peak index agrees. The formula case has the largest percentage ordinate/peak/RMS/volume deviations in this cohort, consistent with its established independent-engine baseline. The new prescribed reservoir has a 0.409% maximum ordinate difference against printed CMD; its physically integrated storage residual is measured separately below. The two lateral count witnesses have identical physical geometry/length-normalised transfer evaluations and candidate output values, despite retaining distinct original count declarations.

## Transfer and fixed-storage accounting

The report records the physical integral of each upstream/requested/actual/downstream transfer and local node residual, including both ends of every lateral reach. Stored diversion recovery is internal connectivity, not an external source. It must not be counted as new inflow. Independent manufactured tests separately exercise lateral shares, availability, intermediate storage, branch joins and cross-ISA allocation.

| Quantity | Maximum absolute residual |
| --- | ---: |
| Local transfer Q balance (25 records) | 0 m³/s |
| Local physical transfer volume balance | 1.45519e-11 m³ |
| Fixed-storage physical balance (2 records) | 4.07874e-09 m³ |

These balance checks distinguish local exchange accounting and fixed storage conservation from whole-network routing compatibility. They do not assert zero residual for the existing ordinary independent reach integrator or imply complete scientific qualification.

## Reproduction and remaining limits

Use the pinned PyRomb checkout (separate dependency, no circular CI) and the public donor fixture directory. The existing `tests/test_transfer_witnesses.py` verifies native print budgets and authored-versus-donor semantic identity. Historical pinned-reader refusal expectations must remain intact. The updated fork-local explicit current-reader opt-in will cover all 13 independent cases after the new PyRORB revision is available. The compact report records full-series hashes for source/installed comparison without adding duplicate donor hydrographs or another production runner.

No new native observations, installed-distribution qualification or independent engineering acceptance are claimed by this **source** receipt. Adaptive/fixed-profile exchange execution, unsupported compiled storage/translation combinations and event-generation applicability remain distinct from the supplied DESIGN transfer results.
