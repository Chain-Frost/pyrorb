# Shared rainfall and statistics

## Read BoM design rainfall independently

Install `ryan-hydrology` for CSV reading. The reader uses the Python standard
library and preserves the supplied bytes, source hash, units and frequency labels.

```python
from pathlib import Path

from ryan_hydrology.bom_ifd import read_bom_ifd_csv

table = read_bom_ifd_csv(Path("ifd.csv"))
event = table.probability("1% AEP")
depth_mm = table.depth_mm_at(30, event, convert_intensity=True)
```

Choose a label and duration present in your file.

**Breaking change** — Replace imports from `pyrorb.bom_ifd` with
`ryan_hydrology.bom_ifd`. The reader names and arguments are unchanged.
Re-read the original CSV to recreate any pickled objects that reference
the removed module. Existing
handlers for `pyrorb.arr_data.ARRFormatError` catch reader errors.

## Review a completed PyRORB design

PyRORB owns adapters that need its report schema. Use the same duration plan
as the design batch, with at least two distinct durations and ten complete
members at each duration. Use the site ID and exact AEP label from the result.

```python
from pathlib import Path

from pyrorb.arr_result_summary import read_deterministic_results
from pyrorb.ryan_hydrology import review_pyrorb_summary

summary = read_deterministic_results(Path("design.effective.json"), Path("design.json"))
review = review_pyrorb_summary(summary, site_id="print_1", aep_label="1%", durations_min=[60, 120])
print(review.critical_durations_min, len(review.changes))
```

The review compares medians on a common elapsed horizon and shows the effect
of omitting each run. The TP number is the ensemble position. Use the event ID
to identify the source pattern. The results are sensitivity diagnostics.

For nested storms with matching physical clocks, pass a mapping of column
names to Ryan Hydrology `StormResult` objects to
`pyrorb.ryan_hydrology.build_gross_boundary`. The boundary's `write_csv`
method writes gross STEPPED rainfall in mm per interval. Its clock includes
physical preburst intervals and excludes the writer's optional terminal zero.

## Keep calculation policies explicit

Ryan Core's `summarise_ordered_peaks` accepts ascending peaks. PyRORB requests
`selection="rounded_midpoint"` with the original reported mean. For five peaks
of 0.1 and five of 0.2 the reported mean of 0.15 is below the rounded midpoint
of 0.15000000000000002. The engineering nearest-upper rule returns 0.1,
while Core's standard arithmetic rule returns 0.2. PyRORB keeps every tied
event ID. Neither policy establishes native RORBwin equivalence.

Ryan Core installs Pint for scaled unit conversions. Basic validation, peak
selection, BoM reading and PyRORB routing leave it unloaded. Installing only
Ryan Hydrology for CSV intake does not install either Ryan Core or Pint.

Use installed packages for the shared calculations. Record dependency versions
and wheel hashes alongside the PyRORB wheel for reproducible runs. PyRORB's
package fingerprint covers its own installed source. The restricted installation
check exercises the shared reader and statistic without optional dependencies.

## ARR ownership audit

| Area | Reusable part | Contract to preserve |
| --- | --- | --- |
| BoM CSV | Ryan Hydrology owns parsing, unit conversion and validation. | PyRORB owns Monte Carlo interpolation and the extended probability profile. |
| ARR Data Hub | The immutable tables and legacy and current importers in `arr_data`, `arr_legacy` and `arr_import` are candidates for a coordinated transfer. | Preserve baseline labels, original bytes, field order and malformed-input diagnostics. Keep RecIFD distinct from BoM CSV. |
| Temporal patterns | The CSV and ZIP readers and pattern types in `arr_patterns` have no routing dependency. Move them together if shared. | Keep ZIP limits, event identities, source order and prepared-resource provenance. `arr_prepared` uses optional Parquet support. |
| Pattern selection | Region, duration, area and AEP matching in `arr_selection` could consume shared pattern types. | Preserve explicit area boundaries, incomplete populations and ambiguity refusals. |
| Areal reduction | Published coefficient tables and the standard formula in `arr_arf` can be separated after matching branch and boundary tests. | Saved-model short filters, Monte Carlo AEP limits, evaluation order and policy identifiers stay with PyRORB. |
| Losses and storm assembly | Compare generic interval loss arithmetic in `arr_losses` with Ryan Hydrology's screening rules before reuse. | Preserve preburst basis, excess handling and effective-event evidence. Screening, burst-only and complete-storm methods are distinct. |

The BoM CSV transfer leaves the other ARR implementations in place.
A future transfer should start with the source readers and their qualification
tests before changing consumers of the typed data.
