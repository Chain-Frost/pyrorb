# Inspect a CATG network

Use the Python API to check an existing CATG before routing. The inspection reads the original file once, preserves its SHA-256 and runs no executable. PyRomb is optional.

```python
import json
from pathlib import Path

from pyrorb.catg_network import inspect_network

view = inspect_network(Path("catchment.catg"))
for note in view["diagnostics"]:
    print(note["severity"], note["line"], note["message"])
if view["status"] == "parsed":
    for operation in view["operations"]:
        print(operation["id"], operation["code"], operation["inputs"])
    print(json.dumps(view, indent=2, allow_nan=False))
```

## Interchange contract

The JSON object has schema `catg-network/1`. Pass it directly or via JSON to a compatible PyRomb renderer. IDs are stable within the original file. Source lines and record ordinals are one-based. Numerical plotting values use finite floats. Retain the source for exact values and precision.

| Collection | Meaning |
| --- | --- |
| `nodes` | Drawing IDs such as `N1`, inline labels, editor x/y, source and outlet flags, line |
| `reaches` | Drawing IDs such as `R1`, upstream and downstream node IDs, interior x/y pairs in drawing order, line, type, length in km and active slope in percent |
| `operations` | Ordered IDs such as `op1`, string control code, line, preceding operation IDs in `inputs`, stack depth after the step and operand references |
| `routing_reaches` | Computational reach IDs, type, length in km and slope in percent |
| `subareas` | Computed source order, area in km², impervious fraction and bound drawing node where available |
| `locations` | Print or gauge identity and CATG label. Station observations require the storm file |
| `storages` | Computational identity, kind, weir and pipe group counts, bound inlet and outlet nodes where available |

Reach types 1–4 denote natural, unlined, lined and drowned. Drawing type 0 denotes translation with inactive length and slope omitted as null. Type 5 denotes a graphical connector. Editor coordinates carry no inferred CRS. A headless catchment has no drawn nodes or links and can still supply an operation schematic.

Use `routing_id` to join a control to a computational reach and `reach_id` to join it to a drawing link. A null binding means unknown or inapplicable. Never match records by position, name or length. A translation has a signed increment count. Transfer controls retain direction, reuse, identifier, requested reach count and any explicitly bound `transfer_reach_ids`. The operation graph shows store and join dependencies, observation order and reuse of a saved transfer. It represents control execution order only.

## Limits

Check `status` and all diagnostics before use. A parsed model still needs independent execution and numerical checks. Unbound legacy drawings receive a warning and an additional warning if source or ordinary reach counts differ. Matching counts do not establish equivalence. Canonical parsing errors retain their original status and source lines when available. A partial view can include the computational trace if only drawing extraction failed. Do not treat an empty or incomplete view as a validated model.

The existing inspection dispatcher now retains the ordinary GE 6.45 dialect returned by the canonical reader. Older inspections could mislabel these drawings as GE 002. The native file, numerical engines and writer remain unchanged.
