# PYR4-I specialised routing assessment

**4 December 2026 · PYR4-I · Native applicability assessed, product implementation deferred**

[Special-storage design #341](https://github.com/Chain-Frost/pyrorb/issues/341) and
[channel-only and reservoir-only routing #351](https://github.com/Chain-Frost/pyrorb/issues/351)
were assessed on public main `b177503c9be5e41467aafdc8d0696222d8ccadda`. The reviewed baseline had
[passing Windows main quality](https://github.com/Chain-Frost/pyrorb/actions/runs/47159717696).
At kickoff, local fixed-storage and channel-I/O worktrees pointed to the same main commit. The publication
refresh found no PYR4-D/F implementation PR. PYR4-E opened [draft #356](https://github.com/Chain-Frost/pyrorb/pull/356)
at `39add9443fe2bc804925a2a6f3d40a3dd2787cec` with a wet fixed code-16/flag-3 receipt. Its 3.11 check was in
progress and review was pending at inspection. The fixed-storage control has its own supplied spillway
dimensions, and its result supplies no interactive trial input mechanism. The
[PYR4 roadmap entry](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7388743915) coordinates the
[single CMD matrix](../CMD_FEATURE_MATRIX.md).

## Special-storage design (#341)

The January 2010 Version 6 manual (R1 §§2.4.3, 4.2, Table 5-2 and Table 6.1) describes interactive DESIGN
trials with drawdown, outlet dimensions and an applicable storage–elevation relation. It describes a RORBwin
input screen for trial details. Code 16.1 additionally reports inflow and outflow. The CMD PAR specification
(R2) has fields for paths, routing/loss parameters and reporting verbosity. It specifies no trial input fields.
Source references are registered in [SOURCES.md](../SOURCES.md).

Two separate CMD launches inserted a single design operation before the terminal print in the public
`fig67-ilcl-confirmed` catchment (`5ca232d0ac52719458b39582f28b2634012325329345816f3b4daf74140bba07`),
one per fractional code. Both used its indexed STM (`4371d9e952d3ba6ea9cd7b226c2f2b19a9998bce4186aab83cf61de91a9ccc3b`)
and effective settings kc = 10, m = 0.8, IL = 20 mm and CL = 2 mm/h. The test inserted discharge flag 3,
weir coefficient 1.7 and a flag-2 elevation–storage relation of S = 100,000 H in SI units. The design
record leaves spillway dimensions for the interactive step, as prescribed by Table 5-2.

CMD preserved both fractional codes, echoed the prepared inputs, and entered the interactive-design calculation.
Both trial summaries showed zero initial drawdown and an empty spillway list. The first range error was
reported at 0.15 m³/s in both cases. The fatal log accompanied a zero process exit in each case. There were
no complete trial hydrographs, peaks or level/storage outputs. This evidence establishes recognition and the
missing effective trial inputs for the tested file-only path. Successful interactive design is documented via
RORBwin. The checks do not establish that every conceivable CMD input path is unavailable.

Keep the Python design-trial workflow deferred. Reopen a CMD-compatible implementation only with a supported CMD
trial-input mechanism and complete wet results, including the 16.1 site list. An alternative numerical profile
requires owner approval and the PYR4-D/E fixed-storage, outlet and initial-state interfaces. If a fractional
code becomes admissible, coordinate canonical decimal text at the JSON/result boundary and raw token
provenance with PYR4-A and PYR4-H.

## Channel-only and reservoir-only routing (#351)

R1 §2.2.2 distinguishes `kr = F × L` for area-free flood routing (Eq. 2-4) from `kr = F × L / dav` for
catchment routing (Eq. 2-3). The area-free calculation uses the reach length in km and the reach-type factor
without an area-weighted distance. Table 5-2 skips subarea and rainfall data and uses the prescribed hydrograph
start/finish indices and ordinates. R1 §10.2 illustrates the area-free method.

An authored DESIGN event contained one concentrated flag-0 inflow (code 9), elapsed indices 0–4,
and discharges `0,8,16,8,0` m³/s. Both successful cases used the same 1 h timestep, 48 calculation increments,
kc = 0.5 and m = 1. The STM carried the event header and hydrograph fields only. The capture harness wrote one
ISA and one burst slot with zero loss values in its fixed CMD PAR format. The native reports skipped rainfall
and subarea reads, and there were no area records, rainfall records or rainfall-excess controls.

| Case | Network and output identity | Observed result |
| --- | --- | --- |
| Channel only | Code 9, code-7 upstream print, code-5 natural reach of 4 km, code-7 downstream print | Native relative delay 4.000. All 49 printed outlet samples fit the independent 2 h linear storage trapezoidal recurrence within half of the 0.0001 m³/s print digit. Peak 8.2560 m³/s at elapsed index 3. |
| Reservoir only | Same inlet and prints, with fixed code 16 in place of the reach. Flag-1 S–Q pairs (0 m³, 0 m³/s) and (720,000 m³, 100 m³/s), zero initial drawdown and no elevation table. | All 49 rows present. The upstream print equals the reservoir influx and the reservoir outflux equals the downstream print at every printed index. Peak 8.1644 m³/s at elapsed index 3. |
| Missing ordinate | Channel-only network and unchanged 0–4 declaration, with the final supplied zero removed | Native insufficient-data error at hydrograph 1, fatal log and no usable flow table despite exit code zero. |

For the channel witness, the storage time constant is kc times kr, or 2 h. With a 1 h step, continuity
and the linear storage law give `out[n] = 0.6*out[n-1] + 0.2*(in[n-1] + in[n])`. The largest absolute
difference between that recurrence and the printed outlet samples was 0.000048843 m³/s.

Both successful reports bind elapsed index 0 to native Inc 1 and raw Time 1.00 h, and elapsed index 3 to
Inc 4 and raw Time 4.00 h. Native summaries independently give a peak time of 3 h at the downstream print.
Initial displayed flow is zero and the recession reaches printed zero within the horizon in both cases.
The reservoir case starts at the reported cease-to-flow elevation. The code-16 site list puts outflow in
`Hyd002` and inflow in `Hyd003`. The preflight manifest anticipated those two labels in reverse order.
The report site table and the complete series identities above correct the binding. The manifest is retained
as written.

Physical trapezoidal integrals of the printed inlet and channel outlet are both 115,200.00 m³. The reservoir
outlet integrates to 115,047.36 m³ on the printed hourly grid, a residual of −152.64 m³ (−0.1325% of inlet).
The four-decimal print resolution cannot explain that difference. Both reservoir volume summary tokens are
`1.15E+05` m³ and cannot resolve it. Native substep states and fluxes were not observed, so whether the residual
arises from output-grid integration, subdivision behaviour or another cause remains undetermined. Peak storage
and level were not measured. The reservoir result establishes bounded native execution and output identity.
Continuity and full storage-method qualification remain open.

Stack the channel slice on PYR4-F's prescribed-flow parser, typed input and dispatch. Use an explicitly area-free
event with its own geometry rule and the ordinary reach router. The reservoir slice also needs PYR4-D's fixed
S–Q method; bring in PYR4-E only for outlet/drawdown profiles actually covered by corresponding evidence.
Retain the native horizon and both clocks, require declared source lengths and identities, and reject malformed
source records before routing. The first implementation comparison should replay the complete channel witness.
Resolve the reservoir printed-grid residual and assess substep continuity before claiming fixed-storage equivalence.

## Evidence and validation

The five cases ran locally on Windows 10 build 19045 with the fingerprinted RORB_CMD binary
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`. Both failure and success reports
carried the 6.44 banner dated 12 March 2019. The installed R1 manual SHA-256 was
`8faf7661a50aedf7c8dbc49511472913c63fa9341c0b73869e8fb35bb8267ed7`.
The existing [capture tool](../../repo-scripts/rorb_reference.py) staged and audited all five manifests.
Inputs, full reports, PAR and manifests are retained locally under ignored `.local/pyr4-i/captures/`.
The SHA-256 values identify the exact staged inputs and unsanitised reports.

| Case | CATG SHA-256 | STM SHA-256 | Staged PAR SHA-256 | Report SHA-256 |
| --- | --- | --- | --- | --- |
| Design code 6.1 | `80e31e7b92a6baac7e64afb1563b61fd719c863bfbb7e014b5f584b52ae22459` | `4371d9e952d3ba6ea9cd7b226c2f2b19a9998bce4186aab83cf61de91a9ccc3b` | `78bf9452fcf48f5af90cda7bfe42d497c6a3c137af82ae654b1a61477c48f7ce` | `409bd83eafea36021f696759e473765e11435da5dd30d3a9fd27efc8f606bd2b` |
| Design code 16.1 | `64fae3236491e0d9e31c7f2669cfb0cf9950f9fb17331dcf2ececb30213db64d` | `4371d9e952d3ba6ea9cd7b226c2f2b19a9998bce4186aab83cf61de91a9ccc3b` | `763ec97e12e931c6c6f673cf8c1fba9a327df18bfc23af58ddc2a617e648ace2` | `b0f0674ec92737b758f0a3674a9f59b53b70a6fa95080bf7df48cbe952d686a6` |
| Channel only | `20e5e37b47914f124b2052ec22b1abe86e53d2a8a275db8f928b3d62de900d3a` | `16fb4568147d9fbc07190f13c07e8b8b100c331bcaee4325ece8e274280dd3e4` | `e77b78c5c2d24bb24cc15c264471d00acefe753185041b63f1ec5649b11621a4` | `b010c844c690119728b5ffef79184aa7270457243e16cc83ec6966de037292fc` |
| Reservoir only | `9aef2d743082490cb56e55affda297454ecf9a9d6fc8b0c47f49cf8ba0ca3f1a` | `16fb4568147d9fbc07190f13c07e8b8b100c331bcaee4325ece8e274280dd3e4` | `84733e75256ab7abf836e46e669b915701a13c2f7c8993cf12616c2326132fcf` | `21dde416c414c4b81eac6a72162fd355a0bd20f50048df6acb44a933c968f9ea` |
| Missing ordinate | `20e5e37b47914f124b2052ec22b1abe86e53d2a8a275db8f928b3d62de900d3a` | `47c8fe04c0ba495bde29241ea076fafc66c1dc5c5336892bea54b4c66acc9c3c` | `13e89a42bc9b480102f53aa266c80eaf737152bd00d42de4e7c4836d81c79c0c` | `0d6de8cd562dcd1d5dc79db4d4f8561170f5b67d80411c4a529efabea7331ea6` |

On Windows 10 and CPython 3.14.6, Ruff 0.16.6 and strict Pyright 1.1.414 passed. The focused
reference, ordinary single-storm and project-workflow suite passed 73 tests. Full-index preflight
verified 254 files. Fresh source and isolated installed-wheel runs of the existing public comparator
produced byte-identical 50-case reports (SHA-256
`ba0906de90a8ae165168ec60c4966bac47a6312d64075ce72bba12552b42ae21`). All 19,550 ordinary discharge
ordinates matched at print precision, with 48 complete scalar passes and two expected undefined
zero-flow peak times. Both package imports reported code fingerprint
`def4aabe70caa396a7828139fa1f884669c9c0f47a3922f68e103f049062eb6b`. The external
`pip --target` wheel was loaded with isolated Python outside the checkout, and its installed sources
verified against wheel SHA-256 `cb2c1a3d280d4d400a2a843e0ac32a8549004c9f61b65863ff7b7c99d2b1b4d1`.
These checks cover the unchanged ordinary software baseline.

No specialised Python/CLI workflow has been implemented or qualified at this revision. The captures are
applicability evidence outside the authenticated 50-case register. Keep both owning issues and the wider
[#3](https://github.com/Chain-Frost/pyrorb/issues/3) and [#5](https://github.com/Chain-Frost/pyrorb/issues/5)
qualification gates open.
