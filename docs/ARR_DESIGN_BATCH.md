# Deterministic ARR2019 design-rainfall ensembles (issue #8)

This is a **bounded, offline, CLI/text-file** workflow, not a general ARR/RORBwin generator or a certified hydrological method. It consumes the already merged BoM IFD, ARR point/areal temporal-pattern, ARR2019 selection/ARF and legacy Data Hub preburst/loss readers. It runs the generated explicit storms through the existing [#119 event API](PROJECT_BATCH_MVP.md). There is no new numerical kernel, GUI, stochastic sampler, private repository dependency, PyTUFLOW dependency or climate/PMP default.

## Reproducible public-only demonstration

From the checkout root, with Python 3.13 or 3.14 and the package installed:

```sh
python examples/create_cmd_project.py
mkdir -p .local
python -m pyrorb.arr_design_batch examples/arr-design-config.json .local/arr-design
python -m pyrorb.project_batch cmd-example-project.json .local/arr-replayed --events .local/arr-design.events.json --engine python-cmd
```

On Windows, create `.local` with `mkdir .local` if absent. Use new filenames for every run: all six output paths are created exclusively and cannot overwrite prior results. The sample IFD and pattern CSV files are authored synthetic controls; **none of their values, coordinates or TP labels is genuine design data**.

The existing sample explicitly selects `project_il_cl`, preserving the no-preburst
workflow. The [complete-storm sample](../examples/arr-complete-storm-config.json)
instead omits mode and percentile to exercise the median complete-storm defaults,
with a deliberately selected synthetic 30-minute `[100, 0]` preburst profile:

```sh
python -m pyrorb.arr_design_batch examples/arr-complete-storm-config.json .local/arr-complete
```

Run `examples/create_cmd_project.py` first as above. The complete-storm sample keeps
the project's supplied IL/CL as full storm losses. Its profile is a test input,
not a calibrated catchment assumption or native default-pattern dataset.

The six outputs are:

| File | Meaning |
| --- | --- |
| `PREFIX.effective.json` | Exact-source hashes, BoM input units, original TP IDs/source and ensemble order, gross and once-ARF-adjusted series, prepared complete rainfall and clock, raw/applied losses, resolved preburst policy, complete requested axes, failed/unsupported input cells, per-event execution status and missing qualification |
| `PREFIX.events.json` | Standard, replayable [#119 explicit-event request](PROJECT_BATCH_MVP.md) with each prepared storm and applicable loss override; it contains no duplicate rainfall or loss transformation |
| `PREFIX.json` | Unmodified common #119 full structured routed outcomes, sites, complete time/hydrograph series and native-versus-physical volume conventions |
| `PREFIX.csv` | Common #119 per-event/per-site full-horizon CSV with design loss/preburst provenance columns, including failure rows for prepared events that cannot route |
| `PREFIX.txt` | Common #119 concise routing summary with design loss/preburst provenance |
| `PREFIX.summary.txt` | Design-level requested/produced population, resolved loss/preburst selections, explicit input-cell failures, overall non-success status and both evidence limitations |

The `.events.json` file is valid for #119 replay **when at least one event was prepared**. When no input cell could be prepared, it contains an empty `events` array for audit only; this is intentionally rejected by the #119 request parser. No invented storm or hydrograph is substituted.

## Bounded independent engineering preparation (design schema 2)

On a checkout or release containing #311, copy the synthetic schema-1 configuration to a **new** file in the same directory. Set `schema_version` to `2`, `engine` to `python`, `numerical_profile` to `engineering-v1`, and `rainfall_preparation` to `direct_gross_bins` (the schema-2 default). Use `loss: {"mode": "project_il_cl"}`. Run the same `pyrorb.arr_design_batch` command against the new config and output prefix; replay its nonempty `.events.json` with `pyrorb.project_batch ... --events ... --engine python --numerical-profile engineering-v1`. This emits direct prepared-event schema 2 and `float64/1`/`direct-gross-bins/1` provenance, retaining original source and TP identities. The actual gross bins feed the existing loss/routing kernel once. The admitted deterministic domain is published ARR2019, uniform fully pervious source model, one ISA/burst and either project IL/CL or the complete-storm method below. Burst-only legacy IL adjustments, RecIFD and unqualified combinations refuse rather than silently switching preparation. Existing design schema 1 and event schema 1 keep their Decimal/representation semantics. The default engine remains `python-cmd`. See the [qualification receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-02-issue295-direct-engineering-forcing.md); computation is not native or annual scientific acceptance.

### Engineering float64 complete storm (Assignment I, increment 1)

For the explicitly selected `python/engineering-v1` engine, use ARR2019
design schema version 2 with `direct_gross_bins` (the version 2 default)
and the same complete-storm loss object as the version 1 example.
The existing median default, explicit source-point match, exported-depth
or ratio-times-once-adjusted-burst basis and identified preburst grid apply.
The full adopted project or ARR storm IL/CL is passed to the existing
engineering routing loss kernel once. A positive prefix, including any
declared dry bins, advances the physical burst start; a zero preburst adds
no artificial prefix. The minimum dry tail and optional common elapsed
horizon must cover the entire storm. Replay uses the existing version 2
direct-bin request, and gross TUFLOW export uses the same prepared bins.

This is a uniform, pervious, single-ISA IL/CL engineering increment.
It does not admit native generated-input parity, multiple gauges or
spatial depth mappings, or change the existing Decimal/CMD contract.

## Strict configuration (schema 1)

The JSON config uses `format=python-runoff-routing-arr2019-design`, `schema_version=1`, and **exactly** the keys in [the runnable sample](../examples/arr-design-config.json). Paths resolve relative to that config. `durations_min` is an ordered axis of 1–8 exact, whole-minute BoM durations; `aep_labels` is an ordered axis of 1–6 **original BoM labels**. Only source `AEP_PERCENT` values supported by the existing ARR2019 ten-member frequency selection (50%, 20%, 10%, 5%, 2%, 1%) are admitted. There is no EY/ARI/one-in-N conversion or nearest/interpolated IFD/TP selection.

The explicit `catchment_area_km2` must equal the sum of the project's source subareas. Below 75 km², `pattern_kind=point`; at or above 75 km², `pattern_kind=areal` and the existing Table 2.5.9 area bin is used. `temporal_region` is exact source metadata, not a guessed spatial join. `arf_region` explicitly selects the *published* ARR2019 Book 2 regional coefficients (no silent Data Hub replacement). ARF eligibility and out-of-range restrictions are inherited unchanged from `arr_arf.py`; no short-duration or rare-extrapolation opt-in is exposed in this bounded workflow. Only depth-in-mm BoM source tables are supported; intensity inputs do not convert implicitly.

Each duration/AEP cell must contain **all ten** source-order patterns. A missing member, non-100% increments, unsupported bin, missing IFD label, incompatible timestep or unsupported loss/preburst adjustment fails that entire cell. Where the required frequency/area bin cannot be accepted, `unqualified_source_candidate_ids` and their original source orders remain visible, explicitly as **unqualified source candidates**, not as an invented accepted ensemble. It remains visible in `.effective.json` and `.summary.txt`; it **does not** become an incomplete ten-event numerical success. When an ensemble has ten selected members but event preparation fails, their original source IDs are still visible as input-error members, not fabricated replacement storms.

`dry_tail_min` provides an explicit, whole-minute dry routing tail after the final rainfall interval; it must divide exactly by every selected TP timestep. For each event, the adjusted ARF burst depth is repeated across the original ordered pervious subareas without spatial variability. Original burst percentages, source order and TP identities remain available unchanged. Complete-storm preparation prepends the deliberately selected profile, preserving the burst distribution and retaining both intended and represented gross increments. This workflow supports one pluviograph/ISA/loss model 1, with existing supported natural network controls and print sites.

## Loss and preburst policies

The `loss` object is required. Its omitted `mode` resolves to `legacy_complete_storm`;
an omitted `percentile` resolves to **50**, the median, for complete-storm and legacy
preburst modes. Explicit overrides are 10, 25, 50, 75 and 90. The resolved value and
whether it was defaulted are recorded. This is the owner-selected product default,
not a universal jurisdictional design recommendation; select the percentile appropriate
to the project and its source guidance.

The CLI prints the resolved loss mode, percentile, depth basis and storm-loss source
before calculation. The effective manifest and design CSV/text reports retain those
selections with the source and profile provenance.

| `loss.mode` | Rainfall passed to the engine | Initial loss passed to the engine |
| --- | --- | --- |
| `legacy_complete_storm` (default) | Explicit preburst profile followed by the unchanged design burst | Full storm IL, applied once from the start of preburst |
| `project_il_cl` | Design burst only; explicit no-preburst/adopted-loss option | Existing project IL/CL unchanged |
| `legacy_source_depth_burst_only` | Design burst only | ARR storm IL minus the exported source preburst depth, subject to explicit excess policy |
| `legacy_ratio_areal_burst_only` | Design burst only | ARR storm IL minus source ratio × once-ARF-adjusted burst depth, subject to explicit excess policy |

All preburst modes require `arr_txt`, read through the maintained `arr2016` legacy
profile, exactly matching BoM/ARR requested WGS84 coordinates, and original source
hashes. Missing source cells, unsupported durations or invalid data fail explicitly.
The complete-storm route currently requires valid ARR storm IL/CL fields even when
project losses are selected, because it uses the existing maintained source selector.
Those source values remain provenance; they do not replace the selected project losses.
This bounded legacy route does not silently convert ARR 2026 JSON into legacy data.

### Complete-storm configuration

Replace the sample configuration's `loss` object with an explicit source and profile:

```json
"loss": {
  "arr_txt": "inputs/legacy-arr.txt",
  "depth_basis": "as_exported_depth",
  "preburst_profile": {
    "id": "user-selected-60-minute-constant-prefix",
    "timestep_min": 30,
    "percentages": ["50", "50"]
  }
}
```

Here the omitted mode is `legacy_complete_storm`, percentile is 50, and
`storm_loss_source` is `project`. The project's supplied IL/CL are interpreted as
**full storm losses**. Set `storm_loss_source` explicitly to `arr` to use the ARR
source storm IL/CL instead. The audit retains both the selected and source values.
The example profile is a deliberate user choice, not a retrieved native default.

`depth_basis` must explicitly be one of:

- `as_exported_depth`: use the selected source preburst depth in mm.
- `ratio_x_areal_reduced_design_depth`: multiply its source ratio by the
  once-ARF-adjusted design-burst depth. Preserve the independent source depth and
  do not apply ARF again. This remains a separately identified preparation policy;
  it does not establish native RORBwin arithmetic equivalence.

`preburst_profile` requires a nonempty `id`, a positive integer `timestep_min`, and
1–512 finite nonnegative decimal-string percentages summing to exactly 100. Its
timestep must match each selected burst member. Its duration is the number of
percentages multiplied by that timestep; choosing a percentile alone supplies no
duration or temporal distribution.
A zero selected preburst depth produces an ordinary burst with no artificial prefix.

### Automatic RORBwin timing

For schema 1, select `loss.mode=legacy_complete_storm` and
`loss.depth_basis=ratio_x_areal_reduced_design_depth`. Set
`loss.rorbwin_default_zone` to `inland` or `coastal` in place of
`loss.preburst_profile`. The report identifies the selected
`rorbwin-652-default-preburst/1` row and its nominal and written preburst
depths. The loss audit, CSV and text report the represented written-effective
applied depth; the above-storm-IL audit uses that depth, not the nominal ratio
depth. This is a depth comparison, not computed rainfall excess. The same loss object works with the saved-plan MC preburst
configuration, which also requires its explicit `table_aep_percent`.
The full storm IL/CL apply from the first rainfall interval under the selected
routing engine. The default percentile is 50.

The supported Jordan burst durations and effective timesteps are 1 h (5 min),
2 h (5 min), 3 h (15 min), 6 h (15 min), 9 h (30 min), and 12 h (30 min,
up to and including 75 km²). Inland supports 12 h (30 min above 75 km²),
24 h (60 min), 36 h (60, 120, or 180 min), 48 h (120 min), and 72 h (180 min). The zone
choice has no effect on these Jordan rows. Unsupported combinations refuse,
including Coastal GSAM rows and positive prefixes that round entirely to zero.
Explicit user profiles remain selectable.

For deterministic 12 h Inland design, optionally set
`loss.preburst_aep_policy` to `rorbwin-652-first-ifd-column/1`. With an exact
median Data Hub cell, preparation multiplies its ratio by the event's areal
burst depth. If a cell inside the 1–50% AEP range is absent, the policy uses
the first IFD column's point depth and exact median ratio to seed preburst.
The selected event retains its own areal burst depth. The loss audit records
the ratio AEP, depth basis and rainfall operand. The batch selection manifest
retains the explicit AEP policy even if all members fail preparation. The first IFD column requires
a percentage label and depths in mm. The opt-in admits the observed 3% event
with the unbanded 100 km² areal pattern set. Point patterns and frequency-banded
sets still require their published AEP bands. Omitting the option selects the
existing exact-cell method. Saved-plan MC requires a fixed `table_aep_percent`.

[Native comparisons and limitations](work/2026-12-03-rorbwin-preburst-323.md)
Do not supply `excess_policy` in complete-storm mode: it is rejected. Preburst greater
than storm IL is legitimate; all its rainfall remains in the sequence and may generate
excess before the burst. The audit records `retained_in_complete_storm`. No IL
subtraction, clipping, loss reset at the burst boundary, or precomputed experimental
rainfall-excess transformation is applied. The selected routing engine applies its
own IL/CL rules once to the complete sequence, including any dry preburst bins.

For example, a synthetic 7 mm preburst `[7, 0]` followed by a 12 mm burst `[1.2, 10.8]`,
all at 30-minute intervals, has 19 mm gross rainfall. With full storm IL 3 mm and
CL 2 mm/h, the existing `python-cmd` full-bin CL rule gives excess `[3, 0, 0.2, 9.8]`
mm before its numerical storage rounding. The first 3 mm of excess occurs during
preburst. This is a synthetic accounting example, not a new native observation.

The complete-storm method ID is `arr2019-bom-published-arf-complete-storm-v1`.
Per-member provenance includes `prepared_gross_increments_mm`,
`prepared_gross_total_mm`, `time_edges_seconds`, `preburst_bins`,
`burst_start_seconds`, `rainfall_end_seconds` and `calculation_end_seconds`.
Simulation time zero is the start of the complete rainfall. The burst starts after
the preburst duration; the calculation horizon includes the requested dry routing tail.
`areal_increments_mm` and `areal_total_mm` continue to describe the prepared **burst**.

The combined storm's Decimal percentage representation can introduce very small
differences from the intended prefix-plus-burst depths. Both
`intended_gross_increments_mm` and `prepared_minus_intended_increments_mm` retain
that difference. `prepared_gross_total_mm` is the exact sum of the represented
increments; `prepared_total_minus_declared_depth_mm` records any difference from
the combined storm's declared depth. TUFLOW export uses the represented `prepared_gross_increments_mm`,
not a second independently constructed hyetograph. Engine-specific numerical storage
remains distinct from these Decimal preparation values.

### Existing burst-only requests

Previously saved, explicit modes keep their meaning. `project_il_cl` still applies
the supplied losses to the burst without adding preburst. It does not reinterpret
an adopted burst IL as storm IL. The two explicit legacy burst-only modes still
require `excess_policy`: choose `reject`, or the separately labelled
`clamp_burst_il_to_zero` approximation. The percentile may now be omitted to select
50, but an existing supplied percentile is retained.

The reduced IL is passed to the selected engine; rainfall excess is not calculated
and supplied to that engine a second time. Zero-clamping omits possible preburst
excess and associated routing/storage effects, so it is not interchangeable with
complete-storm preparation. Existing storm files, saved engine selections and
Monte Carlo sampling protocols are not silently migrated by this deterministic default.

### TUFLOW rainfall from the same prepared event

After preparing the batch, select an actual event ID and build its gross boundary:

```python
from pathlib import Path

from pyrorb.arr_design_batch import build_design_tuflow_rainfall, run_design_batch

result = run_design_batch(Path("design.json"))
boundary = build_design_tuflow_rainfall(result, "arr-d60-a01-tp01")
boundary.write_csv(Path("complete-storm-rain.csv"))
```

The bridge reuses the selected prepared event and its integer-second clock, without
rereading sources or repeating ARF, preburst or loss calculations. Its one column is
the event ID. It exports **gross** rainfall, including the full prefix, and does not
write or configure TUFLOW loss controls. For complete-storm input, configure the
intended TUFLOW loss mechanism with the recorded **full storm** IL/CL once; do not
subtract preburst again. The writer-only zero tail is distinct from both rainfall
duration and the routing tail. See [TUFLOW rainfall export](TUFLOW_RAINFALL_EXPORT.md)
for STEPPED timing, gross/excess distinctions and native qualification limits.

`engine` and `numerical_profile` are required, normally `python-cmd` / `cmd-6.44`.
Explicit `python` / `engineering-v1` is allowed but must be independently qualified.
Native `rorb-cmd` execution additionally requires the explicit written-depth profile below,
a hash-pinned file-backed `legacy-rorb` project and a local native configuration.
Each effective event is materialized and reparsed through the portable native exporter;
its original CATG is copied byte-exact, and its new PAR/STM and package manifest persist
under the configured native output root. Original project assets are never overwritten.

## Explicit written-depth preparation

The optional `rainfall_preparation` field defaults to `published_decimal`, preserving
existing saved requests and the full published-ARF calculation. To prepare the
two-decimal storm-depth contract used for the bounded RORBwin comparison, select:

```json
"rainfall_preparation": "published_arf_stm_2dp"
```

This profile first calculates the existing published ARF-adjusted depth, then rounds
that total to 0.01 mm with explicit decimal HALF_EVEN rounding. It disaggregates the
prepared total using the original percentages and supplies that same prepared total
to the selected engine. The engine continues to own its numerical storage,
normalization and loss application; rainfall preparation never applies losses twice.
Source temporal percentages must already have 0.01% resolution. Higher-precision
patterns fail explicitly rather than being silently rounded or renormalized.
Only `loss.mode=project_il_cl`, with no preburst adjustment, is admitted for this profile.

The effective manifest retains `published_areal_total_mm`, the complete published and
prepared increment vectors, `prepared_depth_minus_published_mm`, the selected policy
and actual event input. Existing `areal_total_mm` and `areal_increments_mm` describe
the prepared input passed to execution. The method ID is
`arr2019-bom-published-arf-stm-2dp-burst-only-v1`.

This is a **published-ARF plus written-depth policy**, not an implementation of
RORBwin's internal ARF/transcendental helpers. HALF_EVEN is this policy's specified
tie rule, not a claim that every native formatter tie has been qualified. Agreement
of prepared depths with original native storm files must be assessed for the selected
sources; `native_arf_arithmetic_parity` remains `not_assessed`. Original native
rainfall files remain authoritative when strict input identity is required.
Matching input preparation does not establish RORBwin/CMD solver equivalence.

For a native run, use `engine=rorb-cmd`, `numerical_profile=cmd-6.44` and:

```powershell
py -3.13 -m pyrorb.arr_design_batch design.json results/design --native-config native.json
```

The native configuration must explicitly bind the installed executable, SHA-256,
version, output root and print mapping. Missing configuration or an unsupported source
fails without selecting a Python engine. Reports bind the prepared package manifest
and native capture separately. Preparing a native package is not a native execution;
only genuine inspected native results populate a successful native outcome.

## Acceptance and limitations

**Two different claims must remain separate.** A run with complete ten-member cells and 100% `computed_unvalidated` routed outcomes is a successful *software workflow*, not generated-input parity against a native RORBwin/CMD effective storm and not routed numerical parity. The manifest retains `generated_input_reference_status=not_assessed` and `routed_native_reference_status=not_assessed` even for a green run. Current loss/preburst and RORBwin rounding precision residuals remain under [#8](https://github.com/Chain-Frost/pyrorb/issues/8); full CMD source/numerical qualification is separately tracked under [#5](https://github.com/Chain-Frost/pyrorb/issues/5).

No universal representative-event rule or critical-duration selection is applied. The manifest records both as **not selected / unverified**. Neither an ensemble median nor first-above-median/tie ordering is asserted without a pinned build/mode-specific reference. Every selected duration, AEP and original TP remains available for a later independently evidenced selection study.

Validation levels: synthetic source/pattern/ARF/IL checks; separate generated-input manifest/replay checks; current #119 routing source/wheel tests; **pending** original-native effective storm comparisons; **pending** generated-storm routed comparisons. Do not promote any one level to a later one. Advanced #114–#118 capabilities remain deferred. Monte Carlo #9 remains separate from this deterministic workflow. Bounded #137/#175 written-input work is complete; the distinct native internal-input/routed gates remain under #8. The median default and explicit complete-storm software under [#272](https://github.com/Chain-Frost/pyrorb/issues/272)/[#273](https://github.com/Chain-Frost/pyrorb/issues/273) do not close native default-pattern, routed, physical or annual-frequency acceptance.

**Review correction (15 November 2026):** for the explicit ratio-derived legacy preburst mode, the source preburst depth is audit-only. The selected `excess_policy` is enforced **after** ratio × areal rainfall is materialised, not against the unused exported depth. Source-depth mode continues to reject source preburst greater than storm IL. The regression includes both the above-source-IL/below-applied-IL acceptance case and the above-applied-IL rejection case.


### Declared engineering common horizon and TP aliases

For an explicitly comparable engineering duration study use the Python API
`run_design_batch(config_path, calculation_horizon_min=300)` (choose the
appropriate common elapsed horizon in minutes). The configured dry tail is a
minimum. Every actual complete storm, including its preburst, must fit with
that tail on its original timestep. No default horizon or saved input is
changed. Distinct duration timesteps can be compared by the explicit
engineering median-peak rule when their complete original grids cover
the same declared elapsed horizon. Native representative and
critical-duration equivalence are not implied.
See [engineering result selection](ARR_DETERMINISTIC_RESULTS.md).

New effective records and design CSV rows include the TP01–TP10 presentation
alias and source-order/context fields. The stable internal event ID already
contains its duration/AEP-axis/TP ordinal; retain it for exact replay and joins.


### Explicit prepared ARR temporal patterns (Datapack #17)

Install the optional `pyrorb[arr]` extra. The existing `temporal_patterns`
configuration value (and `read_pattern_file` API) accepts an explicit JSON
reference to verified installed Datapack resources, in addition to unchanged
CSV/ZIP inputs. No original source CSV, ZIP, provider access, or mandatory
PMP Toolkit dependency is needed. Use `Registry.file_resource` and
`Registry.reference` from a compatible Toolkit installation with an
independently pinned trusted index to obtain the paths, resource IDs, schema
IDs, versions and digests. The consumer rehashes the actual bytes supplied
to PyArrow; a caller-authored reference is not by itself proof of pack
admission.

For a practical reference, create the JSON file at the installed data root
(or another directory containing the selected profile), using the exact
resource identifiers and schema IDs supplied by the Datapack manifest:

```python
import json
from pathlib import Path

from pmp_toolkit.data.contract import TrustedIndex
from pmp_toolkit.data.registry import Registry
from pyrorb.arr_patterns import read_pattern_file

root = Path("datapacks").absolute()
registry = Registry(root, TrustedIndex(Path("trusted-index.json"), index_sha256))


def pin(resource_id, schema_id):
    ref = registry.reference(resource_id)
    with registry.file_resource(resource_id, schema_id, "parquet") as (path, _):
        return {
            "path": path.relative_to(root).as_posix(),
            "resource_id": ref.resource_id,
            "resource_version": ref.resource_version,
            "schema_id": ref.resource_schema,
            "sha256": ref.sha256,
        }


reference = root / "rwest-point.json"
with reference.open("x", encoding="utf-8") as stream:
    json.dump(
        {
            "format": "pyrorb-arr-prepared-patterns-v1",
            "family": "point",
            "pack_version": registry.pack.pack_version,
            "profile": registry.pack.profile,
            "manifest_sha256": registry.pack.manifest_sha256,
            "trusted_index_sha256": registry.trusted_index_sha256,
            "archive_code": "Rwest",
            "components": [{"increments": "Rwest_Increments.csv", "allstats": "Rwest_AllStats .csv"}],
            "patterns": pin("arr.tp.point.patterns", "arr.tp.point.patterns-v1"),
            "allstats": pin("arr.tp.point.allstats", "arr.tp.point.allstats-v1"),
        },
        stream,
    )
patterns = read_pattern_file(reference, kind="point")
```

The four verified local resource identities (version `1.0.0`) are
`arr.tp.point.patterns`, `arr.tp.point.allstats`, `arr.tp.areal.patterns` and
`arr.tp.areal.allstats`, each with its corresponding `-v1` schema.
These are the actual manifest identifiers in the
[installed transport receipt](https://github.com/Chain-Frost/pmp-toolkit/pull/80#issuecomment-7450192063).
Set `index_sha256` to the independently obtained digest of the explicitly
selected profile's index. The resource identifiers and schema versions do not
depend on the pack envelope generation. Set `temporal_patterns` in the
existing design JSON to the path of this reference; keep the explicit
`pattern_kind`, `temporal_region`, area, duration and AEP axes. For a combined
archive, explicitly list the selected component member pairs (including their
original whitespace). Select the original region label, not the archive code.
The loader preserves Parquet row order and original member/row identities,
retains AllStats separately (including extra rows), and uses the existing
numerical selector without changing bins or filling missing events.
No implicit geographic assignment or latest-profile selection is provided.

A prepared source's `source_sha256` and `raw_bytes` identify the reference JSON,
not an original ZIP. Its two `members` identify the actual Parquet payloads.
Its `prepared` provenance retains the pack, resource, archive and row identities;
design reports include the reference selection. The same reference may be used
where saved MC plans consume `read_pattern_file`; saved plans must bind the
new reference's hash, and the effective request also binds both Parquet
resource files independently. The descriptor and its contained data must remain
available under the effective-request directory on replay. Do not reuse a
previous CSV/ZIP-bound plan hash or reinterpret a source-bound RecIFD admission.
Source precision follows the verified float64 Parquet conversion; Decimal
values are reconstructed via their shortest round-trip string without rainfall
normalisation. The 32-archive installed production comparison remains a
separate acceptance gate.

## Temporal pattern interchange

Keep the original Increments CSV or a verified Datapack reference. Preserve
the event identifier as text, duration and step in minutes, area in km² and
ordered interval percentages. A 60-minute burst with 20-minute increments
of 40, 0 and 60 percent gives 8, 0 and 12 mm for a 20 mm depth. Removing the
dry interval changes the storm. A declared rounding budget may admit a source
residual for inspection. Direct storm generation still requires exactly 100%.

A [PyTUFLOW comparison](https://github.com/Chain-Frost/pyrorb/issues/63)
used version 1.4.1's point and areal CSV parsers on ten synthetic events per
family. Ordinary records agreed on event order, identity, timing, region,
band or area and increments. Two boundary cases prevent direct substitution.
Both parsers converted event ID `001` to integer `1` and ignored a fourth
increment after the three expected fields. PyRORB retained `001` and refused
the additional increment. A converted table alone cannot recover those
distinctions. Keep selection, source authentication and validation in PyRORB.
