# PY-G: practical deterministic design, TP identities and evidence boundary

Scope: #274, #241, #152; coordination #1. Base:
`cf4d8964fced221b6cdf277a983debe4928f16c2`. Candidate PR #281.
This record covers the bounded implementation and its software verification.

## Design decisions

- TP labels follow selected source order. Original ARR EventID, order, cell,
  region, band, area, input hashes and internal event ID remain independently
  traceable. No renumbering by discharge rank or MC draw order. MC label
  derivation is presentation-only over the frozen plan/bin membership.
- Explicit common elapsed horizon extends the minimum declared dry tail only.
  No resampling, automatic truncation, kernel change or new project format.
- Require every requested duration to have a complete comparable ten-member
  ensemble on the same site/physical clock. Median = average of ordered
  middle peaks, not a hydrograph. The largest positive eligible duration median
  is the engineering statistic. Preserve both middle member populations;
  an explicit lower/upper choice adopts only an unambiguous real event.
  Ties, all-zero medians and incomplete populations do not invent an adoption.
- The public synthetic recipe reuses the existing design batch, report and
  TUFLOW gross-rainfall exporter. No independent event runner or report parser.
  The recipe output index is an export manifest, not a persisted project schema.

## Native selection assessment (#152)

Retained public data: ryan-tools-test-data, pinned
`af0d24b7640c6a40ed4384b8f04710a91b0e3a26`.
Existing canonical reader tests already cover 490 6.45 batch associations and
640 6.52 associations across the 12h, 24h and 48h examples.
The 6.45 alternative is not the unlocated 420-event population. The retained
README records missing CATG and executable build hash, blank site description,
path-only sanitisation and the +0.5 hour ordinary-report/CSV clock discrepancy.

Source inspection of the 6.52 12-hour batch finds eight reported references
consistent with the upper-middle printed-peak member, including run 1:
TP1 = 55.3175, TP5 = 57.6887 m3/s; interpolated median = 56.5031 m3/s;
reported reference TP5. A first-above-median rule gives the same candidate
for distinct centre peaks; rounding and exact tie behaviour are unresolved.
A canonical-reader regression checks this report-local observation.
The 6.45 first ten-member zero-flow population has tied peaks; one printed
reference cannot identify a general tie/missing-member policy.
No new native run was made; these controls do not prove source EventID-to-native
ordinal, physical site or complete effective-input associations. No authenticated
cross-duration native critical-duration selection rule is established. Native
selection remains unverified independently of the engineering recipe.

## ARR2026 integration plan (#63)

The existing versioned readers already admit explicit 2026v1 RecIFD source
tables, baselines and hashes. See the existing ARR S6 ARF method assessment
and #193: the Data Hub version does not establish new Book 2 ARF equations.
The current BoM-only preparation adapter rejects ARR2026 rather than inferring
a legacy scenario. The previous optional PyTUFLOW source comparison concerns
legacy exports, not an admitted ARR2026 runtime interchange.

Bounded next increment (separate issue/PR after source evidence admission):

1. Admit one rights-cleared 2026v1 source population (or synthetic shape
   fixture with explicitly unverified physical validity). Record source
   version, current/historical/native baseline, probability and duration axes,
   centroid/outlet, raw/effective values, dataset hashes and unprocessed layers.
2. Specify the exact selected rainfall product and its existing climate
   treatment; reject ambiguous probability or depth units and prevent double
   climate uplift. Admit ARF applicability and an explicit once-only adapter
   to the existing calculation, not a second ARF implementation.
3. Admit the region, frequency and area applicability of the 2026 pattern
   population and the versioned loss/preburst layers. Reuse canonical pattern
   objects and source-order labels. No implicit ARR2019 binning, legacy
   preburst percentile/ratio/depth assumption, point fallback or hidden
   interpolation. Reject unsupported/missing cells with their denominators.
4. Reuse the existing event preparation, deterministic execution, reporting
   and gross rainfall export contracts. Add one matched synthetic and, if
   authorised, original-source verification path. Check source and isolated
   wheel identity. Keep optional PyTUFLOW comparisons pinned and explicitly
   tested, not a mandatory GIS/PyTUFLOW dependency.

Defer climate scenario ensembles, alternative spatial rainfall recipes,
native tie/missing-member/critical-duration qualification without distinguishing
evidence, and any change to frozen Monte Carlo records. No expanded native campaign.

## Candidate validation on 1 December 2026

Draft [PR #281](https://github.com/Chain-Frost/pyrorb/pull/281) was reconciled
with main `b9c9b57dfe15d756b5411f03d6a698157601136b`. The tested software
commit is `58472491a9fdcbef5e172401e600dfbe7b65de29` (tree
`b083258bd271137a5f741550f60e46c581063d28`). The local test and review
commit `d597aeb3634447b7c6a3a63d79c9f26b80a6b238` has the same full tree.
The earlier
`56f36e0c3c72ecb1a585b85e020321b897e7f29c` candidate passed
[Windows quality](https://github.com/Chain-Frost/pyrorb/actions/runs/46434822158).
See the PR for the current documentation head and hosted result.

- Windows 10 x64, CPython 3.11.16. Ruff 0.16.6 lint/format and strict Pyright
  passed. The five selected modules passed **127/127** from source and
  **127/127** from the isolated wheel. Both runs used the pinned public
  fixture checkout and had zero skips.
- The full local source suite passed **2,078 tests** with 11 skips for
  unavailable optional Numba, Windows symlink permissions and POSIX-only
  controls.
- `pyrorb-0.0.0.dev0-py3-none-any.whl` SHA-256
  `1c4bb4f9ac0aa0838391be2c06ba41e94134a2aaba65987169742229d0100ed9`.
  Both recipes ran outside the checkout with Python `-I -S`, an explicit
  source or installed target, and assertions on `pyrorb.__file__`.
  The installed package was under the external target's
  `final-installed/pyrorb/__init__.py`. The wheel's package bytes were
  verified against that import. Source and wheel shared package-code SHA-256
  `724d090099a198deb74a5c89c81b1f8a54df91ac4a3a8d193b7386e4a2a04c55`.
- Each recipe routed 20 events on a common 300-minute horizon with full
  project IL 3 mm and CL 2 mm/h. Source and wheel matched exactly across all
  160 effective rainfall increments, 440 routing ordinates and their clocks,
  peaks, original and presentation TP identities, loss inputs, selected
  references, both bracketing hydrographs per recipe and gross rainfall CSVs.
  All 37 artifacts matched after checking 22 absolute source-locator fields
  against their corresponding run directories. Only those paths differed.
- Both recipes selected 60 minutes. Complete storm bracketed the
  4.588287830352783 m³/s median with TP06/TP07. No-preburst bracketed
  3.231943964958191 m³/s with TP08/TP09. The explicitly requested upper
  members were adopted. An independent caller-side optional plot check
  matched the legends to the CSV headers, filenames and index.
- The maintained CMD probe's full 50-case source and wheel reports were
  byte-identical (SHA-256
  `66540ccb1f4c90f785127a99ab0aa321ca563372d35da8e6d39893ec89c7949d`).
  All 19,550 printed ordinates passed, with 48 scalar passes and two
  undefined zero-flow peak-time incompletes. Full index preflight verified
  all 254 files. Cached originals were read without a native executable.
- Independent agent review passed the bounded software commit after a fix
  for duplicate/mismatched persisted source membership. The reviewer reran
  all five modules and checked actual bracket identities, ties, zero medians,
  incomplete or incompatible populations, and repeated/reordered MC draws.
  The adoption text shows both TP and event ID. The review is recorded in
  the PR as technical evidence.

[PY-H coordination](https://github.com/Chain-Frost/pyrorb/issues/273#issuecomment-7292128836)
records the shared preparation and work-index integration points. The MC
plan API supplies source-order aliases for individual draws. End-to-end MC
representative hydrograph, report and legend integration remains open under
#274. Native selection remains open under #152 with the evidence gaps above.
The next action is PY-A review and integration coordination for the draft.

## 22 December 2026 engineering selection extension

The candidate extends the deterministic [summary API and CLI](../ARR_DETERMINISTIC_RESULTS.md#explicit-engineering-design-selection-241274)
on base `58014c71fe483dce8f8e2b4318b2a171abcbbd7c`. It allows independent
choices for the peak statistic, observed representative and critical-duration
ranking. The synthetic reference test reverses the critical duration when
ranking switches from median to representative peak, while retaining every
member tied at the representative peak. Native evidence and the #152 native
selection disposition remain as recorded above.

Focused source and isolated-wheel tests each passed 160 cases on Linux x64,
CPython 3.12.16. The synthetic recipe using the mean, `at_or_above` and
representative ranking produced 19 matching artifacts after accounting for
the 12 source paths relative to the distinct run directories. It selected
60 minutes and TP07. The 50-case public CMD probe produced byte-identical
source and installed reports (50 printed-discharge passes, 48 reporting-scalar
passes and two undefined zero-flow times) with SHA-256
`2e9bfbf31e033472d856b10af1d6f5882006b7939d50cc0d0c9a67f8b81e8746`
and full index preflight verified 254 files. The wheel SHA-256 was
`63b74b10ccd85adfcbc7b59996b7ea1caa311547f1c4959f4d044600f53d33e8`
and package-code SHA-256 was
`6c96c815cdb83192724b5274b6925a4e6547808038d948380f61540e0f4af0ef`.
See [PR #460](https://github.com/Chain-Frost/pyrorb/pull/460) for the tested revisions.
The reporting guide now includes a four-duration worked example and a single-pass
comparison of all four statistics from persisted results.
