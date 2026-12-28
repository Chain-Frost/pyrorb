# Public backlog and ownership

[Roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1) coordinates work. The [open issues](https://github.com/Chain-Frost/pyrorb/issues?q=is%3Aissue+is%3Aopen) carry assignments and decisions. See [current status](STATUS.md) for delivered capabilities and the [CMD feature matrix](CMD_FEATURE_MATRIX.md) for engine-specific limits.

## Remaining work — existing owners and finite next actions

| Area | Next action | Tracking issues |
| --- | --- | --- |
| Project workflow | Define consistent project folders and native CATG/PAR handoff for ensembles, climate ensembles and Monte Carlo. Retain original inputs and dependencies. | [#459](https://github.com/Chain-Frost/pyrorb/issues/459), #3, #7, #144, #197 |
| Deferred evidence | Use the [single test-machine handoff](https://github.com/Chain-Frost/pyrorb/issues/451) for outstanding Windows observations and offline ARR donor replay. | #451, #407 |
| Deterministic rainfall | Qualify native representative selection, preburst pattern selection and sampled losses below preburst. Keep engineering rankings separately identified. | #8, #152, #273, #323 |
| Rainfall interoperability | Assess optional PyTUFLOW inputs independently of the verified Datapack resource path. | #63, #407 |
| Routing | Qualify remaining loss, reporting, linear reach, PyRomb import and continuity boundaries against supported native cases. [ENG9](work/2026-12-27-eng9-adaptive-flux-shape.md) identifies prospective flux-shape refinement; wider comparable-accuracy and throughput qualification before an opt-in profile. | #4, #5, #90–#92, #96, #103 |
| Advanced controls | Preserve explicit refusals pending evidence for spatial inputs, storage design, unqualified transfer combinations (observed events, tabulated/weir conservative storage, negative translations, #494), native FIT, impervious methods and raw excess flags. | #114–#118, #353, #398 |
| Monte Carlo | Assess physical catchment comparisons, simulation budgets, native effective state, rainfall tails and annual applicability. | #9, #148, #150, #228 |
| Release | Review the final MVP designation separately from software delivery. | #10, [#213](https://github.com/Chain-Frost/pyrorb/issues/213) |

## Historical decisions

The [pre-PYR10 backlog](https://github.com/Chain-Frost/pyrorb/blob/3e0426959b26696854a7193531468f5faa12017c/docs/BACKLOG.md) preserves the original acceptance seeds, adverse results, superseded targets, PR dispositions and closure rationale. The [evidence index](work/README.md) links the underlying receipts. A historical assignment does not reopen completed work.
