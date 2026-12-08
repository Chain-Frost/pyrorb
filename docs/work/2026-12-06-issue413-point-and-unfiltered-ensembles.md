# Original point-pattern overrides and unfiltered spatial ensembles

[#413](https://github.com/Chain-Frost/pyrorb/issues/413) · [Combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430)

Three original point-pattern ensembles use a saved storm area independent of CATG area. Eight unfiltered areal ensembles apply the saved per-duration spatial vectors and use the first active routing and loss pair. The input reader projects a repeated final IFD probability column only when this profile opts in and the duplicate cells agree exactly. The original IFD bytes and hash remain available.

The combined tree and an independently installed wheel each regenerated all 3,000 captured STM rainfall inputs across the 11 projects. The comparison covers event identity, timestep, calculation horizon, temporal weights, depth and ordered subarea binding. The checked source and wheel rainfall receipts have SHA-256 `d31012868a93c56e5613ea598f055ae4e37d3fe54f05bc7d02f9018ee029f210`.

Separate source and wheel routing checks on the two component implementations produced identical per-event hydrographs and clocks. The three point-pattern projects matched all 481,800 native printed discharge ordinates. Two of the eight areal projects matched every ordinate. Across the eight, 240,914 of 241,200 ordinates matched the native printed value, and all 1,200 first peak indices and physical-volume intervals agreed. The six with discharge differences remain open for exact numerical qualification. The individual records are private.

Windows Python 3.14.6 ran the focused parser and report checks, Ruff and strict Pyright. Full source and isolated-wheel CMD comparison reports for all 50 public cases had SHA-256 `d191b106b6e89a1dd44c9eb158a9b54e406f616812bf23c46eb583b166cccc6a`, with 48 complete scalar comparisons and two retained incomplete dry-event scalar comparisons. The installed wheel SHA-256 is `4862216e6ed7fde4ad1a061bf6e23bde5d013819e748b4503f89554de1b351a6` and the package-code fingerprint is `e9e876a067851ec83a8af3f488988410c03ad79da4b0b8fddeb347184da433f3`.
