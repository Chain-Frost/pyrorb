# ENG-04: engineering-v1 code-18 translation diagnostics

Component of #467 under #5, #91 and #350. Base (#470 integration):
`8052e937e7f5f873f58cd5e6387704511cc3250e` / tree `05f417845670d030d291c236bd32483d575db760`.

## Bounded software delivery

The selected independent engineering-v1 reference implementation now captures a
code-18 control's immutable pre-/post-translation flow samples. This is the
existing code-8 float64 fixed-horizon translation operation, not new arithmetic.
The two snapshots follow existing CMD diagnostic identity conventions:
`code18:<one-based-control-index>:translation_after_flow`, then
`code18:<one-based-control-index>:translation_before_flow`. They are not
physical print locations; no shift in reported physical time or print order,
native increment/time tokens, engine substitution, default/schema change, or
new numerical acceptance claim. Ordinary code-8 results still omit diagnostics.

The existing supported natural and typed-reach DESIGN paths are admitted.
Zero shift and no overlap remain software identity, including the historical
partial-clearing cases. Conservative-theta and opt-in compiled engineering
reach selection explicitly refuse translation. The existing guards for
fractional/observed gauging, channel I/O and unsupported storage relations
remain. For example, the original #396 mixed formula withdrawal/translation
case continues to refuse channel I/O; the retained storage-backward and
storage-extended-shift cases refuse unsupported non-tabular storage.
No broad mixed-control admission is implied.

## Secondary offline comparison

The immutable [#342](2026-12-04-issue342-hydrograph-translation.md) synthetic
control suite exercises ± shifts, partial/no overlap, multiple ordered shifts,
ordinary code-8 versus code-18 hydrograph identity, and complete CSV/JSON/text
diagnostic IDs. The previously qualified [#436](2026-12-09-issue436-mixed-translated-links.md)
wet typed-reach native case supplies a separate 345-ordinate comparison with
fresh public python-cmd reference computation as the secondary offline proxy.
All five IDs, the 0.25 h physical grid, and first peak indices agree; the
retained native table clock remains one interval ahead of the physical clock.
Native inclusive reporting volume is not substituted for physical integral.
No new native launch, first-party observation, scientific acceptance, or
new numerical tolerance is claimed.

Signed peak and physical trapezoidal volume differences are engineering minus
CMD proxy; max and RMS Q percentages use CMD proxy peak.

| Site | First peak index / h | Peak difference (m³/s; %) | Max Q abs. (m³/s; %) | RMS Q (m³/s; %) | Physical volume difference (m³; %) |
| --- | --- | --- | --- | --- | --- |
| print_1 | 6 / 1.50 | -0.00288532 / -0.0211444 | 0.01040277 / 0.0762345 | 0.00224270 / 0.0164351 | +26.47946 / +0.0662430 |
| print_2 | 4 / 1.00 | -0.00288532 / -0.0211444 | 0.01040277 / 0.0762345 | 0.00224270 / 0.0164351 | +26.47770 / +0.0662386 |
| print_3 | 4 / 1.00 | +0.00087633 / +0.0073115 | 0.01352942 / 0.1128805 | 0.00272196 / 0.0227103 | +30.32581 / +0.0758729 |
| code18:5:translation_after_flow | 4 / 1.00 | -0.00288532 / -0.0211444 | 0.01040277 / 0.0762345 | 0.00224270 / 0.0164351 | +26.47770 / +0.0662386 |
| code18:5:translation_before_flow | 6 / 1.50 | -0.00288532 / -0.0211444 | 0.01040277 / 0.0762345 | 0.00224270 / 0.0164351 | +26.47946 / +0.0662430 |

## Component verification

Linux CPython 3.12.16, Ruff 0.16.6, strict Pyright 1.1.414: changed Python
files lint/format pass and zero Pyright errors/warnings/information.
The nine-module focused suite (translation, GE mixed translation, CMD mixed
storage, single storm, integration, engine contract, engineering accuracy,
batch and compiled controls) passed 269 tests both from source and from the
isolated installed wheel. Both emitted one pre-existing pytest-plugin warning.

Development wheel SHA-256:
`db98090ae5fa720c07e64a1e816247bb72a5ac076929578d94857eab4cfdeb78`.
Source archive SHA-256:
`02fe9f19ed2d131457d99c5700e73bf2f16cb3924f89a9288f1c31abc0787edf`.
Installed import verified under `/tmp/pyrorb-eng04b-final-installed/pyrorb`
with Python isolated mode outside the checkout. Complete #436 case engineering
and CMD proxy outcome dictionaries, statuses, identities, all hydrographs,
diagnostics and deviation summaries are byte-identical source versus wheel
(canonical combined JSON SHA-256
`4dc0a290e390456f667ba23456ad6bdfc86ba69fa83ae9d548dfff4e64cf6d49`).

The final integration's full 50-case source/wheel qualification and programme
scientific/native acceptance remain separate. No original references changed.
Proposed single feature-matrix row 29a engineering cell: Y/Y/Y/U (bounded
engineering-v1 reference output; compiled/conservative refused; mixed
unimplemented storage/channel/gauging profiles remain refused). No changes
to the CMD or native-adapter cells are proposed.
