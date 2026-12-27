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

## Capability and execution boundary (ENG6)

| Family | Before | ENG6 reference | ENG6 compiled reaches |
| --- | --- | --- | --- |
| Concentrated controls 9/19 | One prescribed or formula, rainfall-fed natural DESIGN | Multiple prescribed/formula/table, finite table domain | Supported without storage or translation |
| Distributed transfer | Refused | Physical-length shares at both ends of each remaining reach; capped count, -1 all remaining; local withdrawal limits | Supported without storage or translation |
| Diversion/recovery | Refused | Direction 0/-1, stored branch identities, prior-reference checks, one physical recovery per diverted ID; external inflow templates reusable and counted as separate external exchanges | Same supported subset |
| Area-free and branched network | Refused | Empty rainfall sources; relative reach delay = effective length, reported average distance 0.0 is an internal no-area sentinel | Supported without storage or translation |
| ISA and storage interactions | Transfers refused | Supplied dummy-gauge ISA layout; bounded parametric and free-weir storage; linear area-free mixed storage | ISA yes; storage refused |
| Translation interactions | Transfers refused | Bounded source-admitted reference layouts; existing combined parametric storage/translation refusal retained | Refused |
| Prepared individual supplied events | One exchange | Reused immutable geometry and lateral plan; fresh prescribed grids and saved flows | Same bounded scope |
| Observed/FIT/TEST, generated/batch/MC, fixed/adaptive conservative routing with transfers | Refused | Refused (no silent fallback); proper interval-flux exchanges and accounting still require implementation | Refused |

The distributed plan uses full physical length, not delay factors. The flag-2
positive inflow template witness represents two separate external additions;
a physically diverted branch (direction 0 or -1) cannot be reintroduced
twice or used as a withdrawal template. Invalid table extrapolation, invalid
or duplicate IDs, overlaps and empty lateral populations refuse explicitly.
Native compatibility beyond the retained cases and general whole-system
conservation are unassessed. Neither CMD arithmetic nor default selection changed.

## Performance (shared cloud host, observational)

CPython 3.12.16, AMD EPYC 9V74 reported, nine visible logical CPUs,
Numba 0.65.1. Prepared chain, 3 or 90 unit-length reaches, kc = n/3,
192 quarter-hour calculation increments, one 30-mm 10/30/40/20 storm,
zero losses. Transfer variant adds one all-remaining distributed prescribed
series (0,2,3,1,0 m³/s) immediately after the first source reach.
Median of seven warmed complete numerical-result computations; setup and
first-call JIT excluded from medians (first compiled call about 1.86 s in
the nonlinear run). No end-to-end CLI or MC claim.

| Exponent / reaches | Ordinary baseline reference / Numba (ms) | ENG6 ordinary reference / Numba (ms) | ENG6 transfer reference / Numba (ms) |
| --- | ---: | ---: | ---: |
| 1 / 3 | 0.381 / 0.079 | 0.388 / 0.055 | 0.360 / 0.181 |
| 1 / 90 | 10.398 / 0.933 | 7.460 / 0.909 | 14.771 / 7.505 |
| 0.8 / 3 | not timed | 2.795 / 0.232 | 2.896 / 0.450 |
| 0.8 / 90 | not timed | explicit nonconvergence (both) | 85.025 / 15.722 |

The larger ordinary nonlinear case was refused by both implementations;
it is not treated as a throughput pass. Compiled transfer execution reuses
the existing reach kernel with the shared reference control traversal;
the ordinary packed fast path is unchanged, while tuple conversion at
complex controls remains a potential optimisation. Timings are noisy
shared-host observations, not a new performance gate.

## Independent engineering review

An independent high-reasoning review found and the integration corrected:
(1) repeated physical diversion recovery might create water; (2) the
direct low-level area-free API accepted invalid losses/wet-start channel
forcing; (3) lateral diagnostic serialization copied immutable vectors.
Additional adversarial zero-storage cases verified full 3,600 m³ conservation
through a physical 1,080 m³ lateral recovery, a 6,480 m³ outlet with two
disjoint lateral declarations, and separate accounting of reused positive
inflow templates. Regression tests now enforce invalid duplicate recovery,
area-free input constraints, nested IDs, local and whole-system manufactured
balances. Existing storage-only wet-start equilibrium remains supported.

The initial ENG6 PR #493 was based on ace6cfb5; PYR13 #491 merged during
delivery. Its writer vendoring, history retirement, workflow and evidence
index changes are retained in the reconciled candidate. ENG5 #492 was
still open at the first reconciliation; its adaptive-only optimisation
does not in itself qualify transfer interval-flux physics.

### Reconciliation with merged ENG5

ENG5 #492 subsequently merged at `2ccc2513c4d121216b6800d3b8dec68a64628417`.
The reviewed ENG6 head `9e8a7a01535c5f870cf14f11ed19ccd060ee70f1`
merged cleanly with that main revision, retaining both sets of compiled
checks and the explicit refusal of transfers in adaptive/conservative mode.
Fresh execution of the same 13 authored witnesses at the combined tree
produced the identical complete report SHA-256
`553de9cb8c4a793ce102637f7f922b31135d7509eaba57f89899dca1a77d494d`.
Ruff and targeted strict Pyright passed. Hosted quality and exact-head review
are required on the reconciled candidate before merge. No native runs were made.

ENG7 compiled interval weights #495 then merged at
`7f886c3118d214540f2fb4afe21a64f666da7c48`. The second reconciliation
again applied cleanly, retaining the compiled-weight tests alongside the
ENG6 and ENG5 checks. The full 13-witness output remained byte-identical to
the above SHA-256. No transfer or CMD algorithm changes were required;
whole-candidate CI must run on this updated integration tree.
