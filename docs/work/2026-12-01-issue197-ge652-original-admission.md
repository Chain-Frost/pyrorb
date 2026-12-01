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
