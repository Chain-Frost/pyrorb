# Original filtered spatial point-pattern ensembles

[#413](https://github.com/Chain-Frost/pyrorb/issues/413) · [Combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430)

Two original 785-record ensembles use a saved point-pattern storm area and ordered spatial depths. The saved 6-, 9- and 12-hour selectors use the original point-pattern bands and embedded-burst filter on their effective time grids. When the median Data Hub table leaves out the nine-hour row, existing native storms show the six-hour preburst depth carried forward in millimetres and distributed on the nine-hour prefix grid. A synthetic CLI regression exercises this behavior.

Source and the isolated installed wheel regenerated all 360 captured storms with matching identities, time grids, horizons, temporal vectors and ordered subarea depths. Both executed all events with `python-cmd`. They matched all 72,360 native printed discharge ordinates, all 360 first peak indices and all 360 physical-volume intervals. The two complete source and installed-wheel comparison records have SHA-256 `553993970df3a32f734a51c6975abb59a5eeef73ecf3e1eb90510ebcff2cb895` and `c2a1dad43a0ec94de929d78899277b378a42892ec4641e4a7cf4cede6b77b51e`. Individual original dispositions remain private.

Windows Python 3.14.6 passed Ruff, strict Pyright and the focused filtered and wrapped-profile regressions. Source and isolated-wheel public CMD comparison reports matched across all 50 cases with SHA-256 `cb622ed5652a1309d9a563f1256a02f82daf2166755f247ecdf4891fd1cfd3ff`. Two dry-event scalar comparisons remain incomplete. The installed wheel SHA-256 is `9245974dbe8c61286cb92dcc044a2727e453c6bce53a8f797e4b9d60e8b134b1`, package-code fingerprint `f377367b762aeaa69138ff3283eb153b07fba9609bc9c89e2112bcec154ab7af`.
