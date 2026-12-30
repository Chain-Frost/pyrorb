# PyRORB

PyRORB is a Python rainfall–runoff model for RORB catchments. Route a storm
through a catchment network, extract discharge hydrographs at selected sites
and compare peak flows across design events. Both Python engines run without
a RORB installation.

[Documentation](https://github.com/Chain-Frost/pyrorb/blob/main/docs/README.md) · [Supported RORB features](https://github.com/Chain-Frost/pyrorb/blob/main/docs/CMD_FEATURE_MATRIX.md) · [Releases](https://github.com/Chain-Frost/pyrorb/releases) · [Report an issue](https://github.com/Chain-Frost/pyrorb/issues)

## Install

Use Python 3.11–3.14 on Windows or Linux.

```sh
python -m pip install pyrorb
python -m pip show pyrorb
```

## Import an existing RORB project

You can start from files saved by RORBwin or RORB CMD. For a single event
with a supplied storm, you need the parameter file (`.par`), the catchment
(`.catg`) and the storm (`.stm`). You do not need to recreate the model in Python.

Open a terminal in the folder containing the PAR file. Replace `model.par`
with its filename. Inspect the saved settings and file references first.

```sh
python -m pyrorb.project_json inspect-par model.par
```

Check `supported` and the diagnostics. Inspection reads only the PAR.
For a supported project, import the files, validate the project and run it.

```sh
python -m pyrorb.project_json import-rorb creek legacy-rorb model.par creek.json
python -m pyrorb.project_json validate creek.json
python -m pyrorb.project_json run creek.json result.json
```

Here `creek` is a project ID you choose and `legacy-rorb` is the rainfall
profile for this example. Keep `creek.json` and `sources/creek/` together
when moving the project. The `sources` folder holds copies of your inputs.

**Moved files?** PyRORB resolves relative paths from the PAR folder.
If the PAR points to an old drive or folder, use this import command
instead, substituting your local filenames. Then validate and run as above.

```sh
python -m pyrorb.project_json import-rorb creek legacy-rorb model.par creek.json --catchment "catchment.catg" --storm "storm.stm"
```

**Generating rainfall?** Saved ARR2016 ensembles and Monte Carlo projects
use [separate RORBwin workflows](https://github.com/Chain-Frost/pyrorb/blob/main/docs/PAR_PROJECTS.md#run-an-original-saved-rorbwin-project)
with their own rainfall inputs.

## Try a synthetic storm

Download and extract the [source archive](https://github.com/Chain-Frost/pyrorb/releases) for the version shown by
`pip show`. The archive includes the example catchment and storm. The pip
package contains the software only.

From the folder containing `examples`, create a project, check its structure
and route the storm with the default `python-cmd` engine.

```sh
python examples/create_cmd_project.py
python -m pyrorb.project_json validate cmd-example-project.json
python -m pyrorb.project_json run cmd-example-project.json cmd-example-result.json
```

On repeat runs, reuse the project and choose a new result filename.
PyRORB refuses to overwrite either file.

## Find the peak discharge

Read the example result in Python from the same folder. For the imported
project above, change the filename to `result.json`. Use the time of the
first maximum to identify when the peak occurred.

```python
import json
from pathlib import Path

result = json.loads(Path("cmd-example-result.json").read_text(encoding="utf-8"))
site = result["hydrographs"][0]
flows = site["discharge_m3_s"]
peak = max(flows)
hour = result["physical_time_hours"][flows.index(peak)]
print(f"{site['label']}: {peak:.3f} m³/s at {hour} h")
```

```text
Print A: 8.352 m³/s at 1.0 h
```

The synthetic storm produces six discharge values at half-hour intervals.
The peak occurs one hour after the start of the simulation.

Validation reports `structural_only` when the project passes the structural
checks. The result reports `computed_unvalidated` because the run completed
without a comparison against native RORB. Review the [warnings](https://github.com/Chain-Frost/pyrorb/blob/main/docs/BEHAVIOUR_AND_WARNINGS.md)
and [engine limits](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ENGINES.md) before using results for design.

## Choose an engine

| Engine | When to use it |
| --- | --- |
| `python-cmd` | Reproduce RORB CMD 6.44 conventions for supported cases. Default for new schema-2 projects. |
| `python` | Investigate routing and water balance with independent numerical methods. Results can differ from CMD. |
| `rorb-cmd` | Run supported file-based models on Windows with your own configured RORB CMD executable. |

PyRORB honours saved engine selections. Unsupported features produce an
error without switching engines.

## Beyond a single storm

- [Inspect a CATG network](https://github.com/Chain-Frost/pyrorb/blob/main/docs/CATG_NETWORK.md) or [route a catchment built with PyRomb](https://github.com/Chain-Frost/pyromb/blob/main/documentation/catg-workflow.md).
- [Prepare ARR design storms](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ARR_DESIGN_BATCH.md) and [compare peak flows](https://github.com/Chain-Frost/pyrorb/blob/main/docs/ARR_DETERMINISTIC_RESULTS.md).
- [Calibrate against observed events](https://github.com/Chain-Frost/pyrorb/blob/main/docs/CALIBRATION_WORKFLOW.md) or [run Monte Carlo simulations](https://github.com/Chain-Frost/pyrorb/blob/main/docs/MONTE_CARLO_EXECUTION.md).
- [Plot results](https://github.com/Chain-Frost/pyrorb/blob/main/docs/RESULT_PLOTS.md) or [export rainfall for TUFLOW](https://github.com/Chain-Frost/pyrorb/blob/main/docs/TUFLOW_RAINFALL_EXPORT.md).

The [guides](https://github.com/Chain-Frost/pyrorb/blob/main/docs/README.md) follow `main`. For version-specific instructions,
use the guides in your release archive.

PyRORB is independent of RORB's authors and custodians and carries no endorsement
from them. [Sustainable Use License 1.0](https://github.com/Chain-Frost/pyrorb/blob/main/LICENSE)
