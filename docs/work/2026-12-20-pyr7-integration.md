# PYR7 workflow integration and release checks

[Roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1) tracks the candidate
on `integration/pyr7-workflows`. The release baseline is [v26.12.8.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.8.1),
main `00ef176785b60cd5bcdb2add67c728959f9234d2`, tree
`1c26477455d12b0ae4cb980d86e0351a7516f096`. New APIs below require the
integration branch or a later release containing it.

## How to choose a workflow

| Input | Action | Limit |
| --- | --- | --- |
| A catchment with no adopted Kc | [Estimate and explicitly adopt Kc](../REGIONAL_KC.md) using regional area or distance relationships (#431, #445). | Select the region and confirm applicability. The four relationships require m = 0.8. |
| One measured event, external observations and a DESIGN rainfall project | [Search fixed Kc, IL, CL and m](2026-12-20-pyr7-c-calibration.md) against a hydrograph, peak or volume (#435, #448). | One physical print, lumped Kc, one ISA and one burst. Retain all failed trials and select a result explicitly. |
| A separate storm on the same model | Carry only the selected routing into the new event. [Integration test](../../tests/test_pyr7_workflow.py) deliberately uses the second-ranked result and the new storm's losses. | The example establishes replay and isolation. Engineering validation needs independent observations. |
| An adopted two-station FIT model | [Apply routing to TEST and DESIGN](2026-12-20-pyr7-d-fit-adoption.md) with checked station identities (#432, #446). | TEST balances losses against its event. DESIGN needs explicit losses and an already compatible template. |
| Imported generated ensemble or MC | [Save, edit, relocate and regenerate](2026-12-20-issue433-saved-projects.md) using the five pinned inputs (#433, #449). | Opt-in project schema 4. Keep schemas 1–3 and existing saved sampling contracts. |
| An independent gauge or regional frequency curve | [Compare annual flow estimates](../FFA_COMPARISON.md) with deterministic medians or MC curves (#434, #447). | Keep durations, policies and incomplete populations separate. Rainfall AEP alignment is diagnostic. Fit distributions externally. |

## Reader and source dispositions

Reader integration commit `7a4852c788fbe9af6d10b06889f144736dc4cb4b`
has #443 and #439–442 as parents and the unchanged #443 tree
`a9c82d7ab4527c4378195698978e84625ad2819e`. #444 then restores ordinary
inserted shifts on fully routed GE 6.45 networks and classifies malformed
transfer coefficients and mixed-link identifiers. Keep [graphical replacement
and headless insertion evidence](2026-12-09-issue436-mixed-translated-links.md)
separate. The default engine and the existing optional writer pin stay unchanged.

| Issue | Merged baseline outcome | Remaining boundary |
| --- | --- | --- |
| #410 | [36/36 combined storms](2026-12-06-issue410-combined-stm.md) imported. | Automatic generation and spatial science remain with #323 and #273. |
| #411 | [26/26 direct storms](2026-12-06-issue411-direct-depth-stm.md) inspect and reopen. | Authored effective settings do not recover missing historical ones. |
| #412 | [Six storage locators](2026-12-06-issue412-graphical-storage.md) with 5,784 matched wet ordinates. | The pipe-only original retains its accepted native rejection. Additional editor layouts are #438. |
| #197 | [46 runnable original CATGs](2026-12-06-original-catg-combined.md) and one accepted rejection. | Controlled wet inputs preserve separate event provenance. |
| #144 / #413 | #430 delivered all 128 native-completed saved PARs. Retain the 42 missing dependencies and four native refusals. | Wider versions and generation modes require specific evidence. Keep the long-duration captured storm dependency. |

## Independent check of the published baseline

[Main quality](https://github.com/Chain-Frost/pyrorb/actions/runs/48037054885)
and [publisher](https://github.com/Chain-Frost/pyrorb/actions/runs/48038800092)
succeeded. Both [index](https://pypi.org/pypi/pyrorb/26.12.8.1/json) digests
matched the downloaded archives. All 96 package files agreed with the
Git blobs in both archives. All 101 wheel RECORD entries were checked.

| Object | SHA-256 |
| --- | --- |
| Published wheel | `cd91f88b09839d3e28008e61cd23e38e50cd472863f779a18f7abd336e59b80a` |
| Published sdist | `0ab459c1a788dcf9eca57ac0d0c894f3be7d88be131d8c8be8d80cdee8c58126` |
| Package code v1 | `46b1bf3ba7fafca9c3d459dd87bd700dd426b86b5b47795005767f161d89e569` |
| Source and installed public CMD report | `1a2efc51188738fc723ce007aaffd761c5c2743ec492a5fec488458d61e26a18` |

On Linux x86-64 CPython 3.12.16 the installed target was verified outside
the checkout using verify_installed_wheel. The public index checked 254
files and 50 cases. Fresh python-cmd source and wheel reports agreed byte
for byte with 50 printed passes, 48 reporting passes and two incomplete
zero-flow peak times. The deterministic example prepared 20/20 events.
Four compiled checks passed with Numba 0.65.1. The initial import tests
lacked the optional writer. Repeating the batch and PAR groups with
pinned PyRomb ecd5caa4 yielded 112 passes and one optional Numba skip.
These results apply to the published baseline only.

## Acceptance checklist for #10 and #213

1. Verify all selected component heads are ancestors, or document the
   specific reviewed reconciliation. Check the integrated diff and CI
   on the final SHA. Component runs with a redundant PyArrow cast stop
   before qualification. The shared correction is `e1567248`.
2. Record current source and wheel tests, package fingerprint, wheel hash,
   complete ordinary report equivalence, example replay and refusal checks
   against the integration PR. Retain skips and adverse evidence.
3. Resolve any independent review findings. Keep [one local handoff](2026-12-20-pyr7-local.md)
   for #407 and evidence-dependent Windows work. No fresh executable runs
   were made in this integration. Exclude unqualified profiles from claims.
4. Owner selects the final scope and approves integration and release.
   Preserve component ancestry in the merge. Verify post-merge quality,
   publisher outcome and independent consumption of the selected archives
   before designating a final MVP. Publication alone cannot close #9,
   #103, #150 or #228.
