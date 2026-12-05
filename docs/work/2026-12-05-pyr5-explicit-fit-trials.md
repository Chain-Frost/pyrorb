# PYR5 explicit observed FIT routing trials

A bounded CMD 6.44 experiment reused the retained wet FIT CATG and STM.
With the original PAR kc=3 and m=1, two candidate pairs (4,1 and 5,1)
were supplied on stdin. CMD produced one FIT run and the same 42 print
tokens as the closed-stdin capture. A PAR with kc=4, m=1 still produced
one FIT run. It changed 19 calculated ordinates and preserved all 21
observed ordinates. An interactive parameter selector remains unverified.

CMD 6.44 executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Original report SHA-256
`5da538f1e5389f0adc126b51d7247a1395e4968f06d1d79ad9f7f396ccfcc5ab` (kc=3)
and `8197f3dac0a22887bfc10beea04b41b429d646f12a04297013446b27d1d7ed54`
(kc=4). The calculated native peaks are 11.4543 and 9.0356 m^3/s,
both at elapsed 2.00 h. The printed-grid volumes are 141195.24 and
133452.63 m^3; the computed volumes are 141195.556 and 133452.536 m^3.
The reference backend matches all 84 calculated and observed tokens,
first-peak indices and volumes within the printed-grid budget.

Use `python -m pyrorb.project_batch PROJECT OUTPUT --events REQUEST`
with a file-backed observed FIT project and a version-1 request.

```json
{
  "format": "python-runoff-routing-explicit-events",
  "schema_version": 1,
  "events": [
    {"event_id": "base-kc3"},
    {"event_id": "trial-kc4", "routing": {"kc": "4"}}
  ]
}
```

The report keeps trial order, effective model identity, both flow
series and FIT diagnostics, with the source project unchanged. The
supported profile requires the reference python-cmd engine, one actual
gauge, one area and lumped kc/m. Storm and loss overrides are rejected
per event. Compiled, native and Monte Carlo validation boundaries still
apply. The batch evaluates supplied candidates.

