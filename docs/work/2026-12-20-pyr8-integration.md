# PYR8 calibration review and release assessment

## Published software

[PYR7](2026-12-20-pyr7-integration.md) shipped as v26.12.20.1 at
`4ba15ad53a242f31cd04372263d955354389e2f1`.
[Main quality](https://github.com/Chain-Frost/pyrorb/actions/runs/50592268028)
and [publication](https://github.com/Chain-Frost/pyrorb/actions/runs/50593207920)
passed. See the [independent archive receipt](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7882242449).

On Linux CPython 3.12.16 the published wheel passed 288 selected tests,
the 20-member deterministic example, the engineering campaign, three
quickstart and refusal checks and four compiled checks. The complete
public report matched the candidate source and wheel byte for byte
(SHA-256 `b3191d867256bf91d01d7c1ba076401cbc1caf47161ebbdf8573b4bae795a6cf`).
All 19,550 printed ordinates across 50 cases matched. Reporting passed
for 48 cases. Two dry peak times remain incomplete.

Recommend this release for the bounded software MVP under #10 and #213.
The owner retains the designation decision. Keep scientific acceptance,
unresolved physical provenance and [test-machine work](https://github.com/Chain-Frost/pyrorb/issues/451)
separate. This assessment used retained observations only.

## PyRomb compatibility

The released reader passed 275 selected graphical checks. With the published
PyRORB wheel, 26 authoring checks passed independently with each of the
pinned writer `ecd5caa45e5c9204233d9a793e4cae9656bbe778` and
[PyRomb #30](https://github.com/Chain-Frost/pyromb/pull/30)
at `bf5c4baea6b568240d0fd4c2a4a1d84d55cf2be3`.
Unpinned PyRomb main at `aafcd380da0ffae5ae709e00b0f6e6e2c8e9ba52`
lacked OrderedControl and failed 10 of 26. Keep the existing pin.

In the other direction, #30 passed 151 consumer checks with its old reader
`32f97b36962e9e739c6bbe3f1013079b7d8448da` and 145 with v26.12.20.1.
Enable the two graphical gauge expectations for #415. For controls 8 and 18,
check the admitted −2 translation and the updated refusal diagnostic for +2.
With these test-only adjustments all 151 passed locally. A scratch combination
with [GIS #27](https://github.com/Chain-Frost/pyromb/pull/27) also passed
the adapted selection and 82 GIS checks with GDAL 3.10.3 and Python 3.13.5.
The fork still needs permanent test changes and integrated review. These
checks establish reader behaviour only. Keep graphical replacement and
headless insertion evidence separate.

## Calibration candidate under #435

Start with the [worked workflow](../CALIBRATION_WORKFLOW.md).
Choose a [multi-event study](2026-12-20-pyr8-multi-event.md) for one print
with explicit holdouts, or [multi-site trials](../MULTI_SITE.md) to vary
routing by interstation area. See [optional SciPy search](2026-12-20-pyr8-d-search.md)
and [performance measurements](2026-12-20-pyr8-e-calibration.md).

For several storms and several prints, run multi_site.search once per storm.
Pass the resulting reports in event order. Supply every weight explicitly.

```python
from pyrorb.calibration_study import score_study

scores = score_study(
    (first, second),
    objective="peak_error_m3_s",
    event_weights={"one": 1.0, "two": 3.0},
    site_weights={"print_1": 2.0, "print_2": 1.0},
)
```

The [joint regression](../../tests/test_calibration_study.py) checks
reversed print and candidate order. Each candidate must retain the same
ISA groups, Kc and m. IL and CL can change by storm. Site losses are
averaged within each storm before averaging across storms. An undefined
score invalidates the whole candidate. Retain the original reports for
replay. Exclude validation storms from this function. The investigator
must establish physical independence, including transformed duplicates
that exact rainfall and hydrograph checks cannot detect.
