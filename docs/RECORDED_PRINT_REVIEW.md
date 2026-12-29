# Review recorded native output

Use this workflow to compare an existing typed result with recorded discharge
tokens. Keep the site, native clock, elapsed clock and source fingerprints
throughout. A printed match alone cannot qualify a routing method. Check
the [current verdicts](CMD_FEATURE_MATRIX.md) before reporting agreement.

## Prepare the model

S1 `RunModel` is the sole input-domain authority; its numbers are `Decimal` and its order-preserving area, reach, control and print identities are explicit. `integration.run_model` delegates numerical conversion to **S1's** `rorb_codec.to_s2_payload`, validates that the resulting floats are usable, constructs the temporary S2 classes without introducing a new parser and runs S2's `calculate_storm` without external processes. Results return the named print locations **in S1 control order**, full source/excess series and `parity_status="unassessed"`. Model elapsed time is `index * timestep_hours`, **not** an interpretation of the native `.out` increment or clock tokens.

```python
from pathlib import Path

from pyrorb.integration import (
    canonical_run_bytes,
    parse_run_bytes,
    read_run_json,
    run_model,
    write_result_csv,
    write_result_json,
)
from pyrorb.rorb_codec import (
    parse_catg,
    parse_cmd_par,
    parse_design_stm,
    write_new,
)
from pyrorb.rorb_model import RunModel, to_json

source = Path(r"C:\RORB\inputs")
parsed = parse_run_bytes(
    (source / "example.par").read_bytes(),
    (source / "example.catg").read_bytes(),
    (source / "example.stm").read_bytes(),
)
result = run_model(parsed.model)  # never starts RORB
write_result_json(source / "python-report.json", result)  # exclusive create
write_result_csv(source / "python-hydrographs.csv", result)

json_run = to_json(parsed.model)
restored = read_run_json(json_run)
par, catg, stm = canonical_run_bytes(restored)
assert (
    RunModel(
        parse_cmd_par(par).model,
        parse_catg(catg).model,
        parse_design_stm(stm).model,
    )
    == restored
)
write_new(source / "canonical.par", par)
write_new(source / "canonical.catg", catg)
write_new(source / "canonical.stm", stm)
```

For a standalone, fully typed JSON input, use [`examples/synthetic-run.json`](../examples/synthetic-run.json):

```python
from pathlib import Path
from pyrorb.integration import read_run_json, run_model

model = read_run_json(Path("examples/synthetic-run.json").read_text(encoding="utf-8"))
print(run_model(model).to_csv())
```

Callers must name the three input files explicitly. The `.par` file references are recorded as input fields and **never followed** by these APIs. `ParsedRun` retains each complete S1 `ParsedDocument` (original exact bytes, SHA-256, encoding, newline and source map). `RunInputError.diagnostic` separates `invalid` from `unsupported` and includes the input role and a one-based line for parser problems; execution failures do not invent a source line. Canonical RORB_GE output uses S1's empty drawing scaffold and **does not** claim to reconstruct RORBwin graphical metadata. All writes use exclusive-create mode. If writing more than one output, a failure on a later file does not roll back a previously written file.

Use `integration.assess_recorded_print(result, native_tokens, print_id="print_1")` to apply S2's strict *all-ordinate printed precision* audit to an explicitly identified calculated print location. The caller must independently establish the native print column mapping, source/input fingerprints and phase/time-label correspondence. This is an **offline comparison only**, not automatic parity acceptance; do not align series by shifting time, assume a `HydNNN` association, or reinterpret RORB input flags.

The old `legacy_inputs.parse_control_vector`/`parse_explicit_design_storm` interfaces remain only for old S2 fixture and batch-comparator callers. They now delegate syntax recognition to the authoritative S1 parsers and then adapt to the old S2 classes; no second `.catg`/`.stm` field grammar should be maintained. The old private-corpus comparator continues validating retained hashes and native row tokens. It now passes original fingerprint-verified `.catg`/`.stm` bytes to S1 through the compatibility shim rather than decoding as UTF-8 first; S1 retains its UTF-8/BOM or CP1252 source-encoding contract. Its legacy CMD settings extraction and profile provenance remain separately reviewable and are **not** a complete typed run-model acceptance path.

## Compare a printed series

~~~python
from pyrorb.integration_reporting import review_recorded_print

review = review_recorded_print(
    result,
    original_native_discharge_tokens,
    model_print_id="print_1",
    native_column_id="Hyd001",
    engine_profile="RORB_CMD 6.44, installed-executable SHA-256 verified separately",
    raw_native_time_tokens=original_native_time_tokens,
    native_reported_volume_text="7.56E+04",
)
payload = review.to_json()
~~~

This API requires a **caller-established** mapping between the model's physical print ID and an actual native output column. Native time labels are mandatory and preserved exactly; model elapsed time is separately calculated from the timestep and the zero-based sample index. A nonblank engine profile must be supplied, but executable SHA-256, effective settings and the print-location mapping still need independent S0 manifest verification.

The returned RecordedPrintReview combines:

- PrintedParity: existing full-ordinate strict printing comparison, peak sample indices and independently integrated physical-horizon fluxes. A passing printed parity result by itself does not establish native numerical equivalence.
- VolumeConventionAudit: historical inclusive sample-sum candidate, physical-horizon trapezoid, discrete sample-weighted centroid, the endpoint-weight difference, native summary volume when provided, and separate printing uncertainty bounds.
- Explicit model and native column identities, the externally supplied engine-profile description, and numerical_acceptance="unassessed".

The JSON representation retains all Decimal values as decimal **strings**. The original native time tokens and physical elapsed-time grid remain separate. No legacy-style time shifting or tolerance adjustment is applied.

## Interpret volumes

For raw printed discharge samples `q[0]..q[N]` and sample spacing `h` hours, two
mathematically different statistics are kept explicitly:

- **Candidate native summary:** `3600*h*sum(q[0..N])`, inclusive full-weight
  sample sum including both endpoints.
- **Physical horizon:** `3600*h*(q[0]/2 + sum(q[1..N-1]) + q[N]/2)`,
  the trapezoidal integral over `N*h` hours.
- Their difference is exactly `1800*h*(q[0]+q[N])`. It is an **endpoint
  weighting difference**, not a timestep shift or flow-routing discrepancy.
- The printed sample-index centroid is `sum(i*h*q[i])/sum(q)`; this is a
  discrete statistic, **not necessarily a continuous-time volume centroid**.
  It is undefined for entirely zero discharge.
- Original native time tokens are preserved untouched, separately from
  `i*h` sample-index elapsed time. CMD 6.44 and GUI 6.52 can print different
  time labels for the same series, so neither is silently retimed.

[Retained offline source-phase/volume investigation](https://github.com/Chain-Frost/runoff-routing-investigations/blob/main/docs/work/2026-11-11-source-phase-volume.md)
reports 116 native summary volumes consistent with the inclusive sample-sum
candidate within the raw summary/source printed resolutions; 26 exclude the
physical-horizon trapezoid. Those findings are **bounded to the observed profiles**
and are not a promise about every future RORB build or mode.

### Calculate both volumes

```python
from decimal import Decimal

from pyrorb.reporting_conventions import audit_volume_conventions

audit = audit_volume_conventions(
    ["0.0000", "1.0001"],
    timestep_hours=Decimal("0.5"),
    native_reported_volume_text="1.80E+03",
    raw_native_time_tokens=["0.50", "1.00"],
)
assert audit.inclusive_sample_sum_m3 == Decimal("1800.18")
assert audit.physical_trapezoid_m3 == Decimal("900.09")
assert audit.sample_sum_consistent_with_report is True
assert audit.trapezoid_consistent_with_report is False
assert audit.raw_native_time_tokens == ("0.50", "1.00")
assert audit.sample_index_elapsed_hours == (Decimal(0), Decimal("0.5"))
```

The input is **raw source print text**, not rounded Python floats. Both the
discharge samples and optional native reported scalar carry independent
half-of-last-printed-unit intervals. Each consistency verdict means only that
the two **reporting uncertainty intervals overlap**. If both overlap, both
are reported as consistent; no preferred hypothesis is forced. Without a
native reported value, both consistency verdicts are `None`.

The routine does not read any files, infer RORB engine identity, execute
RORB, calculate inflow/excess, compare predicted versus observed discharge,
check conservation, or generate a tolerance policy. A passing volume-report
hypothesis **does not** make a failed S2 full-ordinate parity case pass.
Physical-horizon integration remains the appropriate separately labelled
quantity when auditing storage continuity over a physical interval.

Keep `PrintedParity.native_integral_m3` as the physical-horizon trapezoid.

## Locate the first discrepancy

The pure `pyrorb.onset_diagnostics` module **reuses** `assess_printed_parity` and its pre-existing per-native-token half-last-place budget without selecting any new tolerance. It reports the first strictly discrepant sample relative to the first nonzero value in either the predicted or native series, plus both separate onset indices. The native raw increment and time tokens are optional but must be provided together; they are carried verbatim, **never** shifted onto the model-elapsed axis.

The output classes are `within_print_budget`, `at_onset`, `next_sample`, and `later`. Even `within_print_budget` is only a *printed-precision comparison*, not engine acceptance. A tiny positive predicted flow may be masked by a printed `0.0000` and is not automatically a failed ordinate. Source/individual-reach observations are still required to distinguish rainfall/excess construction, initial state, source placement, and routing from one another.

### Inspect onset

```python
from pyrorb.offline_reference import compare_corpus_case
from pyrorb.onset_diagnostics import audit_offline_comparison

# Run only against a separately permission-cleared, read-only private corpus.
comparison = compare_corpus_case(corpus_root, "selected-case-id")
report = audit_offline_comparison(comparison)  # no native execution or I/O of its own
print(report.classification, report.first_outside_budget_index)
print(report.first_mismatch_native_increment, report.first_mismatch_native_time)
```

`audit_offline_comparison` rejects unsupported/incomplete records, missing time steps, row count changes, and reordered sample indices. Its `OnsetAudit` includes the complete unchanged `PrintedParity`, distinct native and Python onset indices, raw native first-mismatch tokens and signed difference. `summarize_onset_audits` reports category counts, rejecting duplicate named cases. No process starts, input/fixture files, manual content, native executables or private outputs enter the public source.

In an earlier exploratory comparison of 36 private cases, 35 first exceeded
the print budget at onset and one at the next sample. Those results describe
that historical implementation. Check source prints before attributing an
outlet discrepancy to routing. Where reach inflows agree, inspect initial
storage and nonlinear stopping separately from the print budget.

## Verify a pinned reference

Select `--engine python` when [importing the project](PAR_PROJECTS.md).
The `review-native` command uses `python/engineering-v1`. It refuses the
schema-2 default `python-cmd`, conservative routing, saved RORBwin PAR
files, GE 6.52 and 6.45 F F catchments, and effective catchment or storm
edits that differ from the original inputs.

Use a file-backed **legacy-rorb JSON project**, explicitly selected SHA-pinned S0 native capture manifest, independently pinned **RORB_CMD executable SHA-256**, and a caller-established model print ID versus native HydNNN column mapping. All original .catg/.stm project input hashes must match those in the S0 capture. The .par file embedded paths are never followed.

The adapter uses S0 verify_manifest, S1 RorbSource/inspect_output, and S1/S2 review_recorded_print. It confirms complete successful or zero-runoff outcome, no provenance gaps or warnings, native executable identity, effective kc/m/IL/CL, source/burst/ISA, timestep, sample count, native output hash, raw columns and raw time strings. Both local and staged files are read only.

**CMD increment convention:** the retained RORB_CMD 6.44 example with 200 half-hour increments has 201 rows numbered **1–201**, beginning at raw time **0.50 h**. The S1 inspector now recognises this without shifting source labels; it continues to support a previously characterised 0..N variant. This does not infer RORBwin compatibility.

### Review a capture

~~~python
from pathlib import Path
from pyrorb.project_native_review import review_project_native_capture, write_native_review_json

review = review_project_native_capture(
    Path("project.json"),
    Path("evidence/manifest.json"),
    manifest_sha256="REPLACE_WITH_64_LOWERCASE_HEX",
    engine_executable_sha256="REPLACE_WITH_64_LOWERCASE_HEX",
    model_print_id="print_1",
    native_column_id="Hyd001",
)
write_native_review_json(Path("recorded-review.json"), review)
~~~

Equivalent command:

~~~text
python -m pyrorb.project_json review-native <project.json> <manifest.json> <manifest-sha256> <engine-sha256> <print-id> <native-column> <review.json>
~~~

Hash placeholders must be replaced with reviewed actual SHA-256 values. The command never downloads inputs, starts RORB or changes native records.

### Interpret the result

Outputs include project, model, manifest, output and executable hashes, original unshifted native increment/time tokens, explicitly mapped site labels, frozen full-ordinate PrintedParity and separate inclusive native sample-sum versus physical trapezoid volume candidates. A printed comparison can fail while the verified diagnostic completes normally.

All reports remain `source_verified_diagnostic`, `mapping_evidence=caller_asserted` and `numerical_acceptance=unassessed`. The source HydNNN name or S0 manifest description does not independently establish a computational print location. Full native approval requires separate reviewed source/engine/site identity, time and phase policy, and previously frozen numerical acceptance criteria.

**Scope:** RORB_CMD only; initial captured one-ISA/burst pervious DESIGN subset. RORBwin, ambiguous or incomplete reports, mismatched source bytes/settings, and unprocessed ARR rainfall fail closed. S6 owns ARR2016/2026 event preparation; TOML is deferred.

Tests use synthetic S0-shaped files only. Private benchmark output is not copied into the public repository or executed by CI.

## Original investigations

The original pages preserve the historical verification runs, integration
sequence and unresolved observations at the time of each report.

- [Model integration](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/S1_S2_INTEGRATION.md)
- [Volume conventions](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/S2_REPORTING_CONVENTIONS.md)
- [Onset study](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/S2_ONSET_AUDIT.md)
- [Native replay](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/S5_RECORDED_NATIVE_REVIEW.md)
