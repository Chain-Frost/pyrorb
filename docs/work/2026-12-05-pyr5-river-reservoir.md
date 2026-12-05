# PYR5 river and reservoir routing

This #351 and #115 candidate extends the reviewed #371 area-free routing
foundation. The native witnesses use independently authored GE 002
computational vectors, lumped kc 0.5, zero rainfall and losses, a 0.5 h
timestep and 48 increments. CMD 6.44 (12 March 2019), SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`,
completed each local wet run. The source fixture retains the report
hashes, raw clocks, ordered native discharge columns, elapsed first-peak
times and inclusive volume tokens.

- Two series storages use a linear formula and a free-weir rating, with
  a 4 km reach and a print between them. All seven sites match at every
  printed sample. Storage identities remain `storage_1` and `storage_2`
  with distinct code-16 taps at controls 3 and 6.
- Two natural reaches with m=0.8 match inlet and both downstream series.
  Reach coefficients use length directly for this area-free case.
- The branched case has two different prescribed hydrographs, one
  arriving one increment later. The first traverses a reach and the
  other a storage. The confluence sums the independent sequences before
  a further reach. All eight printed series match.
- A mixed vector exercises natural, unlined, lined and drowned reaches.
  Native relative delays were 4.000, 2.678, 1.054 and 0.000.
- A further wet run inserts a one-increment code-18 shift after that
  mixed vector. Its before/after taps and five physical prints match
  the reference backend. Compiled diagnostics for translation retain
  their existing explicit limit.

The reference backend matches 1,470 printed ordinates and the opt-in
Numba backend matches all 1,127 applicable printed ordinates. The focused
tests check storage and print identities, native clock and peak times,
native inclusive volumes and physical-grid volume differences. Storage
state is computed. The native reports do not expose sampled storage
state for continuous continuity acceptance.

The ordered traversal shares model, geometry, inlet binding and diagnostic
assembly. The compiled selection uses the existing Numba reach and
storage kernels on the same network and retains the existing optimized
ordinary source path. Multiple storages are reported in control order
under `fixed_storages`; the single-storage diagnostics keep their
existing `fixed_storage` shape.

Scope limits include wet first inlet into an area-free channel reach,
distributed and diversion flow controls in the area-free source vector,
combined storage with extended reaches or translation, and independent
engineering and native-adapter area-free support. The mixed combination
witnesses above establish only their individual execution profiles.
