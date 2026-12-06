# #414 — original graphical gauging controls

Owner-requested continuation of #197 / #406, not reopening the completed bounded
#348/#349 numerical implementations. Stack on #406 `22c875d877da5d9f872f5a1ba020e7a4027936cc` while #408 is independently
qualified; do not require this new slice for the earlier integration.

## Original evidence

Private runtime receipt: [#103, pinned qualification](https://github.com/Chain-Frost/runoff-routing-investigations/blob/0de337854af5498546e8530f71eeb3c274c4eecf/evidence/issue197-intermediate-20261202/pyr6-b/qualification.json).
Four remaining original locators, three distinct byte objects, stop first at
code 7.1 or 7.2; none has a sampled attempt in the 394-event population.
Read the same three archived objects from the pinned bundle, checked selected
part Git blob/size and member ZIP CRC, and inspected anonymised original
control and graphical record shapes. Earlier PYR6-B verified all original SHA-256
identities; no original source was rewritten.

- One GE 6.52 opaque-reference original: implicit natural ordinary routing,
  terminal flag 71, terminal 7.1 with no following computational name.
- Two identical GE 6.45 F F locators: graphical 70/72/70 and ordered
  7/7.2/7, a +2 code-8 translation, branched traversal and six-point
  coordinate vectors.
- One GE 6.45 F F locator: three graphical 71 flags and three 7.1 controls,
  the same +2 translation and graphical reach shape. One 71 has no attached
  drawing label. A 71 marker is not an ordinary print or a fabricated observed
  hydrograph.

The [independent static binding receipt](https://github.com/Chain-Frost/runoff-routing-investigations/pull/103#issuecomment-7447771728) verifies selected archive part SHA-256 and Git identities, all three original object SHA-256 and ZIP CRC values, and complete source/reach/station/terminal closure for all four locators. Both mixed byte objects have one pending branch at the middle gauge. The middle gauge belongs to the running branch. The pending branch joins below it.

The graphical translation reach has marker 2 and is consumed by the existing
code 8 (operand 2), not an additional ordinary routed length. Its directed
start and end are bound without modifying the computational vector.
The observed and distributed mixed profiles have no retained sampled event;
their numerical combination is not established by the completed simple
gauging and translation witnesses.

## Implementation and boundary

Use the existing annotated graph binder for 71/72 marker-to-control identity;
7.2 requires the unchanged physical location record, while 7.1 retains the
graphical node identity and optional display text without assigning a
computational observation name. The supplied STM remains authoritative for
observed-flow identity. Permit only the characterised control populations.
The exact translation-only edge advances the graph walk, consumes no typed
routing reach, and retains its source span. Keep source order, bytes and schema.
The reference `python-cmd/cmd-6.44` path admits the characterised wet
supplied DESIGN ordinary/dummy/ordinary and supplied TEST three-actual-gauge
profiles with natural reaches, one +2 code-8 shift between the first two
sites, and one pending branch at the middle site. The compiled selection and
native bridge retain their respective existing restrictions. FIT for this
branched shape, other shift layouts, storage, transfers, Monte Carlo and
broader distributed forcing remain outside this qualification.

## Native discrimination

Two authored wet CMD 6.44 launches, one per case and no retries, distinguished
ordered-record membership from physical branch membership. The prelaunch
input and competing prediction SHA-256 was
`46a8fc083d14feeeaf14ad24dc0d1fff1bae66261a8efbc8f9705e40612c2f69`.
The executable SHA-256 was
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
The whole catchment dav printed as 8.69 km in both runs. CMD preserved the
parked hydrograph until code 4 and shifted the active hydrograph by two
increments without adding routing length. An ordinary print did not end a
parameter area. For observed TEST, the incremental loss target subtracts
the observations of the gauges whose branches actually reach the current
gauge. The middle gauge had no upstream observation and the outlet received
both. The 57,600, 147,600 and 277,200 m³ observations therefore gave net
targets of 57,600, 147,600 and 72,000 m³ respectively.

| Witness | Ordered local sources | Ordered local reaches | Local dav (km, printed) | kc / m | IL / CL (mm / mm/h, printed) |
| --- | --- | --- | --- | --- | --- |
| Dummy DESIGN | B,C / A,D | 3,4 / 1,2,5 | 3.58 / 7.93 | 2 / 0.8; 8 / 0.9 | 2 / 1; 12 / 4 |
| Observed TEST | A / B,C / D | 1 / 3,4 / 2,5 | 2.00 / 3.58 / 6.00 | 2 / 0.8; 8 / 0.9; 12 / 1 | 2 / 11.20; 12 / 24.88; 5 / 50.91 |

The reference engine matched all 63 DESIGN and 126 TEST ordinates, all nine
first peak indices and their elapsed times, the native one-based report
clocks, printed peak and inclusive-volume tokens, and all physical
trapezoidal volumes within the printed-grid interval. The three observed
series were exact. For calculated series, differences below are PyRORB minus
the printed CMD grid. Q max/RMS percentages use each CMD peak.

| Case and site | Q max / RMS (m³/s) | Q max / RMS (% of peak) | Peak delta (m³/s / %) | Physical volume delta (m³ / %) |
| --- | --- | --- | --- | --- |
| DESIGN upper | 0.00004591 / 0.00002530 | 0.0006314 / 0.0003480 | −0.00002509 / −0.0003451 | −0.05249 / −0.00008066 |
| DESIGN dummy | 0.00004944 / 0.00002522 | 0.00006895 / 0.00003518 | −0.00002241 / −0.00003126 | −0.06874 / −0.00001051 |
| DESIGN outlet | 0.00004711 / 0.00002764 | 0.00008344 / 0.00004895 | −0.00000883 / −0.00001563 | −0.12491 / −0.00001100 |
| TEST upper | 0.00004642 / 0.00002389 | 0.0006328 / 0.0003256 | −0.00000051 / −0.00000697 | +0.11109 / +0.00019593 |
| TEST middle | 0.00004985 / 0.00003256 | 0.0010637 / 0.0006947 | −0.00004918 / −0.0010494 | +0.03605 / +0.00003757 |
| TEST outlet | 0.00004917 / 0.00002891 | 0.0018113 / 0.0010651 | +0.00004917 / +0.0018113 | +0.27983 / +0.00038026 |

Native captures with full input and output grids are tracked with their
authored inputs. No private project bytes were used in these fixtures.
[Dummy DESIGN](../../tests/fixtures/rorb/cmd644-gauging/translated-branch-dummy/native.out)
| [Observed TEST](../../tests/fixtures/rorb/cmd644-gauging/translated-branch-observed/native.out)

Native report SHA-256 values are
`71f7d399e40cd6bf083788c3f171be37b84f4cc830f50cddaa0f84714fc1de12`
and `13835f5cd9b2aa3ab5c6062e11ba120047f6115a80a26f3fdaf3e4796a33383c`.
The #396/#397 witnesses remain separate. No RORBwin 6.52 numerical match
or original historical effective-input identity is established here.

## Original corpus and software qualification

Measured **33/47 CATG locators**, up from 29/47: M01, M20, M10 and M21
are the four additions representing three distinct objects. All 29 previous
typed models, original hashes and source maps matched #406. The adapted
private #197 runner verified original-byte recovery, typed round trips,
graph closure and equality of complete source and wheel ledgers for 47 CATG,
594 STM, 174 PAR and 394 attempts. The 531 STM admissions, all 174 PAR
refusals and every #406 attempt record matched, including the two projected
comparisons and the existing incomplete clock disposition.

All three unchanged CATG objects executed in source and in the isolated
wheel with authored wet inputs; the complete result grids matched exactly.
M10's neighbouring archived DESIGN STM has 26 depths and no observed
hydrograph. M10 has six sources and a terminal observed gauge. None of the
594 archived STMs admitted a compatible typed observed hydrograph and the
archive supplied no bound active PAR/STM for these locators. Original
observed-event equivalence remains open. The wet M10 execution used authored
forcing and the established terminal observation workflow.

Software source `6e0d29273e6a186c2bad4d16e59e14a8998ceae6`, tree
`d397b75d74d759292547f2c34192abeeb73008a6`. Windows 10 19045,
CPython 3.14.6, Numba 0.65.1. Ruff, strict Pyright, packaging and Twine
checks passed. The focused source and externally installed wheel suites
each passed 231 tests. The wheel's imported package path was verified
under the external target under Python isolation. Source and wheel each
verified all 254 files of the public CMD index. Wheel SHA-256
`171ec7be054f52679189d6d07c2a82e922e0379aa0fde415f3f0b26967678ea7`;
package code SHA-256
`04ebbe4f95b9a39148805438250708a61f15405daf77a9939d1f8482c68f88bd`.
The complete 50-case public CMD source and wheel reports were byte-identical
including discharge and clock grids, scalars and identities, with 19,550
matched printed ordinates, 48 full reporting passes and two existing
incomplete zero-flow peak times. Full report SHA-256
`79b06820f8f164068dc69843030ffdd122fbbd23b02fd5196cc60299b427d638`.

[Parser-only corrected-head quality](https://github.com/Chain-Frost/pyrorb/actions/runs/47598373453)
passed after the codec helper annotations were corrected.
The coordinator retains #408 and integration ownership. Keep #414 open
for independent review and authentic observed input recovery.
