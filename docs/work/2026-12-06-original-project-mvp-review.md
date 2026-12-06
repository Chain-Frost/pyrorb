# Original-project MVP integration review

This topic candidate brings the original CATG, STM, saved-PAR and engineering
engine work together for review against main `32f97b36962e9e739c6bbe3f1013079b7d8448da`.
The table records the original reviewed source heads and corresponding pull requests.

| Component | Original head |
| --- | --- |
| [Combined CATG work #426](https://github.com/Chain-Frost/pyrorb/pull/426) | `cc7885ea44bcedf56e37e48c8725715cb0ee5a35` |
| [Direct-depth STM and observed DESIGN #420](https://github.com/Chain-Frost/pyrorb/pull/420) | `b895006068c83621217104819f2cc581203f82d4` |
| [Spatial and combined pre-burst STM #417](https://github.com/Chain-Frost/pyrorb/pull/417) | `29e84a0deb55b469688cf703b195a14ebeaf2552` |
| [Engineering-v1 original CATGs #428](https://github.com/Chain-Frost/pyrorb/pull/428) | `bbca1a61e7b1e440aa3e42f0c0209355c7536be0` |
| [Structural RORBwin PAR records #429](https://github.com/Chain-Frost/pyrorb/pull/429) | `bd52a43ec39b88ef328b1652d837c75132f66556` |

The [owner's hold on main merges and releases](https://github.com/Chain-Frost/pyrorb/issues/1#issuecomment-7453670160)
applies pending saved-PAR compatibility. The 15 component pull requests
#406, #415–#426, #428 and #429 are marked merged by GitHub. The original
CATG stack and observed DESIGN changes landed on topic branches and joined
the PAR and STM work at `integration/original-project-intake`, whose final
component merge is `ba96f529665ce70cf76ce31ce2ccfd1744c47e0c`. At integration
snapshot `e057e44c321174ea906b44e53bfb9c7c4fd01746`, its package tree matched
the candidate package code. Seven merges were recorded on component topic
branches. GitHub retains those merge records on their pull requests. Datapack intake under #409
has separate ownership and acceptance evidence.

Native RORBwin 6.52 produced fresh references for 128 original PAR locators
(122 distinct byte objects). The separate source ledger retains 42 missing
supplied-storm references and four native refusals. At this integration snapshot, the direct saved-project admission count was
0/174. The [current candidate status](../STATUS.md) tracks the later #413 qualification. Replaying a separately captured
ensemble STM with parameters bound through saved and report evidence is an
event-level diagnostic. A complete saved-project validation also needs active
mode, dependencies and generated forcing to be preserved on import.

Fresh source and isolated-wheel comparisons against the public CMD 6.44
register produced identical individual results for all 50 cases. All 50 pass
the printed discharge check. Scalar reporting passed for 48 cases, with two
existing incomplete zero-flow cases retained. Full-index preflight verified
254 files. The wheel SHA-256 was
`fa6e3357d7e9e5d55779c51522b6f8d6fab6213596950d6c89e91584e9ff3575`.
The source and installed package fingerprint was
`0effdf1a7c60ee8cfba51060ffcbdb02c114616f50ee8c295b6231176f6e1be6`.
The local suite on Windows CPython 3.14.6 passed 3,169 tests with 22 skips.
Hosted Windows CPython 3.11 quality passed on the equivalent code and test
tree at `1451ac0684ca4d8c2b8e42dd4be5aaa438c8198a`.

The original CATG corpus admitted 46 of 47 locators from source and from the
isolated wheel, with identical results and source maps. All 29 baseline
typed models retained their original source, model and source-map digests.
The remaining pipe-only original retains the verified native refusal. The
11 retained CATG event groups checked on this candidate had identical
full source, installed-wheel and preceding CATG-candidate results.

The optional compiled `python-cmd` replay against RORBwin 6.52 matched 34,003
deterministic event hydrographs at native printed precision. Of the reports
with comparable discharge series, 96 differed. The largest absolute
ordinate difference was 0.013091 m³/s and the largest peak-normalised
ordinate difference was 0.002206%. Another 429 deterministic reports with
hydrographs reached profile, input, implementation or output-site blockers.
Separate native evidence includes 960 event reports without discharge
series, 89 ensemble summaries and 25 Monte Carlo summaries. The 25 Monte
Carlo template-event hydrographs also need effective draw inputs. Individual
original dispositions remain in private evidence. The optional compiled
receipt does not establish complete reference-backend or saved-project parity.
