# PYR9 reporting and calibration review

The starting point was [#457](https://github.com/Chain-Frost/pyrorb/pull/457) at `f110c32d9838919f19c8a444be3e71fb6d82025a`. The deterministic reporting issues also affect [v26.12.20.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.20.1). The calibration issues concern the subsequent PYR8 integration.

## What to check before adopting a result

| Finding | Reproduction | Required result |
| --- | --- | --- |
| A01 | Exchange the saved 60 and 120 minute hydrographs while retaining their volume records. The original summary changed both selected durations from 60 to 120 minutes. | Mark inconsistent members incomplete and withhold the affected selections. |
| A02 | Shorten a five-hour calculation to two hours or halve the timestep in the routed records. Keep the prepared event unchanged. | Refuse the inconsistent clock even when the routed series, counts and volumes agree with one another. |
| A03 | Present 20 mm at 60/40 as direct 12 and 8 mm intervals, or rescale relative weights. | Reject the repeated forcing across calibration events, holdouts and combined studies. |
| A04 | Score another report's reversed print order with 10 to 1 site weights. | Reject the foreign result. Each report independently selects Kc 4 in the synthetic control. |

The volume check detects inconsistent records. It cannot authenticate a hydrograph and volume changed together. Preserve original inputs and provenance. For existing studies, rerun the [summary](../ARR_DETERMINISTIC_RESULTS.md) from the paired full-precision files. Review the [holdout records](../CALIBRATION_WORKFLOW.md) and [site weights](../MULTI_SITE.md) before interpreting a calibration.

## Verification scope

Run the existing ARR design and summary tests, multi-event, multi-site and calibration study tests, and the public CMD comparator from source and the installed wheel. The comparator uses retained observations. It does not launch RORB. Keep native selection [#152](https://github.com/Chain-Frost/pyrorb/issues/152), broader calibration [#117](https://github.com/Chain-Frost/pyrorb/issues/117), [#451](https://github.com/Chain-Frost/pyrorb/issues/451) and the final software MVP decision separate.

The checkout cleanup normalises only three historical Markdown documents to LF. The CI label change describes the full 50-case probe. The retained 36-case subset and all fixture bytes stay unchanged.
