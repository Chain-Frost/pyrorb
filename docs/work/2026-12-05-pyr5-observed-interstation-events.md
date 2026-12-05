# PYR5 multiple observed gauges in FIT and TEST

This follow-up uses the supplied FIT/TEST workflow from #377 and the
ordered local-area model from #378. Each code-7.1 has a source-bound
observed hydrograph on its own start/finish indices. For the observed
FIT/TEST profile, each nonterminal 7.1 ends one parameter area.
The existing dummy code 7.2 keeps its separately implemented DESIGN
meaning. The fitted continuing loss for a downstream area balances
local rainfall excess against the downstream full observed volume less
the immediately upstream full observed volume. Calculated routed flow
continues through the gauge to the next area.

Two fresh authored runs in CMD 6.44 (SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`)
used natural reaches, two actual stations, 0.5 h steps and distributed
kc 2 and 8. Full observed volumes were 57,600 and 147,600 m³. The
incremental balance targets were 57,600 and 90,000 m³. Native CL values
printed as 25.45 and 27.14 mm/h, consistent with the unrounded balance.
Both modes match all 168 printed Q values across calculated and actual
output at both sites. The tests also check first-peak indices, elapsed
peak times, inclusive reported volumes, independent printed-grid
trapezoidal volumes, local source membership and file-backed source
round trips. The largest calculated Q errors were 4.68e-5 and
4.99e-5 m³/s at the upper and lower stations, respectively.

Original report SHA-256 values:

- FIT: `fa6e2ac19bb8a0b96f2655da43ea99f13c224663e7893131636735851d04c4ea`
- TEST: `58c0290b47cf22d03302d143aaa1e04a8ce258b592555c58ccc9a0794b29dd38`

Public report derivatives remove the absolute scratch path prefix.
The canonical reader accepts the native loss table's actual gauge
labels as its terminator only when the following gauge summaries bind
the same names in order. The file-backed native adapter and compiled
selected engine retain explicit limits for multiple actual gauges.
Generated rainfall, Monte Carlo and interactive routing-parameter
trials remain separate under #117.


## Supplied initial loss and fitted runoff coefficient

CMD loss model 2 calculates the coefficient from the ratio of full
observed runoff to available pervious rainfall volume after initial
loss. In two local single-gauge FIT/TEST runs, the effective coefficient
prints as 0.27. The reference path derives the unrounded coefficient
and matches all 84 calculated and observed native samples, including
native peak times and volume tokens. Distributed observed IL/RoC
remains outside this qualification.

- FIT: `80809018ec3097ab42b236fcdfcab5266b883270967670e1b743bd71e27114a5`
- TEST: `b5d45ce67c6671392670cede27709a383712f8f540db2830de58a114ffaac779`
