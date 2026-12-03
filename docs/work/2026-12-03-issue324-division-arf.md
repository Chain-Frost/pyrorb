# Division-based Monte Carlo rainfall preparation (#324)

The owner selected the RORBwin 6.52 rainfall convention for the python-cmd workflow and the existing per-event engineering policy for python. The two choices have explicit plan identities. Use the [plan settings](../MONTE_CARLO.md#rainfall-preparation-by-engine) and the [native evidence](https://github.com/Chain-Frost/pyrorb/issues/228#issuecomment-7371186721).

Implementation is based on integration revision `2f3e446ca1211ab24fa650b4fb2437dc0927019c`. The first boundary in increasing normal nonexceedance coordinate corresponds to the greater AEP of the declared division. For the new policy the saved draw carries a gross depth interpolated between the two source-derived division endpoint depths. Multiplying the interpolated depth by the shared factor is algebraically equivalent to scaling both endpoints before interpolation. The calculations use PyRORB Decimal precision. Native float rounding, native division generation, sampling weights and annual flood-frequency qualification are outside this software result.

Windows 10, CPython 3.14.6. The test covers the 158 km², SW WA, 24-hour frequent boundary, the two native MC depth bins, and the 4 EY deterministic written depth. A separate synthetic saved-plan API test covers an interior IFD kink, distinct draw coordinates sharing one factor, engine selection, routing and rejection of a changed persisted boundary. The established per-event tests exercise both historical preparation paths.

The public 50-case CMD regression ran from source and an isolated wheel target outside the checkout. Full-index preflight verified all 254 files. Complete individual reports matched byte for byte, including 48 scalar passes and the two existing incomplete cases. Wheel SHA-256 `c76822e12ad9ca68a2ff3552a9106bf957739d52b995944a1cafd94416481d40`. Package fingerprint `d855b44548621e717ad4b5631bd46d39244064773b26ce296582e336d9cae4f5`. Five focused tests passed against that installed wheel. Next action is independent review with Assignment L on the integration branch.

## Shared CMD preparation

Under the owner's clarified precedence rule, both CMD engine selections use the same
preparation code where a native-specific convention is absent. Preparing the same saved
division-ARF plan for either engine produced byte-identical effective requests. The native executor now routes those saved draws through the existing generated-event CMD adapter.

The earlier shared-preparation wheel SHA-256 is `2cc79edc3b7803be3355f68706002dfe82185377111919666e679d91b9d17588`.
Its package fingerprint is `95bc97055b0bf50df438093a40ec4119caff3b3cbddb0cae57db4f8648c6342f`.

## Native routing of saved draws

On Windows 10 with Python 3.14.6, the authenticated RORB_CMD 6.44 executable routed three
saved division-ARF draws on the authored file-backed model using two workers. The rare,
interior and frequent draws produced native peaks of 7.8834, 2.6507 and 1.4219 m³/s.
Resume preserved the ledger digest and the frequent-draw replay reproduced its peak and
clock. All seven printed hydrograph ordinates and times also matched on replay. Regression coverage checks each written storm depth against its saved draw,
the package hash, configuration identity and reuse of completed samples. Extending the plan
from three to four draws preserved all three previous capture identities and routed one new draw.

The isolated wheel used for native run, resume, inspection, frequency and replay had SHA-256
`683cb2980537aed08e19f1b71fa750faa33e9ba4d36deb2ce9efd7b8e2bd7e2f` and package fingerprint
`a2585a1b76b9fe35ffe9894f7390da6c6c0b7a63de7809e644cbfd795a64dd5e`.

## In-memory Python Monte Carlo workflow

The `simulate` entry point shares plan generation, event materialisation, routing and weighted
frequency estimation with the persisted workflow. Direct execution from a plan specification
created no intermediate files for either Python engine. The complete per-site frequency
records matched the explicit saved workflow. With request retention selected, the background
writer produced the same request bytes. A regression test holds the writer until routing has
started and verifies that writer errors reach the caller.

The isolated Windows CPython 3.14.6 wheel SHA-256 was
`e38d4f37cb0a513ef3605d3b607a5df448329920b0909877f114cc323f750459`, package fingerprint
`4311ad840fed109152029c92ef952179f711c7155a592898f70f55ad2e725046`.

The equality checks compare each engine with its own persisted results. Across engines, the
first authored draw peaked at 4.4629335403 m³/s with the CMD-compatible Decimal preparation
and CMD routing, and 4.4629334047 m³/s with float64 engineering preparation and routing.
These values illustrate the distinction for one model and draw.

Windows source verification passed 2,698 tests with eight skips, Ruff and strict Pyright.
The installed wheel passed the three streaming controls. All 254 indexed files verified
and the full 50 individual source and wheel regression reports matched.
