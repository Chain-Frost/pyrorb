# Engineering throughput and matched routing controls

The batch benchmark, in-memory reach comparison and complete deterministic project runs measure different work. Each timing is bounded by its workload, runtime and measurement window.

## Workloads and throughput

November #6 Windows Server 2025 AMD64 / CPython 3.13.17 used two sources, three natural reaches, one outlet, 120 increments of 0.1 hour and m=.8. Exact source `f351805edbfeb7cded94fe29793763f22246103a` produced 1,000/1,000 computed-unvalidated outcomes, median total 1.5843574 s (range 1.5789743–1.5915099) over three repeats versus the owner's 10 s stopping rule. Warm compute and JSON medians were 1.4610127 and .1401813 s in separate timed samples. Python allocation tracing reported 6,562,352 B. Quality [43648286419](https://github.com/Chain-Frost/python-runoff-routing/actions/runs/43648286419) passed 842 source checks and installed wheel checks. Reproduction at that revision uses `python repo-scripts/benchmark_engineering_batch.py --events 1000 --repetitions 3`. [Batch receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-15-issue6-batch-performance.md)

ENG-03 used 100 supplied storms/topology, 120 increments / 121 samples, prepared geometry and three alternating warm trials. At the corrected shared recurrence, reference vs optional compiled medians were .188222/.026111 s on three reaches m=.8; .131879/.033300 s on 17 reaches m=.8; .084597/.031292 s on 17 reaches m=1. All 300 unique results matched in full, including 36,300 outlet ordinates. The corrected wheel `3e8c98b2db2e38e863cf5859dd6d2e2ab475afb96acc34dd9fa35b7ebafd64c4` passed 74 isolated ENG-03 checks. Keep cold JIT, negative-target and overflow refusals and environment-specific optional dependency evidence separate from the warm control. [Reach qualification](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng03-compiled-reach.md)

ENG-05 and ENG2 B/C used matched synthetic project workloads at 2/3/4/48, 11/17/20/200 and 60/90/40/384 sources/reaches/wet bins/increments. ENG-05 initial warm CMD reference/compiled medians were .05774/.00662, .52063/.01189 and 4.91758/.04650 s. One warm repeat of the medium compiled control took .19608 s. The exact field-access optimisation preserved objects and measured .25164 → .25440 s for the large engineering reference. ENG2 then bypassed repeated dry-interval loss work and reused compiled network buffers with strict input ordering.

| ENG2 wall seconds | Reference before → after | Compiled before → after |
| --- | ---: | ---: |
| Small | .00471 → .00590 | .00400 → .00324 |
| Medium | .03604 → .02999 | .01331 → .01358 |
| Large | .29820 → .20811 | .12771 → .06977 |

Complete paired output equality held within each engineering implementation. Small reference and medium compiled wall timing worsened. ENG2 passed 236 selected tests and focused lint/type checks. [Routing times and result identities](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng2-bc-performance.md)

## Difference attribution

All six ENG-05 first-peak indices matched across engineering and CMD. At the large outlet CMD peak was 120.70015 m³/s, signed engineering difference −.293608 m³/s, max absolute ordinate 3.380183 m³/s (2.80048%) and RMS .217745 m³/s. Signed volume difference was +11,639.34704 m³ (+.17940%). Matching CMD source/coefficient and stored join/output precision left max difference 3.380180 m³/s. In the worst sample, difference grew across branches and joins from −.000111 m³/s at reach 1 to +.774117 m³/s at the join then +3.380180 m³/s at reach 90. The balance attributes +1,753.17099 m³ to signed raw-target floors and +9,886.37593 m³ to accepted root residual differences, with smaller source and stored-addition terms. That controlled comparison leaves a retained discrepancy, with separate limits for the pinned proxy and real native or physical acceptance. [Matched full-grid diagnostics and volume budget](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-12-26-eng05-matched-performance.md)
