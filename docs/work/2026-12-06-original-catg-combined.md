# Combined original CATG qualification

The review candidate combines #415 and the #419 → #421 → #422 → #423 → #424 → #425 stack on the common #406 prerequisite. The candidate merge preserves verified package source tree `3e7a24c1ddf9870170f39a258b038c2817965844`. Subsequent test and documentation changes leave the package code identical.

Source and isolated wheel agree on all 47 original CATG locators. Forty-six import and execute controlled wet events through the pure-Python reference implementation of `python-cmd/cmd-6.44`. The owner accepted the remaining pipe-only original as an expected native rejection. Native CMD stops before routing at the pipe-inlet versus spillway elevation check, and the original has no supplied elevation–storage relation. Each executable case retains its original bytes, control order and output sites. The separate `python/engineering-v1` selection was outside this qualification.

All available discharge values in the matched wet comparisons agree at native printed precision, along with the checked peak, clock and reported-volume values. Physical trapezoidal volumes agree within the intervals implied by the printed discharge grids. The two zero-print originals completed with no ordinary native hydrographs. Separate terminal diagnostic copies verified their outlet flows. Source and wheel outputs agree with each other exactly. Historical run-input gaps and earlier comparison differences remain in the private evidence. [Combined tree evidence](https://github.com/Chain-Frost/runoff-routing-investigations/tree/0e7eb6a00657555de4a27430c64c7ce2d73038bf/evidence/issue197-combined-original-review-20261206) · [Full execution coverage](https://github.com/Chain-Frost/runoff-routing-investigations/tree/9ffcf1316ae4097fcf1329ac659a928f3dd87673/evidence/issue197-combined-execution-coverage-20261206) · [Owner disposition](https://github.com/Chain-Frost/pyrorb/issues/197#issuecomment-7451154798).

## Regression tests

Run this focused suite from the repository root. It uses synthetic source files and retained public native CMD reports.

```text
python -m pytest tests/test_ge_annotated_profiles.py tests/test_ge_645_multiple_prints.py tests/test_ge_649_profile.py tests/test_ge_652_storage.py tests/test_cmd_engine.py tests/test_cmd_gauging.py tests/test_rorb_reader_contract.py
```

| Test module | Regression coverage |
| --- | --- |
| `test_ge_annotated_profiles.py` and `test_ge_645_multiple_prints.py` | Original byte round trips, annotated graph bindings, impervious tables, output selection, and translated or unprinted terminals |
| `test_ge_649_profile.py` and `test_ge_652_storage.py` | Drawing-only connectors, dummy gauges, storage inlet/outlet identity, below-table initial elevation, and explicit rejection of incomplete pipe storage |
| `test_cmd_engine.py` and `test_cmd_gauging.py` | Routing precision during recession, interstation branch membership, selected engine and native hydrograph comparisons |
| `test_rorb_reader_contract.py` | Native gauge-report identities and table boundaries |

The translated branch tests bind each native site to the corresponding calculated or observed series and compare every sample using the original printed tokens. They verify peak times, reported volumes and physical volume intervals. The maintained public CMD probe remains the full 50-case software comparison. [Public dataset and isolated-wheel procedure](../REGRESSION_DATASET.md).
