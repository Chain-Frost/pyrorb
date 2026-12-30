# CMD reference cases and boundary observations

Use the [dataset](../REGRESSION_DATASET.md) to select cases and the
[regression policy](../REGRESSION.md) to interpret comparisons. The native
reference here is RORB_CMD 6.44 (12 March 2019), SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Preserve original encodings when verifying file hashes.

## Fig 6.7 sensitivity checks

Baseline Kc 10, m 0.8, initial loss 20 mm and continuing loss 2 mm/h.

| Change | Peak (m³/s) | Report time (h) | Printed-grid trapezoid (m³) |
| --- | ---: | ---: | ---: |
| Baseline | 170.782 | 37 | 5,225,547.6 |
| Kc 5 and m 1 | 155.494 | 37.5 | 5,217,157.8 |
| Initial loss 5 mm and continuing loss 0.5 mm/h | 244.161 | 37 | 9,218,341.8 |
| Runoff coefficient 0.5 instead of continuing loss | 122.662 | 37 | 3,879,304.2 |

For the baseline, row 74 is labelled 37 h and the native summary gives
36.5 h. Keep both values and their clock definitions.

## Comparison populations

The early 36-case comparison covered 16,836 ordinates. The
[independent closeout](../work/2026-11-15-independent-native-closeout.md)
supersedes interim combined counts. Of 85 registered cases, 50 qualified
for ordinary comparison. All 19,550 ordinates across those 50 matched.
Reporting scalars passed in 48 cases. Two all-zero series have no unique
physical peak time. Neither was counted as a scalar failure.

The [#75 evidence directory](../work/evidence/issue75/) retains the
[historical installed-wheel replay](../work/evidence/issue75/public_cmd_fresh_50_replay_20261115.json)
against retained native reports. That revision admitted 36 printed cases
and left 14 unsupported. The [#81 evidence directory](../work/evidence/issue81/)
records the [85-case reference preflight](../work/evidence/issue81/all.json),
[50-case ordinate comparison](../work/evidence/issue81/full-ordinates.json),
[retained scalar comparison](../work/evidence/issue81/full-scalars.json) and
[source and wheel verification receipt](../work/evidence/issue81/verification.json).

For scalar replay store hours in binary32, multiply by 3600.0 in binary64
once and store seconds in binary32 before comparison. The 0.3 h and 0.2 h
checks yield 1,080 and 720 s.

## Why adjacent cases need separate verdicts

- Changing the first code 1 to 11 in Fig 6.7 left all 301 terminal
  increment, time and discharge tokens unchanged (Hyd005 versus Hyd001).
  The later diagnostic binding explains the earlier incomplete-output
  classification. The printed range is 0.50–150.50 h. A matching outlet
  cannot establish physical site identity for every diagnostic column.
- Zero and −5 km reaches produced 301 rows despite invalid or unresolved
  physical assumptions. The second negative capture had distinct
  parameter bytes but the same 301 flows and clock. Its physical validity
  and the meaning of that repeat remain unresolved.
- An isolated source-addition kernel test cannot establish import of a
  complete GE graph. Recognising a runoff-coefficient loss record also
  needs separate numerical verification. Check the [matrix](../CMD_FEATURE_MATRIX.md)
  for current verdicts by engine.
