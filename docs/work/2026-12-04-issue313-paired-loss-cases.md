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
