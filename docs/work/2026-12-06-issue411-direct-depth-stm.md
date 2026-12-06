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
