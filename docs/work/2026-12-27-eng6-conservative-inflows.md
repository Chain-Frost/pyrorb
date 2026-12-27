# ENG6 follow-up — conservative prescribed external inflows (#494)

**Retained public evidence only. Native validation remains paused.** This bounded
slice does not modify python-cmd or its default selection. The independent
engineering-v1 profiles still have the execution boundaries in the
[ENG6 receipt](2026-12-27-eng6-transfer-qualification.md). This slice adds supplied
DESIGN direction-1 prescribed external inflows (no ID/reuse), concentrated
or distributed, to the explicitly selected independent conservative-theta fixed
and conservative-adaptive reference/Numba profiles.

## Numerical contract

A sampled prescribed source is lifted as a linear flux on the original
source intervals. On a fixed subgrid the existing interval means are added; on
the adaptive grid the existing common-refinement addition combines each actual
piecewise-linear flux with the external source. No physical interval volume is
inferred from a routed hydrograph's reporting samples. Distributed inflows retain
the prepared physical length-weighted half shares at the two ends of each
affected reach, including count exceeding remaining reaches. The operation
records retain actual upstream/downstream/transfer interval volumes, while the
existing code 19 print and transfer diagnostics remain on the external reporting
grid. Actual inflows are counted once in each declaration and system continuity;
aggregate source volumes are independently checked using time-scaled original
endpoint ordinates (positive forcing that underflows a physical half-share or
at source integration refuses). System continuity uses the existing relative
reach and local-addition budgets, combined for each original interval, with the
unchanged event-total relative tolerance. A manufactured two-reach internal
storage cancellation and disconnected-flow defect test verify the distinction.

No second traversal, reader, numerical solver, or runtime dependency was added.
The ordinary profiles' no-transfer diagnostic schema was preserved. Packed
adaptive execution uses the existing optional compiled source/combination/volume
interfaces; it never silently falls back to the reference implementation.

## Retained authored execution and numerical comparison

Baseline source: ENG6 post-ENG5 reconciliation `1725f785fe8e60e95b291955eb0e754a9053abdd`.
Authored inputs use PyRomb revision
`202732c1f7f2b7135595062820d8167366ca8bc3` and pinned public donor revision
`32f97b36962e9e739c6bbe3f1013079b7d8448da`; see the prior
[hash/clock/source evidence](2026-12-27-eng6-transfer-qualification.json).
Linux x86_64, CPython 3.12.16, NumPy 2.3.5 and Numba 0.65.1. No native process.

Each of the fixed 64 substeps, adaptive reference and adaptive Numba modes
computed these same six existing authored supplied-DESIGN witnesses.
All preserved complete CMD control order, physical clock, print labels/IDs and
diagnostic quantity/site identities. Adaptive reference and compiled results
matched all discharge and diagnostic ordinates and internal diagnostics exactly.
Transferred volumes were independently checked against the unsplit source
hydrographs; terminal/reach/control volume checks passed. Positive area-free
nonlinear and the mixed-reach ISA boundary witness remain without artificial
rainfall or subareas.

| Witness | Series | Samples/series | External volume (m³) | Fixed: max Q / RMS / abs peak / abs sampled volume (%), max shift (steps) | Adaptive: same metrics |
| --- | ---: | ---: | ---: | --- | --- |
| inflow | 3 | 17 | 2,700 | 13.8603 / 4.0469 / 11.2828 / 0.1124; 1 | 13.7660 / 3.9768 / 11.1068 / 0.2205; 1 |
| silent-9 | 1 | 17 | 2,700 | 11.2828 / 3.8484 / 11.2828 / 0.1124; 0 | 11.1068 / 3.8034 / 11.1068 / 0.2205; 0 |
| lateral-prescribed | 5 | 17 | 2,700 | 18.7305 / 6.3370 / 12.0405 / 1.3808; 1 | 18.5643 / 6.2845 / 11.8742 / 1.4072; 1 |
| lateral-count-exceeds-remaining | 5 | 17 | 2,700 | 18.7305 / 6.3370 / 12.0405 / 1.3808; 1 | 18.5643 / 6.2845 / 11.8742 / 1.4072; 1 |
| area-free-nonlinear | 3 | 49 | 68,400 | 1.4440 / 0.3290 / 0.8933 / 0.1014; 1 | 1.0342 / 0.2496 / 0.7829 / 0.1898; 0 |
| isa-cross-boundary-inflow | 6 | 21 | 5,400 | 4.4058 / 1.2998 / 4.4058 / 0.0935; 0 | 4.2320 / 1.2487 / 4.2320 / 0.1202; 0 |

The table uses worst absolute metrics across all defined report and diagnostic
series from the full-series existing `assess_cmd_deviation` comparison against
the same-input **python-cmd proxy**, not fresh native observations. Max and RMS Q
errors are relative to the reference peak; all reported volume differences are
sampled trapezoidal volumes and are not the actual conservative interval masses.
Six cases × three modes are `computed_unvalidated`, not native equivalence or
general scientific acceptance. The substantial peak departures and some changed
first-peak indices remain explicitly recorded; no tolerance was widened.

Seven authored cases refuse in all three modes: valid-out (withdrawal),
formula, table-valid-in, diversion-0, diversion--1, area-free-branches
(storage), and area-free-reservoir (storage). The actual within-interval
clipping kink can occur off the dyadic grid; exact nonlinear/withdrawal or
table/reuse support requires additional numerical design and qualification.
Storage/translation candidates, generated events, conservative ordered batch and MC admission
remain separate. The integration also includes an independent opt-in ordinary supplied
engineering-v1 event-batch slice, with source-bound prescribed timestep validation.
No runtime fallback.

## Manufactured acceptance and remaining qualification

Tests cover fixed actual interval means not inferable from endpoints, an
unaligned adaptive flux join with actual downstream volume 18,000 m³ instead
of the sampled 21,600 m³, area-free k=0 volume/identity, branch/inflow
prepared reuse, lateral half-shares and count caps, mixed and unsupported
negative cases, subnormal forcing, whole-network cancellation, source/wheel
compiled qualification entry and clock/site identity. Hosted full quality and
independent engineering/Codex review are integration gates.

Local staged qualification: core focused/broad suite 412 passed (24.73 s),
then adapter/edge-case focused suite 367 passed (31.51 s) on supported Linux
CPython 3.12. Strict targeted Pyright and Ruff passed. Hosted integration with
current main and source/installed package equivalence remain pending.

The integration candidate reconciles with ENG7 via ENG6 head `65139ff29c3b04b57d1f2a695a70c56b88281d17`; the measured table above preserves the original component evidence.

## Generated events and engineering MC follow-up (#494)

For independent Python prepared rainfall, pass
`allow_generated_transfer_batch=True` to `run_project_events` or its streaming
equivalent. Supply only `PreparedProjectEvent` records for a transfer network.
The engineering schema-5 MC worker, extension and representative replay paths
select this binding for their verified prepared events. The separate supplied
storm option is mutually exclusive and now admits the same single-ISA
batch layout with fixed or adaptive conservative routing. Each event remains
subject to the selected solver’s individual control restrictions. CMD execution and existing schemas are unchanged.

The source model hash binds one ordered set of channel series, including
their starts and all discharge values. The event hash also binds the rainfall,
losses, timestep and horizon. Each event applies the same prescribed forcing
from model time zero, with zeros outside its defined samples. There is no
random sampling, storm-relative shift, interpolation onto another reporting
grid or rainfall scaling of prescribed discharge. Select this workflow only
when a fixed external boundary across the rainfall population is appropriate.
Use a separate model and request for a different external forcing scenario.
A changed grid, truncated series or mismatched source is an event failure.
For example, 0.083333333333333 decimal hours cannot establish an exact
five-minute clock. Each worker prepares immutable channel definitions and
geometry once. It creates fresh flow state for every event.

Scope is pervious, single-ISA, single-burst IL/CL with ordinary reaches and
the selected solver's supported transfer controls. Gauges, storage, translation
and area-free generated rainfall are outside this admission. The two-event
synthetic check covers ordered serial and spawned ledgers, full replay, fixed
and adaptive transfer diagnostics, and successful routing after three distinct
failures. This checks reproducibility and execution only. It supplies no new
native evidence, frequency inference or science acceptance.
