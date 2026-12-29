# Calibration, replay and search performance

See the [workflow](../CALIBRATION_WORKFLOW.md) for current trial selection.

## Which parameters took effect?

In the CMD 6.44 single FIT check, candidate pairs 4/1 and 5/1 on stdin
left Kc at 3. Editing the PAR to Kc 4 changed 19 calculated values while
preserving 21 observations. Across the pair, 84 tokens matched. The two
peaks were 11.4543 and 9.0356 m³/s at elapsed 2 h.

Integrating the native printed ordinates gave 141,195.24 and 133,452.63 m³.
The reference backend gave 141,195.556 and 133,452.536 m³. The separate
observed-event check gave 147,600 m³ on the original series and 145,800 m³
after alignment. State the series and horizon when quoting a volume.

## Reusing a selected FIT

The two-station fixture transferred saved routing parameters to independent
TEST and DESIGN templates. FIT and TEST used two 7.1 gauges. DESIGN used a
7.2 dummy and a code 7 outlet. All ten series contained 21 samples.
Check labels, independent observations and effective settings before
comparing hydrographs. Transfer does not score or select a trial.

## What the timings show

For 10,000 trials the one-worker and four-worker runs took 9.538 and
4.157 s. Warm single-worker Numba took 10.955 s and four fresh workers
took 49.615 s with matching digests. In the nonlinear case, 16 trials took
17.593 s with the reference backend and 0.044 s after compilation.
The first single compiled trial took 11.136 s including startup. Report compilation and worker startup separately.
These measurements do not determine the fastest backend for a new project.
