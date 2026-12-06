# Engineering-v1 execution of the original CATG corpus

Based on the combined CATG candidate in #426. The engineering selection uses its own floating-point rainfall losses, reach factors and routing. Code-8 shifting, observation output binding and the fixed tabulated free-weir kernel are shared pure-Python operations. Interstation parameters follow each physical branch to its first parameter gauge. Supplied interstation TEST uses observed runoff net of upstream observations to fit local continuing loss. The route preserves original control and print order, including terminal gauges, translated outlets and unprinted outlets.

The half-hour and finer ordinary-reach path uses the observed native zero floor for negative recession targets. The strict standalone reach solver retains its default numerical failure and the coarse engineering check remains covered. The engineering follow-up covers the supplied original event profiles. Generated gauging or fixed-storage requests still require their supplied event workflow, and broader storage forms and observed FIT remain outside this qualification.

All 46 runnable original CATG locators complete controlled events in source and the installed wheel. The qualification ran 43 effective input triplets, with byte-identical locators sharing a run where applicable. All 143 series and 9,383 ordinates were compared with the independently qualified `python-cmd/cmd-6.44` reference on matching inputs. The source and installed results agree exactly.

| Metric | Largest absolute difference |
| --- | ---: |
| Discharge ordinate as a percentage of the reference peak | 0.542% |
| RMS discharge error as a percentage of the reference peak | 0.282% |
| Peak discharge | 0.519% |
| Physical trapezoidal volume | 0.636% |
| Peak sample offset | 0 |

The pinned public CMD verification still passes all 50 cases and 19,550 ordinates from source and the isolated wheel. They preserve all numerical results from #426. Full preflight verifies 254 indexed payloads. The pipe-only original retains its expected direct native rejection. Historical saved-project admission remains 0/174 under #413.

Code commit `a9932a0241835253ed6ea04c530a7f44bc10fd2b`, tree `3ee2fbf5290f5465c45d657f3f19e95285700156`, Windows 10 and CPython 3.14.6. Wheel SHA-256 `da197afb2fbf5f9060b143ec5eff3315bc8e17ba4d60dc8b790068deaaa546c6`. Package-code SHA-256 `99cb748a79c3651d0cab932d0f40394635077e54280ece5fbc9c1090011f2a69`. [Private per-series receipt](https://github.com/Chain-Frost/runoff-routing-investigations/tree/d421ce9f3eecbf5e308650e3625a9c1f361c904f/evidence/issue197-original-catg-engineering-20261206).
