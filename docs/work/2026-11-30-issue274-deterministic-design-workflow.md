# PY-G: practical deterministic design, TP identities and evidence boundary

Scope: #274, #241, #152; coordination #1. Base:
`cf4d8964fced221b6cdf277a983debe4928f16c2`. Candidate PR #281.
This is a workpack implementation record, not a passed CI or native qualification receipt.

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

## Acceptance still required

Ruff, strict Pyright, focused source and isolated-wheel tests including the
public recipe, independent review, and current-head CI. Record exact commit,
wheel hash, source/wheel output identity and any failures in #281. Do not
interpret a draft implementation or report-local observation as scientific
acceptance. No merge or publication authorised here.
