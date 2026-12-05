# PYR5 compiled distributed channel controls

The compiled engine now uses its existing shared ordered traversal for
channel controls. Formula and table evaluations, source-identified
hydrograph reuse, reach-length allocation and the transfer limit reuse
the reference control operations. The reach and fixed-storage numerical
kernels still use Numba. Ordinary rainfall routing retains its fused plan.

Three original retained lateral controls cover formula outflow, table
outflow and identified reuse across two reaches. The original fixtures
bind 289 printed tokens across those three witnesses. The compiled and
reference outcomes retain the same storage and translation contracts.

The mixed witness group includes formula and table outflow below
fixed storage, a retained prescribed transfer across an unlined and
a lined reach below storage, explicit reach-type formula outflow
below storage, and formula outflow with a subsequent backward shift
in both natural and explicit reach-type networks.
An explicit-type discharge-table holdout has no storage. The mixed
group accounts for 816 native ordinates and the explicit table
holdout adds 85. Each applicable printed grid and scalar agrees
on both backends. The exact output identities, source model inputs,
and original report digests are in the maintained fixtures.
CMD 6.44 executable SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.

This admits channel records in GE 002 explicit reach-type grammar.
The supported explicit combinations are distributed prescribed,
formula and tabulated transfers. The mixed natural witness combines
storage, formula outflow and backward translation through the shared
traversal. The explicit-type
holdout applies a two-increment backward shift after formula transfer
across lined and unlined reaches, then routes through a lined reach
(1.2 km, 0.18 percent slope). It matches all 170 native ordinates in
both backends and their physical and reported time grids. At the final
outlet, maximum and RMS errors are 0.00004768 and 0.00002552 m3/s
(0.00110 and 0.00059 percent of the native peak). The peak and
trapezoidal volume differences are -0.00001283 m3/s and -0.1274 m3
(-0.00029 and -0.00037 percent), respectively. The first peak remains
at zero-based index 4. The original report SHA-256 is
`508da5b6449c71b1a99b1e45aa7302898715c175a215766c9c3f1e8e3cf1162f`.

The admission boundary for explicit types with distributed channel
controls and translation is fixed storage with one backward code-18
shift. Forward or repeated shifts in this explicit-type combination,
and distinct interstation-area combinations, remain outside the
witnessed scope.
Coordinator integration needs combined checks with the pending ISA
and formula-storage substep branches.
