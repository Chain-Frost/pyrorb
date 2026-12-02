# #295 — direct float64 engineering forcing (Assignment A, first tranche)

## Implementation and scope

Base: `a1bbe5530e758b11a8607b8ea53c433033520c98`.
Measured code: `4eb9c13dc901d335818e07f39c9e289cb93f8e50`, tree
`ab89f1616dbc735186614d7b588e0f1a9ae9a213`.
Package subtree: `4a0c1a5adc61f40fa4a72bc051c77b23c09aaffa`.

The prior #301 research adapter reconstructs Decimal tokens and the
independent solver reconstructs rainfall from weights and a total.
An immutable in-memory prepared-bin input now passes the actual
binary64 gross increments to the existing engineering solver/batch.
Existing supplied Storm percentage operations, loss implementation and
routing equations are unchanged. The bridge retains the complete
preburst prefix, dry gap and burst in order, without applying losses.
The caller must bind the original grid, source population and matching
prepared geometry.

The existing effective-record adapter exposes a research-only direct
engineering event from the verified binary64 result, original full IL,
fixed CL, grid and dry tail. The float64 materialiser no longer
constructs unused Decimal ARF terms. Request-local caches reuse exact
immutable preburst source metadata and TP-token validation; computed
prefix tokens retain exact reconstructed-string verification without
unnecessary Decimal parsing. Varying AEP arithmetic is still evaluated
per event. Changed source tokens, boolean clocks and prefix tampering
are refused. Historical schema 3/4 contracts, production gates,
CMD arithmetic and the default engine are unchanged.

## Validation

Prospective limits: #295 comment 7298540849, as clarified by the owner
in comments 7303546231 and 7305500911. Machine-precision loss-boundary
classification differences are not by themselves an engineering
admission blocker. Retain the five raw class changes in #303 (including
one event-zero change); do not clip rainfall or introduce shadow
Decimal arithmetic. Three previously represented boundary cases pass
the direct-bin regression controls. The 61 previously authored
numerical routing refusals remain adverse evidence; this work does not
claim to resolve them.

Direct clone failed because the local environment could not resolve
github.com. Recovered the qualified #301 source distribution from
GitHub Actions artifact 15532329803 (archive SHA256
`b85336317f4efc70b1f6c437828665b5bcbce4e4c15946b454fddeeded697368`),
applied the exact candidate patches, and verified the complete 90-blob
package tree against authenticated GitHub. Linux, Python 3.13.5, AMD
EPYC 9V74, one worker; development build 0.0.0.dev0.

Focused source tests: 289 passed; same 289 tests against the isolated
installed wheel outside the checkout. Tests:

```text
tests/test_single_storm.py
tests/test_engineering_batch.py
tests/test_float64_engineering_forcing.py
tests/test_arr_float64.py
tests/test_arr_preparation_dispatch.py
tests/test_mc_float64_research.py
tests/test_mc_fixed_arr_cell.py
tests/test_mc_effective_decode.py
tests/test_monte_carlo_bridge.py
tests/test_monte_carlo_ifd_reuse.py
tests/test_preparation_contract.py
```

Local wheel built using pip wheel --no-deps --no-build-isolation
--no-cache-dir; SHA256
`533c2b03ac015645e382114fa76af0ac3ab40db24d9916bf4426101c59e99e54`.
Installed wheel identity verified; source and installed implementation
identity identical:
`package-code-v1-sha256:c93763bd6978a652444c21f13266568547dc8b991aa817e74cf866085e1f9c5f`.

CI runs 46790671241 and 46791530825 failed Ruff lint and formatting,
respectively; fixes included in measured code. Run 46792738332 at
the measured head is the applicable ordinary PR quality run. At
inspection, strict checks, source CMD 36-case regression, independent
Python/CMD diagnostic, build, namespace, outside-checkout installation
and installed MVP reports succeeded; remaining installed/compiled
CMD checks were not yet complete. No fresh native execution.

## Matched saved-plan control

Reuse the existing benchmark_mc_execution.py fixture materialisation
helpers and frozen baseline manifest; do not change the fixture,
seed, draw order or weights. Plan SHA256
`796397ee9c7cdb8101eb875467dcd952a8a51ebd4bd2437d49cded919e3e8e34`;
samples SHA256
`34cf9189dc6dffd2f482a2b98ce1dcfe36fa0e3149f5de91675c7fc699e7445d`.

For each of the three existing 256-event saved-plan variants, run
prepare_saved_sample_plan (including validation/write), separately
validate_effective_request collecting all records, convert Decimal
records through resolve_effective_model and _validated_solver_inputs
or verified float64 records through research_engineering_event, then
run_explicit_batch with the same prepared catchment. Serialize the
complete dataclass results as sorted-key JSON with allow_nan=False.
Three repetitions per profile; alternate execution order; fresh output
paths; compare every ordered record's sample ID, TP ordinal, AEP,
gross depth, storm IL and exact probability weight. This is a matched
preparation-to-explicit-engineering-output workload, NOT a production
MC ledger/replay run. The timed interval excludes interpreter import,
plan generation and the independent comparator; no JIT. It includes
the actual output write. Same linear geometry for both arms:
2 km², pervious, 3 km reach, kc=0.5, m=1, source and print controls.

All 768 paired events completed with computed_unvalidated status.
No changed zero peaks, wet/dry bins, first-peak indices, or statuses.
Max full-hydrograph absolute difference 3.552713678800501e-15 m³/s;
max ordinate difference / event peak 7.599664636567125e-16;
max peak difference 3.552713678800501e-15 m³/s;
max physical integrated volume difference 2.1827872842550278e-11 m³;
max excess difference 7.105427357601002e-15 mm.

For the linear reach, integrate source and outlet by trapezoidal rule
on the unchanged clock, compute source volume independently from
excess × 2000 m³/mm, and terminal storage from 3600 × 0.5 × Q.
Maximum source-volume closure discrepancy 7.275957614183426e-12 m³;
maximum absolute continuity residual over both arms
1.3528733688872308e-11 m³ (max relative 4.047228916738282e-16);
max terminal-storage difference 2.8421709430404007e-13 m³.
Full-output JSON and effective request hashes repeat exactly within
each profile across all six source/installed executions per variant.

| Variant | Frozen Decimal request SHA256 |
| --- | --- |
| No PB | 03624dd7ea7c8367525b4b82b3678057a34823496c5724770f7da2cbfc7d2e77 |
| Exported depth | b39d35f924a9ab773b3ed606560e783a41530431422bcc44fc089a573892296e |
| Ratio | 80234e25e6f5f85e4cade5cf728a4164bcbaa5f85e58a94542abdff833851a9d |

| Variant | Decimal full-output SHA256 | Float64 full-output SHA256 |
| --- | --- | --- |
| No PB | 01f17cf64e98454f755accb8d7c36dbb22994f40f66ee7d802f02afda30215f8 | 8abf43aa9b34f5a7974ba02fca625731dbc546e652ed538cfa4496cf2ec35f15 |
| Exported depth | 97300f3f7e6a7a658b10b34b8d5964c2594d6a0cb41ed0b11243176da0bfffa7 | 8c78989fac3ed794281c4db629b54eeebdbf70f62f319920f384b6b520c195cb |
| Ratio | 14a93d203c91d330257c5fcf47347063e62bbf507910acde53b4f2a44883dc04 | f1b8047b4ad167f965907c2bd415f49a786be5269469c16fb1ab96f41a306986 |

## Timing

Median milliseconds per 256 events; totals are medians of elapsed
intervals, not sums of separate phase medians.

| Runtime | Variant | Arithmetic | Prepare/write | Revalidate | Adapt | Route | Serialize/write | Total |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Source | No PB | Decimal | 57.698 | 11.359 | 14.229 | 2.361 | 3.334 | 88.149 |
| Source | No PB | Float64 | 60.485 | 18.764 | 1.932 | 1.924 | 3.663 | 91.290 |
| Source | Exported | Decimal | 69.320 | 15.763 | 15.509 | 3.521 | 3.992 | 106.365 |
| Source | Exported | Float64 | 68.777 | 21.813 | 1.802 | 2.175 | 4.306 | 99.341 |
| Source | Ratio | Decimal | 75.621 | 15.767 | 18.550 | 3.480 | 4.375 | 117.893 |
| Source | Ratio | Float64 | 78.664 | 25.466 | 1.967 | 2.860 | 5.009 | 112.517 |
| Wheel | No PB | Decimal | 61.015 | 13.985 | 13.810 | 2.959 | 4.176 | 95.782 |
| Wheel | No PB | Float64 | 59.852 | 21.043 | 2.020 | 2.378 | 4.281 | 91.255 |
| Wheel | Exported | Decimal | 64.713 | 15.145 | 16.220 | 3.377 | 4.275 | 104.985 |
| Wheel | Exported | Float64 | 66.905 | 22.000 | 1.923 | 2.318 | 4.954 | 100.523 |
| Wheel | Ratio | Decimal | 70.859 | 15.079 | 18.115 | 3.380 | 4.379 | 111.298 |
| Wheel | Ratio | Float64 | 72.246 | 25.776 | 1.872 | 2.699 | 4.527 | 106.304 |

Wheel median elapsed savings: 4.7%, 4.3%, 4.5%; source: -3.6%,
6.6%, 4.6%, respectively. Small timings and overlapping trial ranges
do not establish a universal performance improvement. Direct event
adaptation is approximately 7–10 times faster; reconstruction and
validation remain dominant. No claim of designated-hardware MC
throughput or replacement of the completed #265 benchmark.

## Historical first-tranche disposition (superseded by production qualification below)

Assignment A was partially complete. This is a reviewable staged
engineering forcing increment, NOT production rainfall admission.
Do not merge #311 as the completed #295 assignment.

Remaining: source-bound generated deterministic selection and
saved-plan production selection, distinct persisted direct-forcing
identity, ledger execution/replay/resume and compatible reports;
fail-closed unsupported-policy tests; measured complete production
path and independent numerical review (Assignment F). Keep old
schema 3/4 semantics and historical hashes. Refuse unsupported
RecIFD/other methods rather than silently using the CMD preparation.
Preserve the current CMD default, #148 frozen workloads, existing
native evidence and the completed 800k benchmark. No release or
main merge.

## Final bounded production disposition — 2 December 2026

The subsequent implementation at `0a52fc49d6b81b84464608a807a8d38dd7f87ea6` (tree `7643d934902c0d81e69c418a966b67f916928055`) completes the admitted production ARR2019 deterministic and saved-plan MC float64 pathway. See the [full production qualification receipt](https://github.com/Chain-Frost/pyrorb/pull/311#issuecomment-7336110172) and [independent bounded review](https://github.com/Chain-Frost/pyrorb/pull/311#issuecomment-7336869919). Design v2 and prepared-event v2, MC effective v5 and ledger v4 bind actual direct gross bins and supported source/model/engine identity. Existing Decimal v1/v3 and research v4 semantics remain. Deterministic project IL/CL and supported no-PB/fixed/ratio MC complete-storm policies are admitted only within the evidenced domain. Unqualified configurations explicitly refuse.

Quality 46801923775 passed: 2,599 source and 777 ordinary installed tests, 10+10 compiled checks. The retained 768 completed production/Decimal pairs per runtime show maximum Q difference 3.553e-15 m³/s and continuity residual 1.149e-11 m³. Exact same-profile source/wheel outcomes, requests and ledgers; 128-event prefix recovery with two workers and representative outputs verified. All 15 conditional inverse selections preserved; annual probability tails remain unresolved. The first-tranche timings above are historical, not production timings. No additional optimisation or benchmark gate under the owner direction, no default switch, native acceptance, or claim that all engineering refusals are resolved. Final combined qualification remains required.
