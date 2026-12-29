# Standard RORB project handoff

Use `pyrorb.native_export.export_standard_cmd_project` to package already
prepared effective design storms for an independent native CMD operator.
The API uses the maintained CATG, CMD V2 PAR and DESIGN STM codecs and reparses
every emitted triplet. It stages a new inputs-only deliverable and records the
stored PyRORB engine without changing it. Ordinary `export-native` packages
continue to use their existing layout and launcher.

```text
RORB/
  Data/
    IFD/
    ARR_DataHub/
    Adopted/
  GIS/
    Catchment.gpkg
    Subareas.gpkg
    Reaches.gpkg
    Nodes.gpkg
    Centroids.gpkg
  Ensembles/<run-id>/
    <model>.catg
    <member>.par
    Storms/
    Results/
  EnsemblesCC/<horizon>-<SSP>/<run-id>/
    <model>.catg
    <member>.par
    Storms/
    Results/
  MonteCarlo/<scenario>/<run-id>/
    <model>.catg
    <loss-case-and-sample>.par
    Inputs/
    Results/
  README.txt
  manifest.json
```

## Worked project

With PyRORB installed, run this command from the source checkout. Provide a
new destination and an existing parent. The optional `--gis` flag requires
GDAL's `ogr2ogr` on PATH and adds the authored synthetic GeoPackages.

```sh
python examples/standard_rorb_project.py ./RORB --gis
```

The recipe authors one graphical catchment using the bundled PyRomb writer.
It includes two baseline members, two synthetic future members, and two
selected climate Monte Carlo draws with distinct initial losses and one shared
STM. All cells use the 60-minute 1% rainfall AEP. The case with 0.5 mm sampled
IL and 1 mm preburst reaches the explicit zero floor. The synthetic future
depths and prescribed ARF of one illustrate custody and reporting only.
The package also preserves the synthetic BoM-shaped CSVs and ARR input
examples by hash. The example and the generated package use public synthetic
data.

## Prepare a real delivery

Construct each `NativeProjectRun` from already resolved `NativeProjectMember`
records. Supply the effective `NativeExportEvent`, rainfall AEP as a fraction,
duration in minutes, TP ordinal and original ARR event ID. Preserve the
whole-catchment ARF for each cell and the applicable method and limits.
Use the exact ordered subarea depths and pattern increments in the effective
DESIGN STM. Direct interval-depth profiles remain outside the current native export contract. Spatial factor
units and the reference AEP/duration belong in the adopted GIS provenance.
The STM holds actual per-cell rainfall. A GIS intensity percentage describes
the reference intensity ratio for a subarea.

Use `bom-ifd-2016` for the unadjusted baseline run. A climate ensemble needs
an explicit horizon, SSP and adjustment policy. For a climate Monte Carlo
run, use its horizon-SSP as the scenario ID under `MonteCarlo`. Pass the
original draw ID and loss case for each selected conditional event.
The whole-catchment ARF and gross subarea burst depths must be fixed
across members of a cell. A combined DESIGN STM retains both preburst and
burst in its total. The exporter compares the burst after applying the
exact ratio of its burst weights to all storm weights. Keep the original storm IL, preburst deduction and effective
continuing loss. The exporter checks that effective PAR initial loss equals
storm IL less the stated deduction, floored at zero. If the STM includes
preburst rainfall, the additional loss deduction must be zero. Within each
rainfall cell, every TP alias identifies one original ARR ID and burst pattern
across selected draws. An explicit deterministic
selection rule and each selected member's export status go in the adopted
input register. Compute selection and report status for the assessed
population using the maintained [design report tools](ARR_DESIGN_BATCH.md)
and keep engineering reports clearly identified.

Register supported source files as explicit `NativeProjectAsset` inputs
under the source project's directory. Each `SourceFile` pins a portable
relative path and SHA-256. Use `bom_ifd` for BoM CSV, `arr_datahub` for ARR TXT
and `point_patterns`, `areal_patterns` or `areal_statistics` for the
corresponding CSVs. Declare a supported legacy ARR profile where appropriate.
Admission of areal statistics as source data is the caller's responsibility.
Record the original source and download metadata in provenance and bind the
IFD and increments hashes from each run where available. The exporter
copies only these registered originals. Use a separate project or run folder
for additional applications and unsupported native settings.

Provide all five closed GeoPackages together when available. GIS sources are
copied byte-exact. The exporter checks file identity, modern GeoPackage
signature and absence of active SQLite sidecars. Validate the adopted
CRS, layers, geometry and joins using the upstream GIS workflow before
registering the files. The example has this GIS mapping.

| GeoPackage | Stable fields and units |
| --- | --- |
| Catchment | `ID` identifies the catchment and `area_km2` gives its area. Preserve any source `Longitude` and `Latitude` centroid attributes in geographic degrees. |
| Subareas | `ID` identifies the source and `area` is area in km². `SP` represents percent of the reference intensity. `entry_node_id` and `outlet_id` bind the subarea to the network. |
| Reaches | `id` identifies the reach, `t` is the reach type, `s` is the source slope field and `length_km` gives length in km. `from_node_id` and `to_node_id` identify the ordered endpoints. |
| Nodes | `id` identifies the node, `out` flags the output location and `subarea_id` associates an entry with its rainfall source. |
| Centroids | `id` binds the centroid to its subarea, `fi` is the example's reference intensity percentage and `entry_node_id` records the network entry. |

All five example layers use GDA94 / MGA zone 50 (EPSG:28350), with geometry
coordinates in metres. Preserve the adopted CRS and field meanings of real
source files. Include the CRS and provenance in the asset description.
An input package with omitted GIS leaves `GIS/` empty.

## Native operator and reporting

The package contains CMD V2 event parameter files for a separately installed
RORB CMD 6.44. Move or copy the package to a new location. Copy a selected
run directory to fresh scratch before each native invocation and retain its
relative STMs. For a minimal scratch folder, use
`prepare_standard_cmd_event` with the delivered PAR path, a new scratch
destination and the PAR/CATG/STM hashes from the manifest and input register.
That helper copies just the three selected inputs, preserves their relative
paths, and returns the copied PAR path without calling RORB. From that scratch directory, pass the exact selected PAR file
to the executable. On a Windows UNC share, use `pushd` or a mapped working
directory. Preserve input and executable hashes, the exact working
directory and invocation, and actual native output identities. Archive native
OUT/CSV under the selected run's `Results/` with separate, clearly labelled
PyRORB reports. Existing reports and scratch files are excluded during export.
Use one writer per destination. Native output generation and the actual
UNC launch behaviour remain operator checks.

The RORBwin saved PAR includes design and sampling settings outside the CMD
event dialect. PyRORB has no saved-MC writer for that dialect. The Monte Carlo
subtree exports the selected original conditional event inputs and does not
resample. A fresh native full rainfall-frequency Monte Carlo run is a separate
experiment. Conditional sensitivity spreads and summaries of loss case
versus rainfall AEP should retain the assessed event population, units and
site identities. Use the maintained [Monte Carlo reports](MONTE_CARLO_EXECUTION.md)
for applicable analyses and keep annual frequency estimates and confidence
bounds separately identified.

The work receipt is [available here](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-27-issue459-standard-project.md). See the [original native
package guide](NATIVE_CMD_EXPORT.md) for the existing single-event export and
independent execution procedure.
