# Engineering-v1 concentrated prescribed channel exchange

**Scope:** component of [#467](https://github.com/Chain-Frost/pyrorb/pull/467), based on integration
`4dcf2e4c8e79a3d26f190b11cba3cef0ea92f932`. Reference engineering-v1 only; the default engine is unchanged.
The component does not claim new CMD observations, native equivalence or whole-network conservation.

## Physical model and admission

One concentrated flag-0 prescribed transfer (code 9 or 19) is accepted on a running ordinary natural-reach
rainfall-fed DESIGN network. Type 1 adds the requested nonnegative flow; type 0 removes the lesser of
the requested and available flow. The exchange is a zero-storage node, so its pointwise balance is
`Q_down = Q_up ± Q_actual`; the trapezoidal integral of that identity holds on the common physical
clock. No CMD storage precision cast is applied. Routing before and after the node uses the existing
independent engineering-v1 routine without changing its order, arithmetic or physical limitations.

The typed prescribed hydrograph start is zero-based. Supplied ordinates are samples (not interval means),
zero outside the supplied sample range, and use the original event timestep. The prescribed series is
event-local, not cached in geometry. At nonzero t=0 the physical horizon integration includes only the
in-horizon half weight. The retained zero-clock transfer example integrates to 4,050 m³; its inclusive
sample sum is 4,500 m³. These are separate quantities; no fictitious pre-horizon interval is inferred.

Code 19 exports ordered downstream and actual transfer taps with the existing EngineDiagnosticFlow
identities. Code 9 emits no diagnostic taps; internal engineering node balance captures upstream,
requested, downstream and actual series for either code. These immutable states are not native report
columns. Existing print identity, horizon and source memberships remain intact. The area-weighted
distance uses rainfall-source membership, not external flow.

Formula/table/distributed transfers, stored/reused IDs and diversions, multiple exchanges, prescribed-only
channels, non-natural reaches, mixed storage/translation/gauging controls, unprinted outlets, direct
prepared rainfall, compiled reaches, conservative interval-flux routing, ordered event batches and
generated/MC batches remain refused. Ordered event changes could otherwise rebind the external
sample clock without supplying a new authoritative hydrograph; that is deliberately excluded. No
engine substitution is made.

## Secondary CMD proxy observations

Reuse the five byte/hash-verified wet prescribed cases in
`tests/fixtures/cmd-channel-io-prescribed.json` and native-print qualification in
[test_cmd_channel_io.py](../../tests/test_cmd_channel_io.py), retained from
[#343](2026-12-04-issue343-prescribed-channel-io.md). The CMD 6.44-compatible Python reference is the
secondary offline target, not a fresh native run. Both sides completed 5/5 matching events, 13 full
series, 221 ordinates (17 per series), common t=0…4 h, timestep 0.25 h. First-peak indices exactly
match in every series; physical peak time is the zero-based index × 0.25 h.

Signed differences are engineering minus proxy. Max/RMS ordinate differences use the proxy peak as
percentage denominator. Volumes are physical trapezoids except the separate last column, the difference
in inclusive sample sums multiplied by 900 s (a legacy reporting-equivalent quantity, not physical
conservation or a new native reported volume). The pre-existing native report tests retain the original
printed inclusive values and one-based clock separately.

| Case / series | First-peak index (both) | Δ peak m³/s (%) | Max Q error m³/s (%) | RMS Q error m³/s (%) | Δ physical volume m³ (%) | Δ inclusive m³ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| inflow / downstream | 5 | +0.003963 (+0.01380%) | 0.021381 (0.07442%) | 0.007645 (0.02661%) | +37.993964 (+0.05542%) | +37.315847 |
| inflow / transfer | 3 | 0 (0%) | 0 (0%) | 0 (0%) | 0 (0%) | 0 |
| inflow / Outlet | 5 | +0.014444 (+0.06628%) | 0.014859 (0.06819%) | 0.007577 (0.03477%) | +52.380193 (+0.07686%) | +50.414870 |
| valid-out / downstream | 5 | +0.003963 (+0.01380%) | 0.021381 (0.07442%) | 0.007645 (0.02661%) | +37.993964 (+0.06016%) | +37.315847 |
| valid-out / transfer | 3 | 0 (0%) | 0 (0%) | 0 (0%) | 0 (0%) | 0 |
| valid-out / Outlet | 5 | +0.014368 (+0.07170%) | 0.014368 (0.07170%) | 0.007510 (0.03748%) | +41.717587 (+0.06647%) | +39.752293 |
| excess-out / downstream | 5 | +0.003963 (+0.01380%) | 0.021381 (0.07442%) | 0.007107 (0.02474%) | +48.445910 (+0.07893%) | +47.767794 |
| excess-out / transfer | 3 | −0.011613 (−0.29250%) | 0.011613 (0.29250%) | 0.002817 (0.07094%) | −10.451947 (−0.23365%) | −10.451947 |
| excess-out / Outlet | 5 | +0.012433 (+0.06334%) | 0.012433 (0.06334%) | 0.006008 (0.03061%) | +20.287631 (+0.03325%) | +18.319378 |
| zero-clock / downstream | 5 | +0.003963 (+0.01380%) | 0.021381 (0.07442%) | 0.007645 (0.02661%) | +37.994044 (+0.05435%) | +37.315928 |
| zero-clock / transfer | 1 | 0 (0%) | 0 (0%) | 0 (0%) | 0 (0%) | 0 |
| zero-clock / Outlet | 5 | +0.008966 (+0.04191%) | 0.017345 (0.08108%) | 0.007377 (0.03448%) | +0.746803 (+0.00105%) | −1.218753 |
| silent-9 / Outlet | 5 | +0.014444 (+0.06628%) | 0.014859 (0.06819%) | 0.007577 (0.03477%) | +52.380193 (+0.07686%) | +50.414870 |

The largest percentage difference is the physically capped withdrawal tap: upstream engineering routing
at that sample is 3.958737 m³/s vs 3.970350 m³/s in the proxy. The requested 200 m³/s is not removed.
The discrepancy is retained, not a native-defect claim. All actual transfers in the uncapped cases
match exactly in this fixture set. The tests assert node sampled balance, physical integral balance,
event-local forcing, code-9 silence, stable diagnostics, refusals, and full-series proxy regression
guards; their guard bounds are descriptive regression limits, not scientific acceptance thresholds.

## Validation

Local Linux Python 3.12.16; Numba 0.65.1, NumPy 2.4.6, pinned optional CATG writer
`704180abd4a4b10f746f413ad4b6f74db2f964d8`. Ruff and strict Pyright checked all modified code/tests.
Initial run stopped on missing optional PyRomb; subsequently installed the exact pinned source into
an isolated target, with Numba-compatible NumPy. 457 focused tests passed on the final integration base, including the new bounded storage profile.
No reference fixture edits, no new native execution, no whole-system/wheel acceptance; final combined
source/wheel qualification and independent review belong to the integration assignment.

**Next:** review this bounded component, integrate and qualify the final combined revision; retain
general transfer/distribution/diversion and row 30 as unqualified, independent from this implementation.
