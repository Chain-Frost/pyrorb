# GE 6.52 intermediate-only original admission — Assignment H

[Owning issue #197](https://github.com/Chain-Frost/pyrorb/issues/197#issuecomment-7344086170);
related #3/#5/#7/#91/#144. Baseline main
`a7fccacf1b964a598680803f47dcac208789b1bf`, tree
`67be243d3fb74e80b8c77e0a823ea2e8b8388b78`. Previous measured unchanged-original admission:
16/47; 394 attempts individually classified. The
[GE 6.52 record](2026-12-01-issue197-ge652-original-admission.md) identifies ten additional
asset-free/storage-free originals with one ordinary intermediate print and 97 retained attempts.
The [GE 6.45 receipt](2026-12-02-issue197-ge645-ff-original-admission.md) preserves 25 adverse wet ordinates.
Neither record establishes historical full-precision effective settings.

## Candidate contract

The annotated GE 6.52 mode-1 profile admits exactly one named non-source ordinary print
when the sole terminal non-source node has ordinary-print flag 0 and the observed excess
flag 7. The computation's ordered controls, source/area/reach values, annotations and physical
print record must bind to the directed graphical reaches, source roles, branch stack and terminal.
All edges, sources and requested prints must be consumed exactly once. No inferred print from
the excess marker; no added control or reordering. Zero-print, storage, asset, fractional,
code-8, non-natural and unresolved topology profiles remain outside the scope.

The explicit typed `unprinted_outlet_node` stores the verified positive graphical node ID.
The optional field is omitted for every previous final-print model, preserving their interchange
and model hashes; old schema-1 documents still require the final ordinary print. The new field
changes only the intermediate-only typed model contract and requires review of its interchange
semantics. A typed model independently validates computational closure, and original CATG admission
additionally proves the directed node/edge mapping. The original byte writer remains unchanged;
edited CATG rendering is refused for this profile rather than inventing graphical or print data.
The existing GE 6.52 native CMD execution/export/review refusals remain in force.

The final physical outlet contributes to all source distances, coefficients, routing and storage
even though no user output is requested there. Both Python engines return only requested
hydrographs. Detailed diagnostics for this new profile separately retain the unprinted terminal
discharge and node identity; the compact CMD path still calculates the terminal and validates
it but need not materialise detailed diagnostics. No routing-step arithmetic, engine selection,
forcing, loss, timestep or native comparator is changed.

## Qualification on the original files

The qualified production revision is `3c6393676f4c0f0978f986dae52a48116bd7152a`, tree
`4afb32223cb68a708de6f1daa68578bfa83febe6`. Source and the isolated installed wheel
agree on all individual data for **47 original CATGs and 394 retained attempts**.
**26/47 originals were admitted.** All 16 previously admitted models retain identical
typed controls, areas, reach distances, topology, output identities and source maps.
All 26 recover exact original bytes and round-trip typed JSON. For the ten additions,
an independent walk of the original graph and computation order verifies directed path
closure, complete source/reach consumption, physical terminal and ordinary print identity,
source-to-terminal distances and area-weighted dav. The other 21 originals retain explicit
rejections. Across the 394 attempts, four ran, 247 remain unexecuted in this stage,
105 retain prior projected results, 35 are blocked at original CATG admission and
three retain prior reference/input refusals. [Private evidence PR #103](https://github.com/Chain-Frost/runoff-routing-investigations/pull/103)

The solver-free preflight verified the frozen CATG, STM and report hashes, printed
routing/loss settings, named physical print and entire physical time grid. All four
selections passed and ran using unchanged control vectors with `python-cmd` on both
runtimes. The named print remains the only requested output. The separately retained
physical outlet, source flows and reach storage support the continuity computation.
[Selection record](https://github.com/Chain-Frost/pyrorb/pull/318#issuecomment-7345273990)

| Model / audit case | Matching Q | Signed peak error | Max / RMS Q error as % of native peak | Physical print volume error | Reported peak / time / inclusive volume |
| --- | ---: | ---: | ---: | ---: | --- |
| M36 / S1-E00093 | 401/401 | −0.000027% | 0.000203% / 0.000073% | +0.000332% | pass / pass / pass |
| M27 / S1-E00017 | 156/201 | −0.008716% | 0.009155% / 0.001331% | +0.000202% | pass / pass / pass |
| M30 / S1-E00023 | 153/201 | +0.007623% | 0.008769% / 0.001155% | −0.000122% | fail / pass / pass |
| M33 / S1-E00049 | 170/201 | +0.030223% | 0.030268% / 0.004901% | +0.000563% | fail / pass / pass |

All four first-peak indices and elapsed peak times agree with the retained hydrographs.
The **880/1,004** matching ordinates reproduce the retained projected-settings audit.
The private ledgers preserve all 124 adverse ordinates, as well as the 25 adverse
ordinates from the earlier five-event qualification. Complete Q and raw and physical
clocks, peak and volume values, absolute and relative errors, and candidate source
and outlet flows and storage are recorded privately.

Using trapezoidal flux integration, candidate source volume minus physical outlet
volume and reach storage change is **+0.366697%, −0.153018%, −0.103625% and −0.135584%**
of source volume in the table order. These are nonzero candidate continuity residuals,
distinct from the printed-site volume comparisons. The retained reports lack native
outlet Q and storage for checking continuity. They establish the projected settings
used here. Exact historical full-precision settings and effective-input identity
remain unverified. There are zero historical native-equivalence acceptances, and
physical and scientific qualification remains open.

## Software and handoff

- Local platform Windows 10, CPython 3.14.6. Wheel SHA-256
  `292de6dc3c0dc17b255de723355a21a889c8105c6798e16478c3c20f0b531bef`.
  Package fingerprint `package-code-v1-sha256:6c9fb91c9a7d066f96dc845ae4c653c7830a2fa6b0e95f74f7e9012f961a3b51`.
  Source, wheel archive and installed package bytes match. Both imports resolve under
  their explicit roots with Python isolation and a working directory outside the checkout.
- Local Ruff lint and format passed on all nine changed Python files. All 81 focused
  GE profile tests passed. Public full-index preflight verified 50 cases and 254 indexed files.
- Hosted Windows/Python 3.11.9 tested merge `31b9ae15bc0717a5b854b3fed7e2401e499df025`,
  with the same complete tree as the production candidate. Ruff, strict Pyright and the
  aggregate passed, with 2,642 source tests and 240 installed CLI tests passed. The nine
  source skips and five installed skips were optional numba and, for source, three
  POSIX-only cases. Complete source and installed-wheel reports match field-for-field
  across 50 cases and 19,550 ordinates, with 48 scalar passes and the two retained
  zero-flow peak-time incompletes. [Hosted quality run](https://github.com/Chain-Frost/pyrorb/actions/runs/46880370498)

The public delivery adds the qualification receipt to the existing PR. The risk for G
is the observed nonzero routing continuity. The forcing tokens and original STM
contract are recorded for I. J has the fixed four-case scope and its adverse outcomes.
L has the exact production identity and private evidence for independent review under
[#197](https://github.com/Chain-Frost/pyrorb/issues/197).
