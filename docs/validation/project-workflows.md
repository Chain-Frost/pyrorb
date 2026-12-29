# Project execution and exchange checks

## From a saved project to results

The [local MCP](../MCP.md) Windows CMD-profile example returned six ordinates with
a peak of 8.351851463317871 m³/s. Three batch cases ran with
`computed_unvalidated` status. Ten ARR cases were prepared and routed.
Preserve that distinction in a CLI or agent report. For deterministic
designs retain event identities and loss cases. For Monte Carlo reporting
retain the statistic and the actual representative event separately.

## Rainfall exchange

In the [TUFLOW export](../TUFLOW_RAINFALL_EXPORT.md) review all three
reports used half-hour steps starting at zero. Report precision matters.

| Source and series | Intervals | Sum of printed depths (mm) | Printed total (mm) |
| --- | ---: | ---: | ---: |
| CMD 6.44 gross A | 72 | 69 | 69 |
| CMD 6.44 catchment excess | 72 | 58.5 | 58.3 |
| RORBWin 6.45 gross Q, page 2 | 24 | 92 | 93 |
| RORBWin 6.52 gross A | 72 | 47 | 51 |

Check the last wet interval and interior dry intervals. Preserve rounded
increments and the reported total separately. Uniform reports can have
only a catchment column and a compact total such as `Tot.105.0`. Do not
infer polygon identities from that layout.

## Relocation

The [standard project](../STANDARD_RORB_PROJECT.md) checks included 100
focused passes, one Windows launcher skip and independent GDAL reopening
of five relocated synthetic GeoPackages. Reopening files establishes portability for
those inputs. Windows/UNC execution and native numerical agreement
require separate evidence.
