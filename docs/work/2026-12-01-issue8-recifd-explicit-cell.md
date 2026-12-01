# PY-G — explicit ARR Data Hub 2026v1 single-cell preparation

Candidate stacked on accepted #286 head `3f0789e5bf9f9a7a4507e99e56a26167fb73b2e0`. Related #8/#63/#33.
Owner follow-through on the bounded proposal; no broader automatic ARR2026
method or third-party dependency is admitted.

## Source and scientific boundary

Existing ARR JSON/TXT, RecIFD, point/areal CSV/ZIP and Book 2 methods are
reused. #193 established unchanged published ARF equations, not automatic
2026 applicability. One owner-held original TXT export was privately
inspected directly from original bytes: three RecIFD baseline matrices,
25 durations by 13 AEP percentages each, all 975 depth cells finite and
nonnegative. This is a raw inventory, not execution of the canonical parser
or verification of the location's hydrological applicability. No original
project data or source bytes are redistributed. The matching TP archive and
independent original-cell admission are outstanding. Another Library JSON
source could not be materialised. Public executable controls use the
existing synthetic RecIFD and pattern sources.

## First bounded profile

Use the same `python -m pyrorb.arr_design_batch CONFIG PREFIX` API/CLI,
with the distinct `python-runoff-routing-arr2026-explicit-design` config
format. One exact source table/baseline, duration and percentage AEP, one
explicit point or areal TP cell and ten **explicitly declared** member IDs
in original source order. Ten is a bounded admission for this reporting
recipe, not a claim of universal ARR2026 cohort size. Require original byte
hashes, matching table name/baseline, literal region/area/frequency source
cell, and the entire declared membership. No fallback, nearest cell,
renumbering, legacy area/frequency mapping or resampling.

The caller must establish that the selected RecIFD is point rainfall in
mm before ARF, that the explicitly selected published Book 2 regional
equation applies, and that project IL/CL are adopted burst losses for this
no-preburst calculation. Record separate nonempty applicability references
for IFD/ARF, TP cell and losses. A declared reference is not automatically
scientifically verified. Only baseline-as-exported with no further climate
uplift, published ARF once, and explicitly adopted burst IL/CL are admitted.
Other layers remain unprocessed; they cannot activate an adjustment.
Existing ARF equation and applicability limits remain unchanged. No
implicit 2026 coefficient import, region lookup, climate change, automatic
preburst, loss conversion, MC or native RORBwin rule.

## Configuration example (synthetic)

Copy `tests/fixtures/arr/2026v1-minimal.json` and
`examples/arr-design-synthetic-patterns.csv` next to an explicit project
created from the supplied synthetic run (2 km2). Fill exact original
SHA-256 strings for both copied files. All paths are relative to config.

```json
{
  "format": "python-runoff-routing-arr2026-explicit-design",
  "schema_version": 1,
  "project": "project.json",
  "recifd": {
    "path": "2026v1-minimal.json",
    "sha256": "<original RecIFD SHA-256>",
    "dataset_name": "Default Current (2030) Baseline",
    "baseline": "current_2030",
    "depth_basis": "point_depth_as_exported_mm",
    "climate_policy": "AS_EXPORTED_NO_FURTHER_UPLIFT",
    "arf_policy": "published_book2_once",
    "applicability_reference": "authored synthetic point-depth/ARF control"
  },
  "temporal_patterns": "arr-design-synthetic-patterns.csv",
  "pattern_kind": "point",
  "temporal_region": "SyntheticPoint",
  "tp_cell": {
    "sha256": "<original TP source SHA-256>",
    "area_bin": null,
    "aep_band": "rare",
    "event_ids": ["0001","0002","0003","0004","0005","0006","0007","0008","0009","0010"],
    "applicability_reference": "authored synthetic explicit TP cohort"
  },
  "arf_region": "South-West Western Australia",
  "catchment_area_km2": "2",
  "durations_min": [60],
  "aep_labels": ["1% AEP"],
  "dry_tail_min": 120,
  "engine": "python-cmd",
  "numerical_profile": "cmd-6.44",
  "loss": {
    "mode": "project_il_cl",
    "basis": "adopted_burst_no_preburst",
    "applicability_reference": "authored synthetic adopted burst IL/CL"
  }
}
```

The common six output files, persisted result summariser, #119 replay and
shared TUFLOW gross exporter are reused. The new effective/report format
identifiers separate the profile from ARR2019; existing legacy config,
report formats and numerical outputs are retained. Provenance includes
version, table, source units, baseline, original hashes, centroid/outlet
metadata, unapplied layers, source-order IDs, explicit applicability
references, actual increments, IL/CL basis and physical time grid.
Engineering selection is limited to the admitted population, not a
qualified native or cross-duration selection. The native reference
candidate is unset for RecIFD. The read-only summary requires both source
records and the explicit admission and binds their hashes, source metadata,
ordered cohort, cell and prepared-member provenance. It refuses altered or
missing admission fields rather than promoting inconsistent reports into
complete populations. Genuine failed cells remain visible. This is persisted
record consistency, not a rehash of unavailable original sources.

## Validation

Candidate pending exact-head CI and independent review. Existing source
and isolated-wheel quality tests exercise the explicit synthetic workflow,
direct replay, raw/adjusted rainfall, source aliases, reports and gross
exports, baseline and hash refusals, incomplete areal cohort, explicitly
different source frequency label, missing policy and invalid probability
label. An exact artifact receipt compares both lanes after checking and
normalising only the explicitly identified source-locator fields. No new
workflow or third-party runtime dependency. Coordinate shared ARF application
helper and quality gate with PERF-D #290/#291 and PY-A before integration.
No native runs, original-source hydrological acceptance, ARR2026 climate or
preburst implementation, or PyTUFLOW runtime comparison claimed. #63 remains
an optional interoperability evaluation; do not reopen #71 or add PyTUFLOW
unless independently useful.
