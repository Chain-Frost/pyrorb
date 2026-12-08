# PMP6-E — explicit prepared ARR consumer (#407)

Starting PyRORB main: `4d8967736eb2d05e6121ed679ab0617f4796ab12`. Dependencies: [Toolkit #80](https://github.com/Chain-Frost/pmp-toolkit/pull/80), [Datapack #19](https://github.com/Chain-Frost/hydrology-datapack/pull/19), [Datapack #17](https://github.com/Chain-Frost/hydrology-datapack/issues/17).
The [32-archive baseline](https://github.com/Chain-Frost/pmp-datapack/pull/19#issuecomment-7439428787) passed independent original-source preparation and an earlier verification adapter, not this production route.

The optional PyArrow adapter uses a strict, explicit hash-pinned JSON descriptor
through the existing read_pattern_file boundary. It preserves original archive,
member and row identities and independent AllStats records; it does not reconstruct
CSV/ZIP, normalise increments or change the selector. The descriptor hash binds
the exact resource pins and component selection for existing plan/replay
identities. Existing CSV/ZIP readers and numerical methods remain unchanged.
Source-bound RecIFD admission continues to require its original source.
The resource names/schema IDs are explicitly supplied by the verified registry.
The four identities, version `1.0.0` and corresponding `-v1` resource schemas
are now pinned to the [installed readback](https://github.com/Chain-Frost/pmp-toolkit/pull/80#issuecomment-7450192063).
The pack envelope version remains independently pinned, not inferred.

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


## Production donor replay

Previous source/wheel candidate `399db696c3c43010380b04d62418a5864b3063f1`
passed [CI 47599756553](https://github.com/Chain-Frost/pyrorb/actions/runs/47599756553)
and [review](https://github.com/Chain-Frost/pyrorb/pull/409#issuecomment-7450201235).
Canonical resource checks were subsequently committed at
`ed7eedacff70360aba429e3eba781877f17ecd29`; final head requires fresh CI/review.

The offline replay entry point
`repo-scripts/check_arr_prepared_donor.py` consumes the existing archive cache
and verified installed profile, with no downloads or conversion. Use the
[exact donor inventory](https://github.com/Chain-Frost/hydrology-datapack/blob/d9621d16c7fae2ec50f8fcbfa35bf4e88d1514d3/docs/evidence/arr-temporal-patterns-donor-inventory.json)
(Git blob `f081696daae879e8da60a8e3484e81be25068451`).
Run with the exact candidate wheel installed outside the source checkout:

```text
python /path/to/pyrorb/repo-scripts/check_arr_prepared_donor.py --inventory /path/to/arr-temporal-patterns-donor-inventory.json --archives /path/to/original-cache --installed-profile /path/to/verified-profile --index-sha256 INDEX_SHA256 --manifest-sha256 MANIFEST_SHA256 --receipt /path/to/new-receipt.json
```

For the retained historical donor, index SHA-256 is
`ad07ba39e5a58aac1d27becfbc97233d01336022c28ef05d02fe80082b642a0e`
and manifest SHA-256 is
`16224ab67f20e0d642837be20a51cd2ba45413ce48b1e81f4c531d3eaa3af15e`.
For a newly verified v2 envelope supply its own reviewed digests and keep
the four payloads byte-identical. The script verifies all source/payload
hashes, all component pattern rows and AllStats cells, combined archive
order, the 2,880 point/10,680 areal selections and 120 matching areal refusals,
and the historical FLTeast ZIP refusal. Timings distinguish loading and
selection. The receipt is a new artifact; no prior data or evidence is
overwritten. These are predeclared acceptance conditions, not claims of a
completed actual-data replay. Preserve exact wheel hash and commit with
the receipt through the coordinator's existing installed campaign.

The coordinator's [v2 transport check](https://github.com/Chain-Frost/pyrorb/pull/409#issuecomment-7450321872)
reports fresh v2 installation and Rwest point/areal production readback on a
prior checked wheel. This is not the full 32-archive production acceptance.


## Saved-plan regression and metadata pairing

The exact earlier candidate `a59f0bae8e30456a1937ab87b5df9efe5a13fa37`
passed [CI 47601107564](https://github.com/Chain-Frost/pyrorb/actions/runs/47601107564)
and [independent review](https://github.com/Chain-Frost/pyrorb/pull/409#issuecomment-7450429583).
The follow-up synthetic regression creates a real saved sample plan,
compares the effective events against CSV-derived patterns using the same
draws, deletes the CSV before preparation, routes the resulting request,
and refuses modification of either pinned Parquet payload. The descriptor
reader also refuses a mismatched increment/AllStats component pairing.
These checks do not replace actual-profile parity.

The donor runner also records separate warm Rwest point/areal Python allocation
peaks via `tracemalloc`, outside the load/selection timing comparison. These
measure Python allocations, not process RSS or all native Arrow buffers;
retain separately measured process RSS if needed for target-host capacity.
The installed index and manifest must agree on profile/version and manifest digest.
