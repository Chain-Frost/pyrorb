# Editable generated projects, issue [#433](https://github.com/Chain-Frost/pyrorb/issues/433)

Baseline [`00ef1767`](https://github.com/Chain-Frost/pyrorb/commit/00ef176785b60cd5bcdb2add67c728959f9234d2) includes #430.
[Commands and API examples](../PAR_PROJECTS.md#save-a-generated-ensemble-or-monte-carlo-scenario)
cover generated ARR2016 ensembles and Monte Carlo simulation.

## Representation decision

The generic ARR design configuration cannot represent all witnessed saved
spatial rows, effective storm-area overrides, horizon and filtering policies.
The generic MC execution subset is single-ISA, while saved MC can use a
shared-loss interstation layout. Flattening either save into a single event
would lose its generation policy. The optional schema 4 branch of the existing
Project therefore combines the existing typed embedded run, five verified
external assets and one explicit generation selection. The PAR remains the
authoritative source of the unchanged selectors. Each saved reader and
preparation routine is reused on reopen. No immutable plan is imported.

| Input | Reopen behaviour |
| --- | --- |
| PAR and active references | Check SHA-256 and containment of all five staged files. Reparse the unchanged PAR with explicit staged paths. |
| IFD axes, TP pool and order, area, spatial factors | Regenerate against the corresponding original resources and geometric CATG. Ensemble selection may retain an ordered subset of the generated IDs. |
| ARF, preburst, timestep, horizon, filtering | Use the saved preparation policy. Reject edits to the seed model that would silently bypass it. |
| ISA topology, routing and loss mode | Preserve layout. Allow typed Kc, m, IL and CL rows, with shared MC losses. |
| MC draws | Require explicit seed, divisions and samples per division. Rebuild plans under the saved sampling policy. |
| Dormant fields and unavailable captured storms | Preserve original bytes. Do not follow inactive references. Captured-only projects retain the existing separate replay path. |

## Verification boundary

Run `python -m pytest -q tests/test_par_project_import.py -k generated_` from
source and against the installed wheel. The synthetic fixtures exercise a
70-event ensemble and ten seeded draws over five durations. Tests compare
entire direct and reopened outcomes apart from the new project JSON hash.
They also exercise a changed Kc, a seed change, ordered event filtering,
relocation, missing and modified inputs, and unsupported model edits.
See the PR for measured results and artifact identity.

The scope is software reproducibility on public synthetic fixtures. Private
original-project coverage, native equivalence, stochastic convergence and
scientific acceptance remain separate. No RORB executable is required for
this change.
