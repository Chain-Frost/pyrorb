# Median preburst and complete-storm ARR preparation

**Date:** 30 November 2026. **Scope:** owner-directed deterministic workflow
[#272](https://github.com/Chain-Frost/pyrorb/issues/272), with the complete-storm
software distinction from [#273](https://github.com/Chain-Frost/pyrorb/issues/273).
**Status at preparation:** implemented, independently reviewed and locally verified;
PR quality and authorised integration remain separate. No merge or release.

Branch: `feat/arr-median-complete-preburst-272`, stacked on canonical namespace
PR #270 at `1f64672f960da08e994e9e21e6939f34a2f806c0`. The final commit and PR receipt
belong in #272. Existing PY-G #241 coordination, PY-F integration and RT-D downstream
ownership remain in place; this adds no rainfall runner or numerical engine.

## Verified RORB treatment

The retained [R2–R4 native record](2026-11-14-s6-r2-r4-loss-preburst.md) identifies
RORBwin 6.52 executable SHA-256
`0ca65bcef548f26a5f9bceda6c99ed4f545a9498b61c93aa59a00400732d1aea`.
Corrected R4b prepends two rainfall increments containing 6.58 mm to a 24-hour,
121.85 mm burst. The complete storm is 26 increments and 128.43 mm; storm IL remains
21 mm and CL 2 mm/h. Native rainfall-excess output follows application of those
losses to the complete supplied rainfall. This is retained execution evidence,
not a new native run or a claim that every native mode defaults to median preburst.

The [R5 default-pattern record](2026-11-14-s6-r5-default-preburst.md) and
[controlled loss experiment](2026-11-14-s6-controlled-loss-kernel.md) remain distinct.
Their original precision failures, timing limits and source identities are unchanged.
[HARC maintainer guidance](https://harc.com.au/forums/topic/version-6-41-pre-burst-incorporation/)
distinguishes preburst depths from temporal patterns and identifies GSAM/Jordan
defaults for supported durations. Median depth alone does not provide a temporal
profile; no native pattern ordinates are inferred here.

The existing four original combined-preburst CMD fixtures and comparator are reused.
Their retained gap/physical-site admission states are not promoted by these tests.

## Delivered behavior

- Within the required design `loss` object, omitted mode now selects
  `legacy_complete_storm`; omitted preburst percentile resolves to **50** for all
  supported ARR preburst modes. Explicit 10/25/50/75/90 choices remain available.
- Complete storms require an ARR2016 TXT source, an explicit exported-depth or
  ratio-times-areal-burst basis, and a declared timestep/profile. The common selector
  still requires valid source storm-loss fields even when project losses are used.
- Full project IL/CL is the new mode's default loss source; explicit
  `storm_loss_source="arr"` selects ARR losses. Source and effective values are
  separately recorded. Existing explicit `project_il_cl` and reduced-burst modes
  preserve their meanings and persisted replay.
- Positive preburst is gross rainfall ahead of the burst. The selected engine
  applies storm losses once and retains loss/routing state across the boundary.
  PB greater than IL is valid; no clamp, sample omission or second IL subtraction.
  A genuinely selected zero PB creates no artificial prefix.
- The existing event overlay accepts the already validated `pattern_basis` and
  `preburst_bins` model fields. The complete clock, rainfall horizon and dry routing
  tail survive `.events.json` replay.
- `build_design_tuflow_rainfall(result, event_id)` sends the prepared represented
  gross series and exact integer-second edges to the existing STEPPED writer.
  No source reread, ARF reapplication or loss calculation occurs during export.
  Represented-versus-intended rainfall residuals and exact represented totals are
  recorded; engine binary storage and TUFLOW loss timing remain separate.
- CLI resolution is printed before calculation. Effective JSON, readable text and
  compact CSV columns expose percentile/defaulting, depth/ratio/basis, source hashes
  and source versions, profile, storm/burst-loss basis and excess handling. Full
  metadata/profile arrays are stored once per event, not on every CSV ordinate.

The existing six output destinations and exclusive-create safeguards are preserved.
The new [synthetic example](../../examples/arr-complete-storm-config.json),
[ARR guide](../ARR_DESIGN_BATCH.md) and [TUFLOW guide](../TUFLOW_RAINFALL_EXPORT.md)
describe the supported path. The legacy example remains an explicit no-preburst option.

## Validation and artifact identity

Environment: Linux x86-64, CPython **3.14.10**, Ruff **0.16.6**, Pyright **1.1.414**,
pytest **9.2.0**. Development dependencies and the approved optional CATG writer
were installed from the unchanged repository requirements. Public reader fixtures
were checked out at `4535ff86ea978666b990748d72d927695be2158c`.

| Check | Observed result |
| --- | --- |
| Repository hygiene | 718 files checked, zero errors, including the final receipt/navigation |
| Whole-repository Ruff lint/format | Passed; 380 files formatted |
| Whole-repository strict Pyright | Zero errors/warnings |
| Full non-native/non-benchmark source suite | 2,029 passed, four explained skips |
| Final provenance/export-focused source checks | 110 passed, zero skips |
| Installed-wheel affected modules and retained scalar regressions | 241 passed, zero skips, imported outside the checkout under `-I` |
| Fresh source and installed-wheel CMD probe | All 50 complete per-case reports identical; 19,550 printed ordinates pass; 48 scalar passes and two retained undefined zero-flow peak-time incompletes |
| Installed-wheel authenticated full-index preflight | 50 eligible cases, 254 indexed files verified, complete |
| Wheel and sdist | Built successfully; canonical `pyrorb` namespace/typed marker present, legacy package absent |
| Runnable complete-storm CLI example | 10/10 prepared and routed; resolved median printed before calculation |
| Independent code/scientific reviews | No remaining blocking findings after provenance/total corrections |

The four full-suite skips are three optional-Numba checks (Numba not installed) and
one Windows `cmd.exe`/`where.exe` integration check. No native executable, Monte Carlo
study or performance benchmark was run. Initial public-reader fixture skips were
resolved by the pinned checkout before the full suite and installed checks.

The full source suite preceded the final compact source-version/ratio reporting
additions; those final additions passed the focused source suite, installed suite,
whole-repository lint/type checks and fresh complete source/wheel comparison.
PR CI supplies the exact-commit full quality gate; it is not predeclared passed here.

- Package-code identity:
  `package-code-v1-sha256:36bd3dec41918982d575a50c039122b4789fae28c0ad830db349b3764e3ca059`.
- Wheel SHA-256:
  `9e924d710096dc84da48c8f7e9fbf0d91a8f5da81f96b29c70a36b072e4d098f`.
- Sdist SHA-256:
  `b0b958779419d4a4d180c5844ce40a7b2e49970d1cbb97c8c3c9a6b45debbc7c`.
- Both complete fresh CMD JSON reports SHA-256:
  `44e4deef6cd97e645b862bfade250344003966af2825f1e6b3a9d9d633a282bb`.
- Independently reviewed production blob:
  `bb77e3034f1baf998d54d1c5edbd0d49b672965a`; focused test blob:
  `5bcc31fff6ff805f11beecb96236dc73173aca40`.

Artifacts qualify the package code, not a package publication. Existing native
fixture bytes, reference outputs and tolerances remain unchanged.

## Remaining responsibilities and limits

The new complete-storm path is bounded to supported deterministic Python engines
and published-decimal preparation. Native/written-depth preparation remains
explicitly restricted to the existing `project_il_cl` profile. Actual native default
patterns, fresh generated-event native equivalence, TUFLOW numerical equivalence,
broader physical acceptance and Monte Carlo loss-sampling treatment are not certified.

The existing experimental partial-step CL helper is not called by this workflow.
The synthetic 30-minute `[7, 0, 1.2, 10.8]` gross case with IL 3 and CL 2 gives
`[3, 0, 0.2, 9.8]` excess under the existing CMD full-bin contract; this independently
tests early preburst excess and persistent state through a dry gap.

#273 retains its separate native/Monte Carlo qualification requirements. Frozen
#148 PB=0 inputs, sample identities and authorised study boundaries are unchanged.
The integration owner must retain the canonical #270 dependency and inspect final
PR CI before seeking authorised merge. Downstream owners adopt the eventual
published API within their existing work; this change does not modify their repos.
