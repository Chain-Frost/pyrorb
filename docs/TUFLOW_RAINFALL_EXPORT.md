# RORB to TUFLOW rainfall boundary export

Convert one standard RORB OUT report using the canonical PyRORB reader, without running either solver.
The API and CLI explicitly select gross rainfall or rainfall excess, named printed columns,
and an unused output path. No ryan-tools, pandas, TUFLOW or native RORB installation is required.

## Usage

```sh
python -m pyrorb.tuflow_rainfall report.out rainfall.csv --kind gross --column Subarea_A_mm --column Subarea_Q_mm
```

```python
from pathlib import Path
from pyrorb.tuflow_rainfall import export_tuflow_rainfall

result = export_tuflow_rainfall(
    Path("report.out"),
    Path("rainfall.csv"),
    kind="gross",
    columns=("Subarea_A_mm", "Subarea_Q_mm"),
)
print(result.columns, result.totals_mm, result.reported_totals_mm)
```

Use `Catchment_mm` for the printed catchment series, or `Subarea_<label>_mm` for
an exact printed subarea label. Uniform direct-depth OUT reports may print only `Catchment_mm`;
no individual subarea columns or physical mapping are inferred. Repeat `--column` to select multiple columns in output order.
If the selected kind occurs more than once, inspect the canonical numbered sections and use
`--section N` (Python: `section=N`) for the intended `rainfall_N`. No implicit first-match
selection. `build_tuflow_rainfall(document, ...)` returns the same boundary without writing.
`--kind excess` explicitly selects rainfall-excess depths; never substitute it for gross rainfall,
or apply RORB losses again in TUFLOW when the intended input is already net of those losses.
The source report is read-only. The destination must have a CSV extension and an existing
parent directory; an existing file is not overwritten.

## Prepared gross interval-depth input (Python API)

For externally prepared storms (e.g. PMP Toolkit), use the same canonical writer
without creating a synthetic RORB report or inventing printed-source provenance:

```python
from decimal import Decimal
from pathlib import Path

from pyrorb.tuflow_rainfall import build_prepared_tuflow_rainfall

boundary = build_prepared_tuflow_rainfall(
    kind="gross",
    columns=("Rain_A_mm", "Rain_B_mm"),
    time_edges_seconds=(0, 450, 900, 1350),
    depths_mm=(
        (Decimal("3.00"), Decimal(0), Decimal("1.25")),
        (Decimal("1.25"), Decimal(0), Decimal("5.50")),
    ),
)
boundary.write_csv(Path("prepared-rain.csv"))
assert boundary.totals_mm == (Decimal("4.25"), Decimal("6.75"))
assert boundary.time_edges_seconds[-1] == 1350
```

Each column is an explicitly identified series of finite nonnegative Decimal
interval depths in mm, not intensity, and the integer-second clock starts at zero.
Column names must be nonblank, printable ASCII without surrounding whitespace,
commas, quotes, case-insensitive duplicates or the reserved Time_hours header.
The caller owns the physical column-to-boundary mapping and the original storm,
climate/ARF selection and spatial provenance. This entry point accepts **gross
only**. It neither derives losses nor accepts rainfall excess as gross.

Only a uniform timestep is currently admitted; a shorter final or other
nonuniform interval is refused rather than resampled. Each absolute time edge
(including any needed boundary-only tail) is converted to hours rounded to 15
decimal places (half-even, redundant trailing zeros omitted). This avoids
accumulated rounding for e.g. five-minute steps; binary64 consumption must
preserve each timestamp within one microsecond and distinct times. Exact source
integer seconds stay in the receipt. Decimal depths retain their original
numeric values. The same STEPPED zero-anchor, interval-end and conditional dry
tail implementation and CSV serialization are used for both source kinds. The
dry tail, when necessary, is not a physical rainfall interval and does not
change the source duration or totals. The prepared receipt deliberately has
no OUT hash, printed totals or printed-step fields. This is a Python API only;
the report-derived CLI and receipts are unchanged.

The existing native fixed-step 450-second two-series control in #253 is
supporting evidence for this format. Synthetic tests independently compare
the new writer's numeric rows with the established control and check the
recurring five-minute clock. No new native solver run is claimed. See
[the work record](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-29-issue257-prepared-tuflow-rainfall.md) for limits.

### Prepared PMP exchange with declared units

Use `pyrorb.rainfall_exchange.prepare_gross_rainfall` when the supplier can
declare the units and physical area of each already-prepared rainfall column.
The API retains the supplier's labels, numeric values, order and source
reference alongside the converted inputs.

| Quantity | Canonical | Accepted case-sensitive labels |
| --- | --- | --- |
| Gross depth accumulated in each interval | `mm` | `mm`, `millimetre`, `millimeter`, `cm`, `centimetre`, `centimeter`, `m`, `metre`, `meter` |
| Physical area per ordered rainfall column | `km2` | `km2`, `km²`, `km^2`, `km**2`, `square kilometre`, `square kilometer`, `ha`, `hectare`, `m2`, `m²`, `m^2`, `m**2`, `square metre`, `square meter` |
| Elapsed time at interval edges | `s` | `s`, `second`, `min`, `minute`, `h`, `hr`, `hour` |

```python
from decimal import Decimal
from pathlib import Path

from pyrorb.rainfall_exchange import GrossRainfallUnits, prepare_gross_rainfall

receipt = prepare_gross_rainfall(
    kind="gross",
    columns=("A", "B"),
    interval_depths=((Decimal(6), Decimal(0), Decimal(2)), (Decimal(3), Decimal(0), Decimal(1))),
    areas=(Decimal(200), Decimal(300)),
    time_edges=(0, Decimal("0.125"), Decimal("0.250"), Decimal("0.375")),
    units=GrossRainfallUnits(depth="mm", area="ha", time="h"),
    source_reference="PMP assessment E-03, rainfall and spatial allocation receipt",
)
assert receipt.time_edges_seconds == (0, 450, 900, 1350)
assert receipt.gross_volume_m3 == 28_000
receipt.tuflow_boundary.write_csv(Path("prepared-rain.csv"))
stm = receipt.design_stm(title="PMP event E-03", calculation_increments=8, model_subarea_order=("B", "A"))
with Path("prepared-rain.stm").open("xb") as stream:
    stream.write(stm)
```

Area and rainfall magnitudes use finite `Decimal` values. Time edges declared
in seconds use integers. Edges in minutes or hours may use integers or finite
`Decimal` values and must convert to exact whole seconds. The zero-based
physical grid must be uniform. Prepared values must meet the decimal precision
limits of the existing rainfall writer. The output TUFLOW clock uses rounded
absolute decimal hours, and the STM encodes a single rounded timestep, checked
to one microsecond over its full calculation horizon in decimal and binary64.
The input must identify gross interval depths. A rate tagged `mm/h` is
rejected even on a one-hour grid.
The gross precipitation volume is the exact sum of column area times interval
depth, exposed as a `Fraction` in cubic metres.

RORB requires the complete explicit computational subarea order. Uniform
hyetographs use direct DESIGN. Spatially different depths require one exactly
proportional temporal pattern and use weighted DESIGN. The calculation horizon
may extend beyond the rainfall event and must cover it within 2,000 increments.
Keep the receipt alongside the exported files to retain the source units, areas,
provenance and exact integer-second clock. The caller verifies the source
reference and whether the supplied physical mapping matches its model.

## Complete ARR storms shared with routing

The [deterministic ARR design workflow](ARR_DESIGN_BATCH.md) resolves omitted
preburst percentile to 50 and omitted loss mode to `legacy_complete_storm` within
its required `loss` object. The caller still supplies the supported ARR source,
an explicit preburst depth basis, and an identified temporal profile. Median depth
alone does not define the timing or reconstruct a native default profile.

Use its prepared-event bridge to export the **same represented gross rainfall**
used to construct the routing input:

```python
from pathlib import Path

from pyrorb.arr_design_batch import build_design_tuflow_rainfall, run_design_batch

result = run_design_batch(Path("design.json"))
boundary = build_design_tuflow_rainfall(result, "arr-d60-a01-tp01")
boundary.write_csv(Path("complete-storm-rain.csv"))
```

Select an actual prepared event ID from the effective manifest. The boundary has
one column named by that ID, and copies the member's `prepared_gross_increments_mm`
and `time_edges_seconds`. It does not reread source files, regenerate preburst,
reapply ARF, or calculate rainfall excess. The simulation clock starts with the
preburst; `burst_start_seconds` records the later burst start. Internal dry bins
remain present. Zero preburst adds no artificial prefix. The physical rainfall
horizon, the routing calculation tail, and any writer-only dry boundary tail are
reported separately and must not be treated as interchangeable durations.

For a complete-storm gross boundary, apply the recorded **full storm IL/CL** once
through the intended TUFLOW loss mechanism, from the beginning of preburst. Do not
also subtract preburst from IL. This preserves rainfall that may generate excess
before the burst when preburst exceeds IL. The bridge writes rainfall only: it does
not generate a loss CSV, connect variables to a model, or change materials/soils.
The design manifest and design CSV/text summaries retain the selected loss source,
percentile, depth basis and full storm losses needed to configure that model.

The [TUFLOW 2026.3 manual, section 8.4.3.1.6](https://docs.tuflow.com/classic-hpc/manual/2026.3/07-Boundaries-and-Initial-Conditions.html)
distinguishes rainfall losses applied before rainfall reaches the 2D cells from
soil infiltration of ponded water after application. Use the appropriate model
mechanism deliberately. A report-derived `kind="excess"` boundary must not receive
the same rainfall losses a second time; separately intended soil processes require
their own modelling justification.

Sharing the gross rainfall and full-storm loss basis does not establish identical
loss timing or hydraulic response across engines. PyRORB's selected engine applies
its own IL-crossing-bin convention; TUFLOW applies the configured native mechanism.
Precomputed interval-average excess can differ from native within-interval onset
even when interval depths agree. The prepared bridge therefore remains gross-only,
and makes no new native default-profile, RORB/TUFLOW numerical-equivalence or
hydrological-acceptance claim.

## Reports with rounded timestep labels

The default clock uses the printed timestep and checks it against available OUT time labels.
Some real reports print a rounded value (e.g. 0.12 h for a source STM specifying 0.125 h).
If the cumulative clock contradicts the printed step, default export refuses. If you have
independently established the exact timestep from the matching source STM or other reliable
source evidence, supply it explicitly:

```sh
python -m pyrorb.tuflow_rainfall report.out rain.csv --kind gross --column Subarea_A_mm --exact-step-hours 0.125
```

Python equivalent: pass `exact_step_hours=Decimal("0.125")` (import Decimal from decimal).
The supplied step must be positive, within half the printed timestep's last digit, and
consistent with every printed hydrograph time label to half its last digit. A complete
canonical OUT hydrograph clock covering the rainfall horizon is required for this opt-in.
No approximate step is inferred, no embedded STM path is followed, and association with the
correct STM is the caller's responsibility. The API returns the reported and selected step
separately and records `clock_basis` as `reported` or `caller_exact`; the CLI prints both.

## Literal input and output contract

The [TUFLOW Classic/HPC 2026.3 manual, sections 8.4.3.1.1 and 8.5](https://docs.tuflow.com/classic-hpc/manual/2026.3/07-Boundaries-and-Initial-Conditions.html)
defines rainfall boundary data as metric incremental depth in mm with times in simulation hours,
and defines named CSV column selection in the BC database.
[Appendix A, Rainfall Boundaries](https://docs.tuflow.com/classic-hpc/manual/2026.3/80-AppendicesA-TCFCommands.html)
specifies the default STEPPED convention: depth at the second time is applied over the preceding interval.

The output has exactly one header and no provenance preamble, increment-index column, totals
row or rainfall intensity column. For example, two intervals of 0.125 hours with printed depths
3.00 and 1.25 mm are represented as follows:

```csv
Time_hours,Subarea_A_mm
0.000,0
0.125,3.00
0.250,1.25
0.375,0
```

In the BC database (adjust the Source path to suit the model), select the columns by name:

```csv
Name,Source,Column 1,Column 2
Rain_A,rainfall.csv,Time_hours,Subarea_A_mm
```

Use the corresponding `Rain_A` name in the `2d_rf` rainfall polygon or an appropriate global
rainfall boundary. Use metric units, `Rainfall Boundaries == STEPPED`, no time shift and
unit depth multiplier if the intended model clock and depths match the source. This is a BC data
CSV, not a grid rainfall index, rainfall control file, BC database generator or a discharge CSV.

The RORB heading must literally identify either `Rainfall, mm, in time inc. following time shown`
or `Rainfall-excess, mm, in time inc. following time shown`. For RORB increment i, the depth
covers the interval from i times the selected step to (i+1) times that step. Assign it to the
latter timestamp. The unique reported rainfall Start and Finish define the required
half-open increment sequence [Start, Finish). Do not use the hydrograph calculation duration
as the rainfall duration. Introduce one zero-depth anchor at Start times step; if the first
increment starts at zero and is wet, its depth goes to the end of that very first interval.
Preserve dry interior increments. If any selected series is wet at the last interval,
append a single dry interval of the same length after Finish. Otherwise keep the already-dry
last interval. A delayed Start is not shifted back to zero; rainfall is zero before the
initial anchor and after the final dry entry under the documented convention.

## Qualification and limits

The admitted format uses the three-line Time / Catch / Incs ment subarea header,
letter-only subarea labels, or the explicit uniform catchment-only Time/Catch and Incs ment
header. Both require contiguous interval records, each page's printed Tot. footer (including
compact `Tot.105.0`), an optional Pluvi. ref. no. line and an identified next rainfall
heading or Routing results boundary. A catchment-only page is not a continuation page. Continuation pages are represented separately under the same numbered section.
Repeated catchment values must agree between pages; repeated subarea identities are rejected.
Every selected section page must match the declared rainfall horizon. Unsupported layouts,
missing time information, malformed numbers, negative depths, incomplete intervals or invalid
canonical reports are refused. Hydrograph clock labels, when present, must corroborate
the selected timestep to their printed resolution. The converter cannot infer
an unprinted exact timestep or reconstruct unprinted rainfall precision. Its exact decimal
domain limits absolute decimal exponents and adjusted exponents to 30; time values must remain
distinct in floating-point representation. No arbitrary correction, interpolation or loss model
is performed.

Printed subarea interval depths may have much coarser precision than the source rainfall;
their sum can differ from the report's independently printed Tot. value. The result reports
both separately (in selected column order) and exports the interval sum unchanged.
It does not certify the physical model, rainfall weighting or polygon associations.
See the [work record](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-28-issue249-tuflow-rainfall.md) for retained-source
comparisons and pending native TUFLOW consumption validation.
