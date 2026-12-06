# Original saved areal ARR2016 ensemble

6 December 2026. [Saved-project issue #413](https://github.com/Chain-Frost/pyrorb/issues/413)
and [combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430).

The legacy Data Hub reader accepts the unchanged files used by all 120
completed original native generated-mode runs. It retains the original
bytes and recognizes the annotated pre-burst terminators, paired missing
storm losses, climate adjustment annotations and the known nested climate
tables. Climate tables remain unprocessed metadata. Saved fixed losses and
the original Data Hub ARF coefficients supply the relevant event inputs.

Two original 754-record ensembles now run directly with their saved PAR
and original CATG, BoM IFD, Data Hub and areal temporal patterns. The saved
selectors bind one 50% AEP and the 12- to 96-hour IFD rows. The 30-hour row
has no temporal patterns and RORBwin omitted it. Seven durations and ten
source-ordered patterns per duration produce 70 events per PAR. Pattern
weights, rainfall depths, timesteps and 200-increment calculation horizons
match the captured RORBwin storms. The Python runs prepared rainfall from the
original resources without consuming the captured storms. All 140 events
and 56,280 discharge ordinates match native printed precision. Native
identities and individual comparisons remain in private evidence.

The source and isolated wheel produce identical complete hydrographs,
clocks, source identities and native comparisons. The 50 public CMD
discharge cases still pass. The Windows CPython 3.14.6 wheel SHA-256 is
`4333e995a2db1f6f042e05da6af05be92d97edd7a6c665804d898d88053d095c`.
Package code fingerprint
`db7138111a6be5d6120e7cf182f98ba25631fc42be1e850d60cf42e17e84cced`.

Together with eight supplied-storm projects, this qualifies 10 of the 128
original projects that ran in RORBwin. The other generated profiles remain
open. The next short-duration profile uses a point temporal-pattern file
with an area above the published areal threshold. Other saved ensembles add
EY and rare AEP selectors. Each profile needs a comparison against its
original generated forcing and native output.
