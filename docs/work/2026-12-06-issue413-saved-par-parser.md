# RORBwin saved-PAR parser for #413

6 December 2026. Candidate based on main `b82cab1968159ce2f400a423f26c8f07a57152ff`.
See [saved-project issue #413](https://github.com/Chain-Frost/pyrorb/issues/413)
and the [PAR workflow](../PAR_PROJECTS.md#read-only-arr2016-candidate-inspection).

The canonical reader decodes records 21–515 as 495 ordered pairs with two
ten-character columns per record. It preserves original bytes, record numbers
and exact tokens, including literal `NaN` placeholders adjacent to numeric
fields. The numeric view of a placeholder is `None`. The reader also exposes
the raw header controls, saved selector tokens and candidate references. The
CLI can emit the available raw records with `inspect-par --source-fields`.

## Qualification

All 174 original locators passed their archive-entry CRC and source SHA-256
checks. Source and isolated wheel produced identical per-locator results.
The 172 known layouts yielded 85,140 pairs, including 35,096 literal `NaN`
fields. Two signatures remain unknown. Every locator preserved its prior
import disposition. Nine still fail the supplied-DESIGN selector check at
record 14, and 163 recognised layouts have unverified active settings.
The original runnable saved-project count remains **0/174**.

The existing bounded supplied-DESIGN profiles continue to pass their
import, reopen and selected-engine software checks. No original saved
project was executed or numerically qualified in this slice. To advance
#413, corroborate selector activity, the active CATG/STM and effective
routing/loss values together for one unchanged wet project with retained
input closure. A structurally decoded record supplies a candidate value.

Windows 10, CPython 3.14.6. Wheel SHA-256
`3d1b1abc40e9186ea2b02da52d1645fc330e3f38cd5c5d741ce4befaba7bdcc5`.
Package code SHA-256
`440c2e8207e390c4178c7c044c4197c961f4e11afda459410e614f0e3d2d2d1f`.
Public CMD preflight verified 254 files and 50 cases. The complete source and
isolated-wheel reports matched across all 50 cases, with 50 printed passes,
48 scalar passes and two incomplete scalar cases. These are public CMD
regression results for the existing engine and inputs.
