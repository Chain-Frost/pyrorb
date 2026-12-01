# Bounded original GE 6.52 source admission candidate — 1 December 2026

Owner: PY-I; [#197](https://github.com/Chain-Frost/pyrorb/issues/197),
[#3](https://github.com/Chain-Frost/pyrorb/issues/3), [#5](https://github.com/Chain-Frost/pyrorb/issues/5)
and [#7](https://github.com/Chain-Frost/pyrorb/issues/7). Stack on
[PY-D #287](https://github.com/Chain-Frost/pyrorb/pull/287), exact parent
`d3ff391c51065e99df163b5902c9cbae1e954d95`. Its qualified software parent is
`06bf2467abe7b68ef01eaa80bd05134a39c0b3a3`. Main remains `8afedb6dabc3a87675e9570ea1261e08780cb7d0`
at preparation. Retain #287's measured 9/47 candidate and the released 8/47 baseline.
This new implementation is a candidate, not a fresh original-file admission or scientific acceptance receipt.

## Original evidence and field mapping

Authenticated [private PR #95](https://github.com/Chain-Frost/runoff-routing-investigations/pull/95)
at original evidence pin `3c2f9053b2e8b04daba78f4f6f043aff7cd2da8e`.
Read the retained model ledger and the three bundle parts containing the original CATGs through authenticated
repository access. All 27 GE 6.52 original byte sizes, CRCs and SHA-256 identities match the retained ledger.
The ledger's compressed and uncompressed hashes and the three part SHA-256s match their manifests.
This was read-only in-memory interrogation of selected archived originals, not a full restored-workstation
archive verification, source/wheel run or fresh native observation. See the
[coordination record](https://github.com/Chain-Frost/pyrorb/issues/197#issuecomment-7293807371).

| Cohort | Original CATGs | Retained attempts | Candidate disposition |
| --- | ---: | ---: | --- |
| Asset-bearing backgrounds | 10 | 3 | Deferred; six contain declared storage, and fractional and other print/layout forms remain separate |
| Asset-free declared storage | 1 | 0 | Refuse |
| Asset-free, storage-free, two ordinary prints including terminal | 4 | 6 | Initial candidate, original execution not yet run |
| Asset-free, storage-free, one intermediate print only | 10 | 97 | Refuse; typed final-output contract unchanged |
| Asset-free, storage-free, no ordinary prints | 2 | 32 | Refuse; no fabricated print |
| Total | 27 | 138 | No new admission measured yet |

The 16 asset-free, storage-free originals share the ordered counted sections with zero comments,
storages and external-flow declarations; background signature `T F` with no asset payload; named
node/reach records; natural reach mode 1; ordinary controls 1/2/3/4/5/7; zero impervious flag and
fractions. Node records contain ID, x, y, icon, source/end flags, downstream ID, display name,
area, impervious fraction, ordinary print, excess flag and comment flag. Reach records have ID,
display name, endpoints, translation/type/print flags, length, slope, point count and comment flag.
For the initial cohort, one declared point has two separate numeric coordinate components.
No path or image is opened. The six-decimal graphical areas and five-decimal computation areas
have intersecting half-unit intervals (largest observed difference about 0.000005 km2);
the computational table is authoritative, not rounded or replaced.

Independent read-only traversal of the original ordered annotations and directed graphical IDs
matched source names/order, exact reach lengths, all reach IDs, stack endpoints and confluences,
and every ordinary physical print's attached label across the 16 models. The latter is an
explicit attached location distinct from the inline display name. Code 2 adds a source at the running
node and routes downstream, even in implicit natural mode; the original records explicitly identify
the reach and source node. Graphical terminal excess flag 7 is present in all 16, including the
no-ordinary-print sources. The candidate preserves it in original metadata and a source span,
but does not infer an extra ordinary control-7, implement a new native excess-report output,
or claim scientific interpretation beyond the retained ordinary routing vector.
No intermediate or terminal instruction is added, removed or reordered.

## Implementation contract

- Reuse the canonical codec's section/count/node/reach readers, and PY-D's directed-stack/physical-print
  binding for the exact original computation. Keep GE 6.45's existing unique-length rule and mode-1
  code-2 refusal; GE 6.52 binds explicit IDs and supports repeated lengths.
- The syntax-independent typed natural-reach model no longer couples code 2 to an explicit wire encoding.
  The reader still restricts implicit code-2 source admission to the bounded GE 6.52 dialect.
  Existing code-11 constraints exclude combinations with code 2. No schema, kernel, engine default or
  writer implementation is changed.
- Require the initial two named non-source ordinary prints, including a terminal print, zero FI,
  observed terminal excess metadata and source/graph consistency. Unknown profiles fail closed.
  Keep storage, non-natural reaches, fractional controls, backgrounds with assets, alternative print
  semantics, GE 6.49 and saved PAR separate. Original-byte export remains available without a writer;
  edited rendering is still subject to the existing separate PyRomb restrictions.
- The separate redacted structural profiler remains a structural profiler; success is not parse acceptance.
  A version-only relabelling of the retained 6.45 explicit-mode fixture remains unsupported.
  Synthetic positive/negative controls include duplicate lengths, non-ordinal graphical IDs,
  exact ordered source labels/values, graph conflicts, count/point errors, assets, flags, unsupported
  controls, physical labels, byte round trips, typed JSON and ordinary CMD adapter outputs.
  The existing installed-wheel quality step includes the same public focused test file.

## Required qualification before review/integration

No new full source/installed-wheel or private original-corpus execution is claimed at preparation.
On the authorised restored bundle, reuse the existing PY-D private #95 qualification scripts,
append a separate PY-I receipt, and reclassify all 47 unchanged CATGs / 394 retained attempts.
Confirm each original round trip, ordered typed sources, lengths, control annotations and print-site
bindings. Compare complete source and isolated-wheel outcomes, not just totals. The initial target
is four additional originals on the #287 candidate (13/47 conditional, not achieved).
Reassess the six sampled attempts only where unchanged supplied storms and independently rebound
effective parameters and physical labels permit the existing comparator. Coordinate PY-K and PY-H;
historical exact input identity and new native CMD equivalence remain unproven. No native launch
is necessary for initial source admission. Keep existing public 50-case Q/scalar tolerances,
input hashes, adverse/undefined outcomes and separate output/site and scientific gates.

No restricted originals, names, paths, coordinates or reference hydrographs are public fixtures.
No new register, duplicate computational parser, native executable, release or gate closure.

## Subsequent software qualification — 1 December 2026

[Draft #298](https://github.com/Chain-Frost/pyrorb/pull/298) is stacked on #287. The first
implementation run 46544265430 stopped at a Ruff EM101 violation; this was corrected without
suppressing lint. Exact qualified software is `f496cf2a42b12bf124114216fb6df8aef9c519cc`.
[Run 46544532682](https://github.com/Chain-Frost/pyrorb/actions/runs/46544532682)
completed successfully on Python 3.11.9 / Windows; the tested merge
`f38b4f40f2cac203cbc3a09982a20635633c4fad` has no file differences from that software commit.
Actual job 142291641140 logs record:

- Repository checks: 729 files, zero errors; Ruff check and format pass (392 files);
  strict Pyright zero errors, warnings or information.
- Full source suite: 2,163 passed, 7 skipped. Separate deviation diagnostics: 2 passed.
- Wheel/sdist build, namespace checks, isolated installed-wheel import, CLI and reporting checks pass.
  Isolated test groups: 286, 168 and 229 passes (683 total), 3 skips.
- Wheel SHA-256: `aa0eec6c45c6da47d4e1621670f40bfbbf5cd053adcb7db2770bf87556787941`.
- Both fresh original-50 public CMD reports were recovered from the job log and compared
  as complete JSON strings: exactly equal, 50 printed passes / 19,550 ordinates,
  48 reporting passes / 2 legitimate all-zero peak-time incompletes, no failures.
  No native process was launched. No reference or tolerance was changed.

This closes the public software qualification of that exact code, not the private original-file
admission, original-event execution or scientific acceptance. This documentation update does not
change the qualified package. A new qualification run is necessary only for changed software or
a different final integration candidate.

## Full-population identity and separate background cohort

Subsequent read-only interrogation matched all 47 archived original CATG locator objects to
their retained byte sizes, ZIP CRCs and SHA-256 values. This is not a Python parser admission
or workstation execution. Private details and source identifiers are retained in
[private #95](https://github.com/Chain-Frost/runoff-routing-investigations/pull/95#issuecomment-7296334060).

All eight first-gate GE 6.45 background-flag originals have the asset-free `F F` signature.
Four contain code 8; three contain fractional controls, but those three overlap with the four
code-8 originals. The union is four, not seven. The other four have ordinary control families.
Three of those four account for all 158 retained attempts in this cohort. Independent static
directed-ID, source, stack and physical-print mapping succeeds for those three; the fourth uses
a different annotation form and has no retained attempts. The promising three also require
bounded 6.45 implicit-code-2, coordinate and display-record qualification. The separate 6.45
`T F` named implicit-code-2 exclusion has compatible static bindings and no retained attempts.

This is a higher-value separate follow-up with PY-D, not additional #298 admission.
Do not broaden the GE 6.52 profile or weaken existing 6.45 gates on this basis.
The GE 6.49 source remains separate (fractional control, no retained attempts).
See [#197 correction and coordination](https://github.com/Chain-Frost/pyrorb/issues/197#issuecomment-7296333394).
The #298 target remains conditional 13/47; actual unchanged-original source/wheel validation,
classification of all 394 attempts and matched effective-input review remain outstanding.

## Unchanged-original source and isolated-wheel qualification

Source checkout `7baeec537676af9d328184855247217d22799807` carries the qualified package
`f496cf2a42b12bf124114216fb6df8aef9c519cc` on exact #287 parent
`d3ff391c51065e99df163b5902c9cbae1e954d95`. The restored five-project evidence environment
on Ryan-AM5 (Windows 10 build 19045, Python 3.14.6) verified the entire archive against the
original evidence pin and read the 47 unchanged CATGs by recorded byte size, CRC and SHA-256.

**13/47 admitted, up from 9/47 on #287.** M24, M26, M29 and M34 are the four additions.
All nine #287 admissions retain their complete typed values and source maps. The source and
isolated-wheel runs agree for every individual CATG and all 394 attempts. Original-byte and
typed-JSON round trips, ordered controls, computational areas, reach lengths, raw source spans
and physical print records pass for all admitted models. The four GE 6.52 cases also pass an
independent walk of the original ordered controls against directed graphical reach IDs and
endpoints, source-node fields, confluences and both named print sites. The 34 remaining files
include 23 GE 6.52 exclusions (10 asset-bearing, one asset-free with storage, 10 intermediate-only
and two without an ordinary print), eight separate GE 6.45 background exclusions, the two earlier
GE 6.45 print-layout/implicit-code-2 exclusions and the separate GE 6.49 source.

All 394 sampled STMs admit. The attempt ledger has 290 original-CATG blocks, 97 previously executed
#287 diagnostics, one earlier diagnostic retained without replay, three new GE 6.52 diagnostic
executions and three GE 6.52 attempts blocked at input/reference preflight.

| New admission | Retained-attempt outcome |
| --- | --- |
| M24 | One executed attempt, 802/802 printed ordinates match at two named sites |
| M26 | Two blocked attempts. The supplied 0.5-hour STM clocks conflict with the 3-hour reports, 200 rows per attempt. One report column also lacks a physical name |
| M29 | One blocked attempt with conflicting physical labels. One executed attempt, 402/402 printed ordinates match at two named sites |
| M34 | One executed attempt, 402/402 printed ordinates match at two named sites |

The six attempts were independently rebound to their unchanged supplied storm and original report
identities and to the retained report-projected kc/m/IL/CL settings. One previously printed-Q-matched
diagnostic has the STM/report clock conflict and remains preserved with its original disposition.
The new comparison excludes that attempt without shifting its clock. The three new executions
match 1,606/1,606 ordinates over six all-zero series. Six reported peak magnitudes and six
inclusive-volume diagnostics pass. All six peak times and relative peak/Q/volume errors are
undefined, and the separate trapezoidal physical volumes are zero. There are zero new historical
native-equivalence acceptances. The prior 26 adverse volume diagnostics and 96 undefined peak
times under #287 remain in its own receipt.

Source and installation match the wheel for every package source file. The package-code fingerprint
is `b4d5f0810cc352a5c03e47d9fb9cd66f31780ad3ee973ed45bb7197ab0ecbb5d`
(`package-code-v1-sha256`). The local wheel SHA-256 is
`1f765923842b4f435d58d9235ecb9fd2909699276ca3d63f5a976a105299f704`.
Both imports used explicit roots under isolated Python outside the checkout, and the installed import
resolved inside the clean external target. Exact local paths, artifact identities, complete
individual ledgers, all Q/clock/scalar/integral observations and binding conflicts are retained in the
[private append](https://github.com/Chain-Frost/runoff-routing-investigations/tree/1fdb869cefdae7fcba96e0b41d5bce97b92aedf6/evidence/issue197-ge652-20261201).
The local preflight verified all 254 indexed public files and 50 public cases. Existing
[run 46544532682](https://github.com/Chain-Frost/pyrorb/actions/runs/46544532682) supplies the
unchanged package's lint/type/test and complete public source/wheel numerical comparison.

PY-K was asked to independently review the six Set E bindings. Exact historical settings, named
site conflicts, incompatible clocks and nonzero-flow science remain open for independent review.
The GE 6.45 background-profile follow-up stays with PY-D. No product-code change or new native
launch was needed. [#197](https://github.com/Chain-Frost/pyrorb/issues/197),
[#3](https://github.com/Chain-Frost/pyrorb/issues/3), [#5](https://github.com/Chain-Frost/pyrorb/issues/5)
and [#7](https://github.com/Chain-Frost/pyrorb/issues/7) remain open.
