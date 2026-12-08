# Original supplied direct-depth FIT saved project

6 December 2026. [Saved-project issue #413](https://github.com/Chain-Frost/pyrorb/issues/413)
and [combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430).

The 758-record mode-2 PAR and its original six-subarea CATG and FIT STM
now import and reopen from unchanged bytes. The active parameter pair is
the first saved lumped Kc/exponent and IL/CL tuple. The native run echoes
those values and produces the calculated hydrograph with fixed losses.
The supplied rainfall ordinates retain their original depth units. The
terminal observation extends two increments beyond the calculation horizon.
The imported storm retains the full observed series and returns calculated
and observed discharge on the original calculation grid. The saved
Monte Carlo marker and alternate parameter records remain inactive.

The two 103-sample RORBwin 6.52 hydrographs matched the `python-cmd`
reference calculation at every printed discharge sample. Native clocks,
peak indices, printed peaks, peak times and inclusive reported volumes
agree. The physical trapezoidal volumes fall within the rounding bounds
of the native series. The largest absolute ordinate difference is below
0.005 m³/s. A diagnostic using the existing loss-balancing path produced
a different calculated hydrograph and confirms that that path is unsuitable
for this saved direct FIT configuration.

The candidate projects typed settings for **31/174** original saved PARs
and runs **8/174** original saved projects with complete inputs.
These are all eight supplied-storm projects that completed in the original
native campaign. Across the eight projects, 24 hydrographs and 1,438 printed
discharge ordinates agree with RORBwin. Another 23 locators have typed
settings and lack the referenced STM. The remaining 143 retain explicit
refusals. This accounts for the complete 174-locator inventory. The native
campaign includes 120 completed generated-mode locators. Saved ARR ensemble
and Monte Carlo execution remain open. Individual original dispositions,
source hashes and native output remain private.

The source and isolated installed wheel agree on all 174 original
dispositions and the complete outputs of all eight executions. The Windows
CPython 3.14.6 wheel SHA-256 is
`da6c5401b9a7dde3e26597ecc7fb7c8b6c16ca94a293f84b8d50e4a9dfcf62e3`.
The package code fingerprint is
`c37499ecfca1ea6f2b646ae627890c8086dfce19e4c5c40f9d0e29013402a761`.
