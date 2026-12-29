# Practical engineering campaign organisation

For the inputs-only native CATG/PAR handoff, see the [standard RORB project](STANDARD_RORB_PROJECT.md).

The [public synthetic example](../examples/engineering_campaign.py) composes
the maintained design and Monte Carlo APIs. It is not another engine, project
schema or production campaign manager. It uses no client data, native process,
GIS package or optional compiler. All values and scenario depths are invented.

From a checkout with the current package installed:

```sh
python examples/engineering_campaign.py --sources examples --output synthetic-campaign
```

Choose a new output directory whose parent exists. The source root is explicit,
not the script location or the current working directory. The recipe reserves
the new campaign root, calculates into its own `.staging` directory and
publishes that directory as `RORB` only after every expected execution
succeeds, reports close, and the original input hashes still agree.
A failed attempt retains its staging files for inspection. Do not treat a
staged directory as published, and do not resume it by modifying frozen
requests. Choose another fresh root for a new campaign.

```text
synthetic-campaign/RORB/
  gis/                            # placeholder for separately adopted GIS
  Ensembles/                      # base deterministic
  CCNear/                         # near deterministic
  CCFar/                          # far deterministic
  MonteCarlo/
    case-IL1_CL0p1/               # base only: fixed IL/CL pair
    case-IL3_CL0p2/               # base only: another fixed IL/CL pair
    case-index.json
    case-summary.csv
  _archive/                       # placeholder, never populated automatically
  publication-index.json          # relative files and SHA-256, not a project schema
```

The root and its publication destination must be exclusively controlled by
one writer. The example does not promise transactional publication on an
arbitrary shared/network filesystem, protect against a hostile concurrent
writer or perform recursive moves/deletions of existing projects. It
does not automatically archive or overwrite any earlier campaign. Keep
archive and adopted GIS paths outside the calculation process. Do not
follow links or junctions when manually moving an old tree; resolve source
and target physical paths, confirm containment, check for collisions, then
verify all relative paths and file hashes after a deliberate copy. A rename
on the same filesystem is used only for the newly reserved staging root.
Hash the index independently if authenticity, not merely integrity, matters.

## Inputs and scope

The base table is the original synthetic BoM-shaped source; the near
and far tables are separately authored synthetic depth tables. The source
values are 12, 13.2 and 15.6 mm respectively at the 60-minute 1% cell.
The published-method design API applies its admitted ARF once and uses
explicit burst IL 1 mm and CL 0.1 mm/h. No further rainfall uplift or
real ARR climate factor is applied. The index names the baseline, climate
policy, result kind, fixed losses, engine/profile and source hashes.
For real work, record the source baseline and separately approved
rainfall/IL/CL policies. When a current source already includes uplift,
do not apply the full historical-to-target multiplier a second time.
See [ARR preparation](ARR_DESIGN_BATCH.md) and the
[explicit RecIFD cell receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-01-issue8-recifd-explicit-cell.md).

The original [deterministic recipe](../examples/deterministic_design_workflow.py)
remains the place to demonstrate common horizons, middle-member brackets,
actual hydrographs and TUFLOW gross boundaries. This campaign calls the
same maintained design and persisted summary APIs; it does not implement
another selection algorithm. Native selection remains unverified (#152).

Monte Carlo is base-only. The recipe uses two explicitly enumerated
fixed IL/CL pairs in a common-draw sensitivity experiment, not a Cartesian
grid. Pass any ordered list with the Python recipe's
`run_campaign(sources, output, [(10.0, 1.0), (20.0, 1.0), (20.0, 2.5)])`
or supply a JSON file with `--loss-cases cases.json`:

```json
[
  {"case_id": "low", "initial_loss_mm": "10", "continuing_loss_mm_h": "1"},
  {"case_id": "middle", "initial_loss_mm": "20", "continuing_loss_mm_h": "1"},
  {"case_id": "high", "initial_loss_mm": "20", "continuing_loss_mm_h": "2.5"}
]
```

These are exactly three fixed storm IL (mm) / CL (mm/h) cases in the given
order. Each has its own project, saved plan, effective inputs, checkpoint
and frequency report. A common draw population and stratum/index identify
corresponding rainfall and original TP draws; case-specific sample/event
identities remain distinct. The existing loss/preburst policy is unchanged.
Do not pool the cases or treat them as independent replicates. Historical
independent plans remain independent and their saved bytes are not rebound.
The case index records execution statuses and shared/case population IDs;
failed execution retains the staged case reports and refuses publication.
See [MC execution](MONTE_CARLO_EXECUTION.md#paired-fixed-loss-plans) for the
general Python and text-input entry points.

The six draws per case intentionally model only rainfall AEP fractions
0.01–0.02. Routing success does not imply a complete distribution:
0.01 represented mass, 0.98 unmodelled frequent tail and 0.01 unmodelled
rare tail. The canonical frequency outputs retain the incomplete status,
nullable point and finite-ledger bounds. The case table projects those
fields, named masses, percentage/1-in-Y targets, sampling method/confidence
and probability margin, and qualification statuses from the persisted
reports without recomputing statistics. Blank numeric fields mean
unavailable; never replace them with zero, an invented midpoint or a
discharge confidence limit. Finite-ledger bounds account for all unresolved
mass, not just rainfall tails; the conditional sampling screen is not a
discharge interval or a population annual flood confidence interval.
The existing actual-event representative writer separately replays the
conditional brackets for the represented domain during the new campaign;
its index retains sample, original TP, site and actual event identities.
It is not a native representative or annual quantile.

## Read-only reporting after relocation

The publication index has relative report paths. Existing result JSON
may retain absolute historical source locators; these are provenance,
not a mandate to reopen those original locations. Preserve their bytes.
Move/copy a complete campaign only when writers have finished, retain
the original source/report hashes, and keep the exact original PyRORB
code/runtime (and wheel artifact if required by the checkpoint).
Use a separate existing reporting output directory and new output prefixes.

```sh
python -m pyrorb.arr_result_summary relocated/RORB/Ensembles/design.effective.json relocated/RORB/Ensembles/design.json reports/base
python -m pyrorb.monte_carlo_execution frequency relocated/RORB/MonteCarlo/case-IL1_CL0p1/project.json relocated/RORB/MonteCarlo/case-IL1_CL0p1/effective.jsonl relocated/RORB/MonteCarlo/case-IL1_CL0p1/computed.jsonl reports/mc-base --aep 0.01 --aep 0.02
```

The MC command intentionally exits 2 for incomplete quantiles while
publishing diagnostic outputs. Neither operation routes events. The
frequency reader verifies the current explicit project/request/ledger and
their source hashes. Do not substitute another package revision or rewrite
paths inside an immutable request. New frequency reports have new
historical locator fields; numerical, coverage and qualification fields
must agree. Representative replay is a different, opt-in compute operation.

For Windows, keep ordinary input/output spelling (including mapped drive or
UNC) for I/O and display. Resolve only for containment/physical identity.
The example does not open a GPKG or SQLite URI. Actual Windows UNC read-only
GPKG validation, CRS/feature/geometry checks and write safeguards belong to
the downstream GIS workflow; do not use a generic file URI as proof of
read-only access. Native file-package relocation already has a distinct
[accepted procedure](NATIVE_CMD_EXPORT.md).

## Discovery

Use [MCP setup and API reference](MCP.md) for the current optional local
server. The MC APIs are available as Python/CLI, not MCP write actions.
For frequency, representative and persisted input contracts see
[MC execution](MONTE_CARLO_EXECUTION.md) and [frequency](MONTE_CARLO_FREQUENCY.md).
Use the canonical reader and [TUFLOW export](TUFLOW_RAINFALL_EXPORT.md) for
their respective file contracts. GIS subdivision/authoring and combined/
single-layer GPKG publication remain ryan-tools/PyRomb responsibilities.
The independent scientific gates #8, #9, #148, #152 and #228 remain open.
