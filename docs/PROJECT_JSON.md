# PyRORB project files

A JSON project connects a catchment and storm to a routing engine. Use the
[quickstart](QUICKSTART.md) for a runnable project or the [PAR guide](PAR_PROJECTS.md)
to import existing files. Project and embedded model versions are independent.

## Which schema do I have?

| Schema | How to read it |
| --- | --- |
| 1 | Legacy projects without an engine use `python/engineering-v1`. |
| 2 | Ordinary projects store the engine and numerical profile. New projects default to `python-cmd/cmd-6.44`. |
| 3 | Source bindings or an edited effective model accompany the original inputs. |
| 4 | Generated scenarios store a generation request. Keep the five pinned assets with the project and use the [generated scenario workflow](PAR_PROJECTS.md). |

Keep the selected engine separate from `rainfall_profile`. A successful
structural check does not verify the numerical method.

## Architecture and source identities

An ordinary project stores a typed `RunModel` directly (`embedded-run`) or
references the original PAR, CATG and STM files by relative path and SHA-256
(`rorb-files`). Both supply the same typed calculation model.

Only PAR-led import follows embedded references during import. It stages
the selected bytes and records overrides. Reopening uses the staged files.
Preserve computational order even when the drawing order differs.

The rainfall profile can be `explicit`, `legacy-rorb` or `arr-2026v1`.
External assets carry independent profile IDs, paths and hashes. Use the
[design rainfall workflow](ARR_DESIGN_BATCH.md) to prepare storms from source data.

## Example JSON shape

This illustrates an ordinary schema-2 project. SHA-256 placeholders below **must be replaced** with actual 64-character lowercase hex digests. No rainfall values in this document are recommended defaults.

```json
{
  "format": "python-runoff-routing-project",
  "schema_version": 2,
  "engine": {"id": "python-cmd", "numerical_profile": "cmd-6.44"},
  "project_id": "example-one",
  "rainfall_profile": "legacy-rorb",
  "model_source": {
    "kind": "rorb-files",
    "parameters": {"path": "inputs/reference.par", "sha256": "<actual sha256>"},
    "catchment": {"path": "inputs/catchment.catg", "sha256": "<actual sha256>"},
    "storm": {"path": "inputs/storm.stm", "sha256": "<actual sha256>"}
  },
  "external_assets": []
}
```

The alternative embedded source is a JSON object of the form `{"kind": "embedded-run", "run": <existing S1 RunModel JSON object>}`. The S1 document preserves exact unit strings, Decimal numeric strings, stable identities and computational order.

## Python API

```python
from pathlib import Path

from pyrorb.project_json import (
    EmbeddedRun,
    Project,
    import_rorb_project,
    load_project,
    project_from_json,
    project_to_json,
    write_project,
)
from pyrorb.rorb_model import RunModel

target = Path(r"C:\models\case\project.json")
project = import_rorb_project(
    target,
    identifier="case-one",
    rainfall_profile="legacy-rorb",
    parameters=target.parent / "reference.par",
    catchment=target.parent / "catchment.catg",
    storm=target.parent / "storm.stm",
)
write_project(target, project)  # exclusive create: never overwrite
loaded = load_project(target)
assert isinstance(loaded.run, RunModel)

# For a pre-existing S1 RunModel named 'run':
# write_project(target, Project("case-one", "explicit", EmbeddedRun(run)))
```

To create and inspect a new project from Windows PowerShell, run

```powershell
py -3.14 -m pyrorb.project_json import-rorb case-one legacy-rorb "C:\models\case\reference.par" "C:\models\case\catchment.catg" "C:\models\case\storm.stm" "C:\models\case\project.json"
py -3.14 -m pyrorb.project_json validate "C:\models\case\project.json"
py -3.14 -m pyrorb.project_json inspect "C:\models\case\project.json"
```

The validation output deliberately reports `structural_only` and `numerical_parity: not_assessed`; it never launches RORB or the Python solver.

## PAR-led import and editable source-bound projects

See [the end-to-end CLI/API examples and exact path semantics](PAR_PROJECTS.md). Original PAR/CATG/STM files are hash-pinned and remain byte-identical; an edited S1 run is stored as an effective settings overlay (project schema 3). `load_project(path).run`, selected-engine execution and `export-run` consume the effective typed model, not stale original parameters. `save_project_as` creates a new manifest and copies the immutable source closure if the project is relocated; it never overwrites files. For a runnable native package, use [CMD export](NATIVE_CMD_EXPORT.md).

## Security and path rules

File references use forward-slash project-relative paths even on Windows. The selected project directory itself can be local, mapped drive or UNC. Entries reject absolute/drive/UNC references, parent traversal, empty path components and unsafe separators. Readers deliberately resolve symlinks **solely to establish physical containment**, verify original SHA-256 and impose a 64 MiB first-slice file-size bound. Original path spelling and source bytes are retained. Exclusive-create writes never clobber a file.

## Input limits

The CMD importer accepts characterised graphical CATG content, including
supported files named `.cat`. Plain computational CAT and combined DAT files
are excluded. Use the [saved RORBwin workflow](PAR_PROJECTS.md#run-an-original-saved-rorbwin-project)
for supported RORBwin settings. The single-storm runner requires prepared rainfall.

## Project-to-project comparison and S1 export (no solver)

`compare_project_files(left: Path, right: Path)` loads and hash-validates both projects, then compares **the exact typed S1 RunModel**, **rainfall-method profile** and **external asset descriptors** independently. Different project IDs or source storage routes (embedded versus original RORB files) do not by themselves prevent equivalence.

`configuration_equal` requires all three comparisons to match, and the first 24 differing field paths are recorded deterministically. It is **not** native or routed-hydrograph parity. The result always records `numerical_parity: not_assessed`.

`export_run_json(project_path, destination)` writes the existing S1 schema-1 RunModel JSON after verifying project sources and returns the new file SHA-256. That interchange intentionally omits the original project manifest, file hashes, rainfall method and asset registry. Retain the source project file for full provenance.

CLI examples:

```powershell
py -3.14 -m pyrorb.project_json compare "C:\models\historic\project.json" "C:\models\converted\project.json"
py -3.14 -m pyrorb.project_json export-run "C:\models\historic\project.json" "C:\models\historic\run.json"
```

Exit codes for compare: **0** when the verified configurations match, **1** when both are valid but different, and **2** for invalid source or usage. No command launches RORB, invokes the S2 solver, adjusts rainfall or alters original legacy source bytes.

Historic and current ARR rainfall-method profiles deliberately compare as **different** even if the underlying nominal S1 storm model happens to be identical.

## Run and compare stored projects

Use the [engine API](ENGINES.md#json-schema-and-selection) for the stored
selection and [project batches](PROJECT_BATCH_MVP.md) for ordered events.
Compare physical times separately from native printed clocks.

compare_routed_projects(left,right) requires the same declared rainfall profile and separately compares S1 model identity, external asset descriptors, print-location identities and *exact* Python ordinates. There is no tolerance change, time shift or guess about a native HydNNN column.

```powershell
py -3.14 -m pyrorb.project_json run "C:\models\case\project.json" "C:\models\case\python-result.json"
py -3.14 -m pyrorb.project_json compare-runs "C:\models\historic\project.json" "C:\models\converted\project.json"
```

The run command writes one exclusive-create JSON report and returns 0 only when successful; a missing, unsupported, or existing destination returns 2. compare-runs returns 0 when both verified configurations and outputs match, 1 for valid differences and 2 for invalid/unsupported input. Existing compare is configuration-only and does not invoke the solver. Long-form model-elapsed CSV is available via ExecutedProject.to_csv().

Native CMD/GUI comparison requires separately verified engine hashes, raw reference data, explicit print-site mapping and the frozen S2 tolerance policy; none is automatically inferred from an equal Python result.

## Portable source comparisons and Windows filenames

Project comparison checks source **identity and content** independently of its relative storage path. External assets are compared in declared order by ID, role, data profile and SHA-256. A renamed or relocated asset with identical verified bytes is still the same input; `external_asset_paths_equal` reports whether the storage paths also match. Different bytes, identifiers, roles, profiles or ordering remain configuration differences. Both projects independently verify all recorded source hashes before comparison.

Portable relative filenames are validated against Windows behaviour even when inspected on another operating system. Reserved device names (`CON`, `NUL`, `AUX`, `PRN`, `COM1`–`COM9`, `LPT1`–`LPT9` and their device-name variants) and components ending in a space or dot are rejected rather than being silently normalised. Unicode ordinary filenames remain supported; project roots themselves may be local, mapped or UNC.

This is a source/provenance safeguard, not a native RORB or rainfall-method parity claim.

## S5-P2 SHA-pinned CMD reference diagnostic

The [S5 native review contract](RECORDED_PRINT_REVIEW.md#verify-a-pinned-reference) documents the `review-native` CLI. An actual 201-row CMD replay verified source evidence but **failed frozen printed parity: 11/201 within budget, maximum 0.22707849 m³/s**. The native column mapping is caller-asserted; numerical acceptance remains `unassessed`.

## Interoperability evidence

PyRORB includes its own report readers. See the [interoperability guide](S5_INTEROPERABILITY.md)
and [historical acceptance record](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-15-issue143-s5-acceptance.md)
for the original reader environment and portability checks.

The [five genuine native CMD 6.44 runs](work/2026-11-16-issue143-native-acceptance.md)
used the reviewed #142 dependency in an external installed-wheel environment:
5/5 relocated emitted PARs ran successfully, 15 input files stayed
byte-exact and 1,005 native ordinates were retained. Native portability
does not establish numerical equivalence or physical output-site identity;
gate #5 and physical/numerical qualification remain open; the authorised authentic 490-event 6.45 reader population was admitted as an alternative to the unlocated historical 420-event corpus.
