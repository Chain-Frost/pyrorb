# PY-G — conditional Monte Carlo actual-event reporting (#274/#241)

Base: `8afedb6dabc3a87675e9570ea1261e08780cb7d0` (#284). This is a bounded **candidate**, not accepted software or native selection evidence.

## Policy

One original saved #146 plan, one scenario/duration, and one explicitly
selected physical output site. Verify the complete original saved B draw
stream in the same traversal as its effective request, the entire effective
request and the ordered, content-sealed checkpoint against the same
project/source/engine/runtime. No redraw, plan conversion or stale ledger
rebind. The existing weighted-frequency accounting supplies scalar observations
and the exact cumulative index. A positive-mass stratum with zero draws,
an incomplete checkpoint, unsupported/refused execution or missing site
refuses selection without creating a report directory.

Describe the represented rainfall-domain, TP and storm-loss sampling law,
not an annual flood quantile or a fixed-AEP TP-only ensemble. Use exact
original decimal allocation masses divided by planned counts; set half
the represented domain mass as the threshold. The first attained peak
with cumulative mass >= half is the generalised-inverse median (lower).
The first attained peak with cumulative mass > half is the upper bracket.
They coincide except at an exact mass boundary. Do not average hydrographs
or insert a nonattained peak. Equal peak ties retain a tie count; choose
the lexically smallest stable sample ID (same convention as the frequency
representative); the unchanged ledger retains all other tied samples.
Zero flows are valid, including all-zero populations, which do not establish
a positive design flood. Explicitly choose lower or upper adoption;
export both distinct actual events. Unmodelled rainfall tails are retained
in the index, not assigned runoff or presented as sampled annual mass.

Fixed preburst table-cell sensitivity is eligible for this conditional
descriptive report; the existing annual-frequency refusal remains unchanged.
No native critical-duration or median/tie rule is asserted (#152).
No scientific convergence, annual flood accuracy or loss-law acceptance.

## Example

Run the existing saved-plan and preparation commands against approved
source data, and execute the prepared request with the selected engine.
For example, after `python -m pyrorb.monte_carlo_execution plan ...`,
`prepare ...` and `run ...`:

```sh
python -m pyrorb.monte_carlo_representative project.json study.plan.json study.samples.jsonl effective.jsonl computed.jsonl representatives --site-id print_1 --adopt upper
```

Use the same engine selection, optional `--cmd-implementation` and exact
`--wheel-artifact` (when the original checkpoint recorded it). The package
fingerprint is part of the existing replay contract: a ledger generated on
a different package revision must not be rebound to this candidate.

The directory must be new. It contains an export-index JSON, at most two
canonical full batch JSONs, annotated full batch CSVs, PyRORB text OUTs
(not native RORB grammar), selected-site hydrograph CSVs, and gross TUFLOW
STEPPED rainfall CSVs. The gross forcing is before routing losses; it is
not effective-excess rainfall or a newly scaled storm. Filenames include
duration, source-order TP alias and stable computational event ID. The
index maps the sample ID, original ARR EventID, source hash/order/bin,
scenario, duration, site, exact draw weight, actual peak, conditional
median, bracket role, adoption, and plot legend independently. The same
metadata is in the actual-event OUT and annotated full CSV. Repeated draws
can share a TP label but never a computational event ID.

Optional caller-side plotting, without a new plotting dependency:

```python
import csv
import json
from pathlib import Path

root = Path("representatives")
index = json.loads((root / "export-index.json").read_text(encoding="utf-8"))
# ax is a caller-provided matplotlib Axes.
for member in index["members"]:
    with (root / member["hydrograph_csv"]).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ax.plot(
        [float(row["Time_hours"]) for row in rows],
        [float(row["Discharge_m3_s"]) for row in rows],
        label=member["plot_legend"],
    )
ax.legend()
```

## Verification pending

Analytical and integrated source/wheel test modules are already included
in ordinary quality CI. The new tests exercise exact weighted boundaries,
nonuniform weights, ties, zero-flow atoms, missing/failed/unsupported and
unallocated members, and actual saved-plan replay/report identities.
Ordinary quality CI now captures the exact SHA-256 inventory of all actual-
event report artifacts from the existing integrated test, in the source
and verified isolated-wheel lanes. It compares the receipts without numeric
normalisation; a missing receipt or difference fails the existing quality
job. No extra test execution or new workflow is required. Lint/format,
strict Pyright, full source and isolated-wheel checks, exact artifact
comparison and independent review remain to be recorded against the final
candidate. No new native execution or evidence is needed for
this software increment. Do not modify frozen #148 runtime/inputs or
recreate the deterministic #281 workflow. ARR2026 integration follows
accepted reporting, using the existing staged proposal and #8/#63.
