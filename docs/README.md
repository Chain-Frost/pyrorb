# PyRORB documentation

Start with the [quickstart](QUICKSTART.md) to run a synthetic storm and check
the output. The [engine guide](ENGINES.md) explains which combinations of
inputs, methods and outputs each engine supports.

For a specific release, open the guides from that [release's tag](https://github.com/Chain-Frost/pyrorb/releases).
Use [current limitations](STATUS.md) and the [CMD feature matrix](CMD_FEATURE_MATRIX.md)
to check support. Use the [evidence index](work/README.md) for the observations
and revision-specific verification behind those decisions.

## Work with an existing model

| I want to… | Guide |
| --- | --- |
| Open a saved RORB project | [PAR files](PAR_PROJECTS.md) |
| Inspect a catchment | [CATG network](CATG_NETWORK.md) · [Inspect source files](S1-INSPECTION.md) · [GE 6.52 profiles](GE_652_SOURCE_PROFILE.md) |
| Change model inputs | [Project JSON](PROJECT_JSON.md) · [Typed edits](TYPED_PROJECT_EDITING.md) · [CATG authoring](RORB_GE_AUTHORING.md) |
| Exchange files with RORB | [Read and write sources](RORB_BIDIRECTIONAL.md) · [Native CMD export](NATIVE_CMD_EXPORT.md) · [Standard project handoff](STANDARD_RORB_PROJECT.md) |
| Interpret a run | [Warnings](BEHAVIOUR_AND_WARNINGS.md) · [Printed quantities and clocks](S2_REPORTING_CONVENTIONS.md) · [Review recorded outputs](RECORDED_PRINT_REVIEW.md) |
| Share results | [Plots](RESULT_PLOTS.md) · [TUFLOW rainfall](TUFLOW_RAINFALL_EXPORT.md) · [GIS feature peaks](MCP.md#export-saved-peaks-for-a-spatial-workflow) |

## Prepare design rainfall

1. Choose the source format. See [ARR data](ARR_S6_P0.md), [legacy text files](ARR_LEGACY_TXT.md) or [BoM IFDs and temporal patterns](ARR_BOM_TP_GROSS.md).
2. Check [pattern selection and areal reduction](ARR_S6_P2_SELECTION_ARF.md), the [2026 ARF method](ARR_S6_ARF_2026_METHOD.md) and [preburst and losses](ARR_S6_P3_PREBURST_LOSSES.md).
3. [Generate design events](ARR_DESIGN_BATCH.md), [run a batch](PROJECT_BATCH_MVP.md) and [summarise the results](ARR_DETERMINISTIC_RESULTS.md).

Check the [rainfall method limits](ARR_S6_INTEGRATION.md) before comparing
results with RORBwin. The [experimental loss profile](EXPERIMENTAL_RORBWIN_652_LOSSES.md)
requires explicit selection.

## Compare events and estimate frequency

- [Organise scenarios and loss cases](ENGINEERING_WORKFLOW.md) or [compare multiple sites](MULTI_SITE.md).
- [Calibrate a model](CALIBRATION_WORKFLOW.md) and review [regional Kc estimates](REGIONAL_KC.md).
- [Choose a Monte Carlo method](MONTE_CARLO.md), [simulate or resume](MONTE_CARLO_EXECUTION.md) and [interpret weighted frequencies](MONTE_CARLO_FREQUENCY.md).
- [Compare flood frequency estimates](FFA_COMPARISON.md) and check [synthetic convergence studies](research/MONTE_CARLO_CONVERGENCE.md).

Incomplete probability coverage or failed samples can limit the frequency
estimates. A simulated frequency curve alone does not establish annual flood
probabilities for a catchment.

## Related tools

| Task | Where to start |
| --- | --- |
| Build a RORB catchment from GIS layers or typed Python inputs | [PyRomb](https://github.com/Chain-Frost/pyromb) and the [CATG-to-routing example](https://github.com/Chain-Frost/pyromb/blob/main/documentation/catg-workflow.md) |
| Author and review catchments in QGIS | [Runoff Model Builder](https://github.com/Chain-Frost/runoff-model) and the [QGIS interface guide](https://github.com/Chain-Frost/pyromb/blob/main/documentation/qgis-interface.md) |
| Read BoM IFD CSV files or use shared rainfall methods | [Ryan Hydrology](https://github.com/Chain-Frost/ryan-hydrology) and [PyRORB integration](SHARED_HYDROLOGY.md) |
| Use prepared ARR temporal patterns | [Hydrology Datapack](https://github.com/Chain-Frost/hydrology-datapack) and the [prepared-resource contract](ARR_DESIGN_BATCH.md#explicit-prepared-arr-temporal-patterns-datapack-17) |
| Fit an independent flood frequency curve for comparison | [FFA Toolkit](https://github.com/Chain-Frost/ffa-toolkit) and the [comparison guide](FFA_COMPARISON.md) |

## Check methods and support

- [CMD feature matrix](CMD_FEATURE_MATRIX.md) · [Compatibility](COMPATIBILITY.md) · [Current limitations](STATUS.md)
- [Independent routing method](ENGINEERING_METHOD.md) · [Prepared batches](ENGINEERING_BATCHES.md) · [Onset diagnostics](S2_ONSET_AUDIT.md)
- [Sources](SOURCES.md) · [Manual examples](RORB_MANUAL_EXAMPLES.md) · [Regression dataset](REGRESSION_DATASET.md)

## Develop and maintain PyRORB

- [Development](DEVELOPMENT.md) · [Naming](NAMING.md) · [Regression policy](REGRESSION.md) · [Publishing](PUBLISHING.md)
- [Agent instructions](../AGENTS.md) · [Local MCP server](MCP.md) · [Pull request template](../.github/pull_request_template.md)
- [Implementation plan](IMPLEMENTATION_PLAN.md) · [Backlog](BACKLOG.md) · [Open issues](https://github.com/Chain-Frost/pyrorb/issues)

## Find historical evidence

Start at the [evidence index](work/README.md) for dated records, the topic
index for earlier work and the tracked Markdown inventory. For specific
methods see [model integration](S1_S2_INTEGRATION.md),
[interoperability](S5_INTEROPERABILITY.md), [recorded native review](S5_RECORDED_NATIVE_REVIEW.md)
or [reference capture](REFERENCE_CAPTURE.md).
