# Carry a selected FIT project into TEST and DESIGN

[Issue #432](https://github.com/Chain-Frost/pyrorb/issues/432) covers the two-station
serial layout in the public `cmd644-gauging` fixtures. The caller selects the
FIT project with its effective per-ISA kc and m already saved. Use
`edit_run_model` and `save_project_as` for a deliberate typed parameter edit.
The handoff copies that routing to two independent project templates. It
does not score trials, choose a winner or edit a native CATG.

## Project inputs

All three inputs use the saved `python-cmd/cmd-6.44` engine, reference backend,
legacy-rorb rainfall, percent-depth patterns, distributed kc and one IL/CL burst.
The example uses the station names in the public fixtures.

| ISA | FIT and TEST | DESIGN | Local sources |
|---|---|---|---|
| 1 | Upper observation, 7.1 | Dummy Gauge, 7.2 | area_1, area_2 |
| 2 | Lower observation, 7.1 | Outlet, 7 | area_3 |

FIT and TEST have the same typed graph with controls 1, 2, 7.1, 2, 5, 7.1.
Supply a separate TEST storm and observation records. Both stations must
match their ordered labels. Identical discharge arrays at either station
are refused as possible reuse. Confirm event independence separately.
The DESIGN template supplies a previously authored graph with only the
two indicated print changes and their new labels. All subareas, reaches,
positions and identifiers must agree. The original files stay unchanged.

FIT and TEST each retain the supplied IL for that event and ISA. The reference
engine balances CL against the event's observed volume in both modes. Read
`python_diagnostics.interstation_areas[].continuing_loss_mm_h_stored` for the
effective value. TEST therefore evaluates routing with its own loss balance.
Supply fresh DESIGN losses explicitly, in ISA order, as IL (mm) and CL (mm/h).
Neither the fitted CL nor the template losses are adopted automatically.

## Save and replay

Use an unused output directory under an existing parent. Each saved project
has its own original assets and effective settings. If a filesystem error
interrupts saving, retain the partial directory for inspection and retry
with a new destination.

```python
from decimal import Decimal
from pathlib import Path

from pyrorb.engine_execution import run_engine_project, write_engine_result
from pyrorb.fit_adoption import AdoptedSite, adopt_fit_projects
from pyrorb.rorb_model import LossValue

projects = adopt_fit_projects(
    Path("selected-fit.json"),
    Path("validation.json"),
    Path("design-template.json"),
    Path("adopted"),
    sites=(
        AdoptedSite("print_1", "Upper observation", "Dummy Gauge", LossValue(1, 1, Decimal(4), Decimal("1.5"))),
        AdoptedSite("print_2", "Lower observation", "Outlet", LossValue(2, 1, Decimal(9), Decimal(3))),
    ),
)
for path in (projects.fit, projects.test, projects.design):
    result = run_engine_project(path)
    write_engine_result(path.with_name("result.json"), result)
    if result.status != "computed_unvalidated":
        raise RuntimeError(result.diagnostics)
```

After moving the entire saved directory, replay any event with the existing CLI.

```sh
python -m pyrorb.project_json run adopted/test/project.json test-replay.json
```

For a caller-selected **single-ISA lumped** fixed-loss trial from #435, use
the existing `ProjectEvent` directly on a separate plain DESIGN target.
Check that the target uses the intended catchment, station and engine.
Run `run_project_events(target, (event,))` and inspect its status and
hydrographs. To persist that explicit choice, use
`resolve_effective_model(load_project(target).run, event).run` as the
`effective_run` argument of `save_project_as`. The trial carries its own
routing and loss fields. Keep the independent target's rainfall. The
two-station observed handoff above has a separate loss contract.

## Reproducible software check

Run `python -m pytest tests/test_fit_adoption.py tests/test_cmd_gauging.py -m "not native"`.
The synthetic workflow in `tests/test_fit_adoption.py` imports the original
two-station fixtures and dummy DESIGN, then changes effective inputs only.
The retained TEST has the same observations as FIT, so the synthetic TEST
uses doubled observations, new depths and changed upstream IL. DESIGN has
its own depths. These synthetic changes test distinct input handling only.

On the selected routing (kc 3 and 8, m 1 and 0.8), reference results were:

| Mode | Calculated upper peak (m³/s) | Calculated outlet peak (m³/s) | Effective CL by ISA (mm/h) |
|---|---:|---:|---|
| FIT | 4.577507 | 4.458330 | 25.446154, 27.142857 |
| TEST | 7.919798 | 9.996314 | 18.600000, 21.523809 |
| DESIGN | 48.617790 | 64.178993 | 1.5, 3 |

All ten series contain 21 samples. Replay checks include original source
identities, effective parameters and full hydrographs. These results are
software observations on the #432 implementation based on
`00ef176785b60cd5bcdb2add67c728959f9234d2`. Scientific validation, optimisation
and new native execution remain outside this handoff.
