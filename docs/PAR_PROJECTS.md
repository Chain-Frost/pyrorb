# PAR-led RORB project import — CLI and Python API

The [bounded import scope #140](https://github.com/Chain-Frost/pyrorb/issues/140) supports **RORB CMD** saved parameter files with the characterised `# BEGIN`/`# END` field layout. The bounded RORBwin profiles support supplied DESIGN and direct-depth FIT STMs with one burst and IL/CL. The five-subarea legacy and populated ARR2016 DESIGN profiles come from [#144](https://github.com/Chain-Frost/pyrorb/issues/144). [#413](https://github.com/Chain-Frost/pyrorb/issues/413) covers nine- and ten-subarea lumped DESIGN, three-interstation observed DESIGN and six-subarea direct FIT. Other recognised RORBwin saved PARs, old computational CAT and combined DAT inputs are outside this import scope.

## Inspect an existing PAR without loading its dependencies

```sh
python -m pyrorb.project_json inspect-par "/existing/inputs/model.par"
```

The JSON inspection includes `kind`, `status`, `supported`, original byte SHA-256, original catchment/storm references and parsed parameter values when supported, plus diagnostics. This command does not follow file references. Equivalently:

```python
from pathlib import Path
from pyrorb.rorb_par import inspect_par_bytes, read_par_file

inspection = read_par_file(Path("/existing/inputs/model.par"))
# For in-memory data: inspection = inspect_par_bytes(source_bytes)
if inspection.parameters is not None:
    print(inspection.parameters.catchment_reference, inspection.parameters.storm_reference)
```

## Import by following the filenames in a supported PAR

```sh
python -m pyrorb.project_json import-rorb example legacy-rorb "/existing/inputs/model.par" "/workspace/project.json"
```

The importer selects each active embedded CATG/STM filename relative to the **PAR directory**. It never searches the process current directory or arbitrary folders. `--base DIR` explicitly changes the relative reference base, including relative overrides:

```sh
python -m pyrorb.project_json import-rorb example legacy-rorb "/existing/inputs/model.par" "/workspace/project.json" --base "/separate/input-tree"
```

Existing destination directories must exist. Imports never overwrite the project JSON or an occupied staged asset directory. `sources/<project-stem>/parameters.par`, `catchment.catg` (or supported graphical `.cat`) and `storm.stm` store **original exact bytes** and role-distinct SHA-256 identities. Preserve the entire project directory when relocating it.

## Repair a moved project and verify an edit

If both dependencies are missing, the importer reports both selected paths
and override flags before staging. Check the paths against the intended event.
Use a common base for intact relative paths or specify each file explicitly.

```sh
python -m pyrorb.project_json import-rorb creek legacy-rorb old/model.par creek.json --base inputs --catchment basin.catg --storm wet.stm
```

For a supported simple routing reach, save a revised length in a new project
directory and compare the original and relocated calculations. Run this
example once in a directory where `revision` does not exist.

```python
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from pyrorb.engine_execution import run_engine_project
from pyrorb.project_json import load_project, save_project_as

source = Path("creek.json")
run = load_project(source).run
first, *rest = run.catchment.reaches
updated = replace(first, length_km=Decimal("4.125"))
catchment = replace(run.catchment, reaches=(updated, *rest))
target = Path("revision/creek.json")
target.parent.mkdir()
save_project_as(source, target, effective_run=replace(run, catchment=catchment))
for path in (source, target):
    result = run_engine_project(path)
    print(path, result.status, result.physical_time_hours, result.hydrographs)
```

The edited length is a project overlay. The staged CATG remains byte-identical.
For a separate editable file use the [source-backed CATG workflow](RORB_GE_AUTHORING.md#editing-an-existing-catg).
If inspection rejects a saved PAR dialect, moving the files cannot add the
missing parser or solver support.

## Uniform direct interval-depth DESIGN rainfall

The importer recognises the single-burst, single-pluviograph DESIGN layout with
header flags `1,1,0,-99`, `Pluviograph 1` and a zero start increment. Each
value gives mm of rainfall in one interval and applies uniformly to the
catchment's ordered subareas. The routing horizon can extend past the final
rainfall interval. The project reopens the same hash-pinned STM bytes and
exports its typed `direct_interval_depth` basis and `interval_depths_mm`.
Percentage DESIGN files continue to use temporal percentages and separate
subarea depths.

The reference `python-cmd` implementation and the optional `rorb-cmd`
adapter support the bounded natural-reach, lumped IL/CL profile. Both
use the supplied interval depths directly. The compiled CMD implementation
does not cover this profile. For supported rainfall-only inputs, persist
the independent engine at import with `--engine python`, or pass
`engine=EngineSelection.for_engine("python")` to `import_rorb_project`.

The observed variant preserves three tab-separated discharge series on their
common inclusive clock. Project import binds them in order to three
computational `7.1` print sites, including the terminal site. The bounded
observed CMD profile uses lumped routing with the supplied losses in the
first interstation area and zero losses in the other two areas. It requires
pervious natural reaches and the characterised +2 translation. Native
configuration maps the calculated sites in order to `Hyd001`, `Hyd003`
and `Hyd005`. The paired observations use the intervening columns.

```sh
python -m pyrorb.project_json import-rorb example explicit model.par project.json --engine python
python -m pyrorb.project_json run project.json result.json
```

## Bounded RORBwin saved-settings source

The characterised RORBwin 6.52 captures use input mode 2 (separate existing
catchment/storm) and a supported complete DESIGN control profile.
The decoder is separate from the CMD parser. It validates the legacy
default tables or the bounded populated ensemble-marker tables, extracts
exact Decimal routing/loss tokens, and binds the two active references
to supported original CATG and DESIGN STM bytes. The existing STM supplies timestep,
calculation horizon, rainfall and any represented combined preburst;
the saved generation horizon and other dormant rainfall settings are not
substituted. Inspection support alone does not establish dependency closure.

Use the same import command and explicit overrides below; no format flag,
native executable or private checkout is needed. The loader records the
parameter source kind after verifying staged bytes, not by filename. All
original saved records are retained unchanged, including unused settings.
This is a read-only saved-file import, not a RORBwin writer. The existing
typed project run can be executed using an explicitly selected supported
Python engine; its computation does not establish RORBwin parity. Native
CMD execution, CMD package export and original-CMD capture review refuse
unqualified saved-PAR conversion. Do not pass a saved RORBwin PAR to the
CMD parser. Generated storm/ensemble/MC modes, other controls, other
layouts and unsupported input closure remain outside these profiles.

The [bounded native save/reopen receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-01-issue144-saved-par-characterisation.md#native-savereopen-experiment-disposition--1-december-2026)
corroborates the legacy-marker configuration. The subsequent
[persisted-tuple comparison](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-01-issue144-saved-par-characterisation.md#matched-populated-ensemble-state-disposition)
establishes the same complete supplied event when populated ensemble
settings remain saved. The first 755-record ensemble variant is now an
effective importer candidate. It requires the observed generation
selector/control records, homogeneous repeated loss pairs, default
unused routing entries, five-subarea/default spatial controls, and the
observed numeric-record/sentinel layout. The retained coefficients and
data slots must be finite; non-sentinel depth slots must be nonnegative.
Their values are not used for calculation. Only the supplied CATG/STM
references are followed; the retained generation paths remain in the
original PAR. The reader's activity metadata is scoped to the
`supplied_storm_projection`, not a claim about native file-existence
requirements. A mode-2 token or ensemble marker by itself is insufficient.
The native match covers the tested tuple and event, not every data
variation accepted by these structural software guards.

The nine- and ten-subarea spatial layouts use the first saved routing and
IL/CL pairs. Their retained generation controls, spatial factors and repeated
inactive loss records are validated structurally and kept with the staged
PAR. Supply the original CATG with one intermediate print and an unprinted
terminal outlet, and its direct-depth DESIGN STM. The reference implementation
of `python-cmd` runs that event and keeps the terminal discharge as a
diagnostic. The [original-project receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-issue413-original-supplied-design.md)
records four matched original events.

The [three-interstation profile](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-issue413-original-interstation-design.md)
uses the supplied direct-depth DESIGN STM with three observed hydrographs
and the original 11-subarea CATG with three ordered code-7.1 gauges. The first
three routing and loss pairs apply to their respective interstation areas.
The run keeps the observed and calculated hydrographs at each site. This
mode-2 profile can retain a saved Monte Carlo marker. The supplied STM
controls the event, and the inactive Monte Carlo records stay in the PAR.

The [fixed-loss direct FIT profile](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-issue413-original-direct-fit.md)
keeps the 758-record PAR, six-subarea CATG and named-pluviograph FIT STM.
It uses the first Kc, exponent and IL/CL pairs and returns calculated and
observed discharge at the terminal gauge. The original observed data
remain intact when the source observation extends past the calculation
horizon. Native equivalence for this event uses the unchanged saved losses.

## Run an original saved RORBwin project

PyRORB supports characterised original saved profiles through the entry points
below. Keep the original PAR, CATG and rainfall resources together, or pass
explicit file overrides if the saved paths came from a different machine.
[PR #430](https://github.com/Chain-Frost/pyrorb/pull/430) integrated these
workflows. See [delivery status and limitations](STATUS.md#engineering-workflows)
for the qualified populations and remaining differences.

| Saved project | Entry point |
| --- | --- |
| DESIGN or FIT with an active supplied storm | [Import the PAR with its CATG and STM](#import-by-following-the-filenames-in-a-supported-par) |
| ARR2016 deterministic ensemble | [Generate DESIGN STM files or run the ensemble](#generate-or-run-saved-arr2016-ensembles) |
| Uniform point ensemble with the characterised long-duration generation discrepancy | [Run the archived storms with the original project](#route-captured-filtered-point-storms) |
| ARR2016 Monte Carlo | [Run new seeded draws and optionally produce a frequency summary](#run-a-supported-saved-monte-carlo-project) |

## Generate or run saved ARR2016 ensembles

Use the saved PAR and its referenced CATG, BoM IFD table, Data Hub text
file and point or areal temporal-pattern CSV. Relative references are
resolved from the PAR location. The flags below relocate historical paths.

```sh
python -m pyrorb.saved_ensemble model.par results/storms --stm-only \
  --catchment model.catg --ifd ifd.csv --data-hub data.txt --patterns increments.csv
```

The output directory must be new and its parent must exist. Each saved
probability, duration and temporal pattern produces one canonical DESIGN
STM named for its event. The files preserve the generated timestep,
calculation horizon, pattern weights and ordered subarea depths. The text
format uses PyRORB's standard STM writer.

The saved ensemble importer also supports the characterised uniform point-pattern
saves with an explicit storm area and unfiltered areal saves with spatial factors
stored by duration. It applies the saved storm area to rainfall preparation and
keeps CATG subarea areas and computational order for routing. These profiles use
the active saved routing and loss pair.

For the characterised spatial point-pattern saves, PyRORB also applies
embedded-burst filtering on the saved timestep grid. When the Data Hub omits
the nine-hour preburst row, this profile carries forward the six-hour preburst
depth and redistributes it on the nine-hour storm grid.

### Route captured filtered point storms

The long-duration uniform point profile can route DESIGN STMs from a retained
RORBwin run. Use a directory containing either the original RORBwin event
filenames or PyRORB's canonical event filenames. Supply one file per saved
probability, duration and pattern above 12 hours. PyRORB also accepts captured
storms through 12 hours and regenerates any missing shorter storms from the
original IFD and temporal patterns. Use the original IFD, Data Hub and pattern
files to resolve the saved selections.

```sh
python -m pyrorb.saved_ensemble model.par results/replay \
  --captured-storms native-stms --catchment model.catg --ifd ifd.csv \
  --data-hub data.txt --patterns increments.csv
```

The command checks the captured timestep, dry prefix, calculation horizon and
uniform rainfall depth layout against the saved profile before routing. When
the native identification comments are present, it verifies the AEP, duration,
point-pattern number, saved area and IFD point depth. It also checks that the
recorded areal burst depth agrees with the supplied uniform depths and that the
reported pre-burst is dry. It retains a digest binding ordered event IDs to
captured STM bytes with the original input hashes. It uses the PAR's routing and loss settings and the CATG's print
sites. Captured-ensemble reports retain the requested hydrographs and event
clocks. A CATG with no print sites produces an internal outlet diagnostic.
The long-duration regeneration discrepancy remains open for this profile.

The canonical result reader can inspect RORBwin 6.52 Monte Carlo reports with
multiple durations. `mc_duration_events` preserves the printed duration, division,
run, rainfall, loss and peak tokens. `mc_duration_outputs` retains each peak
ordinal and description, and `mc_routing_warnings` retains native convergence
messages at their original line numbers. These reports remain partial. They lack
the exact effective storm inputs and probability weights needed for numerical
replay of an archived draw.

For the characterised active Monte Carlo saves, the PAR reader identifies the
CATG, BoM IFD, ARR Data Hub and temporal-pattern references and records the
original duration, horizon, area and embedded-burst filter selectors. The
native run reports supply the captured sample count. The seed remains unbound.

### Run a supported saved Monte Carlo project

```bash
python -m pyrorb.saved_monte_carlo model.par --seed 413 --samples-per-division 50 > simulation.jsonl
```

The command runs new seeded draws through `python-cmd` and defaults to the
reference implementation. Use `--cmd-implementation numba` with the optional
`compiled` dependencies to select the existing compiled implementation.
Saved controls outside the compiled implementation's supported profiles return
an explicit unsupported result. The reference implementation remains available.
It reads the saved catchment, rainfall settings and all selected durations.
The supported original profiles use point or areal temporal patterns, pervious
subareas and constant loss factors in one or two routing areas. For the
two-area profiles, the saved routing coefficients are applied in computational
order and the same sampled loss adjustment is applied in each area. PyRORB
reads the saved pattern CSV to select the appropriate pattern pool and retains
the original duration selection. Its large-area short-duration ARF calculation
uses the same saved division boundaries as the other durations. The default is
100 rainfall divisions, as in the archived runs. `--divisions` adjusts
the allocation for an explicitly different run. Use `--catchment`, `--ifd`,
`--data-hub` or `--patterns` for relocated dependencies.

The Python API `pyrorb.saved_monte_carlo.iter_saved_monte_carlo` yields each
sample, its effective rainfall and loss and the complete selected-engine outcome.
The command writes those same records to standard output. Results are reported
as new seeded PyRORB draws with numerical status `computed_unvalidated`.
If an individual event exceeds a fixed storage's rated range, its record
contains a numerical error and the iterator continues with the remaining draws.


Add `--frequency-summary` to write one JSON report of the peaks at each
original IFD target by duration and print site, followed by the critical
durations for each target. The Python API is
`pyrorb.saved_monte_carlo.summarize_saved_monte_carlo`.

```bash
python -m pyrorb.saved_monte_carlo model.par --seed 413 --samples-per-division 50 --frequency-summary > frequency.json
```

The report uses all successful peaks, including zeros, and retains the
frequency reliability flags. Report sites follow the catchment's control order.
Code 16 contributes the storage outflow and inflow series, in that order.
Their `print_id` values use the existing storage series identifiers. The report
includes the rare target when the original IFD contains a verified repeated
terminal rare column. New plans for that input use sampling policy version 3.
The rarest rainfall division uses the repeated source depth at its rare edge.
Earlier plan versions replay using their stored policy. A duration with missing
or failed draws reports its status and draw counts. A critical duration is only
reported for a site and target that could be evaluated at every saved duration.
The report retains the original targets. The saved-PAR native regression scores
20% AEP and rarer. A fresh seeded report records RORBwin parity as unassessed.


To run the same generated storms in `python-cmd`, omit `--stm-only` and
provide a new result prefix such as `results/run`. The command writes
the standard batch JSON, CSV and text reports. Python callers can use
`export_saved_ensemble_stms` and `run_saved_ensemble` in
`pyrorb.saved_ensemble`.

The supported fixed-loss profiles include saved 50% AEP, 0.5 EY, 0.2 EY
and selected AEPs down to 1 in 500. Long durations use the witnessed
100 or 500 km² areal patterns. Short-duration runs use the saved
point-pattern file, including cases above the published areal threshold.
The supported 12- to 72-hour spatial ensembles also bind the saved
storm-area override, ordered subarea rainfall factors, embedded-burst
filter and median pre-burst table. The supported distributed 24-hour
profile also binds the two active routing and loss pairs to the original
interstation boundary. These profiles use the saved fixed
losses or the verified regional losses selected by the PAR. The exported
storms and routed results have
separate validation receipts.
See the [bounded native comparison](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-06-issue413-original-generated-ensemble.md).

## Save a generated ensemble or Monte Carlo scenario

For supported ARR2016 saves that generate storms from their active resources,
import once into a **new** directory. Specify the source paths at import with
`--catchment`, `--ifd`, `--data-hub` and `--patterns` if the original PAR
references cannot be used. Import prepares storms or validates all sampling
plans without routing. The MC counts and seed are explicit fresh choices.
The small counts below illustrate a software check only.

```sh
python -m pyrorb.saved_ensemble design.par design --import-project
python -m pyrorb.saved_ensemble design/project.json results/design --project
python -m pyrorb.saved_monte_carlo simulation.par --import-project simulation --seed 47 --divisions 2 --samples-per-division 1
python -m pyrorb.saved_monte_carlo simulation/project.json --project > draws.jsonl
python -m pyrorb.saved_monte_carlo simulation/project.json --project --frequency-summary > frequency.json
```

Project frequency summaries include `project_id` and the SHA-256 of the
loaded project JSON (`project_sha256`), even for incomplete populations.
Use this hash to distinguish routing edits that share the same rainfall
assets and draw plans. Direct PAR summaries retain their existing format.

The generated branch of the existing JSON project contract uses schema 4.
Schemas 1–3 keep their previous meanings. Keep the JSON and its five
SHA-256-pinned assets together. Reopen checks the original PAR, CATG, IFD,
Data Hub and temporal-pattern bytes. The saved reader resolves the active
selectors afresh against the staged assets. Dormant references stay in the
original PAR. The embedded model contains the first generated storm or a
zero-rain MC seed. Use the generated commands to execute the scenario.
The generic single-storm engine refuses unprocessed rainfall assets.

The Python import equivalents are `pyrorb.saved_ensemble.import_saved_ensemble`
and `pyrorb.saved_monte_carlo.import_saved_monte_carlo`. Each returns the new
JSON path. The example changes the first routing Kc, selects the first ten
events in source order, and keeps the original JSON and original inputs intact.

```python
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from pyrorb.project_json import EmbeddedRun, load_project, write_project
from pyrorb.saved_ensemble import run_ensemble_project
from pyrorb.saved_monte_carlo import iter_monte_carlo_project

loaded = load_project(Path("design/project.json"))
axis = loaded.project.generation
assert axis is not None and axis.mode == "ensemble"
parameters = loaded.run.parameters
first, *others = parameters.routing
routing = (replace(first, kc=Decimal("8.5")), *others)
run = replace(loaded.run, parameters=replace(parameters, routing=routing))
scenario = replace(
    loaded.project,
    identifier="kc-8p5",
    model_source=EmbeddedRun(run),
    generation=replace(axis, event_ids=axis.event_ids[:10]),
)
destination = Path("design/kc-8p5.json")
write_project(destination, scenario)
result = run_ensemble_project(destination)

mc = load_project(Path("simulation/project.json")).project
assert mc.generation is not None and mc.generation.mode == "monte_carlo"
trial = replace(mc, identifier="seed-48", generation=replace(mc.generation, seed=48))
trial_path = Path("simulation/seed-48.json")
write_project(trial_path, trial)
for draw in iter_monte_carlo_project(trial_path):
    print(draw.outcome.event_id, draw.outcome.status)
```

Use `save_project_as(source, destination)` to copy the verified closure to an
existing empty directory. Give each variant a distinct project ID. The JSON
hash identifies the exact scenario. Source hashes and original event IDs
remain available for pairing. Changing routing alone preserves the MC draw
domain. Changing a sampling input can change plan and draw identities.

Editable controls include Kc, m, IL and CL on the existing ISA rows, a
nonempty ordered subset of generated event IDs, and the MC seed, division
count and samples per division. MC losses must remain shared across ISAs.
Unknown or reordered events, changes to the seed storm, catchment or
structural controls, and CLI input overrides on reopen are rejected.
The saved PAR remains authoritative for the storm-area override, axes,
spatial factors, pattern pool, horizon, filtering, ARF and preburst method.
To change these fixed selectors, import another supported source. Captured
long-duration point storms still require the separate replay command above.
Fresh MC runs make no claim of native sample identity or scientific acceptance.

## Read-only ARR2016 candidate inspection

For other observed 754/755/758/784/785/818-record saved ARR2016 ensemble
and MC layouts outside the effective profiles, the canonical reader exposes
the saved controls, selector record, candidate references and all 495 pairs
in the fixed-width parameter table. The source token `NaN` is preserved and
its numeric view is `None`. The original routing/loss candidates at records
21 and 22 remain available under `parameter_candidates`. Activity is unverified.

```sh
python -m pyrorb.project_json inspect-par "/existing/inputs/model.par" --source-fields
```

The optional `source_fields` JSON array contains record numbers and raw text.
Inspection of a scenario whose active settings are unverified exits with status 1
and still emits its available source fields.

```python
from pathlib import Path
from pyrorb.rorb_readers.readers import read_rorb_file

document = read_rorb_file(Path("model.par"))
if document.kind == "saved_settings" and document.status == "partial":
    table = document.section("saved_parameter_table")
    for row, tokens in zip(table.rows, table.source_tokens, strict=True):
        print(row["line"], row["slot"], row["pair"], tokens)
```

The rows retain `active=None` for unproved references and parameters.
The exact tokens in `source_tokens` are authoritative; the numeric row
values are convenience floats. The product inspector/importer continues to
refuse these unqualified ARR2016 scenarios. Unknown or ambiguous anchors
are not used to locate parameter/reference fields. Do not use this inspection
to follow inactive paths, generate rainfall or create a runnable model.

## Explicit file overrides

A stale embedded filename or intentionally selected replacement is resolved by its role:

```sh
python -m pyrorb.project_json import-rorb example legacy-rorb "/existing/inputs/model.par" "/workspace/project.json" --catchment "/overrides/new catchment.catg" --storm "/overrides/updated storm.stm"
```

An override always replaces its embedded reference. The resulting `source_bindings` records `role`, `declared_reference` (PAR spelling), `selected_reference`, `origin` (`explicit`, `embedded`, or `override`), `resolved_source` (import-time evidence only), and `staged` (hash-pinned project-relative path). Reopening uses only staged paths, **not** `resolved_source` or embedded filename spelling.

Quote paths at the shell boundary. The reader handles quoted filename tokens, spaces and backslashes deliberately. POSIX systems refuse foreign absolute Windows drive/UNC references rather than guessing mount points or resolving a same-named file. On Windows, a local drive or UNC reference can be selected normally; a drive-relative path such as `C:folder\\file.catg` is ambiguous and rejected. Diagnostics name the missing role, declared token and `--catchment`/`--storm` override mechanism.

## API, edit, save and reopen

```python
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from pyrorb.project_json import import_rorb_project, load_project, save_project_as, write_project

target = Path("/workspace/project.json")
project = import_rorb_project(
    target,
    identifier="example",
    rainfall_profile="legacy-rorb",
    parameters=Path("/existing/inputs/model.par"),
    catchment=Path("/overrides/new catchment.catg"),  # optional
    # storm=Path("/overrides/event.stm"),             # optional
    # base_directory=Path("/separate/input-tree"),   # optional
)
write_project(target, project)

loaded = load_project(target)
first = loaded.run.parameters.routing[0]
new_routing = (replace(first, kc=Decimal("12.75")), *loaded.run.parameters.routing[1:])
edited_run = replace(
    loaded.run,
    parameters=replace(loaded.run.parameters, routing=new_routing),
)
save_project_as(target, Path("/another-workspace/edited.json"), effective_run=edited_run)
assert load_project(Path("/another-workspace/edited.json")).run == edited_run
```

On save, the effective `RunModel` is stored in schema-3 `effective_run`, while original CATG, STM and PAR evidence and source binding choices remain immutable. The selected engine remains unchanged. `load_project(...).run`, run dispatch, and `export-run` consume the effective model. An S1 run document can also be edited and saved without Python scripting:

```sh
python -m pyrorb.project_json export-run "/workspace/project.json" "/workspace/effective-run.json"
# Edit the typed S1 run JSON using a text editor.
python -m pyrorb.project_json save-run "/workspace/project.json" "/workspace/effective-run.json" "/another-workspace/edited.json"
python -m pyrorb.project_json inspect "/another-workspace/edited.json"
```

**Distinctions:** original-source inspection/re-emission retains original bytes, edited project JSON stores effective semantic values, and standalone native CMD package generation is implemented separately by #141. When the #141 exporter is integrated, the shared dispatcher delegates to it:

```sh
python -m pyrorb.project_json export-native "/workspace/project.json" "/workspace/native-package" --target cmd-6.44
# Or add --events /workspace/selected-events.json for a selected explicit-event batch.
```

Until the #141 module is present, the dispatcher returns an actionable error rather than inventing a native package. `export-run` emits **only** S1 JSON; it is not a runnable CMD package. The original PAR remains immutable even when its effective values or selected input path have changed.

For direct `rorb-cmd` execution through the existing S0 capture adapter, a changed effective CATG or STM is explicitly rejected **before a native process launches**: that adapter uses original staged input bytes and cannot represent those edits. It also rejects native verbosity other than 3 rather than silently upgrading it. Recorded-native review of an original CMD capture likewise rejects an effective CATG/STM edit before any printed-Q comparison; such input differences must never be labelled numerical discrepancies. The separate #141 native exporter can serialise supported edited STM and preserve explicit verbosity settings. `python-cmd` works from the effective typed model without substituting an engine.

## Limits and safety

Only supported modern graphical CATG, DESIGN STM, characterised single-burst CMD PAR and the bounded saved RORBwin DESIGN profile above are admitted. A known RORBwin saved PAR cannot execute as CMD through fallback or unqualified conversion. No native executable is launched during import. Files are size bounded, hash-checked and contained within the project root on reopen; relocation checks existing directory components for symlinks **before** creating any child directory. Rejected relocation leaves external directories untouched. No generated native goldens or original inputs are modified. On systems without the original Windows drive/UNC mapping, supply a local override rather than assuming equivalent filenames.
