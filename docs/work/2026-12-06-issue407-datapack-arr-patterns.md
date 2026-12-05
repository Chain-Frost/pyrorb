# PMP6-E — explicit prepared ARR consumer (#407)

Starting PyRORB main: `4d8967736eb2d05e6121ed679ab0617f4796ab12`. Dependencies: [Toolkit #80](https://github.com/Chain-Frost/pmp-toolkit/pull/80), [Datapack #19](https://github.com/Chain-Frost/pmp-datapack/pull/19), [Datapack #17](https://github.com/Chain-Frost/pmp-datapack/issues/17).
The [32-archive baseline](https://github.com/Chain-Frost/pmp-datapack/pull/19#issuecomment-7439428787) passed independent original-source preparation and an earlier verification adapter, not this production route.

The optional PyArrow adapter uses a strict, explicit hash-pinned JSON descriptor
through the existing read_pattern_file boundary. It preserves original archive,
member and row identities and independent AllStats records; it does not reconstruct
CSV/ZIP, normalise increments or change the selector. The descriptor hash binds
the exact resource pins and component selection for existing plan/replay
identities. Existing CSV/ZIP readers and numerical methods remain unchanged.
Source-bound RecIFD admission continues to require its original source.
The resource names/schema IDs are explicitly supplied by the verified registry,
not guessed. Coordinate final canonical schema identifiers with PMP6-B/C.

Synthetic source tests include matching point and areal selections and gross
rainfall, explicit member naming, extra metadata, incomplete-ensemble refusal
and digest/containment refusal. Actual source and installed-wheel results,
representative design/MC workflows, complete 32-archive selection replay and
load/selection timings are required before acceptance. No new source download
or redistribution required. No merge or publication authorised.

Ryan Tools rainfall-loss screening uses PyTUFLOW's point/areal and AEP selection
(including explicit point fallback); PyRORB ARR2019 selection is not interchangeable.
Investigate a shared prepared input conversion through PyTUFLOW's existing
in-memory interface rather than replacing its scientific rules or making a second
Parquet reader. All other output/report workflows consume results rather than
canonical temporal patterns.
