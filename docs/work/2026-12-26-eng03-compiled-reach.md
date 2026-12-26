# ENG-03 — optional ordinary engineering reach implementation

**Scope:** bounded product implementation and feasibility, not a new numerical
profile or scientific acceptance. Base main `967800c7ce94016745c1309ec5d6b0910692209e`.
Existing CMD compiled work under #258/#265 remains closed, with its original
receipts and distinct implementation selection unchanged. No native execution,
new evidence intake, tolerance change, or 800,000-event replay.

The existing `compiled` extra (Numba 0.65.x and NumPy) is reused. The explicit
`reach_implementation="numba"` argument at the supplied-storm Python API
compiles only ordinary binary64 reach steps. Geometry, loss preparation,
source/branch/control order, translation/storage refusal, reporting and
identity remain in their existing wrappers. The separate single-reach
`implementation` option uses shared parameter and ordinate validation.
No fastmath, disk cache, engine substitution or tolerance relaxation.
Both implementations use the same reference-operation sequence, 64 bracket
expansions, 256 Illinois iterations and target-scaled residual budget.
The reference default and project schemas are unchanged. The explicit
implementation request and Numba, NumPy and llvmlite versions are attributed
in project results, including unsuccessful outcomes.

Admitted network slice: natural-reach controls 1/2/3/4/5/7 and supplied storm
inputs. Nonordinary controls or direct gross-bin forcing explicitly refuse;
conservative-theta and other engines reject this selection. No compiled
batch/MC execution or CLI option is supplied in this increment. No scientific
acceptance or cross-platform bitwise guarantee follows from the results.

## Software verification

Linux x86_64, CPython 3.12.16, Numba 0.65.1, NumPy 2.3.5, llvmlite 0.47.0;
shared AMD EPYC 9V74 processor, PyRomb pinned by `requirements-catg.txt`.
Pinned Ruff 0.16.6 lint and formatting and strict Pyright 1.1.414 pass for
changed/new Python source and test files. **142 focused source tests passed**:
`tests/test_engineering_compiled.py`, `test_reach_routing.py`,
`test_engineering_batch.py`, `test_engineering_accuracy.py`,
`test_conservative_routing.py`, `test_engine_contract.py`.

The strict tiny-superlinear recession controls fail with the same
negative-target diagnostic on both implementations. Extreme bracket power
overflow refuses with the same RoutingNumericalError class, but diagnostic
wording can differ (nonfinite residual rather than power overflow).
The test retains the refusal, not a successful result or a relaxed tolerance.
Source tests initially also required the separately pinned optional PyRomb
writer; installing that existing dependency resolved those unrelated failures.

The component package bytes were built into a source distribution and then a
wheel before the final documentation and direct-forcing test were added;
there were no subsequent package-source edits. Isolated installed tests
(`python -I`, external `/tmp` working directory, installed target first,
explicit user site for test/runtime dependencies) import the exact wheel,
not the checkout. **37 installed-only ENG-03 tests passed.**
`verify_installed_wheel` checks the complete package bytes.
The existing embedded synthetic example, run on the explicit engineering
profile with each implementation, yielded byte-identical source/installed
complete JSON reports for its six outlet ordinates and all scalar/status,
clock, input, effective-runtime and diagnostic fields.

| Development identity | SHA-256 |
| --- | --- |
| Source distribution | `0869991fb367b463488c16ba934c8154572650b7c9e52f7f1fa0da6ce27f0184` |
| Wheel | `d2eca7694036f0e2f8f89a72a1277695f768117fdb20b1cdfdd4837e4e4b74bb` |
| Package code v1, source and installed | `171f8c8b0e4432dd3508df819658e9570ef0db35f8c09fb3df1400d0f25c24c7` |
| Complete reference report, source and installed | `4fc2dc477006c82d574e1cf06cf3b449ebd70b2b07c4753b9a91b7a275178d8d` |
| Complete compiled report, source and installed | `30a9ba10b81f26ef9dc4d898e28c4aa9c5e17a2896255b355e998c8705f2c076` |

The combined integration candidate still requires the existing complete
public 50-case CMD source/wheel qualification and applicable combined
engineering source/wheel checks. This is not a claim that its final tree or
an independently reviewed native/physical/Monte Carlo population has passed.

## Bounded matched performance

Prepared geometry in memory; one process; 100 supplied storms, 120 increments
and 121 output samples per event per topology; three alternating warmed trials
per implementation. Timings include loss preparation, source generation,
ordinary reach routing, network traversal and complete StormResult
construction. They exclude geometry preparation, files, event planning,
frequency analysis and durable Monte Carlo I/O. JIT startup is separate.
All 300 unique matched events completed; the entire result dataclass
(outlets, sources, rainfall excess, geometry, horizon) was equal, including
36,300 outlet ordinates. Every repetition was compared, not only peaks.

| Topology | Reference median (s) | Compiled median (s) | Observed ratio |
| --- | ---: | ---: | ---: |
| 3 reaches, m=0.8 | 0.116997 | 0.019384 | 6.04× |
| 17 reaches, m=0.8 | 0.168349 | 0.040286 | 4.18× |
| 17 reaches, m=1.0 | 0.090013 | 0.022264 | 4.04× |

The first three-reach compiled call took 1.111751 s including lazy dependency
import and JIT. Subsequent cases shared that process and compiled float64
signature. Shared-host timing variability is material; no universal ratio,
native speed, event throughput or end-to-end MC target claim.

Reproduce the bounded workload in a fresh process with prepared-geometry
single-event calls:

```python
from statistics import median
from time import perf_counter

from pyrorb.single_storm import (
    Catchment,
    Control,
    Losses,
    Storm,
    calculate_prepared_storm,
    prepare_catchment,
)

for reaches, m in ((3, 0.8), (17, 0.8), (17, 1.0)):
    catchment = Catchment(
        (
            Control(1, 2.0),
            Control(3),
            Control(1, 4.0),
            Control(4),
            *(Control(5, 3.0) for _ in range(reaches - 2)),
            Control(7),
        ),
        (1.0, 3.0),
    )
    geometry = prepare_catchment(catchment, kc=0.4, m=m)
    storms = tuple(Storm(0.1, 120, (40.0, 60.0), (float(4 + i % 10), float(7 + i % 8))) for i in range(100))
    losses = Losses(0.5, 0.2)
    start = perf_counter()
    first = calculate_prepared_storm(geometry, storms[0], losses=losses, reach_implementation="numba")
    print("first call", perf_counter() - start)
    reference = tuple(calculate_prepared_storm(geometry, storm, losses=losses) for storm in storms)
    assert first == reference[0]
    ref_times, numba_times = [], []
    for _ in range(3):
        start = perf_counter()
        actual = tuple(calculate_prepared_storm(geometry, storm, losses=losses) for storm in storms)
        ref_times.append(perf_counter() - start)
        assert actual == reference
        start = perf_counter()
        actual = tuple(
            calculate_prepared_storm(geometry, storm, losses=losses, reach_implementation="numba") for storm in storms
        )
        numba_times.append(perf_counter() - start)
        assert actual == reference
    print(reaches, m, median(ref_times), median(numba_times))
```

Next: review on the integrated tree, including ordinary CI, optional-runtime
tests and existing source/wheel qualification; retain opt-in reference
default. Any future broader control, direct forcing or MC acceleration needs
its own implementation-preservation scope and fresh matched evidence.

## Review correction: shared scalar recurrence

The initial measurements above belong to the original PR head
`9c1de7d5672fc1d6a87f925950cf35ec91cf9bc8`. The follow-up removes its
duplicate residual, bracket, Illinois solver and next-outflow implementations.
Numba now registers the actual reference functions as jitable, lazily at
explicit selection; the four private signatures accept positional arguments
for Numba's argument folding, while reference call sites and computations are
unchanged. The sole overload translates float64 power overflow to the same
numerical-error category as CPython. Numba 0.65.1 requires its overload
signature comparison to be non-strict because of the Python annotations;
this is a typing accommodation rather than a floating-point setting.
No fastmath, relaxation, fallback or new runtime selection.

Additional deterministic coverage spans four wet inflow scales, three
timesteps, three storage coefficients and four exponents, for each strict
and floored recession mode (288 comparisons), retaining exact ordinates
or the same refusal type and message. Fresh-process testing checks
reference lazy import and explicit refusal when JIT is disabled.
Existing absent-runtime and unsupported-profile tests remain.

Linux/Python 3.12.16, Numba 0.65.1, NumPy 2.3.5, llvmlite 0.47.0:
**179 focused source tests passed** (same six files listed above), **74
isolated installed-wheel ENG-03 tests passed**. The initial source attempt
had 16 failures from missing optional PyRomb; installing the exact
requirements-catg.txt commit resolved them. Ruff 0.16.6 repository-wide
lint and formatting passed; strict Pyright passed for the changed Python
files. The exact package source and installed wheel share the following
identities; the complete `EngineOutcome.to_json()` report is byte-equal
for each implementation across both environments.

| Corrected development identity | SHA-256 |
| --- | --- |
| Source distribution | `59f599f3e4e277d87447105d084476d47b1626415f74b25dac30d75c838f91e0` |
| Wheel | `3e8c98b2db2e38e863cf5859dd6d2e2ab475afb96acc34dd9fa35b7ebafd64c4` |
| Package code v1, source and installed | `269a58ded3fc9bdc0f9167fb252dd2e9fe4d77bd63ff89030f70ca749eb6f748` |
| Complete reference report, source and installed | `6bee558bbfcd6db30d8e26ed25dc37f3d37689d30d4c71ae0e0111e53c58efdc` |
| Complete compiled report, source and installed | `e422c4b358dfbd1825142eea5b1d19c757968f319076e037bc5587bc3dc57f64` |

Fresh execution of the same bounded benchmark matched all 300 unique
complete synthetic events again.

| Topology | Reference median (s) | Compiled median (s) | Observed ratio |
| --- | ---: | ---: | ---: |
| 3 reaches, m=0.8 | 0.188222 | 0.026111 | 7.21× |
| 17 reaches, m=0.8 | 0.131879 | 0.033300 | 3.96× |
| 17 reaches, m=1.0 | 0.084597 | 0.031292 | 2.70× |

First lazy import plus JIT call: 2.150617 s. These are shared-host
measurements, not a general speed claim or scientific validation.
The corrected tree still requires final combined integration CI and
the ordinary complete public source/wheel qualification.
