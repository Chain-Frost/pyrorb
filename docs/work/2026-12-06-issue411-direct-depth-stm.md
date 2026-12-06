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
