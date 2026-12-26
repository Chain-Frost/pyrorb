# Fixed-loss calibration across physical print sites

Use `pyrorb.multi_site` for one DESIGN event with external observations.
The stored engine must be `python-cmd/cmd-6.44` or `python/engineering-v1`. Each candidate supplies
exactly one parameter tuple for each existing ISA in one-based order.
One lumped routing row can serve several physical print sites. For a
distributed model, use the established dummy-gauge partitions. Verify
the physical location of every print against the original model.
The number and order of targets are independent of the number and order
of parameter rows. A downstream print can include upstream contributions.

The following example uses a project imported from
`tests/fixtures/rorb/cmd644-gauging/dummy-design/model.par`.
Both peak targets and the weights are synthetic.

```python
from pathlib import Path

from pyrorb.calibration import Target, Trial
from pyrorb.multi_site import Candidate, IsaTrial, search
from pyrorb.project_json import import_rorb_project, write_project

path = Path("two-sites.json")
source = Path("tests/fixtures/rorb/cmd644-gauging/dummy-design/model.par")
write_project(path, import_rorb_project(path, identifier="chain", rainfall_profile="legacy-rorb", parameters=source))
targets = (Target("storm", "print_1", peak_m3_s=10), Target("storm", "print_2", peak_m3_s=20))
upper = Trial(kc=2, il_mm=2, cl_mm_h=1, m=1)
lower = Trial(kc=8, il_mm=12, cl_mm_h=4, m=1)
candidates = (
    Candidate("separate", (IsaTrial(1, "upper", upper), IsaTrial(2, "lower", lower))),
    Candidate("linked", (IsaTrial(1, "shared", upper), IsaTrial(2, "shared", upper))),
)
report = search(path, targets, candidates, budget=2)
print(report.to_json())
for row in report.ranked("peak_error_m3_s", weights={"print_1": 1, "print_2": 2}):
    print(row.candidate.candidate_id, row.scores)
```

Each successful result passed to `report.weighted_loss()` must come from that report's own `results` tuple. Scores follow the report's print order. Reusing a row from a second report can assign a weight to the wrong gauge, even when both reports have the same candidate IDs. For a full sweep, `report.weighted_losses(objective, weights=weights)` yields each result and its loss in input order, including `None` for an undefined loss. Use `ranked()` for the sorted, scored subset.

To persist an explicit choice after review, call
`report.save_selected(path, Path("chosen.json"), "separate")`.
Replay with `python -m pyrorb.project_json run chosen.json result.json`.
The original project stays unchanged. Changed project identities, unsuccessful
trials and occupied destinations are refused.

## Interpretation and limits

- A repeated group name within a candidate links all four parameters. Separate
  groups may vary independently. To link a subset, repeat just those values
  in each explicit tuple, using separate group names.
- The search evaluates up to the caller's budget (maximum 100,000), in order,
  serially. It uses one batch project snapshot and a bounded routing geometry
  cache. Each trial routes once across all sites. The report retains inputs,
  identities, failures and signed scores in target order. The selected engine
  is used without fallback; its existing input limits remain in force. The
  engineering report leaves the CMD-specific `forcing_sha256` unset. Until
  an independent engineering forcing-identity contract is available, use
  cross-event studies (`calibration_study.score_study`) only with CMD reports.
- Use a peak, volume or whole physical hydrograph per distinct print ID.
  Full records must match every simulation time exactly. A failed comparison
  at any site disqualifies the trial. No time shifts or missing-value deletions
  are applied. Zero reference peaks have undefined relative errors.
- Supply finite positive weights for all selected prints. Ranking uses the
  weighted mean of absolute errors, 1 − NSE or 1 − KGE. Call
  `report.weighted_loss(row, objective, weights=weights)` to obtain the
  minimised value or `None` for an unsuccessful or undefined result. Undefined
  objectives at any site exclude that candidate from that ranking. Ties keep
  input order. Weights are a reporting choice, so record them with the objective.
- Actual observed FIT/TEST loss balancing, inferred station conversion and
  native menu behaviour are outside this API. No native or scientific
  equivalence follows from agreement with synthetic targets.

For #114, #117 and #435, run `python -m pytest tests/test_multi_site.py`.
The synthetic checks cover reversed physical site order, linked versus
independent routing, changed inputs, source preservation, independent replay,
clock failures, undefined metrics and an engine refusal followed by success.
