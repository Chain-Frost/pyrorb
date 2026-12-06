# #411 direct interval-depth DESIGN STM

6 December 2026 · [#411](https://github.com/Chain-Frost/pyrorb/issues/411) ·
base `4d8967736eb2d05e6121ed679ab0617f4796ab12`

The normal STM reader dispatches the characterised `1,1,0,-99` DESIGN
header to the existing #250 decoder. Inspection exposes exact interval depths
and source record locations. Project import binds the uniform rainfall to the
ordered catchment subareas. Reopening checks the staged hash and retains the
interval depths, timestep, burst bounds, calculation horizon and persisted
engine. The independent engine passes the interval depths to its existing
prepared-rainfall solver. The [import guide](../PAR_PROJECTS.md) shows how to
persist `--engine python`.

| Check | Result |
| --- | --- |
| Original STM locators inspected | 26/26, from 19 distinct byte objects |
| Typed original STMs | 24/26 parsed and recovered byte-for-byte |
| Project import and reopen | 24/26 with unchanged original STMs and an authored CMD PAR/CATG companion |
| Original saved-project executions | 0 |
| Authored wet direct-depth execution | 1, through the normal CLI with stored `python/engineering-v1` |

The two refused locators both return `invalid` / `malformed_record` at line 36,
`Trailing records after the direct DESIGN rainfall depths`. Their trailing
blocks start with a numeric record followed by text and numeric records. The
available evidence leaves the role of those records unresolved. The importer
fails before staging either input. The original locator ledger and original
bytes remain private.

The authored wet witness used four half-hour interval depths, including an
internal zero, and a ten-increment calculation horizon. All 11 elapsed clocks
and discharge ordinates equal those of the equivalent percentage control.
The peak was 15.4821673525 m³/s. The `python-cmd` and `rorb-cmd` selections
returned `unsupported_feature` with `cmd_direct_depth_stm` and
`native_direct_depth_stm` respectively. No native process was launched.

Source and outside-checkout isolated wheel agreed on each of the 26 original
dispositions, typed storm values, source spans and the authored wet report
after accounting for the temporary project locator. Both runtimes ran on
Windows 10 (19045), CPython 3.14.6. The wheel SHA-256 is
`c95fbac650dafd73c1b4dab3916210664c5bb6545f217f4211f80ae2bc07c052`.
The package-code SHA-256 (v1) is
`631c5513b5e52faf721eadf80916821e545b39a1e212f34a21704298c2f00fc0`.

Local repository checks, Ruff lint and format checks and strict Pyright
passed. The non-native quality suite passed with 2,927 tests and 96 skips.
The installed wheel passed the 154 focused tests with five platform skips.
Full-index preflight verified 254 files and 50 cases. Fresh public CMD
reference comparison passed 50/50 printed hydrographs with 19,550 discharge
ordinates and 48 reporting-scalar passes. Two all-zero peak times remain
undefined. Complete source and installed-wheel case identities, Q series,
clocks, scalars and statuses agreed. The comparison report SHA-256 is
`1e6fbacc288bcbe67d9959abd251381d1bc52eb6ba15f1b483c01ee98cd5f318`.

[#413](https://github.com/Chain-Frost/pyrorb/issues/413) retains ownership of
the saved-PAR selector and effective settings. Its [evidence PR #416](https://github.com/Chain-Frost/pyrorb/pull/416)
reports 0/174 original saved PARs reaching the shared dependency binder.
All four direct-depth CATG/STM leads from #413 also bound and reopened in
source and wheel using authored CMD parameters with the unchanged CATG/STM
bytes. The CATGs have nine or ten subareas. Their original saved selectors
and original effective settings remain unverified. None of those pairs was
routed.

## Follow-up stack for direct observed DESIGN

The integration candidate preserves the heads of STM [#418](https://github.com/Chain-Frost/pyrorb/pull/418),
CATG [#415](https://github.com/Chain-Frost/pyrorb/pull/415) and the saved-PAR
evidence [#416](https://github.com/Chain-Frost/pyrorb/pull/416). #415 includes
its base [#406](https://github.com/Chain-Frost/pyrorb/pull/406). Review the
combined candidate independently of the earlier frozen #408 tree.

Both previously refused STMs contain three named tab-separated discharge
tables with 41 ordinates per gauge, covering inclusive increments 0–40.
Their candidate CATG is the same GE 6.45 byte object with three ordered
computational `7.1` print sites and a translated branch. The reader reuses the
observed hydrograph decoder and records the gauge clock separately from
the rainfall and routing grids. The staged CATG and STM bytes, observations
and selection survive project reopen.

All 26 selected STM locators inspect and reopen through the normal import
path. The 24 rainfall-only STMs use an authored CATG and PAR. The two
observed STMs use the original CATG and an authored CMD PAR. Source and
isolated wheel agree on each original disposition. The three associated
784-record mode-2 saved PAR candidates still return
`rorbwin_saved_par_deferred` before dependency binding. None establishes
the original effective routing or loss settings. The engine guards refuse
the direct observed DESIGN combination. #415's bounded CMD routing
evidence for weighted TEST and dummy-gauge DESIGN has its own scope.

One of the four earlier ordinary CATG/STM pairs was selected by maximum
wet interval depth and exercised with exact original CATG/STM bytes and
authored CMD settings. The `python/engineering-v1` attempt reported an
invalid negative/nonfinite routing target. The explicitly selected
`python/conservative-theta-64-v1` ran the same source grid and settings
with 101 discharge samples at one site and a peak of 1,023.4337475 m³/s.
No saved original project or native process was executed.

The composed source and tests at `a379e71d2c40dc63a3f0c71d2daf94a4f1b31322`
passed strict local quality on Windows 10 and CPython 3.14.6 with 2,979
passes and 96 skips. The installed wheel passed 270 targeted tests with
eight skips. The full index verified 254 files and 50 cases. Source and
wheel generated identical complete public CMD reports for all 50 cases
and 19,550 matched printed ordinates, with 48 scalar passes and two
undefined zero-flow peak times. The report SHA-256 is
`c4d1de37448da6be0835be86a0cf67ab60737b8d895f7c05245a4fd55fb1defd`.
The isolated wheel SHA-256 is
`621a30e535d35ec32ed2d8e5e8e3aa7e2b6d196cf128afe8a91605e6dd16f488`.
The package-code SHA-256 (v1) is
`fccb6ceec59f078172fe3492811dc3167ee3d193d3c97caa0ab0871dcb86f43b`.

## CMD 6.44 direct DESIGN execution

The installed `RORB_CMD.exe` matched SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The first bounded capture used one authored rainfall-only storm and the two
unedited original observed CATG/STM pairs. All used explicitly authored CMD
parameters (lumped kc 2, m 0.8, IL 2 mm and CL 1 mm/h). All three exited zero.
The old report reader refused the observed runs at their loss-table boundary
despite all six hydrograph columns being present. The updated reader verifies
the loss-table terminator against the ordered gauge headings. The normal
`rorb-cmd` project entry point then captured and verified all three cases.

The `python-cmd` reference implementation uses stored interval depths
directly. For the observed combination it uses the whole-catchment routing
coefficient, branch-ordered loss ownership, the staged loss tuple in area
one and zero losses in areas two and three. Three retained native comparisons
reproduced each full Q series at printed precision, including all actual
ordinates, the raw one-based clock and the aligned elapsed clock. The two
original observed cases gave 552 matching ordinates (6 × 46 × 2) and the
authored rainfall-only case gave 101. The two originals share the same
calculated hydrographs with these authored settings.

| Calculated column, both originals | Max / RMS Q error (m³/s) | Max / RMS Q error (% of CMD peak) | Signed peak difference (m³/s / %) | Signed trapezoidal volume difference (m³ / %) |
| --- | --- | --- | --- | --- |
| Hyd001 | 0.004663 / 0.002532 | 0.0003977 / 0.0002160 | −0.003379 / −0.0002882 | +26.107 / +0.0001024 |
| Hyd003 | 0.000497 / 0.000323 | 0.0001348 / 0.0000877 | −0.000275 / −0.0000746 | +7.099 / +0.0000478 |
| Hyd005 | 0.004979 / 0.003004 | 0.0002617 / 0.0001579 | +0.003130 / +0.0001645 | −17.957 / −0.0000346 |

First-peak indices aligned. The printed peak, peak time and native
inclusive volume tokens passed for the six series in each observed case.
The complete private source/isolated-wheel comparison receipts agreed.

A fourth, independently authored [three-gauge fixture](../../tests/fixtures/rorb/cmd644-gauging/translated-branch-direct-observed/native.out)
adds 126 printed Q ordinates and scalar checks without private source bytes.
The original report SHA-256 is
`d2797277647bf65e9da0bf7e8a43138455c1d02bc2ddd80948d176cb25a5ce4d`.
Removing the capture directory from the two file references produces report
SHA-256 `88c43f709773c5a5d6eda29f4be4af81da749d526c4be3ed551a87f5aa8804c9`.
The published CMD PAR uses relative fixture paths and preserves the captured
settings. The STM and reused authored CATG are byte-exact.

The three associated original RORBwin saves still have the 784-record
mode-2 `ARR2016 MCARR16` layout. No CMD PAR or original output reference
matching either STM was found in the retained archive (430 output headers
checked). Execution with authored settings qualifies this CMD profile and
leaves historical effective settings and saved-PAR import with #413.

Local quality on Windows 10 / CPython 3.14.6 passed with 2,980 tests and
96 skips. The isolated wheel passed 271 focused tests with eight skips.
The complete 50-case public CMD source and wheel reports were identical,
with 19,550 matched printed ordinates, 48 scalar passes and the two retained
undefined zero-flow peak times. The report SHA-256 is
`1cdcf22aadff1cd8beefdbb82b98edd95a7de39bb408746fd26fc378fba9ad44`.
The wheel SHA-256 is
`552569a401333032701ae3e24bc89a21fb1adc3b827d61274d714ba534e1dd3c`.
The package-code SHA-256 (v1) is
`50646e4c34efdd02e7eb5f503d49facbffcc584049baaef309b739e1b413234b`.
