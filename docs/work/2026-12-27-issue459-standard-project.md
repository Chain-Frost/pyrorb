# Standard RORB project inputs (#459)

The software candidate extends the maintained CMD V2 exporter against
`dc578da36c5c4eaa71a72010a0066f05202bb454`. It creates the standard
[project layout](../STANDARD_RORB_PROJECT.md) from pinned sources and
effective model members. Each run has one shared CATG. Identical DESIGN
STM inputs are shared by member PARs. A separate preparation function
stages one hash-verified PAR/CATG/STM triplet in exclusive operator
scratch, retaining relative references. No numerical engine runs during
export or preparation.

The synthetic project exercises two unadjusted baseline members, two
climate ensemble members and two climate conditional Monte Carlo event
replays. The selected draws share fixed rainfall and one STM. An original
sample receives an effective IL of zero after the declared preburst
deduction. Each event retains its rainfall cell, ARR identity and
effective loss/input hashes. Publication stages only the registered source
inputs and outputs no prior report or hydrograph. Source and prior-result
hashes and relocation are checked by the focused tests. The focused checks
also cover exact duration and loss arithmetic under low Decimal precision,
positive integer ordinals, preburst double-count rejection and consistent
TP aliases across loss cases. Combined preburst fixtures verify matching
actual gross burst depths with different preceding rainfall and reject
equal combined totals that would change the burst.

Linux/Python 3.12 focused checks passed 100 tests with one existing
Windows launcher skip. GDAL 3.10.3 independently reopened the five relocated
synthetic GeoPackages read-only. The check compared their hashes and
verified the EPSG:28350 CRS, valid features, subarea identity and point
association, 2 km² polygon area, 3 km reach length, matching endpoint
coordinates and outlet flag. The package exporter preserves admitted
GIS bytes. Adopting and validating real upstream GIS remains a caller
responsibility.

Native RORB CMD 6.44 interpretation, Windows/UNC execution and numerical
equivalence remain unverified. The native Monte Carlo saved PAR writer
for RORBwin is unavailable. The selected CMD event PARs preserve
conditional fixed-design replay inputs. An operator can execute those
files separately when native work resumes. Report schemas, numerical
engines and publication policy retain their established contracts.

[Issue #459](https://github.com/Chain-Frost/pyrorb/issues/459)
