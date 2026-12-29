# PyRORB

PyRORB routes rainfall through a catchment to estimate discharge over time at
selected locations. Use the command line or Python API to run a storm, compare
design events, calibrate a model or read existing RORB reports.

Both Python engines run without a RORB installation. PyRORB supports a subset
of RORB features. Check the [engine guide](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ENGINES.md)
before relying on a model for design.

## Install

Use Python 3.11–3.14 on Windows or Linux.

```sh
python -m pip install pyrorb
```

## Run a storm

Already have a PyRORB JSON project? Replace `project.json` with its path and
choose an unused filename for the result.

```sh
python -m pyrorb.project_json validate project.json
python -m pyrorb.project_json run project.json result.json
```

Starting from scratch? The [quickstart](https://github.com/Chain-Frost/pyrorb/blob/main/docs/QUICKSTART.md)
walks through a synthetic catchment and shows how to check its peak discharge.
For existing RORB files, start with the [PAR import guide](https://github.com/Chain-Frost/pyrorb/blob/main/docs/PAR_PROJECTS.md).

### Read the result in Python

The API can run the same project directly. This example prints the peak of
each output hydrograph in cubic metres per second.

```python
import json
from pathlib import Path

from pyrorb.engine_execution import run_engine_project

result = json.loads(run_engine_project(Path("project.json")).to_json())
for series in result["hydrographs"]:
    print(series["label"], max(series["discharge_m3_s"]), "m³/s")
```

Check the calculation status and diagnostics before interpreting the peaks.
`structural_only` means validation checked the project structure.
`computed_unvalidated` means the calculation ran without establishing agreement
with native RORB.

## Choose an engine

| Engine | When to use it |
| --- | --- |
| `python-cmd` | Run supported models using RORB CMD 6.44 conventions. This is the default for new projects. |
| `python` | Use the independent routing methods and their numerical diagnostics. |
| `rorb-cmd` | Run a supported file-based project with your own configured RORB CMD executable on Windows. |

Saved projects keep their engine selection. If a feature is unsupported,
PyRORB reports the problem without switching engines.

## Explore the workflows

- [Inspect a catchment network](https://github.com/Chain-Frost/pyrorb/blob/main/docs/CATG_NETWORK.md) or [edit a project](https://github.com/Chain-Frost/pyrorb/blob/main/docs/TYPED_PROJECT_EDITING.md).
- [Prepare ARR design storms](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ARR_DESIGN_BATCH.md) and [compare results](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ARR_DETERMINISTIC_RESULTS.md).
- [Calibrate against observed events](https://github.com/Chain-Frost/pyrorb/blob/main/docs/CALIBRATION_WORKFLOW.md) or [run Monte Carlo simulations](https://github.com/Chain-Frost/pyrorb/blob/main/docs/MONTE_CARLO_EXECUTION.md).
- [Browse all guides](https://github.com/Chain-Frost/pyrorb/blob/main/docs/README.md) or [report a problem](https://github.com/Chain-Frost/pyrorb/issues).

To build a catchment from GIS or Python, start with
[PyRomb](https://github.com/Chain-Frost/pyromb) and its
[worked CATG-to-routing example](https://github.com/Chain-Frost/pyromb/blob/main/documentation/catg-workflow.md).
The [documentation index](https://github.com/Chain-Frost/pyrorb/blob/main/docs/README.md#related-tools)
also points to rainfall inputs, shared hydrology methods and independent
flood frequency analysis.

These links follow the development branch. For examples matching an installed
version, use the corresponding [release](https://github.com/Chain-Frost/pyrorb/releases).

PyRORB is independent of RORB's authors and custodians and carries no endorsement
from them. [Sustainable Use License 1.0](https://github.com/Chain-Frost/pyrorb/blob/main/LICENSE)
