# PyRORB

**PyRORB** is an **in-development** Python package for selected RORB rainfall–runoff procedures, including canonical dependency-light RORB report readers maintained in PyRORB. Normal Python runs and the public regression suite require **no private repository and no native RORB executable**. This is not a certified full CMD replacement or a scientifically accepted hydrologic product. See the [latest GitHub software release](https://github.com/Chain-Frost/pyrorb/releases/latest) and [PyPI distributions](https://pypi.org/project/pyrorb/); final MVP release acceptance remains open.

The repository, distribution and sole Python import namespace are `pyrorb`. The import-package rename in #266 intentionally removes the former `runoff_routing` package; update imports and module commands when installing a release containing this change. Older published wheels retain their original layout. The owner accepts the breaking import change; downstream migration is not a PyRORB publication prerequisite. See the [naming policy](docs/NAMING.md) for stable file-format and provenance identifiers.

For calibration, see the [published workflow guide](docs/work/2026-12-20-pyr7-integration.md) and the [multi-event example](docs/CALIBRATION_WORKFLOW.md). The latter requires a checkout containing [PYR8](docs/work/2026-12-20-pyr8-integration.md).

Inspect [CATG drawings and computational dependencies](docs/CATG_NETWORK.md) before routing. Export [result series and static figures](docs/RESULT_PLOTS.md) after routing. Both Python APIs work without PyRomb. Only figure rendering requires Matplotlib.

Exchange [saved event peaks with a spatial application](docs/MCP.md#export-saved-peaks-for-a-spatial-workflow) using explicit bindings between print series and GIS feature IDs.

## Install and execute a supplied storm

Python **3.11–3.14** on Linux or Windows is supported. Install the published package into the Python environment you intend to use:

```sh
python -m pip install pyrorb
python -c "import pyrorb; print(pyrorb.__file__)"
python -m pyrorb.monte_carlo_execution --help
```

For an existing supported JSON project, validate and route a supplied event:

```sh
python -m pyrorb.project_json validate project.json
python -m pyrorb.project_json run project.json result.json
```

New schema-2 projects select `python-cmd/cmd-6.44` by default; stored selections and historical schema-1 semantics are preserved. Choose a new output filename. The normal CMD-compatible calculation requires no native executable. See the [quickstart](docs/QUICKSTART.md) for explicit alternatives, including the optional local native CMD adapter.

The equivalent Python API honours the stored engine selection and returns the result object, including its status and complete report:

```python
from pathlib import Path

from pyrorb.engine_execution import run_engine_project

result = run_engine_project(Path("project.json"))
print(result.to_json())
```

A successful computation is not a native-equivalence verdict. See [engine selection](docs/ENGINES.md) for explicit API overrides.

## Practical workflows

- **Design events:** use the [ARR design preparation and batch workflow](docs/ARR_DESIGN_BATCH.md) and [deterministic results guide](docs/ARR_DETERMINISTIC_RESULTS.md). The [synthetic engineering recipe](examples/deterministic_design_workflow.py) demonstrates explicit design cells, event routing and engineering selection.
- **Monte Carlo:** use the [in-memory simulation](docs/MONTE_CARLO_EXECUTION.md#run-a-python-simulation-in-memory) for routine Python execution, or the [saved plan/prepare/run/frequency/replay workflow](docs/MONTE_CARLO_EXECUTION.md) for durable checkpoints and restart. Native-style areal sampling and imported-IFD frequency are explicit bounded alternatives, not an annual flood-frequency guarantee.
- **Project organisation:** the [engineering campaign example](docs/ENGINEERING_WORKFLOW.md) demonstrates explicit scenario and loss-case inputs, persisted outputs and reporting. Since v26.12.5.1, its explicitly enumerated fixed IL/CL cases share rainfall draws but retain distinct case and event identities; do not pool them or treat them as independent replicates.

The examples are repository files; obtain the matching release checkout to run them. They use synthetic inputs and demonstrate software, not calibrated catchments or accepted native selection rules.

## Development installation

From a checkout of [Chain-Frost/pyrorb](https://github.com/Chain-Frost/pyrorb), use any supported Python (3.14 preferred):

```sh
python -m pip install -e ".[dev]"
python repo-scripts/check_local.py
```

A core editable install uses `python -m pip install -e .`; edited CATG export uses the bundled, reviewed PyRomb CATG writer. See [CATG authoring](docs/RORB_GE_AUTHORING.md) and [development checks](docs/DEVELOPMENT.md). A virtual environment is optional.

## Three selectable product engines

| Engine ID | Role | Current main availability |
| --- | --- | --- |
| `python-cmd` | **Temporary project/CLI default**, CMD 6.44 compatible arithmetic | Bounded computation and original-source regression; full feature/physical qualification remains under #5. |
| `python` | Explicit independent engineering implementation; **intended long-term default** | Supported event/batch method, including merged #110/#125 mode-2 and code-2/impervious counterparts; broader accuracy remains separately qualified. |
| `rorb-cmd` | Explicit optional user-installed native CMD adapter | Verified local executable/configuration and supported inputs; no bundled binary or engine fallback. |

Projects preserve the engine/profile separately from rainfall source and method. Historical engine-less schema-1 projects retain `python`; explicitly stored choices never migrate silently. See the [engine contract](docs/ENGINES.md) and [current status](docs/STATUS.md) for supported subsets and acceptance limits.

## Development priority

The released [v26.12.4.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.4.1) includes merged [#322](https://github.com/Chain-Frost/pyrorb/pull/322): bounded complete-storm and spatial rainfall preparation, explicit conservative routing, expanded source admission, shared CMD preparation, in-memory/saved Monte Carlo, and opt-in native-style areal sampling and frequency conventions. [v26.12.5.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.12.5.1) additionally includes engineering multi-duration selection and paired loss cases (#355). The later #400 extended routing and storage integration is on main but was deliberately excluded from publication. The [current status](docs/STATUS.md), [backlog](docs/BACKLOG.md) and [bounded MVP acceptance record](docs/work/2026-12-06-pyr6-mvp-acceptance.md) distinguish published and integrated capabilities from remaining qualification. #258/#265 performance work is complete: 800,000 events took 504.871343 s on the measured #290 runtime, not a benchmark of this release. Compiled CMD remains opt-in. #9/#228/#329 retain their separate scientific and finite compatibility gates; #10/#213 final MVP remains open. No GUI work.

## Regression and outstanding acceptance

The [self-contained public regression guide](docs/REGRESSION_DATASET.md) uses one maintained register and comparator. Current bounded original-CMD evidence is **50/50 printed Q cases / 19,550 ordinates**, **48 reporting-scalar passes and two undefined all-zero peak-time incompletes**. The former 14 source exclusions were admitted by #132; 36-case results are historical. Original native gaps, authored controls and unresolved feature/site/physical qualifications remain explicit. `--snapshot` compares historical candidate outputs and does not execute the installed engine. Exact source/wheel receipts are linked from [current status](docs/STATUS.md).

The [engineering method and CMD deviation policy](docs/ENGINEERING_METHOD.md), [batch contract](docs/ENGINEERING_BATCHES.md), [single CMD feature matrix](docs/CMD_FEATURE_MATRIX.md) and open [CMD gate #5](https://github.com/Chain-Frost/pyrorb/issues/5) distinguish delivered software from scientific acceptance. Monte Carlo's independently verified software subset is admitted **provisionally**, while [#9](https://github.com/Chain-Frost/pyrorb/issues/9) remains open for native/source/statistical/physical-catchment qualification. The [release history](https://github.com/Chain-Frost/pyrorb/releases) records version-specific software changes; [#213](https://github.com/Chain-Frost/pyrorb/issues/213) records exact artifact qualification. Routine protected unattended publication and final MVP scientific acceptance remain distinct under #10/#213. Canonical reader transfer #233 and downstream compatibility migration [ryan-tools #340](https://github.com/Chain-Frost/ryan-tools/issues/340) are complete; [#231](https://github.com/Chain-Frost/pyrorb/issues/231) is closed.

## Documentation and source custody

- [Quickstart and commands](docs/QUICKSTART.md) · [documentation index](docs/README.md) · [development guide](docs/DEVELOPMENT.md) · [source register](docs/SOURCES.md) · [regression policy](docs/REGRESSION.md).
- Preserve authentic native inputs, original source identities/hashes, exact raw clocks, full horizons and frozen metrics. Approved, path-sanitised public data are versioned test evidence; original and transformed bytes are not interchangeable.
- The private investigations repository is for agent research only. No executable, manual, restricted capture, client data or private installation path is distributed. The optional RORBwin loss profile is experimental and not the default method. This project is not endorsed by RORB's authors or custodians.

Python compatibility: [24 November 2026 migration receipt](docs/work/2026-11-24-python311-compatibility.md).
