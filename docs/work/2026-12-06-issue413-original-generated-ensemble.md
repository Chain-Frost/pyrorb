# Original saved areal ARR2016 ensemble

6 December 2026. [Saved-project issue #413](https://github.com/Chain-Frost/pyrorb/issues/413)
and [combined candidate #430](https://github.com/Chain-Frost/pyrorb/pull/430).

The legacy Data Hub reader accepts the unchanged files used by all 120
completed original native generated-mode runs. It retains the original
bytes and recognizes the annotated pre-burst terminators, paired missing
storm losses, climate adjustment annotations and the known nested climate
tables. Climate tables remain unprocessed metadata. Saved fixed losses and
the original Data Hub ARF coefficients supply the relevant event inputs.

Two original 754-record ensembles now run directly with their saved PAR
and original CATG, BoM IFD, Data Hub and areal temporal patterns. The saved
selectors bind one 50% AEP and the 12- to 96-hour IFD rows. The 30-hour row
has no temporal patterns and RORBwin omitted it. Seven durations and ten
source-ordered patterns per duration produce 70 events per PAR. Pattern
weights, rainfall depths, timesteps and 200-increment calculation horizons
match the captured RORBwin storms. The Python runs prepared rainfall from the
original resources without consuming the captured storms. All 140 events
and 56,280 discharge ordinates match native printed precision. Native
identities and individual comparisons remain in private evidence.

The source and isolated wheel produce identical complete hydrographs,
clocks, source identities and native comparisons. The 50 public CMD
discharge cases still pass. The Windows CPython 3.14.6 wheel SHA-256 is
`4333e995a2db1f6f042e05da6af05be92d97edd7a6c665804d898d88053d095c`.
Package code fingerprint
`db7138111a6be5d6120e7cf182f98ba25631fc42be1e850d60cf42e17e84cced`.

Two further original ensembles use their saved point-pattern file above
the published areal threshold. The saved duration range is 10 minutes to
24 hours. Short durations use the witnessed ARF extrapolation and the
native five-decimal timestep write precision. All 320 events and 128,640
discharge ordinates match native printed precision. The native reported peaks,
peak times and inclusive volumes agree. Four first maxima derived from
the rounded native discharge tables differ from the full-precision peak
indices while the reported native peak times agree. The physical-volume
interval check passes for all 640 hydrographs.
The source and isolated wheel match all individual outputs. All 50 public
CMD discharge cases still pass. The Windows CPython 3.14.6 wheel SHA-256 is
`763251ac684c25560a9436c0b39a9a66193a263f90a0a6e1a41b5f3a736b4e10`.
The package code fingerprint is
`028916ebb2becbb2b1939dc7656a6fa2bcd3fa60e1013d93ac039211f08fff1e`.

Four additional original ensembles bind the saved 20%, 0.2 EY, 10%, 5%,
2% and 1% columns, with the two longer probability selections also using
1 in 200 and 1 in 500. All 3,220 generated storms match the native
timestep, calculation horizon, pattern weights and depths. The original
inputs run directly in the source and the isolated wheel. Both produce the
same clocks, site identities and all 1,294,440 discharge ordinates. Every
ordinate agrees at native printed precision. All 6,440 physical volumes are
within the native discharge-rounding interval. One first maximum occurs at
a different index on a rounded native discharge plateau.

All 50 public CMD cases still agree at printed discharge precision in both
runtimes. The existing two zero-flow cases have incomplete scalar checks.
The CPython 3.14.6 Windows wheel SHA-256 is
`c933619bd170cc37e0ad6d721b720bc0718b8af5aaa3b7e54c063529b3f3ac57`.
The package code fingerprint is
`c6b5a627b909ae0490a4dbde1dd9596d76f2381560f5c7ecdd0f3f3fe9d6223b`.

Eight generated ensembles and eight supplied-storm projects qualify 16 of the
128 original projects completed in RORBwin. The generated ensembles cover
3,680 events and 1,479,360 printed discharge ordinates.

The saved ensemble command also exports the prepared events as canonical
DESIGN STMs using the existing file writer. Export requires a new output
directory and leaves the original resources intact. In both source and
the isolated wheel, all 3,680 exported files reread to the same timestep,
calculation horizon, pattern weights, source order and depths as the
captured RORBwin storms. The export does not execute a routing engine.
The full public CMD source and isolated-wheel results remain equivalent.
The export wheel SHA-256 is
`b71f47f999287d7ce9a4c25dc4f4394b99b7a1172a1f169c045c5997de4586c3`.
The package code fingerprint is
`a9b9ecbd1a86995bb3d9c34e6f18a56630353d7f7ef3fffbb489af35fba399e2`.

A further 38 fixed-loss projects use an eleven-subarea, 784-record PAR
layout. Their saved selection includes 0.5 EY, several single-probability
selections, and the 500 km² areal bin. The complete source export
matches all 25,890 captured storms. Multiplication of the point IFD
depth and ARF uses both values at single precision before the written
depth is rounded to 0.01 mm. This reproduces the observed 272.33 mm
boundary where decimal multiplication produces 272.34 mm.

At this checkpoint, 15 of the 38 additional projects have completed
the full native routing comparison in both source and the isolated
wheel. All 675,360 ordinates across 1,680 events agree at printed
precision, and the complete source and wheel results agree. The other
23 projects in this batch have validated rainfall inputs and routing
comparisons in progress. This brings the qualified total to 31 of 128.
The 50 public CMD discharge checks and the prior 48 complete scalar checks
pass from both source and the installed wheel. The existing two zero-flow
scalar checks remain incomplete.

The CPython 3.14.6 Windows wheel SHA-256 is
`c0ee48c8eb2852eaa384f24bec4944477640dd0ddce8715cbc8aa492e6ef5a7b`.
The package code fingerprint is
`9f9712bb4a50cdf600ffa297a0917765166d570e53660b35f7c16814dd1fa98a`.

## Filtered 24-hour spatial ensembles

Four 755-record projects now use their saved 100 km² temporal patterns,
storm area override and ordered spatial rainfall factors. The preparation
applies the six-, nine- and twelve-hour areal IFD limits to embedded
bursts, using the wet-interval mean for the filter. The source Data Hub
median pre-burst ratio and Inland pattern supply the 21 leading bins.
Dry prefixes with ordinary written percentages retain their zero bins
and clock. The active loss pair remains the saved fixed IL and CL.

All 250 generated storms match their native timestep, calculation horizon,
weights and spatial depths in the source and isolated-wheel exports.
The complete source and wheel routing results agree with one another
and match all 50,250 native printed discharge ordinates. All 250 peak
indices and physical-volume intervals agree. The public 50-case CMD
results are identical from source and wheel, including the two existing
incomplete zero-flow scalar checks.

The CPython 3.14.6 Windows wheel SHA-256 is
`f1320ec2ab62141c1bcd153fec0f9e88414c39ee7d9b36039a48d233b229770e`.
The package code fingerprint is
`8a31a261edd702f8439669902e114e66ce338a134edfbb191e47bfd1c18eb81a`.

Eighteen of the newer eleven-subarea projects have now completed both
routing comparisons. Together these bring the qualified total to 38 of
the 128 native-completed originals. All 25,890 eleven-subarea storms
also match from the installed export. The remaining routing comparisons
for that cohort continue. The 12-hour spatial relative-weight case and
the saved regional-loss selection are outside this increment.

## Spatial 12- and 24-hour ensemble with regional losses

The saved `1 1` control selects regional losses. The active saved pair
agrees with the original Data Hub storm-loss row and every retained
RORBwin run for this project. All 140 storms now export from the original
inputs in source and the wheel. Seven fully filtered 12-hour storms
have 24 recorded burst weights of 5.56 each. PyRORB writes those events
as relative weights with their original pre-burst bins and complete
denominator. This preserves the native gross rainfall representation
without broadening the validation of ordinary 100% DESIGN storms.

All 28,140 discharge ordinates, the 140 peak indices and the 140
physical-volume intervals agree with the retained native outputs.
Complete source and isolated-wheel results agree. The prior 250
spatial storms also match the latest source and wheel STM exports.
All 50 public CMD cases retain printed discharge agreement and the
two existing incomplete scalar checks.

The CPython 3.14.6 Windows wheel SHA-256 is
`6f9549858267037c3e84d5d7b60227919665f32f5fdb6be07eacd6cd9c1608c4`.
The package code fingerprint is
`b15d38b25d6f32427d4389bc38b42c260769cf724802b3158ba3be7726c93a90`.

With 26 of the 38 eleven-subarea comparisons now complete in both
runtimes, the verified total reaches 47 of the 128 native-completed
original projects. The remaining comparisons are in progress.

## Wrapped spatial ensembles with 400 calculation increments

Six 785-record originals now prepare and route 12- to 72-hour ensembles.
The reader resolves the two-row spatial vector without reordering the
CATG. One retained save supplies 11 factors for 19 computational subareas.
The remaining eight use unity, as shown by the native storm depths.
The runner uses the saved storm area, regional ARF coefficients and Inland
pre-burst row on the original temporal-pattern grid. The slope-zero filter
keeps the observed dry bins except for the previously witnessed full
12-hour replacement profile.

The source and isolated-wheel exports reproduce the clocks, weights and
source order for all 1,800 captured STMs. Four projects match every
written rainfall depth. Two projects retain a 0.01 mm difference in
one or three selected subareas at the 20% and 2% 36-hour probabilities.
Their other depths agree. Full routed comparisons are running. This
increment does not yet qualify those six full original projects.

All 50 public CMD case reports agree between source and the installed
wheel and retain native printed discharge agreement. The existing two
zero-flow scalar checks remain incomplete. The CPython 3.14.6 Windows
wheel SHA-256 is
`3ac247c3f7829264a2058be0252ddcf60b61c39434b9467412d6835cedbf04f4`.
Its package code fingerprint is
`59906d0b069446b717b0f3c0f2671b836595dd88ca05485f77b884a6afe8c708`.

At this checkpoint 33 of 38 earlier eleven-subarea cases complete
the source and installed routing comparison. With the supplied-storm,
earlier uniform and spatial cases, 54 of 128 native-completed original
projects are numerically qualified.

## Spatial ensembles with interstation routing

Sixteen original 818-record projects now regenerate their 24-hour storms
from the saved PAR and original rainfall resources. The parser preserves
all 26 spatial factors and binds the two populated routing and loss
pairs to the original dummy-gauge boundary. The trailing zero Kc is
inactive. The selected forcing keeps 21 pre-burst bins, the saved
standard-area choice, and the original order of subareas and prints.

All 320 generated storm files match the retained native rainfall values
from source and the isolated wheel. All 265,320 discharge ordinates at
1,320 native series match at printed precision, with matching first peak
indices and physical-volume rounding intervals. The ordinary print IDs
come from the CATG. Native special-storage inflow and outflow columns
are matched separately to the corresponding existing diagnostic flows.
The full source and wheel numerical reports agree.

The public 50-case CMD reports also agree from source and wheel.
The two existing zero-flow scalar comparisons remain incomplete.
The CPython 3.14.6 Windows wheel SHA-256 is
`e6cbe2b7a02701d504223e66464a4d47ad83d2a1bc2e70a8b5ebf818937cbcc3`.
The package code fingerprint is
`aa44c08b4e531a6122a57aaea7e8244a2e052b41b3ce3a681fa3eca52d7d8cbf`.

Earlier aggregate checkpoints counted one representative per original
byte object. The native inventory contains 128 locators representing
122 distinct saved objects. Six pairs share the original PAR hash,
resource binding and native evidence. Two earlier cohorts account for
three such pairs already verified. The current evidence covers
75 of 122 distinct projects and 78 of 128 original locators. Individual
locator and native-output dispositions remain in private evidence.
