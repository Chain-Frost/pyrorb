# Regional Kc estimates and explicit adoption

Use these estimates as starting values for ungauged catchments. Check local applicability, observed events and sensitivity before adopting a parameter for design. A method selection explicitly declares the region for every row. PyRORB does not infer geography, calibrate the model or alter its exponent. Each routing row must already have **m = 0.8**. The numerical Kc is on the RORB hours and m³/s basis, with dimensions h·(m³/s)^(1−m) when the relative delay factor is dimensionless.

## Supported equations

| `KcMethod` | Where applicable | Equation | Source |
| --- | --- | --- | --- |
| `RORB_GENERAL` | General initial estimate | 2.2 × A^0.5 | RORB v6 Eq. 2-5, reproduced in [Melbourne Water 2019, Part E, Table 28](https://www.melbournewater.com.au/sites/default/files/2019-12/constructed_waterway_design_manual_2019-partE.pdf#page=6), row 3 |
| `YARRA_MARIBYRNONG` | Yarra and Maribyrnong areas | 1.19 × A^0.56 | Table 28, row 5 |
| `VICTORIA` | Victoria | 1.25 × dav | Table 28, row 4, Pearse et al. (2002) |
| `PILBARA` | Pilbara, WA | 0.59 × dav | Pearcey et al. (2014) mean as summarised in the [Ashburton Salt Project surface water assessment, 28 October 2022, p. 22](https://www.epa.wa.gov.au/sites/default/files/PER_documentation2/B.%20Surface%20Water%20Assessment%20and%20Modelling.pdf#page=23) |

A is the contributing model area in km². dav is the area-weighted flow distance in km to the outlet or local gauge. See also [Ladson's equation notes](https://tonyladson.wordpress.com/rorb/kc-prediction-equations/) for units, the m convention and limits on transferring Kc between scales. The Pilbara coefficient is an empirical mean with significant dispersion. None of these methods establishes that its geography or underlying calibration sample represents a given project.

## Estimate, inspect and save a new project

Run with an existing project and a new filename in the same directory. This example uses the general area method. The same imports work from a source checkout with `src` on the Python path and from the installed wheel.

```python
from dataclasses import asdict
from pathlib import Path

from pyrorb.project_json import load_project, save_project_as
from pyrorb.regional_kc import KcMethod, adopt_regional_kc, estimate_regional_kc

source = Path("project.json")
loaded = load_project(source)
candidate = estimate_regional_kc(loaded, method=KcMethod.RORB_GENERAL)
print(asdict(candidate))  # retain this record with the engineering decision
```

Only after reviewing the method, units, membership and proposed Kc values, run the following in the same session.

```python
edited = adopt_regional_kc(loaded, candidate)
destination = source.with_name("regional.json")
save_project_as(source, destination, effective_run=edited)
assert load_project(destination).run == edited
assert load_project(source) == loaded
```

Adoption recomputes the candidate and checks the SHA-256 of the canonical effective run. It changes Kc alone. The original PAR, CATG and STM bindings remain attached to imported projects. The new project stores the effective parameters. Retain the separate estimate record for provenance. An existing destination is refused.

## Analytical checks and implementation scope

The synthetic `cmd644-gauging` tests use separate working copies with m explicitly set to 0.8. In the whole case 3 and 7 km² contribute along 8 and 6 km paths. Area is 10 km² and dav is 6.6 km. The Victorian estimate is 8.25. In the two-ISA case the first 3 and 5 km² flow 5 and 3 km to the gauge, giving dav = 3.75 km. The downstream 7 km² flows 10 km locally. The Pilbara estimates are 2.2125 and 5.9. Counting upstream area again in the downstream row would give the wrong result.

Inventory for [#431](https://github.com/Chain-Frost/pyrorb/issues/431) at PyRORB `00ef1767` and [PyRomb #30](https://github.com/Chain-Frost/pyromb/pull/30) `bf5c4bae`:

- PyRomb owns GIS basin area, reach length and slope and the writer's interstation partitions. Its GIS routines are unnecessary for this calculation.
- PyRORB uses the canonical subarea values and `rorb_model.interstation_membership` to obtain local source groups in computational order. Area methods sum typed areas in binary64. Existing `project_batch` lumped overrides do not support separate ISA rows, so adoption uses `edit_run_model` and `save_project_as`.
- Distance methods reuse `prepare_cmd_model` whole or local means, including CMD storage rounding. They require a supported `python-cmd/cmd-6.44` project. The independent `single_storm` analysis and reach slope adjustments are unchanged. No slope, rainfall-class or inferred regional method is added.

[HARC's RORBwin 6.32 notes](https://harc.com.au/forums/topic/rorbwin-version-6-32/) establish interstation support, without specifying the menu's exact equations. These documented calculations have no claimed RORBwin menu equivalence. A future native check would record version, equation labels, coefficients, units, local memberships and displayed precision against the frozen analytical cases.
