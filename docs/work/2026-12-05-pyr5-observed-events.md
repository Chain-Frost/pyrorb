# PYR5 observed FIT and TEST

Follow-up to #357 under #348 and #117. CMD 6.44 accepts FIT and TEST STM
headers for a supplied natural-reach event with one terminal 7.1 gauge
and pervious IL/CL. With lumped routing, selected kc, m and initial
loss stay fixed while CMD derives continuing loss. The model retains
the mode and original full observation. The paired output covers only
the calculation clock; values outside the observation window are zero
on that clock. Only the calculated series represents a simulated site.

The compatible reference calculation balances the post-initial-loss
rainfall-excess volume against full observed inclusive runoff volume.
It solves the resulting piecewise linear continuing-loss relation
directly, preserving the existing loss preparation and routing. Native
rounded CL 25.83 mm/h in the original profile corresponds to an
effective value around 25.825. Using rounded CL for routing exceeded
native print precision. The original observed input volume is 147,600 m³;
the aligned calculation grid volume is 145,800 m³. The former matches
the derived native runoff amount. The holdout changes the observation
window and ordinates, IL, the CL seed and kc/m. Native reports CL 25.38 mm/h.

Both modes in both profiles match all 168 calculated and actual printed
ordinates, first-peak times, peak magnitudes, inclusive reported volumes
and centroid times. The reference path also exposes ordinate error and
lag statistics. The canonical reader preserves adjacent signed report
tokens and their character offsets. Published native text copies remove
only machine-local path prefixes. Original report digests follow.

- FIT: `eaf2c93651b071c84814c83fc5b6cb87ab44d72a948e3d458e28239a9590d19c`
- TEST: `f5f96cc4cd8489c9dac4e77d885ff2b2e6c5ea50996abb56a9cc410a9ef01a47`
- FIT holdout: `90e23ebd0eedafda9dbca242ead27bb0cbd0adc27b43728ddcdf775ecf89a393`
- TEST holdout: `818ac9604c035eb4fe4d11dda1a8dfee0b66938f67b6a725da0320b2e47c6de0`

All four runs used CMD 6.44 (12 March 2019), SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`.
Native interactive trial selection, multiple observed gauges, other loss
models and impervious profiles, structured multi-event calibration and
compiled observed routing remain open. No RORBwin-specific behavior is
inferred from these CMD runs.
