# Bounded RORBwin areal Monte Carlo sampling (#189)

The [rule admission](https://github.com/Chain-Frost/pyrorb/issues/189#issuecomment-7377461163)
authorised K3-B to build on the exact [#328](https://github.com/Chain-Frost/pyrorb/pull/328)
implementation dependency, `b381e5d125c95bbd81d8086670a6e68cf11a50fb`.
See [the API and CLI recipe](../MONTE_CARLO.md#bounded-rorbwin-areal-sampling-189).

The plan uses the separate method identity `monte-carlo-rorbwin-areal-sampling/1`.
Version 6 effective requests bind the persisted inputs, including original IFD
anchors, finite AEP support and ordered division allocation, source and population
identities, explicit coefficient tokens, physical and pattern-pool areas, configured
losses and per-event TP rank, source EventID, IL factor and normal coordinate.
The existing CMD shared-edge path evaluates the effective ARF. The ordinary CMD
execution and rerun/replay paths route saved storms.

For [#190](https://github.com/Chain-Frost/pyrorb/issues/190), `MCRequestHeader.native_sampling`
identifies the admitted preparation and source metadata. `populations` identifies
finite support, with `rare_unmodelled_mass` equal to the first lower AEP edge and
`1 - frequent_unmodelled_mass` equal to the last upper edge. `strata` contains
ascending AEP allocations, which reverse the native frequent-first ordinal.
Starting at the lower AEP edge, add each allocation's AEP interval width to obtain
its upper edge. `planned_samples` is the configured per-division sample count.
Use verified ledger outcomes and the selected physical site. Nominal outer
contributions belong to the independently versioned frequency estimator.
The [#190 sidecar contract](https://github.com/Chain-Frost/pyrorb/issues/189#issuecomment-7377995836)
uses plan and population identities, source IFD SHA-256, labelled AEP anchors
and finite division edges. During reconciliation with [#330](https://github.com/Chain-Frost/pyrorb/pull/330),
apply the legacy weighted-policy guard only where the caller requests that
policy. The explicit native result path needs the common request and allocation
checks and its own sidecar validation.

The explicit unity control and each supplied effective coefficient vector preserve
their own provenance. The native evidence supports the witnessed 24-hour, 200 km?
source pool. The authored tests cover implementation behavior and operation on
public synthetic inputs. Existing admission retained 2,200 printed-coordinate
intervals, including 67 outside the extreme input anchors. The saved-vector
comparison covered 2,000 printed depth intervals. Under the full-vector alternative
the two populations matched 474/1,000 and 648/1,000. The synthetic enabled control
matched 100/100 with the full vector and 44/100 with the saved vector. These
differences remain relevant to coefficient selection. No new native launch or
annual or routed-equivalence claim is part of the software receipt.

## Local verification

Windows 10, CPython 3.14.6. An isolated target installation was imported from
outside the checkout, with the package path asserted before running the
24 focused wheel tests. Wheel SHA-256
`c3445917a94d3992d33740370b6e8a2b0ed7e3e7f4f815a8100469b4b836ea21`.
Source and installed package fingerprint
`package-code-v1-sha256:c4caedb010aec7297e986b2290ff64c6e039d341a8bb911a2d2f22a1b52024db`.

Full-index preflight verified 254 files. The separately replayed historical
snapshot retains 48 scalar passes and two incomplete cases. The fresh
source and wheel runs produced equal complete 50-case reports with 19,550
matching Q ordinates and 48 scalar passes. The two zero-flow cases,
`fig67-zero` and `wheel-zero`, have undefined peak time. Canonical fresh
report SHA-256 `94bf96ced25be9b508907735386abf7b1ca4432ed74685bb9d98ff4a47dd137b`.
An authored legacy plan, its saved samples and the schema-3 effective
request matched the #328 dependency byte for byte.

The next integration action is exact-head review and reconciliation under
[the roadmap decision](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7377478754).
