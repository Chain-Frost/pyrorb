# Original combined pre-burst STM import (#410)

The [follow-up qualification](#follow-up-qualification) admits all 36 targeted STMs.
The first-pass measurements below remain specific to their recorded revision.

Base `4d8967736eb2d05e6121ed679ab0617f4796ab12`. Published implementation
`a52fe8680f9a9f2b755c18238a72b125b3420cae` has the same tested source and test tree as local revision
`2b3c997d47bb01338e00bbec1c5d0b6feb18899e`. The tested package subtree is
`711e3a1a9cd753c47bff07b4b0d7e36e479ab26d`. This work covers realised rainfall in supplied DESIGN STM files.
Automatic pattern selection, rainfall generation, Monte Carlo and saved RORBwin PAR qualification retain
their own acceptance scopes. [#410](https://github.com/Chain-Frost/pyrorb/issues/410) ·
[#197](https://github.com/Chain-Frost/pyrorb/issues/197) · [#8](https://github.com/Chain-Frost/pyrorb/issues/8) ·
[#273](https://github.com/Chain-Frost/pyrorb/issues/273) · [#323](https://github.com/Chain-Frost/pyrorb/issues/323).

## Original records and first failures

Replayed the ordinary DESIGN reader over all 594 original locators, joining the
[PYR6-B receipt](https://github.com/Chain-Frost/runoff-routing-investigations/pull/103)
to the authenticated archive manifest and checking original size, SHA-256 and ZIP CRC. The archive SHA-256 is
`f6e17526f3c0d2847eea22ce44dba111430d44a6a72732f5937fa2c1eaefd558`. The target is 36 distinct byte objects.
IDs 01–36 below follow the stored storm-ledger order after filtering on the baseline combined timing or uniform-depth
refusal. The private workspace receipt retains the full locators, original hashes, parsed values and first errors.

All 36 pass the baseline annotation presence and duration/grid checks and have a positive prefix **length**.
The actual first blocker in the old combined guard is non-uniform depth in every case. The rainfall starts
at increment 0 in all 36. The declared duration places the boundary immediately before the final 24 bins.

| Timestep (h) | Prefix + burst bins | Calculation increments | Original IDs |
| --- | --- | --- | --- |
| 1 | 21 + 24 | 200 | 01–12, 20–23 |
| 1 | 21 + 24 | 400 | 25, 30, 32, 34, 36 |
| 0.5 | 48 + 24 | 200 | 13–17 |
| 0.5 | 48 + 24 | 400 | 18–19, 24, 26, 29, 31, 33, 35 |
| 0.25 | 16 + 24 | 200 | 27–28 |

The reader uses the observed `Non-uniform` layout and the uniquely annotated areally weighted average
immediately above its depth record to cross-check the burst and pre-burst depths. The annotation must lie
within the written spatial depth range and pass the existing 0.01 mm reconciliation. The burst-weight
tolerance stays at 0.05 percentage points. The project uses the original ordered depth vector and the original
weight tokens, and the existing calculation allocates each area's total depth using the complete-event
weight sum. The annotation supplies corroborating evidence only. No inferred split, input rescaling,
rainfall regeneration, filter rerun or ARF application. The edited spatial STM writer remains out of scope.

| Candidate first outcome | Locators | Original IDs |
| --- | ---: | --- |
| STM admitted and file-backed project reopened with a bound original CATG and authored CMD PAR | 4 | 14–15, 27, 35 |
| STM admitted, project first stops at the original GE 6.52 background flags on this base | 8 | 01–03, 05, 07–08, 10, 12 |
| Depth annotations fail the existing reconciliation for the written split and weights | 23 | 04, 06, 09, 11, 13, 16–17, 19–26, 28–34, 36 |
| Written prefix has zero weight and zero annotated depth, and the 24-bin suffix totals 133.44% | 1 | 18 |

The 23 annotation refusals retain their original precision and weights. No alternative split or rounding
policy was used to admit them. The four reopened projects preserve ordered CATG areas and STM depths.
Independent recomputation from those areas and depths rounds to the recorded spatial mean in all four cases.
The eight background failures describe this PR's base and may change under separate CATG work.

STM admission rises from **531/594 to 543/594**. The 531 previously admitted models and source maps and the
27 other failures agree with the base individually. All 543 admitted STMs passed exact byte recovery and
typed JSON round trips. The four file-backed projects additionally passed staged STM byte recovery.
Complete source and installed-wheel records for all 594 locators are byte-identical, including each
model, source map, original identity and first failure.

## Wet numerical evidence

No historical matching replay was admitted. The 394-attempt ledger has no exact target STM hash and
the retained 430 OUT and 174 PAR files have no exact or drive-alias reference to the target locators.
The four reopened originals use two GE 6.45 F F and two GE 6.52 CATGs, which the native CMD adapter
refuses. The authored PARs used for project reopening establish software binding only.

One authored two-area witness ran once in pinned CMD 6.44 and was replayed by `python-cmd` from source
and installed wheel. The reference manifest pins the CATG, STM, executable, report, settings and
sole terminal print to Hyd001. The report confirms kc 0.50, m 1, IL 1 mm, CL 2 mm/h, the half-hour
grid and all 12 increments. Its written gross bins are `[2, 0, 4, 6]` and `[4, 0, 8, 12]` mm, and
written excess bins are `[0, 0, 3, 5]` and `[2, 0, 7, 11]` mm. The raw CMD table clock runs
from 0.50 to 6.50 h for increments 1–13. The bound physical grid is 0–6 h and the native
summary reports a 2.00 h peak. Every Q sample matches within its printed precision.

| Metric | Result |
| --- | ---: |
| Printed Q agreement | 13/13 |
| Maximum Q error (m³/s / % CMD peak) | 0.00004445 / 0.00033861% |
| RMS Q error (m³/s / % CMD peak) | 0.00002050 / 0.00015617% |
| Signed peak difference (m³/s / %) | −0.00002699 / −0.00020557% |
| First peak index / elapsed time difference | 0 / 0 h |
| Signed physical trapezoidal volume difference (m³ / %) | −0.25021 / −0.00036800% |

The native inclusive reported volume token is `6.80E+04` m³, consistent with the separate candidate
inclusive estimate of 67,995.31 m³ at that printed precision. The retained report SHA-256 is
`6d9c86a648a593d10eb5738a0087709bdcb481776ce29784f155c2e3db02e49a`.
Source and wheel wet replies are identical. This is a controlled authored CMD observation.
Historical effective settings, native RORBwin equivalence and broader numerical acceptance remain open.

## Software verification

Windows 10 build 19045, CPython 3.14.6. The wheel was installed outside the checkout, imported under
`-I`, and verified against the package source bytes. Wheel SHA-256
`c8db28ff39e11bc8ce619ba4617145a34a9334a8985d08010683445a797a712a`.
Package-code fingerprint v1 `71d8a7b1d72026c486ea6846897e802c79239fb21355057f2fdcf56c9a9542f5`.
The equal individual original-corpus receipts have SHA-256
`946bc72b2d3c318ef8955f963ecb93eb0671532a899b5f7c83abed6d4c43381a`.
Full public-index preflight verified all 254 files.
The maintained public CMD probe passed 50/50 cases and all 19,550 Q ordinates, with 48 reporting
scalar passes and two undefined all-zero peak times. Complete source and wheel case results, scalar
and source identities, Q and clock arrays agree. Receipt SHA-256
`c7aba39252095580c1dc24d49ff7a538392851395c4faf71dd33229cd69c9020`.

Next action is independent PR review. Further work on the 24 STM refusals needs evidence for
the realised filter/rounding and effective rainfall semantics. Original wet replay needs an
independently bound reference for the unchanged inputs.

## Follow-up qualification

Source `1214ca22e0ede7c59ffb412ef38754b7d0e18dcc` on the same main base. The
**36/36 target STMs now import**, taking the ordinary DESIGN reader from **531/594 to 567/594**.
The prior 543 admitted models and source maps agree individually, as do all 27 non-target
refusals. All 567 admitted STMs recover their original bytes and round-trip through typed JSON.

The 23 depth-annotation failures are compatible with half a last-place unit on each
two-decimal source token (`0.005` percentage points per weight and `0.005 mm` per depth).
The check uses exact rational bounds. The burst-weight intervals must include a 100% sum.
The prefix-weight bounds, interpreted as percentages of burst depth, must admit a single
positive burst depth and pre-burst depth that satisfy both depth annotations and their
sum under the spatial mean's bound. The nearest-rounding hypothesis tests consistency of
the displayed values. The reader retains the existing written-weight guard and uses every
original token and depth in its original order for routing. The tightly bounded spatial
check changes source admission only.

Case 18 has 48 declared dry half-hour bins followed by 24 written `5.56` weights,
a zero pre-burst depth, a filtered pattern annotation and matching areally reduced burst
and total depth comments. The independent CMD 6.44 observation below confirms the full
supplied spatial depths are allocated over the 24 wet bins. The source check admits only
this evidenced filtered dry layout. The typed project and both Python engines retain the
48-bin boundary, written **133.44%** sum and 400-increment horizon. Automatic generation,
filtering and Monte Carlo retain their existing scope.

### Projects from the original files

| Composition or check | Target disposition |
| --- | --- |
| Refreshed main plus #410 | 21 reopen using original CATG/STM and an authored CMD PAR (14–15, 18–36). Thirteen reach the CATG background flag (01–13) and two the terminal print-selection guard (16–17). |
| Local composition with [#408](https://github.com/Chain-Frost/pyrorb/pull/408) at `a1511e9afda619ee239afe3161ea8ca02d1518b3) | 22 reopen. Case 13 also runs wet in the local composition. Cases 01–12 reach the graphical storage guard. Cases 16–17 retain the terminal print-selection refusal. |
| Local composition with [#419](https://github.com/Chain-Frost/pyrorb/pull/419) at `f4bc321cf57d456c60da1c404242bc6e4e5776f6) | Cases 01–12 reach the more precise below-table initial elevation refusal. Cases 16–17 still stop at terminal print selection, including with [#415](https://github.com/Chain-Frost/pyrorb/pull/415) checked separately. |

Under explicitly authored kc 10, m 0.8, IL 0.5 mm and CL 1 mm/h, all 21 base projects run wet
through `python-cmd`. Source and wheel results agree, including 6,821 discharge ordinates
and full clocks. This supplemental run used `b2b72274f7c8771a1a7ae59425f09e43b5dd9d2f`;
the next code revision restores refusal messages only. Individual execution receipt SHA-256
`0528fd05023f571eba0f10408e860298d2730290a1a74eb9fe826bb6520fe475`.
Historical effective settings and native equivalence for these originals remain unqualified.
The CATG compositions were local, source-only cross-checks of pending branches.

### Additional wet controls

Two authored spatial controls bind the same two ordered areas and physical terminal print
as the first-pass control, a half-hour grid, full declared horizon, and the exact staged
STM/CATG, executable, report and settings. The rounded control has a low positive prefix
whose reported depth lands beyond the first-pass point guard. The dry-prefix control
uses the original 48/24 shape and written 133.44% sum. CMD echoes that sum at report precision
and reports the full 12 and 24 mm area totals. Both keep the native table's one-based clock
and the projected zero-based physical clock separately.

The initial kc 0.5 controls ran in native CMD and hit PyRORB's finite-normal binary32 limit
in the long tails. Those outcomes are retained. A separate slower-decay control used kc 3
with the same m 1, IL 1 mm, CL 0.5 mm/h, rainfall and declared horizon. The selected
compatible backend matches all native printed Q and first-peak indices in both slower controls.

| Control | Q agreement | Max Q error (m³/s / % CMD peak) | Signed peak difference (m³/s / %) | Signed physical volume difference (m³ / %) |
| --- | ---: | ---: | ---: | ---: |
| Rounded annotation | 201/201 | 0.00004983 / 0.00085984% | −0.00001825 / −0.00031489% | −0.12281 / −0.00015745% |
| Filtered dry prefix | 401/401 | 0.00004983 / 0.00367540% | +0.00000516 / +0.00038048% | −0.97913 / −0.00171024% |

The two slower-control native report SHA-256s are
`05e097df523b42697ad33c1322d26748f30992155d43f1799c935c7a08abd1a1` and
`6a96c8599f1082791890093d4362f4722493dc224802d19b42103e474fe1d698`.
Equal source and wheel comparison receipt SHA-256
`ab136b7ecd83aaa435479ce7133cf7baac7133d7f1a7643501d9db5ed06225e9`.

### Follow-up software verification

Windows 10 build 19045 and CPython 3.14.6. The externally installed wheel was imported under
`-I` and checked against the source bytes. Wheel SHA-256
`4de6847b3a413997b9734f235961630e033eace4bfa1f889a3084e5c64005d3d`.
Package-code fingerprint v1 `f793631ae0cdc6c4eda412b85a94b53628360370c311503f764dde8f9e91113b`.
The equal full 594-locator ledgers have SHA-256
`d91dc33effac8206edaa605a52a82018f9dc8bad288e4d76a78c68640d916883`.
The actual checkout passed all 254 fixture index checks and the isolated-wheel focused suite
passed 197 tests. Source and installed wheel passed all 50 public CMD cases and 19,550 Q
ordinates, with 48 scalar passes and two undefined all-zero peak times. Their full reports
are byte-identical at SHA-256 `9b3cf14c8cb99fbb674931ded9fb805dbfa7279cd9ac31a6ed085d967af27036`.
