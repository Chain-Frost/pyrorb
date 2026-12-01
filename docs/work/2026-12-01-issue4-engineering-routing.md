# Issue #4 — bounded engineering-v1 routing performance continuation

**Draft / partial software evidence, 1 December 2026.** Refs #4, #5, #295.
Keep #6 closed, #103 deferred, the temporary `python-cmd` default and #148
unchanged. Component NP-C targets #301 at
`3d6dd12539d63612eee06a5a3284b7cb5a60656a`, above frozen #290
`8019e06a541767ec0050f9501e03c57ddb9ef810`. Main verified
`8afedb6dabc3a87675e9570ea1261e08780cb7d0`. All three owned implementation
blobs and benchmark were identical across those revisions. No dispatch,
preparation selector, CMD backend, dependencies, native fixtures or release
automation changed.

## Numerical intent and scoped change

- Preserved independent binary64 storage-continuity contract. Retain
  `S=3600*k*Q**m`, the target expression, direct linear recurrence, Illinois
  false-position candidate and midpoint fallback, endpoint damping,
  target-relative tolerance `1e-12*target`, bracket and iteration ceilings,
  all finite/domain checks and indexed refusal messages.
- Return the finite upper bracket with its already computed residual. The
  prior path repeated exactly the same evaluation with identical operands.
  On valid inflows, avoid eager diagnostic formatting; on an invalid
  ordinate, raise the same class and message at the same index, including
  zero-storage routes. The readable reference method remains in place;
  exact prior source stays available at pinned main and #290. No parallel
  solver, native imitation or new numerical profile.
- No change to single-storm or batch arithmetic (docstrings only).
  No Newton, changed convergence tolerance, clipping, substepping,
  reordered forcing, shortened horizon, compiled dependency or JIT.

## Actual isolated-kernel pilot

Direct checkout was blocked by DNS resolution of github.com. Authenticated
GitHub file access succeeded. Transferred original reach source bytes and
verified Git blob `fd384df244c0b7c0a052577eb9115ae395f7f161`.
Candidate reach blob `6a11d0ded9dc0710841031b708a94f61115543a1`.
Original focused reach test blob `cdce4b5f7f809714d8dd276457fc0a18c5c0a531`;
candidate test blob `dabca5fe4856812f110a96a5936bfa908b863cb2`.
Executed candidate plus exact original reach tests and seven added
refusal controls, 34 passed using pytest 9.0.2. The local scratch imported
the isolated reach module, not a full package or wheel.

Host: Linux 6.18.64 x86_64/glibc 2.41, CPython 3.13.5/GCC 14.2.0,
Intel Xeon Platinum 8370C, cgroup quota four CPUs, single process.
No JIT. Standard library only in timed routing. No native invocation.

Authored branched routing-only workload, two input sources, three reaches,
121 ordinates per reach, dt=0.1 h, m=0.8, kc=0.4, dav=6.5 km.
Reach coefficients in order `0.4*(2/6.5), 0.4*(4/6.5), 0.4*(3/6.5)`.
Prescribed source arrays:
`(0.0,(2.0-.5-.02)/.36,(3.0-.02)/.36)+(0.0,)*118` and
`(0.0,(2.8-.5-.02)*3/.36,(4.2-.02)*3/.36)+(0.0,)*118`.
Route the two sources independently, add the two complete arrays in
source order, route the sum. This is an authored kernel workload derived
from the existing benchmark geometry, NOT a fresh full storm, preparation
or CMD replay; source-rate arithmetic in the pilot is intentionally
specified above, not asserted identical to product preparation.

Baseline cProfile over 100 events: 0.504 s cumulative; route_reach
0.499 s/300 calls, _next_outflow 0.449 s/36,000 calls,
_nonlinear_root 0.404 s/36,000 calls, _residual 0.195 s/324,000
calls, _storage_term 0.126 s/360,000 calls; bracket 0.060 s/36,000
calls, abs 252,000 calls, confluence generator 0.003 s. The
duplicate bracket evaluation accounts for exactly 36,000 residual
calls on this cohort. These are nested profile times, not additive.
Full storm source assembly, excess, network traversal and serialization
still require the complete checkout profile.

Three timed repetitions, alternating reference/candidate order by
repetition, retaining all three full reach outputs for every event.
Memory measured in a separate tracemalloc run, not included in timed
runs. No cold process or reporting measurement in this isolated pilot.

| Events | Reference median (min–max), s | Candidate median (min–max), s | Peak traced bytes, both |
| ---: | ---: | ---: | ---: |
| 1 | 0.00130929 (0.00118967–0.00159130) | 0.00121050 (0.00118294–0.00127791) | 14,456 |
| 100 | 0.13141422 (0.13092674–0.15050178) | 0.12759924 (0.12208284–0.12979823) | 1,172,576 |
| 1000 | 1.37656390 (1.34600913–1.47942227) | 1.27362530 (1.25075579–1.41560975) | 11,699,744 |

All timed workload computations completed; no refusals in this timing
cohort. Full array binary64 SHA-256 (big-endian doubles, event order,
reach order then sample order) identical for baseline and candidate:
1 event `35e36c14128a668c47f17f4b1a42f47197e763bc4456f8eaa2db1528367696b3`;
100 events `7b4c8ca05349a3655c0544254df33120739779c345cd6d9517affdbef5d8e7f4`;
1000 events `a4d4adf870a4025fa4caaea253c9cd3f8efd7c90f5788284a2aac62627ca0bbb`.
Measured median gain approximately 7.5% at 1000 events, modest and
with overlapping run ranges. No end-to-end performance claim.

Independent exact reference/candidate paired synthetic reach comparison:
seed `random.Random(29504)`, loop order m=(.2,.6,.8,1.,1.3,2.,5.),
k=(0.,1e-10,.1,1.,10.,1e100), dt=(.001,.1,1.,10.),
scale=(0.,1e-100,1e-10,1.,1e100), 20 inflow samples each
`scale*rng.random()`. Append seven explicit controls:
`((1.,0.,0.),1.,1.,10.)`, `((1.,),0.,0.,.1)`,
`((0.,1e200),1.,2.,.1)`, `((0.,inf),1.,.8,.1)`,
`((0.,-1.),1.,.8,.1)`, `((),1.,.8,.1)`,
`((0.,nan),1.,.8,.1)` (tuple order inflow,k,m,dt).
847 pairs: 809 computed, 16,180 ordinates identical as big-endian
binary64 bytes; 33 RoutingNumericalError and 5 RoutingDomainError
matched by exception type and exact message. Zero result/status
differences. Same full Q implies same derived peaks, first indices,
model clocks and volumes under identical metric calculations; no
native volume or physical-site evidence established by this pilot.

## Remaining exact-head validation

The current register blob
`b90252b3b1504ba6deb753691ada22655a96bdbb` has 85 rows: 50 selected
native printed, 10 selected independent analytic, 25 gaps (including
eight native-printed reference gaps). All 50 selected native rows have
engineering policy status `physical_evidence_unavailable`. Do not infer
current engineering execution support from the historical 36 cases.
Run current source and isolated wheel on the existing corpus/controls;
use the existing register, parser and comparison helper, not a second
native runner. Report every admitted/refused/incomplete row, matched
effective inputs, full Q, peaks, first indices, model/retained clocks,
physical volumes and source/excess, reach storage and continuity.
Native inclusive reported volumes remain separate. Normalize max/RMS
Q errors by CMD peak, undefined at zero; no new universal tolerance.

The existing benchmark now reports first single-event time per workload,
separate from repeated times, full sorted JSON outcome SHA-256 and actual
status counts, and labels timing scope/no JIT. The edited benchmark has
not been run here; repeat 1/100/1000 using identical effective inputs
on pinned reference and candidate source and isolated wheel, record
startup/import, preparation, routing, serialization, total, memory,
status/digest equality and representative cProfile. Exercise existing
test_engineering_accuracy, test_engineering_loss_mode2,
test_single_storm and test_engineering_batch along with reach controls.
Do not infer wheel equivalence from reach-only tests. No local Ruff,
Pyright, build or full checkout (tools absent; DNS blocked); hosted
ordinary quality and independent review pending. Integrate through
NP-A #301 only after qualification. Full #4/#5 acceptance and #103
scientific questions remain separate.
