# Original-project MVP integration review

This topic candidate brings the original CATG, STM, saved-PAR and engineering
engine work together for review against main `32f97b36962e9e739c6bbe3f1013079b7d8448da`.
The component heads are in its merge ancestry.

| Component | Original head |
| --- | --- |
| [Combined CATG work #426](https://github.com/Chain-Frost/pyrorb/pull/426) | `cc7885ea44bcedf56e37e48c8725715cb0ee5a35` |
| [Direct-depth STM and observed DESIGN #420](https://github.com/Chain-Frost/pyrorb/pull/420) | `b895006068c83621217104819f2cc581203f82d4` |
| [Spatial and combined pre-burst STM #417](https://github.com/Chain-Frost/pyrorb/pull/417) | `29e84a0deb55b469688cf703b195a14ebeaf2552` |
| [Engineering-v1 original CATGs #428](https://github.com/Chain-Frost/pyrorb/pull/428) | `bbca1a61e7b1e440aa3e42f0c0209355c7536be0` |
| [Structural RORBwin PAR records #429](https://github.com/Chain-Frost/pyrorb/pull/429) | `bd52a43ec39b88ef328b1652d837c75132f66556` |

The [owner's hold on main merges and releases](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7453670160)
applies pending saved-PAR compatibility. The component pull requests retain
their existing review positions. Datapack intake under #409 has separate
ownership and acceptance evidence.

Native RORBwin 6.52 produced fresh references for 128 original PAR locators
(122 distinct byte objects). The separate source ledger retains 42 missing
supplied-storm references and four native refusals. The direct saved-project
admission count remains 0/174 under #413. Replaying a separately captured
ensemble STM with parameters bound through saved and report evidence is an
event-level diagnostic. A complete saved-project validation also needs active
mode, dependencies and generated forcing to be preserved on import.
