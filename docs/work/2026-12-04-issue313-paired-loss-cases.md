# #313 — explicit common-draw fixed-loss sensitivity

Owner: PYR3-C. Topic: `feat/issue313-paired-loss-combinations`. Base:
`b177503c9be5e41467aafdc8d0696222d8ccadda` (merged #322, main quality
47159717696). Coordinator: #1. No independent publication.

The opt-in paired case marker preserves case-specific population, plan,
sample and effective-event identities while deriving a distinct common
fixed-loss draw domain. No independent-plan bytes or RNG vectors are
changed. The ordinary weighted plan generator, materialiser, executor,
ledger, frequency and representative workflows are reused. Fixed storm
IL/CL only; native/stochastic pairing is not exposed. Each case retains
separate status and probability coverage. The public example accepts an
ordered list of pairs and named text records; the ordinary MC plan CLI
writes a case index and separate immutable plan/sample files.

Focused tests cover the three explicit pairs, shared draw keys, case
order/addition, independent results, named identical pairs, CLI text
inputs, saved/worker/resumed/replayed execution and the public campaign.
At commit preparation CI and independent review are not yet verified.
No native evidence, annual interpretation, or throughput acceptance is
claimed. See #313 and #1 for exact head and validation receipts.

## Coordinator integration receipt — 5 December 2026

The exact corrected component `7d6cbe729fab8394404963cc21e500409fa2ac89` (tree `395c0bf30c716306fa7b29bae96048b5a0653e2d`) derives the shared draw domain at construction, including direct and `dataclasses.replace` reconstruction. [Quality 47237570640](https://github.com/Chain-Frost/pyrorb/actions/runs/47237570640) passed Windows CPython 3.11: Ruff, strict Pyright, 2,729 source passes / 9 skips and 918 installed passes / 5 skips; source/installed representative report equality, package build and ordinary CMD gates passed. The merge preview had the same tree. [The review finding](https://github.com/Chain-Frost/pyrorb/pull/354#discussion_r4789655486) is resolved, and the exact-head automated review reported no findings. Actual squash merge `4e1c89ec3edb6d82a0a0a36c58303e135aa67d42` into [#355](https://github.com/Chain-Frost/pyrorb/pull/355) preserves component history. Final combined source/installed quality and main integration remain pending; this is software acceptance, not native or annual scientific qualification.
